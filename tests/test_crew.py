"""The crew end to end, with scripted fake models: routing, artifacts and role-based access."""
from langchain_core.messages import AIMessage, HumanMessage

from insightcrew.crew import build_crew
from insightcrew.metrics import get_metric
from tests.conftest import ScriptedModel, call


def run(graph, text, role="analyst"):
    return graph.invoke({"messages": [HumanMessage(content=text)], "role": role, "artifacts": []})


def test_metric_question_goes_to_kpi_agent_and_returns_the_governed_number():
    supervisor = ScriptedModel(script=[call("ask_kpi_agent", question="MRR in 2026-11"),
                                       AIMessage(content="MRR was $1,189,104.20")])
    kpi = ScriptedModel(script=[call("get_metric_value", metric="mrr", month="2026-11"),
                                AIMessage(content="MRR for 2026-11 is $1,189,104.20")])
    graph = build_crew(supervisor_llm=supervisor, kpi_llm=kpi, middleware=[])

    result = run(graph, "What was MRR last month?")

    metric = [a for a in result["artifacts"] if a["kind"] == "metric"][0]
    assert metric["agent"] == "KPI agent"
    assert metric["value"] == get_metric("mrr", "2026-11")
    assert result["messages"][-1].content == "MRR was $1,189,104.20"


def test_chart_request_goes_to_report_agent_and_produces_a_chart():
    supervisor = ScriptedModel(script=[call("ask_report_agent", question="MRR trend 2026"),
                                       AIMessage(content="Here is the chart.")])
    report = ScriptedModel(script=[call("chart_metric_trend", metric="mrr", start_month="2026-01",
                                        end_month="2026-11", title="MRR in 2026"),
                                   AIMessage(content="- MRR grew every month")])
    graph = build_crew(supervisor_llm=supervisor, report_llm=report, middleware=[])

    result = run(graph, "Show me MRR this year")

    chart = [a for a in result["artifacts"] if a["kind"] == "chart"][0]
    assert chart["chart_type"] == "line" and len(chart["rows"]) == 11
    assert chart["agent"] == "Report agent"


def test_sql_agent_query_is_recorded_for_transparency():
    supervisor = ScriptedModel(script=[call("ask_sql_agent", question="ticket categories"),
                                       AIMessage(content="Bugs are the top category.")])
    sql = ScriptedModel(script=[
        call("run_sql", query="SELECT category, COUNT(*) AS n FROM support_tickets GROUP BY category ORDER BY n DESC"),
        AIMessage(content="Top category: ...")])
    graph = build_crew(supervisor_llm=supervisor, sql_llm=sql, middleware=[])

    result = run(graph, "Which ticket category is most common?")

    recorded = [a for a in result["artifacts"] if a["kind"] == "sql"][0]
    assert recorded["query"].startswith("SELECT category")
    assert recorded["row_count"] == 6


def test_viewer_cannot_use_the_sql_agent():
    supervisor = ScriptedModel(script=[call("ask_sql_agent", question="list companies"),
                                       AIMessage(content="That needs the Analyst role.")])
    sql = ScriptedModel(script=[AIMessage(content="should never run")])
    graph = build_crew(supervisor_llm=supervisor, sql_llm=sql, middleware=[])

    result = run(graph, "List our biggest customers", role="viewer")

    assert sql.calls == 0
    assert any(a["kind"] == "blocked" and a["reason"] == "role" for a in result["artifacts"])


def test_ai_asking_for_personal_data_is_refused_and_recorded():
    supervisor = ScriptedModel(script=[call("ask_sql_agent", question="emails"),
                                       AIMessage(content="I can't share contact emails.")])
    sql = ScriptedModel(script=[call("run_sql", query="SELECT company_name, contact_email FROM customers"),
                                AIMessage(content="Contact emails are personal data and are blocked.")])
    graph = build_crew(supervisor_llm=supervisor, sql_llm=sql, middleware=[])

    result = run(graph, "Give me all customer emails")

    blocked = [a for a in result["artifacts"] if a["kind"] == "blocked"][0]
    assert "personal data" in blocked["reason"]


def test_why_question_goes_to_explainer_with_waterfall_and_drivers():
    supervisor = ScriptedModel(script=[call("ask_explainer_agent", question="Why did MRR drop in 2026-10?"),
                                       AIMessage(content="Churn from paid search drove the drop.")])
    explainer = ScriptedModel(script=[call("explain_mrr_change", "e1", month="2026-10"),
                                      call("get_mrr_bridge", "e2", month="2026-10"),
                                      AIMessage(content="Paid search churn")])
    graph = build_crew(supervisor_llm=supervisor, explainer_llm=explainer, middleware=[])

    result = run(graph, "Why did MRR drop in October?")

    waterfall = [a for a in result["artifacts"] if a.get("chart_type") == "waterfall"][0]
    assert waterfall["agent"] == "Explainer agent"
    assert waterfall["rows"][0][0].startswith("Start") and waterfall["rows"][-1][0].startswith("End")
    drivers = [a for a in result["artifacts"] if a["kind"] == "breakdown"][0]
    assert drivers["rows"][0][0] == "acquisition_channel: paid_search"
