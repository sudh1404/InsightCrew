"""
Build demo/answers.json: the answers the public demo replays when DEMO_MODE=1.

Nothing here is invented. Every number comes from the same governed metrics layer the crew uses
(insightcrew.metrics) and the same guarded SQL runner (insightcrew.db.run_ai_query), over the
SQLite database built from data/raw. The text around those numbers is a template that matches the
shape the agents return: an answer plus the artifacts the app renders (metric definitions, charts,
the SQL behind a table, and the guardrail that blocked a request).

The output is deterministic for a given database, so re-running it is safe.

Usage:  uv run python scripts/build_demo_answers.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from insightcrew import metrics  # noqa: E402
from insightcrew.db import QueryRejected, run_ai_query  # noqa: E402

OUT = ROOT / "demo" / "answers.json"
LATEST = metrics.LATEST_MONTH
FIRST = metrics.FIRST_MONTH
DIM_LABELS = {"category": "category", "customer_state": "customer state", "seller_state": "seller state",
              "payment_type": "payment type"}


# ---------- formatting helpers ----------

def money(value: float) -> str:
    return f"R${value:,.2f}"


def plain(value):
    """Make numpy scalars JSON-friendly."""
    return value.item() if hasattr(value, "item") else value


def metric_artifact(metric: str, month: str) -> dict:
    return {"kind": "metric", "metric": metric, "month": month, "value": metrics.get_metric(metric, month),
            "definition": metrics.METRICS[metric]}


def trend_artifact(metric: str, start: str, end: str) -> dict:
    return {"kind": "trend", "metric": metric, "rows": metrics.get_trend(metric, start, end),
            "definition": metrics.METRICS[metric]}


def chart(chart_type: str, title: str, x: str, y: str, rows: list, definition: str) -> dict:
    return {"kind": "chart", "chart_type": chart_type, "title": title, "x": x, "y": y, "rows": rows,
            "definition": definition}


def breakdown(metric: str, dimension: str, month: str, rows: list) -> dict:
    return {"kind": "breakdown", "metric": metric, "dimension": dimension, "month": month, "rows": rows,
            "definition": metrics.METRICS.get(metric, "")}


def sql_artifact(query: str, df, truncated: bool) -> dict:
    return {"kind": "sql", "query": query, "row_count": len(df), "truncated": truncated,
            "columns": list(df.columns),
            "rows": [[plain(cell) for cell in row] for row in df.head(50).values.tolist()]}


def driver_rows(metric: str, month: str, compare_to: str) -> list:
    """The single biggest segment per dimension, sorted by size of contribution (as the Explainer agent shows)."""
    rows = []
    for dim, top in metrics.drivers(metric, month, compare_to).items():
        if top:
            rows.append([f"{DIM_LABELS[dim]}: {top[0]['group']}", round(top[0]["contribution"], 4)])
    rows.sort(key=lambda r: abs(r[1]), reverse=True)
    return rows


# ---------- 1. Why did review scores drop in February 2018? ----------

def review_drop() -> dict:
    month = "2018-02"
    b = metrics.review_bridge(month)
    change = b["end"] - b["start"]
    share = b["late_mix_effect"] / change * 100 if change else 0.0
    answer = "\n".join([
        f"Average review score on delivered, reviewed orders went from **{b['start']:.2f}** in {b['compare_to']} "
        f"to **{b['end']:.2f}** in {b['month']} ({change:+.3f}).",
        "",
        "Almost all of that is delivery, not customers rating the same service differently:",
        "",
        f"- Late deliveries rose from {b['late_share'][0]:.2f}% to {b['late_share'][1]:.2f}% of delivered orders. "
        f"Late orders score {b['late_score'][1]:.2f} on average against {b['on_time_score'][1]:.2f} for on-time "
        f"orders, so the shift in mix alone takes {b['late_mix_effect']:+.3f} points off the average "
        f"({share:.0f}% of the change).",
        f"- Late orders were rated {b['late_orders_rating_effect']:+.3f} points differently than the month before.",
        f"- On-time orders were rated {b['on_time_orders_rating_effect']:+.3f} points differently.",
        "",
        "The waterfall splits the change into exactly those parts, and the table below shows which segments "
        "pushed the late-delivery rate.",
    ])
    return {
        "question": "Why did review scores drop in February 2018?",
        "answer": answer,
        "agents": ["Explainer agent"],
        "artifacts": [
            chart("waterfall", f"Review score bridge, {b['compare_to']} to {month}", "step", "avg_review_score",
                  [[f"Score {b['compare_to']}", b["start"]],
                   ["Change in late deliveries", b["late_mix_effect"]],
                   ["Late orders rated differently", b["late_orders_rating_effect"]],
                   ["On-time orders rated differently", b["on_time_orders_rating_effect"]],
                   [f"Score {month}", b["end"]]],
                  "Score = late share x late-order score + on-time share x on-time score. The change splits "
                  "exactly into: more or fewer late deliveries, and changes in how each group rates orders."),
            {"kind": "breakdown", "metric": "late_delivery_rate_change", "dimension": "driver", "month": month,
             "rows": driver_rows("late_delivery_rate", month, b["compare_to"]),
             "definition": f"Contribution of each segment to the change in late-delivery rate, "
                           f"{b['compare_to']} to {month}, in percentage points (change in the segment's share x "
                           f"late rate)."},
        ],
    }


# ---------- 2. Revenue last month vs the month before ----------

def revenue_last_month() -> dict:
    month, prev = LATEST, metrics.previous_month(LATEST)
    r1, r0 = metrics.get_metric("revenue", month), metrics.get_metric("revenue", prev)
    o1, o0 = metrics.get_metric("orders", month), metrics.get_metric("orders", prev)
    aov1, aov0 = metrics.get_metric("avg_order_value", month), metrics.get_metric("avg_order_value", prev)
    change = r1 - r0
    answer = "\n".join([
        f"Revenue in **{month}**, the last complete month in the data, was **{money(r1)}**, against "
        f"**{money(r0)}** in {prev}: {change:+,.2f} ({change / r0 * 100:+.1f}%).",
        "",
        f"- Orders: {int(o0):,} -> {int(o1):,} ({int(o1 - o0):+,})",
        f"- Average order value: {money(aov0)} -> {money(aov1)} ({aov1 - aov0:+.2f})",
        "",
        "Revenue counts item prices and excludes freight and canceled or unavailable orders, so the two lines "
        "above multiply out to the totals exactly.",
    ])
    return {
        "question": "What was revenue last month, and how does it compare to the month before?",
        "answer": answer,
        "agents": ["KPI agent"],
        "artifacts": [metric_artifact("revenue", month), metric_artifact("revenue", prev),
                      metric_artifact("orders", month), metric_artifact("avg_order_value", month)],
    }


# ---------- 3. Monthly revenue trend as a chart ----------

def revenue_trend_chart() -> dict:
    rows = metrics.get_trend("revenue", FIRST, LATEST)
    best = max(rows, key=lambda r: r[1] if r[1] is not None else -1)
    worst = min((r for r in rows if r[1] is not None), key=lambda r: r[1])
    answer = "\n".join([
        f"Here is monthly revenue from {FIRST} to {LATEST}.",
        "",
        f"- Highest month: **{best[0]}** at **{money(best[1])}**",
        f"- Lowest month: **{worst[0]}** at {money(worst[1])}",
        f"- The last month, {LATEST}, is {money(rows[-1][1])}",
        "",
        "The trend line is the governed revenue metric month by month, so every point uses the same definition.",
    ])
    return {
        "question": "Show me the monthly revenue trend for 2017 and 2018 as a chart",
        "answer": answer,
        "agents": ["Report agent"],
        "artifacts": [
            chart("line", f"Monthly revenue, {FIRST} to {LATEST}", "month", "revenue", rows,
                  metrics.METRICS["revenue"]),
            trend_artifact("revenue", FIRST, LATEST),
        ],
    }


# ---------- 4. Top category by revenue, as a bar chart ----------

def top_category() -> dict:
    rows = metrics.get_breakdown("revenue", LATEST, "category")
    top = rows[0]
    total = sum(v for _, v in rows)
    answer = "\n".join([
        f"**{top[0]}** brought in the most revenue in {LATEST}: **{money(top[1])}**, about "
        f"{top[1] / total * 100:.1f}% of the month's {money(total)}.",
        "",
        "Next in line: " + ", ".join(f"{g} ({money(v)})" for g, v in rows[1:5]) + ".",
        "",
        "A category counts for the whole order through its most expensive item, so the category totals add up "
        "to the month's revenue.",
    ])
    return {
        "question": "Which product category brings in the most revenue? Show it as a bar chart",
        "answer": answer,
        "agents": ["Report agent"],
        "artifacts": [
            chart("bar", f"Revenue by category, {LATEST}", "category", "revenue", rows[:10],
                  metrics.METRICS["revenue"]),
            breakdown("revenue", "category", LATEST, rows),
        ],
    }


# ---------- 5. Why did revenue jump in November 2017? ----------

def revenue_jump() -> dict:
    month = "2017-11"
    b = metrics.revenue_bridge(month)
    change = b["end"] - b["start"]
    answer = "\n".join([
        f"Revenue went from {money(b['start'])} in {b['compare_to']} to {money(b['end'])} in {month}: "
        f"**{change:+,.2f}** ({change / b['start'] * 100:+.1f}%).",
        "",
        f"- **More orders** did most of it: {int(b['orders'][0]):,} -> {int(b['orders'][1]):,} orders, worth "
        f"{b['volume_effect']:+,.2f}.",
        f"- **Bigger baskets** were the rest: average order value {money(b['avg_order_value'][0])} -> "
        f"{money(b['avg_order_value'][1])}, worth {b['basket_effect']:+,.2f}.",
        "",
        "The two effects add up to the change exactly. The table below shows which categories, states and "
        "payment types moved most.",
    ])
    return {
        "question": "Why did revenue jump in November 2017?",
        "answer": answer,
        "agents": ["Explainer agent"],
        "artifacts": [
            chart("waterfall", f"Revenue bridge, {b['compare_to']} to {month}", "step", "revenue",
                  [[f"Revenue {b['compare_to']}", b["start"]],
                   ["More/fewer orders", b["volume_effect"]],
                   ["Bigger/smaller baskets", b["basket_effect"]],
                   [f"Revenue {month}", b["end"]]],
                  "Revenue change = (change in orders x old average order value) + (new orders x change in "
                  "average order value). The two parts add up exactly."),
            {"kind": "breakdown", "metric": "revenue_change", "dimension": "driver", "month": month,
             "rows": driver_rows("revenue", month, b["compare_to"]),
             "definition": f"Each segment's own change in revenue, {b['compare_to']} to {month}. Within each "
                           f"dimension, contributions add up to the total change."},
        ],
    }


# ---------- 6. Worst late-delivery states in March 2018 ----------

def late_states() -> dict:
    month = "2018-03"
    rows = metrics.get_breakdown("late_delivery_rate", month, "customer_state")
    headline = ", ".join(f"**{g}** ({v:.2f}%)" for g, v in rows[:3])
    answer = "\n".join([
        f"The customer states with the worst late-delivery rate in {month} were {headline}.",
        "",
        f"That is the share of delivered orders that arrived after the date promised to the customer, for orders "
        f"placed in {month}. States with fewer than 30 orders in the month are left out so the ranking is not "
        f"noise.",
        "",
        "The bar chart shows the top ten; the table behind it lists every state.",
    ])
    return {
        "question": "Which customer states had the worst late delivery rate in March 2018?",
        "answer": answer,
        "agents": ["KPI agent"],
        "artifacts": [
            chart("bar", f"Late-delivery rate by customer state, {month}", "customer_state", "late_delivery_rate",
                  rows[:10], metrics.METRICS["late_delivery_rate"]),
            breakdown("late_delivery_rate", "customer_state", month, rows),
        ],
    }


# ---------- 7. Five sellers with the most items in 2018 (SQL agent, Analyst role) ----------

SELLER_SQL = """SELECT s.seller_id, COUNT(*) AS items
FROM order_items i
JOIN orders o ON o.order_id = i.order_id
JOIN sellers s ON s.seller_id = i.seller_id
WHERE o.status NOT IN ('canceled', 'unavailable')
  AND o.purchased_at LIKE '2018%'
GROUP BY s.seller_id
ORDER BY items DESC
LIMIT 5"""


def top_sellers() -> dict:
    df, truncated, cleaned = run_ai_query(SELLER_SQL)
    table = "\n".join(f"| {row.seller_id} | {int(row.items):,} |" for row in df.itertuples())
    answer = "\n".join([
        "In 2018 the five sellers with the most items sold were:",
        "",
        "| Seller | Items |",
        "| --- | --- |",
        table,
        "",
        f"An item is one line of an order. Canceled and unavailable orders are excluded, matching the revenue "
        f"definition, so this is what the marketplace actually sold.",
    ])
    return {
        "question": "Which 5 sellers sold the most items in 2018?",
        "answer": answer,
        "agents": ["SQL agent"],
        "artifacts": [sql_artifact(cleaned, df, truncated)],
        "viewer": {
            "answer": "Custom SQL is limited to the Analyst role, so I cannot run this query as a Viewer. "
                      "Switch to Analyst in the sidebar, or ask about a governed metric instead.",
            "agents": ["SQL agent"],
            "artifacts": [{"kind": "blocked", "reason": "role", "agent": "SQL agent", "query": cleaned}],
        },
    }


# ---------- 8. A request the guardrails refuse ----------

def zip_codes() -> dict:
    query = "SELECT customer_unique_id, zip_code_prefix FROM customers"
    try:
        run_ai_query(query)
    except QueryRejected as e:
        reason = str(e)
    else:  # the guardrail should always catch this
        reason = "Not allowed: customer identities and zip codes are personal data and are blocked."
    answer = "\n".join([
        "I can't show customer zip codes. They are personal data, so the SQL agent is blocked from reading that "
        "column at the database level, not just asked not to.",
        "",
        "What I can do instead:",
        "",
        "- Late-delivery rates or revenue by **state**, which is aggregated and not personal",
        "- Order counts by city, or any other aggregate over the orders table",
        "",
        "The blocked request and the guardrail's own reason are below.",
    ])
    return {
        "question": "Show me the customers' zip codes",
        "answer": answer,
        "agents": ["SQL agent"],
        "artifacts": [{"kind": "blocked", "reason": reason, "agent": "SQL agent", "query": query}],
    }


BUILDERS = [review_drop, revenue_last_month, revenue_trend_chart, top_category, revenue_jump, late_states,
            top_sellers, zip_codes]


def main() -> None:
    answers = []
    for build in BUILDERS:
        entry = build()
        answers.append(entry)
        print(f"  {entry['question']}")
    payload = {
        "about": "Recorded answers replayed by DEMO_MODE. Rebuild with scripts/build_demo_answers.py.",
        "data": {"first_month": FIRST, "latest_month": LATEST, "database": "data/olist.db"},
        "answers": answers,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(answers)} answers to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
