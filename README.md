# MelayuSiaga-GIS: KM Flood Priority

KM Flood Priority is a QGIS plugin that ranks neighbourhood units (RW) for **field
verification of recorded floods**. The study covers the Kali Ciliwung corridor in Jakarta
Timur, with **105 RW in 10 kelurahan** and 1,735 ha. The 2025 records give 10 HIGH, 8 MEDIUM
and 87 NO_RECORD RW. NO_RECORD does not mean safe.

The plugin validates flood records, groups them into episodes, gives each RW a class with a
written reason, and orders the RW by a final score. The result is one styled map that cites
its source rows.

![F5: corridor final score](docs/figures/F5_corridor_score.png)

**F5.** Final score per RW. Darker RW come first for a field check. The score is a
verification order, not a flood probability.

| Rank | Kelurahan | RW | Class | Episodes | Maximum depth | Final score |
|---|---|---|---|---|---|---|
| 1 | Kampung Melayu | 04 | HIGH | 16 | 300 cm | 0.998 |
| 2 | Cililitan | 07 | HIGH | 12 | 370 cm | 0.982 |
| 3 | Bidara Cina | 07 | HIGH | 13 | 420 cm | 0.978 |
| 4 | Bidara Cina | 03 | HIGH | 11 | 420 cm | 0.978 |
| 5 | Bidara Cina | 11 | HIGH | 9 | 420 cm | 0.978 |

## Read the project

| Document | Use it for |
|---|---|
| [Final submission](docs/FINAL_SUBMISSION.pdf) | Two-page summary of the study |
| [Full report](docs/FINAL_REPORT_FULL.pdf) | Every figure, table and limitation |
| [Journal draft](docs/JOURNAL_DRAFT.pdf) | Two-page paper layout, marked as a draft |
| [DEMO](docs/DEMO.md) | Showing the plugin in QGIS |
| [USER_GUIDE](docs/USER_GUIDE.md) | Every parameter and output |
| [METHODOLOGY](docs/METHODOLOGY.md) | Class rule, final score, weights and checks |
| [REPRODUCE_CORRIDOR](docs/REPRODUCE_CORRIDOR.md) | Rebuilding the ranking from raw data |
| [DATA_SOURCES](docs/DATA_SOURCES.md) | Sources, dates, checksums and licences |

BINUS GIS Final Project by Raynald Arvan Lim (`raynald.lim@binus.ac.id`), Alden Viriya
Tanudjaja (`alden.tanudjaja@binus.ac.id`) and Moses Handoyo (`moses.handoyo@binus.ac.id`).
Raynald confirmed the group's exception for three members on 2026-10-13. Lecturer alignment on
study framing and brief language remains pending.

## Install the plugin

1. Download `km_flood_priority-1.2.0.zip` from the
   [v1.2.0 release](https://github.com/DlegendZ/MelayuSiaga-GIS/releases/tag/v1.2.0).
2. If an older KM Flood Priority is installed, uninstall it and restart QGIS.
3. In QGIS 3.44, open **Plugins → Manage and Install Plugins → Install from ZIP**, choose the
   file and click **Install Plugin**.
4. Open the Processing Toolbox. **KM Flood Priority** lists seven algorithms.

| Release | Size | SHA-256 |
|---|---|---|
| [v1.2.0](https://github.com/DlegendZ/MelayuSiaga-GIS/releases/tag/v1.2.0), corridor study | 89,818 bytes | `fe6b03045e222e55caa6c107b00ef54277ac421aeb341895239caae03809aa44` |
| [v1.0.0](https://github.com/DlegendZ/MelayuSiaga-GIS/releases/tag/v1.0.0), Kampung Melayu only | 60,930 bytes | `b136fd06beb6f91f3eb8bf90dedcb77db1c4fe33b384bddee8de41a84e4fbfff` |

The ZIP contains **no study data**, because DKI boundary and PPID redistribution permission is
unconfirmed. **Load sample data** explains this and adds no layers. Prepare the inputs with
[REPRODUCE_CORRIDOR](docs/REPRODUCE_CORRIDOR.md), or with
[Reproduce from scratch](#reproduce-from-scratch) for Kampung Melayu alone.

## Make the corridor map in QGIS

With the prepared `data\corridor` folder on your computer, run this once in PowerShell:

```powershell
& "C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" scripts/make_demo_batch.py
```

1. Open **Plugins → KM Flood Priority → Run full pipeline…** and click **Run as Batch
   Process…**.
2. Load `data\demo\corridor_pipeline.batch`. It has one row per kelurahan.
3. Keep **Load layers on completion** ticked and click **Run**. The ten rows take less than
   a minute.
4. QGIS loads the ranked RW in the `final_score` colours, the Kali Ciliwung on top and the
   OpenStreetMap world map underneath. The world map needs internet.

[DEMO](docs/DEMO.md) explains each step and what to say. **Run whole corridor** in the toolbox
does the same work from one dialog.

## What it computes

Import checks the schema, source IDs, dates and administrative names. It reports invalid rows
and expands multi-RW records without allocating shared impact totals. Dates at most two days
apart form one episode.

| Class | Default rule, evaluated in order |
|---|---|
| NO_RECORD | No countable records. **No recorded event (≠ safe)** |
| HIGH | ≥3 episodes AND (maximum depth ≥50 cm OR CUT_OFF access) |
| MEDIUM | ≥2 episodes OR maximum depth ≥50 cm OR CUT_OFF access |
| VERIFY | Remaining countable evidence |

The final score orders the RW inside and across classes:

```text
final_score = 0.6 H + 0.2 F + 0.2 T (1 - r P)
```

| Term | Meaning |
|---|---|
| H | Class score, with HIGH 1, MEDIUM 2/3, VERIFY 1/3 and NO_RECORD 0 |
| F | Share of the RW inside OpenStreetMap areas tagged `flood_prone=yes` |
| T | Share of the RW's ground at most 3 m above the nearest Ciliwung level, from FABDEM |
| P | Share of the river frontage with an embankment. Its reduction r is 0 by default |

[METHODOLOGY → Final score](docs/METHODOLOGY.md#final-score) gives the basis of the weights and
the checks on them.

The access test uses road vertices, RW points and 50 m snapping. Missing evidence gives
UNKNOWN. The study has no verified safe points or dated closures, so **every RW has UNKNOWN
access** and the maps make no route claim.

## Rebuild the corridor ranking

`scripts/run_corridor.py` runs the plugin for all ten kelurahan and merges the results.
[METHODOLOGY → Ciliwung corridor](docs/METHODOLOGY.md#ciliwung-corridor) explains the selection
rule. To rebuild the ranking from saved raw downloads, run this from PowerShell:

```powershell
& "C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" scripts/rebuild_corridor.py --overwrite
```

It copies only the raw snapshots (DKI boundaries, Overpass responses, the FABDEM tile and the
PPID event table) into `data/rebuild` and regenerates every derived file without network
access. It then compares the new ranking with `data/corridor/corridor_results.csv`. Open
`data/rebuild/corridor/corridor_results.gpkg` in QGIS. It loads styled by `final_score`.

## First study: Kampung Melayu

Version 1.0.0 covered Kampung Melayu alone, with nine RW. Raynald accepted that run on
2026-10-13. It has two HIGH, two MEDIUM and five NO_RECORD RW, and version 1.2.0 gives the same
classes.

![F2: recorded-event verification priority in Kampung Melayu](docs/figures/F2_priority_map.png)

**F2.** RW 04 and RW 05 each have 16 episodes from the **same 25 source rows for Jl. Kebon Pala
II**. The rows name RT 12–13 in RW 04 and RT 10–11 in RW 05. Do not add their episode counts or
read the polygons as whole-RW inundation. RW 07 and RW 08 have one episode each. The
[full caption](docs/figures/F2_caption.md) covers the context years and the robustness checks.

The Windows screenshots come from version 1.0.0 on QGIS 3.44.15. Claude operated Raynald's
laptop under Raynald's instructions. [PROGRESS](docs/PROGRESS.md) holds the acceptance record.

![S1: Toolbox and pipeline dialog](docs/figures/S1_pipeline.png)

![S2: Result map and priority attributes](docs/figures/S2_results.png)

![Windows style recheck v2: Categorized priority](docs/figures/S2_style_recheck_v2.png)

[Style recheck v2 callback log](docs/figures/S2_style_recheck_v2_log.jpg)

## Reproduce from scratch

This section prepares **Kampung Melayu alone**. For all ten kelurahan, follow
[REPRODUCE_CORRIDOR](docs/REPRODUCE_CORRIDOR.md).

For the group's next independent check, use
[the clean-clone guide and result form](docs/REPRODUCIBILITY_CHECK.md). Clone public
`main` into a new directory; fresh preparation and an accepted-snapshot pipeline
check are recorded separately. The earlier local Git bundle is an offline alternative.

To explore the existing local inputs in desktop QGIS, run from OSGeo4W Shell:

```bat
python-qgis-ltr scripts/prepare_demo.py --open
```

It runs the pipeline, saves `data/processed/MelayuSiaga_demo.qgz` and opens it in
QGIS with the styled RW map and a tables/provenance group. Unverified candidate
points remain available as a layer, initially hidden to keep the map readable.
Outputs remain local; existing results are protected. For another run choose new
`--output` and `--project` paths. The defaults require the prepared local inputs
described below; original datasets are excluded from GitHub and the plugin ZIP.

### Windows with QGIS Python

Install QGIS 3.44 LTR from [QGIS Downloads](https://qgis.org/download/), then open its
**OSGeo4W Shell** from the Start menu. Use the bundled QGIS Python launcher rather
than the development `.venv`. Acquisition and input preparation use only the Python
standard library and QGIS's installed bindings; **no pip install is required**.
The [official PyQGIS cookbook](https://docs.qgis.org/3.44/en/docs/pyqgis_developer_cookbook/intro.html#running-custom-applications)
describes why standalone scripts need the QGIS environment. Fresh Windows acquisition
and preparation still need the independent reproduction check; the pipeline itself
has run on Windows, and the preparation scripts have run in QGIS containers.

1. Enter your repository directory and locate the installed launcher. These are
   **cmd / OSGeo4W Shell commands**, not PowerShell. Replace the repository path.

   ```bat
   cd /d "E:\BINUS\Semester 5\GIS\MelayuSiaga-GIS"
   where python-qgis-ltr
   python-qgis-ltr -c "from qgis.core import Qgis; print(Qgis.QGIS_VERSION)"
   ```

   If the launcher is outside PATH, use its full quoted path inside your QGIS
   installation's `bin` folder, ending in `python-qgis-ltr.bat`, in each command
   below. A non-LTR install may provide `python-qgis.bat` instead. If QGIS cannot
   import, stop and share the error and installation folder; do not install PyQGIS
   through pip.

2. Fetch official boundaries, derive the 1000 m metric-buffer bbox, fetch OSM, and
   build the input package. Internet is required for the two fetch commands only.
   Run each command after the previous one succeeds; allow 1–3 minutes for OSM.

   ```bat
   python-qgis-ltr scripts/fetch_admin_boundaries.py
   python-qgis-ltr scripts/build_inputs.py --prepare-bbox-only
   python-qgis-ltr scripts/fetch_osm.py
   python-qgis-ltr scripts/build_inputs.py
   ```

   This ends at **`data/processed/inputs.gpkg`**, ready to add to QGIS and select in
   Run full pipeline. Its five layers are `rw`, `kelurahan_boundary`, `roads`,
   `buildings`, `safe_points`, all EPSG:32748. Inspect `inputs.validation.json`:
   nine valid RW, nonempty roads, and the documented boundary checks must pass.
   The accepted snapshot has 3,154 roads, 34,617 building features and 440 candidates.
   Counts may change on a fresh download. Raw snapshots and checked CSVs are protected;
   reuse existing accepted files or choose a new working copy for a new acquisition.

3. **Human step:** download the [PPID 2025 original PDF](https://timur.jakarta.go.id/ppid/storage/files/setko-260609-075654-x938X6Z0-REKAP_BANJIR_TAHUN_2025_compressed.pdf)
   into `data/raw/ppid/REKAP_BANJIR_TAHUN_2025.pdf`. The accepted file SHA-256 is
   `d1f070b4460f79733b5290abf8857200884eaa4ab24db65665d38c2b767a9708`.

   ```bat
   certutil -hashfile data\raw\ppid\REKAP_BANJIR_TAHUN_2025.pdf SHA256
   ```

   If it differs, inspect the new source before relying on this project's findings.
   For a fresh public reproduction, copy `data/templates/events_template.csv` to
   `data/clean/events_ppid_2025.csv`, transcribe and check the 28 Kampung Melayu
   address rows, citing page/table/NO. Use source ID `PPID25`, ISO dates, both RW
   codes per source row, confidence RW, and verified Y only after the check. Preserve
   Nihil as empty/NULL and use affected totals, not evacuation totals. The group's
   already accepted CSV is available only in its local data bundle. An optional
   development extractor uses pdfplumber; it is **not required** for this QGIS-only
   manual path and its extra packages are not installed into QGIS.

4. Copy `data/templates/sources_template.csv` to `data/clean/sources.csv` and register
   `PPID25`, `DKI-RW`, `DKI-KEL`, and the exact `OSM-YYYYMMDD` ID from the candidate
   CSV. Record URLs, retrieval dates, terms and hashes from the snapshot `.meta.json`
   files; use PPID coverage 2025. Keep every source ID unique. Then validate and merge:

   ```bat
   python-qgis-ltr scripts/merge_sources.py data/clean/events_ppid_2025.csv
   ```

   Require zero schema errors, 28 source rows, 56 normalized RW rows, no duplicates,
   and actual coverage `[2025]`. Satu Data 2019–2020 is context only and excluded;
   see the [source audit](docs/DATA_SOURCES.md#satu-data-granularity-audit--2026-10-12).

5. Use `inputs.gpkg`, `data/processed/events_all.csv` and `data/clean/sources.csv` in
   Run full pipeline. Alternatively, from the same QGIS Shell:

   ```bat
   python-qgis-ltr scripts/run_pipeline_cli.py
   python-qgis-ltr -m scripts.report_results
   ```

   Outputs are `results.gpkg` (eleven application layers/tables plus embedded styles),
   `results.run.json`, and `results.sanity.json`. New reports default to pending
   review; do not copy a previous acceptance onto changed data. The accepted run has
   2 HIGH / 2 MEDIUM / 5 NO_RECORD, zero validation errors/warnings and 252 UNKNOWN
   access rows. UUID, time and GeoPackage byte hash can change on rerun.

### Accepted local snapshot and offline Docker alternative

| Local file | Accepted SHA-256 |
|---|---|
| `data/processed/inputs.gpkg` | `a4be6c4a90bee76b5df32b30961b242b16a5c0604b2667a8e9e63ef410d7305a` |
| `data/processed/events_all.csv` | `7efcb104cf3e7d40e324bc71cd381b5c72db478959cdb59f5c2d0156a5cdfdb6` |
| `data/clean/sources.csv` | `be3da216572a9d24b3da850aab8be054d8c48d5f2b7d6451169b546a23f3ecd9` |

With Docker Desktop running and the tested image already downloaded:

```powershell
.\.venv\Scripts\python.exe scripts/run_pipeline_cli.py --docker
.\.venv\Scripts\python.exe -m scripts.report_results
docker run --rm --network none --mount "type=bind,source=$($PWD.Path),target=/repo" --workdir /repo -e QT_QPA_PLATFORM=offscreen --entrypoint python3 qgis/qgis:3.44.15-noble scripts/render_figures.py
```

Use a new output or explicitly add `--overwrite` after reviewing an existing generated
file. F1 needs the separate official locator acquisition:
`python scripts/fetch_admin_boundaries.py --locator-only`. The current classifier
parameters and versions are recorded in `run_info`. Code is deterministic at the
table level; UUID/timestamps are intentionally new for each run.

## Data sources and licenses

See [DATA_SOURCES](docs/DATA_SOURCES.md) for URLs, precision, dates and SHA-256s. Inputs are DKI
indicative RW and kelurahan boundaries, the PPID 2025 flood recap, an OpenStreetMap snapshot and
FABDEM v1-2 terrain (CC BY-NC-SA 4.0). **© OpenStreetMap contributors, ODbL.** Satu Data exports
remain context only. No synthetic fixtures appear in product maps.

Git and the plugin ZIP contain no study data. `python scripts/package_local_data.py` builds a
separate local attachment for Kampung Melayu with `inputs.gpkg`, `events_all.csv`,
`sources.csv`, a manifest and instructions. **Do not commit or release it.** Give it to the
lecturer only with the lecturer's authorization.

## Limitations

- The records cover **2025 only** and are not a complete flood inventory.
- Colours summarise reporting units. They do not show which part of an RW flooded.
- Claude transcribed the 85 rows added for the corridor, and a second Claude model checked them
  against the PDF. **No person has checked them yet.** Raynald delegated the check of the 28
  Kampung Melayu rows to Claude.
- One source row can name several RW, so shared impact totals and paired episode counts must not
  be added together.
- FABDEM has cells of about 30 m. T describes low ground, not modelled water.
- Every access result is UNKNOWN. That does not mean reachable or cut off.
- OpenStreetMap tags and the indicative boundaries need field checks.

## Development

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests/unit --cov=km_flood_priority/core --cov-report=term-missing
.\.venv\Scripts\python.exe -m ruff check km_flood_priority scripts tests
.\.venv\Scripts\python.exe scripts/package_plugin.py
```

Graders do not need the development dependencies. The plugin core uses only the standard
library. The **145 unit tests** cover 99.26% of the core, and **28 integration tests** run the
algorithms inside QGIS. The [CI workflow](https://github.com/DlegendZ/MelayuSiaga-GIS/actions)
runs the unit tests,
and runs the integration tests on `qgis/qgis:3.44.15-noble` (Qt5) and
`qgis/qgis:4.2.3-trixie` (Qt6).

Git for Windows may convert line endings, which changes the ZIP's checksum. Build a release ZIP
from a clone made with `git -c core.autocrlf=false clone`.

See also [HUMAN_TASKS](docs/HUMAN_TASKS.md) and the
[two-page technical brief](docs/TECHNICAL_BRIEF.pdf).

## License

Project code is GPL-2.0-or-later. Copyright © 2026 Raynald Arvan Lim,
Alden Viriya Tanudjaja, Moses Handoyo. Data retains its own terms.
