"""Test how the corridor RW order depends on the final_score weights, and what embankments show.

Reads the merged corridor table and each kelurahan's factor table. Runs with plain Python.
"""

import argparse
import csv
import sys
from pathlib import Path

try:
    from ._common import DATA
except ImportError:
    from _common import DATA

DEFAULT = (0.2, 0.2, 0.0)


def score(unit, w_flood, w_terrain, reduction):
    terrain = unit["low"] * (1 - reduction * unit["bank"])
    return (1 - w_flood - w_terrain) * unit["H"] + w_flood * unit["F"] + w_terrain * terrain


def ranking(units, weights):
    return sorted(units, key=lambda key: (-score(units[key], *weights), key))


def spearman(order_a, order_b):
    position = {key: index for index, key in enumerate(order_b)}
    n = len(order_a)
    squared = sum((index - position[key]) ** 2 for index, key in enumerate(order_a))
    return 1 - 6 * squared / (n * (n * n - 1)) if n > 1 else 1.0


def sweep(units, step=0.05, min_record_weight=0.4, top=10, base_weights=DEFAULT):
    """Yield (w_flood, w_terrain, reduction, spearman, top_overlap) against the base order."""
    base = ranking(units, base_weights)
    steps = round(1 / step)
    for i in range(steps + 1):
        for j in range(steps + 1 - i):
            w_flood, w_terrain = i * step, j * step
            if 1 - w_flood - w_terrain < min_record_weight - 1e-9:
                continue
            for reduction in (0.0, 0.5, 1.0):
                order = ranking(units, (w_flood, w_terrain, reduction))
                overlap = len(set(order[:top]) & set(base[:top]))
                yield w_flood, w_terrain, reduction, spearman(order, base), overlap


def load(corridor_csv, corridor_root):
    with corridor_csv.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    factors = {}
    for kelurahan in {row["kelurahan"] for row in rows}:
        path = corridor_root / "_".join(kelurahan.lower().split()) / "processed/factors.csv"
        with path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                factors[(kelurahan, int(row["rw_no"]))] = row
    units = {}
    for row in rows:
        key = (row["kelurahan"], int(row["rw_no"]))
        factor = factors[key]
        units[key] = {
            "H": float(row["historical_score"]),
            "F": float(factor["flood_prone_share"]),
            "low": float(factor["share_low"]),
            "bank": float(factor["embankment_share"]),
            "frontage": float(factor["frontage_m"]),
            "recorded": int(row["n_records"] or 0) > 0,
        }
    return units


def recorded_share(units, label, test):
    group = [unit for unit in units if test(unit)]
    recorded = sum(unit["recorded"] for unit in group)
    return f"{label}: {recorded} of {len(group)} have PPID records"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corridor", type=Path, default=DATA / "corridor/corridor_results.csv")
    parser.add_argument("--root", type=Path, default=DATA / "corridor")
    args = parser.parse_args(argv)
    units = load(args.corridor, args.root)
    results = list(sweep(units))
    worst = min(results, key=lambda r: r[3])
    stable = sum(r[4] >= 8 for r in results)
    print(f"{len(units)} RW; {len(results)} weight settings with record weight >= 0.4")
    print(
        f"Spearman vs default: min {worst[3]:.3f} at w_flood={worst[0]:.2f}, "
        f"w_terrain={worst[1]:.2f}, reduction={worst[2]}"
    )
    print(f"Top 10 keeps >= 8 of the default top 10 in {stable} of {len(results)} settings")
    fronting = [unit for unit in units.values() if unit["frontage"] >= 20]
    print(
        recorded_share(fronting, "River-fronting RW, embankment >= 0.5", lambda u: u["bank"] >= 0.5)
    )
    print(
        recorded_share(fronting, "River-fronting RW, embankment < 0.5", lambda u: u["bank"] < 0.5)
    )
    everyone = list(units.values())
    print(recorded_share(everyone, "RW with flood-prone share >= 0.5", lambda u: u["F"] >= 0.5))
    print(recorded_share(everyone, "RW with flood-prone share < 0.5", lambda u: u["F"] < 0.5))
    return 0


if __name__ == "__main__":
    sys.exit(main())
