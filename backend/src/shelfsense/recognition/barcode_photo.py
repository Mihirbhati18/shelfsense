"""Read the barcode number from a photo of the bars.

Runs on the server with OpenCV, so it works on every phone: browsers' own
barcode reading exists on some Android phones only.
"""

from __future__ import annotations

import cv2
import numpy as np

from ..catalogue import barcodes

# Longest sides to try: phone photos are often too large or too small for the detector.
_SIDES = (1000, 600, 1600)


def read_barcode(image: np.ndarray) -> str | None:
    """The first code with a valid check digit, normalised; None when unreadable."""
    detector = cv2.barcode.BarcodeDetector()
    longest = max(image.shape[:2])
    for side in _SIDES:
        scale = side / longest
        method = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
        view = cv2.resize(image, None, fx=scale, fy=scale, interpolation=method)
        # The detector misses bars that fill the picture, which is how people
        # photograph them, so give it room around the edges.
        room = side // 2
        view = cv2.copyMakeBorder(view, room, room, room, room, cv2.BORDER_REPLICATE)
        for sigma in (0, 1.0):  # softened edges sometimes read when sharp ones do not
            seen = cv2.GaussianBlur(view, (0, 0), sigma) if sigma else view
            for code in detector.detectAndDecodeWithType(seen)[1] or ():
                if barcodes.is_valid(code):
                    return barcodes.normalize(code)
    return None
