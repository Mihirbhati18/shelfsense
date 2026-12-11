# ShelfSense

**Point a phone at a shop shelf; get a stock list and a daily reorder list, without typing and without billing software.**

[![CI](https://github.com/Mihirbhati18/shelfsense/actions/workflows/ci.yml/badge.svg)](https://github.com/Mihirbhati18/shelfsense/actions/workflows/ci.yml)

> Status: **phase 2 of 7** (recognition core, without the detector and the learned embedding model yet). The demo GIF, live link and results table will be added as later phases land. Everything listed under "Built" works today; everything under "Planned" does not exist yet.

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
- **Retrieval-based few-shot recognition**: confirmed crops are stored as embeddings; recognising a product is a nearest-neighbour search, so a new product is learned from one photo with no training
- **Keypoint verification** (ORB or SIFT + RANSAC homography) that picks the exact variant by comparing candidates: the winner must beat the runner-up by a clear margin
- **Decision engine**: auto-accept only when two independent signals agree (picture, keypoints, label text, barcode) on a trusted reference; any disagreement becomes "please look again"
- **Barcode-anchored teaching** with probation: barcode-taught references are trusted at once, tapped suggestions are promoted after a master-image match or repeated confirmations, and outlier references are quarantined

### Planned

- Product detection on shelf photos (YOLO)
- Recognition accuracy on real product photos
- OCR on crops, and a vision-language model for products with no reference
- PostgreSQL + pgvector for the shared reference library
- FastAPI REST API, PostgreSQL, mobile-first PWA with a smart camera
- Stock estimation for shops without billing and a lead-time-aware reorder list

## Tech stack

Python 3.10 · NumPy · OpenCV · PyTorch · OpenCLIP · pandas · pydantic · RapidFuzz · pytest · Ruff · GitHub Actions
(Planned: FastAPI, PostgreSQL + pgvector, React PWA, Docker)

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

# Optional: CLIP embeddings (PyTorch; GPU recommended, weights download on first use)
pip install -e ".[vision]"
python scripts/make_synthetic_eval.py ../data/processed/synthetic_eval
shelfsense evaluate ../data/processed/synthetic_eval --embedder baseline clip fusion --augmented 5
```

## Results

### Real product photos

32 Indian packaged products from [Open Food Facts](https://world.openfoodfacts.org/) (photos taken by contributors on phones: in hand, on tables, close-ups), including size look-alikes (Sprite 250 ml / 600 ml / 2.25 L, Thums Up 250 ml / 740 ml / 1 L, Maaza 600 ml / 1.2 L, Kurkure Masala Munch 78 g / 41.5 g). One photo per product is the reference; a *different* photo of the same product is the query. Two products had only one usable front photo and were tested with 3 augmented views each, so 36 queries: 30 real, 6 augmented.

| Embedding | Top-1 | Top-3 | + ORB re-rank | + SIFT re-rank | Embedding time |
| --- | --- | --- | --- | --- | --- |
| Classical baseline | 41.7% | 50.0% | 52.8% | | 1.6 ms/image (CPU) |
| **CLIP ViT-B/32** | **69.4%** | **83.3%** | 77.8% | **80.6%** | 10.2 ms/image (RTX 3050) |
| Fusion (0.5 / 0.5) | 69.4% | 80.6% | 72.2% | 69.4% | 13.6 ms/image |

Best: **CLIP with SIFT re-ranking, 80.6% top-1** from a single reference photo per product and no training. The test set is small (36 queries), so differences of one or two queries (about 3 points each) are within noise. Images are not in the repository; `data/images/sources.csv` (local) lists each image's URL, barcode and licence (CC BY-SA).

### Synthetic benchmark

30 generated packets in 15 look-alike pairs, 5 augmented views each (150 queries).

| Embedding | Top-1 | Top-3 | + ORB re-rank |
| --- | --- | --- | --- |
| Classical baseline | 61.3% | 86.7% | 84.7% |
| CLIP ViT-B/32 | 21.3% | 44.7% | 46.0% |
| Fusion (0.5 / 0.5) | 66.7% | 84.0% | 86.0% |

The ranking flips on real photos: flat generated cards lack the photographic detail CLIP was trained on. Kept as a regression check, not as evidence for model choice (decisions D-011, D-012).

## Tests

134 tests, 99% line coverage (the CLIP tests run locally and are skipped in CI, which does not install PyTorch). Recognition tests use generated packet images (coloured cards with brand text and seeded print patterns, viewed rotated, scaled and dimmed) so they run in CI without real photos. CI runs lint, format check and tests on every push and pull request.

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

- Shelf detection, OCR on images, the API and the app are not built yet (see "Planned").
- Recognition is tested on generated images only; accuracy on real shelf photos is not measured yet.
- The embedding in use is a classical baseline (colour histogram + edge layout). It separates brands but not sizes of one brand; keypoint verification handles sizes.
- The sample catalogue uses synthetic in-store barcodes (prefix 2xx), not real product barcodes.

## Author

Mihir Bhati ([@Mihirbhati18](https://github.com/Mihirbhati18)): design, implementation, testing.
