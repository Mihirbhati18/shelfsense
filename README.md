# ShelfSense

**Point a phone at a shop shelf; get a stock list and a daily reorder list, without typing and without billing software.**

[![CI](https://github.com/Mihirbhati18/shelfsense/actions/workflows/ci.yml/badge.svg)](https://github.com/Mihirbhati18/shelfsense/actions/workflows/ci.yml)

> Status: **phase 1 of 7** (product catalogue and data tools). The demo GIF, live link and results table will be added as later phases land. Everything listed under "Built" works today; everything under "Planned" does not exist yet.

## Who it is for

India has over a crore of small kirana and medical shops. Most of them never issue bills, so inventory apps that depend on recorded sales do not work for them, and entering hundreds of products by hand takes days. Shopkeepers end up reordering from memory and running out of fast-selling items.

ShelfSense learns each product once (from its barcode, or from a suggestion the shopkeeper taps), then recognises it from shelf photos and estimates stock from periodic counts instead of sales records.

## Features

### Built

- **Product catalogue** with a strict record format (brand, product, variant, size, pack type) and duplicate detection
- **GTIN/EAN barcode validation** with check-digit verification and Indian (890) prefix detection
- **Size parsing** from free text ("1.5 L", "4 x 70 g", "500ml") into normalised base units
- **OCR-text catalogue search**: fuzzy matching that tolerates OCR errors ("MAGG1 ATTA 80g") and boosts candidates whose size matches
- **Open Food Facts importer** that streams the public dump and keeps only Indian products

### Planned

- Shelf-photo recognition: YOLO detection, CLIP embeddings, keypoint verification, OCR
- Barcode-anchored teaching and retrieval-based few-shot recognition (pgvector)
- FastAPI REST API, PostgreSQL, mobile-first PWA with a smart camera
- Stock estimation for shops without billing and a lead-time-aware reorder list

## Tech stack

Python 3.10 · pandas · pydantic · RapidFuzz · pytest · Ruff · GitHub Actions
(Planned: FastAPI, PostgreSQL + pgvector, PyTorch, OpenCV, React PWA, Docker)

## Quick start

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"

# Validate the sample catalogue
shelfsense validate ../data/sample_catalogue.csv

# Search it the way OCR text would arrive
shelfsense search ../data/sample_catalogue.csv "MAGG1 ATTA 80g"
```

## Tests

74 tests, 98% line coverage (phase 1). CI runs lint, format check and tests on every push and pull request.

```bash
cd backend
pytest --cov=shelfsense
ruff check src tests
```

## Data

Product images are not stored in this repository. See [data/README.md](data/README.md) for how the catalogue and images are sourced and credited.

## Docs

- [Architecture](docs/architecture.md)
- [Decisions log](docs/decisions.md)

## Limits

- Recognition, the API and the app are not built yet (see "Planned").
- The sample catalogue uses synthetic in-store barcodes (prefix 2xx), not real product barcodes.

## Author

Mihir Bhati ([@Mihirbhati18](https://github.com/Mihirbhati18)): design, implementation, testing.
