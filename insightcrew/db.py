"""
Database access with guardrails.

Every query the AI writes goes through three layers of protection:
  1. a READ-ONLY connection (the file is opened in SQLite's read-only mode),
  2. an SQLite *authorizer* that allows only reading - and denies personal-data columns
     (the customer's cross-order identity and zip codes),
  3. checks before running: one SELECT statement, no comments, row limit, time limit.
"""
import re
import sqlite3
import time
from pathlib import Path

import pandas as pd

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "olist.db"

MAX_ROWS = 200
TIME_LIMIT_SECONDS = 5
PII_COLUMNS = {
    ("customers", "customer_unique_id"),   # identifies the same person across orders
    ("customers", "zip_code_prefix"),
    ("sellers", "zip_code_prefix"),
}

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
    """Build data/olist.db from the committed source files the first time it is needed (about 6 seconds)."""
    if not DB_PATH.exists():
        import importlib.util

        spec = importlib.util.spec_from_file_location("build_database", DB_PATH.parent / "build_database.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.build(DB_PATH)


def _read_only_authorizer(action, arg1, arg2, db_name, trigger):
    return sqlite3.SQLITE_OK if action in _ALLOWED_ACTIONS else sqlite3.SQLITE_DENY


def _ai_authorizer(action, arg1, arg2, db_name, trigger):
    if action == sqlite3.SQLITE_READ and arg1 and arg2 and (arg1.lower(), arg2.lower()) in PII_COLUMNS:
        return sqlite3.SQLITE_DENY
    return _read_only_authorizer(action, arg1, arg2, db_name, trigger)


def _connect(for_ai: bool):
    """Read-only connection. Trusted code (the metrics layer) may read personal columns internally - e.g. to
    count repeat customers - but never returns them. SQL written by the AI cannot read them at all."""
    ensure_database()
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, check_same_thread=False)
    con.set_authorizer(_ai_authorizer if for_ai else _read_only_authorizer)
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
    """Run a trusted, parameterized query (used by the metrics layer, never by the AI)."""
    with _connect(for_ai=False) as con:
        return pd.read_sql_query(sql, con, params=params)


def run_ai_query(sql: str):
    """Run a query written by the AI, with every guardrail on.

    Returns (dataframe, truncated, cleaned_sql).
    """
    cleaned = check_query(sql)
    limited = f"SELECT * FROM ({cleaned}) LIMIT {MAX_ROWS + 1}"
    try:
        with _connect(for_ai=True) as con:
            df = pd.read_sql_query(limited, con)
    except Exception as e:
        message = str(e)
        if any(f"{col} is prohibited" in message for _, col in PII_COLUMNS):
            raise QueryRejected(
                "Not allowed: customer identities and zip codes are personal data and are blocked. "
                "List the columns you need explicitly instead of using SELECT *."
            ) from e
        if "not authorized" in message or "prohibited" in message:
            raise QueryRejected("Not allowed: only reading data is permitted.") from e
        if "interrupted" in message:
            raise QueryRejected(f"The query took longer than {TIME_LIMIT_SECONDS} seconds and was stopped.") from e
        raise QueryRejected(f"The query failed: {message}") from e
    truncated = len(df) > MAX_ROWS
    return df.head(MAX_ROWS), truncated, cleaned


SCHEMA_DESCRIPTION = """Olist marketplace database (real, anonymized Brazilian e-commerce orders). Analysis period: 2017-01 to 2018-08.
Timestamps are text 'YYYY-MM-DD HH:MM:SS'. Money is in Brazilian reais (R$). Use date(...) or substr(x, 1, 7) for months.

orders(order_id, customer_id, status, purchased_at, approved_at, shipped_at, delivered_at, estimated_delivery_at)
    -- status: delivered | shipped | canceled | unavailable | invoiced | processing | created | approved
    -- an order is LATE when delivered_at > estimated_delivery_at
order_items(order_id, item_no, product_id, seller_id, price, freight)     -- price excludes freight
products(product_id, category, weight_g, photos_qty)                      -- category in English, e.g. bed_bath_table
sellers(seller_id, city, state)
customers(customer_id, city, state)        -- state: Brazilian state code (SP, RJ, MG, ...)
    -- customer_unique_id and zip_code_prefix exist but are PERSONAL DATA and blocked; never select them or use SELECT *
    -- note: customer_id is different for every order, so it cannot count repeat customers
payments(order_id, payment_no, payment_type, installments, amount)       -- payment_type: credit_card | boleto | voucher | debit_card
reviews(review_id, order_id, score, comment_title, comment_message, created_at)   -- score 1-5; comments are in Portuguese
"""
