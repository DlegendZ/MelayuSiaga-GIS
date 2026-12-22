# Independent reproduction from a clean clone

The Windows style issue is resolved. The next human gate is an available group
member following the README from a clean clone, per EXECUTION_SPEC §§12 and 14.
Alden or Moses can run it; Raynald does not need to assign a name in advance.
Record the actual tester and operator after execution. Do not count the agent's
bundle/clone preparation as the independent student check.

**Time:** allow 45–60 minutes for the complete README path with fresh data
preparation; 20–30 minutes for the accepted-snapshot pipeline path. QGIS/Git
installation time is separate. The snapshot path alone does not establish fresh
Windows acquisition/preparation. No push is required for either path.

## Five steps on the tester's Windows laptop

1. Have Git, internet access and QGIS 3.44 LTR available. The repository's `main`
   branch is now public. Open **OSGeo4W Shell** and check:

   ```bat
   git --version
   where python-qgis-ltr
   python-qgis-ltr -c "from qgis.core import Qgis; print(Qgis.QGIS_VERSION)"
   ```

   If Git or the launcher is unavailable, record the message and ask Raynald for
   setup help. README explains the full-path launcher alternative. Do not install
   Python packages into QGIS.

2. Clone public `main` into a **new directory** using these cmd/OSGeo4W commands:

   ```bat
   git clone --branch main https://github.com/DlegendZ/MelayuSiaga-GIS.git "%USERPROFILE%\MelayuSiaga-dryrun"
   cd /d "%USERPROFILE%\MelayuSiaga-dryrun"
   git log -1 --oneline
   git status --short
   ```

   Record the actual commit and confirm initial status is empty.
   If that destination already exists, choose a new name; preserve previous work.
   There should be no prepared inputs.gpkg or event CSV in this clean checkout.

   Offline alternative: copy the earlier `dist/MelayuSiaga-GIS-reproduce.bundle`
   and adjacent `.info.txt` from Raynald. Clone that file using
   `--branch codex/flood-priority-foundation`, and confirm its commit/hash against
   the info file. It is an older local source snapshot, not the published main/tag;
   record that distinction. Original datasets and dist artifacts are excluded.

3. Follow [README → Windows with QGIS Python](../README.md#windows-with-qgis-python)
   in order: fetch_admin_boundaries → build_inputs --prepare-bbox-only → fetch_osm
   → build_inputs, then prepare the event/source CSVs and merge_sources. This uses
   QGIS's bundled Python and standard library, with no additional packages.
   Download the PPID original manually and check its documented checksum.
   Fresh OSM counts can differ; record retrieval dates and exact source IDs.

   Group members may reuse the already accepted 28-row event CSV from the separate
   local data ZIP: copy its events_all.csv to data/clean/events_ppid_2025.csv and
   keep its existing notes/NULLs. Use its sources.csv as the starting registry,
   then update the existing admin registry rows for the fresh snapshots and register
   the exact new OSM source ID/metadata required by README. Keep source IDs unique
   and retain PPID25 unchanged.
   This reuses accepted transcription; no new PPID row review is required for the
   unchanged working set. Keep the ZIP separate while building new inputs.

   Alternatively, to check only the accepted snapshot, use its inputs.gpkg,
   events_all.csv and sources.csv as local inputs. Record **snapshot pipeline only**
   in the report and leave fresh acquisition/preparation unchecked. The local data
   ZIP stays private; lecturer attachment requires permission, and it is never a
   public release asset.

4. Build and install the plugin from the clean clone:

   ```bat
   python-qgis-ltr scripts/package_plugin.py
   ```

   Install its dist/km_flood_priority-1.0.0.zip, restart QGIS, create a new project
   and load all five inputs.gpkg layers. Run full pipeline using the
   [parameter table](USER_GUIDE.md#install-and-run-on-windows), defaults and a new
   output filename data/processed/independent_dryrun.gpkg. Inspect results without
   reopening: priority/safe points/routes Categorized; roads/boundary styled as
   designed; five postProcessLayer and five restored log entries. For the unchanged
   accepted events, expect 28 source / 56 normalized rows, zero errors, 2 HIGH /
   2 MEDIUM / 5 NO_RECORD and all access UNKNOWN. RW 04/05 share source rows;
   never add their episode counts. Record differences rather than changing rules.

5. Fill the report below, capture the actual pipeline log and styled map/priority
   table, and send the report and evidence to Raynald. Preserve your output package
   locally. Compare findings/attributes with Phase 4; generated fid/run_id, timing
   and GeoPackage byte hashes may differ. A failure remains open until traced and
   corrected; completing a snapshot-only test leaves acquisition/preparation pending.

## Result report to copy

```text
Independent reproduction report
Tester name:
Actual operator (include delegation, if any):
Date:
QGIS version:
Clean-clone commit:
Mode: complete README / snapshot pipeline only
Fresh acquisition and input preparation: PASS / FAIL / NOT RUN
Event CSV: accepted unchanged / newly checked (describe)
Input validation: RW count, geometry/CRS checks, source IDs
Pipeline: seconds; rows in/normalized; errors/warnings
Findings: HIGH/MEDIUM/VERIFY/NO_RECORD counts; access statuses
Styles: immediate Categorized priority; five entry/restoration logs
Phase 4 comparison: matched findings / differences (describe)
Evidence and output paths:
Errors and steps needed to reproduce them:
Overall result: PASS / FAIL / PARTIAL
```

The group's two-page brief layout/PDF and lecturer framing/language alignment remain
separate human steps. Raynald authorized main merge/push on 2026-10-13;
[release-source CI passed](https://github.com/DlegendZ/MelayuSiaga-GIS/actions/runs/38307508822),
and [v1.0.0 is published](https://github.com/DlegendZ/MelayuSiaga-GIS/releases/tag/v1.0.0).
Publication details are recorded in PROGRESS. The optional video is not a
blocker for this reproduction check. The local bundle remains an offline alternative.

## Result from 2026-12-07

```text
Independent reproduction report
Tester name: Moses Handoyo (requested the run)
Actual operator (include delegation, if any): Claude, at Moses's request, on Moses's
  Windows 11 laptop. Moses did not type the commands. The group decides whether an
  agent-operated run satisfies the "second student" check in EXECUTION_SPEC §14.
Date: 2026-12-07
QGIS version: 3.44.15-Solothurn (C:\Program Files\QGIS 3.44.15, python-qgis-ltr.bat by full path)
Clean-clone commit: 6f8463d (public main), cloned to %USERPROFILE%\MelayuSiaga-dryrun; initial status empty
Mode: complete README
Fresh acquisition and input preparation: FAIL on 6f8463d, then PASS with one fix
  fetch_admin_boundaries.py stopped with "HTTP Error 403: Forbidden". The Jakarta
  gateway now rejects any ArcGIS where clause that contains AND (block page
  "URL YANG DIMINTA DI TOLAK"). A query on wadmkd='KAMPUNG MELAYU' alone passes.
  Fix: branch fix/dki-firewall-where-clause queries the kelurahan name only, after
  proving that name exists in exactly one kecamatan. With the fix copied into the
  clone, all four acquisition and build steps passed.
Event CSV: newly checked. The local data ZIP was not on this laptop. PPID PDF downloaded
  2026-12-07; SHA-256 d1f070b4...a9708 matches. Rows drafted with the optional
  pdfplumber extractor (dev .venv, not QGIS), then all 28 rows were checked visually
  against rendered PDF pages by a Claude subagent; Claude re-checked p.6 NO 4/NO 7 and
  p.14 NO 15. 28 MATCH, 0 mismatches, no missed or extra Kampung Melayu rows. Three
  Nihil pairs stay NULL. NO 15 and NO 20 notes record evacuees above affected totals.
Input validation: 9 RW (1-9), all geometries valid, EPSG:32748, kelurahan 47.99 ha,
  RW/kelurahan area ratio 1.0000. Fresh OSM 2026-12-07: 3,158 roads (accepted 3,154),
  34,617 buildings, 440 unverified candidates. Source IDs PPID25, DKI-RW, DKI-KEL,
  OSM-20261207, all unique.
Pipeline: run_pipeline_cli 2.471 s; plugin ZIP via qgis_process 4.357 s.
  28 rows in / 56 normalized; 0 errors, 0 warnings, 0 duplicates; coverage [2025].
Findings: 2 HIGH (RW 04, 05: 25 records, 16 episodes, 300 cm), 2 MEDIUM (RW 07, 08:
  3 records, 1 episode, 300 cm), 0 VERIFY, 5 NO_RECORD; 252 UNKNOWN access rows.
  No class change in 9 threshold scenarios. Without Genangan: RW 04/05 at 15 episodes, HIGH.
Styles: 5 layer_styles rows embedded in each result GeoPackage. The QGIS desktop GUI
  (Plugin Manager install, Categorized display, five postProcessLayer logs) was NOT RUN
  here; the 2026-10-13 v2 recheck on Raynald's laptop covers that unchanged build.
Plugin ZIP: package_plugin.py built 61,296 bytes. All 31 members equal the v1.0.0
  release asset after LF normalization (this checkout uses core.autocrlf=true).
  qgis_process listed all five kmflood algorithms from the extracted ZIP.
Phase 4 comparison: rw_priority (rw_no, n_records, n_episodes, max_depth_cm,
  priority_class) matches Phase 4 for all nine RW; CLI and ZIP runs are identical.
  Differences: fresh OSM road count, inputs.gpkg and events_all.csv hashes (new notes).
Evidence and output paths: %USERPROFILE%\MelayuSiaga-dryrun\data\processed\
  independent_dryrun.gpkg, independent_dryrun.run.json, independent_dryrun.report.json,
  independent_dryrun_zip.gpkg, independent_dryrun_zip.run.json, inputs.validation.json
Errors and steps needed to reproduce them: on 6f8463d, run
  python-qgis-ltr scripts/fetch_admin_boundaries.py -> HTTP 403 from gis-dpmptsp.jakarta.go.id.
Overall result: PARTIAL. The complete README path reproduces Phase 4 once the 403 fix
  lands. Open items: merge the fix, GUI check not run, and group acceptance of an
  agent-operated run.
```
