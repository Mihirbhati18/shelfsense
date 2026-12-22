"""Decision engine: combine independent signals into green, yellow or red.

Rule (decision D-005): a product is accepted automatically (green) only when
two independent signals agree and the reference it matched is trusted. Any
disagreement between signals becomes a "please look again" (yellow), never a
silent guess. This is what stops a wrong match from being saved as a
reference and repeating forever.

Signals:
- image: embedding similarity to the closest reference
- keypoints: exact-print check picked the same product
- text: OCR words matched the same catalogue product
- barcode: an exact code, which outranks everything else
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .index import RefStatus


class Level(str, Enum):
    GREEN = "green"  # auto-accepted, one tap confirms all
    YELLOW = "yellow"  # shopkeeper picks from options
    RED = "red"  # retake a close-up or add by hand


@dataclass(frozen=True)
class Thresholds:
    image_high: float = 0.85
    image_low: float = 0.60
    text_min_score: float = 80.0


@dataclass(frozen=True)
class Signals:
    image_key: str | None = None
    image_similarity: float = 0.0
    reference_status: RefStatus | None = None
    keypoint_key: str | None = None
    text_key: str | None = None
    text_score: float = 0.0
    barcode_key: str | None = None
    # The print matched a taught product strongly, but no single variant won
    # (e.g. the 70 g and 140 g packs share one design).
    print_seen: bool = False


@dataclass
class Verdict:
    level: Level
    product_key: str | None
    options: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)


def _unique(keys: list[str | None]) -> list[str]:
    seen: list[str] = []
    for key in keys:
        if key and key not in seen:
            seen.append(key)
    return seen


def decide(signals: Signals, thresholds: Thresholds | None = None) -> Verdict:
    t = thresholds or Thresholds()
    s = signals
    text_key = s.text_key if s.text_score >= t.text_min_score else None

    # 1. A barcode is exact. It wins, but a disagreeing picture is worth a look.
    if s.barcode_key:
        if s.image_key and s.image_key != s.barcode_key and s.image_similarity >= t.image_high:
            return Verdict(
                Level.YELLOW,
                s.barcode_key,
                _unique([s.barcode_key, s.image_key]),
                ["look again: barcode and picture point to different products"],
            )
        return Verdict(Level.GREEN, s.barcode_key, [s.barcode_key], ["barcode"])

    candidate = s.image_key if s.image_similarity >= t.image_low else None
    if candidate is None:
        # A weak overall picture (dim light, odd angle) can still carry a clear
        # exact-print match; that is worth suggesting, never auto-accepting.
        if s.keypoint_key:
            options = _unique([s.keypoint_key, text_key])
            return Verdict(Level.YELLOW, s.keypoint_key, options, ["matched by exact print"])
        if text_key:
            return Verdict(Level.YELLOW, text_key, [text_key], ["suggested from label text"])
        return Verdict(Level.RED, None, [], ["not recognised"])

    # 2. Independent signals for and against the image candidate.
    agree = []
    if s.image_similarity >= t.image_high:
        agree.append("picture")
    if s.keypoint_key == candidate:
        agree.append("keypoints")
    if text_key == candidate:
        agree.append("text")

    conflicts = []
    if s.keypoint_key and s.keypoint_key != candidate:
        conflicts.append(s.keypoint_key)
    if text_key and text_key != candidate:
        conflicts.append(text_key)

    options = _unique([candidate, *conflicts])
    if conflicts:
        # The words tell variants apart when the design is shared (D-019), and
        # exact print outranks overall look.
        best = text_key or s.keypoint_key or candidate
        return Verdict(
            Level.YELLOW,
            best,
            _unique([best, *options]),
            ["look again: signals disagree"],
        )

    if len(agree) >= 2:
        if s.reference_status is RefStatus.TRUSTED:
            return Verdict(Level.GREEN, candidate, [candidate], agree)
        return Verdict(Level.YELLOW, candidate, options, [*agree, "reference on probation"])

    if agree:
        return Verdict(Level.YELLOW, candidate, options, agree)
    if s.print_seen:
        return Verdict(Level.YELLOW, candidate, options, ["print matches; size or variant unclear"])

    # Only a middling picture match and nothing else: on real shelves this is
    # almost always a product the shop has not taught yet (D-018). Say so
    # instead of guessing; keep the guess as an option for the teach screen.
    return Verdict(Level.RED, None, options, ["not taught yet: weak picture match only"])
