"""
InsightCrew web API: serves the React app and answers chat questions.

Run from the project folder:   uv run uvicorn api.main:app --reload --port 8000

With DEMO_MODE=1 the app answers from demo/answers.json instead of calling a model, so the public
deployment needs no API key, and each visitor is limited to DEMO_QUESTIONS_PER_HOUR questions an
hour (default 12).
"""
import difflib
import json
import os
import re
import sys
import time
from collections import defaultdict, deque
from functools import lru_cache
from pathlib import Path
from typing import Literal

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402
from fastapi import FastAPI, Request  # noqa: E402
from fastapi.concurrency import run_in_threadpool  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from insightcrew import metrics  # noqa: E402

load_dotenv(ROOT / ".env")

# Demo mode: the public deployment runs without model keys, so it replays recorded answers.
DEMO_MODE = os.getenv("DEMO_MODE", "").strip().lower() in {"1", "true", "yes", "on"}
DEMO_ANSWERS = ROOT / "demo" / "answers.json"
DEMO_QUESTIONS_PER_HOUR = int(os.getenv("DEMO_QUESTIONS_PER_HOUR") or 12)
DEMO_NOTE = ("\n\n*Demo mode: precomputed from the same 100,000-order database, so no model key is "
             "needed. The suggested questions each have a recorded answer.*")

EXAMPLES = [
    "Why did review scores drop in February 2018?",
    "What was revenue last month, and how does it compare to the month before?",
    "Show me the monthly revenue trend for 2017 and 2018 as a chart",
    "Which product category brings in the most revenue? Show it as a bar chart",
    "Why did revenue jump in November 2017?",
    "Which customer states had the worst late delivery rate in March 2018?",
    "Which 5 sellers sold the most items in 2018?",
    "Show me the customers' zip codes",
]

KPIS = [
    ("revenue", "Revenue", "currency"),
    ("orders", "Orders", "number"),
    ("late_delivery_rate", "Late deliveries", "percent"),
    ("avg_review_score", "Avg review score", "score"),
]

app = FastAPI(title="InsightCrew API")


@lru_cache(maxsize=1)
def get_graph():
    # Imported lazily so the overview endpoint (and tests) work without model API keys.
    from insightcrew.chat import build_app_graph
    return build_app_graph()


def _previous_month(month: str) -> str:
    year, mon = map(int, month.split("-"))
    return f"{year - 1}-12" if mon == 1 else f"{year}-{mon - 1:02d}"


@lru_cache(maxsize=1)
def _overview() -> dict:
    latest = metrics.LATEST_MONTH
    prev = _previous_month(latest)
    trend_months = metrics.months_between(max(metrics.FIRST_MONTH, f"{int(latest[:4]) - 1}{latest[4:]}"), latest)
    kpis = []
    for key, label, fmt in KPIS:
        kpis.append({
            "key": key, "label": label, "format": fmt,
            "value": metrics.get_metric(key, latest),
            "previous": metrics.get_metric(key, prev),
            "definition": metrics.METRICS[key],
            "trend": [{"month": m, "value": metrics.get_metric(key, m)} for m in trend_months],
        })
    return {
        "company": "Olist",
        "first_month": metrics.FIRST_MONTH,
        "latest_month": latest,
        "previous_month": prev,
        "kpis": kpis,
        "examples": EXAMPLES,
    }


@app.get("/api/overview")
def overview():
    return {**_overview(),
            "model": "demo mode - recorded answers" if DEMO_MODE else os.getenv("MODEL", "not set"),
            "fallback_model": None if DEMO_MODE else (os.getenv("FALLBACK_MODEL") or None)}


class ChatRequest(BaseModel):
    thread_id: str = Field(min_length=1, max_length=100)
    question: str = Field(min_length=1, max_length=2000)
    role: Literal["analyst", "viewer"] = "analyst"


def _normalise(question: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", question.lower()).split())


@lru_cache(maxsize=1)
def _demo_answers() -> dict:
    """The recorded answers, keyed by a normalised question. Empty when the file is missing."""
    if not DEMO_ANSWERS.is_file():
        return {}
    data = json.loads(DEMO_ANSWERS.read_text(encoding="utf-8"))
    return {_normalise(a["question"]): a for a in data.get("answers", [])}


def _demo_lookup(question: str):
    answers = _demo_answers()
    key = _normalise(question)
    if key in answers:
        return answers[key]
    close = difflib.get_close_matches(key, list(answers), n=1, cutoff=0.82)
    return answers[close[0]] if close else None


_hits: dict = defaultdict(deque)


def _rate_limited(client: str) -> bool:
    """One visitor gets DEMO_QUESTIONS_PER_HOUR questions an hour; the window slides."""
    now = time.time()
    hits = _hits[client]
    while hits and now - hits[0] > 3600:
        hits.popleft()
    if len(hits) >= DEMO_QUESTIONS_PER_HOUR:
        return True
    hits.append(now)
    return False


def _client_ip(request: Request) -> str:
    """The visitor's address, also behind Render's proxy (which passes it in X-Forwarded-For)."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _demo_reply(req: ChatRequest, request: Request) -> dict:
    client = _client_ip(request)
    if _rate_limited(client):
        return {"answer": f"This demo answers {DEMO_QUESTIONS_PER_HOUR} questions an hour to stay free to run. "
                          "Please come back a little later.",
                "agents": [], "artifacts": [], "error": None}
    entry = _demo_lookup(req.question)
    if entry is None:
        suggestions = "\n".join(f"- {a['question']}" for a in _demo_answers().values())
        return {"answer": "This demo replays recorded answers, so it works with the suggested questions:\n\n"
                          f"{suggestions}",
                "agents": [], "artifacts": [], "error": None}
    if req.role == "viewer" and entry.get("viewer"):
        entry = entry["viewer"]
    return {"answer": entry["answer"] + DEMO_NOTE, "agents": entry.get("agents", []),
            "artifacts": entry.get("artifacts", []), "error": None}


@app.post("/api/chat")
async def chat(req: ChatRequest, request: Request):
    if DEMO_MODE:
        return _demo_reply(req, request)
    from insightcrew.chat import ask
    try:
        graph = get_graph()
    except Exception as e:  # e.g. missing API key
        return {"answer": "The AI model could not be started. Check the API keys in `.env`.",
                "agents": [], "artifacts": [], "error": str(e)}
    return await run_in_threadpool(ask, graph, req.thread_id, req.question.strip(), req.role)


# Serve the built React app (web/dist) when it exists, so one server runs everything.
DIST = ROOT / "web" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        file = (DIST / path).resolve()
        if path and file.is_file() and DIST in file.parents:
            return FileResponse(file)
        return FileResponse(DIST / "index.html")
