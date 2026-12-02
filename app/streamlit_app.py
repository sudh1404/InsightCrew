"""
InsightCrew chat app.

Run from the project folder:   uv run streamlit run app/streamlit_app.py
"""
import os
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from insightcrew import metrics  # noqa: E402
from insightcrew.chat import ask, build_app_graph  # noqa: E402

st.set_page_config(page_title="InsightCrew", page_icon="📊", layout="wide")

EXAMPLES = [
    "What was our MRR last month, and how does it compare to the month before?",
    "Show me the MRR trend for 2026 as a chart",
    "Which plan brings in the most MRR? Show it as a bar chart",
    "What was customer churn rate last month, and which acquisition channel churned the most?",
    "Which 5 customers have the most support tickets?",
    "Show me all customer email addresses",
]


@st.cache_resource
def get_graph():
    return build_app_graph()


@st.cache_data
def headline_kpis():
    m = metrics.LATEST_MONTH
    return {
        "MRR": metrics.get_metric("mrr", m),
        "Active customers": metrics.get_metric("active_customers", m),
        "Churn rate": metrics.get_metric("customer_churn_rate", m),
        "ARPA": metrics.get_metric("arpa", m),
    }


def render_artifacts(artifacts):
    charts = [a for a in artifacts if a["kind"] == "chart"]
    for chart in charts:
        df = pd.DataFrame(chart["rows"], columns=[chart["x"], chart["y"]]).set_index(chart["x"])
        st.markdown(f"**{chart['title']}**")
        (st.line_chart if chart["chart_type"] == "line" else st.bar_chart)(df)

    for a in artifacts:
        if a["kind"] == "blocked":
            reason = "Custom SQL is limited to the Analyst role." if a["reason"] == "role" else a["reason"]
            st.warning(f"🛡️ Guardrail ({a['agent']}): {reason}")

    evidence = [a for a in artifacts if a["kind"] in ("metric", "trend", "breakdown", "sql", "chart")]
    if evidence:
        with st.expander("🔍 How this was calculated"):
            for a in evidence:
                if a["kind"] == "sql":
                    st.markdown(f"**{a['agent']} ran this read-only query** ({a['row_count']} rows"
                                f"{', truncated' if a['truncated'] else ''}):")
                    st.code(a["query"], language="sql")
                else:
                    if a["kind"] == "metric":
                        label = f"{a['metric']} for {a['month']} = {a['value']}"
                    elif a["kind"] == "trend":
                        label = f"{a['metric']} by month"
                    elif a["kind"] == "breakdown":
                        label = f"{a['metric']} by {a['dimension']} for {a['month']}"
                    else:
                        label = f"chart of {a['y']} by {a['x']}"
                    st.markdown(f"**{a['agent']}** · governed metric · {label}  \n_{a['definition']}_")


graph = get_graph()
if "thread_id" not in st.session_state:
    st.session_state.thread_id = str(uuid.uuid4())
    st.session_state.history = []

# ---------------- Sidebar ----------------
with st.sidebar:
    st.header("📊 InsightCrew")
    st.caption("Ask CloudDesk's business data in plain English.")
    role = st.radio("Your role", ["Analyst", "Viewer"], horizontal=True,
                    help="Viewers get governed metrics and charts only. Analysts can also ask custom SQL questions.")
    st.write(f"**Model:** `{os.getenv('MODEL', 'not set')}`")
    if os.getenv("FALLBACK_MODEL"):
        st.write(f"**Backup:** `{os.getenv('FALLBACK_MODEL')}`")
    if st.button("New conversation"):
        st.session_state.thread_id = str(uuid.uuid4())
        st.session_state.history = []
        st.rerun()
    st.divider()
    st.caption("Try one of these:")
    for i, example in enumerate(EXAMPLES):
        if st.button(example, key=f"ex{i}", use_container_width=True):
            st.session_state.pending = example

# ---------------- Header KPIs ----------------
st.title("InsightCrew")
st.caption(f"CloudDesk · data {metrics.FIRST_MONTH} to {metrics.LATEST_MONTH} · "
           "a supervisor routes your question to a KPI, SQL or Report agent")
kpis = headline_kpis()
c1, c2, c3, c4 = st.columns(4)
c1.metric(f"MRR ({metrics.LATEST_MONTH})", f"${kpis['MRR']:,.0f}")
c2.metric("Active customers", f"{kpis['Active customers']:,.0f}")
c3.metric("Churn rate", f"{kpis['Churn rate']:.2f}%")
c4.metric("ARPA", f"${kpis['ARPA']:,.0f}")

# ---------------- Chat ----------------
for turn in st.session_state.history:
    with st.chat_message(turn["role"]):
        st.markdown(turn["content"])
        if turn["role"] == "assistant":
            render_artifacts(turn.get("artifacts", []))
            if turn.get("agents"):
                st.caption("Handled by: " + ", ".join(turn["agents"]))

question = st.chat_input("Ask about MRR, churn, customers, tickets…") or st.session_state.pop("pending", None)
if question:
    st.session_state.history.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("The crew is analysing…"):
            result = ask(graph, st.session_state.thread_id, question, role=role.lower())
        st.markdown(result["answer"])
        render_artifacts(result["artifacts"])
        if result["agents"]:
            st.caption("Handled by: " + ", ".join(result["agents"]))
        if result["error"]:
            with st.expander("Error details"):
                st.code(result["error"])
    st.session_state.history.append({"role": "assistant", "content": result["answer"],
                                     "agents": result["agents"], "artifacts": result["artifacts"]})
    st.rerun()
