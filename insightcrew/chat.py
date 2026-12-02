"""Glue between the chat app and the crew (kept separate so it can be tested without a browser)."""
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from insightcrew.crew import build_crew

AGENT_LABELS = {"ask_kpi_agent": "KPI agent", "ask_sql_agent": "SQL agent", "ask_report_agent": "Report agent",
                "ask_explainer_agent": "Explainer agent"}


def build_app_graph(**kwargs):
    """The crew with conversation memory (a checkpointer), so follow-up questions work."""
    crew = build_crew(**kwargs)
    return crew.builder.compile(checkpointer=InMemorySaver(), name="insightcrew")


def _text(message) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    return "".join(part.get("text", "") for part in content if isinstance(part, dict))


def ask(graph, thread_id: str, question: str, role: str = "analyst") -> dict:
    """Send one question. Returns the answer plus everything the app shows around it."""
    config = {"configurable": {"thread_id": thread_id}}
    state = graph.get_state(config)
    before_messages = len(state.values.get("messages", [])) if state.values else 0
    before_artifacts = len(state.values.get("artifacts", [])) if state.values else 0

    try:
        graph.invoke({"messages": [HumanMessage(content=question)], "role": role}, config)
    except Exception as e:
        return {"answer": f"Sorry, something went wrong ({type(e).__name__}). Please try again in a minute.",
                "agents": [], "artifacts": [], "error": str(e)}

    values = graph.get_state(config).values
    new_messages = values.get("messages", [])[before_messages:]
    agents = []
    for m in new_messages:
        if isinstance(m, AIMessage):
            for tool_call in m.tool_calls or []:
                label = AGENT_LABELS.get(tool_call["name"])
                if label and label not in agents:
                    agents.append(label)
    finals = [m for m in new_messages if isinstance(m, AIMessage) and not m.tool_calls and _text(m).strip()]
    return {
        "answer": _text(finals[-1]) if finals else "(no answer)",
        "agents": agents,
        "artifacts": values.get("artifacts", [])[before_artifacts:],
        "error": None,
    }
