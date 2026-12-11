"""Teaching: how the shop's reference library grows and stays correct.

- Barcode route (decision D-006): the barcode identifies the product exactly,
  so the crop becomes a TRUSTED reference immediately.
- Choice route: the shopkeeper tapped a suggestion. The crop starts PENDING
  and is promoted after it matches the product's master image or after
  repeated confirmations.
- Clean-up: a reference that looks unlike every other reference of the same
  product is QUARANTINED, because it was most likely confirmed by mistake.
"""

from __future__ import annotations

import numpy as np

from ..catalogue import barcodes
from ..catalogue.models import Product
from ..catalogue.search import CatalogueIndex
from .embeddings import Embedder
from .index import Reference, ReferenceIndex, RefStatus
from .keypoints import KeypointVerifier


class UnknownProduct(LookupError):
    pass


class Teacher:
    def __init__(
        self,
        catalogue: CatalogueIndex,
        embedder: Embedder,
        index: ReferenceIndex,
        promote_after: int = 3,
    ):
        self.catalogue = catalogue
        self.embedder = embedder
        self.index = index
        self.promote_after = promote_after

    def _vector(self, crop: np.ndarray) -> np.ndarray:
        return self.embedder.embed([crop])[0]

    def teach_by_barcode(self, crop: np.ndarray, code: str) -> tuple[Product, Reference]:
        if not barcodes.is_valid(code):
            raise ValueError(f"invalid barcode: {code!r}")
        product = self.catalogue.by_barcode(barcodes.normalize(code))
        if product is None:
            raise UnknownProduct(code)
        ref = self.index.add(product.key, self._vector(crop), RefStatus.TRUSTED)
        return product, ref

    def teach_by_choice(self, crop: np.ndarray, product_key: str) -> Reference:
        if self.catalogue.by_key(product_key) is None:
            raise UnknownProduct(product_key)
        return self.index.add(product_key, self._vector(crop), RefStatus.PENDING)

    def confirm(self, ref_id: int) -> Reference:
        """The shopkeeper confirmed a match that used this reference."""
        ref = self.index.get(ref_id)
        ref.confirmations += 1
        if ref.status is RefStatus.PENDING and ref.confirmations >= self.promote_after:
            ref.status = RefStatus.TRUSTED
        return ref

    def check_against_master(
        self,
        ref_id: int,
        crop: np.ndarray,
        master_image: np.ndarray,
        verifier: KeypointVerifier,
    ) -> bool:
        """Promote a pending reference whose crop matches the clean master image."""
        ref = self.index.get(ref_id)
        if ref.status is not RefStatus.PENDING:
            return ref.status is RefStatus.TRUSTED
        if verifier.verify(crop, master_image).matched:
            ref.status = RefStatus.TRUSTED
            return True
        return False

    def clean_up(self, min_similarity: float = 0.6) -> list[int]:
        """Quarantine references that look unlike all others of their product."""
        quarantined = []
        for key in {r.product_key for r in self.index.references}:
            for ref_id in self.index.outliers(key, min_similarity):
                self.index.get(ref_id).status = RefStatus.QUARANTINED
                quarantined.append(ref_id)
        return sorted(quarantined)
