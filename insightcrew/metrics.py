"""
The governed metrics layer (a "semantic layer").

Each business metric is defined ONCE, here, in code - so every answer about MRR or churn uses the same
definition, and the AI never invents its own formula.
"""
import calendar
import re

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
}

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
    else:  # avg_resolution_hours
        v = _scalar("SELECT AVG(resolution_hours) FROM support_tickets WHERE created_at BETWEEN :start AND :end", p)
    return None if v is None else round(v, 2)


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
