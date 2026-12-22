"""Settings, read from environment variables (see .env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///./shelfsense.db"
    media_dir: Path = Path("./media")
    embedder: str = "clip"  # clip | baseline
    detector: str = "owl"  # owl | whole (treat the photo as one product)
    keypoints: str = "sift"  # sift | orb | none
    ocr: str = "none"  # rapid | none
    max_upload_mb: float = 10.0
    # Web app addresses allowed to call the API from a browser (CORS).
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://localhost:4173")

    @classmethod
    def from_env(cls) -> Settings:
        defaults = cls()
        return cls(
            database_url=os.getenv("DATABASE_URL", defaults.database_url),
            media_dir=Path(os.getenv("SHELFSENSE_MEDIA_DIR", str(defaults.media_dir))),
            embedder=os.getenv("SHELFSENSE_EMBEDDER", defaults.embedder),
            detector=os.getenv("SHELFSENSE_DETECTOR", defaults.detector),
            keypoints=os.getenv("SHELFSENSE_KEYPOINTS", defaults.keypoints),
            ocr=os.getenv("SHELFSENSE_OCR", defaults.ocr),
            max_upload_mb=float(os.getenv("SHELFSENSE_MAX_UPLOAD_MB", defaults.max_upload_mb)),
            cors_origins=tuple(
                o.strip()
                for o in os.getenv(
                    "SHELFSENSE_CORS_ORIGINS", ",".join(defaults.cors_origins)
                ).split(",")
                if o.strip()
            ),
        )
