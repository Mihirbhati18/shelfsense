"""Setting up a shop: the starting product list, distributors, and lists from other software."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from functools import lru_cache

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..catalogue.models import Product, normalize_text
from ..catalogue.shop_import import read_shop_list
from ..catalogue.starter import starter_products
from ..stock.engine import EventKind
from .db import Distributor, ProductRow, ShopProduct, StockEventRow, utcnow
from .schemas import ProductOut
from .services import product_out, to_domain

SHOWN_ROWS = 5


class DistributorIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    lead_days: float = Field(default=2.0, ge=0, le=60)


class Supplied(BaseModel):
    product_id: int
    pack_size: int = Field(default=1, ge=1, le=10_000)


class SuppliedOut(BaseModel):
    product: ProductOut
    pack_size: int


class DistributorOut(DistributorIn):
    id: int
    products: list[SuppliedOut] = []


class SetupOut(BaseModel):
    products: int  # in the product list
    starter: int  # in the starting list
    starter_loaded: bool
    distributors: int
    without_distributor: int  # counted products nobody supplies yet


class StarterResult(BaseModel):
    added: int
    already_there: int


class RowProblem(BaseModel):
    row: int
    message: str


class ImportedRow(BaseModel):
    name: str
    stock: float | None


class ShopImportOut(BaseModel):
    saved: bool
    new_products: int
    known_products: int
    with_stock: int
    columns: dict[str, str]
    examples: list[ImportedRow]
    problem_count: int
    problems: list[RowProblem]


@lru_cache(maxsize=1)
def _starter() -> tuple[Product, ...]:
    return tuple(starter_products())


def register_setup_routes(
    app: FastAPI,
    get_session: Callable,
    get_shop: Callable,
    get_product: Callable,
    insert_product: Callable[[Session, Product], ProductRow],
    max_upload_mb: float,
) -> None:
    def match_known(session: Session) -> Callable[[Product], ProductRow | None]:
        """Find a product in the list by barcode, by identity, or by its full name.

        The full name catches a brand written twice: "Dettol" + "Dettol Handwash"
        and "Dettol" + "Handwash" are one product.
        """
        codes: dict[str, ProductRow] = {}
        names: dict[str, ProductRow] = {}
        for row in session.scalars(select(ProductRow).order_by(ProductRow.id)):
            item = to_domain(row)
            if row.barcode:
                codes[row.barcode] = row
            names.setdefault(row.key, row)
            names.setdefault(normalize_text(item.display_name), row)

        def find(item: Product) -> ProductRow | None:
            by_code = codes.get(item.barcode) if item.barcode else None
            return by_code or names.get(item.key) or names.get(normalize_text(item.display_name))

        return find

    def add_missing(session: Session, items: Iterable[Product]) -> int:
        find = match_known(session)
        missing = [i for i in items if find(i) is None]
        for item in missing:
            insert_product(session, item)
        session.commit()
        return len(missing)

    def supplied(session: Session, shop_id: int) -> dict[int, list[SuppliedOut]]:
        pairs = session.execute(
            select(ShopProduct, ProductRow)
            .join(ProductRow, ProductRow.id == ShopProduct.product_id)
            .where(ShopProduct.shop_id == shop_id, ShopProduct.distributor_id.is_not(None))
            .order_by(ProductRow.brand, ProductRow.product, ProductRow.id)
        )
        grouped: dict[int, list[SuppliedOut]] = {}
        for link, product in pairs:
            grouped.setdefault(link.distributor_id, []).append(
                SuppliedOut(product=product_out(product), pack_size=link.pack_size)
            )
        return grouped

    def distributor_out(session: Session, row: Distributor) -> DistributorOut:
        return DistributorOut(
            id=row.id,
            name=row.name,
            lead_days=row.lead_days,
            products=supplied(session, row.shop_id).get(row.id, []),
        )

    def get_distributor(session: Session, shop_id: int, distributor_id: int) -> Distributor:
        row = session.get(Distributor, distributor_id)
        if row is None or row.shop_id != shop_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "distributor not found")
        return row

    @app.get("/shops/{shop_id}/setup", response_model=SetupOut)
    def setup(shop_id: int, session: Session = Depends(get_session)):
        """What this shop has set up so far, and what is still missing."""
        get_shop(session, shop_id)
        find = match_known(session)
        counted = set(
            session.scalars(
                select(StockEventRow.product_id).where(StockEventRow.shop_id == shop_id)
            )
        )
        served = set(
            session.scalars(
                select(ShopProduct.product_id).where(
                    ShopProduct.shop_id == shop_id, ShopProduct.distributor_id.is_not(None)
                )
            )
        )
        return SetupOut(
            products=session.scalar(select(func.count()).select_from(ProductRow)),
            starter=len(_starter()),
            starter_loaded=all(find(i) is not None for i in _starter()),
            distributors=session.scalar(
                select(func.count()).select_from(Distributor).where(Distributor.shop_id == shop_id)
            ),
            without_distributor=len(counted - served),
        )

    @app.post("/products/starter", response_model=StarterResult)
    def load_starter(session: Session = Depends(get_session)):
        """Add the common Indian products to the product list. Safe to repeat."""
        added = add_missing(session, _starter())
        return StarterResult(added=added, already_there=len(_starter()) - added)

    @app.get("/shops/{shop_id}/distributors", response_model=list[DistributorOut])
    def list_distributors(shop_id: int, session: Session = Depends(get_session)):
        get_shop(session, shop_id)
        links = supplied(session, shop_id)
        rows = session.scalars(
            select(Distributor)
            .where(Distributor.shop_id == shop_id)
            .order_by(func.lower(Distributor.name), Distributor.id)
        )
        return [
            DistributorOut(
                id=r.id, name=r.name, lead_days=r.lead_days, products=links.get(r.id, [])
            )
            for r in rows
        ]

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
        return distributor_out(session, row)

    @app.put("/shops/{shop_id}/distributors/{distributor_id}", response_model=DistributorOut)
    def change_distributor(
        shop_id: int,
        distributor_id: int,
        body: DistributorIn,
        session: Session = Depends(get_session),
    ):
        row = get_distributor(session, shop_id, distributor_id)
        row.name, row.lead_days = body.name, body.lead_days
        session.commit()
        return distributor_out(session, row)

    @app.delete("/shops/{shop_id}/distributors/{distributor_id}", response_model=DistributorOut)
    def remove_distributor(
        shop_id: int, distributor_id: int, session: Session = Depends(get_session)
    ):
        """Remove a distributor. Its products stay, with no distributor."""
        row = get_distributor(session, shop_id, distributor_id)
        gone = distributor_out(session, row)
        for link in session.scalars(
            select(ShopProduct).where(ShopProduct.distributor_id == distributor_id)
        ):
            link.distributor_id = None
        session.flush()
        session.delete(row)
        session.commit()
        return gone

    @app.put(
        "/shops/{shop_id}/distributors/{distributor_id}/products", response_model=DistributorOut
    )
    def set_supplied(
        shop_id: int,
        distributor_id: int,
        body: list[Supplied],
        session: Session = Depends(get_session),
    ):
        """Everything this distributor supplies. A product moves here from another one."""
        row = get_distributor(session, shop_id, distributor_id)
        wanted = {s.product_id: s.pack_size for s in body}
        for product_id in wanted:
            get_product(session, product_id)
        links = {
            link.product_id: link
            for link in session.scalars(select(ShopProduct).where(ShopProduct.shop_id == shop_id))
        }
        for product_id, link in links.items():
            if link.distributor_id == distributor_id and product_id not in wanted:
                link.distributor_id = None
        for product_id, pack_size in wanted.items():
            link = links.get(product_id)
            if link is None:
                link = ShopProduct(shop_id=shop_id, product_id=product_id)
                session.add(link)
            link.distributor_id, link.pack_size = distributor_id, pack_size
        session.commit()
        return distributor_out(session, row)

    @app.post("/shops/{shop_id}/import", response_model=ShopImportOut)
    async def import_shop_list(
        shop_id: int,
        file: UploadFile = File(...),
        save: bool = False,
        session: Session = Depends(get_session),
    ):
        """Products and stock from billing software. Nothing changes unless ``save`` is set."""
        get_shop(session, shop_id)
        data = await file.read()
        if len(data) > max_upload_mb * 1024 * 1024:
            raise HTTPException(413, "file too large")
        try:
            found = read_shop_list(data)
        except ValueError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
        find = match_known(session)
        rows = {item.key: find(item) for item in found.products}
        new = [item for item in found.products if rows[item.key] is None]
        if save:
            for item in new:
                rows[item.key] = insert_product(session, item)
            session.flush()
            # Two names in the file can be one product in the list: add their stock up.
            totals: dict[int, float] = {}
            for key, quantity in found.stock.items():
                totals[rows[key].id] = totals.get(rows[key].id, 0.0) + quantity
            now = utcnow()
            for product_id, quantity in totals.items():
                session.add(
                    StockEventRow(
                        shop_id=shop_id,
                        product_id=product_id,
                        kind=EventKind.COUNT.value,
                        quantity=quantity,
                        at=now,
                        source="import",
                    )
                )
            session.commit()
        return ShopImportOut(
            saved=save,
            new_products=len(new),
            known_products=len(found.products) - len(new),
            with_stock=len(found.stock),
            columns=found.columns,
            examples=[
                ImportedRow(name=i.display_name, stock=found.stock.get(i.key))
                for i in found.products[:SHOWN_ROWS]
            ],
            problem_count=len(found.errors),
            problems=[RowProblem(row=e.row, message=e.message) for e in found.errors[:SHOWN_ROWS]],
        )
