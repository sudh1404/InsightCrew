"""Revenue movements (the MRR bridge), retention metrics and the change explainer."""
import pytest

from insightcrew import metrics

ALL_MONTHS = metrics.months_between("2024-02", metrics.LATEST_MONTH)


@pytest.mark.parametrize("month", ALL_MONTHS)
def test_bridge_balances_to_the_cent_every_month(month):
    b = metrics.get_mrr_bridge(month)
    rebuilt = b["start_mrr"] + b["new"] + b["reactivation"] + b["expansion"] - b["contraction"] - b["churned"]
    assert rebuilt == pytest.approx(b["end_mrr"], abs=0.02)


def test_bridge_end_matches_governed_mrr():
    assert metrics.get_mrr_bridge("2026-11")["end_mrr"] == metrics.get_metric("mrr", "2026-11")
    assert metrics.get_mrr_bridge("2026-11")["start_mrr"] == metrics.get_metric("mrr", "2026-10")


@pytest.mark.parametrize("movement", metrics.MOVEMENTS)
@pytest.mark.parametrize("dimension", list(metrics.DIMENSIONS))
def test_movement_breakdowns_add_up_to_the_bridge(movement, dimension):
    parts = metrics.get_movement_breakdown(movement, "2026-10", dimension)
    assert sum(parts.values()) == pytest.approx(metrics.get_mrr_bridge("2026-10")[movement], abs=0.05)


def test_retention_definitions():
    b = metrics.get_mrr_bridge("2026-10")
    nrr = (b["start_mrr"] + b["expansion"] - b["contraction"] - b["churned"]) / b["start_mrr"] * 100
    grr = (b["start_mrr"] - b["contraction"] - b["churned"]) / b["start_mrr"] * 100
    assert metrics.get_metric("net_revenue_retention", "2026-10") == pytest.approx(nrr, abs=0.01)
    assert metrics.get_metric("gross_revenue_retention", "2026-10") == pytest.approx(grr, abs=0.01)
    assert metrics.get_metric("gross_revenue_retention", "2026-10") <= metrics.get_metric("net_revenue_retention", "2026-10")


def test_movement_metrics_are_available_as_governed_metrics():
    b = metrics.get_mrr_bridge("2026-11")
    assert metrics.get_metric("churned_mrr", "2026-11") == b["churned"]
    assert metrics.get_metric("new_mrr", "2026-11") == b["new"]


# ---- The planted data story: the explainer must find it ----

def test_october_2026_mrr_drop_is_explained_by_paid_search_growth_churn():
    e = metrics.explain_mrr_change("2026-10")
    assert e["mrr_change"] < 0
    assert e["driver_movement"] == "churned"
    assert e["unusual"][0]["value"] > 2 * e["unusual"][0]["baseline"]
    assert e["drivers"]["acquisition_channel"][0]["group"] == "paid_search"
    assert e["drivers"]["plan"][0]["group"] == "Growth"


def test_june_2026_jump_is_explained_by_business_expansion():
    e = metrics.explain_mrr_change("2026-06")
    assert e["driver_movement"] == "expansion"
    assert e["drivers"]["plan"][0]["group"] == "Business"


def test_explainer_needs_history():
    with pytest.raises(metrics.MetricError):
        metrics.explain_mrr_change(metrics.FIRST_MONTH)
