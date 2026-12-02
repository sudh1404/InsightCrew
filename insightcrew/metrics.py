"""
The governed metrics layer (a "semantic layer").

Each business metric is defined ONCE, here, in code - so every answer about MRR or churn uses the same
definition, and the AI never invents its own formula.
"""
import calendar
import re
from functools import lru_cache

from insightcrew.db import query

FIRST_MONTH = "2024-01"
LATEST_MONTH = "2026-11"

METRICS = {
    "mrr": "Monthly recurring revenue ($): sum of MRR of all subscriptions active on the last day of the month.",
    "arr": "Annual recurring revenue ($): MRR x 12.",
    "active_customers": "Customers with at least one active subscription on the last day of the month.",
    "new_customers": "Customers whose first-ever subscription started during the month.",
    "churned_customers": "Customers active on the last day of the previous month with no active subscription on the last day of this month.",
    "customer_churn_rate": "Churned customers / active customers at the end of the previous month (%).",
    "arpa": "Average revenue per account ($): MRR / active customers.",
    "revenue_collected": "Sum of successful (paid) payments during the month ($).",
    "failed_payment_rate": "Failed payments / all payments during the month (%).",
    "support_tickets": "Support tickets created during the month.",
    "avg_csat": "Average customer satisfaction score (1-5) of tickets created during the month.",
    "avg_resolution_hours": "Average hours to resolve tickets created during the month.",
    "new_mrr": "MRR at month end from customers whose first-ever subscription started this month ($).",
    "expansion_mrr": "MRR increase from existing customers who now pay more than at the end of last month ($).",
    "contraction_mrr": "MRR decrease from existing customers who now pay less than at the end of last month ($).",
    "churned_mrr": "Last month's MRR of customers who have no active subscription at the end of this month ($).",
    "reactivation_mrr": "MRR at month end from returning customers who had churned earlier ($).",
    "net_revenue_retention": "(MRR at end of last month + expansion - contraction - churned MRR) / MRR at end of last month (%). Above 100% means existing customers grew.",
    "gross_revenue_retention": "(MRR at end of last month - contraction - churned MRR) / MRR at end of last month (%). Revenue kept from existing customers, ignoring growth.",
}

MOVEMENT_METRICS = ["new_mrr", "expansion_mrr", "contraction_mrr", "churned_mrr", "reactivation_mrr"]

DIMENSIONS = {
    "plan": "p.plan_name",
    "country": "c.country",
    "industry": "c.industry",
    "acquisition_channel": "c.acquisition_channel",
}
BREAKDOWN_METRICS = ["mrr", "active_customers", "new_customers", "churned_customers"]

ACTIVE = "s.start_date <= :{d} AND (s.end_date IS NULL OR s.end_date > :{d})"


class MetricError(ValueError):
    """Raised for an unknown metric, dimension or month. The message is safe to show the AI."""


def _check_month(month: str) -> str:
    if not re.fullmatch(r"\d{4}-\d{2}", month or ""):
        raise MetricError(f"Month must look like YYYY-MM, got {month!r}.")
    if not FIRST_MONTH <= month <= LATEST_MONTH:
        raise MetricError(f"No data for {month}. Data covers {FIRST_MONTH} to {LATEST_MONTH}.")
    return month


def _bounds(month: str):
    year, mon = map(int, month.split("-"))
    start = f"{month}-01"
    end = f"{month}-{calendar.monthrange(year, mon)[1]:02d}"
    prev_year, prev_mon = (year - 1, 12) if mon == 1 else (year, mon - 1)
    prev_end = f"{prev_year}-{prev_mon:02d}-{calendar.monthrange(prev_year, prev_mon)[1]:02d}"
    return start, end, prev_end


def _scalar(sql: str, params: dict):
    value = query(sql, params).iloc[0, 0]
    return None if value is None else float(value)


def get_metric(metric: str, month: str = LATEST_MONTH):
    """Value of one metric for one month (None when it cannot be computed)."""
    if metric not in METRICS:
        raise MetricError(f"Unknown metric {metric!r}. Available: {', '.join(METRICS)}.")
    start, end, prev_end = _bounds(_check_month(month))
    p = {"start": start, "end": end, "prev": prev_end}

    if metric == "mrr":
        v = _scalar(f"SELECT COALESCE(SUM(s.mrr), 0) FROM subscriptions s WHERE {ACTIVE.format(d='end')}", p)
    elif metric == "arr":
        v = get_metric("mrr", month) * 12
    elif metric == "active_customers":
        v = _scalar(f"SELECT COUNT(DISTINCT s.customer_id) FROM subscriptions s WHERE {ACTIVE.format(d='end')}", p)
    elif metric == "new_customers":
        v = _scalar(
            "SELECT COUNT(*) FROM (SELECT customer_id, MIN(start_date) AS first_start FROM subscriptions "
            "GROUP BY customer_id) WHERE first_start BETWEEN :start AND :end", p)
    elif metric == "churned_customers":
        v = _scalar(
            f"SELECT COUNT(DISTINCT s.customer_id) FROM subscriptions s WHERE {ACTIVE.format(d='prev')} "
            f"AND s.customer_id NOT IN (SELECT s.customer_id FROM subscriptions s WHERE {ACTIVE.format(d='end')})", p)
    elif metric == "customer_churn_rate":
        base = _scalar(f"SELECT COUNT(DISTINCT s.customer_id) FROM subscriptions s WHERE {ACTIVE.format(d='prev')}", p)
        v = None if not base else get_metric("churned_customers", month) / base * 100
    elif metric == "arpa":
        active = get_metric("active_customers", month)
        v = None if not active else get_metric("mrr", month) / active
    elif metric == "revenue_collected":
        v = _scalar("SELECT COALESCE(SUM(amount), 0) FROM payments WHERE status = 'paid' "
                    "AND payment_date BETWEEN :start AND :end", p)
    elif metric == "failed_payment_rate":
        v = _scalar("SELECT 100.0 * SUM(status = 'failed') / NULLIF(COUNT(*), 0) FROM payments "
                    "WHERE payment_date BETWEEN :start AND :end", p)
    elif metric == "support_tickets":
        v = _scalar("SELECT COUNT(*) FROM support_tickets WHERE created_at BETWEEN :start AND :end", p)
    elif metric == "avg_csat":
        v = _scalar("SELECT AVG(csat) FROM support_tickets WHERE created_at BETWEEN :start AND :end", p)
    elif metric == "avg_resolution_hours":
        v = _scalar("SELECT AVG(resolution_hours) FROM support_tickets WHERE created_at BETWEEN :start AND :end", p)
    elif metric in MOVEMENT_METRICS:
        v = get_mrr_bridge(month)[metric.removesuffix("_mrr")]
    else:  # net_revenue_retention, gross_revenue_retention
        b = get_mrr_bridge(month)
        if not b["start_mrr"]:
            v = None
        elif metric == "net_revenue_retention":
            v = (b["start_mrr"] + b["expansion"] - b["contraction"] - b["churned"]) / b["start_mrr"] * 100
        else:
            v = (b["start_mrr"] - b["contraction"] - b["churned"]) / b["start_mrr"] * 100
    return None if v is None else round(v, 2)


@lru_cache(maxsize=256)
def _customer_mrr(day: str) -> dict:
    """{customer_id: total MRR of their subscriptions active on `day`}."""
    df = query("SELECT s.customer_id, SUM(s.mrr) AS mrr FROM subscriptions s "
               f"WHERE {ACTIVE.format(d='day')} GROUP BY s.customer_id", {"day": day})
    return dict(zip(df.customer_id, df.mrr))


@lru_cache(maxsize=1)
def _first_starts() -> dict:
    df = query("SELECT customer_id, MIN(start_date) AS first_start FROM subscriptions GROUP BY customer_id")
    return dict(zip(df.customer_id, df.first_start))


def _customer_movements(month: str) -> dict:
    """Classify every customer's MRR change between the end of last month and the end of this month.

    Returns {customer_id: (movement, amount)} with movement in new | reactivation | expansion | contraction | churned.
    """
    start, end, prev_end = _bounds(_check_month(month))
    before, after, first = _customer_mrr(prev_end), _customer_mrr(end), _first_starts()
    moves = {}
    for cid in set(before) | set(after):
        b, a = before.get(cid, 0.0), after.get(cid, 0.0)
        if cid not in before and cid in after:
            moves[cid] = ("new" if first[cid] >= start else "reactivation", a)
        elif cid in before and cid not in after:
            moves[cid] = ("churned", b)
        elif a > b:
            moves[cid] = ("expansion", a - b)
        elif a < b:
            moves[cid] = ("contraction", b - a)
    return moves


def get_mrr_bridge(month: str = LATEST_MONTH) -> dict:
    """How MRR moved from the end of last month to the end of this month.

    start + new + reactivation + expansion - contraction - churned = end (exactly).
    """
    start, end, prev_end = _bounds(_check_month(month))
    totals = {"new": 0.0, "reactivation": 0.0, "expansion": 0.0, "contraction": 0.0, "churned": 0.0}
    for movement, amount in _customer_movements(month).values():
        totals[movement] += amount
    return {
        "month": month,
        "start_mrr": round(sum(_customer_mrr(prev_end).values()), 2),
        **{k: round(v, 2) for k, v in totals.items()},
        "end_mrr": round(sum(_customer_mrr(end).values()), 2),
    }


@lru_cache(maxsize=1)
def _customer_attributes() -> dict:
    """{customer_id: {country, industry, acquisition_channel}} - plan is looked up per month."""
    df = query("SELECT customer_id, country, industry, acquisition_channel FROM customers")
    return {r.customer_id: {"country": r.country, "industry": r.industry,
                            "acquisition_channel": r.acquisition_channel} for r in df.itertuples()}


@lru_cache(maxsize=256)
def _customer_plans(day: str) -> dict:
    """{customer_id: plan name of their biggest subscription active on `day`}."""
    df = query("SELECT s.customer_id, p.plan_name, s.mrr FROM subscriptions s JOIN plans p ON p.plan_id = s.plan_id "
               f"WHERE {ACTIVE.format(d='day')} ORDER BY s.mrr", {"day": day})
    return dict(zip(df.customer_id, df.plan_name))


MOVEMENTS = ["new", "reactivation", "expansion", "contraction", "churned"]


def get_movement_breakdown(movement: str, month: str, dimension: str) -> dict:
    """{group: amount} for one kind of MRR movement in one month (e.g. churned MRR by plan).

    Plan means the plan the customer had BEFORE the change (or after, for new customers)."""
    if movement not in MOVEMENTS:
        raise MetricError(f"Unknown movement {movement!r}. Available: {', '.join(MOVEMENTS)}.")
    if dimension not in DIMENSIONS:
        raise MetricError(f"Unknown dimension {dimension!r}. Available: {', '.join(DIMENSIONS)}.")
    _, end, prev_end = _bounds(_check_month(month))
    attrs, plans_before, plans_after = _customer_attributes(), _customer_plans(prev_end), _customer_plans(end)
    out = {}
    for cid, (kind, amount) in _customer_movements(month).items():
        if kind != movement:
            continue
        group = (plans_before.get(cid) or plans_after.get(cid)) if dimension == "plan" else attrs[cid][dimension]
        out[group] = out.get(group, 0.0) + amount
    return out


def _previous_months(month: str, n: int):
    months = months_between(FIRST_MONTH, month)[:-1]
    return months[-n:]


def explain_mrr_change(month: str = LATEST_MONTH, baseline_months: int = 6) -> dict:
    """Explain why MRR changed in a month - the analysis an analyst would do by hand:

    1. the MRR bridge (new, expansion, reactivation, contraction, churned),
    2. compare each movement with its average over the previous months to find what was unusual,
    3. for the most unusual movement, find which plan / country / industry / channel caused the difference.
    """
    bridge = get_mrr_bridge(month)
    history = _previous_months(month, baseline_months)
    if not history:
        raise MetricError(f"Need at least one earlier month to compare with; data starts {FIRST_MONTH}.")
    past = [get_mrr_bridge(m) for m in history]
    baseline = {k: round(sum(b[k] for b in past) / len(past), 2) for k in MOVEMENTS}

    unusual = sorted(
        ({"movement": k, "value": bridge[k], "baseline": baseline[k], "difference": round(bridge[k] - baseline[k], 2)}
         for k in MOVEMENTS),
        key=lambda u: abs(u["difference"]), reverse=True)

    top = unusual[0]["movement"]
    drivers = {}
    for dim in DIMENSIONS:
        now = get_movement_breakdown(top, month, dim)
        before = [get_movement_breakdown(top, m, dim) for m in history]
        groups = set(now) | {g for b in before for g in b}
        rows = []
        for g in groups:
            avg = sum(b.get(g, 0.0) for b in before) / len(before)
            rows.append({"group": g, "value": round(now.get(g, 0.0), 2), "baseline": round(avg, 2),
                         "difference": round(now.get(g, 0.0) - avg, 2)})
        rows.sort(key=lambda r: abs(r["difference"]), reverse=True)
        drivers[dim] = rows[:3]

    return {"month": month, "bridge": bridge, "mrr_change": round(bridge["end_mrr"] - bridge["start_mrr"], 2),
            "baseline_months": history, "baseline": baseline, "unusual": unusual,
            "driver_movement": top, "drivers": drivers}


def months_between(start_month: str, end_month: str):
    _check_month(start_month)
    _check_month(end_month)
    if start_month > end_month:
        raise MetricError("start_month must be before end_month.")
    year, mon = map(int, start_month.split("-"))
    out = []
    while f"{year}-{mon:02d}" <= end_month:
        out.append(f"{year}-{mon:02d}")
        year, mon = (year + 1, 1) if mon == 12 else (year, mon + 1)
    return out


def get_trend(metric: str, start_month: str, end_month: str):
    """[(month, value), ...] for every month in the range."""
    return [(m, get_metric(metric, m)) for m in months_between(start_month, end_month)]


def get_breakdown(metric: str, month: str, dimension: str):
    """[(group, value), ...] sorted from largest to smallest."""
    if metric not in BREAKDOWN_METRICS:
        raise MetricError(f"Breakdowns are available for: {', '.join(BREAKDOWN_METRICS)}.")
    if dimension not in DIMENSIONS:
        raise MetricError(f"Unknown dimension {dimension!r}. Available: {', '.join(DIMENSIONS)}.")
    start, end, prev_end = _bounds(_check_month(month))
    p = {"start": start, "end": end, "prev": prev_end}
    col = DIMENSIONS[dimension]
    joins = "JOIN customers c ON c.customer_id = s.customer_id JOIN plans p ON p.plan_id = s.plan_id"

    if metric == "mrr":
        sql = f"SELECT {col} AS grp, SUM(s.mrr) AS value FROM subscriptions s {joins} WHERE {ACTIVE.format(d='end')} GROUP BY grp"
    elif metric == "active_customers":
        sql = f"SELECT {col} AS grp, COUNT(DISTINCT s.customer_id) AS value FROM subscriptions s {joins} WHERE {ACTIVE.format(d='end')} GROUP BY grp"
    elif metric == "new_customers":
        sql = (f"SELECT {col} AS grp, COUNT(DISTINCT s.customer_id) AS value FROM subscriptions s {joins} "
               "JOIN (SELECT customer_id, MIN(start_date) AS first_start FROM subscriptions GROUP BY customer_id) f "
               "ON f.customer_id = s.customer_id AND f.first_start = s.start_date "
               "WHERE f.first_start BETWEEN :start AND :end GROUP BY grp")
    else:  # churned_customers, grouped by what the customer had at the end of the previous month
        sql = (f"SELECT {col} AS grp, COUNT(DISTINCT s.customer_id) AS value FROM subscriptions s {joins} "
               f"WHERE {ACTIVE.format(d='prev')} AND s.customer_id NOT IN "
               f"(SELECT s.customer_id FROM subscriptions s WHERE {ACTIVE.format(d='end')}) GROUP BY grp")
    df = query(sql, p).sort_values("value", ascending=False)
    return [(row.grp, round(float(row.value), 2)) for row in df.itertuples()]
