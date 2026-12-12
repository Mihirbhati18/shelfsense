"""Estimate stock without sales records.

Most small shops never bill, so sales are not recorded. Stock is anchored by
real counts (a shelf scan plus the shopkeeper's confirmation) and moved by
recorded deliveries. Between two counts the shop must have sold::

    sold = previous count + stock in - new count

Each interval gives a daily sales rate; an exponentially weighted moving
average (EWMA) keeps a running rate where recent intervals count more, and an
exponentially weighted variance gives an uncertainty band. Between counts::

    expected stock = last count + stock in since - sales since

where "sales since" is the larger of the rate's prediction and any sales the
shopkeeper did record (recorded sales are a lower bound: recording is optional).

Products with no two counts yet fall back to their restock rhythm (how much
was delivered per day on average), which needs no counts at all.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

SECONDS_PER_DAY = 86400.0


class EventKind(str, Enum):
    COUNT = "count"  # a real count of everything on hand
    STOCK_IN = "stock_in"  # a delivery
    SALE = "sale"  # a sale the shopkeeper chose to record (optional)


@dataclass(frozen=True)
class StockEvent:
    kind: EventKind
    quantity: float
    at: datetime


@dataclass(frozen=True)
class Rate:
    per_day: float
    std: float
    intervals: int  # count-to-count intervals learned from (0 = restock rhythm)
    source: str  # "counts" | "restock rhythm"
    days: float = 0.0  # total days the rate was learned over


@dataclass
class StockEstimate:
    expected: float | None  # None until the product has been counted once
    low: float | None
    high: float | None
    rate: Rate | None
    last_count: float | None
    last_count_at: datetime | None
    days_since_count: float | None
    days_left: float | None  # at the expected rate; None if unknown or rate is 0
    stale: bool  # last count is too old to trust the estimate
    anomalies: list[str] = field(default_factory=list)


def _days(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / SECONDS_PER_DAY


class StockModel:
    """Learns a sales rate per product from its events and estimates stock.

    alpha: EWMA weight of the newest interval (0..1). Higher reacts faster to
    change (a festival week) but is noisier.
    band: half-width of the stock range in standard deviations (1.28 = an 80%
    interval). The variance has three parts: uncertainty in the rate, day-to-day
    randomness of sales (Poisson: variance = rate x days), and counting error.
    count_error: typical counting error as a share of the count (hidden rows).
    Calibrated on simulated shops to cover the true stock about 80% of the time
    (decision D-016); to be re-checked on real shop data.
    stale_after_days: estimates older than this ask for a new count.
    """

    def __init__(
        self,
        alpha: float = 0.4,
        band: float = 1.28,
        count_error: float = 0.2,
        stale_after_days: float = 10.0,
        min_interval_days: float = 0.5,
    ):
        if not 0 < alpha <= 1:
            raise ValueError("alpha must be in (0, 1]")
        self.alpha = alpha
        self.band = band
        self.count_error = count_error
        self.stale_after_days = stale_after_days
        self.min_interval_days = min_interval_days

    # ------------------------------------------------------------ learning

    def learn_rate(self, events: Iterable[StockEvent]) -> tuple[Rate | None, list[str]]:
        events = sorted(events, key=lambda e: e.at)
        counts = [e for e in events if e.kind is EventKind.COUNT]
        anomalies: list[str] = []
        rate = variance = None
        intervals = 0
        learned_days = 0.0

        for previous, current in zip(counts, counts[1:], strict=False):
            days = _days(previous.at, current.at)
            if days < self.min_interval_days:
                continue  # two counts minutes apart say nothing about speed
            inflow = sum(
                e.quantity
                for e in events
                if e.kind is EventKind.STOCK_IN and previous.at < e.at <= current.at
            )
            sold = previous.quantity + inflow - current.quantity
            if sold < 0:
                anomalies.append(
                    f"{current.at:%Y-%m-%d}: count is {-sold:g} higher than counts and "
                    "deliveries explain (unrecorded delivery or miscount)"
                )
                continue
            daily = sold / days
            if rate is None:
                rate, variance = daily, 0.0
            else:
                diff = daily - rate
                rate += self.alpha * diff
                variance = (1 - self.alpha) * (variance + self.alpha * diff * diff)
            intervals += 1
            learned_days += days

        if rate is not None:
            rate_out = Rate(rate, math.sqrt(variance), intervals, "counts", learned_days)
            return rate_out, anomalies
        return self._restock_rhythm(events), anomalies

    def _restock_rhythm(self, events: list[StockEvent]) -> Rate | None:
        deliveries = [e for e in events if e.kind is EventKind.STOCK_IN]
        if len(deliveries) < 2:
            return None
        span = _days(deliveries[0].at, deliveries[-1].at)
        if span < self.min_interval_days:
            return None
        # Everything delivered before the last delivery was sold over the span.
        delivered = sum(e.quantity for e in deliveries[:-1])
        per_day = delivered / span
        return Rate(per_day, per_day * 0.5, 0, "restock rhythm", span)  # wide band: a guess

    # ------------------------------------------------------------ estimate

    def estimate(self, events: Iterable[StockEvent], now: datetime) -> StockEstimate:
        events = sorted((e for e in events if e.at <= now), key=lambda e: e.at)
        rate, anomalies = self.learn_rate(events)
        counts = [e for e in events if e.kind is EventKind.COUNT]
        if not counts:
            return StockEstimate(None, None, None, rate, None, None, None, None, True, anomalies)

        last = counts[-1]
        days = max(0.0, _days(last.at, now))
        inflow = sum(e.quantity for e in events if e.kind is EventKind.STOCK_IN and e.at > last.at)
        recorded = sum(e.quantity for e in events if e.kind is EventKind.SALE and e.at > last.at)
        base = last.quantity + inflow

        count_var = (self.count_error * last.quantity) ** 2
        if rate is None:
            expected = max(0.0, base - recorded)
            spread = self.band * math.sqrt(count_var)
            days_left = None
        else:
            expected = max(0.0, base - max(recorded, rate.per_day * days))
            variance = (rate.std * days) ** 2 + rate.per_day * days + count_var
            spread = self.band * math.sqrt(variance)
            days_left = expected / rate.per_day if rate.per_day > 0 else None
        low = max(0.0, expected - spread)
        high = expected + spread

        return StockEstimate(
            expected=round(expected, 2),
            low=round(low, 2),
            high=round(high, 2),
            rate=rate,
            last_count=last.quantity,
            last_count_at=last.at,
            days_since_count=round(days, 2),
            days_left=round(days_left, 2) if days_left is not None else None,
            stale=days > self.stale_after_days,
            anomalies=anomalies,
        )
