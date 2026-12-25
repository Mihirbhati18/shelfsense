"""Reference index: retrieval-based few-shot recognition.

Every confirmed product crop is stored as an embedding ("reference").
Recognising a new crop is a nearest-neighbour search, so learning a product
means adding one vector: no training run.

This implementation is exact brute-force cosine search in NumPy, which is fast
for the few thousand references one shop has. The same interface is later
backed by PostgreSQL + pgvector for the shared library.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import numpy as np

from .embeddings import l2_normalize


class RefStatus(str, Enum):
    PENDING = "pending"  # learned from a suggestion; not yet proven
    TRUSTED = "trusted"  # learned from a barcode, or confirmed repeatedly
    QUARANTINED = "quarantined"  # looked unlike other references; ignored


@dataclass
class Reference:
    ref_id: int
    product_key: str
    status: RefStatus
    confirmations: int = 1


@dataclass(frozen=True)
class Hit:
    product_key: str
    similarity: float  # cosine, -1..1
    ref_id: int
    status: RefStatus
    trusted_similarity: float = -1.0  # of the product's closest trusted reference


class ReferenceIndex:
    def __init__(self, dim: int):
        self.dim = dim
        self._vectors = np.zeros((0, dim), dtype=np.float32)
        self.references: list[Reference] = []
        self._ids = itertools.count(1)

    def __len__(self) -> int:
        return len(self.references)

    def add(
        self,
        product_key: str,
        vector: np.ndarray,
        status: RefStatus = RefStatus.PENDING,
        ref_id: int | None = None,
    ) -> Reference:
        """Add a reference. ``ref_id`` lets a database keep its own ids."""
        vector = l2_normalize(np.asarray(vector, dtype=np.float32).reshape(1, -1))
        if vector.shape[1] != self.dim:
            raise ValueError(f"expected a {self.dim}-d vector, got {vector.shape[1]}")
        if ref_id is not None and any(r.ref_id == ref_id for r in self.references):
            raise ValueError(f"reference id {ref_id} already exists")
        ref = Reference(ref_id if ref_id is not None else next(self._ids), product_key, status)
        self._vectors = np.vstack([self._vectors, vector])
        self.references.append(ref)
        return ref

    def get(self, ref_id: int) -> Reference:
        for ref in self.references:
            if ref.ref_id == ref_id:
                return ref
        raise KeyError(ref_id)

    def references_for(self, product_key: str) -> list[Reference]:
        return [r for r in self.references if r.product_key == product_key]

    def search(self, vector: np.ndarray, top_k: int = 5) -> list[Hit]:
        """Best reference per product, highest similarity first.

        Quarantined references are skipped. One product with many references
        appears once, with its closest reference.
        """
        if not self.references:
            return []
        query = l2_normalize(np.asarray(vector, dtype=np.float32).reshape(1, -1))[0]
        sims = self._vectors @ query
        trusted: dict[str, float] = {}
        for sim, ref in zip(sims, self.references, strict=True):
            if ref.status is RefStatus.TRUSTED:
                trusted[ref.product_key] = max(trusted.get(ref.product_key, -1.0), float(sim))
        best: dict[str, Hit] = {}
        for i in np.argsort(-sims):
            ref = self.references[int(i)]
            if ref.status is RefStatus.QUARANTINED or ref.product_key in best:
                continue
            best[ref.product_key] = Hit(
                ref.product_key,
                float(sims[i]),
                ref.ref_id,
                ref.status,
                trusted.get(ref.product_key, -1.0),
            )
            if len(best) == top_k:
                break
        return list(best.values())

    def outliers(self, product_key: str, min_similarity: float) -> list[int]:
        """References of a product that look unlike all its other references.

        Used by the background clean-up: a wrongly confirmed crop rarely
        resembles the correct ones.
        """
        rows = [i for i, r in enumerate(self.references) if r.product_key == product_key]
        if len(rows) < 3:
            return []
        vectors = self._vectors[rows]
        sims = vectors @ vectors.T
        np.fill_diagonal(sims, -1.0)
        return [
            self.references[row].ref_id
            for row, best in zip(rows, sims.max(axis=1), strict=True)
            if best < min_similarity
        ]

    def save(self, path: str | Path) -> None:
        np.savez_compressed(
            path,
            vectors=self._vectors,
            product_keys=np.array([r.product_key for r in self.references], dtype=object),
            statuses=np.array([r.status.value for r in self.references], dtype=object),
            confirmations=np.array([r.confirmations for r in self.references], dtype=np.int32),
        )

    @classmethod
    def load(cls, path: str | Path) -> ReferenceIndex:
        data = np.load(path, allow_pickle=True)
        index = cls(int(data["vectors"].shape[1]))
        for vector, key, status, count in zip(
            data["vectors"],
            data["product_keys"],
            data["statuses"],
            data["confirmations"],
            strict=True,
        ):
            ref = index.add(str(key), vector, RefStatus(str(status)))
            ref.confirmations = int(count)
        return index
