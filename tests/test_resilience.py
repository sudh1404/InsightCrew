"""A bad response from the free model is retried, then handed to the backup model."""
from langchain.agents.middleware import ModelFallbackMiddleware, ModelRetryMiddleware
from langchain_core.messages import AIMessage, HumanMessage

from insightcrew.crew import build_crew
from tests.conftest import ScriptedModel

GROQ_ERROR = RuntimeError("tool call validation failed")


def test_one_bad_response_is_retried():
    supervisor = ScriptedModel(script=[GROQ_ERROR, AIMessage(content="Hello! Ask me about Olist's marketplace data.")])
    graph = build_crew(supervisor_llm=supervisor,
                       middleware=[ModelRetryMiddleware(max_retries=2, on_failure="error", initial_delay=0.01)])
    result = graph.invoke({"messages": [HumanMessage(content="hi")], "artifacts": []})
    assert result["messages"][-1].content.startswith("Hello!")
    assert supervisor.calls == 2


def test_backup_model_answers_when_main_model_keeps_failing():
    supervisor = ScriptedModel(script=[GROQ_ERROR])
    backup = ScriptedModel(script=[AIMessage(content="Answered by the backup model.")])
    graph = build_crew(supervisor_llm=supervisor, middleware=[
        ModelFallbackMiddleware(backup),
        ModelRetryMiddleware(max_retries=1, on_failure="error", initial_delay=0.01),
    ])
    result = graph.invoke({"messages": [HumanMessage(content="hi")], "artifacts": []})
    assert result["messages"][-1].content == "Answered by the backup model."
