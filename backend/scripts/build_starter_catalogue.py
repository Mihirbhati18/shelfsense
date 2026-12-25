"""Build backend/src/shelfsense/catalogue/starter.csv, the list a new shop starts with.

Open Food Facts and Open Beauty Facts are filled in by volunteers, so names carry
sizes, prices, owners and typing mistakes. A record is kept only when barcode, brand,
name and size are all usable. The names left after the rules were read through by
hand. A shorter list the shop can trust beats a long one with wrong suggestions.

    python scripts/build_starter_catalogue.py --fetch raw/   # download, slowly
    python scripts/build_starter_catalogue.py raw/           # clean and write

Data: Open Food Facts and Open Beauty Facts contributors, ODbL.
"""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib.parse
import urllib.request
from collections.abc import Iterable
from pathlib import Path

from pydantic import ValidationError

from shelfsense.catalogue import barcodes
from shelfsense.catalogue.io import save_catalogue
from shelfsense.catalogue.models import Product, normalize_text
from shelfsense.catalogue.starter import STARTER_FILE
from shelfsense.catalogue.units import parse_size

SOURCE = "open food facts"

# Registered in India (890), or Mondelez's range for Indian Cadbury and Oreo packs.
_PREFIXES = ("890", "7622202")
_NUMBER_UNIT = r"\d+(?:[.,]\d+)?\s*(?:kgs?|gms?|grams?|g|mls?|ltrs?|litres?|liters?|l)"
_SIZE = re.compile(rf"\(?\b{_NUMBER_UNIT}\b\.?\)?", re.IGNORECASE)
_NOISE = re.compile(
    r"\(\d*\)|\brs\.?\s*\d+|\b\d+\s*rs\b|₹\s*\d+"
    r"|\b(?:mrp|made in india|br|pet|pack|flavou?r(?:ed)?)\b",
    re.IGNORECASE,
)
_PLAIN = re.compile(r"[A-Za-z0-9 &'.,+%/!-]+")
_LIMITS = {"g": (2, 10_000), "ml": (5, 5_000)}

# The name on the pack -> how volunteers wrote it, owners included. A record whose brand
# is not here is dropped: an unknown brand cannot be told from a typing mistake.
_BRANDS = {
    "Aashirvaad": "", "Act II": "", "Amul": "", "Cavin's": "cavins",
    "Aquafina": "aquafina is sold by pepsico", "Baidyanath": "",
    "Bajaj": "", "Balaji": "balaji wafers|balaji namkeen", "Bikaji": "", "Bingo": "",
    "Biotique": "", "Bisleri": "", "Boroline": "", "Bournvita": "",
    "Britannia": "britannia industries ltd|britannia digestive|brittania|britaninia|brityana",
    "Cadbury": "cadbury bournville|cadbury is sold by modelez|cadbury is sold by mondelez "
    "international|cadbuary",
    "Campa": "", "Catch": "", "Cetaphil": "", "Chheda's": "", "Ching's": "ching s secret",
    "Cipla": "cipla health", "Coca-Cola": "coke|cola|coca cola company|the coca cola company|"
    "hindustan coca cola beverages pvt ltd|coco cola|coca cola zero",
    "Colgate": "", "Dabur": "", "Dettol": "", "Dove": "", "Dukes": "", "Emami": "", "Eno": "",
    "Everest": "", "Fogg": "", "Fortune": "adani wilmar|awl agri business limited",
    "Freedom": "", "Garnier": "", "Glucon-D": "",
    "Godrej": "godrej consumer products limited|godrrj",
    "Gowardhan": "", "Haldiram's": "haldiram", "Hershey's": "", "Himalaya": "", "Horlicks": "",
    "HUL": "hindustan unilever limited|hindustan unilever ltd|unilever|hindustan",
    "ITC": "", "Johnson's": "", "Keo Karpin": "", "Kinley": "", "Kissan": "", "KitKat": "",
    "Knorr": "", "Kurkure": "", "Lay's": "lay s", "Listerine": "", "Lotte": "", "MTR": "",
    "Maggi": "maggie", "Mamaearth": "", "Mapro": "", "Milky Mist": "", "Minute Maid": "",
    "Mother Dairy": "", "Mysore Sandal": "mysore", "Nandini": "", "Nescafe": "", "Nestle": "",
    "Nihar": "nihar naturals", "Nivea": "", "Nycil": "", "Paper Boat": "", "Parachute": "",
    "Park Avenue": "", "Parle": "parle biscuits pvt ltd",
    "Parle Agro": "parle agro appy fizz|parley agro|appy|bailey|smoodh", "Patanjali": "",
    "Pears": "", "PepsiCo": "pepsico inc|pepsico india holdings pvt ltd|pepsi|pepsi cola",
    "Pond's": "", "Quaker": "", "Real": "", "Saffola": "", "Samrat": "", "Sensodyne": "",
    "Sunfeast": "dark fantasy", "Tang": "", "Tata": "tata sampann|tata soulfull", "Thums Up": "",
    "Too Yumm": "too yum", "Tropicana": "", "Unibic": "", "Vaseline": "vasaline", "Vivel": "",
    "Yardley": "", "7Up": "", "Mirinda": "", "Mars": "", "Orbit": "wrigley s",
}  # fmt: skip
BRANDS = {
    normalize_text(alias): name
    for name, aliases in _BRANDS.items()
    for alias in [name, *aliases.split("|")]
    if alias
}
# Products sold under their own name by a bigger company: that name is the brand.
_OWN_NAME = {
    "Coca-Cola": ["Sprite", "Fanta", "Limca", "Maaza", "Thums Up"],
    "PepsiCo": ["Pepsi", "7Up", "Mountain Dew", "Sting", "Mirinda", "Kurkure", "Quaker"],
    "Parle Agro": ["Appy Fizz", "Frooti", "Smoodh"],
    "HUL": ["Boost", "Horlicks", "Kissan", "Dove", "Pears", "Pond's", "Vaseline", "Closeup"],
    "ITC": ["Bingo", "Sunfeast", "Dark Fantasy"],
    "Nestle": ["KitKat", "Munch", "Milkybar", "Nescafe", "Milkmaid"],
    "Mars": ["Snickers"],
    "Parle": ["Frooti"],
}
_SPELLING = {
    "bhujiya": "Bhujia", "choclate": "Chocolate", "chrunchex": "Crunchex", "cofe": "Coffee",
    "gee": "Ghee", "kitkat": "KitKat", "maaza": "Maaza", "mazza": "Maaza", "museli": "Muesli",
    "origina": "Original", "orignal": "Original", "oreo": "Oreo", "ors": "ORS",
    "panjabi": "Punjabi", "tamato": "Tomato", "thumsup": "Thums Up", "ata": "Atta",
    "5050": "50-50", "20rs": "", "10rs": "", "alovera": "Aloe Vera", "saundarya": "Saundarya",
    "gobbless": "Gobbles", "lays": "Lay's", "ponds": "Pond's", "smoodh": "Smoodh",
    "cholate": "Chocolate", "covins": "Cavin's", "yumm": "Yumm", "mtr": "MTR", "spf": "SPF",
}  # fmt: skip
# Too vague to choose by, or wrong in the source.
_VAGUE = {
    "anti hfl", "badam pak", "bal", "biscuits", "chips", "classic", "coated wafer", "energy",
    "family fun", "food", "kreamy magic", "mad snack", "milk", "noodles", "oil", "potato chips",
    "soap", "toothpaste", "water", "winking cow vanilla", "advanced ayurveda", "hydra miracle",
    "chocominis", "apple drink", "hi", "dry",
}  # fmt: skip


# Read through by hand on 2026-12-25: name after the rules -> corrected name, "" to drop it.
_BY_HAND = {
    "American Cream Onion": "American Style Cream & Onion",
    "American Style Cream And Onion Chips": "American Style Cream & Onion",
    "American Onion": "American Style Cream & Onion",
    "Atta": "Chakki Atta",
    "Biscuits": "",
    "Bitter Chocolate": "Bitter Chocolate",
    "Bournvle Dark 50% Fruit And Nut": "Bournville Fruit & Nut",
    "Bis Hide &seek": "Hide & Seek",
    "Bitter Intense Dark Chocolate": "Bitter Dark Chocolate",
    "Britaninia Treat Choco Creme Biscuits": "Treat Choco Creme Biscuits",
    "Brittania Gobbles Chocolate Cake": "Gobbles Chocolate Cake",
    "Brittania Jimjam Pops": "Jim Jam Pops",
    "Butter Milk Amul": "Buttermilk",
    "Cake Choc Layered": "Choco Layered Cake",
    "Chocolate Brownie": "Chocolate Brownie Ice Cream",
    "Choco": "",
    "Cinthol Original Deodorant And Complexion Soap": "Cinthol Original Soap",
    "Cocoa Powder Medium FAT Cocoa Powder": "Cocoa Powder",
    "Coca Cola": "Coca-Cola",
    "Coke": "Coca-Cola",
    "Cranberry": "Bournville Cranberry",
    "Deep Moisturizer": "Intensive Care Deep Moisture",
    "Facewash Garnier Man Turbo Bright": "Men Turbo Bright Face Wash",
    "Fresh Tomato": "Fresh Tomato Ketchup",
    "Family": "",
    "Good Day - Cashew Cookies": "Good Day Cashew Cookies",
    "Good Day Cashew Cookie": "Good Day Cashew Cookies",
    "Good Day Cashew Cookies Medium": "Good Day Cashew Cookies",
    "Happy Happy - Parl": "Happy Happy Biscuits",
    "Haldiram Bhujia400g": "Bhujia",
    "Haldiram Moong Dal": "Moong Dal",
    "Hair OIL": "Hair Oil",
    "Onion Hair OIL": "Onion Hair Oil",
    "Jimjam": "Jim Jam Biscuits",
    "Kesh King Emami Anti Hfl": "",
    "K-Bomv Ramen": "",
    "Kool Coffee": "Kool Coffee",
    "Lotto Choco Pie With Rich Marshmallow": "Choco Pie",
    "Maggie Double Masala Instant Noodles": "Double Masala Noodles",
    "Marie Gold 10": "Marie Gold",
    "Marie Gold Biscuit": "Marie Gold",
    "Masala - A - Magic": "Masala-ae-Magic",
    "Masala Magic": "Masala-ae-Magic",
    "Malasa Masti": "Masala Masti",
    "Milk Bikis - Milk Sandwich": "Milk Bikis Milk Cream",
    "Milkmaid 100+ Recipes": "Milkmaid",
    "100+ Recipes": "Condensed Milk",
    "Mini": "Condensed Milk",
    "Milky Bar": "Milkybar",
    "Naturale Body Wash": "Naturale Body Wash",
    "Nutri Choice Zero": "NutriChoice Zero",
    "Nutri Choice": "NutriChoice Digestive",
    "Original Taste Can": "Original Taste",
    "Packaged Drinking Water": "Packaged Drinking Water",
    "Pasteurized Butter": "Butter",
    "Pure Milk Cheese Slices": "Cheese Slices",
    "Sunfest Dark Fantasy Bourbon": "Dark Fantasy Bourbon",
    "Dark Fantasy Bourbon Biscuit": "Dark Fantasy Bourbon",
    "Sandal Soap": "Soap",
    "Soulful Choco": "Soulfull Ragi Bites Choco",
    "Taaza Milky Milk": "Taaza Toned Milk",
    "Taaza": "Taaza Toned Milk",
    "Tasty Nuts Shing Bhujia": "Shing Bhujia",
    "Tiger Krunch Chocochips": "Tiger Krunch ChocoChips",
    "Vita Marie Gold Biscuits": "Vita Marie Gold",
    "Water Bottle": "Packaged Drinking Water",
    "West Indies Hot & Sweet Chilli": "West Indies Hot 'n' Sweet Chilli",
    "West Indies' Hot 'n' Sweet Chilli": "West Indies Hot 'n' Sweet Chilli",
    "Classics Salted": "Classic Salted",
    "Win Gold": "",
    "20,20 Nice Sugar": "20-20 Nice",
    "Wafers Choco": "",
}


def _words(text: str) -> str:
    """Tidy capitals and known misspellings, keeping words like KitKat as written."""
    done = []
    for word in text.split():
        fixed = _SPELLING.get(word.lower().strip(",.!"))
        if fixed is not None:
            done.append(fixed)
        elif word.islower() or (word.isupper() and len(word) > 3):
            done.append(word[:1].upper() + word[1:].lower())
        else:
            done.append(word)
    return " ".join(w for w in done if w)


def _without(prefix: str, text: str) -> str:
    """Drop a brand written again in front of the name: 'Amul Butter' -> 'Butter'."""
    front = normalize_text(prefix).split()
    words = text.split()
    for size in range(1, len(words) + 1):
        if normalize_text(" ".join(words[:size])).replace(" ", "") == "".join(front):
            return " ".join(words[size:]).strip(" -,.&")
    return text


def _name(text: str | None) -> str:
    name = _NOISE.sub(" ", _SIZE.sub(" ", text or ""))
    return _words(" ".join(name.split()).strip(" -,.!")).strip(" -,.!")


def clean_record(record: dict) -> Product | None:
    """A catalogue product from one volunteer record, or None when anything is doubtful."""
    code = barcodes.clean(record.get("code") or "")
    if not barcodes.is_valid(code) or not code.startswith(_PREFIXES):
        return None
    brand = BRANDS.get(normalize_text((record.get("brands") or "").split(",")[0]))
    raw = record.get("product_name_en") or record.get("product_name")
    name = _name(raw)
    if not brand or not name or not _PLAIN.fullmatch(name):
        return None
    size = parse_size(record.get("quantity"))
    if size is None or size.unit not in _LIMITS:
        return None
    low, high = _LIMITS[size.unit]
    printed = parse_size(raw)
    if not low <= size.value <= high or (printed and not printed.same_size(size)):
        return None

    name = _without(brand, name) or name
    for own in _OWN_NAME.get(brand, []):
        if normalize_text(name).startswith(normalize_text(own)):
            brand, name = own, _without(own, name) or own
            break
    if brand == "Dark Fantasy":
        brand, name = "Sunfeast", f"Dark Fantasy {name}"
    if brand == "Balaji":
        name = _without("Wafers", name)
    name = _BY_HAND.get(name, name)
    letters = sum(c.isalpha() for c in name)
    if len(name) > 45 or (letters < 3 and name not in {"50-50", "7Up", "G", "20-20 Nice"}):
        return None
    if name == "G" or name.lower().startswith("g "):
        name = f"Parle-{name}"
    if normalize_text(name) in _VAGUE or brand in {"HUL", "ITC", "Mars"}:
        return None  # still only the owner: nobody asks for "HUL"
    known_alone = {"Coca-Cola", *(own for names in _OWN_NAME.values() for own in names)}
    known_alone -= {"Bingo", "Kurkure", "Smoodh", "Kissan", "Dove", "Pears", "Pond's", "Vaseline"}
    if name == brand and brand not in known_alone:
        return None
    try:
        return Product(barcode=code, brand=brand, product=name, size=size.label(), source=SOURCE)
    except ValidationError:  # pragma: no cover - every field was checked above
        return None


def build(records: Iterable[dict]) -> list[Product]:
    """Clean records, most scanned first, one per barcode and per name and size."""
    products, codes, keys = [], set(), set()
    for record in sorted(records, key=lambda r: -(r.get("unique_scans_n") or 0)):
        item = clean_record(record)
        if item is None or item.barcode in codes or item.key in keys:
            continue
        codes.add(item.barcode)
        keys.add(item.key)
        products.append(item)
    return products


def fetch(folder: Path, pages: int = 15) -> None:
    """Download the most scanned products sold in India, one page every few seconds."""
    fields = "code,product_name,product_name_en,brands,quantity,unique_scans_n"
    common = {"page_size": 100, "fields": fields}
    food = {"q": 'countries:"en:india"', "sort_by": "-unique_scans_n"}
    beauty = {"countries_tags_en": "india", "sort_by": "unique_scans_n"}
    sources = [
        ("food", "https://search.openfoodfacts.org/search", food, "hits"),
        ("beauty", "https://world.openbeautyfacts.org/api/v2/search", beauty, "products"),
    ]
    folder.mkdir(parents=True, exist_ok=True)
    for name, url, query, key in sources:
        rows: list[dict] = []
        for page in range(1, pages + 1):
            full = f"{url}?{urllib.parse.urlencode({**common, **query, 'page': page})}"
            request = urllib.request.Request(full, headers={"User-Agent": "catalogue-import/1.0"})
            with urllib.request.urlopen(request, timeout=60) as response:
                found = json.load(response)[key]
            if not found:
                break
            rows.extend(found)
            time.sleep(6.5)
        with (folder / f"{name}.jsonl").open("w", encoding="utf-8") as handle:
            handle.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        print(f"{name}: {len(rows)} records")


def read(folder: Path) -> list[dict]:
    records = []
    for path in sorted(folder.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            brands = record.get("brands") or ""
            brands = ",".join(brands) if isinstance(brands, list) else brands
            record["brands"] = brands.replace("xx:", "")
            records.append(record)
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--fetch", action="store_true", help="download into the folder first")
    args = parser.parse_args()
    if args.fetch:
        fetch(args.folder)
    records = read(args.folder)
    products = sorted(build(records), key=lambda p: (p.brand.lower(), p.product, p.barcode))
    save_catalogue(products, STARTER_FILE)
    print(f"{len(records)} records read, {len(products)} products written to {STARTER_FILE}")


if __name__ == "__main__":
    main()
