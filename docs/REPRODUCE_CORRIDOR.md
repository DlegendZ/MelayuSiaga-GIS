# Reproduce the Ciliwung corridor ranking

This guide rebuilds the final output of the project, step by step:

- `data/corridor/corridor_results.gpkg`, 105 RW in 10 kelurahan ranked by `final_score`
- `data/corridor/corridor_results.csv`, the same table without geometry
- `docs/figures/F5_corridor_score.png` and `F1_corridor_locator.png`, the maps in the brief

There are two routes.

- **Route A** rebuilds everything from raw data you already have, with one command and no
  internet. Use it to check that the result is reproducible. About 6 minutes.
- **Route B** downloads fresh raw data and runs each step by hand, so you can open every
  intermediate file in QGIS. About 30 to 90 minutes, depending on the OpenStreetMap servers.

Why each step exists, and the formulas, are in [METHODOLOGY](METHODOLOGY.md). The sources and
licences are in [DATA_SOURCES](DATA_SOURCES.md).

## Before you start

You need:

1. **Windows with QGIS 3.44 LTR.** This guide uses QGIS 3.44.15 at
   `C:\Program Files\QGIS 3.44.15`. Change the path if yours differs.
2. **A clone of this repository.** Open **PowerShell** in the project folder.
3. **The checked PPID event table**, `events_ppid_2025_corridor.csv`. It holds 113 flood rows
   copied from the Jakarta Timur PPID 2025 PDF and checked row by row. It is not in Git,
   because permission to redistribute the PPID data is unconfirmed. Get it from the group's
   local data and put it at `data\corridor\ppid\events_ppid_2025_corridor.csv`. The last
   section explains how it was made, if you need to recreate it.

Every script runs with the Python that ships with QGIS, because the steps use QGIS and GDAL.
Set it once per PowerShell window:

```powershell
$py = "C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat"
& $py -c "from qgis.core import Qgis; print(Qgis.QGIS_VERSION)"
```

The second line should print a version that starts with `3.44`. Lines that start with
`QFontDatabase: Cannot find font directory` appear in many steps. They are harmless.

You do not need to install the plugin ZIP for either route. The scripts run the plugin code
from the project folder through `qgis_process`, the QGIS command-line tool.

## Route A: rebuild from saved raw data

Use this when your `data` folder already holds the raw downloads from an earlier run.

```powershell
& $py scripts/rebuild_corridor.py --overwrite
```

The script:

1. copies only the raw files into `data\rebuild`: the DKI boundaries, the saved Overpass
   responses, the FABDEM elevation tile and the checked PPID table
2. regenerates every other file from them, without internet
3. compares the new ranking with `data\corridor\corridor_results.csv`

It ends with:

```text
All 105 RW match ...\data\corridor\corridor_results.csv (class, episodes, final_score, rank)
```

Open `data\rebuild\corridor\corridor_results.gpkg` in QGIS to see the result. The rebuilt maps
are in `data\rebuild\figures`. Your existing results are not touched.

## Route B: from fresh downloads, step by step

Each step below says what it reads, what it writes and what to check. Every step skips a
kelurahan whose output already exists, so if one fails you can fix the cause and run the same
command again.

### Step 1. Download the corridor-wide sources

```powershell
& $py scripts/fetch_corridor_sources.py
```

| Downloads | Saved as |
|---|---|
| The 65 Jakarta Timur kelurahan polygons from the DKI ArcGIS server | `data\raw\admin\jakarta_timur_kelurahan_<date>.geojson` |
| The Ciliwung river, river embankments and `flood_prone=yes` areas from OpenStreetMap | `data\raw\osm\corridor_flood_<date>.json` |
| The FABDEM bare-earth elevation tile S07E106, 35 MB | `data\raw\dem\S07E106_FABDEM_V1-2.tif` |

Each file gets a `.meta.json` with its URL, query, download time and SHA-256 hash. Raw files
are never overwritten. The later steps use the newest download.

**Check in QGIS:** drag in the kelurahan `.geojson` and the `.tif`. The OSM file is a raw
Overpass response, which QGIS cannot open directly.

### Step 2. Select the kelurahan along the Ciliwung

```powershell
& $py scripts/select_corridor.py
```

This keeps each kelurahan within 50 m of the Ciliwung along at least 500 m of river. It writes
`data\interim\corridor_kelurahan.json` and should list 10 kelurahan:

| Kecamatan | Kelurahan |
|---|---|
| Jatinegara | Bidara Cina, Kampung Melayu |
| Kramat Jati | Bale Kambang, Cawang, Cililitan |
| Matraman | Kebon Manggis |
| Pasar Rebo | Baru, Cijantung, Gedong, Kalisari |

From here on, each kelurahan gets its own folder, `data\corridor\<kelurahan>\`, for example
`data\corridor\kampung_melayu\`.

### Step 3. Download and prepare each kelurahan's map inputs

```powershell
& $py scripts/run_corridor.py inputs
```

For each kelurahan, this downloads the RW boundaries from DKI and the roads, buildings and
candidate safe points from OpenStreetMap. It then builds `processed\inputs.gpkg` with the
layers `rw`, `kelurahan_boundary`, `roads`, `buildings` and `safe_points`.

The OpenStreetMap servers are often busy. The script tries four mirrors and retries, but a
kelurahan can still fail. Run the same command again later, and it continues with the
kelurahan that are missing.

**Check:** each line ends with the layer counts, for example
`KAMPUNG MELAYU: Saved ...inputs.gpkg; layers={'rw': 9, ...}`. Drag one `inputs.gpkg` into
QGIS to see the RW and roads.

### Step 4. Split the flood events per kelurahan

Put the checked PPID table at `data\corridor\ppid\events_ppid_2025_corridor.csv`, then run:

```powershell
& $py scripts/run_corridor.py events
```

For each kelurahan, this takes its rows from the PPID table, writes the source registry
`clean\sources.csv` from the download metadata, and validates the events into
`processed\events_all.csv`.

**Check:** the rows per kelurahan are Kampung Melayu 28, Bidara Cina 25, Cawang 24,
Cililitan 22, Bale Kambang 9 and Gedong 5. Kebon Manggis, Baru, Cijantung and Kalisari have 0,
because PPID 2025 lists no floods there.

### Step 5. Compute the terrain and OpenStreetMap factors

```powershell
& $py scripts/run_corridor.py factors
```

For each RW, this writes `processed\factors.csv` with:

| Column | Meaning |
|---|---|
| `share_low` (T) | share of the RW 3 m or less above the nearby Ciliwung level, from FABDEM |
| `flood_prone_share` (F) | share of the RW inside OpenStreetMap `flood_prone=yes` areas |
| `embankment_share` (P) | share of the RW's riverbank with an OpenStreetMap embankment |

### Step 6. Run the QGIS pipeline for each kelurahan

```powershell
& $py scripts/run_corridor.py pipeline
```

This runs the plugin's **Run full recorded-event verification pipeline** algorithm once per
kelurahan, with the same fields you would fill in the dialog: inputs, events, sources,
factors and the default weights. Each run writes `processed\results.gpkg`.

**Check:** every line says `validation errors=0`. Drag one `results.gpkg` into QGIS. Its
`rw_priority` layer opens styled by class.

### Step 7. Merge into one corridor ranking

```powershell
& $py scripts/run_corridor.py merge
```

This joins the 10 `rw_priority` layers, sorts them by `final_score`, adds `corridor_rank`, and
writes `data\corridor\corridor_results.gpkg` and `.csv`. It also saves the map style from
`km_flood_priority\styles\corridor_priority.qml` into the GeoPackage.

**Check:** it prints `Merged 105 RW`. Drag the GeoPackage into QGIS. It opens coloured by
`final_score`, from pale yellow to dark red, with the top 13 ranks labelled.

### Step 8. Draw the brief's maps

```powershell
& $py scripts/render_corridor.py
```

This redraws `docs\figures\F5_corridor_score.png` and `docs\figures\F1_corridor_locator.png`,
the figures the brief uses. To keep the committed figures, write elsewhere:

```powershell
& $py scripts/render_corridor.py --figure my_F5.png --locator my_F1.png
```

### Step 9 (optional). Check the weights and rebuild the brief

```powershell
& $py scripts/weight_sensitivity.py
& $py scripts/build_brief_pdf.py
```

The first prints the weight sweep and the evidence behind the factor weights. The second
prints `docs\brief\technical_brief.html` to `docs\TECHNICAL_BRIEF.pdf` with Edge or Chrome and
checks that it stays at 2 pages.

## Check your result

With the 2026-12-07 raw data, the result is:

| Check | Expected |
|---|---|
| Kelurahan | 10 |
| RW | 105 (Bidara Cina 16, Cililitan 16, Cawang 12, Gedong 12, Cijantung 11, Baru 10, Kalisari 10, Kampung Melayu 9, Bale Kambang 5, Kebon Manggis 4) |
| Classes | 10 HIGH, 8 MEDIUM, 87 NO_RECORD |
| Rank 1 to 3 | Kampung Melayu RW 04 (0.998), Cililitan RW 07 (0.982), Bidara Cina RW 07 (0.978) |
| Weight sweep | at least 8 of the default top 10 stay in the top 10 in 267 of 273 settings |

Route A compares all of this automatically. With fresh downloads in Route B, small
differences are expected, because OpenStreetMap and the DKI layers change over time. The
classes depend only on the PPID table and the RW boundaries. The factors depend on
OpenStreetMap, so `final_score` and the order inside a class can shift. To compare a fresh
run with a saved one, give the saved CSV first:

```powershell
& $py scripts/rebuild_corridor.py --compare saved_results.csv data\corridor\corridor_results.csv
```

It lists every RW whose class, episodes, score or rank changed.

## Run one kelurahan in the plugin dialog

To see a single step 6 run in the QGIS interface, install `dist\km_flood_priority-1.2.0.zip`
(build it with `& $py scripts/package_plugin.py`) and follow
[USER_GUIDE → Install and run on Windows](USER_GUIDE.md#install-and-run-on-windows). Use the
files from one kelurahan folder, with full paths, for example:

| Field | Value |
|---|---|
| RW analysis units / RW number field | `inputs — rw` / `wadmrw` |
| Kelurahan / Kecamatan | `KAMPUNG MELAYU` / `JATINEGARA` |
| Canonical events CSV | `data\corridor\kampung_melayu\processed\events_all.csv` |
| Source registry CSV | `data\corridor\kampung_melayu\clean\sources.csv` |
| Kelurahan boundary, Road network, Safe-point evidence | `inputs — kelurahan_boundary`, `inputs — roads`, `inputs — safe_points` |
| Factor table | `data\corridor\kampung_melayu\processed\factors.csv` |

Leave everything else at its default. Kampung Melayu RW 04 should get `final_score` 0.998.

To run all 10 kelurahan and merge them inside QGIS, follow [DEMO](DEMO.md).

## How the PPID event table was made

The source is *Rekap Banjir Tahun 2025* from PPID Kota Administrasi Jakarta Timur,
[the PDF](https://timur.jakarta.go.id/ppid/storage/files/setko-260609-075654-x938X6Z0-REKAP_BANJIR_TAHUN_2025_compressed.pdf)
with SHA-256 `d1f070b4460f79733b5290abf8857200884eaa4ab24db65665d38c2b767a9708`. The table is
scanned, so its rows cannot be read reliably by a script.

1. `scripts/extract_ppid_pdf.py <pdf> --kelurahan <name> --kecamatan <name>` drafts the rows
   for one kelurahan and saves each page's text in a `.pages.json`.
2. Each row was checked against the page image. The Kampung Melayu rows were checked by one AI
   model. The 85 rows for the other kelurahan were copied by Claude Opus and checked cell by
   cell by Claude Sonnet, at Moses's request. Both found 85 matches, no missing rows and no
   extra rows.
3. A row counts only when it names its RW (`location_confidence=RW`, `verified=Y`). Bidara
   Cina p.11 NO 4 names no RW, so it is kept but not counted.

The table has the columns of `EVENT_COLUMNS` in `km_flood_priority/core/schema.py`.
[METHODOLOGY → Ciliwung corridor](METHODOLOGY.md#ciliwung-corridor) lists the flagged rows.

## Troubleshooting

| Problem | Fix |
|---|---|
| `python-qgis-ltr.bat` not found | Check the QGIS folder name under `C:\Program Files` and update `$py` |
| `HTTP Error 429`, `502` or `timed out` from Overpass | The OpenStreetMap server is busy. Wait a few minutes and run the same step again |
| A kelurahan keeps failing in step 3 | Split its download: `$env:KMFLOOD_DATA = "$PWD\data\corridor\<kelurahan>"; & $py scripts/fetch_osm.py --tiles 2; Remove-Item Env:KMFLOOD_DATA`, then run step 3 again |
| `HTTP Error 403` from the DKI server | The DKI firewall blocks queries that contain `AND`. The scripts avoid it, so report the full message |
| `No raw file matches ...` in Route A | A raw download is missing from `data`. Use Route B, or copy the group's raw data |
| `Snapshot exists` | Raw files are never overwritten. Pass a different `--date`, or keep the existing file |
| `[Errno 2] No such file or directory` in the plugin dialog | Use the full path, for example `C:\Users\<you>\MelayuSiaga-GIS\data\...`, or pick the file with the `…` button |
