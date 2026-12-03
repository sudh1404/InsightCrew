"""The chat glue: answers, which agents were used, artifacts per question, memory across turns, errors."""
from langchain_core.messages import AIMessage

from insightcrew.chat import ask, build_app_graph
from tests.conftest import ScriptedModel, call


def test_answer_agents_and_artifacts_for_one_question():
    supervisor = ScriptedModel(script=[call("ask_kpi_agent", question="late deliveries"), AIMessage(content="6.19% of orders were late.")])
    kpi = ScriptedModel(script=[call("get_metric_value", metric="late_delivery_rate", month="2018-08"),
                                AIMessage(content="6.19%")])
    graph = build_app_graph(supervisor_llm=supervisor, kpi_llm=kpi, middleware=[])

    result = ask(graph, "t1", "How many deliveries were late last month?")

    assert result["answer"] == "6.19% of orders were late."
    assert result["agents"] == ["KPI agent"]
    assert [a["kind"] for a in result["artifacts"]] == ["metric"]


def test_second_question_only_returns_its_own_artifacts():
    supervisor = ScriptedModel(script=[
        call("ask_kpi_agent", "a", question="revenue"), AIMessage(content="first"),
        call("ask_kpi_agent", "b", question="orders"), AIMessage(content="second")])
    kpi = ScriptedModel(script=[
        call("get_metric_value", "k1", metric="revenue"), AIMessage(content="x"),
        call("get_metric_value", "k2", metric="orders"), AIMessage(content="y")])
    graph = build_app_graph(supervisor_llm=supervisor, kpi_llm=kpi, middleware=[])

    ask(graph, "t2", "Revenue?")
    second = ask(graph, "t2", "And orders?")

    assert second["answer"] == "second"
    assert [a["metric"] for a in second["artifacts"]] == ["orders"]


def test_errors_become_a_friendly_message():
    supervisor = ScriptedModel(script=[RuntimeError("rate limit")])
    graph = build_app_graph(supervisor_llm=supervisor, middleware=[])
    result = ask(graph, "t3", "hi")
    assert result["answer"].startswith("Sorry, something went wrong")
    assert result["error"] == "rate limit"
