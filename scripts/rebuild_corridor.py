"""Rebuild the Ciliwung corridor ranking from the raw downloads alone. Run with QGIS Python.

Copies only the raw snapshots (DKI boundaries, Overpass responses, FABDEM tile and the
checked PPID event table) into a fresh folder, regenerates every derived file from them
without network access, and compares the new ranking with the existing one.
"""

import argparse
import csv
import os
import shutil
import subprocess
import sys
from pathlib import Path

try:
    from ._common import DATA, ROOT
except ImportError:
    from _common import DATA, ROOT

RAW_FILES = (
    "raw/admin/jakarta_timur_kelurahan_*",
    "raw/dem/*",
    "raw/osm/corridor_flood_*",
    "corridor/ppid/events_ppid_2025_corridor.csv",
)
KELURAHAN_RAW_FILES = ("raw/admin/rw_*", "raw/admin/kelurahan_*", "raw/osm/osm_*")
COMPARED = ("priority_class", "n_episodes", "final_score", "corridor_rank")


def copy_raw(source, output):
    """Copy the raw snapshots and nothing derived; return the number of files."""
    patterns = [*RAW_FILES]
    for folder in sorted((source / "corridor").glob("*/")):
        if (folder / "raw").is_dir():
            patterns += [f"corridor/{folder.name}/{p}" for p in KELURAHAN_RAW_FILES]
    copied = 0
    for pattern in patterns:
        matches = sorted(source.glob(pattern))
        if not matches:
            raise RuntimeError(f"No raw file matches {source / pattern}")
        for path in matches:
            target = output / path.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            copied += 1
    return copied


def step(title, script, *arguments, data):
    print(f"\n== {title}", flush=True)
    command = [sys.executable, str(ROOT / "scripts" / script), *map(str, arguments)]
    result = subprocess.run(command, env={**os.environ, "KMFLOOD_DATA": str(data)})
    if result.returncode:
        sys.exit(f"rebuild_corridor: {script} failed with exit code {result.returncode}")


def compare(old_csv, new_csv):
    """Return the rows whose class, episodes, score or rank differ between two rankings."""

    def rows(path):
        with path.open(newline="", encoding="utf-8") as handle:
            return {(r["kelurahan"], r["rw_no"]): r for r in csv.DictReader(handle)}

    old, new = rows(old_csv), rows(new_csv)
    differences = [f"{key} only in one ranking" for key in sorted(old.keys() ^ new.keys())]
    for key in sorted(old.keys() & new.keys()):
        changed = [c for c in COMPARED if old[key][c] != new[key][c]]
        if changed:
            differences.append(
                f"{key}: " + ", ".join(f"{c} {old[key][c]} -> {new[key][c]}" for c in changed)
            )
    return len(new), differences


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DATA, help="Folder holding the raw data")
    parser.add_argument("--output", type=Path, default=ROOT / "data/rebuild")
    parser.add_argument("--overwrite", action="store_true", help="Delete --output first")
    parser.add_argument(
        "--compare",
        nargs=2,
        type=Path,
        metavar=("OLD_CSV", "NEW_CSV"),
        help="Only compare two corridor_results.csv files, without rebuilding",
    )
    args = parser.parse_args(argv)
    if args.compare:
        return report(*args.compare)
    source, output = args.source.resolve(), args.output.resolve()
    inside = (source / "raw", source / "corridor")
    if (
        output == source
        or output in source.parents
        or any(p == output or p in output.parents for p in inside)
    ):
        parser.error("--output must not contain or sit inside the source data folders")
    if output.exists():
        if not args.overwrite:
            parser.error(f"{output} exists. Pass --overwrite to delete and rebuild it.")
        shutil.rmtree(output)

    print(f"== 1. Copy raw downloads into {output}")
    print(f"copied {copy_raw(source, output)} raw files")
    step("2. Select kelurahan along the Ciliwung", "select_corridor.py", data=output)
    print("\n== 3. Convert each Overpass snapshot into roads, buildings and candidates")
    for folder in sorted((output / "corridor").iterdir()):
        snapshots = sorted((folder / "raw/osm").glob("osm_*[0-9].json"))
        if snapshots:
            step(folder.name, "fetch_osm.py", "--from-snapshot", snapshots[-1], data=folder)
    for number, (name, title) in enumerate(
        (
            ("inputs", "Build inputs.gpkg per kelurahan (RW, boundary, roads, safe points)"),
            ("events", "Split the PPID 2025 events and source registry per kelurahan"),
            ("factors", "Compute terrain, flood-prone and embankment factors per RW"),
            ("pipeline", "Run the QGIS Processing pipeline per kelurahan"),
            ("merge", "Merge into one styled corridor ranking"),
        ),
        start=4,
    ):
        step(f"{number}. {title}", "run_corridor.py", name, data=output)
    figures = output / "figures"
    step(
        "9. Render the corridor map and locator",
        "render_corridor.py",
        "--figure",
        figures / "F5_corridor_score.png",
        "--locator",
        figures / "F1_corridor_locator.png",
        data=output,
    )

    results = output / "corridor/corridor_results.gpkg"
    print(f"\n== Result: {results}")
    reference = source / "corridor/corridor_results.csv"
    return report(reference, results.with_suffix(".csv")) if reference.exists() else 0


def report(reference, new_csv):
    """Print how new_csv differs from reference; return 1 if any RW differs."""
    count, differences = compare(reference, new_csv)
    if differences:
        print(f"{len(differences)} RW differ from {reference}:")
        print("\n".join(differences))
        return 1
    print(f"All {count} RW match {reference} (class, episodes, final_score, rank)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
