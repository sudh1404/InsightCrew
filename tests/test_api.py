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
    assert [k["key"] for k in data["kpis"]] == ["mrr", "active_customers", "customer_churn_rate", "arpa"]
    mrr = data["kpis"][0]
    assert mrr["value"] == metrics.get_metric("mrr", metrics.LATEST_MONTH)
    assert mrr["previous"] == metrics.get_metric("mrr", data["previous_month"])
    assert mrr["trend"][-1] == {"month": metrics.LATEST_MONTH, "value": mrr["value"]}
    assert len(data["examples"]) > 0


def test_chat_returns_answer_agents_and_artifacts(monkeypatch):
    supervisor = ScriptedModel(script=[call("ask_kpi_agent", question="churn"), AIMessage(content="Churn was 3.94%.")])
    kpi = ScriptedModel(script=[call("get_metric_value", metric="customer_churn_rate", month="2026-11"),
                                AIMessage(content="3.94%")])
    graph = build_app_graph(supervisor_llm=supervisor, kpi_llm=kpi, middleware=[])
    monkeypatch.setattr(server, "get_graph", lambda: graph)

    res = client.post("/api/chat", json={"thread_id": "api-1", "question": "Churn last month?", "role": "viewer"})

    assert res.status_code == 200
    body = res.json()
    assert body["answer"] == "Churn was 3.94%."
    assert body["agents"] == ["KPI agent"]
    assert body["artifacts"][0]["kind"] == "metric"


def test_chat_rejects_unknown_role_and_empty_question():
    assert client.post("/api/chat", json={"thread_id": "x", "question": "hi", "role": "admin"}).status_code == 422
    assert client.post("/api/chat", json={"thread_id": "x", "question": ""}).status_code == 422
