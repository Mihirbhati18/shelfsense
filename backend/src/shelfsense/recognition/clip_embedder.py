"""CLIP image embeddings (optional extra: ``pip install -e ".[vision]"``).

CLIP was trained on hundreds of millions of image-text pairs, so its vectors
capture what a packet *is* (brand, product type, layout) rather than only its
colours. It also embeds text into the same space, which allows suggesting
catalogue products for a crop that has no reference yet (zero-shot).

Model weights download on first use (ViT-B-32, about 600 MB) and are cached
outside the repository.
"""

from __future__ import annotations

import cv2
import numpy as np

from .embeddings import l2_normalize

try:  # heavy, optional dependencies
    import open_clip
    import torch
    from PIL import Image
except ImportError as exc:  # pragma: no cover - exercised only without the extra
    raise ImportError('CLIP support needs the vision extra: pip install -e ".[vision]"') from exc


class ClipEmbedder:
    def __init__(
        self,
        # "-quickgelu" matches the activation the OpenAI weights were trained with.
        model_name: str = "ViT-B-32-quickgelu",
        pretrained: str = "openai",
        device: str | None = None,
        batch_size: int = 32,
    ):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        model, _, preprocess = open_clip.create_model_and_transforms(
            model_name, pretrained=pretrained, device=self.device
        )
        self.model = model.eval()
        self.preprocess = preprocess
        self.tokenizer = open_clip.get_tokenizer(model_name)
        self.batch_size = batch_size
        with torch.no_grad():
            self.dim = int(self.model.encode_text(self.tokenizer(["x"]).to(self.device)).shape[-1])

    def _to_pil(self, image: np.ndarray) -> Image.Image:
        if image.ndim == 2:
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        return Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))

    @torch.no_grad()
    def embed(self, images: list[np.ndarray]) -> np.ndarray:
        if not images:
            return np.zeros((0, self.dim), dtype=np.float32)
        out = []
        for start in range(0, len(images), self.batch_size):
            batch = images[start : start + self.batch_size]
            tensor = torch.stack([self.preprocess(self._to_pil(img)) for img in batch])
            out.append(self.model.encode_image(tensor.to(self.device)).float().cpu().numpy())
        return l2_normalize(np.concatenate(out))

    @torch.no_grad()
    def embed_text(self, texts: list[str]) -> np.ndarray:
        """Embed product names, e.g. 'a photo of Maggi Masala noodles packet'."""
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        tokens = self.tokenizer(texts).to(self.device)
        return l2_normalize(self.model.encode_text(tokens).float().cpu().numpy())
