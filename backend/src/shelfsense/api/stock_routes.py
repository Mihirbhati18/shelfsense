"""Stock and reorder endpoints.

- ``POST /shops/{shop_id}/distributors``
- ``PUT  /shops/{shop_id}/products/{product_id}/settings``  (distributor, pack size, priority)
- ``POST /shops/{shop_id}/stock/events``  (a count, a delivery or a recorded sale)
- ``POST /shops/{shop_id}/scans/{scan_id}/counts``  (turn a scan into counts)
- ``GET  /shops/{shop_id}/stock``  (estimated stock per product)
- ``GET  /shops/{shop_id}/reorder``  (today's order list by distributor)
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..stock.engine import EventKind, StockEvent, StockModel
from ..stock.reorder import Policy, not_moving, order_list, whatsapp_message
from .db import Distributor, ProductRow, Scan, ShopProduct, StockEventRow
from .schemas import ProductOut
from .services import product_out, to_domain

# ------------------------------------------------------------------ bodies


class DistributorIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    lead_days: float = Field(default=2.0, ge=0, le=60)


class DistributorOut(DistributorIn):
    id: int


class SettingsIn(BaseModel):
    distributor_id: int | None = None
    pack_size: int = Field(default=1, ge=1)
    safety_days: float = Field(default=1.0, ge=0)
    cover_days: float = Field(default=7.0, gt=0)
    priority: int = 0


class EventIn(BaseModel):
    product_id: int
    kind: EventKind
    quantity: float = Field(ge=0)
    at: datetime | None = None


class EventOut(BaseModel):
    id: int
    product_id: int
    kind: str
    quantity: float
    at: datetime
    source: str


class ScanCountsIn(BaseModel):
    # Units the photo could not see (behind the front row, in the godown).
    hidden: dict[int, float] = Field(default_factory=dict)
    # Scan items the shopkeeper said are none of the suggestions.
    skip: list[int] = Field(default_factory=list)


class StockOut(BaseModel):
    product: ProductOut
    expected: float | None
    low: float | None
    high: float | None
    per_day: float | None
    rate_source: str | None
    days_left: float | None
    last_count: float | None
    days_since_count: float | None
    stale: bool
    anomalies: list[str]


class OrderLineOut(BaseModel):
    product: ProductOut
    urgency: str
    packs: int
    units: int
    days_left: float
    reason: str


class DistributorOrder(BaseModel):
    distributor: str
    lines: list[OrderLineOut]
    message: str


class ReorderOut(BaseModel):
    orders: list[DistributorOrder]
    not_moving: list[ProductOut]


# ------------------------------------------------------------------ helpers


def _utc(dt: datetime) -> datetime:
    """Naive UTC: SQLite returns naive datetimes, PostgreSQL aware ones."""
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def register_stock_routes(
    app: FastAPI,
    get_session: Callable,
    get_shop: Callable,
    get_product: Callable,
    model: StockModel | None = None,
) -> None:
    model = model or StockModel()

    def events_by_product(session: Session, shop_id: int, until: datetime):
        rows = session.scalars(
            select(StockEventRow)
            .where(StockEventRow.shop_id == shop_id)
            .order_by(StockEventRow.at, StockEventRow.id)
        )
        grouped: dict[int, list[StockEvent]] = defaultdict(list)
        for row in rows:
            at = _utc(row.at)
            if at <= until:
                grouped[row.product_id].append(StockEvent(EventKind(row.kind), row.quantity, at))
        return grouped

    def add_event(session, shop_id, product_id, kind, quantity, at, source, scan_id=None):
        row = StockEventRow(
            shop_id=shop_id,
            product_id=product_id,
            kind=kind.value,
            quantity=quantity,
            at=at,
            source=source,
            scan_id=scan_id,
        )
        session.add(row)
        return row

    def event_out(row: StockEventRow) -> EventOut:
        return EventOut(
            id=row.id,
            product_id=row.product_id,
            kind=row.kind,
            quantity=row.quantity,
            at=row.at,
            source=row.source,
        )

    @app.post(
        "/shops/{shop_id}/distributors",
        response_model=DistributorOut,
        status_code=status.HTTP_201_CREATED,
    )
    def create_distributor(
        shop_id: int, body: DistributorIn, session: Session = Depends(get_session)
    ):
        get_shop(session, shop_id)
        row = Distributor(shop_id=shop_id, name=body.name, lead_days=body.lead_days)
        session.add(row)
        session.commit()
        return DistributorOut(id=row.id, name=row.name, lead_days=row.lead_days)

    @app.put("/shops/{shop_id}/products/{product_id}/settings", response_model=SettingsIn)
    def set_settings(
        shop_id: int, product_id: int, body: SettingsIn, session: Session = Depends(get_session)
    ):
        get_shop(session, shop_id)
        get_product(session, product_id)
        if body.distributor_id is not None:
            dist = session.get(Distributor, body.distributor_id)
            if dist is None or dist.shop_id != shop_id:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "distributor not found")
        row = session.scalar(
            select(ShopProduct).where(
                ShopProduct.shop_id == shop_id, ShopProduct.product_id == product_id
            )
        )
        if row is None:
            row = ShopProduct(shop_id=shop_id, product_id=product_id)
            session.add(row)
        for field_name, value in body.model_dump().items():
            setattr(row, field_name, value)
        session.commit()
        return body

    @app.post(
        "/shops/{shop_id}/stock/events",
        response_model=EventOut,
        status_code=status.HTTP_201_CREATED,
    )
    def record_event(shop_id: int, body: EventIn, session: Session = Depends(get_session)):
        get_shop(session, shop_id)
        get_product(session, body.product_id)
        source = {"count": "manual", "stock_in": "delivery", "sale": "voice"}[body.kind.value]
        row = add_event(
            session,
            shop_id,
            body.product_id,
            body.kind,
            body.quantity,
            _utc(body.at) if body.at else _now(),
            source,
        )
        session.commit()
        return event_out(row)

    @app.post(
        "/shops/{shop_id}/scans/{scan_id}/counts",
        response_model=list[EventOut],
        status_code=status.HTTP_201_CREATED,
    )
    def counts_from_scan(
        shop_id: int, scan_id: int, body: ScanCountsIn, session: Session = Depends(get_session)
    ):
        """Record a count for every product seen in the scan, plus hidden units.

        Saving again replaces the earlier count from the same photo, so a corrected
        answer does not leave the wrong product in stock.
        """
        scan = session.get(Scan, scan_id)
        if scan is None or scan.shop_id != shop_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "scan not found")
        visible = Counter(
            item.confirmed_product_id or item.product_id
            for item in scan.items
            if item.confirmed_product_id
            or (item.product_id and item.level in ("green", "yellow") and item.id not in body.skip)
        )
        for product_id in body.hidden:
            get_product(session, product_id)
        totals = {
            pid: visible.get(pid, 0) + body.hidden.get(pid, 0) for pid in {*visible, *body.hidden}
        }
        session.execute(
            delete(StockEventRow).where(
                StockEventRow.scan_id == scan_id, StockEventRow.kind == EventKind.COUNT.value
            )
        )
        at = _utc(scan.created_at)
        rows = [
            add_event(session, shop_id, pid, EventKind.COUNT, qty, at, "scan", scan_id)
            for pid, qty in sorted(totals.items())
        ]
        session.commit()
        return [event_out(r) for r in rows]

    @app.get("/shops/{shop_id}/stock", response_model=list[StockOut])
    def stock(shop_id: int, now: datetime | None = None, session: Session = Depends(get_session)):
        get_shop(session, shop_id)
        moment = _utc(now) if now else _now()
        result = []
        for product_id, events in sorted(events_by_product(session, shop_id, moment).items()):
            est = model.estimate(events, moment)
            result.append(
                StockOut(
                    product=product_out(get_product(session, product_id)),
                    expected=est.expected,
                    low=est.low,
                    high=est.high,
                    per_day=round(est.rate.per_day, 3) if est.rate else None,
                    rate_source=est.rate.source if est.rate else None,
                    days_left=est.days_left,
                    last_count=est.last_count,
                    days_since_count=est.days_since_count,
                    stale=est.stale,
                    anomalies=est.anomalies,
                )
            )
        return result

    @app.get("/shops/{shop_id}/reorder", response_model=ReorderOut)
    def reorder(shop_id: int, now: datetime | None = None, session: Session = Depends(get_session)):
        get_shop(session, shop_id)
        moment = _utc(now) if now else _now()
        events = events_by_product(session, shop_id, moment)
        estimates = {str(pid): model.estimate(ev, moment) for pid, ev in events.items()}

        settings = {
            s.product_id: s
            for s in session.scalars(select(ShopProduct).where(ShopProduct.shop_id == shop_id))
        }
        distributors = {
            d.id: d
            for d in session.scalars(select(Distributor).where(Distributor.shop_id == shop_id))
        }
        policies, distributor_of = {}, {}
        for key in estimates:
            s = settings.get(int(key))
            dist = distributors.get(s.distributor_id) if s and s.distributor_id else None
            policies[key] = Policy(
                lead_days=dist.lead_days if dist else 2.0,
                safety_days=s.safety_days if s else 1.0,
                cover_days=s.cover_days if s else 7.0,
                pack_size=s.pack_size if s else 1,
                priority=s.priority if s else 0,
            )
            if dist:
                distributor_of[key] = dist.name

        products: dict[int, ProductRow] = {
            pid: get_product(session, pid) for pid in map(int, estimates)
        }
        names = {str(pid): to_domain(row).display_name for pid, row in products.items()}
        orders = []
        for name, lines in order_list(estimates, policies, distributor_of).items():
            orders.append(
                DistributorOrder(
                    distributor=name,
                    lines=[
                        OrderLineOut(
                            product=product_out(products[int(line.product_key)]),
                            urgency=line.urgency.value,
                            packs=line.packs,
                            units=line.units,
                            days_left=line.days_left,
                            reason=line.reason,
                        )
                        for line in lines
                    ],
                    message=whatsapp_message(name, lines, names),
                )
            )
        slow = [product_out(products[int(k)]) for k in not_moving(estimates)]
        return ReorderOut(orders=orders, not_moving=slow)
