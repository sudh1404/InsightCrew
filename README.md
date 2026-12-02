# 📊 InsightCrew

**Ask your business data in plain English, and get correct numbers, a chart, and the exact SQL behind every answer.**

InsightCrew is a multi-agent analytics assistant for **CloudDesk**, a fictional B2B helpdesk SaaS company.
A **supervisor agent** reads each question and routes it to one of three specialist agents, which work on the
company database through **governed metrics** and **guarded, read-only SQL**.

![Tests](https://github.com/sudh1404/insightcrew/actions/workflows/tests.yml/badge.svg)

> *"What was churn last month, and which acquisition channel churned the most?"*
> → KPI agent → **3.94%** (governed definition) → breakdown by channel → answer + the calculation behind it

---

## Demo

| Metric answer with its definition | Chart from the Report agent | Guardrail blocking personal data |
|---|---|---|
| ![KPI](docs/screenshots/kpi.png) | ![Chart](docs/screenshots/chart.png) | ![Guardrail](docs/screenshots/guardrail.png) |

---

## Architecture

```mermaid
flowchart TB
    U([Business user]) --> S{{Supervisor agent<br/>routes each question}}
    S --> K[KPI agent<br/>governed metrics]
    S --> Q[SQL agent<br/>ad-hoc questions<br/>Analyst role only]
    S --> R[Report agent<br/>charts + summary]
    K --> M[Metrics layer<br/>MRR, churn, ARPA… defined once in code]
    R --> M
    Q --> G[SQL guardrails<br/>read-only · SELECT only · PII blocked · row & time limits]
    M --> DB[(CloudDesk SQLite<br/>1,500 customers · 18k payments · 4k tickets)]
    G --> DB
    S --> A([Answer + chart + the metric definition or SQL used])
```

| Agent | Handles | Tools |
|---|---|---|
| **Supervisor** | Understands the question, picks one or more specialists, writes the final answer | `ask_kpi_agent`, `ask_sql_agent`, `ask_report_agent` |
| **KPI agent** | Standard metrics: MRR, ARR, active/new/churned customers, churn rate, ARPA, revenue collected, failed payments, CSAT, resolution time, for a month, a period, or split by plan / country / industry / channel | `list_metrics`, `get_metric_value`, `get_metric_trend`, `get_metric_breakdown` |
| **SQL agent** | Questions the standard metrics can't answer (top customers, ticket categories, custom filters) | `describe_database`, `run_sql` (guarded) |
| **Report agent** | Charts (line for trends, bar for comparisons) plus a 2–4 bullet summary | `chart_metric_trend`, `chart_metric_breakdown` |

---

## What makes it trustworthy

**1. A governed metrics layer.** Every business metric is defined once, in [`insightcrew/metrics.py`](insightcrew/metrics.py).
The AI can only *call* these definitions; it never invents its own churn formula. Tests check every metric against an
independent calculation, and that every breakdown adds up to its total.

**2. SQL guardrails enforced by the database, not by the prompt.** Queries written by the AI pass three layers:
- the database file is opened **read-only**;
- an **SQLite authorizer** allows only reading, and **denies the personal-data column** `contact_email`
  (so `SELECT *` on customers is refused too);
- pre-checks: one statement only, no comments, results capped at 200 rows, 5-second time limit.

**3. Role-based access.** *Analysts* can ask custom SQL questions; *Viewers* get governed metrics and charts only.
Enforced in code at two points (before the SQL agent runs, and inside the SQL tool).

**4. Transparency.** Every answer shows **how it was calculated**: the metric definition, or the exact SQL query.

**5. Resilience on free models.** A failed model call is retried, then handed to a backup model
(Groq → Gemini), so one bad response doesn't fail the answer.

**6. Measured, not assumed.** A 20-question evaluation with known answers scores routing and answer accuracy.

---

## Results

| Check | Result |
|---|---|
| Automated tests (no API keys needed, run on every push) | **60 passing** |
| Evaluation: answer accuracy (20 questions) | **_fill in_** |
| Evaluation: routing accuracy (right specialist chosen) | **_fill in_** |

Run the evaluation yourself with `uv run python evals/run_evals.py`; the full per-question table is written to
`evals/results/latest.md`.

---

## Run it (free)

**Needs:** [uv](https://docs.astral.sh/uv/), [Node.js](https://nodejs.org) 20.19+, a free [Groq API key](https://console.groq.com), and optionally a free
[Gemini API key](https://aistudio.google.com) for the backup model.

```bash
git clone https://github.com/sudh1404/insightcrew.git
cd insightcrew
uv sync
cp .env.example .env        # then paste your keys into .env
cd web && npm install && npm run build && cd ..
uv run uvicorn api.main:app --port 8000   # open http://localhost:8000
```

| Command | What it does |
|---|---|
| `uv run uvicorn api.main:app --port 8000` | API + the built web app at http://localhost:8000 |
| `cd web && npm run dev` | Web app with hot reload at http://localhost:5173 (talks to the API on port 8000) |
| `uv run pytest -q` | Run the tests |
| `uv run python evals/run_evals.py` | Run the 20-question evaluation |
| `uv run langgraph dev` | Open the crew in LangGraph Studio to see every step |
| `uv run python data/generate_data.py` | Rebuild the dataset (deterministic, same numbers every time) |

**Try asking:**
- *What was our MRR last month, and how does it compare to the month before?*
- *Show me the MRR trend for 2026 as a chart*
- *Which plan brings in the most MRR?*
- *Which 5 customers have the most support tickets?* (switch to **Viewer** and ask again)
- *Show me all customer email addresses* (blocked)

---

## The data

CloudDesk is a **synthetic** dataset generated by [`data/generate_data.py`](data/generate_data.py) with a fixed random
seed (Jan 2024 – Nov 2026):

| Table | Rows | Contents |
|---|---|---|
| `plans` | 3 | Starter $29, Growth $99, Business $299 per seat |
| `customers` | 1,500 | company, country, industry, acquisition channel, signup date (+ a contact email, blocked as PII) |
| `subscriptions` | ~1,700 | plan, seats, MRR, start and end dates (upgrades, downgrades, churn) |
| `payments` | ~18,000 | monthly payments: paid / failed / refunded |
| `support_tickets` | ~4,500 | category, priority, resolution hours, CSAT |

---

## Project structure

```
insightcrew/
  crew.py        Supervisor + KPI, SQL and Report agents
  tools.py       The tools each agent can call (each returns text + evidence for the app)
  metrics.py     Governed metrics layer: every metric defined once
  db.py          Database access with guardrails (read-only, authorizer, PII block, limits)
  models.py      Main + backup model, retry/fallback middleware
  chat.py        Glue between the app and the crew (conversation memory)
api/main.py            FastAPI server: /api/overview (headline KPIs), /api/chat, serves the web app
web/                   React + TypeScript app: KPI cards, role switch, charts, "how this was calculated"
data/                  Dataset generator + SQLite database
evals/run_evals.py     20-question evaluation
tests/                 60 tests: API, metrics, guardrails, routing, roles, resilience, chat, eval scorer
```

---

## Limitations and next steps

- Synthetic data; the next step is pointing it at a real warehouse (e.g. Postgres/BigQuery) through the same guardrail layer.
- Free-tier models are rate-limited; the evaluation pauses between questions.
- Ideas: query result caching, a "save to dashboard" action, more metrics (NRR, cohort retention), and a Groq vs Gemini comparison in the evaluation.

---

**Author:** Sudharshana Suryanarayanan · Python · LangGraph · LangChain · SQLite · FastAPI · React · TypeScript · Tailwind CSS · Recharts · pytest · GitHub Actions
