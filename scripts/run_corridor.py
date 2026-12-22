"""Run the single-kelurahan scripts for every Ciliwung corridor kelurahan. Run with QGIS Python.

Each kelurahan gets its own data tree under data/corridor/<slug> (KMFLOOD_DATA), so snapshots
from the same day never collide. Every step skips work whose output already exists.
"""

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path

try:
    from ._common import CORRIDOR_OSM_PATTERN, DATA, FABDEM_TILE, ROOT, newest
except ImportError:
    from _common import CORRIDOR_OSM_PATTERN, DATA, FABDEM_TILE, ROOT, newest

from km_flood_priority.core.corridor import corridor_key

ENDPOINTS = (
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
)


def slug(name):
    return "_".join(name.lower().split())


def corridor(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))["kelurahan"]


def run(script, *arguments, data):
    command = [sys.executable, str(ROOT / "scripts" / script), *map(str, arguments)]
    environment = {**os.environ, "KMFLOOD_DATA": str(data)}
    result = subprocess.run(command, env=environment, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"{script} failed for {data.name}: {result.stderr or result.stdout}")
    return result.stdout


def build_inputs(area, data):
    if (data / "processed/inputs.gpkg").exists():
        return "inputs exist"
    if not list((data / "raw/admin").glob("rw_*_*.geojson")):
        run(
            "fetch_admin_boundaries.py",
            "--kelurahan",
            area["kelurahan"],
            "--kecamatan",
            area["kecamatan"],
            data=data,
        )
    run("build_inputs.py", "--prepare-bbox-only", data=data)
    if not list((data / "raw/osm").glob("roads_*.geojson")):
        for attempt, endpoint in enumerate(ENDPOINTS * 2):
            try:
                run("fetch_osm.py", "--endpoint", endpoint, data=data)
                break
            except RuntimeError:
                if attempt == len(ENDPOINTS) * 2 - 1:
                    raise
                time.sleep(45)
    return run("build_inputs.py", data=data).strip().splitlines()[-1]


PPID_URL = (
    "https://timur.jakarta.go.id/ppid/storage/files/"
    "setko-260609-075654-x938X6Z0-REKAP_BANJIR_TAHUN_2025_compressed.pdf"
)
SOURCE_COLUMNS = (
    "source_id",
    "title",
    "publisher",
    "url",
    "retrieved_on",
    "license_terms",
    "format",
    "coverage_years",
    "notes",
)
DEM = DATA / FABDEM_TILE
CORRIDOR_OSM = newest(CORRIDOR_OSM_PATTERN)
CORRIDOR_EVENTS = DATA / "corridor/ppid/events_ppid_2025_corridor.csv"


def _meta(folder, pattern):
    paths = sorted(Path(folder).glob(pattern))
    if not paths:
        raise RuntimeError(f"No {pattern} in {folder}")
    return paths[-1], json.loads(paths[-1].read_text(encoding="utf-8"))


def source_rows(data):
    """Build the source registry for one kelurahan from its snapshot metadata."""
    rw_path, rw = _meta(data / "raw/admin", "rw_*_*.meta.json")
    _, kel = _meta(data / "raw/admin", "kelurahan_*_*.meta.json")
    osm_path, osm = _meta(data / "raw/osm", "osm_*.meta.json")
    osm_date = osm_path.name.split("_")[1].split(".")[0]
    day = osm["retrieved_at"][:10]
    terms = "Indicative official boundaries; redistribution permission unconfirmed"
    return [
        {
            "source_id": "PPID25",
            "title": "Rekap Banjir Tahun 2025",
            "publisher": "PPID Kota Administrasi Jakarta Timur",
            "url": PPID_URL,
            "retrieved_on": "2026-12-07",
            "license_terms": "Public information disclosure; redistribution permission unconfirmed",
            "format": "PDF",
            "coverage_years": "2025",
            "notes": "SHA-256 d1f070b4460f79733b5290abf8857200884eaa4ab24db65665d38c2b767a9708",
        },
        {
            "source_id": "DKI-RW",
            "title": "ADMINISTRASI_AR_RW FeatureServer 18",
            "publisher": "Pemprov DKI Jakarta",
            "url": rw["url"].split("/query")[0],
            "retrieved_on": rw["retrieved_at"][:10],
            "license_terms": terms,
            "format": "GeoJSON",
            "coverage_years": "2026",
            "notes": f"SHA-256 {rw['sha256']}; {rw_path.name}",
        },
        {
            "source_id": "DKI-KEL",
            "title": "Batas_Administrasi_Kelurahan_DKI_Jakarta",
            "publisher": "Pemprov DKI Jakarta",
            "url": kel["url"].split("/query")[0],
            "retrieved_on": kel["retrieved_at"][:10],
            "license_terms": terms,
            "format": "GeoJSON",
            "coverage_years": "2026",
            "notes": f"SHA-256 {kel['sha256']}",
        },
        {
            "source_id": f"OSM-{osm_date}",
            "title": "OpenStreetMap Overpass snapshot",
            "publisher": "OpenStreetMap contributors",
            "url": osm["url"],
            "retrieved_on": day,
            "license_terms": "© OpenStreetMap contributors; ODbL 1.0",
            "format": "JSON",
            "coverage_years": "2026",
            "notes": f"SHA-256 {osm['sha256']}; candidates unverified",
        },
    ]


def build_events(area, data):
    with CORRIDOR_EVENTS.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        columns = reader.fieldnames
        rows = [row for row in reader if row["kelurahan"] == area["kelurahan"]]
    clean = data / "clean"
    clean.mkdir(parents=True, exist_ok=True)
    for name, fields, items in (
        ("events_ppid_2025.csv", columns, rows),
        ("sources.csv", SOURCE_COLUMNS, source_rows(data)),
    ):
        with (clean / name).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(items)
    run(
        "merge_sources.py",
        clean / "events_ppid_2025.csv",
        "--kelurahan",
        area["kelurahan"],
        "--kecamatan",
        area["kecamatan"],
        data=data,
    )
    return f"{len(rows)} PPID rows"


def build_factors(area, data):
    output = data / "processed/factors.csv"
    run(
        "terrain_context.py",
        "--dem",
        DEM,
        "--osm",
        CORRIDOR_OSM,
        "--output",
        output,
        data=data,
    )
    return f"saved {output.name}"


def run_pipeline(area, data):
    qgis_process = Path(sys.executable).parent / "qgis_process-qgis-ltr.bat"
    results = data / "processed/results.gpkg"
    output = run(
        "run_pipeline_cli.py",
        "--qgis-process",
        qgis_process,
        "--kelurahan",
        area["kelurahan"],
        "--kecamatan",
        area["kecamatan"],
        "--factors",
        data / "processed/factors.csv",
        "--output",
        results,
        "--overwrite",
        data=data,
    )
    return output.strip().splitlines()[-1]


def merge(areas, output):
    """Combine every kelurahan's rw_priority into one layer with a corridor-wide rank."""
    from osgeo import ogr

    ogr.UseExceptions()
    features = []
    for area in areas:
        results = DATA / "corridor" / slug(area["kelurahan"]) / "processed/results.gpkg"
        dataset = ogr.Open(str(results))
        layer = dataset.GetLayerByName("rw_priority")
        definition, srs = layer.GetLayerDefn(), layer.GetSpatialRef().Clone()
        names = [definition.GetFieldDefn(i).GetName() for i in range(definition.GetFieldCount())]
        for feature in layer:
            values = {name: feature.GetField(name) for name in names}
            if values["kelurahan"] != area["kelurahan"]:
                raise RuntimeError(f"{results}: kelurahan field is {values['kelurahan']!r}")
            values["kecamatan"] = area["kecamatan"]
            features.append((values, feature.GetGeometryRef().Clone()))
    features.sort(key=lambda item: corridor_key(item[0]))
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        output.unlink()
    target = ogr.GetDriverByName("GPKG").CreateDataSource(str(output))
    merged = target.CreateLayer("corridor_priority", srs, ogr.wkbMultiPolygon)
    kinds = {int: ogr.OFTInteger, float: ogr.OFTReal}
    columns = ["corridor_rank", "kecamatan", *[n for n in names if n != "kecamatan"]]
    for name in columns:
        sample = next((v[name] for v, _ in features if v.get(name) is not None), "")
        kind = ogr.OFTInteger if name == "corridor_rank" else kinds.get(type(sample), ogr.OFTString)
        merged.CreateField(ogr.FieldDefn(name, kind))
    for rank, (values, geometry) in enumerate(features, start=1):
        values["corridor_rank"] = rank
        feature = ogr.Feature(merged.GetLayerDefn())
        for name in columns:
            if values.get(name) is not None:
                feature.SetField(name, values[name])
        feature.SetGeometry(ogr.ForceToMultiPolygon(geometry))
        merged.CreateFeature(feature)
    target = None
    with output.with_suffix(".csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for rank, (values, _) in enumerate(features, start=1):
            writer.writerow({**values, "corridor_rank": rank})
    return len(features)


STYLE = ROOT / "km_flood_priority/styles/corridor_priority.qml"


def save_default_style(output):
    """Store the final_score style in the GeoPackage so QGIS opens the layer already styled."""
    from qgis.core import QgsApplication, QgsVectorLayer

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    application = QgsApplication([], False)
    application.initQgis()
    try:
        layer = QgsVectorLayer(f"{output}|layername=corridor_priority", "corridor_priority", "ogr")
        message, loaded = layer.loadNamedStyle(str(STYLE))
        if not (layer.isValid() and loaded):
            raise RuntimeError(f"Could not style {output}: {message}")
        layer.saveStyleToDatabase(
            "corridor final_score", "Graduated final_score, top 13 ranks", True, ""
        )
        del layer  # A layer alive at exitQgis crashes the process with an access violation.
    finally:
        application.exitQgis()


STEPS = {
    "inputs": build_inputs,
    "events": build_events,
    "factors": build_factors,
    "pipeline": run_pipeline,
}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=[*sorted(STEPS), "merge"])
    parser.add_argument("--corridor", type=Path, default=DATA / "interim/corridor_kelurahan.json")
    parser.add_argument("--only", help="Comma-separated kelurahan names to run")
    args = parser.parse_args(argv)
    wanted = {name.strip().upper() for name in args.only.split(",")} if args.only else None
    if args.step == "merge":
        areas = [a for a in corridor(args.corridor) if not wanted or a["kelurahan"] in wanted]
        output = DATA / "corridor/corridor_results.gpkg"
        print(f"Merged {merge(areas, output)} RW into {output}")
        # Style only after merge() has released its GDAL objects: exitQgis tears GDAL down.
        save_default_style(output)
        print(f"Saved the default final_score style from {STYLE.name}")
        return 0
    failures = []
    for area in corridor(args.corridor):
        if wanted and area["kelurahan"] not in wanted:
            continue
        data = DATA / "corridor" / slug(area["kelurahan"])
        try:
            print(f"{area['kelurahan']}: {STEPS[args.step](area, data)}", flush=True)
        except RuntimeError as error:
            failures.append(area["kelurahan"])
            print(f"{area['kelurahan']}: FAILED {error}", flush=True)
    if failures:
        sys.exit(f"run_corridor {args.step}: failed for {', '.join(failures)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
