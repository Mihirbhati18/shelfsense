"""The product list a new shop can start with, so names are suggested from day one.

Built by ``scripts/build_starter_catalogue.py`` from Open Food Facts and Open Beauty
Facts (ODbL), then read through by hand.
"""

from __future__ import annotations

from pathlib import Path

from .io import load_catalogue
from .models import Product

STARTER_FILE = Path(__file__).with_name("starter.csv")


def starter_products() -> list[Product]:
    return load_catalogue(STARTER_FILE).products
