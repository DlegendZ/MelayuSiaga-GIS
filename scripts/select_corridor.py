"""List the Jakarta Timur kelurahan that lie along the Ciliwung. Run with QGIS Python."""

import argparse
import json
import sys
from pathlib import Path

try:
    from ._common import CORRIDOR_OSM_PATTERN, DATA, KELURAHAN_LOCATOR_PATTERN, newest, write_json
except ImportError:
    from _common import CORRIDOR_OSM_PATTERN, DATA, KELURAHAN_LOCATOR_PATTERN, newest, write_json

CRS_EPSG = 32748


def ciliwung_lines(ogr, osr, snapshot):
    """Return the Ciliwung waterway=river ways from an Overpass snapshot as one metric geometry."""
    source, target = osr.SpatialReference(), osr.SpatialReference()
    source.ImportFromEPSG(4326)
    target.ImportFromEPSG(CRS_EPSG)
    for ref in (source, target):
        ref.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    transform = osr.CoordinateTransformation(source, target)
    lines = ogr.Geometry(ogr.wkbMultiLineString)
    for element in json.loads(Path(snapshot).read_text(encoding="utf-8"))["elements"]:
        tags = element.get("tags", {})
        if tags.get("waterway") != "river" or "liwung" not in tags.get("name", "").lower():
            continue
        line = ogr.Geometry(ogr.wkbLineString)
        for point in element["geometry"]:
            line.AddPoint_2D(point["lon"], point["lat"])
        line.Transform(transform)
        lines.AddGeometry(line)
    if lines.GetGeometryCount() == 0:
        raise ValueError(f"{snapshot}: no Ciliwung waterway=river ways")
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--kelurahan-file",
        type=Path,
        default=newest(KELURAHAN_LOCATOR_PATTERN),
    )
    parser.add_argument("--osm", type=Path, default=newest(CORRIDOR_OSM_PATTERN))
    parser.add_argument("--distance", type=float, default=50.0)
    parser.add_argument("--min-frontage", type=float, default=500.0)
    parser.add_argument("--output", type=Path, default=DATA / "interim/corridor_kelurahan.json")
    args = parser.parse_args(argv)

    from osgeo import ogr, osr

    ogr.UseExceptions()
    river = ciliwung_lines(ogr, osr, args.osm)
    dataset = ogr.Open(str(args.kelurahan_file))
    selected = []
    for feature in dataset.GetLayer(0):
        polygon = feature.GetGeometryRef()
        distance = polygon.Distance(river)
        frontage = polygon.Buffer(args.distance).Intersection(river).Length()
        if distance <= args.distance and frontage >= args.min_frontage:
            selected.append(
                {
                    "kelurahan": feature["wadmkd"],
                    "kecamatan": feature["wadmkc"],
                    "distance_m": round(distance, 1),
                    "river_length_m": round(frontage),
                    "area_ha": round(polygon.GetArea() / 1e4, 2),
                }
            )
    selected.sort(key=lambda row: (row["kecamatan"], row["kelurahan"]))
    write_json(
        args.output,
        {
            "rule": (
                f"Jakarta Timur kelurahan within {args.distance} m of the OSM Ciliwung "
                f"along at least {args.min_frontage} m of river"
            ),
            "kelurahan_file": str(args.kelurahan_file),
            "osm": str(args.osm),
            "kelurahan": selected,
        },
    )
    for row in selected:
        print(json.dumps(row))
    print(f"{len(selected)} kelurahan; saved {args.output}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(f"select_corridor: {error}")
