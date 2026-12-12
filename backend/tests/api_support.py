"""Shared API test fixtures and helpers (FastAPI is optional for the core package)."""

import os

import cv2
import numpy as np
import pytest

from shelfsense.api.app import create_app
from shelfsense.api.config import Settings
from shelfsense.api.services import Vision, WholeImageDetector
from shelfsense.recognition.embeddings import ClassicalEmbedder
from shelfsense.recognition.keypoints import KeypointVerifier

from .paths import SAMPLE_CATALOGUE


class SwitchableDetector:
    """Whole image by default; a test can set exact boxes for a shelf."""

    def __init__(self):
        self.boxes = None

    def detect(self, image):
        return list(self.boxes) if self.boxes is not None else WholeImageDetector().detect(image)


def jpeg(image: np.ndarray) -> bytes:
    return cv2.imencode(".jpg", image)[1].tobytes()


@pytest.fixture()
def detector():
    return SwitchableDetector()


@pytest.fixture()
def client(tmp_path, detector):
    url = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    settings = Settings(database_url=url, media_dir=tmp_path / "media", max_upload_mb=1)

    def vision(_settings):
        return Vision(ClassicalEmbedder(), detector, KeypointVerifier("orb"), "classical-v1")

    app = create_app(settings, vision_factory=vision)
    from fastapi.testclient import TestClient

    with TestClient(app) as c:
        yield c
    if url.startswith("postgresql"):  # leave a clean database for the next test
        from shelfsense.api.db import Base, make_engine

        Base.metadata.drop_all(make_engine(url))


@pytest.fixture()
def catalogue(client):
    with open(SAMPLE_CATALOGUE, "rb") as handle:
        r = client.post("/products/import", files={"file": ("c.csv", handle, "text/csv")})
    assert r.status_code == 200, r.text
    return {
        p["product"]["display_name"]: p["product"] for p in client.get("/products?limit=50").json()
    }


@pytest.fixture()
def shop(client):
    return client.post("/shops", json={"name": "Ramesh Kirana"}).json()


def teach(client, shop, image, **form):
    return client.post(
        f"/shops/{shop['id']}/references",
        files={"image": ("p.jpg", jpeg(image), "image/jpeg")},
        data=form,
    )
