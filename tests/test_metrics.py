"""The governed metrics layer on real Olist data: each metric matches an independent SQL calculation,
breakdowns add up, and the explainer bridges are exact."""
import pytest

from insightcrew import metrics
from insightcrew.db import query

MONTH = "2018-08"          # latest complete month
BLACK_FRIDAY = "2017-11"   # the real Black Friday spike
REVIEW_DROP = "2018-02"    # the real review-score dip

FULFILLED_ORDERS = (
    "SELECT order_id FROM orders WHERE substr(purchased_at, 1, 7) = ? "
    "AND status NOT IN ('canceled', 'unavailable')"
)


@pytest.mark.parametrize("month", [MONTH, BLACK_FRIDAY, REVIEW_DROP])
def test_revenue_matches_independent_sql(month):
    expected = query(f"SELECT SUM(price) FROM order_items WHERE order_id IN ({FULFILLED_ORDERS})",
                     (month,)).iloc[0, 0]
    assert metrics.get_metric("revenue", month) == pytest.approx(expected, abs=0.01)


@pytest.mark.parametrize("month", [MONTH, BLACK_FRIDAY])
def test_orders_match_independent_sql(month):
    expected = query(f"SELECT COUNT(*) FROM ({FULFILLED_ORDERS})", (month,)).iloc[0, 0]
    assert metrics.get_metric("orders", month) == expected


def test_order_value_is_revenue_per_order():
    expected = metrics.get_metric("revenue", MONTH) / metrics.get_metric("orders", MONTH)
    assert metrics.get_metric("avg_order_value", MONTH) == pytest.approx(expected, abs=0.01)


def test_late_delivery_rate_matches_independent_sql():
    expected = query(
        "SELECT AVG(date(delivered_at) > date(estimated_delivery_at)) * 100 FROM orders "
        "WHERE substr(purchased_at, 1, 7) = ? AND status = 'delivered' AND delivered_at IS NOT NULL",
        (REVIEW_DROP,)).iloc[0, 0]
    assert metrics.get_metric("late_delivery_rate", REVIEW_DROP) == pytest.approx(expected, abs=0.1)


def test_real_headline_numbers():
    """Known facts about the Olist data, so a silent change in the pipeline is caught."""
    assert metrics.get_metric("revenue", MONTH) == pytest.approx(848_860.10, abs=0.01)
    assert metrics.get_metric("orders", MONTH) == 6421
    assert metrics.get_metric("revenue", BLACK_FRIDAY) == pytest.approx(1_003_862.14, abs=0.01)


@pytest.mark.parametrize("metric", ["revenue", "orders"])
@pytest.mark.parametrize("dimension", list(metrics.DIMENSIONS))
def test_breakdowns_add_up_to_the_total(metric, dimension):
    total = sum(value for _, value in metrics.get_breakdown(metric, MONTH, dimension))
    assert total == pytest.approx(metrics.get_metric(metric, MONTH), abs=1.0)


@pytest.mark.parametrize("metric", sorted(set(metrics.BREAKDOWN_METRICS) & metrics.RATE_METRICS))
def test_rate_breakdowns_stay_within_the_groups_range(metric):
    rows = metrics.get_breakdown(metric, MONTH, "customer_state")
    values = [v for _, v in rows]
    assert rows and min(values) <= metrics.get_metric(metric, MONTH) <= max(values)


def test_every_metric_has_a_value_for_the_latest_month():
    for name in metrics.METRICS:
        assert metrics.get_metric(name, MONTH) is not None, name


def test_trend_covers_every_month():
    rows = metrics.get_trend("revenue", "2017-01", "2018-08")
    assert len(rows) == 20 and rows[0][0] == "2017-01" and rows[-1][0] == "2018-08"


@pytest.mark.parametrize("bad", [("revenue_magic", MONTH), ("revenue", "2030-01"), ("revenue", "Nov 2017")])
def test_bad_inputs_give_clear_errors(bad):
    with pytest.raises(metrics.MetricError):
        metrics.get_metric(*bad)


# --- explainer bridges -------------------------------------------------------------------------

def test_revenue_bridge_adds_up_exactly():
    b = metrics.revenue_bridge(BLACK_FRIDAY)
    assert b["compare_to"] == "2017-10"
    assert b["start"] + b["volume_effect"] + b["basket_effect"] == pytest.approx(b["end"], abs=0.01)


def test_black_friday_was_driven_by_more_orders_not_bigger_baskets():
    b = metrics.revenue_bridge(BLACK_FRIDAY)
    assert b["volume_effect"] > 0 > b["basket_effect"]


def test_review_bridge_adds_up_exactly():
    b = metrics.review_bridge(REVIEW_DROP)
    parts = b["late_mix_effect"] + b["late_orders_rating_effect"] + b["on_time_orders_rating_effect"]
    assert b["start"] + parts == pytest.approx(b["end"], abs=1e-6)


def test_review_drop_is_mostly_explained_by_late_deliveries():
    b = metrics.review_bridge(REVIEW_DROP)
    change = b["end"] - b["start"]
    assert change < 0 and b["late_mix_effect"] / change > 0.7


@pytest.mark.parametrize("dimension", list(metrics.DIMENSIONS))
def test_revenue_driver_contributions_add_up_to_the_change(dimension):
    contributions = metrics._contributions("revenue", BLACK_FRIDAY, "2017-10", dimension)
    change = metrics.get_metric("revenue", BLACK_FRIDAY) - metrics.get_metric("revenue", "2017-10")
    assert sum(contributions.values()) == pytest.approx(change, abs=1.0)


def test_comparing_before_the_data_starts_is_an_error():
    with pytest.raises(metrics.MetricError):
        metrics.revenue_bridge(metrics.FIRST_MONTH)


def test_north_east_deliveries_struggled_in_march_2018():
    rates = dict(metrics.get_breakdown("late_delivery_rate", "2018-03", "customer_state"))
    assert all(rates[state] > 50 for state in ("MA", "PA", "CE"))
