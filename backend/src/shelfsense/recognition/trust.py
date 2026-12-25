"""When a tapped answer becomes a trusted lesson.

A barcode proves a reference at once. A tap does not: it stays on probation
until enough other packets given the same name look like it. The status is worked
out again from all of a product's references whenever one is added or removed,
so undoing an answer also takes back the trust it helped to build.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass

import numpy as np

from .index import RefStatus

# Measured with CLIP on real photos of 32 products (docs/decisions.md, D-022): two
# photos of one product scored 0.63 to 0.95, photos of different products mostly
# below 0.75.
ALIKE = 0.75
UNLIKE = 0.60

PACKETS = 3  # agreeing packets, counting the reference itself
PHOTOS = 2  # from at least this many photos: one mistake is often tapped along a whole shelf


@dataclass(frozen=True)
class Lesson:
    ref_id: int
    vector: np.ndarray  # unit length
    photo: Hashable  # which photo it was cut from
    proven: bool = False  # by a barcode, or by explicit confirmations


def settle(lessons: list[Lesson], trusted_others: np.ndarray | None = None) -> dict[int, RefStatus]:
    """The status of every reference of one product.

    ``trusted_others`` holds the trusted vectors of the shop's other products. A
    tapped reference closer to one of those than to its own product is not promoted.
    """
    if not lessons:
        return {}
    vectors = np.stack([lesson.vector for lesson in lessons])
    alike = vectors @ vectors.T
    np.fill_diagonal(alike, -1.0)
    statuses = {}
    for row, lesson in zip(alike, lessons, strict=True):
        if lesson.proven:
            statuses[lesson.ref_id] = RefStatus.TRUSTED
            continue
        peers = [other for sim, other in zip(row, lessons, strict=True) if sim >= ALIKE]
        photos = {lesson.photo, *(p.photo for p in peers)}
        closest = float(row.max())
        contradicted = (
            trusted_others is not None
            and len(trusted_others) > 0
            and float((trusted_others @ lesson.vector).max()) >= closest
        )
        if len(peers) + 1 >= PACKETS and len(photos) >= PHOTOS and not contradicted:
            status = RefStatus.TRUSTED
        elif len(lessons) >= PACKETS and closest < UNLIKE:
            status = RefStatus.QUARANTINED
        else:
            status = RefStatus.PENDING
        statuses[lesson.ref_id] = status
    return statuses
