from datetime import datetime, timedelta

import pytest

from shelfsense.stock.engine import EventKind, StockEvent, StockModel

T0 = datetime(2026, 12, 1, 9, 0)


def day(n: float) -> datetime:
    return T0 + timedelta(days=n)


def count(q, d):
    return StockEvent(EventKind.COUNT, q, day(d))


def stock_in(q, d):
    return StockEvent(EventKind.STOCK_IN, q, day(d))


def sale(q, d):
    return StockEvent(EventKind.SALE, q, day(d))


def test_plan_example_learns_seven_a_day():
    # Monday 40, Wednesday +24 delivered, Saturday 28: sold 36 in 5 days.
    rate, anomalies = StockModel().learn_rate([count(40, 0), stock_in(24, 2), count(28, 5)])
    assert rate.per_day == pytest.approx(36 / 5)
    assert (rate.intervals, rate.source, anomalies) == (1, "counts", [])


def test_estimate_between_counts_and_days_left():
    model = StockModel()
    events = [count(40, 0), stock_in(24, 2), count(28, 5)]
    est = model.estimate(events, day(7))
    assert est.expected == pytest.approx(28 - 7.2 * 2)
    assert est.days_left == pytest.approx(est.expected / 7.2, abs=0.01)
    # Range: 1.28 x sqrt(rate var 0 + Poisson 7.2 x 2 + (20% of 28)^2) = 8.66 each side
    assert (est.low, est.high) == pytest.approx((13.6 - 8.66, 13.6 + 8.66), abs=0.01)
    assert not est.stale
    assert est.days_since_count == 2


def test_ewma_weights_recent_weeks_more():
    model = StockModel(alpha=0.5)
    # 7 a day for two weeks, then demand doubles (festival).
    events = [count(100, 0), count(51, 7), count(2, 14)]
    events += [stock_in(98, 14.1), count(100, 14.2), count(2, 21.2)]
    rate, _ = model.learn_rate(events)
    assert 7 < rate.per_day < 14  # moved towards 14, keeps some memory
    assert rate.std > 0
    plain_mean = (7 + 7 + 14) / 3
    assert rate.per_day > plain_mean  # the newest interval counts more


def test_spread_widens_the_range():
    events = [count(100, 0), count(90, 5), count(60, 10)]  # 2/day then 6/day
    wide = StockModel(band=1.0).estimate(events, day(13))
    narrow = StockModel(band=1.0, count_error=0.0).estimate(events, day(13))
    assert wide.low < narrow.low < narrow.expected < narrow.high < wide.high


def test_recorded_sales_are_a_lower_bound():
    events = [count(50, 0), count(40, 10), sale(15, 11)]  # rate 1/day, but 15 recorded
    est = StockModel().estimate(events, day(12))
    assert est.expected == 25  # recorded sales exceed the rate's 2


def test_unrecorded_delivery_is_flagged_not_learned():
    events = [count(10, 0), count(40, 3), count(30, 8)]  # +30 with no delivery recorded
    rate, anomalies = StockModel().learn_rate(events)
    assert len(anomalies) == 1 and "higher than" in anomalies[0]
    assert rate.per_day == pytest.approx(2.0)  # only the clean interval taught the rate


def test_counts_minutes_apart_are_ignored():
    events = [count(10, 0), count(9, 0.01)]
    rate, _ = StockModel().learn_rate(events)
    assert rate is None


def test_restock_rhythm_without_counts():
    events = [stock_in(24, 0), stock_in(24, 4), stock_in(24, 8)]
    rate, _ = StockModel().learn_rate(events)
    assert rate.source == "restock rhythm"
    assert rate.per_day == pytest.approx(48 / 8)
    est = StockModel().estimate(events, day(9))
    assert est.expected is None and est.stale  # never counted: no level to report


def test_counted_once_without_rate():
    est = StockModel().estimate([count(12, 0), stock_in(6, 1), sale(2, 2)], day(3))
    assert est.expected == 16 and est.days_left is None and est.rate is None


def test_stale_and_zero_rate_and_future_events():
    events = [count(20, 0), count(20, 5)]  # nothing sold
    est = StockModel(stale_after_days=10).estimate(events + [count(1, 30)], day(20))
    assert est.stale and est.rate.per_day == 0 and est.days_left is None
    assert est.expected == 20  # the day-30 count is in the future and ignored


def test_no_events_and_bad_alpha():
    est = StockModel().estimate([], day(1))
    assert est.expected is None and est.rate is None
    with pytest.raises(ValueError):
        StockModel(alpha=0)
    assert StockModel()._restock_rhythm([stock_in(5, 0), stock_in(5, 0.1)]) is None


def test_rate_records_days_learned():
    rate, _ = StockModel().learn_rate([count(10, 0), count(8, 4), count(6, 10)])
    assert rate.days == pytest.approx(10)
