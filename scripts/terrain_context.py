"""Build the per-RW factor table: low ground, OSM flood-prone share and embankment share.

Run with QGIS Python (GDAL, NumPy and Matplotlib are bundled). The table feeds final_score in
the plugin. It never changes a priority class.
"""

import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

try:
    from ._common import CORRIDOR_OSM_PATTERN, DATA, newest
    from .select_corridor import ciliwung_lines
except ImportError:
    from _common import CORRIDOR_OSM_PATTERN, DATA, newest
    from select_corridor import ciliwung_lines

CRS_EPSG = 32748
TERRAIN_COLUMNS = (
    "rw_no",
    "priority_class",
    "cells",
    "elev_median_m",
    "hand_median_m",
    "hand_p10_m",
    "share_low",
    "dist_river_m",
    "flood_prone_share",
    "flood_prone_buildings",
    "frontage_m",
    "embankment_share",
)


def percentile(values, fraction):
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    low, high = int(position), min(int(position) + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def summarize(cells_by_rw, low_band_m, classes=None, distances=None, extras=None):
    """Return one row per RW from {rw_no: [(elevation_m, height_above_river_m), ...]}.

    extras maps rw_no to further columns, such as the OSM factor shares.
    """
    classes, distances, extras = classes or {}, distances or {}, extras or {}
    rows = []
    for rw_no in sorted(cells_by_rw):
        cells = cells_by_rw[rw_no]
        if not cells:
            raise ValueError(f"RW {rw_no} covers no DEM cell; use a smaller --cell")
        heights = [hand for _, hand in cells]
        rows.append(
            {
                "rw_no": rw_no,
                "priority_class": classes.get(rw_no, ""),
                "cells": len(cells),
                "elev_median_m": round(statistics.median(e for e, _ in cells), 1),
                "hand_median_m": round(statistics.median(heights), 1),
                "hand_p10_m": round(percentile(heights, 0.10), 1),
                "share_low": round(sum(h <= low_band_m for h in heights) / len(heights), 2),
                "dist_river_m": None if rw_no not in distances else round(distances[rw_no]),
                **extras.get(rw_no, {}),
            }
        )
    return rows


def _transform_to_utm(osr):
    source, target = osr.SpatialReference(), osr.SpatialReference()
    source.ImportFromEPSG(4326)
    target.ImportFromEPSG(CRS_EPSG)
    for ref in (source, target):
        ref.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return osr.CoordinateTransformation(source, target)


def _read_layer(ogr, path, layer=None):
    dataset = ogr.Open(str(path))
    if dataset is None:
        raise FileNotFoundError(path)
    source = dataset.GetLayerByName(layer) if layer else dataset.GetLayer(0)
    return dataset, source


def _ring_polygon(ogr, osr, members, transform):
    edges = ogr.Geometry(ogr.wkbMultiLineString)
    for member in members:
        if member.get("type") != "way" or member.get("role", "outer") != "outer":
            continue
        line = ogr.Geometry(ogr.wkbLineString)
        for point in member.get("geometry") or []:
            line.AddPoint_2D(point["lon"], point["lat"])
        if line.GetPointCount() > 1:
            edges.AddGeometry(line)
    if edges.GetGeometryCount() == 0:
        return None
    polygon = ogr.BuildPolygonFromEdges(edges, 0, 1, 0)
    if polygon is None or polygon.IsEmpty():
        return None
    polygon.Transform(transform)
    return polygon.MakeValid() if not polygon.IsValid() else polygon


def osm_flood_layers(ogr, osr, snapshot, river, embankment_reach=50.0):
    """Return flood-prone RT/RW polygons, flood-prone building points and Ciliwung embankments."""
    transform = _transform_to_utm(osr)
    areas, buildings = ogr.Geometry(ogr.wkbMultiPolygon), ogr.Geometry(ogr.wkbMultiPoint)
    embankments = ogr.Geometry(ogr.wkbMultiLineString)
    skipped = 0
    for element in json.loads(Path(snapshot).read_text(encoding="utf-8"))["elements"]:
        tags = element.get("tags", {})
        if tags.get("flood_prone") == "yes" and element["type"] == "relation":
            if tags.get("boundary") == "administrative":
                polygon = _ring_polygon(ogr, osr, element.get("members", []), transform)
                if polygon is None:
                    skipped += 1
                    continue
                parts = [polygon] if polygon.GetGeometryType() == ogr.wkbPolygon else polygon
                for part in parts:
                    if part.GetGeometryType() == ogr.wkbPolygon:
                        areas.AddGeometry(part)
        elif tags.get("flood_prone") == "yes" and "building" in tags and "geometry" in element:
            points = element["geometry"]
            point = ogr.Geometry(ogr.wkbPoint)
            point.AddPoint_2D(
                sum(p["lon"] for p in points) / len(points),
                sum(p["lat"] for p in points) / len(points),
            )
            point.Transform(transform)
            buildings.AddGeometry(point)
        elif tags.get("man_made") == "embankment" and "geometry" in element:
            line = ogr.Geometry(ogr.wkbLineString)
            for point in element["geometry"]:
                line.AddPoint_2D(point["lon"], point["lat"])
            line.Transform(transform)
            if line.Distance(river) <= embankment_reach:
                embankments.AddGeometry(line)
    return areas.UnionCascaded(), buildings, embankments, skipped


def rw_osm_factors(geometry, river, areas, buildings, embankments, frontage_reach=60.0):
    """Return the OSM factor columns for one RW polygon (all lengths and areas in metres)."""
    covered = geometry.Intersection(areas).GetArea() if not areas.IsEmpty() else 0.0
    frontage = geometry.Buffer(frontage_reach).Intersection(river)
    frontage_m = frontage.Length()
    protected = (
        frontage.Intersection(embankments.Buffer(40)).Length()
        if frontage_m >= 20 and not embankments.IsEmpty()
        else 0.0
    )
    return {
        "flood_prone_share": round(min(covered / geometry.GetArea(), 1.0), 2),
        "flood_prone_buildings": sum(geometry.Contains(point) for point in buildings),
        "frontage_m": round(frontage_m),
        "embankment_share": round(protected / frontage_m, 2) if frontage_m >= 20 else 0.0,
    }


def _river_samples(np, union, spacing):
    points = []
    for part in union:
        length = part.Length()
        for distance in np.arange(0, length + spacing, spacing):
            point = part.Value(min(distance, length))
            points.append((point.GetX(), point.GetY()))
    return np.array(points)


def _grid_coords(np, transform, shape):
    rows, cols = np.indices(shape)
    x = transform[0] + (cols + 0.5) * transform[1]
    y = transform[3] + (rows + 0.5) * transform[5]
    return x, y


def _height_above_river(np, elevation, transform, samples, radius):
    x, y = _grid_coords(np, transform, elevation.shape)
    cell = transform[1]
    window = max(1, int(round(radius / cell)))
    river_z = []
    for sx, sy in samples:
        col = int((sx - transform[0]) / cell)
        row = int((sy - transform[3]) / transform[5])
        patch = elevation[
            max(0, row - window) : row + window + 1, max(0, col - window) : col + window + 1
        ]
        patch = patch[np.isfinite(patch)]
        river_z.append(patch.min() if patch.size else np.nan)
    river_z = np.array(river_z)
    keep = np.isfinite(river_z)
    samples, river_z = samples[keep], river_z[keep]
    flat_x, flat_y = x.ravel(), y.ravel()
    nearest = np.empty(flat_x.size, dtype=np.int64)
    for start in range(0, flat_x.size, 20000):
        stop = start + 20000
        dx = flat_x[start:stop, None] - samples[None, :, 0]
        dy = flat_y[start:stop, None] - samples[None, :, 1]
        nearest[start:stop] = np.argmin(dx * dx + dy * dy, axis=1)
    return elevation - river_z[nearest].reshape(elevation.shape), samples, river_z


def _priority_classes(ogr, results):
    if results is None:
        return {}
    dataset, layer = _read_layer(ogr, results, "rw_priority")
    classes = {int(f["rw_no"]): f["priority_class"] for f in layer}
    del dataset
    return classes


def _render(plt, np, path, hand, transform, rw_shapes, labels, river, rows, kelurahan, credit):
    extent = (
        transform[0],
        transform[0] + transform[1] * hand.shape[1],
        transform[3] + transform[5] * hand.shape[0],
        transform[3],
    )
    outline = np.concatenate(kelurahan)
    (x_min, y_min), (x_max, y_max) = outline.min(axis=0) - 150, outline.max(axis=0) + 150
    by_rw = {row["rw_no"]: row for row in rows}
    edge = {"HIGH": ("#b4231f", 2.0), "MEDIUM": ("#d97a00", 2.0)}
    figure, axis = plt.subplots(figsize=(4.4, 4.6), dpi=250)
    image = axis.imshow(
        np.clip(hand, 0, 6), extent=extent, cmap="Blues_r", vmin=0, vmax=6, origin="upper"
    )
    for line in river:
        axis.plot(line[:, 0], line[:, 1], color="#19d3ff", linewidth=1.5)
    ordered = sorted(rw_shapes, key=lambda rw: by_rw[rw]["priority_class"] in edge)
    for rw_no in ordered:
        colour, width = edge.get(by_rw[rw_no]["priority_class"], ("#2f3a44", 0.7))
        for ring in rw_shapes[rw_no]:
            axis.plot(ring[:, 0], ring[:, 1], color=colour, linewidth=width)
        axis.annotate(
            f"{rw_no:02d}: {by_rw[rw_no]['hand_median_m']:.1f} m",
            labels[rw_no],
            ha="center",
            va="center",
            fontsize=5.6,
            color="#111111",
            bbox={"boxstyle": "round,pad=0.12", "fc": "white", "ec": "none", "alpha": 0.8},
        )
    axis.set_xlim(x_min, x_max)
    axis.set_ylim(y_min, y_max)
    axis.set_xticks([])
    axis.set_yticks([])
    axis.set_aspect("equal")
    axis.plot([x_min + 40, x_min + 540], [y_min + 40, y_min + 40], color="black", linewidth=1.6)
    axis.text(x_min + 290, y_min + 60, "500 m", ha="center", fontsize=5.6)
    axis.annotate(
        "N",
        (x_max - 60, y_max - 40),
        xytext=(x_max - 60, y_max - 170),
        ha="center",
        fontsize=7,
        arrowprops={"arrowstyle": "-|>", "color": "black"},
    )
    axis.text(x_min + 30, y_max - 50, credit, ha="left", fontsize=4.6, color="#111111")
    bar = figure.colorbar(image, ax=axis, fraction=0.04, pad=0.02, extend="max")
    bar.set_label("Height above nearest Ciliwung point (m)", fontsize=6.2)
    bar.ax.tick_params(labelsize=5.6)
    figure.tight_layout(pad=0.3)
    figure.savefig(path)
    plt.close(figure)


def _rings(np, geometry):
    rings = []
    polygons = [geometry] if geometry.GetGeometryName() == "POLYGON" else list(geometry)
    for polygon in polygons:
        for ring in polygon:
            rings.append(np.array(ring.GetPoints())[:, :2])
    return rings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=DATA / "processed/inputs.gpkg")
    parser.add_argument("--results", type=Path, help="Result GeoPackage with rw_priority")
    parser.add_argument("--dem", type=Path, required=True)
    parser.add_argument("--credit", default="FABDEM v1-2. Ciliwung © OpenStreetMap contributors")
    parser.add_argument(
        "--osm",
        type=Path,
        default=newest(CORRIDOR_OSM_PATTERN),
        help="Overpass snapshot with the Ciliwung, embankments and flood_prone=yes features",
    )
    parser.add_argument("--output", type=Path, default=DATA / "processed/terrain_by_rw.csv")
    parser.add_argument("--figure", type=Path)
    parser.add_argument("--cell", type=float, default=10.0)
    parser.add_argument("--buffer", type=float, default=400.0)
    parser.add_argument("--river-radius", type=float, default=30.0)
    parser.add_argument("--low-band-m", type=float, default=3.0)
    args = parser.parse_args(argv)

    import numpy as np
    from osgeo import gdal, ogr, osr

    gdal.UseExceptions()
    ogr.UseExceptions()
    inputs, rw_layer = _read_layer(ogr, args.inputs, "rw")
    _, kel_layer = _read_layer(ogr, args.inputs, "kelurahan_boundary")
    min_x, max_x, min_y, max_y = kel_layer.GetExtent()
    bounds = (
        min_x - args.buffer,
        min_y - args.buffer,
        max_x + args.buffer,
        max_y + args.buffer,
    )
    warped = gdal.Warp(
        "",
        str(args.dem),
        format="MEM",
        dstSRS=f"EPSG:{CRS_EPSG}",
        outputBounds=bounds,
        xRes=args.cell,
        yRes=args.cell,
        resampleAlg="bilinear",
        dstNodata=float("nan"),
        outputType=gdal.GDT_Float32,
    )
    elevation = warped.GetRasterBand(1).ReadAsArray().astype("float64")
    transform = warped.GetGeoTransform()
    if not np.isfinite(elevation).any():
        raise ValueError("DEM has no valid cells inside the study extent")

    river = ciliwung_lines(ogr, osr, args.osm)
    areas, buildings, embankments, skipped = osm_flood_layers(ogr, osr, args.osm, river)
    samples = _river_samples(np, river, args.cell)
    hand, samples, river_z = _height_above_river(
        np, elevation, transform, samples, args.river_radius
    )

    cells_by_rw, distances, rw_shapes, labels, extras = {}, {}, {}, {}, {}
    memory = gdal.GetDriverByName("MEM")
    for feature in rw_layer:
        rw_no = int(str(feature["wadmrw"]).lstrip("0") or 0)
        geometry = feature.GetGeometryRef()
        mask_ds = memory.Create("", elevation.shape[1], elevation.shape[0], 1, gdal.GDT_Byte)
        mask_ds.SetGeoTransform(transform)
        mask_ds.SetProjection(warped.GetProjection())
        single = ogr.GetDriverByName("MEM").CreateDataSource("")
        layer = single.CreateLayer("rw", rw_layer.GetSpatialRef(), ogr.wkbMultiPolygon)
        clone = ogr.Feature(layer.GetLayerDefn())
        clone.SetGeometry(geometry.Clone())
        layer.CreateFeature(clone)
        gdal.RasterizeLayer(mask_ds, [1], layer, burn_values=[1])
        mask = (mask_ds.GetRasterBand(1).ReadAsArray() == 1) & np.isfinite(elevation)
        cells_by_rw[rw_no] = list(zip(elevation[mask].tolist(), hand[mask].tolist(), strict=True))
        distances[rw_no] = geometry.Distance(river)
        rw_shapes[rw_no] = _rings(np, geometry)
        labels[rw_no] = geometry.PointOnSurface().GetPoints()[0][:2]
        extras[rw_no] = rw_osm_factors(geometry, river, areas, buildings, embankments)

    rows = summarize(
        cells_by_rw, args.low_band_m, _priority_classes(ogr, args.results), distances, extras
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=TERRAIN_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    meta = {
        "dem": str(args.dem),
        "osm": str(args.osm),
        "flood_prone_relations_skipped": skipped,
        "embankment_length_m": round(embankments.Length()),
        "cell_m": args.cell,
        "buffer_m": args.buffer,
        "river_radius_m": args.river_radius,
        "low_band_m": args.low_band_m,
        "river_samples": int(len(samples)),
        "river_surface_m": [round(float(river_z.min()), 2), round(float(river_z.max()), 2)],
        "method": "height above nearest river sample; river surface = DEM minimum within "
        "river_radius of each centerline sample",
    }
    args.output.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2), "utf-8")
    if args.figure:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        kelurahan = []
        for feature in kel_layer:
            kelurahan.extend(_rings(np, feature.GetGeometryRef()))
        river_lines = [np.array(part.GetPoints())[:, :2] for part in river]
        _render(
            plt,
            np,
            args.figure,
            hand,
            transform,
            rw_shapes,
            labels,
            river_lines,
            rows,
            kelurahan,
            args.credit,
        )
    del inputs
    for row in rows:
        print(json.dumps(row))
    print(f"Saved {args.output}" + (f" and {args.figure}" if args.figure else ""))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(f"terrain_context: {error}")
