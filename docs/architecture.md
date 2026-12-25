# Architecture

ShelfSense has three parts: a phone web app (PWA) that takes good photos, a Python backend that understands them, and a product catalogue that every answer is checked against.

```
Phone (PWA)                              Backend (FastAPI)
-----------                              -----------------
smart camera: light, blur, tilt   --->   detection (YOLO): where are the packets
barcode scan                      photo  grouping (CLIP embeddings)
review screen (green/yellow/red)  <---   matching: reference search (pgvector) + keypoints
stock, reorder list               result OCR + vision-language model for new products
                                         catalogue grounding, verification rules
                                         stock estimation, reorder engine
                                         PostgreSQL + pgvector
```

## Recognition flow

1. **Divide:** the detector finds each packet; look-alike packets are grouped so one confirmation labels the whole group.
2. **Match known products:** each group is compared with the shop's own reference photos (a closed set of a few hundred products).
3. **Confirm:** a match is shown green only with two independent signals (picture + keypoints, picture + label text, or a barcode).
4. **Learn new products:** scan the barcode once, or tap one of the suggestions built from OCR text, the vision model and the catalogue.
5. **Save:** the confirmed crop becomes a new reference; no model is retrained.

## Stock without billing

Stock is anchored by real counts (shelf photos plus confirmation). Between counts:

- sold = previous count + stock in - new count
- the daily sales rate is an exponentially weighted moving average, so recent weeks count more
- estimated stock = last count + stock in - days x rate, shown as a range

Reorder alerts fire when days of stock left is at most the distributor's delivery time plus a safety margin.

## Built so far

### Stock and reordering (phase 5)

| Module | Responsibility |
| --- | --- |
| `stock/engine.py` | Events (count, stock in, sale); EWMA sales rate from counts, restock-rhythm fallback; estimate with calibrated range; anomaly flags |
| `stock/reorder.py` | Order lines by lead time, safety and cover days, pack rounding, priority; grouping by distributor; WhatsApp text; not-moving items |
| `stock/simulate.py` | Shop simulation comparing reorder strategies |
| `api/stock_routes.py` | Distributors, product settings, stock events, scan to counts, `/stock`, `/reorder` |

### API and database (phase 4)

`backend/src/shelfsense/api/`

| Module | Responsibility |
| --- | --- |
| `config.py` | Settings from environment variables |
| `db.py` | SQLAlchemy models: shops, products, product_references, scans, scan_items |
| `services.py` | Model loading, per-shop reference index cache, image storage |
| `schemas.py` | Request and response bodies |
| `app.py` | FastAPI routes; timing middleware |
| `page_routes.py` | The page for customers and its settings |
| `setup_routes.py` | Starting list, distributors, CSV import |
| `../migrations/` | Alembic schema migrations |

Teaching stores the crop on disk and its embedding in the database, then invalidates the shop's cached index. A scan runs the shelf recognizer against that index and stores every item with its level and candidate products; confirming an item adds its crop as a new pending reference, or a trusted one when the product's own barcode is sent with it. `recheck` then runs the recognizer again on the packets that are still red, with their stored boxes instead of the detector. Each reference made from a scan keeps the id of its packet (`scan_item_id`), so `undo` can delete exactly the references and pictures an answer created, then check every unanswered packet again.

### Recognition core (phase 2)

`backend/src/shelfsense/recognition/`

| Module | Responsibility |
| --- | --- |
| `embeddings.py` | `Embedder` interface; classical baseline (HSV histogram + edge layout) |
| `index.py` | Reference index: cosine nearest-neighbour search, one hit per product, reference status (pending, trusted, quarantined), outlier detection, save/load |
| `keypoints.py` | ORB/SIFT keypoints, Lowe ratio test, RANSAC homography; `best_match` picks a variant only with a clear margin over the runner-up |
| `decision.py` | Combines picture, keypoints, label text and barcode into green / yellow / red |
| `teaching.py` | Barcode teaching (trusted), choice teaching (pending), promotion, clean-up |
| `barcode_photo.py` | Reads a barcode number from a photo (OpenCV), accepting only valid check digits |
| `trust.py` | Decides which tapped references are trusted, on probation or ignored, from all of a product's references together |
| `ocr.py` | Reads the shelf once with RapidOCR (optional), shares words out to packets, matches them to one catalogue product or none |
| `clip_embedder.py` | CLIP image and text embeddings (optional `vision` extra) |
| `augment.py`, `evaluate.py` | Shelf-style augmentation; retrieval benchmark behind `shelfsense evaluate` |

### Shelf detection (phase 3)

| Module | Responsibility |
| --- | --- |
| `detection.py` | `Detector` interface; NMS, size/shape filters, nested-box resolution, cropping |
| `owl_detector.py` | OWLv2 open-vocabulary detector (optional `vision` extra) |
| `shelf.py` | End-to-end recognizer: detect, embed, retrieve, keypoint re-rank, read labels, decide, count |
| `composite.py` | Shelf composites from real photos with exact ground truth; IoU and packet-in-tile scoring |
| `scripts/evaluate_shelf.py` | End-to-end benchmark on composites |

### Catalogue (phase 1)

`backend/src/shelfsense/catalogue/`

| Module | Responsibility |
| --- | --- |
| `starter.py`, `starter.csv` | The 519 products a new shop can start with |
| `shop_import.py` | Reads CSV exports from billing software: finds columns by common headings, joins batches of one product |
| `barcodes.py` | GTIN-8/12/13/14 check digits, Indian and in-store prefixes |
| `units.py` | Parse sizes like "4 x 70 g" into base units (g, ml, pcs) |
| `models.py` | `Product` record and normalised keys for duplicate detection |
| `io.py` | Load, validate, deduplicate and save catalogue CSVs |
| `search.py` | Fuzzy search from OCR text to catalogue products |
| `off_import.py` | Stream the Open Food Facts dump and keep Indian products |
