from datetime import datetime, timedelta

import pytest

from shelfsense.stock.engine import EventKind, Rate, StockEstimate, StockEvent, StockModel
from shelfsense.stock.reorder import (
    OrderLine,
    Policy,
    Urgency,
    not_moving,
    order_list,
    plan_line,
    whatsapp_message,
)

T0 = datetime(2026, 12, 1, 9, 0)


def est(expected, per_day, source="counts", stale=False, days=10.0, since=1.0):
    return StockEstimate(
        expected=expected,
        low=expected,
        high=expected,
        rate=Rate(per_day, 0.0, 2, source, days),
        last_count=expected,
        last_count_at=T0,
        days_since_count=since,
        days_left=expected / per_day if per_day else None,
        stale=stale,
    )


def test_enough_stock_is_not_ordered():
    assert plan_line("maggi", est(30, 6), Policy(lead_days=2, safety_days=1)) is None


def test_order_quantity_rounded_to_packs():
    # 6/day, 12 left -> 2 days left <= 2 + 1. Needs 6 x (2+1+7) - 12 = 48 -> 1 carton of 48.
    line = plan_line("maggi", est(12, 6), Policy(2, 1, 7, pack_size=48))
    assert (line.urgency, line.packs, line.units, line.days_left) == (Urgency.ORDER, 1, 48, 2.0)
    # Same need in boxes of 20 -> 3 boxes.
    assert plan_line("maggi", est(12, 6), Policy(2, 1, 7, pack_size=20)).packs == 3


def test_uncertain_estimates_ask_for_a_check():
    stale = plan_line("surf", est(2, 1, stale=True, since=14), Policy())
    guessed = plan_line("surf", est(2, 1, source="restock rhythm"), Policy())
    assert stale.urgency is guessed.urgency is Urgency.CHECK
    assert "photo" in stale.reason and "deliveries" in guessed.reason


def test_unknown_or_zero_rate_is_skipped():
    no_rate = StockEstimate(5, 5, 5, None, 5, T0, 1, None, False)
    assert plan_line("x", no_rate, Policy()) is None
    assert plan_line("x", est(5, 0), Policy()) is None


def test_order_list_groups_sorts_and_caps():
    estimates = {
        "maggi": est(4, 6),  # 0.7 days left
        "parle": est(10, 5),  # 2 days left
        "salt": est(2, 1, stale=True, since=12),  # check
        "dettol": est(100, 1),  # fine
        "milk": est(6, 3),  # 2 days left, must-have
    }
    policies = {"milk": Policy(priority=5)}
    distributor = {"maggi": "Sharma", "parle": "Sharma", "milk": "Gupta"}
    grouped = order_list(estimates, policies, distributor)
    assert [o.product_key for o in grouped["Sharma"]] == ["maggi", "parle"]
    assert [o.product_key for o in grouped["Gupta"]] == ["milk"]
    assert [o.product_key for o in grouped["Unassigned"]] == ["salt"]
    flat = [o.product_key for lines in grouped.values() for o in lines]
    assert "dettol" not in flat
    capped = order_list(estimates, policies, distributor, max_lines=1)
    assert [o.product_key for ls in capped.values() for o in ls] == ["milk"]  # priority first


def test_not_moving_needs_a_month_of_counts():
    model = StockModel()
    day = lambda n: T0 + timedelta(days=n)  # noqa: E731
    dusty = [StockEvent(EventKind.COUNT, 6, day(0)), StockEvent(EventKind.COUNT, 6, day(35))]
    recent = [StockEvent(EventKind.COUNT, 6, day(30)), StockEvent(EventKind.COUNT, 6, day(35))]
    empty = [StockEvent(EventKind.COUNT, 0, day(0)), StockEvent(EventKind.COUNT, 0, day(35))]
    selling = [StockEvent(EventKind.COUNT, 30, day(0)), StockEvent(EventKind.COUNT, 6, day(35))]
    estimates = {
        name: model.estimate(events, day(36))
        for name, events in {
            "horlicks": dusty,
            "new": recent,
            "empty": empty,
            "maggi": selling,
        }.items()
    }
    assert not_moving(estimates) == ["horlicks"]


def test_whatsapp_message_lists_only_orders():
    lines = [
        OrderLine("1", Urgency.ORDER, 48, 1, 0.5, 0, ""),
        OrderLine("2", Urgency.ORDER, 40, 2, 1.0, 0, ""),
        OrderLine("3", Urgency.CHECK, 12, 1, 1.0, 0, ""),
    ]
    text = whatsapp_message("Sharma Traders", lines, {"1": "Maggi Masala 70 g", "2": "Parle-G"})
    assert text.splitlines() == [
        "Order for Sharma Traders:",
        "- Maggi Masala 70 g: 1 pack (48 pcs)",
        "- Parle-G: 2 packs (40 pcs)",
        "Thank you",
    ]


@pytest.mark.parametrize("lead", [1, 3])
def test_longer_lead_time_orders_earlier(lead):
    line = plan_line("maggi", est(15, 6), Policy(lead_days=lead, safety_days=1))
    assert (line is not None) == (lead + 1 >= 15 / 6)


def test_reasons_are_plain_sentences():
    stale = plan_line("x", est(0.4, 1, stale=True, since=14), Policy())
    assert (
        stale.reason == "May have run out. Last counted 14 days ago, so a quick photo will confirm."
    )
    sure = plan_line("x", est(5, 3), Policy())
    assert sure.reason == "About 5 left, selling about 3.0 a day."
    empty = plan_line("x", est(0.3, 3), Policy())
    assert empty.reason == "May have run out, selling about 3.0 a day."
