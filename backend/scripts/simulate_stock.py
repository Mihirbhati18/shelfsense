"""Compare ways of running a shop on simulated demand (not real shop data).

python scripts/simulate_stock.py --products 30 --days 120 --seeds 5
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from shelfsense.stock.simulate import make_products, simulate  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--products", type=int, default=30)
    parser.add_argument("--days", type=int, default=120)
    parser.add_argument("--seeds", type=int, default=5)
    args = parser.parse_args()
    print(f"{args.seeds} seeds x {args.products} products x {args.days} days (simulated)")
    print("| Strategy | Stockout days | Lost sales | Stock held (days of demand) |")
    print("| --- | --- | --- | --- |")
    for strategy in ("shelfsense", "when_empty", "fixed_weekly"):
        runs = [
            simulate(
                strategy, make_products(args.products, np.random.default_rng(s)), args.days, 100 + s
            )
            for s in range(args.seeds)
        ]
        stockout = np.mean([r.stockout_rate for r in runs])
        lost = np.mean([r.lost_share for r in runs])
        held = np.mean([r.mean_inventory_days for r in runs])
        print(f"| {strategy} | {stockout:.1%} | {lost:.1%} | {held:.1f} |")
        if strategy == "shelfsense":
            mae = np.mean([np.mean(r.estimate_errors) for r in runs])
            cover = np.mean([r.in_range / r.estimates for r in runs])
            note = f"estimate error {mae:.1f} units (mean absolute), range covers {cover:.0%}"
    print(note)


if __name__ == "__main__":
    main()
