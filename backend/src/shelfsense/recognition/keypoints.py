"""Keypoint verification: is this crop the *exact* same packaging?

Embeddings say "this looks like a Maggi pack"; they struggle with Maggi 70 g
vs 140 g because colour and layout are almost identical. Keypoint matching
compares hundreds of small printed details (letter corners, pattern edges)
point by point, then checks that the matches agree on one geometric
transform (RANSAC homography). Matching details in a consistent layout only
happen when the print is the same.

ORB is used by default: free of patents, fast on a CPU. SIFT is available as
an option for harder images.

Variants of one brand share a lot of print (the brand name, the logo), so a
wrong size can still collect many inliers. ``best_match`` therefore compares
candidates against each other: the winner must beat the runner-up by a clear
margin, otherwise the result is "unsure" and the shopkeeper is asked.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

_DETECTORS = {
    "orb": (lambda: cv2.ORB_create(nfeatures=1500), cv2.NORM_HAMMING),
    "sift": (lambda: cv2.SIFT_create(nfeatures=1500), cv2.NORM_L2),
}


@dataclass(frozen=True)
class BestMatch:
    key: str | None  # None when no candidate wins clearly
    inliers: int
    runner_up_inliers: int
    margin: float  # best / runner-up


@dataclass(frozen=True)
class KeypointResult:
    good_matches: int  # matches that passed the ratio test
    inliers: int  # matches consistent with one homography
    matched: bool

    @property
    def inlier_ratio(self) -> float:
        return self.inliers / self.good_matches if self.good_matches else 0.0


def _gray(image: np.ndarray, size: int) -> np.ndarray:
    if image.ndim == 3:
        image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    h, w = image.shape[:2]
    scale = size / max(h, w)
    if abs(scale - 1.0) > 0.05:
        image = cv2.resize(image, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    # Even out lighting so a dim shelf photo matches a bright reference.
    return cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(image)


class KeypointVerifier:
    def __init__(
        self,
        method: str = "orb",
        ratio: float = 0.75,
        min_inliers: int = 20,
        min_inlier_ratio: float = 0.5,
        min_margin: float = 1.3,
        size: int = 400,
    ):
        if method not in _DETECTORS:
            raise ValueError(f"unknown method {method!r}; choose from {sorted(_DETECTORS)}")
        factory, self._norm = _DETECTORS[method]
        self._detector = factory()
        self.ratio = ratio
        self.min_inliers = min_inliers
        self.min_inlier_ratio = min_inlier_ratio
        self.min_margin = min_margin
        self.size = size

    def _features(self, image: np.ndarray):
        return self._detector.detectAndCompute(_gray(image, self.size), None)

    def verify(self, crop: np.ndarray, reference: np.ndarray) -> KeypointResult:
        kp1, des1 = self._features(crop)
        kp2, des2 = self._features(reference)
        if des1 is None or des2 is None or len(kp1) < 2 or len(kp2) < 2:
            return KeypointResult(0, 0, False)

        pairs = cv2.BFMatcher(self._norm).knnMatch(des1, des2, k=2)
        good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < self.ratio * p[1].distance]
        if len(good) < 4:  # a homography needs four points
            return KeypointResult(len(good), 0, False)

        src = np.float32([kp1[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
        dst = np.float32([kp2[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
        _, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
        inliers = int(mask.sum()) if mask is not None else 0
        matched = inliers >= self.min_inliers and inliers / len(good) >= self.min_inlier_ratio
        return KeypointResult(len(good), inliers, matched)

    def best_match(self, crop: np.ndarray, candidates: dict[str, np.ndarray]) -> BestMatch:
        """Pick the candidate whose print matches ``crop``, only if it wins clearly."""
        results = {key: self.verify(crop, image) for key, image in candidates.items()}
        ranked = sorted(results.items(), key=lambda kv: kv[1].inliers, reverse=True)
        if not ranked:
            return BestMatch(None, 0, 0, 0.0)
        best_key, best = ranked[0]
        runner_up = ranked[1][1].inliers if len(ranked) > 1 else 0
        margin = best.inliers / max(runner_up, 1)
        clear = best.matched and margin >= self.min_margin
        return BestMatch(best_key if clear else None, best.inliers, runner_up, round(margin, 2))
