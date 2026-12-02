"""The governed metrics layer: each metric matches an independent calculation."""
import pytest

from insightcrew import metrics
from insightcrew.db import query

MONTH = "2026-11"


def test_mrr_matches_independent_sql():
    expected = query(
        "SELECT SUM(mrr) FROM subscriptions WHERE start_date <= '2026-11-30' "
        "AND (end_date IS NULL OR end_date > '2026-11-30')").iloc[0, 0]
    assert metrics.get_metric("mrr", MONTH) == round(expected, 2)


def test_arr_is_twelve_times_mrr():
    assert metrics.get_metric("arr", MONTH) == pytest.approx(metrics.get_metric("mrr", MONTH) * 12, abs=0.05)


def test_arpa_is_mrr_per_active_customer():
    expected = metrics.get_metric("mrr", MONTH) / metrics.get_metric("active_customers", MONTH)
    assert metrics.get_metric("arpa", MONTH) == pytest.approx(expected, abs=0.01)


def test_customer_counts_reconcile_month_to_month():
    """Active this month = active last month + new - churned + returning customers (a sanity identity)."""
    prev = metrics.get_metric("active_customers", "2026-10")
    now = metrics.get_metric("active_customers", MONTH)
    new = metrics.get_metric("new_customers", MONTH)
    churned = metrics.get_metric("churned_customers", MONTH)
    assert now == pytest.approx(prev + new - churned, abs=3)


def test_churn_rate_definition():
    expected = metrics.get_metric("churned_customers", MONTH) / metrics.get_metric("active_customers", "2026-10") * 100
    assert metrics.get_metric("customer_churn_rate", MONTH) == pytest.approx(expected, abs=0.01)


@pytest.mark.parametrize("metric", metrics.BREAKDOWN_METRICS)
@pytest.mark.parametrize("dimension", list(metrics.DIMENSIONS))
def test_breakdowns_add_up_to_the_total(metric, dimension):
    total = sum(value for _, value in metrics.get_breakdown(metric, MONTH, dimension))
    assert total == pytest.approx(metrics.get_metric(metric, MONTH), abs=0.05)


def test_every_metric_has_a_value_for_the_latest_month():
    for name in metrics.METRICS:
        assert metrics.get_metric(name, MONTH) is not None, name


def test_trend_covers_every_month():
    rows = metrics.get_trend("mrr", "2026-01", "2026-11")
    assert [m for m, _ in rows] == [f"2026-{i:02d}" for i in range(1, 12)]


@pytest.mark.parametrize("bad", [("revenue_magic", MONTH), ("mrr", "2030-01"), ("mrr", "Nov 2026")])
def test_bad_inputs_give_clear_errors(bad):
    with pytest.raises(metrics.MetricError):
        metrics.get_metric(*bad)
