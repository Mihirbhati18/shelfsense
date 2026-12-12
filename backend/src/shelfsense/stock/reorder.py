"""Reorder planning: one daily order list, grouped by distributor.

A product goes on the list when its stock will not last until the next
delivery could arrive (lead time) plus a safety margin::

    order when  days left <= lead days + safety days
    quantity    = rate x (lead + safety + cover days) - expected stock
                  rounded up to whole packs (a carton of 48, a box of 12)

Uncertain estimates (an old count, a rate guessed from restock rhythm) say
"check" instead of "order", so the shopkeeper takes a photo before spending.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from enum import Enum

from .engine import StockEstimate


class Urgency(str, Enum):
    ORDER = "order"  # will run out before a delivery can arrive
    CHECK = "check"  # probably low, but the estimate is not trustworthy


@dataclass(frozen=True)
class Policy:
    lead_days: float = 2.0  # order today, delivered in this many days
    safety_days: float = 1.0  # buffer for demand spikes and late deliveries
    cover_days: float = 7.0  # how long an order should last after it arrives
    pack_size: int = 1  # units per pack the distributor sells
    priority: int = 0  # higher first: best-sellers and must-haves


@dataclass(frozen=True)
class OrderLine:
    product_key: str
    urgency: Urgency
    units: int
    packs: int
    days_left: float
    priority: int
    reason: str


def plan_line(product_key: str, estimate: StockEstimate, policy: Policy) -> OrderLine | None:
    """The order line for one product, or None if nothing is needed yet."""
    rate = estimate.rate
    if estimate.expected is None or rate is None or rate.per_day <= 0:
        return None
    days_left = estimate.expected / rate.per_day
    if days_left > policy.lead_days + policy.safety_days:
        return None

    horizon = policy.lead_days + policy.safety_days + policy.cover_days
    needed = max(0.0, rate.per_day * horizon - estimate.expected)
    packs = max(1, math.ceil(needed / policy.pack_size))
    uncertain = estimate.stale or rate.source != "counts"
    if uncertain:
        left = (
            "May have run out"
            if estimate.expected < 1
            else f"Probably about {estimate.expected:.0f} left"
        )
        reason = (
            f"{left}. Last counted {estimate.days_since_count:.0f} days ago, "
            "so a quick photo will confirm."
            if estimate.stale
            else f"{left}. Sales speed is guessed from deliveries so far."
        )
    else:
        left = (
            "May have run out" if estimate.expected < 1 else f"About {estimate.expected:.0f} left"
        )
        reason = f"{left}, selling about {rate.per_day:.1f} a day."
    return OrderLine(
        product_key=product_key,
        urgency=Urgency.CHECK if uncertain else Urgency.ORDER,
        units=packs * policy.pack_size,
        packs=packs,
        days_left=round(days_left, 1),
        priority=policy.priority,
        reason=reason,
    )


def order_list(
    estimates: dict[str, StockEstimate],
    policies: dict[str, Policy],
    distributor_of: dict[str, str],
    max_lines: int = 15,
) -> dict[str, list[OrderLine]]:
    """Today's order lines grouped by distributor, most urgent first.

    At most ``max_lines`` lines in total, so the list stays short enough to act
    on; must-haves and products closest to running out come first.
    """
    lines = []
    for key, estimate in estimates.items():
        line = plan_line(key, estimate, policies.get(key, Policy()))
        if line is not None:
            lines.append(line)
    lines.sort(key=lambda line: (line.urgency is not Urgency.ORDER, -line.priority, line.days_left))
    grouped: dict[str, list[OrderLine]] = defaultdict(list)
    for line in lines[:max_lines]:
        grouped[distributor_of.get(line.product_key, "Unassigned")].append(line)
    return dict(grouped)


def not_moving(estimates: dict[str, StockEstimate], min_days: float = 30.0) -> list[str]:
    """Products with stock on hand and no sales across ``min_days`` of counts.

    Money is tied up in them; the shopkeeper may stop reordering or discount.
    """
    return sorted(
        key
        for key, est in estimates.items()
        if est.rate is not None
        and est.rate.source == "counts"
        and est.rate.per_day == 0
        and est.rate.days >= min_days
        and (est.expected or 0) > 0
    )


def whatsapp_message(distributor: str, lines: list[OrderLine], names: dict[str, str]) -> str:
    """Ready-to-send order text for one distributor."""
    rows = [f"Order for {distributor}:"]
    for line in lines:
        if line.urgency is Urgency.ORDER:
            name = names.get(line.product_key, line.product_key)
            unit = "pack" if line.packs == 1 else "packs"
            rows.append(f"- {name}: {line.packs} {unit} ({line.units} pcs)")
    rows.append("Thank you")
    return "\n".join(rows)
