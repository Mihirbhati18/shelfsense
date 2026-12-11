"""Measure recognition accuracy on a folder of product images.

Layout: one sub-folder per product, holding that product's images::

    dataset/
      maggi-masala-70g/  front.jpg  shelf_1.jpg ...
      surf-excel-1kg/    front.jpg ...

Protocol: the first ``refs_per_product`` images (sorted by name) become
references; the rest are queries. A product with no spare image gets
``augmented_queries`` shelf-style views of its first image instead, and the
report says how many queries were augmented, so results on real photos and
on augmented views are never mixed up silently.

Reported per method:
- image: nearest reference by embedding
- image+keypoints: the top candidates re-ranked by exact-print matching
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from .augment import shelf_views
from .embeddings import Embedder
from .index import ReferenceIndex, RefStatus
from .keypoints import KeypointVerifier

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


@dataclass
class Query:
    product: str
    image: np.ndarray
    augmented: bool


@dataclass
class Dataset:
    references: dict[str, list[np.ndarray]] = field(default_factory=dict)
    queries: list[Query] = field(default_factory=list)

    @property
    def augmented_count(self) -> int:
        return sum(q.augmented for q in self.queries)


@dataclass
class MethodResult:
    top1: float
    top3: float | None  # None when not defined for the method


@dataclass
class Report:
    products: int
    queries: int
    augmented_queries: int
    ms_per_image: float
    methods: dict[str, MethodResult]

    def table(self) -> str:
        lines = [
            f"products {self.products}, queries {self.queries} "
            f"({self.augmented_queries} augmented), embedding {self.ms_per_image:.1f} ms/image",
            "| method | top-1 | top-3 |",
            "| --- | --- | --- |",
        ]
        for name, r in self.methods.items():
            top3 = f"{r.top3:.1%}" if r.top3 is not None else "-"
            lines.append(f"| {name} | {r.top1:.1%} | {top3} |")
        return "\n".join(lines)


def _read(path: Path) -> np.ndarray | None:
    data = np.fromfile(str(path), dtype=np.uint8)  # handles non-ASCII paths on Windows
    return cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None


def load_dataset(
    root: str | Path, refs_per_product: int = 1, augmented_queries: int = 3, seed: int = 0
) -> Dataset:
    dataset = Dataset()
    folders = sorted(p for p in Path(root).iterdir() if p.is_dir())
    for i, folder in enumerate(folders):
        files = sorted(f for f in folder.iterdir() if f.suffix.lower() in IMAGE_SUFFIXES)
        images = [img for img in (_read(f) for f in files) if img is not None]
        if not images:
            continue
        refs, rest = images[:refs_per_product], images[refs_per_product:]
        dataset.references[folder.name] = refs
        if rest:
            dataset.queries += [Query(folder.name, img, False) for img in rest]
        else:
            views = shelf_views(refs[0], augmented_queries, seed=seed + i)
            dataset.queries += [Query(folder.name, img, True) for img in views]
    return dataset


def evaluate(
    dataset: Dataset,
    embedder: Embedder,
    verifier: KeypointVerifier | None = None,
    rerank_top: int = 5,
) -> Report:
    index = ReferenceIndex(embedder.dim)
    ref_images: dict[str, np.ndarray] = {}
    for product, images in dataset.references.items():
        for vector in embedder.embed(images):
            index.add(product, vector, RefStatus.TRUSTED)
        ref_images[product] = images[0]

    started = time.perf_counter()
    vectors = embedder.embed([q.image for q in dataset.queries])
    elapsed = time.perf_counter() - started
    ms = 1000 * elapsed / max(len(dataset.queries), 1)

    top1 = top3 = reranked = 0
    for query, vector in zip(dataset.queries, vectors, strict=True):
        hits = index.search(vector, top_k=max(3, rerank_top))
        keys = [h.product_key for h in hits]
        top1 += keys[:1] == [query.product]
        top3 += query.product in keys[:3]
        if verifier is not None:
            candidates = {k: ref_images[k] for k in keys[:rerank_top]}
            best = verifier.best_match(query.image, candidates)
            # Fall back to the embedding's choice when keypoints are unsure.
            choice = best.key or (keys[0] if keys else None)
            reranked += choice == query.product

    n = max(len(dataset.queries), 1)
    methods = {"image": MethodResult(top1 / n, top3 / n)}
    if verifier is not None:
        methods["image+keypoints"] = MethodResult(reranked / n, None)
    return Report(
        products=len(dataset.references),
        queries=len(dataset.queries),
        augmented_queries=dataset.augmented_count,
        ms_per_image=round(ms, 2),
        methods=methods,
    )
