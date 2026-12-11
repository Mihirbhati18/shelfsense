import importlib.util

import pytest

from shelfsense.catalogue.io import load_catalogue

from .paths import REPO_ROOT, SAMPLE_CATALOGUE  # noqa: F401  (re-exported for tests)

if importlib.util.find_spec("fastapi") is not None:
    from .api_support import catalogue, client, detector, shop  # noqa: F401  (shared fixtures)


@pytest.fixture(scope="session")
def sample_products():
    report = load_catalogue(SAMPLE_CATALOGUE)
    assert report.ok, (report.errors, report.duplicates)
    return report.products
