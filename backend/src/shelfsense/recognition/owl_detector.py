"""Open-vocabulary shelf detection with OWLv2 (optional extra: ``.[vision]``).

OWLv2 (Google, Apache-2.0) finds objects described by text prompts, so it
detects "a packet", "a bottle" or "a jar" with no training on shelf data.
Weights (about 600 MB) download on first use and are cached outside the repo.
"""

from __future__ import annotations

import cv2
import numpy as np

from .detection import Box, clean

try:
    import torch
    from PIL import Image
    from transformers import Owlv2ForObjectDetection, Owlv2Processor
except ImportError as exc:  # pragma: no cover - only without the extra
    raise ImportError('OWLv2 needs the vision extra: pip install -e ".[vision]"') from exc

DEFAULT_PROMPTS = (
    "a product packet",
    "a plastic bottle",
    "a box",
    "a jar",
    "a pouch",
    "a can",
    "a chocolate bar",
)


class OwlDetector:
    def __init__(
        self,
        model: str = "google/owlv2-base-patch16-ensemble",
        prompts: tuple[str, ...] = DEFAULT_PROMPTS,
        threshold: float = 0.15,
        device: str | None = None,
    ):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        dtype = torch.float16 if self.device == "cuda" else torch.float32
        self.processor = Owlv2Processor.from_pretrained(model)
        self.model = Owlv2ForObjectDetection.from_pretrained(model, dtype=dtype).to(self.device)
        self.model.eval()
        self.prompts = list(prompts)
        self.threshold = threshold

    @torch.no_grad()
    def raw_detect(self, image: np.ndarray) -> list[Box]:
        rgb = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        inputs = self.processor(text=[self.prompts], images=rgb, return_tensors="pt")
        inputs = {
            k: v.to(self.device, self.model.dtype) if v.is_floating_point() else v.to(self.device)
            for k, v in inputs.items()
        }
        outputs = self.model(**inputs)
        # OWLv2 pads the image to a square at the bottom/right, so boxes are
        # scaled to the padded square; the top-left origin stays the same.
        side = max(image.shape[:2])
        result = self.processor.post_process_grounded_object_detection(
            outputs=outputs,
            target_sizes=torch.tensor([[side, side]], device=self.device),
            threshold=self.threshold,
        )[0]
        boxes = []
        for (x1, y1, x2, y2), score, label in zip(
            result["boxes"].float().cpu().numpy(),
            result["scores"].float().cpu().numpy(),
            result["labels"].cpu().numpy(),
            strict=True,
        ):
            h, w = image.shape[:2]
            boxes.append(
                Box(
                    float(max(0, x1)),
                    float(max(0, y1)),
                    float(min(w, x2)),
                    float(min(h, y2)),
                    float(score),
                    self.prompts[int(label)],
                )
            )
        return boxes

    def detect(self, image: np.ndarray) -> list[Box]:
        return clean(self.raw_detect(image), image.shape)
