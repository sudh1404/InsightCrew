"""
The governed metrics layer (a "semantic layer") for the Olist marketplace.

Each business metric is defined ONCE, here, in code - so every answer about revenue, late deliveries or review
scores uses the same definition, and the AI never invents its own formula.

All metrics are by PURCHASE month: an order belongs to the month its customer placed it.
"""
import re
from functools import lru_cache

import pandas as pd

from insightcrew.db import query

FIRST_MONTH = "2017-01"   # Olist's data starts in late 2016 but only with a handful of orders
LATEST_MONTH = "2018-08"  # the last complete month in the data
CURRENCY = "R$"
NOT_FULFILLED = ("canceled", "unavailable")

METRICS = {
    "revenue": "Sum of item prices (R$, freight excluded) of orders placed in the month, excluding canceled and unavailable orders.",
    "orders": "Orders placed in the month, excluding canceled and unavailable orders.",
    "avg_order_value": "Revenue / orders (R$).",
    "customers": "Distinct customers (real people, not order ids) who placed an order in the month.",
    "new_customers": "Customers whose first-ever order was placed in the month.",
    "repeat_customer_rate": "Share of the month's customers who had ordered before (%).",
    "cancellation_rate": "Canceled or unavailable orders / all orders placed in the month (%).",
    "late_delivery_rate": "Delivered orders that arrived after the delivery date promised to the customer / all delivered orders placed in the month (%).",
    "avg_delivery_days": "Average days from purchase to delivery, for delivered orders placed in the month.",
    "avg_review_score": "Average review score (1-5 stars) of orders placed in the month.",
    "low_review_rate": "Share of reviews with 1 or 2 stars, for orders placed in the month (%).",
    "freight_share": "Freight charged / (item prices + freight) for orders placed in the month (%).",
    "active_sellers": "Sellers with at least one item sold in the month.",
}

DIMENSIONS = {
    "category": "product category (English), from the order's most expensive item",
    "customer_state": "Brazilian state the customer is in",
    "seller_state": "Brazilian state the seller ships from (seller of the order's most expensive item)",
    "payment_type": "main payment method of the order",
}
BREAKDOWN_METRICS = ["revenue", "orders", "avg_order_value", "late_delivery_rate", "avg_review_score",
                     "avg_delivery_days", "cancellation_rate"]

RATE_METRICS = {"late_delivery_rate", "avg_review_score", "low_review_rate", "avg_delivery_days",
                "cancellation_rate", "repeat_customer_rate", "freight_share", "avg_order_value"}

DRIVER_METRICS = ["revenue", "orders", "late_delivery_rate", "avg_review_score", "cancellation_rate"]


class MetricError(ValueError):
    """Raised for an unknown metric, dimension or month. The message is safe to show the AI."""


def _check_month(month: str) -> str:
    if not re.fullmatch(r"\d{4}-\d{2}", month or ""):
        raise MetricError(f"Month must look like YYYY-MM, got {month!r}.")
    if not FIRST_MONTH <= month <= LATEST_MONTH:
        raise MetricError(f"No data for {month}. The analysis period is {FIRST_MONTH} to {LATEST_MONTH}.")
    return month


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


def previous_month(month: str) -> str:
    year, mon = map(int, month.split("-"))
    return f"{year - 1}-12" if mon == 1 else f"{year}-{mon - 1:02d}"


@lru_cache(maxsize=1)
def order_table() -> pd.DataFrame:
    """One row per order with everything the metrics need. Built once from the database (trusted SQL)."""
    orders = query("""
        SELECT o.order_id, o.status, o.purchased_at, o.delivered_at, o.estimated_delivery_at,
               c.customer_unique_id, c.state AS customer_state
        FROM orders o JOIN customers c ON c.customer_id = o.customer_id
    """)
    items = query("""
        SELECT i.order_id, i.price, i.freight, i.seller_id, p.category, s.state AS seller_state
        FROM order_items i
        LEFT JOIN products p ON p.product_id = i.product_id
        LEFT JOIN sellers s ON s.seller_id = i.seller_id
    """)
    totals = items.groupby("order_id").agg(revenue=("price", "sum"), freight=("freight", "sum"))
    main_item = (items.sort_values(["price", "seller_id"], ascending=[False, True])
                 .drop_duplicates("order_id").set_index("order_id"))
    payments = query("SELECT order_id, payment_type, amount FROM payments")
    main_payment = (payments.sort_values(["amount", "payment_type"], ascending=[False, True])
                    .drop_duplicates("order_id").set_index("order_id"))
    reviews = query("SELECT order_id, score, created_at FROM reviews")
    latest_review = reviews.sort_values("created_at").drop_duplicates("order_id", keep="last").set_index("order_id")

    df = orders.set_index("order_id")
    df = df.join(totals).join(main_item[["category", "seller_state", "seller_id"]]).join(
        main_payment[["payment_type"]]).join(latest_review[["score"]])
    df["revenue"] = df["revenue"].fillna(0.0)
    df["freight"] = df["freight"].fillna(0.0)
    df["category"] = df["category"].fillna("unknown")
    df["seller_state"] = df["seller_state"].fillna("unknown")
    df["payment_type"] = df["payment_type"].fillna("unknown")
    df["month"] = df["purchased_at"].str[:7]
    df["fulfilled"] = ~df["status"].isin(NOT_FULFILLED)
    purchased = pd.to_datetime(df["purchased_at"])
    delivered = pd.to_datetime(df["delivered_at"])
    estimated = pd.to_datetime(df["estimated_delivery_at"])
    df["is_delivered"] = (df["status"] == "delivered") & delivered.notna()
    df["late"] = df["is_delivered"] & (delivered.dt.normalize() > estimated.dt.normalize())
    df["delivery_days"] = (delivered - purchased).dt.total_seconds() / 86400
    first_order = df[df["fulfilled"]].groupby("customer_unique_id")["purchased_at"].min()
    df["customer_first_order"] = df["customer_unique_id"].map(first_order)
    return df.reset_index()


@lru_cache(maxsize=1)
def item_table() -> pd.DataFrame:
    """One row per sold item (used for counting active sellers)."""
    items = query("SELECT order_id, seller_id FROM order_items")
    return items.merge(order_table()[["order_id", "month", "fulfilled"]], on="order_id")


def _compute(name: str, df: pd.DataFrame, month: str):
    """Compute one metric on orders already filtered to one month (and optionally one group)."""
    ful = df[df["fulfilled"]]
    if name == "revenue":
        return float(ful["revenue"].sum())
    if name == "orders":
        return float(len(ful))
    if name == "avg_order_value":
        return float(ful["revenue"].mean()) if len(ful) else None
    if name == "customers":
        return float(ful["customer_unique_id"].nunique())
    if name == "new_customers":
        return float(ful.loc[ful["customer_first_order"].str[:7] == month, "customer_unique_id"].nunique())
    if name == "repeat_customer_rate":
        people = ful.groupby("customer_unique_id")["customer_first_order"].first()
        return float((people.str[:7] < month).mean() * 100) if len(people) else None
    if name == "cancellation_rate":
        return float((~df["fulfilled"]).mean() * 100) if len(df) else None
    if name == "late_delivery_rate":
        d = df[df["is_delivered"]]
        return float(d["late"].mean() * 100) if len(d) else None
    if name == "avg_delivery_days":
        d = df[df["is_delivered"]]
        return float(d["delivery_days"].mean()) if len(d) else None
    if name == "avg_review_score":
        s = df["score"].dropna()
        return float(s.mean()) if len(s) else None
    if name == "low_review_rate":
        s = df["score"].dropna()
        return float((s <= 2).mean() * 100) if len(s) else None
    if name == "freight_share":
        total = ful["revenue"].sum() + ful["freight"].sum()
        return float(ful["freight"].sum() / total * 100) if total else None
    if name == "active_sellers":
        items = item_table()
        return float(items.loc[(items["month"] == month) & items["fulfilled"], "seller_id"].nunique())
    raise MetricError(f"Unknown metric {name!r}. Available: {', '.join(METRICS)}.")


def _month_orders(month: str) -> pd.DataFrame:
    df = order_table()
    return df[df["month"] == _check_month(month)]


def get_metric(metric: str, month: str = LATEST_MONTH):
    """Value of one metric for one month (None when it cannot be computed)."""
    if metric not in METRICS:
        raise MetricError(f"Unknown metric {metric!r}. Available: {', '.join(METRICS)}.")
    value = _compute(metric, _month_orders(month), month)
    return None if value is None else round(value, 2)


def get_trend(metric: str, start_month: str, end_month: str):
    """[(month, value), ...] for every month in the range."""
    return [(m, get_metric(metric, m)) for m in months_between(start_month, end_month)]


def get_breakdown(metric: str, month: str, dimension: str):
    """[(group, value), ...] sorted from largest to smallest. Rates leave out groups with under 30 orders (noise)."""
    if metric not in BREAKDOWN_METRICS:
        raise MetricError(f"Breakdowns are available for: {', '.join(BREAKDOWN_METRICS)}.")
    if dimension not in DIMENSIONS:
        raise MetricError(f"Unknown dimension {dimension!r}. Available: {', '.join(DIMENSIONS)}.")
    df = _month_orders(month)
    rows = []
    for group, part in df.groupby(dimension):
        if metric in RATE_METRICS and len(part) < 30:
            continue
        value = _compute(metric, part, month)
        if value is not None:
            rows.append((group, round(value, 2)))
    return sorted(rows, key=lambda r: r[1], reverse=True)


# ---------------------------------------------------------------------------------------------
# Explaining changes: exact "bridges" that split a change into parts that add up to the total.
# ---------------------------------------------------------------------------------------------

def _compare(month: str, compare_to: str | None) -> str:
    _check_month(month)
    compare_to = compare_to or previous_month(month)
    if compare_to < FIRST_MONTH:
        raise MetricError(f"Nothing to compare {month} with: the analysis period starts {FIRST_MONTH}.")
    return _check_month(compare_to)


def revenue_bridge(month: str, compare_to: str | None = None) -> dict:
    """Revenue change = volume effect (more or fewer orders) + basket effect (bigger or smaller orders). Exact:

        R1 - R0 = (O1 - O0) x AOV0  +  O1 x (AOV1 - AOV0)
    """
    compare_to = _compare(month, compare_to)
    r0, r1 = get_metric("revenue", compare_to), get_metric("revenue", month)
    o0, o1 = get_metric("orders", compare_to), get_metric("orders", month)
    a0, a1 = r0 / o0, r1 / o1
    volume = (o1 - o0) * a0
    return {
        "month": month, "compare_to": compare_to,
        "start": round(r0, 2), "volume_effect": round(volume, 2), "basket_effect": round(r1 - r0 - volume, 2),
        "end": round(r1, 2), "orders": (int(o0), int(o1)), "avg_order_value": (round(a0, 2), round(a1, 2)),
    }


def review_bridge(month: str, compare_to: str | None = None) -> dict:
    """Review-score change split by delivery. score = late_share x late_score + (1 - late_share) x on_time_score, so

        S1 - S0 = (late_share1 - late_share0) x (late_score0 - on_time_score0)   <- more or fewer late deliveries
                + late_share1 x (late_score1 - late_score0)                     <- late orders rated differently
                + (1 - late_share1) x (on_time_score1 - on_time_score0)         <- on-time orders rated differently

    Uses delivered orders that have a review, so it can differ slightly from avg_review_score (all orders).
    """
    compare_to = _compare(month, compare_to)

    def parts(m):
        d = _month_orders(m)
        d = d[d["is_delivered"] & d["score"].notna()]
        late, on_time = d[d["late"]], d[~d["late"]]
        return (len(late) / len(d), float(late["score"].mean()), float(on_time["score"].mean()),
                float(d["score"].mean()))

    s0, l0, t0, total0 = parts(compare_to)
    s1, l1, t1, total1 = parts(month)
    mix, late_rating = (s1 - s0) * (l0 - t0), s1 * (l1 - l0)
    return {
        "month": month, "compare_to": compare_to,
        "start": round(total0, 4),
        "late_mix_effect": round(mix, 4),
        "late_orders_rating_effect": round(late_rating, 4),
        "on_time_orders_rating_effect": round(total1 - total0 - mix - late_rating, 4),
        "end": round(total1, 4),
        "late_share": (round(s0 * 100, 2), round(s1 * 100, 2)),
        "late_score": (round(l0, 2), round(l1, 2)),
        "on_time_score": (round(t0, 2), round(t1, 2)),
    }


def _contributions(metric: str, month: str, compare_to: str, dimension: str) -> dict:
    """{group: contribution to the change} for every group of one dimension. They add up to the total change.

    - revenue / orders: contribution = the group's own change.
    - rates and averages: contribution = change in (group share x group value), so a group matters if it got
      worse OR became a bigger part of the business.
    """
    out = {}
    for sign, m in ((1, month), (-1, compare_to)):
        df = _month_orders(m)
        ful = df[df["fulfilled"]]
        if metric == "revenue":
            values = ful.groupby(dimension)["revenue"].sum()
        elif metric == "orders":
            values = ful.groupby(dimension).size().astype(float)
        elif metric == "late_delivery_rate":
            base = df[df["is_delivered"]]
            values = base.groupby(dimension)["late"].sum() / len(base) * 100
        elif metric == "avg_review_score":
            base = df[df["score"].notna()]
            values = base.groupby(dimension)["score"].sum() / len(base)
        else:  # cancellation_rate
            values = (~df["fulfilled"]).groupby(df[dimension]).sum() / len(df) * 100
        for group, v in values.items():
            out[group] = out.get(group, 0.0) + sign * float(v)
    return out


def drivers(metric: str, month: str, compare_to: str | None = None, top: int = 3) -> dict:
    """The groups that drove a change most, for each dimension: {dimension: [{group, contribution}, ...]}."""
    if metric not in DRIVER_METRICS:
        raise MetricError(f"Drivers are available for: {', '.join(DRIVER_METRICS)}.")
    compare_to = _compare(month, compare_to)
    out = {}
    for dim in DIMENSIONS:
        rows = [{"group": g, "contribution": round(v, 4)}
                for g, v in _contributions(metric, month, compare_to, dim).items()]
        rows.sort(key=lambda r: abs(r["contribution"]), reverse=True)
        out[dim] = rows[:top]
    return out
