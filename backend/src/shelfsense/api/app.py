"""FastAPI application.

    uvicorn shelfsense.api.main:app --reload     (settings from environment)

Endpoints (all JSON unless noted):

- ``GET  /health``
- ``POST /shops``, ``GET /shops/{shop_id}``
- ``GET  /products?q=``, ``POST /products``, ``POST /products/import`` (CSV upload),
  ``GET /products/{id}``, ``GET /products/barcode/{code}``
- ``POST /shops/{shop_id}/references`` (image upload + barcode or product_id)
- ``POST /shops/{shop_id}/references/{ref_id}/confirm``
- ``POST /shops/{shop_id}/scans`` (shelf photo upload), ``GET /shops/{shop_id}/scans/{scan_id}``
- ``POST /shops/{shop_id}/scans/{scan_id}/items/{item_id}/confirm``
"""

from __future__ import annotations

import logging
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import __version__
from ..catalogue import barcodes
from ..catalogue.io import load_catalogue
from ..catalogue.models import Product
from ..recognition.barcode_photo import read_barcode
from ..recognition.decision import Level, Thresholds
from ..recognition.detection import Box, Detector, FixedBoxes, crop
from ..recognition.embeddings import l2_normalize
from ..recognition.index import RefStatus
from ..recognition.ocr import TextMatcher
from ..recognition.shelf import ShelfRecognizer
from ..recognition.trust import Lesson, settle
from .config import Settings
from .db import (
    Base,
    ProductRow,
    ReferenceRow,
    Scan,
    ScanItem,
    Shop,
    ShopProduct,
    StockEventRow,
    make_engine,
    session_factory,
)
from .page_routes import register_page_routes
from .schemas import (
    BarcodeOut,
    BoxOut,
    ConfirmIn,
    ImportResult,
    ProductIn,
    ProductMatch,
    ProductOut,
    ReferenceOut,
    ScanItemOut,
    ScanOut,
    ShopIn,
    ShopOut,
    UndoIn,
)
from .services import (
    MediaStore,
    ShopIndexCache,
    Vision,
    catalogue_index,
    decode_image,
    load_vision,
    product_out,
)
from .setup_routes import register_setup_routes
from .stock_routes import register_stock_routes

log = logging.getLogger("shelfsense.api")
PROMOTE_AFTER = 3


def create_app(
    settings: Settings | None = None,
    vision_factory: Callable[[Settings], Vision] = load_vision,
    create_tables: bool = True,
) -> FastAPI:
    settings = settings or Settings.from_env()
    engine = make_engine(settings.database_url)
    if create_tables:
        Base.metadata.create_all(engine)
    sessions = session_factory(engine)
    media = MediaStore(settings.media_dir)
    state: dict[str, object] = {}

    app = FastAPI(title="ShelfSense API", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type"],
        expose_headers=["X-Process-Time-Ms"],
    )

    # ------------------------------------------------------------ plumbing

    def get_session() -> Iterator[Session]:
        session = sessions()
        try:
            yield session
        finally:
            session.close()

    def vision() -> Vision:
        if "vision" not in state:  # models load once, on first use
            state["vision"] = vision_factory(settings)
            state["cache"] = ShopIndexCache(state["vision"], media)
        return state["vision"]  # type: ignore[return-value]

    def cache() -> ShopIndexCache:
        vision()
        return state["cache"]  # type: ignore[return-value]

    @app.middleware("http")
    async def timing(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        ms = (time.perf_counter() - started) * 1000
        response.headers["X-Process-Time-Ms"] = f"{ms:.1f}"
        log.info("%s %s %s %.1fms", request.method, request.url.path, response.status_code, ms)
        return response

    async def read_image(upload: UploadFile):
        data = await upload.read()
        if len(data) > settings.max_upload_mb * 1024 * 1024:
            raise HTTPException(413, "image too large")
        image = decode_image(data)
        if image is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "not a readable image")
        return image

    def get_shop(session: Session, shop_id: int) -> Shop:
        shop = session.get(Shop, shop_id)
        if shop is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "shop not found")
        return shop

    def get_product(session: Session, product_id: int) -> ProductRow:
        row = session.get(ProductRow, product_id)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "product not found")
        return row

    def reference_out(row: ReferenceRow) -> ReferenceOut:
        return ReferenceOut(
            id=row.id,
            product=product_out(row.product),
            status=row.status,
            confirmations=row.confirmations,
            source=row.source,
        )

    def settle_trust(session: Session, shop_id: int, product_ids: set[int]) -> None:
        """Work out again which references of these products are trusted."""
        session.flush()
        model = vision().model_name
        rows = session.execute(
            select(ReferenceRow, ScanItem.scan_id)
            .outerjoin(ScanItem, ReferenceRow.scan_item_id == ScanItem.id)
            .where(ReferenceRow.shop_id == shop_id, ReferenceRow.model == model)
            .order_by(ReferenceRow.id)
        ).all()
        vectors = {
            row.id: l2_normalize(np.frombuffer(row.embedding, dtype=np.float32).reshape(1, -1))[0]
            for row, _ in rows
        }
        for product_id in product_ids:
            others = [
                vectors[row.id]
                for row, _ in rows
                if row.product_id != product_id and row.status == RefStatus.TRUSTED.value
            ]
            lessons = [
                Lesson(
                    row.id,
                    vectors[row.id],
                    photo=("scan", scan_id) if scan_id is not None else ("photo", row.id),
                    proven=row.source == "barcode" or row.confirmations >= PROMOTE_AFTER,
                )
                for row, scan_id in rows
                if row.product_id == product_id
            ]
            statuses = settle(lessons, np.stack(others) if others else None)
            for row, _ in rows:
                if row.id in statuses:
                    row.status = statuses[row.id].value

    def add_reference(
        session, shop_id, product, image, status_, source, scan_item_id=None
    ) -> ReferenceRow:
        v = vision()
        vector = v.embedder.embed([image])[0].astype("float32")
        row = ReferenceRow(
            shop_id=shop_id,
            product_id=product.id,
            status=status_.value,
            model=v.model_name,
            dim=int(vector.shape[0]),
            embedding=vector.tobytes(),
            image_path="",
            source=source,
            scan_item_id=scan_item_id,
        )
        session.add(row)
        session.flush()
        row.image_path = media.save(f"shop_{shop_id}/ref_{row.id}.jpg", image)
        settle_trust(session, shop_id, {product.id})
        session.commit()
        cache().invalidate(shop_id)
        return row

    def forget_lessons(session: Session, shop_id: int, item_ids: list[int]) -> None:
        """Remove what these packets taught: the references and their pictures."""
        rows = session.scalars(
            select(ReferenceRow).where(
                ReferenceRow.shop_id == shop_id, ReferenceRow.scan_item_id.in_(item_ids)
            )
        ).all()
        for row in rows:
            session.delete(row)
        settle_trust(session, shop_id, {row.product_id for row in rows})
        session.commit()
        cache().invalidate(shop_id)
        for row in rows:
            media.delete(row.image_path)

    # ------------------------------------------------------------ health

    @app.get("/health")
    def health():
        return {"status": "ok", "version": __version__}

    # ------------------------------------------------------------ shops

    @app.post("/shops", response_model=ShopOut, status_code=status.HTTP_201_CREATED)
    def create_shop(body: ShopIn, session: Session = Depends(get_session)):
        shop = Shop(name=body.name)
        session.add(shop)
        session.commit()
        return shop

    @app.get("/shops/{shop_id}", response_model=ShopOut)
    def read_shop(shop_id: int, session: Session = Depends(get_session)):
        return get_shop(session, shop_id)

    # ------------------------------------------------------------ products

    def insert_product(session: Session, item: Product) -> ProductRow:
        row = ProductRow(
            barcode=item.barcode,
            key=item.key,
            brand=item.brand,
            product=item.product,
            variant=item.variant,
            size=item.size,
            mrp=item.mrp,
            pack_type=item.pack_type.value,
            units_per_pack=item.units_per_pack,
            category=item.category,
            source=item.source,
        )
        session.add(row)
        return row

    @app.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
    def create_product(body: ProductIn, session: Session = Depends(get_session)):
        try:
            item = Product(**body.model_dump(), source="api")
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        row = insert_product(session, item)
        try:
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            raise HTTPException(status.HTTP_409_CONFLICT, "product already exists") from exc
        return product_out(row)

    @app.post("/products/import", response_model=ImportResult)
    async def import_products(
        file: UploadFile = File(...), session: Session = Depends(get_session)
    ):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalogue.csv"
            path.write_bytes(await file.read())
            try:
                report = load_catalogue(path)
            except ValueError as exc:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
        existing_keys = set(session.scalars(select(ProductRow.key)))
        existing_codes = set(session.scalars(select(ProductRow.barcode)))
        added = skipped = 0
        for item in report.products:
            if item.key in existing_keys or (item.barcode and item.barcode in existing_codes):
                skipped += 1
                continue
            insert_product(session, item)
            added += 1
        session.commit()
        return ImportResult(
            added=added,
            skipped_existing=skipped,
            invalid_rows=len(report.errors),
            duplicate_rows=len(report.duplicates),
        )

    @app.get("/products", response_model=list[ProductMatch])
    def search_products(q: str = "", limit: int = 20, session: Session = Depends(get_session)):
        index, ids = catalogue_index(session)
        if not q.strip():
            rows = session.scalars(select(ProductRow).order_by(ProductRow.id).limit(limit))
            return [
                ProductMatch(product=product_out(r), score=100.0, size_match=None) for r in rows
            ]
        results = []
        for match in index.search(q, top_k=limit):
            row = session.get(ProductRow, ids[match.product.key])
            results.append(
                ProductMatch(
                    product=product_out(row), score=match.score, size_match=match.size_match
                )
            )
        return results

    @app.get("/products/barcode/{code}", response_model=ProductOut)
    def product_by_barcode(code: str, session: Session = Depends(get_session)):
        if not barcodes.is_valid(code):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid barcode check digit")
        row = session.scalar(
            select(ProductRow).where(ProductRow.barcode == barcodes.normalize(code))
        )
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "product not found")
        return product_out(row)

    @app.post("/barcodes/read", response_model=BarcodeOut)
    async def read_barcode_photo(image: UploadFile = File(...)):
        """The barcode number on a photo, whether or not the product is known."""
        code = read_barcode(await read_image(image))
        if code is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no readable barcode in the photo")
        return BarcodeOut(barcode=code)

    @app.get("/products/{product_id}", response_model=ProductOut)
    def read_product(product_id: int, session: Session = Depends(get_session)):
        return product_out(get_product(session, product_id))

    # ------------------------------------------------------------ teaching

    @app.post(
        "/shops/{shop_id}/references",
        response_model=ReferenceOut,
        status_code=status.HTTP_201_CREATED,
    )
    async def teach(
        shop_id: int,
        image: UploadFile = File(...),
        barcode: str | None = Form(None),
        product_id: int | None = Form(None),
        session: Session = Depends(get_session),
    ):
        """Teach a product: by barcode (trusted at once) or by a tapped choice (pending)."""
        get_shop(session, shop_id)
        picture = await read_image(image)
        if barcode:
            if not barcodes.is_valid(barcode):
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid barcode check digit")
            product = session.scalar(
                select(ProductRow).where(ProductRow.barcode == barcodes.normalize(barcode))
            )
            if product is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "barcode not in catalogue")
            row = add_reference(session, shop_id, product, picture, RefStatus.TRUSTED, "barcode")
        elif product_id is not None:
            product = get_product(session, product_id)
            row = add_reference(session, shop_id, product, picture, RefStatus.PENDING, "choice")
        else:
            raise HTTPException(422, "give barcode or product_id")
        return reference_out(row)

    @app.post("/shops/{shop_id}/references/{ref_id}/confirm", response_model=ReferenceOut)
    def confirm_reference(shop_id: int, ref_id: int, session: Session = Depends(get_session)):
        row = session.get(ReferenceRow, ref_id)
        if row is None or row.shop_id != shop_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "reference not found")
        row.confirmations += 1
        settle_trust(session, shop_id, {row.product_id})
        session.commit()
        cache().invalidate(shop_id)
        return reference_out(row)

    # ------------------------------------------------------------ scans

    def scan_out(scan: Scan, session: Session) -> ScanOut:
        products: dict[int, ProductOut] = {}

        def p(pid: int | None) -> ProductOut | None:
            if pid is None:
                return None
            if pid not in products:
                products[pid] = product_out(get_product(session, pid))
            return products[pid]

        items = [
            ScanItemOut(
                id=i.id,
                box=BoxOut(x1=i.x1, y1=i.y1, x2=i.x2, y2=i.y2),
                level=i.level,
                product=p(i.product_id),
                similarity=i.similarity,
                options=[p(o) for o in i.options],
                reasons=i.reasons,
                confirmed_product_id=i.confirmed_product_id,
                confirmed_product=p(i.confirmed_product_id),
            )
            for i in scan.items
        ]
        counts = Counter(
            i.confirmed_product_id or i.product_id
            for i in scan.items
            if i.confirmed_product_id or (i.product_id and i.level in ("green", "yellow"))
        )
        return ScanOut(
            id=scan.id,
            shop_id=scan.shop_id,
            width=scan.width,
            height=scan.height,
            duration_ms=scan.duration_ms,
            created_at=scan.created_at,
            items=items,
            counts=dict(counts),
            levels=dict(Counter(i.level for i in scan.items)),
        )

    def own_products(session: Session, shop_id: int) -> frozenset[str]:
        """Products this shop has counted, taught or ordered, as recognizer keys."""
        ids: set[int] = set()
        for table in (StockEventRow, ReferenceRow, ShopProduct):
            ids.update(session.scalars(select(table.product_id).where(table.shop_id == shop_id)))
        return frozenset(map(str, ids))

    def make_recognizer(session: Session, shop_id: int, detector: Detector) -> ShelfRecognizer:
        v = vision()
        shop_state = cache().get(session, shop_id)
        matcher = None
        if v.reader is not None:
            products, ids = catalogue_index(session)
            own = own_products(session, shop_id)
            matcher = TextMatcher(products, key_of=lambda p: str(ids[p.key]), own=own)
        return ShelfRecognizer(
            detector,
            v.embedder,
            shop_state.index,
            shop_state.images,
            v.verifier,
            Thresholds(),
            reader=v.reader,
            matcher=matcher,
        )

    @app.post("/shops/{shop_id}/scans", response_model=ScanOut, status_code=status.HTTP_201_CREATED)
    async def scan_shelf(
        shop_id: int, image: UploadFile = File(...), session: Session = Depends(get_session)
    ):
        """Recognise every packet on a shelf photo."""
        get_shop(session, shop_id)
        picture = await read_image(image)
        recognizer = make_recognizer(session, shop_id, vision().detector)
        started = time.perf_counter()
        report = recognizer.recognize(picture)
        duration = (time.perf_counter() - started) * 1000
        h, w = picture.shape[:2]
        scan = Scan(shop_id=shop_id, image_path="", width=w, height=h, duration_ms=duration)
        for item in report.items:
            scan.items.append(
                ScanItem(
                    x1=item.box.x1,
                    y1=item.box.y1,
                    x2=item.box.x2,
                    y2=item.box.y2,
                    level=item.level.value,
                    product_id=int(item.product_key) if item.product_key else None,
                    similarity=item.similarity,
                    options=[int(o) for o in item.options],
                    reasons=item.reasons,
                )
            )
        session.add(scan)
        session.flush()
        scan.image_path = media.save(f"shop_{shop_id}/scan_{scan.id}.jpg", picture)
        session.commit()
        return scan_out(scan, session)

    def get_scan(session: Session, shop_id: int, scan_id: int) -> Scan:
        scan = session.get(Scan, scan_id)
        if scan is None or scan.shop_id != shop_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "scan not found")
        return scan

    @app.get("/shops/{shop_id}/scans/{scan_id}", response_model=ScanOut)
    def read_scan(shop_id: int, scan_id: int, session: Session = Depends(get_session)):
        return scan_out(get_scan(session, shop_id, scan_id), session)

    @app.get("/shops/{shop_id}/scans/{scan_id}/image", response_class=FileResponse)
    def scan_image(shop_id: int, scan_id: int, session: Session = Depends(get_session)):
        """The shelf photo of a scan, so the review screen survives a reload."""
        scan = get_scan(session, shop_id, scan_id)
        path = (settings.media_dir / scan.image_path).resolve()
        if not scan.image_path or not path.is_file():
            raise HTTPException(status.HTTP_404_NOT_FOUND, "photo not found")
        return FileResponse(path, media_type="image/jpeg")

    @app.post(
        "/shops/{shop_id}/scans/{scan_id}/items/{item_id}/confirm", response_model=ScanItemOut
    )
    def confirm_item(
        shop_id: int,
        scan_id: int,
        item_id: int,
        body: ConfirmIn,
        session: Session = Depends(get_session),
    ):
        """The shopkeeper picked the right product; its crop teaches the shop."""
        scan = get_scan(session, shop_id, scan_id)
        item = next((i for i in scan.items if i.id == item_id), None)
        if item is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "item not found")
        product = get_product(session, body.product_id)
        known = RefStatus.PENDING, "scan"
        if body.barcode is not None:
            if not barcodes.is_valid(body.barcode):
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid barcode check digit")
            if product.barcode != barcodes.normalize(body.barcode):
                raise HTTPException(status.HTTP_409_CONFLICT, "barcode is for another product")
            known = RefStatus.TRUSTED, "barcode"
        if item.confirmed_product_id is not None:
            forget_lessons(session, shop_id, [item.id])  # a changed answer replaces the old one
        item.confirmed_product_id = product.id
        session.commit()
        picture = media.load(scan.image_path)
        if picture is not None:
            piece = crop(picture, Box(item.x1, item.y1, item.x2, item.y2))
            add_reference(session, shop_id, product, piece, *known, scan_item_id=item.id)
        return next(i for i in scan_out(scan, session).items if i.id == item_id)

    def look_again(session: Session, scan: Scan, waiting: list[ScanItem], keep_red: bool) -> None:
        """Recognise these packets again, in the boxes already found.

        ``keep_red`` leaves a packet as it was when there is still no answer for it.
        """
        picture = media.load(scan.image_path)
        if not waiting or picture is None:
            return
        # All boxes, not only the waiting ones: words on the photo go to the smallest box
        # around them, so an answered packet must still claim its own words.
        boxes = FixedBoxes([Box(i.x1, i.y1, i.x2, i.y2) for i in scan.items])
        report = make_recognizer(session, scan.shop_id, boxes).recognize(picture)
        again = {i.id for i in waiting}
        for item, found in zip(scan.items, report.items, strict=True):
            if item.id not in again:
                continue
            if keep_red and found.level is Level.RED:
                continue
            item.level = found.level.value
            item.product_id = int(found.product_key) if found.product_key else None
            item.similarity = found.similarity
            item.options = [int(o) for o in found.options]
            item.reasons = found.reasons
        session.commit()

    @app.post("/shops/{shop_id}/scans/{scan_id}/undo", response_model=ScanOut)
    def undo_answers(
        shop_id: int, scan_id: int, body: UndoIn, session: Session = Depends(get_session)
    ):
        """Take back answers: forget what they taught and look again without it.

        Every packet still waiting for an answer is checked again, because a wrong
        lesson may have named its neighbours.
        """
        scan = get_scan(session, shop_id, scan_id)
        wanted = set(body.item_ids)
        chosen = [i for i in scan.items if i.id in wanted]
        if len(chosen) != len(wanted):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "item not found")
        for item in chosen:
            item.confirmed_product_id = None
        forget_lessons(session, shop_id, [i.id for i in chosen])
        waiting = [i for i in scan.items if i.confirmed_product_id is None]
        look_again(session, scan, waiting, keep_red=False)
        return scan_out(scan, session)

    @app.post("/shops/{shop_id}/scans/{scan_id}/recheck", response_model=ScanOut)
    def recheck_scan(shop_id: int, scan_id: int, session: Session = Depends(get_session)):
        """Look again at the not-taught packets, after the shop has taught something new.

        One lesson can then answer for every other packet of that product on the
        shelf. Boxes stay as they are, and answers already given are not touched.
        """
        scan = get_scan(session, shop_id, scan_id)
        waiting = [i for i in scan.items if i.level == "red" and i.confirmed_product_id is None]
        look_again(session, scan, waiting, keep_red=True)
        return scan_out(scan, session)

    estimates = register_stock_routes(app, get_session, get_shop, get_product)
    register_page_routes(app, get_session, get_shop, estimates)
    register_setup_routes(
        app, get_session, get_shop, get_product, insert_product, settings.max_upload_mb
    )
    return app
