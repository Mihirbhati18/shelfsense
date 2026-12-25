"""The shop's page for customers: a link that shows what is in stock, without numbers.

``/public/{code}`` is the only route meant for people outside the shop. It gives names
and labels, never quantities, sales, distributors, dates of single counts or ids.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Callable
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..stock.engine import StockEstimate
from ..stock.labels import Label, label_for
from .db import ProductRow, Shop, ShopProduct
from .schemas import ProductOut
from .services import product_out

_ORDER = {Label.AVAILABLE: 0, Label.FEW: 1, Label.ASK: 2}


class PageIn(BaseModel):
    open: bool
    whatsapp: str | None = None
    hidden: list[int] = Field(default_factory=list)

    @field_validator("whatsapp")
    @classmethod
    def _phone(cls, value: str | None) -> str | None:
        """Digits with the country code, as WhatsApp links need them."""
        digits = re.sub(r"\D", "", value or "").lstrip("0")
        if not digits:
            return None
        if len(digits) == 10:
            digits = "91" + digits
        if not 11 <= len(digits) <= 15:
            raise ValueError("give a 10-digit mobile number")
        return digits


class PageProduct(BaseModel):
    product: ProductOut
    label: Label
    hidden: bool


class PageOut(BaseModel):
    open: bool
    code: str | None
    whatsapp: str | None
    products: list[PageProduct]


class PublicItem(BaseModel):
    name: str
    label: Label


class PublicPage(BaseModel):
    shop: str
    whatsapp: str | None
    checked_days_ago: int | None
    items: list[PublicItem]


def register_page_routes(
    app: FastAPI,
    get_session: Callable,
    get_shop: Callable[[Session, int], Shop],
    estimates: Callable[[Session, int, datetime], dict[int, StockEstimate]],
) -> None:
    def stock_now(session: Session, shop_id: int) -> dict[int, StockEstimate]:
        return estimates(session, shop_id, datetime.now(timezone.utc).replace(tzinfo=None))

    def links(session: Session, shop_id: int) -> dict[int, ShopProduct]:
        rows = session.scalars(select(ShopProduct).where(ShopProduct.shop_id == shop_id))
        return {row.product_id: row for row in rows}

    def labelled(
        session: Session, stock: dict[int, StockEstimate]
    ) -> list[tuple[ProductOut, Label]]:
        rows = session.scalars(select(ProductRow).where(ProductRow.id.in_(stock)))
        found = [(product_out(row), label_for(stock[row.id])) for row in rows]
        return sorted(found, key=lambda x: (_ORDER[x[1]], x[0].display_name.lower()))

    def page_out(session: Session, shop: Shop) -> PageOut:
        hidden = {pid for pid, link in links(session, shop.id).items() if link.hidden}
        return PageOut(
            open=shop.page_open,
            code=shop.page_code,
            whatsapp=shop.whatsapp,
            products=[
                PageProduct(product=product, label=label, hidden=product.id in hidden)
                for product, label in labelled(session, stock_now(session, shop.id))
            ],
        )

    @app.get("/shops/{shop_id}/page", response_model=PageOut)
    def read_page(shop_id: int, session: Session = Depends(get_session)):
        """The shopkeeper's view: settings, and what customers would see."""
        return page_out(session, get_shop(session, shop_id))

    @app.put("/shops/{shop_id}/page", response_model=PageOut)
    def change_page(shop_id: int, body: PageIn, session: Session = Depends(get_session)):
        shop = get_shop(session, shop_id)
        known = links(session, shop_id)
        hidden = set(body.hidden)
        unknown = hidden - set(stock_now(session, shop_id)) - set(known)
        if unknown:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "product not in this shop")
        for product_id in hidden - set(known):
            known[product_id] = ShopProduct(shop_id=shop_id, product_id=product_id)
            session.add(known[product_id])
        for product_id, link in known.items():
            link.hidden = product_id in hidden
        shop.page_open, shop.whatsapp = body.open, body.whatsapp
        if shop.page_open and shop.page_code is None:
            shop.page_code = secrets.token_urlsafe(9)
        session.commit()
        return page_out(session, shop)

    @app.post("/shops/{shop_id}/page/new-link", response_model=PageOut)
    def new_link(shop_id: int, session: Session = Depends(get_session)):
        """Replace the link. The old one, and any printed QR code, stops working."""
        shop = get_shop(session, shop_id)
        shop.page_code = secrets.token_urlsafe(9)
        session.commit()
        return page_out(session, shop)

    @app.get("/public/{code}", response_model=PublicPage)
    def public_page(code: str, response: Response, session: Session = Depends(get_session)):
        shop = session.scalar(select(Shop).where(Shop.page_code == code, Shop.page_open))
        if shop is None:  # the same answer for closed and never existed
            raise HTTPException(status.HTTP_404_NOT_FOUND, "page not found")
        response.headers["X-Robots-Tag"] = "noindex"
        response.headers["Cache-Control"] = "no-store"
        hidden = {pid for pid, link in links(session, shop.id).items() if link.hidden}
        stock = {pid: est for pid, est in stock_now(session, shop.id).items() if pid not in hidden}
        ages = [e.days_since_count for e in stock.values() if e.days_since_count is not None]
        return PublicPage(
            shop=shop.name,
            whatsapp=shop.whatsapp,
            checked_days_ago=int(min(ages)) if ages else None,
            items=[
                PublicItem(name=product.display_name, label=label)
                for product, label in labelled(session, stock)
            ],
        )
