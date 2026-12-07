"""Show how the final RW order changes as TERRAIN_WEIGHT moves from 0 to 1."""

import argparse
import csv
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def orders_by_weight(historical, terrain, steps=100):
    """Return [(first_weight, order)] for each weight band where the RW order is constant."""
    bands, previous = [], None
    for step in range(steps + 1):
        weight = step / steps
        order = tuple(
            sorted(
                historical,
                key=lambda rw: (-((1 - weight) * historical[rw] + weight * terrain[rw]), rw),
            )
        )
        if order != previous:
            bands.append((weight, order))
            previous = order
    return bands


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=ROOT / "data/processed/results.gpkg")
    parser.add_argument("--terrain", type=Path, default=ROOT / "data/processed/terrain_by_rw.csv")
    args = parser.parse_args(argv)
    with sqlite3.connect(args.results) as connection:
        historical = dict(
            connection.execute("select rw_no, historical_score from rw_priority").fetchall()
        )
    with args.terrain.open(newline="", encoding="utf-8") as handle:
        terrain = {int(row["rw_no"]): float(row["share_low"]) for row in csv.DictReader(handle)}
    for weight, order in orders_by_weight(historical, terrain):
        print(f"TERRAIN_WEIGHT >= {weight:.2f}: " + " > ".join(f"RW {rw:02d}" for rw in order))
    return 0


if __name__ == "__main__":
    sys.exit(main())
