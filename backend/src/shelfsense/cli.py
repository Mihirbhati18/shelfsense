"""Command-line tools for the catalogue.

shelfsense validate CATALOGUE.csv
shelfsense search CATALOGUE.csv "MAGG1 ATTA 80g"
shelfsense import-off DUMP.jsonl.gz --out off_india.csv
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from .catalogue.io import load_catalogue, save_catalogue
from .catalogue.off_import import import_dump
from .catalogue.search import CatalogueIndex


def _validate(args: argparse.Namespace) -> int:
    report = load_catalogue(args.catalogue)
    print(f"{len(report.products)} valid products")
    for error in report.errors:
        print(f"  row {error.row}: {error.message}")
    for dup in report.duplicates:
        print(f"  row {dup.row}: duplicate of row {dup.first_row} (same {dup.reason})")
    return 0 if report.ok else 1


def _search(args: argparse.Namespace) -> int:
    report = load_catalogue(args.catalogue)
    results = CatalogueIndex(report.products).search(args.text, top_k=args.top)
    if not results:
        print("no match")
        return 1
    for rank, match in enumerate(results, start=1):
        size = {True: "size ok", False: "size differs", None: ""}[match.size_match]
        print(f"{rank}. {match.score:5.1f}  {match.product.display_name}  {size}".rstrip())
    return 0


def _import_off(args: argparse.Namespace) -> int:
    products, stats = import_dump(args.dump, country=args.country)
    save_catalogue(products, args.out)
    print(
        f"read {stats.read}, kept {stats.kept}, other country {stats.other_country}, "
        f"missing fields {stats.missing_fields}, invalid barcode {stats.invalid_barcode}, "
        f"duplicates {stats.duplicates}"
    )
    print(f"wrote {args.out}")
    return 0


def _make_embedder(name: str):
    from .recognition.embeddings import ClassicalEmbedder, FusionEmbedder

    if name == "baseline":
        return ClassicalEmbedder()
    from .recognition.clip_embedder import ClipEmbedder  # needs the vision extra

    if name == "clip":
        return ClipEmbedder()
    return FusionEmbedder(ClassicalEmbedder(), ClipEmbedder(), weight=0.5)


def _evaluate(args: argparse.Namespace) -> int:
    from .recognition.evaluate import evaluate, load_dataset
    from .recognition.keypoints import KeypointVerifier

    dataset = load_dataset(args.dataset, args.refs, args.augmented)
    if not dataset.queries:
        print("no images found")
        return 1
    verifier = None if args.no_keypoints else KeypointVerifier(args.keypoints)
    for name in args.embedder:
        print(f"## {name}")
        print(evaluate(dataset, _make_embedder(name), verifier).table())
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shelfsense", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)

    validate = commands.add_parser("validate", help="check a catalogue CSV")
    validate.add_argument("catalogue")
    validate.set_defaults(handler=_validate)

    search = commands.add_parser("search", help="find products from OCR text")
    search.add_argument("catalogue")
    search.add_argument("text")
    search.add_argument("--top", type=int, default=5)
    search.set_defaults(handler=_search)

    off = commands.add_parser("import-off", help="import products from an Open Food Facts dump")
    off.add_argument("dump")
    off.add_argument("--out", required=True)
    off.add_argument("--country", default="en:india")
    off.set_defaults(handler=_import_off)

    ev = commands.add_parser("evaluate", help="measure recognition accuracy on an image folder")
    ev.add_argument("dataset", help="folder with one sub-folder of images per product")
    ev.add_argument(
        "--embedder", nargs="+", choices=["baseline", "clip", "fusion"], default=["baseline"]
    )
    ev.add_argument("--refs", type=int, default=1, help="reference images per product")
    ev.add_argument("--augmented", type=int, default=3, help="views when no spare image exists")
    ev.add_argument("--keypoints", choices=["orb", "sift"], default="orb")
    ev.add_argument("--no-keypoints", action="store_true")
    ev.set_defaults(handler=_evaluate)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
