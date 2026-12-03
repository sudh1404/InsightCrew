"""The web API the React app talks to: overview KPIs and the chat endpoint (with a scripted crew)."""
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

import api.main as server
from insightcrew import metrics
from insightcrew.chat import build_app_graph
from tests.conftest import ScriptedModel, call

client = TestClient(server.app)


def test_overview_has_headline_kpis_with_previous_month_and_trend():
    data = client.get("/api/overview").json()

    assert data["latest_month"] == metrics.LATEST_MONTH
    assert [k["key"] for k in data["kpis"]] == ["revenue", "orders", "late_delivery_rate", "avg_review_score"]
    revenue = data["kpis"][0]
    assert revenue["value"] == metrics.get_metric("revenue", metrics.LATEST_MONTH)
    assert revenue["previous"] == metrics.get_metric("revenue", data["previous_month"])
    assert revenue["trend"][-1] == {"month": metrics.LATEST_MONTH, "value": revenue["value"]}
    assert data["company"] == "Olist"
    assert len(data["examples"]) > 0


def test_chat_returns_answer_agents_and_artifacts(monkeypatch):
    supervisor = ScriptedModel(script=[call("ask_kpi_agent", question="late deliveries"), AIMessage(content="6.19% of orders were late.")])
    kpi = ScriptedModel(script=[call("get_metric_value", metric="late_delivery_rate", month="2018-08"),
                                AIMessage(content="6.19%")])
    graph = build_app_graph(supervisor_llm=supervisor, kpi_llm=kpi, middleware=[])
    monkeypatch.setattr(server, "get_graph", lambda: graph)

    res = client.post("/api/chat", json={"thread_id": "api-1", "question": "How many deliveries were late last month?", "role": "viewer"})

    assert res.status_code == 200
    body = res.json()
    assert body["answer"] == "6.19% of orders were late."
    assert body["agents"] == ["KPI agent"]
    assert body["artifacts"][0]["kind"] == "metric"


def test_chat_rejects_unknown_role_and_empty_question():
    assert client.post("/api/chat", json={"thread_id": "x", "question": "hi", "role": "admin"}).status_code == 422
    assert client.post("/api/chat", json={"thread_id": "x", "question": ""}).status_code == 422
