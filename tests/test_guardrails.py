"""SQL guardrails: the AI can only read, never sees personal data, and gets limited results."""
import pytest

from insightcrew.db import MAX_ROWS, QueryRejected, run_ai_query


@pytest.mark.parametrize("sql", [
    "DELETE FROM orders",
    "DROP TABLE payments",
    "UPDATE order_items SET price = 0",
    "INSERT INTO sellers VALUES ('x', '00000', 'x', 'SP')",
    "SELECT 1; DROP TABLE orders",
    "SELECT state FROM sellers -- sneaky comment",
    "PRAGMA table_info(customers)",
    "ATTACH DATABASE 'x.db' AS x",
    "",
])
def test_anything_but_a_single_select_is_refused(sql):
    with pytest.raises(QueryRejected):
        run_ai_query(sql)


@pytest.mark.parametrize("sql", [
    "SELECT customer_unique_id FROM customers",
    "SELECT * FROM customers",
    "SELECT city, zip_code_prefix FROM customers WHERE state = 'SP'",
    "SELECT zip_code_prefix FROM sellers",
    "WITH x AS (SELECT * FROM customers) SELECT state FROM x",
    "SELECT COUNT(DISTINCT customer_unique_id) FROM customers",
])
def test_personal_data_is_blocked_by_the_database(sql):
    with pytest.raises(QueryRejected, match="personal data"):
        run_ai_query(sql)


def test_normal_query_works():
    df, truncated, _ = run_ai_query(
        "SELECT payment_type, COUNT(*) AS n FROM payments GROUP BY payment_type ORDER BY n DESC")
    assert df["payment_type"].iloc[0] == "credit_card"
    assert truncated is False


def test_customer_city_and_state_are_allowed():
    df, _, _ = run_ai_query("SELECT state, COUNT(*) AS n FROM customers GROUP BY state ORDER BY n DESC LIMIT 3")
    assert df["state"].iloc[0] == "SP"


def test_results_are_capped():
    df, truncated, _ = run_ai_query("SELECT order_id FROM orders")
    assert len(df) == MAX_ROWS
    assert truncated is True


def test_cte_queries_are_allowed():
    df, _, _ = run_ai_query(
        "WITH t AS (SELECT score, COUNT(*) AS n FROM reviews GROUP BY score) SELECT score FROM t ORDER BY score")
    assert list(df["score"]) == [1, 2, 3, 4, 5]
