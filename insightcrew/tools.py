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
    """Get one governed metric for one month (YYYY-MM). Example: metric='mrr', month='2026-11'."""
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
    """Split a metric (mrr, active_customers, new_customers, churned_customers) by a dimension
    (plan, country, industry, acquisition_channel) for one month (YYYY-MM)."""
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
    """Describe the tables and columns of the CloudDesk database. Call this before writing SQL."""
    return SCHEMA_DESCRIPTION, None


@tool(response_format="content_and_artifact")
def run_sql(query: str, runtime: ToolRuntime) -> tuple:
    """Run ONE read-only SQLite SELECT query and get the result table (max 200 rows).
    Never select contact_email and never use SELECT *."""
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
    """Create a bar chart splitting a metric (mrr, active_customers, new_customers, churned_customers)
    by plan, country, industry or acquisition_channel for one month."""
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
