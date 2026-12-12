"""Shop simulation for evaluating stock estimation and reordering.

Simulated, not real shop data. Each product has a daily demand drawn from a
Poisson distribution with a weekend peak and, for some products, a demand
shift part-way through (a festival, a new school term). Deliveries arrive
after a lead time. Counts are imperfect: hidden stock behind the front row is
sometimes missed.

Three ways of running the shop are compared:

- ``shelfsense``: a count every ``count_every`` days, the daily order list,
  and an extra count whenever the list says "check"
- ``when_empty``: reorder only after noticing an empty shelf (from memory)
- ``fixed_weekly``: order the usual weekly amount every week
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import numpy as np

from .engine import EventKind, StockEvent, StockModel
from .reorder import Policy, Urgency, plan_line

START = datetime(2026, 1, 1, 20, 0)  # counts and orders happen at closing time


@dataclass
class ProductSpec:
    base_rate: float  # mean units sold per day
    shift_day: int | None  # day demand changes, if it does
    shift_factor: float
    pack_size: int


@dataclass
class Outcome:
    product_days: int = 0
    stockout_days: int = 0
    demand: int = 0
    lost: int = 0
    inventory_sum: float = 0.0
    orders: int = 0
    estimate_errors: list[float] = field(default_factory=list)
    in_range: int = 0
    estimates: int = 0

    @property
    def stockout_rate(self) -> float:
        return self.stockout_days / max(self.product_days, 1)

    @property
    def lost_share(self) -> float:
        return self.lost / max(self.demand, 1)

    @property
    def mean_inventory_days(self) -> float:
        """Average stock held, in days of average demand (cash tied up)."""
        return self.inventory_sum


def make_products(n: int, rng: np.random.Generator) -> list[ProductSpec]:
    products = []
    for _ in range(n):
        base = float(rng.choice([1, 2, 3, 5, 8, 12]))
        shifts = rng.random() < 0.4
        products.append(
            ProductSpec(
                base_rate=base,
                shift_day=int(rng.integers(40, 80)) if shifts else None,
                shift_factor=float(rng.choice([0.5, 1.6, 2.0])) if shifts else 1.0,
                pack_size=int(rng.choice([1, 6, 12, 24])),
            )
        )
    return products


def demand_on(spec: ProductSpec, day: int, rng: np.random.Generator) -> int:
    rate = spec.base_rate * (1.3 if day % 7 in (5, 6) else 0.9)  # weekend peak
    if spec.shift_day is not None and day >= spec.shift_day:
        rate *= spec.shift_factor
    return int(rng.poisson(rate))


def simulate(
    strategy: str,
    products: list[ProductSpec],
    days: int,
    seed: int,
    lead_days: int = 2,
    count_every: int = 7,
    miss_hidden: float = 0.15,
) -> Outcome:
    rng = np.random.default_rng(seed)
    model = StockModel()
    out = Outcome()
    for spec in products:
        demand_rng = np.random.default_rng(rng.integers(1 << 32))
        stock = int(math.ceil(spec.base_rate * 10))
        pipeline: dict[int, int] = {}  # arrival day -> units
        events = [StockEvent(EventKind.COUNT, stock, START)]
        weekly = spec.base_rate * 7
        policy = Policy(lead_days, 1.0, 7.0, spec.pack_size)
        next_count = count_every
        for day in range(1, days + 1):
            arrived = pipeline.pop(day, 0)
            if arrived:
                stock += arrived
                events.append(
                    StockEvent(EventKind.STOCK_IN, arrived, START + timedelta(days=day - 0.5))
                )
            wanted = demand_on(spec, day, demand_rng)
            sold = min(stock, wanted)
            stock -= sold
            out.product_days += 1
            out.demand += wanted
            out.lost += wanted - sold
            out.stockout_days += stock == 0 and wanted > sold
            out.inventory_sum += stock / max(spec.base_rate, 1e-9) / days / len(products)
            now = START + timedelta(days=day)
            on_order = sum(pipeline.values())

            if strategy == "shelfsense":
                if day >= next_count:
                    hidden = int(rng.binomial(stock, miss_hidden)) if stock else 0
                    events.append(StockEvent(EventKind.COUNT, stock - hidden, now))
                    next_count = day + count_every
                estimate = model.estimate(events, now)
                if estimate.expected is not None:
                    out.estimates += 1
                    out.estimate_errors.append(abs(estimate.expected - stock))
                    out.in_range += estimate.low - 1 <= stock <= estimate.high + 1
                if on_order == 0:
                    line = plan_line("p", estimate, policy)
                    if line is not None and line.urgency is Urgency.ORDER:
                        pipeline[day + lead_days] = line.units
                        out.orders += 1
                    elif line is not None:
                        next_count = day + 1  # "check": take a photo tomorrow
            elif strategy == "when_empty":
                if stock == 0 and on_order == 0:
                    units = math.ceil(weekly * 1.5 / spec.pack_size) * spec.pack_size
                    pipeline[day + lead_days] = units
                    out.orders += 1
            elif strategy == "fixed_weekly":
                if day % 7 == 0:
                    units = math.ceil(weekly / spec.pack_size) * spec.pack_size
                    pipeline[day + lead_days] = units
                    out.orders += 1
            else:
                raise ValueError(f"unknown strategy {strategy!r}")
    return out
