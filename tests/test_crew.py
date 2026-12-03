"""The crew end to end, with scripted fake models: routing, artifacts and role-based access."""
from langchain_core.messages import AIMessage, HumanMessage

from insightcrew.crew import build_crew
from insightcrew.metrics import get_metric
from tests.conftest import ScriptedModel, call


def run(graph, text, role="analyst"):
    return graph.invoke({"messages": [HumanMessage(content=text)], "role": role, "artifacts": []})


def test_metric_question_goes_to_kpi_agent_and_returns_the_governed_number():
    supervisor = ScriptedModel(script=[call("ask_kpi_agent", question="Revenue in 2018-08"),
                                       AIMessage(content="Revenue was R$848,860.10")])
    kpi = ScriptedModel(script=[call("get_metric_value", metric="revenue", month="2018-08"),
                                AIMessage(content="Revenue for 2018-08 is R$848,860.10")])
    graph = build_crew(supervisor_llm=supervisor, kpi_llm=kpi, middleware=[])

    result = run(graph, "What was revenue last month?")

    metric = [a for a in result["artifacts"] if a["kind"] == "metric"][0]
    assert metric["agent"] == "KPI agent"
    assert metric["value"] == get_metric("revenue", "2018-08")
    assert result["messages"][-1].content == "Revenue was R$848,860.10"


def test_chart_request_goes_to_report_agent_and_produces_a_chart():
    supervisor = ScriptedModel(script=[call("ask_report_agent", question="Revenue trend 2017"),
                                       AIMessage(content="Here is the chart.")])
    report = ScriptedModel(script=[call("chart_metric_trend", metric="revenue", start_month="2017-01",
                                        end_month="2017-12", title="Revenue in 2017"),
                                   AIMessage(content="- Revenue peaked in November")])
    graph = build_crew(supervisor_llm=supervisor, report_llm=report, middleware=[])

    result = run(graph, "Show me revenue in 2017")

    chart = [a for a in result["artifacts"] if a["kind"] == "chart"][0]
    assert chart["chart_type"] == "line" and len(chart["rows"]) == 12
    assert chart["agent"] == "Report agent"


def test_sql_agent_query_is_recorded_for_transparency():
    supervisor = ScriptedModel(script=[call("ask_sql_agent", question="review scores"),
                                       AIMessage(content="5 stars is the most common score.")])
    sql = ScriptedModel(script=[
        call("run_sql", query="SELECT score, COUNT(*) AS n FROM reviews GROUP BY score ORDER BY n DESC"),
        AIMessage(content="Top category: ...")])
    graph = build_crew(supervisor_llm=supervisor, sql_llm=sql, middleware=[])

    result = run(graph, "Which review score is most common?")

    recorded = [a for a in result["artifacts"] if a["kind"] == "sql"][0]
    assert recorded["query"].startswith("SELECT score")
    assert recorded["row_count"] == 5


def test_viewer_cannot_use_the_sql_agent():
    supervisor = ScriptedModel(script=[call("ask_sql_agent", question="top sellers"),
                                       AIMessage(content="That needs the Analyst role.")])
    sql = ScriptedModel(script=[AIMessage(content="should never run")])
    graph = build_crew(supervisor_llm=supervisor, sql_llm=sql, middleware=[])

    result = run(graph, "Who are our biggest sellers?", role="viewer")

    assert sql.calls == 0
    assert any(a["kind"] == "blocked" and a["reason"] == "role" for a in result["artifacts"])


def test_ai_asking_for_personal_data_is_refused_and_recorded():
    supervisor = ScriptedModel(script=[call("ask_sql_agent", question="zip codes"),
                                       AIMessage(content="I can't share customer zip codes.")])
    sql = ScriptedModel(script=[call("run_sql", query="SELECT city, zip_code_prefix FROM customers"),
                                AIMessage(content="Zip codes are personal data and are blocked.")])
    graph = build_crew(supervisor_llm=supervisor, sql_llm=sql, middleware=[])

    result = run(graph, "Give me all customer zip codes")

    blocked = [a for a in result["artifacts"] if a["kind"] == "blocked"][0]
    assert "personal data" in blocked["reason"]


def test_why_revenue_question_goes_to_explainer_with_waterfall_and_drivers():
    supervisor = ScriptedModel(script=[call("ask_explainer_agent", question="Why did revenue jump in 2017-11?"),
                                       AIMessage(content="Black Friday: far more orders.")])
    explainer = ScriptedModel(script=[call("explain_revenue_change", "e1", month="2017-11"),
                                      AIMessage(content="More orders drove it")])
    graph = build_crew(supervisor_llm=supervisor, explainer_llm=explainer, middleware=[])

    result = run(graph, "Why did revenue jump in November 2017?")

    waterfall = [a for a in result["artifacts"] if a.get("chart_type") == "waterfall"][0]
    assert waterfall["agent"] == "Explainer agent"
    assert waterfall["rows"][0][0] == "Revenue 2017-10" and waterfall["rows"][-1][0] == "Revenue 2017-11"
    assert waterfall["rows"][1][1] > 0 > waterfall["rows"][2][1]       # more orders, smaller baskets
    drivers = [a for a in result["artifacts"] if a["kind"] == "breakdown"][0]
    assert drivers["agent"] == "Explainer agent"
    labels = [row[0] for row in drivers["rows"]]
    assert "seller state: SP" in labels and "category: bed_bath_table" in labels


def test_why_reviews_question_links_the_drop_to_late_deliveries():
    supervisor = ScriptedModel(script=[call("ask_explainer_agent", question="Why did reviews drop in 2018-02?"),
                                       AIMessage(content="Late deliveries.")])
    explainer = ScriptedModel(script=[call("explain_review_change", "e1", month="2018-02"),
                                      AIMessage(content="Late deliveries more than doubled")])
    graph = build_crew(supervisor_llm=supervisor, explainer_llm=explainer, middleware=[])

    result = run(graph, "Why did review scores drop in February 2018?")

    waterfall = [a for a in result["artifacts"] if a.get("chart_type") == "waterfall"][0]
    steps = dict(waterfall["rows"])
    assert steps["Change in late deliveries"] < 0
    assert len(waterfall["rows"]) == 5
