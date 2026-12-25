# ShelfSense

**Point a phone at a shop shelf; get a stock list and a daily reorder list, without typing and without billing software.**

**[Watch the 90-second demo](https://youtu.be/EI9P92sWI7A)**: one shelf photo turns two things to order into six.

[![CI](https://github.com/Mihirbhati18/shelfsense/actions/workflows/ci.yml/badge.svg)](https://github.com/Mihirbhati18/shelfsense/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

| What to order today | Stock, as a number and a range | What a customer sees |
| --- | --- | --- |
| <img src="docs/images/orders-today.png" width="250" alt="Order list grouped by distributor, with a button to send each order on WhatsApp"> | <img src="docs/images/stock-list.png" width="250" alt="Stock list with an estimated number, a range and days left for each product"> | <img src="docs/images/customer-page.png" width="250" alt="Customer page that shows products as Available or Few left, without numbers"> |

<sub>Screens from the working app, with sample data.</sub>

> Status: shelf recognition, label reading, REST API, stock estimation with a daily reorder list, and the phone web app are built. It has not been tested in a real shop yet. Everything under "Built" works today; everything under "Planned" does not exist yet.

## Who it is for

India has over a crore of small kirana and medical shops. Most of them never issue bills, so inventory apps that depend on recorded sales do not work for them, and entering hundreds of products by hand takes days. Shopkeepers end up reordering from memory and running out of fast-selling items.

ShelfSense learns each product once (from its barcode, or from a suggestion the shopkeeper taps), then recognises it from shelf photos and estimates stock from periodic counts instead of sales records.

## How it works

```
shelf photo
  -> find packets       OWLv2 open-vocabulary detection ("a packet", "a bottle", "a jar")
  -> fingerprint        CLIP embeddings
  -> match              nearest references of this shop (retrieval, no training)
  -> check exact print  SIFT keypoints + RANSAC, winner must beat runner-up by 1.3x
  -> read the label     RapidOCR (optional), matched to one catalogue product or none
  -> decide             green only if two independent signals agree on a trusted reference
  -> count              visible packets per product
```

## Features

### Built

- **Phone web app (React PWA)**: camera with light, blur and motion checks, review screen, order slips with a WhatsApp message, stock list
- **Shop setup from zero**: a starting list of 519 common Indian products with real barcodes, distributors with delivery days and pack sizes, and a CSV import from billing software that shows a preview before anything is saved
- **Teaching from the phone**: tap an unknown packet and say what it is by photographing its barcode, searching by name, or adding a new product; the app then looks again at the rest of the shelf, so one answer can name its neighbours
- **Page for customers**: a link and QR code showing each product as "Available", "Few left" or "Ask the shop", never a number; closed until the shopkeeper opens it, with any product hidden on request
- **Undo**: take back any answer on the review screen; the app forgets the photos it learned from it, checks the shelf again without them, and replaces the count when it is saved again
- **Label reading (OCR)**: reads the shelf once, shares the words out to packets, and uses them only when they clearly fit one product; tells look-alike variants apart, suggests products the shop has not taught yet, and asks "is it one of these?" when only the size is unclear
- **Stock without billing**: stock estimated from counts and deliveries with an EWMA sales rate and a calibrated range; daily order list by lead time, pack size and priority, grouped by distributor, with a ready-to-send WhatsApp message; "not moving" items; flags for unrecorded deliveries
- **REST API (FastAPI)**: shops, catalogue (search, CSV import, barcode lookup), teaching by barcode or choice, shelf scans, item confirmation that teaches the shop; request timing header on every response
- **Database**: SQLAlchemy 2.0 models with Alembic migrations; SQLite locally, PostgreSQL (pgvector image) verified in CI; Docker image and compose stack
- **Shelf detection** with OWLv2, an open-vocabulary detector: finds packets from text prompts with no training on shelf data, plus clean-up (non-maximum suppression, size and shape filters, nested-box resolution)
- **End-to-end shelf recognizer**: detect, crop, recognise, decide green / yellow / red, count per product
- **Retrieval-based few-shot recognition**: confirmed crops are stored as embeddings; a new product is learned from one photo with no training
- **CLIP embeddings** (with a classical baseline and a fusion option behind one interface)
- **Keypoint verification** (SIFT or ORB + RANSAC homography) that separates look-alike sizes by comparing candidates
- **Decision engine**: auto-accept only when two independent signals agree on a trusted reference; disagreements become "please look again"
- **Barcode-anchored teaching with earned trust**: a barcode is trusted at once; a tapped answer is trusted after three matching packets from at least two shelf photos, loses that trust if an answer behind it is undone, and is ignored if it looks unlike the rest
- **Product catalogue**: strict record format, GTIN check-digit validation, size parsing, OCR-tolerant search, Open Food Facts importer
- **Evaluation tools**: retrieval benchmark (`shelfsense evaluate`) and end-to-end shelf benchmark on composites of real photos

### Planned

- Export of the shop's own product catalogue
- A vision-language model for products with no reference
- pgvector similarity search for the shared reference library across shops
- A small fast detector trained on OWLv2's detections (knowledge distillation) if speed requires it

## Tech stack

Python 3.10 · FastAPI · SQLAlchemy · Alembic · PostgreSQL · SQLite · Docker · PyTorch · Hugging Face Transformers (OWLv2) · OpenCLIP · RapidOCR (ONNX Runtime) · OpenCV · NumPy · pandas · pydantic · RapidFuzz · pytest · Ruff · GitHub Actions · React · TypeScript · Vite · Vitest
(Planned: pgvector search)

## Quick start

You need Python 3.10 or newer and Node.js 22.12 or newer. A graphics card makes scans faster but is not required.

**1. Start the server**

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[api,vision,ocr]"
pip install --no-deps rapidocr-onnxruntime==1.4.4
alembic upgrade head

# Turn on label reading, so packets get name suggestions from the first photo
# Windows PowerShell: $env:SHELFSENSE_OCR="rapid"    macOS/Linux: export SHELFSENSE_OCR=rapid
uvicorn shelfsense.api.main:app       # API docs at http://localhost:8000/docs
```

The first scan is slow, because it downloads the vision models (CLIP and OWLv2, about 1.2 GB). If port 8000 is taken, add `--port 8001` and start the app below with `VITE_API_URL=http://localhost:8001`.

**2. Start the app**, in a second terminal

```bash
cd frontend
npm install
npm run dev                           # open http://localhost:5173
```

**3. Try it**

1. Type a shop name, then tap **Load products** to add the 519 common products.
2. Tap the camera button and photograph a shelf, or choose a photo.
3. Say what each packet is. The first photo of a new shop is mostly questions; every answer teaches the app, so later photos need fewer taps.
4. Save the count. The order list appears after a second count on a later day, once the app knows how fast things sell.

All settings are listed in [.env.example](.env.example).

### With Docker

PostgreSQL and the API, with light stand-ins for the vision models by default:

```bash
cp .env.example .env    # set POSTGRES_PASSWORD
docker compose up --build
```

### Command-line tools and benchmarks

```bash
shelfsense search ../data/sample_catalogue.csv "MAGG1 ATTA 80g"
shelfsense evaluate PATH/TO/IMAGES --embedder baseline clip fusion --keypoints sift
python scripts/evaluate_shelf.py PATH/TO/IMAGES --shelves 6 --per-shelf 10
python scripts/evaluate_shelf.py PATH/TO/IMAGES --catalogue ../data/eval_catalogue.csv
```

`PATH/TO/IMAGES` holds one folder per product with two or more photos; see [data/README.md](data/README.md).

### API

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/shops` | Create a shop |
| GET | `/products?q=` | Search the catalogue with OCR-style text |
| POST | `/products/import` | Import a catalogue CSV |
| GET | `/products/barcode/{code}` | Look up by barcode (check digit verified) |
| POST | `/products` | Add a product to the catalogue |
| POST | `/products/starter` | Load the starting product list |
| GET | `/shops/{id}/setup` | What the shop has set up so far |
| GET, POST, PUT, DELETE | `/shops/{id}/distributors` | Distributors, delivery days and what each one supplies |
| GET, PUT | `/shops/{id}/page` | The page for customers: open or closed, WhatsApp number, hidden products |
| GET | `/public/{code}` | What customers see: names and labels only |
| POST | `/shops/{id}/import` | Products and stock from a CSV; a preview unless `save=true` |
| POST | `/barcodes/read` | Read the barcode number from a photo |
| POST | `/shops/{id}/references` | Teach a product from a photo, by barcode (trusted) or product id (pending) |
| POST | `/shops/{id}/scans` | Recognise and count every packet on a shelf photo |
| POST | `/shops/{id}/scans/{scan}/items/{item}/confirm` | Confirm an item; its crop teaches the shop (trusted at once when its barcode is given) |
| POST | `/shops/{id}/scans/{scan}/recheck` | Look again at the not-taught packets after teaching |
| POST | `/shops/{id}/scans/{scan}/undo` | Take back answers, forget what they taught, and look again |

## Results

All results below were measured on an NVIDIA RTX 3050 Laptop GPU (4 GB). Product photos come from [Open Food Facts](https://world.openfoodfacts.org/) (contributors' phone photos, CC BY-SA) and are not stored in this repository.

### End to end: shelf photo to named products

Shelf composites: 6 shelves, 10 packets each (60 packets), built by placing real photos of 32 Indian products on a generated shelf, so every packet's position and identity is known. References are a *different* photo of each product.

| Measure | Pictures only | With label reading |
| --- | --- | --- |
| Packets found (packet-in-tile recall) | **100%** (60 / 60) | same |
| Detection precision (packet-in-tile) | **92.3%** | same |
| Detection, strict IoU 0.5 (recall / precision) | 78.3% / 72.3% | same |
| Packets named correctly (green or yellow) | 61.7% (37 / 60) | **66.7%** (40 / 60) |
| Right product named or offered first (incl. red "Is it ...?") | 75.0% (45 / 60) | 75.0% (45 / 60) |
| Auto-accepted (green) and correct | 14 of 15 | **20 of 21** |
| Time per shelf photo (mean, repeated runs) | 2.6 to 3.0 s | 4.2 to 6.4 s |

How to read this: each true box is a whole photo tile, background included, while the detector boxes only the packet inside it, so strict IoU matching counts many good boxes as misses; packet-in-tile matching is the fairer measure and both are reported. Composites contain real packaging but not real shelf clutter, so real shelf photos will score lower. Label reading adds correct automatic answers but does not fix the one wrong one. Since D-018, a packet with only a middling picture match is red ("not taught yet") with its best guess offered as one tap, so "named correctly" is lower than the 75.0% of the old rule while the right product is still offered first as often.

### Reading labels

62 photos of the same 32 products, searched in a catalogue of those 32. Reproduce with `scripts/evaluate_ocr.py`.

| Measure | Result |
| --- | --- |
| Some text read | 91.9% |
| Right product first / in the top 3 | 66.1% / 79.0% |
| Words clear enough to decide | 41.9% (26 / 62) |
| Right when it decided | **26 of 26** |

Most undecided photos show only a brand ("Sprite"), which fits every size. One Lay's catalogue name was corrected after reading its pack.

### Real shelf photos (found online)

Measured before label reading was added.

Two shelf photos found online (not stored in this repository; low-resolution screenshots, about 700 x 425 and 360 x 355 pixels). One packet per brand was taught by cropping it from the photo, the 32 Indian products stayed in the index as distractors, and the whole shelf was recognised. The taught packets themselves are excluded from these counts.

| Measure | Old-style shop shelf | Supermarket aisle |
| --- | --- | --- |
| Boxes found | 70, nearly every packet separately | 61; small far jars merged into one box per row |
| Copies of taught products named correctly | 22 / 27 (81%) | Horlicks 4 / 4; Complan mostly, some angled packs on the top shelf red |
| Untaught products | 27 boxes red, 4 still get a wrong guess | many tiny packs still get a wrong guess |
| Wrong auto-accepts (green) | 2 of 5: Robin Stysel taken for the taught Robin Starch (same design, one word differs) | 0 of 3 |
| Time per photo | 10.5 s | 13.1 s |

What this shows: teach-once-find-the-rest works for distinct packs; look-alike variants need the words on the pack, which is why label reading was added; far, small items need higher-resolution photos or tiled detection. Two photos are a spot check, not a benchmark.

### Stock and reordering (simulated)

Simulated shops, not real data: 5 runs x 30 products x 120 days, Poisson demand with weekend peaks and demand shifts in 40% of products, 2-day delivery, counts that miss 15% of hidden stock. Reproduce with `python scripts/simulate_stock.py`.

| How the shop is run | Days out of stock | Lost sales | Stock held (days of demand) |
| --- | --- | --- | --- |
| **ShelfSense** (weekly count + daily order list) | **1.0%** | **0.6%** | 7.4 |
| Reorder when the shelf is empty | 12.8% | 12.9% | 5.1 |
| Fixed weekly order of the usual amount | 4.5% | 6.9% | 19.8 |

The estimated range ("about 20-25 left") contains the true stock 82% of the time; mean absolute error 7.7 units. Calibrated on simulated data (decision D-016); it needs re-checking with real shop data.

### Through the API

Real models (OWLv2 + CLIP + SIFT) on the RTX 3050, SQLite: 32 products taught through `POST /shops/{id}/references`, then 3 composite shelves of 10 real-product photos scanned through `POST /shops/{id}/scans`.

| Measure | Result |
| --- | --- |
| Teach request (median) | 47 ms (first request 19.9 s: models load once) |
| Scan request (median) | 4.25 s |
| Packets found | 30 / 30 |
| Packets named correctly | 22 / 30 |

All items were yellow: products taught by choice start on probation, so nothing is auto-accepted until confirmed (by design). Measured before D-018.

### Recognition from one reference photo

32 products including size look-alikes (Sprite 250 ml / 600 ml / 2.25 L, Thums Up 250 ml / 740 ml / 1 L, Maaza 600 ml / 1.2 L). 36 queries: 30 real photos, 6 augmented views for two products with a single photo.

| Embedding | Top-1 | Top-3 | + ORB re-rank | + SIFT re-rank | Embedding time |
| --- | --- | --- | --- | --- | --- |
| Classical baseline | 41.7% | 50.0% | 52.8% | | 1.6 ms/image (CPU) |
| **CLIP ViT-B/32** | **69.4%** | **83.3%** | 77.8% | **80.6%** | 10.2 ms/image |
| Fusion (0.5 / 0.5) | 69.4% | 80.6% | 72.2% | 69.4% | 13.6 ms/image |

The test set is small: one query is about 3 points.

### Synthetic benchmark

30 generated packets in 15 look-alike pairs, 150 augmented queries. The ranking is the reverse of real photos (baseline 61.3% top-1, CLIP 21.3%): generated cards lack photographic detail, and OWLv2 does not detect them at all. Kept as a regression check only (decisions D-011, D-012).

## Tests

277 backend tests, 99% line coverage, plus 58 frontend tests. CI runs lint, format check and tests on SQLite, the API and migration tests again on PostgreSQL, and builds and smoke-tests the Docker image. Tests that need PyTorch, model weights or the local photo set (CLIP, OWLv2) run on the development machine and are skipped in CI.

```bash
cd backend
pytest --cov=shelfsense
ruff check src tests scripts
```

## Docs

- [Architecture](docs/architecture.md)
- [Decisions log](docs/decisions.md)

## Limits

- Not yet tested on real, cluttered shelf photos with labels; composites are the closest measured setting.
- Counts are *visible* packets; packets hidden behind the front row are not counted.
- 4 to 6 s per shelf photo with label reading on a laptop GPU; the phone sends photos to a server.
- Label reading handles Latin letters only, and has not been re-measured on real shelf photos.
- Barcode reading has been tested on drawn barcodes only (tilted, dim, noisy, slightly blurred), not on real packets; strong blur is not read, and the number can be typed instead.
- Answers can be undone on that scan's review screen only; the app has no list of past scans yet. A product added to the list by mistake stays in the list.
- The CSV import has been tested on made-up files only, not on real exports from a billing program. It does not read expiry dates.
- The starting list has packaged food, drinks and personal care; loose goods and most medicines are not in it.
- The API has no authentication yet, so it is for local use only. This matters most for the page for customers: before a shop's link is put on the internet, every route except `/public/{code}` must need a login, or the exact stock could be read there.
- Reference search runs in memory per shop; pgvector search for a shared library across shops is planned.
- The sample catalogue uses synthetic in-store barcodes (prefix 2xx), not real product barcodes.

## License

[MIT](LICENSE) for the code. The starting product list (`backend/src/shelfsense/catalogue/starter.csv`) is made from [Open Food Facts](https://world.openfoodfacts.org) and [Open Beauty Facts](https://world.openbeautyfacts.org) and stays under their [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/). Models used: OWLv2 and CLIP (Apache-2.0 / MIT licensed weights), downloaded at runtime; RapidOCR (Apache-2.0), installed separately.

## Author

Mihir Bhati ([@Mihirbhati18](https://github.com/Mihirbhati18)): design, implementation, testing.
