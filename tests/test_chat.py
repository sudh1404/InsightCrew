"""The chat glue: answers, which agents were used, artifacts per question, memory across turns, errors."""
from langchain_core.messages import AIMessage

from insightcrew.chat import ask, build_app_graph
from tests.conftest import ScriptedModel, call


def test_answer_agents_and_artifacts_for_one_question():
    supervisor = ScriptedModel(script=[call("ask_kpi_agent", question="churn"), AIMessage(content="Churn was 3.94%.")])
    kpi = ScriptedModel(script=[call("get_metric_value", metric="customer_churn_rate", month="2026-11"),
                                AIMessage(content="3.94%")])
    graph = build_app_graph(supervisor_llm=supervisor, kpi_llm=kpi, middleware=[])

    result = ask(graph, "t1", "What was churn last month?")

    assert result["answer"] == "Churn was 3.94%."
    assert result["agents"] == ["KPI agent"]
    assert [a["kind"] for a in result["artifacts"]] == ["metric"]


def test_second_question_only_returns_its_own_artifacts():
    supervisor = ScriptedModel(script=[
        call("ask_kpi_agent", "a", question="mrr"), AIMessage(content="first"),
        call("ask_kpi_agent", "b", question="arr"), AIMessage(content="second")])
    kpi = ScriptedModel(script=[
        call("get_metric_value", "k1", metric="mrr"), AIMessage(content="x"),
        call("get_metric_value", "k2", metric="arr"), AIMessage(content="y")])
    graph = build_app_graph(supervisor_llm=supervisor, kpi_llm=kpi, middleware=[])

    ask(graph, "t2", "MRR?")
    second = ask(graph, "t2", "And ARR?")

    assert second["answer"] == "second"
    assert [a["metric"] for a in second["artifacts"]] == ["arr"]


def test_errors_become_a_friendly_message():
    supervisor = ScriptedModel(script=[RuntimeError("rate limit")])
    graph = build_app_graph(supervisor_llm=supervisor, middleware=[])
    result = ask(graph, "t3", "hi")
    assert result["answer"].startswith("Sorry, something went wrong")
    assert result["error"] == "rate limit"
