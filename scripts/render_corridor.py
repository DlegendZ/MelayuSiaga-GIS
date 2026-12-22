"""Draw the corridor final-score map (F5) from corridor_results.gpkg. Run with QGIS Python."""

import argparse
import sys
from pathlib import Path

try:
    from ._common import CORRIDOR_OSM_PATTERN, DATA, KELURAHAN_LOCATOR_PATTERN, ROOT, newest
    from .select_corridor import ciliwung_lines
except ImportError:
    from _common import CORRIDOR_OSM_PATTERN, DATA, KELURAHAN_LOCATOR_PATTERN, ROOT, newest
    from select_corridor import ciliwung_lines

EDGE = {"HIGH": ("#b4231f", 1.6), "MEDIUM": ("#d97a00", 1.4), "VERIFY": ("#6b4fa0", 1.2)}


def rings(np, geometry):
    out = []
    for polygon in geometry:
        for ring in polygon:
            out.append(np.array(ring.GetPoints())[:, :2])
    return out


def render_locator(plt, np, ogr, osr, kelurahan_file, selection, osm, path):
    """Draw the corridor kelurahan within the 65 Jakarta Timur kelurahan (F1)."""
    import json

    chosen = {area["kelurahan"] for area in json.loads(selection.read_text("utf-8"))["kelurahan"]}
    dataset = ogr.Open(str(kelurahan_file))
    figure, axis = plt.subplots(figsize=(3.4, 3.6), dpi=250)
    for feature in dataset.GetLayer(0):
        geometry = ogr.ForceToMultiPolygon(feature.GetGeometryRef().Clone())
        inside = feature["wadmkd"] in chosen
        for ring in rings(np, geometry):
            axis.fill(
                ring[:, 0],
                ring[:, 1],
                facecolor="#e0533d" if inside else "#e9edf1",
                edgecolor="#ffffff" if inside else "#b8c2cc",
                linewidth=0.3,
            )
    for line in ciliwung_lines(ogr, osr, osm):
        points = np.array(line.GetPoints())[:, :2]
        axis.plot(points[:, 0], points[:, 1], color="#0b7fb3", linewidth=0.9)
    layer = dataset.GetLayer(0)
    x0, x1, y0, y1 = layer.GetExtent()
    axis.set_xlim(x0 - 300, x1 + 300)
    axis.set_ylim(y0 - 300, y1 + 300)
    axis.set_aspect("equal")
    axis.set_xticks([])
    axis.set_yticks([])
    axis.plot([x0, x0 + 2000], [y0 - 100, y0 - 100], color="black", linewidth=1.4)
    axis.text(x0 + 1000, y0 + 60, "2 km", ha="center", fontsize=5.4)
    axis.set_title("Red: 10 corridor kelurahan. Blue: Ciliwung (OSM).", fontsize=5.6)
    figure.tight_layout(pad=0.2)
    figure.savefig(path)
    print(f"Saved {path}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=DATA / "corridor/corridor_results.gpkg")
    parser.add_argument("--osm", type=Path, default=newest(CORRIDOR_OSM_PATTERN))
    parser.add_argument("--figure", type=Path, default=ROOT / "docs/figures/F5_corridor_score.png")
    parser.add_argument("--label-top", type=int, default=13)
    parser.add_argument(
        "--locator", type=Path, default=ROOT / "docs/figures/F1_corridor_locator.png"
    )
    parser.add_argument(
        "--kelurahan-file",
        type=Path,
        default=newest(KELURAHAN_LOCATOR_PATTERN),
    )
    parser.add_argument("--selection", type=Path, default=DATA / "interim/corridor_kelurahan.json")
    args = parser.parse_args(argv)

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.collections import PolyCollection
    from osgeo import ogr, osr

    ogr.UseExceptions()
    dataset = ogr.Open(str(args.results))
    layer = dataset.GetLayerByName("corridor_priority")
    units = []
    for feature in layer:
        geometry = ogr.ForceToMultiPolygon(feature.GetGeometryRef().Clone())
        units.append(
            {
                "rings": rings(np, geometry),
                "score": feature["final_score"] or 0.0,
                "cls": feature["priority_class"],
                "rank": feature["corridor_rank"],
                "label": f"{feature['kelurahan'].title()} {feature['rw_no']:02d}",
                "centre": geometry.PointOnSurface().GetPoints()[0][:2],
                "kelurahan": feature["kelurahan"],
            }
        )
    river = ciliwung_lines(ogr, osr, args.osm)
    every = np.concatenate([ring for unit in units for ring in unit["rings"]])
    (x0, y0), (x1, y1) = every.min(axis=0) - 300, every.max(axis=0) + 300

    height = 7.4
    width = max(3.2, height * (x1 - x0) / (y1 - y0) + 1.3)
    figure, axis = plt.subplots(figsize=(width, height), dpi=250)
    cmap = plt.get_cmap("YlOrRd")
    collection = PolyCollection(
        [ring for unit in units for ring in unit["rings"]],
        array=np.array([unit["score"] for unit in units for _ in unit["rings"]]),
        cmap=cmap,
        clim=(0, 1),
        edgecolors="#ffffff",
        linewidths=0.25,
    )
    axis.add_collection(collection)
    for line in river:
        points = np.array(line.GetPoints())[:, :2]
        axis.plot(points[:, 0], points[:, 1], color="#0b7fb3", linewidth=1.2, zorder=3)
    for unit in units:
        if unit["cls"] in EDGE:
            colour, width = EDGE[unit["cls"]]
            for ring in unit["rings"]:
                axis.plot(ring[:, 0], ring[:, 1], color=colour, linewidth=width, zorder=4)
    for unit in sorted(units, key=lambda u: u["rank"])[: args.label_top]:
        axis.annotate(
            str(unit["rank"]),
            unit["centre"],
            fontsize=5.2,
            fontweight="bold",
            ha="center",
            va="center",
            zorder=5,
            bbox={"boxstyle": "round,pad=0.1", "fc": "white", "ec": "none", "alpha": 0.8},
        )
    axis.set_xlim(x0, x1)
    axis.set_ylim(y0, y1)
    axis.set_aspect("equal")
    axis.set_xticks([])
    axis.set_yticks([])
    axis.plot([x0 + 150, x0 + 1150], [y0 + 150, y0 + 150], color="black", linewidth=1.6)
    axis.text(x0 + 650, y0 + 230, "1 km", ha="center", fontsize=5.6)
    axis.annotate(
        "N",
        (x1 - 200, y1 - 150),
        xytext=(x1 - 200, y1 - 600),
        ha="center",
        fontsize=7,
        arrowprops={"arrowstyle": "-|>", "color": "black"},
    )
    axis.text(
        x0 + 120,
        y1 - 150,
        "DKI RW boundaries. Ciliwung, flood-prone tags and\n"
        "embankments © OpenStreetMap contributors. FABDEM v1-2.",
        fontsize=4.4,
        va="top",
    )
    bar = figure.colorbar(collection, ax=axis, fraction=0.035, pad=0.02)
    bar.set_label("final_score (outline: red HIGH, orange MEDIUM)", fontsize=6)
    bar.ax.tick_params(labelsize=5.6)
    figure.tight_layout(pad=0.3)
    args.figure.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(args.figure)
    print(f"Saved {args.figure} with {len(units)} RW")
    render_locator(plt, np, ogr, osr, args.kelurahan_file, args.selection, args.osm, args.locator)
    return 0


if __name__ == "__main__":
    sys.exit(main())
