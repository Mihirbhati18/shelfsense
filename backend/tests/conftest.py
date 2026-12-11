from pathlib import Path

import pytest

from shelfsense.catalogue.io import load_catalogue

REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_CATALOGUE = REPO_ROOT / "data" / "sample_catalogue.csv"


@pytest.fixture(scope="session")
def sample_products():
    report = load_catalogue(SAMPLE_CATALOGUE)
    assert report.ok, (report.errors, report.duplicates)
    return report.products
