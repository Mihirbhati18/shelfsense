"""Services behind the API: vision models, per-shop reference index, images."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..catalogue.models import Product
from ..catalogue.search import CatalogueIndex
from ..recognition.detection import Box, Detector
from ..recognition.embeddings import ClassicalEmbedder, Embedder
from ..recognition.index import ReferenceIndex, RefStatus
from ..recognition.keypoints import KeypointVerifier
from ..recognition.ocr import RapidOcrReader, TextReader
from .config import Settings
from .db import ProductRow, ReferenceRow
from .schemas import ProductOut


class WholeImageDetector:
    """Treats the whole photo as one product (single-product photos)."""

    def detect(self, image: np.ndarray) -> list[Box]:
        h, w = image.shape[:2]
        return [Box(0, 0, w, h)]


@dataclass
class Vision:
    embedder: Embedder
    detector: Detector
    verifier: KeypointVerifier | None
    model_name: str
    reader: TextReader | None = None


def load_vision(settings: Settings) -> Vision:
    """Build the models named in settings. Heavy models import lazily."""
    if settings.embedder == "clip":
        from ..recognition.clip_embedder import ClipEmbedder

        embedder: Embedder = ClipEmbedder()
        model_name = "clip-vit-b32"
    else:
        embedder = ClassicalEmbedder()
        model_name = "classical-v1"
    if settings.detector == "owl":
        from ..recognition.owl_detector import OwlDetector

        detector: Detector = OwlDetector()
    else:
        detector = WholeImageDetector()
    verifier = None if settings.keypoints == "none" else KeypointVerifier(settings.keypoints)
    reader = RapidOcrReader() if settings.ocr == "rapid" else None
    return Vision(embedder, detector, verifier, model_name, reader)


# ---------------------------------------------------------------- products


def to_domain(row: ProductRow) -> Product:
    return Product(
        barcode=row.barcode,
        brand=row.brand,
        product=row.product,
        variant=row.variant,
        size=row.size,
        mrp=row.mrp,
        pack_type=row.pack_type,
        units_per_pack=row.units_per_pack,
        category=row.category,
        source=row.source,
    )


def product_out(row: ProductRow) -> ProductOut:
    return ProductOut(
        id=row.id,
        barcode=row.barcode,
        brand=row.brand,
        product=row.product,
        variant=row.variant,
        size=row.size,
        mrp=row.mrp,
        pack_type=row.pack_type,
        units_per_pack=row.units_per_pack,
        category=row.category,
        display_name=to_domain(row).display_name,
    )


def catalogue_index(session: Session) -> tuple[CatalogueIndex, dict[str, int]]:
    """Search index over all products, and catalogue key -> product id."""
    rows = session.scalars(select(ProductRow)).all()
    return CatalogueIndex([to_domain(r) for r in rows]), {r.key: r.id for r in rows}


# ---------------------------------------------------------------- images


class MediaStore:
    def __init__(self, root: Path):
        self.root = root

    def save(self, relative: str, image: np.ndarray) -> str:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])
        if not ok:  # pragma: no cover - encoding a valid array does not fail
            raise ValueError("could not encode image")
        path.write_bytes(data.tobytes())
        return relative

    def load(self, relative: str) -> np.ndarray | None:
        path = self.root / relative
        if not path.exists():
            return None
        return cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)

    def delete(self, relative: str) -> None:
        if relative:
            (self.root / relative).unlink(missing_ok=True)


def decode_image(data: bytes) -> np.ndarray | None:
    if not data:
        return None
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)


# ---------------------------------------------------------------- shop index


@dataclass
class ShopState:
    index: ReferenceIndex
    images: dict[str, np.ndarray] = field(default_factory=dict)  # product id -> image


class ShopIndexCache:
    """In-memory reference index per shop, rebuilt from the database on change.

    Search is exact cosine over the shop's own references (a closed set of a
    few hundred products). The database is the source of truth; this is a
    cache, invalidated whenever a shop's references change.
    """

    def __init__(self, vision: Vision, media: MediaStore):
        self.vision = vision
        self.media = media
        self._states: dict[int, ShopState] = {}
        self._lock = threading.Lock()

    def invalidate(self, shop_id: int) -> None:
        with self._lock:
            self._states.pop(shop_id, None)

    def get(self, session: Session, shop_id: int) -> ShopState:
        with self._lock:
            state = self._states.get(shop_id)
            if state is None:
                state = self._build(session, shop_id)
                self._states[shop_id] = state
            return state

    def _build(self, session: Session, shop_id: int) -> ShopState:
        index = ReferenceIndex(self.vision.embedder.dim)
        state = ShopState(index)
        rows = session.scalars(
            select(ReferenceRow)
            .where(ReferenceRow.shop_id == shop_id, ReferenceRow.model == self.vision.model_name)
            .order_by(ReferenceRow.id)
        ).all()
        for row in rows:
            vector = np.frombuffer(row.embedding, dtype=np.float32)
            index.add(str(row.product_id), vector, RefStatus(row.status), ref_id=row.id)
            key = str(row.product_id)
            # Prefer a trusted reference's image for exact-print checks.
            if key not in state.images or row.status == RefStatus.TRUSTED.value:
                image = self.media.load(row.image_path)
                if image is not None:
                    state.images[key] = image
        return state
