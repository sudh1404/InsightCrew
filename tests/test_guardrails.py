"""SQL guardrails: the AI can only read, never sees personal data, and gets limited results."""
import pytest

from insightcrew.db import MAX_ROWS, QueryRejected, run_ai_query


@pytest.mark.parametrize("sql", [
    "DELETE FROM customers",
    "DROP TABLE payments",
    "UPDATE plans SET monthly_price = 0",
    "INSERT INTO plans VALUES (9, 'Free', 0)",
    "SELECT 1; DROP TABLE plans",
    "SELECT plan_name FROM plans -- sneaky comment",
    "PRAGMA table_info(customers)",
    "ATTACH DATABASE 'x.db' AS x",
    "",
])
def test_anything_but_a_single_select_is_refused(sql):
    with pytest.raises(QueryRejected):
        run_ai_query(sql)


@pytest.mark.parametrize("sql", [
    "SELECT contact_email FROM customers",
    "SELECT * FROM customers",
    "SELECT company_name, contact_email FROM customers WHERE country = 'India'",
    "WITH x AS (SELECT * FROM customers) SELECT country FROM x",
    "SELECT UPPER(contact_email) FROM customers",
])
def test_personal_data_is_blocked_by_the_database(sql):
    with pytest.raises(QueryRejected, match="personal data"):
        run_ai_query(sql)


def test_normal_query_works():
    df, truncated, _ = run_ai_query("SELECT plan_name, monthly_price FROM plans ORDER BY monthly_price")
    assert list(df["plan_name"]) == ["Starter", "Growth", "Business"]
    assert truncated is False


def test_results_are_capped():
    df, truncated, _ = run_ai_query("SELECT payment_id FROM payments")
    assert len(df) == MAX_ROWS
    assert truncated is True


def test_cte_queries_are_allowed():
    df, _, _ = run_ai_query(
        "WITH t AS (SELECT category, COUNT(*) AS n FROM support_tickets GROUP BY category) "
        "SELECT category FROM t ORDER BY n DESC")
    assert len(df) == 6
