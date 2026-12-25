# Data

## Catalogue

`sample_catalogue.csv` is a small illustrative catalogue used by tests and the quick start. Its barcodes are **synthetic**: they use the GS1 in-store prefix range (200-299), which is reserved for internal use and never assigned to real products. Prices and pack counts in it are illustrative, not real MRPs.

Columns:

| Column | Example | Notes |
| --- | --- | --- |
| barcode | 2000000000015 | GTIN-8/12/13/14, check digit verified; optional |
| brand | Maggi | required |
| product | Noodles | required |
| variant | Atta | optional |
| size | 80 g | free text, parsed into base units |
| mrp | 15 | rupees; optional |
| pack_type | single | single, multipack, carton, strip, loose |
| units_per_pack | 1 | e.g. 48 for a carton |
| category | noodles | optional |
| image_file | maggi-atta-80g-front.jpg | file name inside the image folder; optional |
| image_url | https://... | where the image came from (e.g. Open Food Facts); optional |
| source | sample | where the record came from |

## Evaluation catalogue

`eval_catalogue.csv` lists the 32 real products used by `scripts/evaluate_ocr.py` and `scripts/evaluate_shelf.py --catalogue`. Its `image_file` column holds the product's folder name in `data/images/eval/`. Product data from Open Food Facts, openfoodfacts.org (ODbL); one Lay's name was corrected to match its pack.

## Starting product list

`backend/src/shelfsense/catalogue/starter.csv` holds 519 common Indian products that a new shop can load at once. It is built by `backend/scripts/build_starter_catalogue.py` from the most scanned Indian products in Open Food Facts and Open Beauty Facts (fetched on 2026-12-25). Records without a valid Indian barcode, a known brand, a clear name and a size were dropped, and the names were read through and corrected by hand. Contains information from Open Food Facts and Open Beauty Facts, made available under the Open Database License (ODbL); this list is under the same licence.

## Open Food Facts

Indian products can be imported from the [Open Food Facts](https://world.openfoodfacts.org/) data dump (JSONL, gzip):

```bash
shelfsense import-off path/to/openfoodfacts-products.jsonl.gz --out data/processed/off_india.csv
```

Open Food Facts data is available under the Open Database License (ODbL) and its images under CC BY-SA. Credit: "Product data from Open Food Facts, openfoodfacts.org".

## Images

Product images live in `data/images/`, which is ignored by git. Each collected image is listed in `data/images/sources.csv` (barcode, file, source URL, date) so it can be credited or replaced.
