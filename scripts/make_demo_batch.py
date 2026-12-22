"""Write a QGIS Batch Process file that runs the pipeline for every corridor kelurahan.

Open it in QGIS: Plugins -> KM Flood Priority -> Run full pipeline... -> Run as Batch
Process... -> Open. Each row uses the files that run_corridor.py prepared for one
kelurahan, writes data/demo/<kelurahan>.gpkg and adds that kelurahan to one shared
corridor map, data/demo/corridor_map.gpkg, with the Kali Ciliwung on top and the OpenStreetMap
world map underneath. QGIS shows that map in the final_score colour scale and refreshes it
after each row.
The script exports the river from the OSM corridor snapshot to data/demo/ciliwung.gpkg.
It also writes corridor_merge.batch, one Merge row that ranks the ten results with the
river, for Merge kelurahan results into one corridor ranking -> Run as Batch Process.
Run it with QGIS Python, which has GDAL.
"""

import argparse
import json
import sys
from pathlib import Path

try:
    from ._common import CORRIDOR_OSM_PATTERN, DATA, newest
    from .run_corridor import corridor, slug
    from .run_pipeline_cli import build_parser, pipeline_parameters
    from .select_corridor import CRS_EPSG, ciliwung_lines
except ImportError:
    from _common import CORRIDOR_OSM_PATTERN, DATA, newest
    from run_corridor import corridor, slug
    from run_pipeline_cli import build_parser, pipeline_parameters
    from select_corridor import CRS_EPSG, ciliwung_lines

BATCH_FORMAT = "batch_3.40"  # processing/gui/BatchPanel.py CURRENT_FORMAT in QGIS 3.40+
CORRIDOR_MAP = "corridor_map.gpkg"


def batch_rows(areas, corridor_root, output_dir, river=None):
    """Return one Batch Process row per kelurahan; raise if a prepared file is missing.

    Every row adds its kelurahan to output_dir/corridor_map.gpkg and, given a river, draws it.
    """
    rows = []
    for area in areas:
        folder = corridor_root / slug(area["kelurahan"])
        files = {
            "--inputs": folder / "processed/inputs.gpkg",
            "--events": folder / "processed/events_all.csv",
            "--sources": folder / "clean/sources.csv",
            "--factors": folder / "processed/factors.csv",
        }
        missing = [str(path) for path in files.values() if not path.is_file()]
        if missing:
            raise FileNotFoundError(
                f"{area['kelurahan']}: run run_corridor.py first; missing {', '.join(missing)}"
            )
        arguments = [str(item) for pair in files.items() for item in pair]
        output = output_dir / f"{slug(area['kelurahan'])}.gpkg"
        args = build_parser().parse_args(
            [
                *arguments,
                "--kelurahan",
                area["kelurahan"],
                "--kecamatan",
                area["kecamatan"],
                "--output",
                str(output),
                "--overwrite",
            ]
        )
        parameters = pipeline_parameters(args)
        row_parameters = {k: v for k, v in parameters.items() if k != "OUTPUT_GPKG"}
        if river is not None:
            row_parameters["RIVER"] = str(river)
        row_parameters["BASEMAP"] = True
        rows.append(
            {
                "PARAMETERS": row_parameters,
                "OUTPUTS": {
                    "OUTPUT_GPKG": parameters["OUTPUT_GPKG"],
                    "CORRIDOR_GPKG": str(output_dir / CORRIDOR_MAP),
                },
            }
        )
    return rows


def merge_row(pipeline_rows, river, output_dir):
    """Return the one Merge batch row: every pipeline result, the river and both outputs.

    The river output gets its own name so the run never overwrites its own input.
    """
    return {
        "PARAMETERS": {
            "RESULTS": [row["OUTPUTS"]["OUTPUT_GPKG"] for row in pipeline_rows],
            "RIVER": str(river),
        },
        "OUTPUTS": {
            "OUTPUT": str(output_dir / "corridor_priority.gpkg"),
            "OUTPUT_RIVER": str(output_dir / "kali_ciliwung.gpkg"),
        },
    }


def write_batch(path, rows):
    path.write_text(
        json.dumps({"format": BATCH_FORMAT, "rows": rows}, indent=2) + "\n", encoding="utf-8"
    )


def write_river(snapshot, path):
    """Save the Ciliwung waterway=river ways of an Overpass snapshot as a GeoPackage line layer."""
    from osgeo import ogr, osr

    ogr.UseExceptions()
    lines = ciliwung_lines(ogr, osr, snapshot)
    if path.exists():
        path.unlink()
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(CRS_EPSG)
    dataset = ogr.GetDriverByName("GPKG").CreateDataSource(str(path))
    layer = dataset.CreateLayer("ciliwung", srs, ogr.wkbMultiLineString)
    layer.CreateField(ogr.FieldDefn("name", ogr.OFTString))
    feature = ogr.Feature(layer.GetLayerDefn())
    feature.SetField("name", "Kali Ciliwung")
    feature.SetGeometry(lines)
    layer.CreateFeature(feature)
    dataset = None
    return lines.GetGeometryCount()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corridor", type=Path, default=DATA / "interim/corridor_kelurahan.json")
    parser.add_argument("--corridor-root", type=Path, default=DATA / "corridor")
    parser.add_argument("--output-dir", type=Path, default=DATA / "demo")
    parser.add_argument("--osm", type=Path, default=newest(CORRIDOR_OSM_PATTERN))
    args = parser.parse_args(argv)
    output_dir = args.output_dir.resolve()
    river = output_dir / "ciliwung.gpkg"
    rows = batch_rows(corridor(args.corridor), args.corridor_root.resolve(), output_dir, river)
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"Wrote {write_river(args.osm, river)} Ciliwung river ways to {river}")
    batch = output_dir / "corridor_pipeline.batch"
    write_batch(batch, rows)
    print(f"Wrote {len(rows)} rows to {batch}")
    print(f"Each row writes its own GeoPackage into {output_dir} and adds to {CORRIDOR_MAP}")
    merge = output_dir / "corridor_merge.batch"
    write_batch(merge, [merge_row(rows, river, output_dir)])
    print(f"Wrote the merge row to {merge}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (FileNotFoundError, ValueError) as error:
        sys.exit(f"make_demo_batch: {error}")
