"""
Database access with guardrails.

Every query the AI writes goes through three layers of protection:
  1. a READ-ONLY connection (the file is opened in SQLite's read-only mode),
  2. an SQLite *authorizer* that allows only reading - and denies the PII column contact_email,
  3. checks before running: one SELECT statement, no comments, row limit, time limit.
"""
import re
import sqlite3
import time
from pathlib import Path

import pandas as pd

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "clouddesk.db"

MAX_ROWS = 200
TIME_LIMIT_SECONDS = 5
PII_COLUMNS = {("customers", "contact_email")}

# What a query is allowed to do, at the database-engine level
_ALLOWED_ACTIONS = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}
if hasattr(sqlite3, "SQLITE_RECURSIVE"):
    _ALLOWED_ACTIONS.add(sqlite3.SQLITE_RECURSIVE)

_WRITE_WORDS = re.compile(
    r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex|truncate)\b",
    re.IGNORECASE,
)


class QueryRejected(Exception):
    """Raised when a query breaks a guardrail. The message is safe to show the AI and the user."""


def ensure_database():
    if not DB_PATH.exists():
        import importlib.util

        spec = importlib.util.spec_from_file_location("generate_data", DB_PATH.parent / "generate_data.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.build(DB_PATH)


def _authorizer(action, arg1, arg2, db_name, trigger):
    if action not in _ALLOWED_ACTIONS:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_READ and arg1 and arg2 and (arg1.lower(), arg2.lower()) in PII_COLUMNS:
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def _connect():
    ensure_database()
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, check_same_thread=False)
    con.set_authorizer(_authorizer)
    deadline = time.monotonic() + TIME_LIMIT_SECONDS
    con.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10_000)
    return con


def check_query(sql: str) -> str:
    """Validate a query the AI wrote. Returns the cleaned query or raises QueryRejected."""
    cleaned = sql.strip().rstrip(";").strip()
    if not cleaned:
        raise QueryRejected("The query is empty.")
    if "--" in cleaned or "/*" in cleaned:
        raise QueryRejected("Comments are not allowed in queries.")
    if ";" in cleaned:
        raise QueryRejected("Only one statement is allowed per query.")
    if not re.match(r"^(select|with)\b", cleaned, re.IGNORECASE):
        raise QueryRejected("Only SELECT queries are allowed (read-only access).")
    if _WRITE_WORDS.search(cleaned):
        raise QueryRejected("This query tries to change the database. Only reading is allowed.")
    return cleaned


def query(sql: str, params=()) -> pd.DataFrame:
    """Run a trusted, parameterized query (used by the metrics layer)."""
    with _connect() as con:
        return pd.read_sql_query(sql, con, params=params)


def run_ai_query(sql: str):
    """Run a query written by the AI, with every guardrail on.

    Returns (dataframe, truncated, cleaned_sql).
    """
    cleaned = check_query(sql)
    limited = f"SELECT * FROM ({cleaned}) LIMIT {MAX_ROWS + 1}"
    try:
        with _connect() as con:
            df = pd.read_sql_query(limited, con)
    except Exception as e:
        message = str(e)
        if "contact_email is prohibited" in message:
            raise QueryRejected(
                "Not allowed: customer contact emails are personal data and are blocked. "
                "List the columns you need explicitly instead of using SELECT *."
            ) from e
        if "not authorized" in message or "prohibited" in message:
            raise QueryRejected("Not allowed: only reading data is permitted.") from e
        if "interrupted" in message:
            raise QueryRejected(f"The query took longer than {TIME_LIMIT_SECONDS} seconds and was stopped.") from e
        raise QueryRejected(f"The query failed: {message}") from e
    truncated = len(df) > MAX_ROWS
    return df.head(MAX_ROWS), truncated, cleaned


SCHEMA_DESCRIPTION = """CloudDesk database (B2B helpdesk SaaS). Data covers 2024-01 to 2026-11. Dates are 'YYYY-MM-DD' text.

plans(plan_id, plan_name, monthly_price)            -- Starter $29, Growth $99, Business $299 per seat
customers(customer_id, company_name, country, industry, acquisition_channel, signup_date)
    -- contact_email exists but is PERSONAL DATA and is blocked; never select it or use SELECT *
subscriptions(subscription_id, customer_id, plan_id, seats, mrr, start_date, end_date)
    -- end_date NULL = still active; a subscription is active on day D if start_date <= D AND (end_date IS NULL OR end_date > D)
    -- a customer can have several subscriptions over time (plan changes)
payments(payment_id, customer_id, payment_date, amount, status)   -- status: paid | failed | refunded
support_tickets(ticket_id, customer_id, created_at, category, priority, resolution_hours, csat)
    -- category: billing | bug | how-to | integration | account | feature-request; priority: low | medium | high; csat 1-5 or NULL
"""
