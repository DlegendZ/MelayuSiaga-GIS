import json

import pytest

from scripts import fetch_corridor_sources, fetch_osm
from scripts._common import CORRIDOR_OSM_PATTERN, newest
from scripts.rebuild_corridor import compare, copy_raw

ROAD = {
    "type": "way",
    "id": 1,
    "tags": {"highway": "residential"},
    "geometry": [{"lon": 106.86, "lat": -6.22}, {"lon": 106.87, "lat": -6.22}],
}


def test_from_snapshot_converts_without_network(tmp_path, monkeypatch):
    snapshot = tmp_path / "raw/osm/osm_20261207.json"
    snapshot.parent.mkdir(parents=True)
    snapshot.write_text(json.dumps({"elements": [ROAD]}), encoding="utf-8")
    monkeypatch.setattr(fetch_osm, "DATA", tmp_path)
    monkeypatch.setattr(fetch_osm, "get_json", pytest.fail)

    fetch_osm.main(["--from-snapshot", str(snapshot), "--output-dir", str(snapshot.parent)])

    roads = json.loads((snapshot.parent / "roads_20261207.geojson").read_text(encoding="utf-8"))
    assert [f["properties"]["osm_id"] for f in roads["features"]] == ["1"]
    assert not (snapshot.parent / "osm_20261207.meta.json").exists()


def _touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x", encoding="utf-8")


def test_copy_raw_takes_snapshots_and_leaves_derived_files(tmp_path):
    source, output = tmp_path / "data", tmp_path / "rebuild"
    for name in (
        "raw/admin/jakarta_timur_kelurahan_20261207.geojson",
        "raw/dem/tile.tif",
        "raw/osm/corridor_flood_20261207.json",
        "corridor/ppid/events_ppid_2025_corridor.csv",
        "corridor/gedong/raw/admin/rw_gedong_20261207.geojson",
        "corridor/gedong/raw/admin/kelurahan_gedong_20261207.geojson",
        "corridor/gedong/raw/osm/osm_20261207.json",
        "corridor/gedong/raw/osm/roads_20261207.geojson",
        "corridor/gedong/processed/results.gpkg",
    ):
        _touch(source / name)

    assert copy_raw(source, output) == 7
    assert (output / "corridor/gedong/raw/osm/osm_20261207.json").exists()
    assert not (output / "corridor/gedong/raw/osm/roads_20261207.geojson").exists()
    assert not (output / "corridor/gedong/processed").exists()


def test_copy_raw_fails_when_a_snapshot_is_missing(tmp_path):
    with pytest.raises(RuntimeError, match="No raw file matches"):
        copy_raw(tmp_path, tmp_path / "rebuild")


def _ranking(path, rows):
    columns = ["kelurahan", "rw_no", "priority_class", "n_episodes", "final_score", "corridor_rank"]
    lines = [",".join(columns), *(",".join(map(str, row)) for row in rows)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_compare_reports_changed_and_missing_rw(tmp_path):
    old = _ranking(
        tmp_path / "old.csv", [("A", 1, "HIGH", 3, 0.9, 1), ("A", 2, "MEDIUM", 2, 0.5, 2)]
    )
    same = _ranking(
        tmp_path / "same.csv", [("A", 1, "HIGH", 3, 0.9, 1), ("A", 2, "MEDIUM", 2, 0.5, 2)]
    )
    new = _ranking(
        tmp_path / "new.csv", [("A", 1, "HIGH", 3, 0.8, 1), ("A", 3, "VERIFY", 1, 0.2, 2)]
    )

    assert compare(old, same) == (2, [])
    count, differences = compare(old, new)
    assert count == 2
    assert differences == [
        "('A', '2') only in one ranking",
        "('A', '3') only in one ranking",
        "('A', '1'): final_score 0.9 -> 0.8",
    ]


SAVED_QUERY = (
    '[out:json][timeout:100];(way["waterway"="river"]["name"~"[Ll]iwung"]'
    '(-6.38,106.80,-6.17,106.92);way["man_made"="embankment"](-6.38,106.80,-6.17,106.92);'
    'nwr["flood_prone"="yes"](-6.38,106.80,-6.17,106.92););out geom;'
)


def test_corridor_query_matches_the_2026_12_07_snapshot():
    assert fetch_corridor_sources.corridor_query() == SAVED_QUERY


def test_fetch_corridor_sources_keeps_existing_snapshots(tmp_path, monkeypatch, capsys):
    for name in (
        "raw/admin/jakarta_timur_kelurahan_20261207.geojson",
        "raw/osm/corridor_flood_20261207.json",
        "raw/dem/S07E106_FABDEM_V1-2.tif",
    ):
        _touch(tmp_path / name)
    monkeypatch.setattr(fetch_corridor_sources, "DATA", tmp_path)
    monkeypatch.setattr(fetch_corridor_sources, "get_json", pytest.fail)
    monkeypatch.setattr(fetch_corridor_sources, "urlopen", pytest.fail)
    monkeypatch.setattr(fetch_corridor_sources.fetch_admin_boundaries, "main", pytest.fail)

    assert fetch_corridor_sources.main(["--date", "20261207"]) == 0
    assert capsys.readouterr().out.count("kept ") == 3


def test_newest_picks_the_latest_snapshot_and_skips_metadata(tmp_path):
    for name in ("corridor_flood_20261207.json", "corridor_flood_20261209.json"):
        _touch(tmp_path / "raw/osm" / name)
    _touch(tmp_path / "raw/osm/corridor_flood_20261209.meta.json")

    assert newest(CORRIDOR_OSM_PATTERN, tmp_path).name == "corridor_flood_20261209.json"
    assert newest("raw/none_*.json", tmp_path) == tmp_path / "raw/none_*.json"


def test_demo_batch_has_one_row_per_kelurahan_with_its_own_files(tmp_path):
    from scripts.make_demo_batch import batch_rows

    for name in (
        "processed/inputs.gpkg",
        "processed/events_all.csv",
        "clean/sources.csv",
        "processed/factors.csv",
    ):
        _touch(tmp_path / "corridor/bale_kambang" / name)
    area = {"kelurahan": "BALE KAMBANG", "kecamatan": "KRAMAT JATI"}

    river = tmp_path / "demo/ciliwung.gpkg"
    [row] = batch_rows([area], tmp_path / "corridor", tmp_path / "demo", river)

    folder = tmp_path / "corridor/bale_kambang"
    assert row["OUTPUTS"] == {
        "OUTPUT_GPKG": str((tmp_path / "demo/bale_kambang.gpkg").resolve()),
        "CORRIDOR_GPKG": str(tmp_path / "demo/corridor_map.gpkg"),
    }
    assert row["PARAMETERS"]["RIVER"] == str(river)
    assert row["PARAMETERS"]["BASEMAP"] is True
    parameters = row["PARAMETERS"]
    assert parameters["RW_LAYER"] == f"{(folder / 'processed/inputs.gpkg').resolve()}|layername=rw"
    assert parameters["FACTORS_CSV"] == str((folder / "processed/factors.csv").resolve())
    assert (parameters["KELURAHAN"], parameters["KECAMATAN"]) == ("BALE KAMBANG", "KRAMAT JATI")
    assert (parameters["FLOOD_PRONE_WEIGHT"], parameters["TERRAIN_WEIGHT"]) == (0.2, 0.2)
    assert parameters["OVERWRITE"] is True
    assert "OUTPUT_GPKG" not in parameters


def test_demo_batch_names_the_missing_file(tmp_path):
    from scripts.make_demo_batch import batch_rows

    with pytest.raises(FileNotFoundError, match="GEDONG: run run_corridor.py first"):
        batch_rows([{"kelurahan": "GEDONG", "kecamatan": "PASAR REBO"}], tmp_path, tmp_path)


def test_demo_merge_row_ranks_every_result_and_never_overwrites_the_river(tmp_path):
    from scripts.make_demo_batch import merge_row

    rows = [{"OUTPUTS": {"OUTPUT_GPKG": str(tmp_path / f"{name}.gpkg")}} for name in ("a", "b")]
    river = tmp_path / "ciliwung.gpkg"

    row = merge_row(rows, river, tmp_path)

    assert row["PARAMETERS"] == {
        "RESULTS": [str(tmp_path / "a.gpkg"), str(tmp_path / "b.gpkg")],
        "RIVER": str(river),
    }
    assert row["OUTPUTS"]["OUTPUT"] == str(tmp_path / "corridor_priority.gpkg")
    assert row["OUTPUTS"]["OUTPUT_RIVER"] != str(river)
