import numpy as np
import pytest

from shelfsense.stock.simulate import Outcome, make_products, simulate


@pytest.fixture(scope="module")
def outcomes():
    products = make_products(12, np.random.default_rng(1))
    return {
        s: simulate(s, products, 90, seed=7) for s in ("shelfsense", "when_empty", "fixed_weekly")
    }


def test_far_fewer_stockouts_than_reordering_when_empty(outcomes):
    shelfsense, when_empty = outcomes["shelfsense"], outcomes["when_empty"]
    assert shelfsense.stockout_rate < when_empty.stockout_rate / 3
    assert shelfsense.lost_share < when_empty.lost_share / 3


def test_similar_service_to_fixed_orders_with_much_less_stock(outcomes):
    # Fixed weekly orders can run out slightly less often, by overstocking.
    shelfsense, fixed = outcomes["shelfsense"], outcomes["fixed_weekly"]
    assert shelfsense.lost_share <= fixed.lost_share + 0.01
    assert shelfsense.mean_inventory_days < fixed.mean_inventory_days / 2


def test_range_is_roughly_calibrated(outcomes):
    out = outcomes["shelfsense"]
    assert out.estimates > 0
    assert 0.6 <= out.in_range / out.estimates <= 0.95


def test_deterministic_and_bad_strategy():
    products = make_products(3, np.random.default_rng(2))
    a = simulate("shelfsense", products, 30, seed=3)
    b = simulate("shelfsense", products, 30, seed=3)
    assert (a.stockout_days, a.lost, a.orders) == (b.stockout_days, b.lost, b.orders)
    with pytest.raises(ValueError):
        simulate("magic", products, 5, seed=1)
    empty = Outcome()
    assert empty.stockout_rate == empty.lost_share == 0
