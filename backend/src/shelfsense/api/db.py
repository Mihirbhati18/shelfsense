"""Database schema (SQLAlchemy 2.0). Runs on SQLite and PostgreSQL.

Embeddings are stored as raw float32 bytes with their dimension and model
name, so a shop's reference index can be rebuilt in memory, and references
made by a different model are never mixed into the same search.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    create_engine,
    event,
    false,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Shop(Base):
    __tablename__ = "shops"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    # The page for customers: closed until the shopkeeper opens it.
    page_open: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    page_code: Mapped[str | None] = mapped_column(String(20), unique=True, index=True)
    whatsapp: Mapped[str | None] = mapped_column(String(15))  # digits with country code
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProductRow(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    barcode: Mapped[str | None] = mapped_column(String(14), unique=True, index=True)
    key: Mapped[str] = mapped_column(String(400), unique=True)  # normalised identity
    brand: Mapped[str] = mapped_column(String(120))
    product: Mapped[str] = mapped_column(String(200))
    variant: Mapped[str | None] = mapped_column(String(120))
    size: Mapped[str | None] = mapped_column(String(60))
    mrp: Mapped[float | None] = mapped_column(Float)
    pack_type: Mapped[str] = mapped_column(String(20), default="single")
    units_per_pack: Mapped[int] = mapped_column(Integer, default=1)
    category: Mapped[str | None] = mapped_column(String(120))
    source: Mapped[str | None] = mapped_column(String(60))


class ReferenceRow(Base):
    __tablename__ = "product_references"  # "references" is reserved in SQL

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    status: Mapped[str] = mapped_column(String(20))  # pending | trusted | quarantined
    confirmations: Mapped[int] = mapped_column(Integer, default=1)
    model: Mapped[str] = mapped_column(String(60))
    dim: Mapped[int] = mapped_column(Integer)
    embedding: Mapped[bytes] = mapped_column(LargeBinary)
    image_path: Mapped[str] = mapped_column(String(300))
    source: Mapped[str] = mapped_column(String(20))  # barcode | choice | scan
    # The packet this was cut from, so that undoing the answer also removes the lesson.
    scan_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("scan_items.id", name="fk_product_references_scan_item"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    product: Mapped[ProductRow] = relationship()


class Scan(Base):
    __tablename__ = "scans"

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    image_path: Mapped[str] = mapped_column(String(300))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    duration_ms: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    items: Mapped[list[ScanItem]] = relationship(
        back_populates="scan", cascade="all, delete-orphan", order_by="ScanItem.id"
    )


class ScanItem(Base):
    __tablename__ = "scan_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id"), index=True)
    x1: Mapped[float] = mapped_column(Float)
    y1: Mapped[float] = mapped_column(Float)
    x2: Mapped[float] = mapped_column(Float)
    y2: Mapped[float] = mapped_column(Float)
    level: Mapped[str] = mapped_column(String(10))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"))
    similarity: Mapped[float] = mapped_column(Float)
    options: Mapped[list] = mapped_column(JSON, default=list)  # candidate product ids
    reasons: Mapped[list] = mapped_column(JSON, default=list)
    confirmed_product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"))

    scan: Mapped[Scan] = relationship(back_populates="items")


class Distributor(Base):
    __tablename__ = "distributors"

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    lead_days: Mapped[float] = mapped_column(Float, default=2.0)


class ShopProduct(Base):
    """How one shop stocks one product: who supplies it and how it is ordered."""

    __tablename__ = "shop_products"
    __table_args__ = (UniqueConstraint("shop_id", "product_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    distributor_id: Mapped[int | None] = mapped_column(ForeignKey("distributors.id"))
    pack_size: Mapped[int] = mapped_column(Integer, default=1)
    safety_days: Mapped[float] = mapped_column(Float, default=1.0)
    cover_days: Mapped[float] = mapped_column(Float, default=7.0)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    # Left off the page for customers.
    hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class StockEventRow(Base):
    __tablename__ = "stock_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # count | stock_in | sale
    quantity: Mapped[float] = mapped_column(Float)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(20))  # scan | manual | delivery | voice
    scan_id: Mapped[int | None] = mapped_column(ForeignKey("scans.id"))


def make_engine(url: str):
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=connect_args, future=True)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _foreign_keys(dbapi_connection, _record):  # pragma: no cover - trivial
            dbapi_connection.execute("PRAGMA foreign_keys=ON")

    return engine


def session_factory(engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    session = factory()
    try:
        yield session
    finally:
        session.close()
