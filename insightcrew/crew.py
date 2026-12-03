"""
The crew: a supervisor that routes each question to one of four specialist agents.

    Supervisor ──▶ KPI agent       (governed metrics: revenue, orders, late deliveries, review scores...)
               ├─▶ SQL agent       (ad-hoc questions, guarded read-only SQL; Analyst role only)
               ├─▶ Report agent    (charts + a short written summary)
               └─▶ Explainer agent (why a number moved: exact bridges + the segments behind it)
"""
import operator
from typing import Annotated, NotRequired

from langchain.agents import AgentState, create_agent
from langchain.tools import ToolRuntime, tool
from langchain_core.messages import HumanMessage, ToolMessage
from langgraph.types import Command

from insightcrew.metrics import FIRST_MONTH, LATEST_MONTH
from insightcrew.models import model, resilience_middleware, specialist_model
from insightcrew.tools import EXPLAINER_TOOLS, KPI_TOOLS, REPORT_TOOLS, SQL_TOOLS

DATA_NOTE = (
    f"The data covers {FIRST_MONTH} to {LATEST_MONTH}; {LATEST_MONTH} is the latest complete month. "
    f"'Last month', 'this month', 'now', 'currently' and 'right now' ALL mean {LATEST_MONTH} - never the month "
    f"before it. Months are written YYYY-MM."
)
NUMBERS_RULE = (
    "Only state numbers that a tool returned - never estimate or invent a number. "
    "Money is in Brazilian reais: format it as R$ with thousands separators, and round to 2 decimals at most."
)


class CrewState(AgentState):
    role: NotRequired[str]                              # "analyst" or "viewer"
    artifacts: Annotated[list, operator.add]            # metrics, SQL and charts behind the answers


class RoleState(AgentState):
    role: NotRequired[str]


SUPERVISOR_PROMPT = (
    "You are InsightCrew, the analytics assistant of Olist, a Brazilian e-commerce marketplace that connects "
    "small sellers to customers. The data is real (about 100k orders). You lead four specialist agents and decide "
    "who answers:\n"
    "- ask_kpi_agent: standard business metrics (revenue, orders, average order value, customers, cancellations, "
    "late delivery rate, delivery days, review scores, freight share, active sellers), INCLUDING which product "
    "category, customer state, seller state or payment type is highest or lowest for one of those metrics - the "
    "KPI agent has governed breakdowns for that, so prefer it over SQL.\n"
    "- ask_report_agent: anything the user wants to SEE: charts, graphs, trends, visual comparisons.\n"
    "- ask_explainer_agent: WHY revenue or review scores changed (why did revenue jump, why did ratings drop, "
    "what drove it, a waterfall / bridge).\n"
    "- ask_sql_agent: ONLY questions the standard metrics and breakdowns cannot answer (specific products or "
    "sellers, cities, review comments, installments, custom filters and rankings).\n"
    "Always call a specialist before answering a data question - never answer from your own knowledge, and never "
    "say you are 'still working on it'. You may call more than one specialist if the question has several parts. "
    "Then give the user a clear, concise answer based only on what the specialists returned. "
    "If a question is not about Olist's marketplace data, politely say what you can help with. "
    f"{DATA_NOTE}"
)



def _run_specialist(agent, question: str, runtime: ToolRuntime, label: str) -> Command:
    """Run a specialist agent and pass its answer AND its artifacts back to the supervisor."""
    payload = {"messages": [HumanMessage(content=question)]}
    if label == "SQL agent":
        payload["role"] = runtime.state.get("role", "analyst")
    result = agent.invoke(payload)
    artifacts = []
    for m in result["messages"]:
        if not isinstance(m, ToolMessage):
            continue
        found = getattr(m, "artifact", None)
        for item in (found if isinstance(found, list) else [found]):
            if isinstance(item, dict):
                artifacts.append({**item, "agent": label})
    answer = result["messages"][-1].text
    return Command(update={
        "messages": [ToolMessage(content=answer, tool_call_id=runtime.tool_call_id)],
        "artifacts": artifacts,
    })


def build_crew(supervisor_llm=None, kpi_llm=None, sql_llm=None, report_llm=None, explainer_llm=None,
               middleware=None):
    """Build the whole crew. Tests pass fake models here; the app uses the real ones."""
    mw = resilience_middleware if middleware is None else (lambda: list(middleware))

    kpi_agent = create_agent(
        kpi_llm or specialist_model,
        tools=KPI_TOOLS,
        name="kpi_agent",
        middleware=mw(),
        system_prompt=(
            "You are the KPI analyst of Olist, a Brazilian e-commerce marketplace. You answer questions about the "
            "company's governed business metrics using ONLY your tools. If you are not sure which metric fits, call "
            f"list_metrics. {DATA_NOTE} {NUMBERS_RULE} Mention the metric definition briefly when it helps."
        ),
    )
    sql_agent = create_agent(
        sql_llm or specialist_model,
        tools=SQL_TOOLS,
        name="sql_agent",
        state_schema=RoleState,
        middleware=mw(),
        system_prompt=(
            "You are the SQL analyst of Olist. You answer questions that the standard metrics cannot, by writing "
            "ONE read-only SQLite SELECT query at a time. Call describe_database first. Never select customer_unique_id "
            "or zip codes (personal data) and never use SELECT *. If a query is refused or fails, read the reason, fix the query and try again (at most "
            f"3 attempts). {DATA_NOTE} {NUMBERS_RULE} End with one sentence explaining how you calculated the answer."
        ),
    )
    report_agent = create_agent(
        report_llm or specialist_model,
        tools=REPORT_TOOLS,
        name="report_agent",
        middleware=mw(),
        system_prompt=(
            "You are the reporting analyst of Olist. When asked for a chart, trend or comparison, create the "
            "right chart with your tools (line for trends over time, bar for comparisons between groups), then write "
            f"a short summary of 2-4 bullet points with the key insight. {DATA_NOTE} {NUMBERS_RULE}"
        ),
    )

    explainer_agent = create_agent(
        explainer_llm or specialist_model,
        tools=EXPLAINER_TOOLS,
        name="explainer_agent",
        middleware=mw(),
        system_prompt=(
            "You are the diagnostic analyst of Olist. When asked WHY revenue changed, call explain_revenue_change "
            "for that month; when asked why review scores or customer satisfaction changed, call explain_review_change. "
            "If the user names a comparison month, pass it as compare_to (default: the month before). Explain in 3-5 "
            "short bullet points: how much the number changed, which part of the bridge drove it (more orders vs "
            "bigger baskets; late deliveries vs ratings), and which segments (category, customer state, seller state, "
            "payment type) contributed most. Lead with the biggest driver. Use get_metric_trend or "
            "get_metric_breakdown for extra context. "
            f"{DATA_NOTE} {NUMBERS_RULE}"
        ),
    )

    @tool
    def ask_kpi_agent(question: str, runtime: ToolRuntime) -> Command:
        """Ask the KPI agent: standard marketplace metrics such as revenue, orders, average order value, customers,
        repeat customer rate, cancellation rate, late delivery rate, delivery days, review scores, freight share and
        active sellers - for a month, over a period, or split by category, customer state, seller state or payment
        type."""
        return _run_specialist(kpi_agent, question, runtime, "KPI agent")

    @tool
    def ask_sql_agent(question: str, runtime: ToolRuntime) -> Command:
        """Ask the SQL agent: specific questions the standard metrics cannot answer, e.g. top products or sellers,
        cities, review comments, installments, custom filters or rankings."""
        if runtime.state.get("role", "analyst") != "analyst":
            return Command(update={"messages": [ToolMessage(
                content="Not available: custom SQL questions are limited to the Analyst role. "
                        "Viewers can ask about the standard business metrics and charts.",
                tool_call_id=runtime.tool_call_id)],
                "artifacts": [{"kind": "blocked", "reason": "role", "agent": "SQL agent"}]})
        return _run_specialist(sql_agent, question, runtime, "SQL agent")

    @tool
    def ask_report_agent(question: str, runtime: ToolRuntime) -> Command:
        """Ask the Report agent: whenever the user wants a chart, graph, visual, trend over time or a comparison
        between groups, plus a short written summary."""
        return _run_specialist(report_agent, question, runtime, "Report agent")

    @tool
    def ask_explainer_agent(question: str, runtime: ToolRuntime) -> Command:
        """Ask the Explainer agent: WHY revenue or the average review score went up or down in a month, what drove
        the change, and a bridge / waterfall that splits it into its causes."""
        return _run_specialist(explainer_agent, question, runtime, "Explainer agent")

    return create_agent(
        supervisor_llm or model,
        tools=[ask_kpi_agent, ask_sql_agent, ask_report_agent, ask_explainer_agent],
        name="insightcrew",
        state_schema=CrewState,
        middleware=mw(),
        system_prompt=SUPERVISOR_PROMPT,
    )


# The graph LangGraph Studio loads (see langgraph.json). The app compiles its own copy with memory.
graph = build_crew()
