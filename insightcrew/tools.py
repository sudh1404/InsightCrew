"""
Tools the agents can call. Each returns (text for the AI, artifact for the app).

The artifact is how the app can show the exact metric definition, SQL query or chart behind every answer.
"""
from langchain.tools import ToolRuntime, tool

from insightcrew import metrics
from insightcrew.db import SCHEMA_DESCRIPTION, QueryRejected, run_ai_query

# ---------- KPI agent: governed metrics ----------


@tool(response_format="content_and_artifact")
def list_metrics() -> tuple:
    """List every governed business metric with its exact definition, and the dimensions available for breakdowns."""
    lines = [f"- {name}: {definition}" for name, definition in metrics.METRICS.items()]
    text = (
        "Metrics:\n" + "\n".join(lines)
        + f"\n\nBreakdowns available for {', '.join(metrics.BREAKDOWN_METRICS)} "
        + f"by: {', '.join(metrics.DIMENSIONS)}.\nData covers {metrics.FIRST_MONTH} to {metrics.LATEST_MONTH}."
    )
    return text, None


@tool(response_format="content_and_artifact")
def get_metric_value(metric: str, month: str = metrics.LATEST_MONTH) -> tuple:
    """Get one governed metric for one month (YYYY-MM). Example: metric='revenue', month='2018-08'."""
    try:
        value = metrics.get_metric(metric, month)
    except metrics.MetricError as e:
        return f"Error: {e}", None
    text = f"{metric} for {month} = {value}\nDefinition: {metrics.METRICS[metric]}"
    return text, {"kind": "metric", "metric": metric, "month": month, "value": value,
                  "definition": metrics.METRICS[metric]}


@tool(response_format="content_and_artifact")
def get_metric_trend(metric: str, start_month: str, end_month: str) -> tuple:
    """Get a governed metric for every month from start_month to end_month (both YYYY-MM)."""
    try:
        rows = metrics.get_trend(metric, start_month, end_month)
    except metrics.MetricError as e:
        return f"Error: {e}", None
    text = f"{metric} by month ({metrics.METRICS[metric]}):\n" + "\n".join(f"{m}: {v}" for m, v in rows)
    return text, {"kind": "trend", "metric": metric, "rows": rows, "definition": metrics.METRICS[metric]}


@tool(response_format="content_and_artifact")
def get_metric_breakdown(metric: str, dimension: str, month: str = metrics.LATEST_MONTH) -> tuple:
    """Split a metric (revenue, orders, avg_order_value, late_delivery_rate, avg_review_score, avg_delivery_days,
    cancellation_rate) by a dimension (category, customer_state, seller_state, payment_type) for one month (YYYY-MM)."""
    try:
        rows = metrics.get_breakdown(metric, month, dimension)
    except metrics.MetricError as e:
        return f"Error: {e}", None
    text = f"{metric} by {dimension} for {month}:\n" + "\n".join(f"{g}: {v}" for g, v in rows)
    return text, {"kind": "breakdown", "metric": metric, "dimension": dimension, "month": month, "rows": rows,
                  "definition": metrics.METRICS[metric]}


# ---------- SQL agent: ad-hoc questions, with guardrails ----------


@tool(response_format="content_and_artifact")
def describe_database() -> tuple:
    """Describe the tables and columns of the Olist marketplace database. Call this before writing SQL."""
    return SCHEMA_DESCRIPTION, None


@tool(response_format="content_and_artifact")
def run_sql(query: str, runtime: ToolRuntime) -> tuple:
    """Run ONE read-only SQLite SELECT query and get the result table (max 200 rows).
    Never select customer_unique_id or zip_code_prefix, and never use SELECT * on customers or sellers."""
    if runtime.state.get("role", "analyst") != "analyst":
        return "Refused: only the Analyst role can run custom SQL. Use the governed metrics instead.", {
            "kind": "blocked", "reason": "role", "query": query}
    try:
        df, truncated, cleaned = run_ai_query(query)
    except QueryRejected as e:
        return f"Refused: {e}", {"kind": "blocked", "reason": str(e), "query": query}
    table = df.to_string(index=False) if len(df) else "(no rows)"
    note = f"\n(showing first {len(df)} rows only)" if truncated else ""
    return f"{table}{note}", {"kind": "sql", "query": cleaned, "row_count": len(df), "truncated": truncated,
                              "columns": list(df.columns), "rows": df.head(50).values.tolist()}


# ---------- Report agent: charts from governed metrics ----------


@tool(response_format="content_and_artifact")
def chart_metric_trend(metric: str, start_month: str, end_month: str, title: str) -> tuple:
    """Create a line chart of a governed metric over time (months as YYYY-MM)."""
    try:
        rows = metrics.get_trend(metric, start_month, end_month)
    except metrics.MetricError as e:
        return f"Error: {e}", None
    text = f"Line chart '{title}' created. Data:\n" + "\n".join(f"{m}: {v}" for m, v in rows)
    return text, {"kind": "chart", "chart_type": "line", "title": title, "x": "month", "y": metric, "rows": rows,
                  "definition": metrics.METRICS[metric]}


@tool(response_format="content_and_artifact")
def chart_metric_breakdown(metric: str, dimension: str, title: str, month: str = metrics.LATEST_MONTH) -> tuple:
    """Create a bar chart splitting a metric (revenue, orders, avg_order_value, late_delivery_rate,
    avg_review_score, avg_delivery_days, cancellation_rate) by category, customer_state, seller_state or
    payment_type for one month."""
    try:
        rows = metrics.get_breakdown(metric, month, dimension)
    except metrics.MetricError as e:
        return f"Error: {e}", None
    text = f"Bar chart '{title}' created. Data:\n" + "\n".join(f"{g}: {v}" for g, v in rows)
    return text, {"kind": "chart", "chart_type": "bar", "title": title, "x": dimension, "y": metric, "rows": rows,
                  "definition": metrics.METRICS[metric]}


KPI_TOOLS = [list_metrics, get_metric_value, get_metric_trend, get_metric_breakdown]
SQL_TOOLS = [describe_database, run_sql]
REPORT_TOOLS = [list_metrics, chart_metric_trend, chart_metric_breakdown]


# ---------- Explainer agent: why did a number change? ----------

_DIM_LABELS = {"category": "category", "customer_state": "customer state", "seller_state": "seller state",
               "payment_type": "payment type"}


def _money(v: float) -> str:
    return f"{metrics.CURRENCY}{v:,.2f}"


def _drivers_text(metric: str, month: str, compare_to: str, unit: str, fmt) -> tuple[list[str], list]:
    found = metrics.drivers(metric, month, compare_to)
    lines, rows = [], []
    for dim, top in found.items():
        parts = ", ".join(f"{d['group']} ({fmt(d['contribution'])}{unit})" for d in top)
        lines.append(f"- by {_DIM_LABELS[dim]}: {parts}")
        if top:
            rows.append([f"{_DIM_LABELS[dim]}: {top[0]['group']}", round(top[0]["contribution"], 4)])
    rows.sort(key=lambda r: abs(r[1]), reverse=True)
    return lines, rows


@tool(response_format="content_and_artifact")
def explain_revenue_change(month: str = metrics.LATEST_MONTH, compare_to: str = "") -> tuple:
    """Explain WHY revenue changed in a month (YYYY-MM) compared with another month (default: the month before):
    how much came from more or fewer orders vs bigger or smaller baskets, and which product categories, states
    and payment types drove it. Returns a waterfall chart."""
    try:
        b = metrics.revenue_bridge(month, compare_to or None)
        lines, rows = _drivers_text("revenue", month, b["compare_to"], "", lambda v: f"{v:+,.0f}")
    except metrics.MetricError as e:
        return f"Error: {e}", None
    change = b["end"] - b["start"]
    text = "\n".join([
        f"Revenue {b['compare_to']} -> {month}: {_money(b['start'])} -> {_money(b['end'])} "
        f"(change {change:+,.2f}, {change / b['start'] * 100:+.1f}%).",
        f"- Volume effect (orders {b['orders'][0]:,} -> {b['orders'][1]:,}): {b['volume_effect']:+,.2f}",
        f"- Basket effect (average order value {_money(b['avg_order_value'][0])} -> "
        f"{_money(b['avg_order_value'][1])}): {b['basket_effect']:+,.2f}",
        "Biggest contributors to the change (R$):", *lines,
    ])
    return text, [
        {"kind": "chart", "chart_type": "waterfall", "title": f"Revenue bridge, {b['compare_to']} to {month}",
         "x": "step", "y": "revenue",
         "rows": [[f"Revenue {b['compare_to']}", b["start"]], ["More/fewer orders", b["volume_effect"]],
                  ["Bigger/smaller baskets", b["basket_effect"]], [f"Revenue {month}", b["end"]]],
         "definition": "Revenue change = (change in orders x old average order value) "
                       "+ (new orders x change in average order value). The two parts add up exactly."},
        {"kind": "breakdown", "metric": "revenue_change", "dimension": "driver", "month": month, "rows": rows,
         "definition": f"Each segment's own change in revenue, {b['compare_to']} to {month}. "
                       "Within each dimension, contributions add up to the total change."},
    ]


@tool(response_format="content_and_artifact")
def explain_review_change(month: str = metrics.LATEST_MONTH, compare_to: str = "") -> tuple:
    """Explain WHY the average review score changed in a month (YYYY-MM) compared with another month (default:
    the month before): how much is due to more or fewer late deliveries vs customers rating orders differently,
    and which seller states, customer states and categories drove the late deliveries. Returns a waterfall chart."""
    try:
        b = metrics.review_bridge(month, compare_to or None)
        lines, rows = _drivers_text("late_delivery_rate", month, b["compare_to"], " pts", lambda v: f"{v:+.2f}")
    except metrics.MetricError as e:
        return f"Error: {e}", None
    change = b["end"] - b["start"]
    share = b["late_mix_effect"] / change * 100 if change else 0
    text = "\n".join([
        f"Average review score (delivered, reviewed orders) {b['compare_to']} -> {month}: "
        f"{b['start']:.2f} -> {b['end']:.2f} (change {change:+.3f}).",
        f"- Late deliveries went from {b['late_share'][0]}% to {b['late_share'][1]}% of orders. Late orders score "
        f"about {b['late_score'][1]} vs {b['on_time_score'][1]} on time. Effect of the change in late deliveries: "
        f"{b['late_mix_effect']:+.3f} ({share:.0f}% of the change).",
        f"- Late orders rated differently: {b['late_orders_rating_effect']:+.3f}",
        f"- On-time orders rated differently: {b['on_time_orders_rating_effect']:+.3f}",
        "Who drove the change in the late-delivery rate (percentage points):", *lines,
    ])
    return text, [
        {"kind": "chart", "chart_type": "waterfall", "title": f"Review score bridge, {b['compare_to']} to {month}",
         "x": "step", "y": "avg_review_score",
         "rows": [[f"Score {b['compare_to']}", b["start"]], ["Change in late deliveries", b["late_mix_effect"]],
                  ["Late orders rated differently", b["late_orders_rating_effect"]],
                  ["On-time orders rated differently", b["on_time_orders_rating_effect"]],
                  [f"Score {month}", b["end"]]],
         "definition": "Score = late share x late-order score + on-time share x on-time score. The change splits "
                       "exactly into: more or fewer late deliveries, and changes in how each group rates orders."},
        {"kind": "breakdown", "metric": "late_delivery_rate_change", "dimension": "driver", "month": month,
         "rows": rows,
         "definition": f"Contribution of each segment to the change in late-delivery rate, {b['compare_to']} to "
                       f"{month}, in percentage points (change in the segment's share x late rate)."},
    ]


EXPLAINER_TOOLS = [explain_revenue_change, explain_review_change, get_metric_trend, get_metric_breakdown]
