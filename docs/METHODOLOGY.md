# Methodology

Implementation follows `EXECUTION_SPEC.md` §5 and §7. Analysis uses recorded events
to prioritize field verification at RW scale in Kampung Melayu, Jatinegara.
Every filter checks both administrative names, expands KP. to KAMPUNG, and normalizes whitespace.

## Recorded events and episodes

ISO dates and the required schema/source registry are validated. Invalid individual rows
are excluded with issues; missing columns or zero valid rows fail the import. Multi-RW rows
are exploded. Unknown RW numbers remain unassigned; kelurahan-level evidence is never
distributed across RW. Depth is stored separately in centimetres, with missing/unparsed
values retained as NULL and implausible values above 600 cm flagged for checking.

Cross-source rows sharing a date and normalized RW use one canonical source, chosen by
source priority or known depth followed by CSV order. Other-source rows retain `duplicate_of`
and are excluded from counts. Same-source rows are retained. A countable row has a known RW,
no duplicate marker, and ADDRESS, RT, RW or RW_INFERRED confidence.

Distinct dates are sorted within each RW. Successive gaps of at most two days belong to
one episode; gap zero counts each distinct date separately. Recurrence and maximum
recorded depth remain independent evidence dimensions. Recorded years do not imply
complete observation in all intervening years.

## Verification priority

| Class | Rule, evaluated in order |
|---|---|
| NO_RECORD | No countable record; label: No recorded event (≠ safe) |
| HIGH | At least 3 episodes and either depth ≥50 cm or CUT_OFF access |
| MEDIUM | At least 2 episodes, depth ≥50 cm, or CUT_OFF access |
| VERIFY | Other countable evidence |

Field checking is required if depth is entirely missing, at least half of countable
records have inferred RW, or access is UNKNOWN/NOT_RUN. Within-class rank uses episode
count descending, depth descending (NULL last), then latest date descending. RW number
breaks exact ties deterministically. Scenario membership appears only as a comparison flag.

## Pedestrian network access

Geometry and storage use EPSG:32748 (metres). The QGIS adapter derives one
`pointOnSurface()` origin per RW. Every road vertex is rounded to 0.01 m; consecutive
vertices create Euclidean edges. Shared vertices connect roads; crossings without a
shared vertex do not connect. Parallel edges are retained. The undirected network
intentionally ignores one-way restrictions for pedestrian movement. Excluded highway
types are motorway, motorway_link, construction, proposed, raceway and bus_guideway.

Origins and targets snap to the nearest vertex within 50 m by default. Multi-source
Dijkstra identifies the nearest eligible target. Only verified safe points are eligible
unless the user explicitly opts into unverified candidates; such runs carry
`targets_verified=N` and `;unverified_targets` in every reason.

Baseline-only runs and dates without verified closures remain UNKNOWN. Off-network
origins and missing usable targets remain UNKNOWN. For a date with verified closures,
matching OSM road IDs or normalized names are removed: a remaining path gives REACHABLE,
and no path gives CUT_OFF. Baseline distances are retained independently. The worst event
status is CUT_OFF > UNKNOWN > REACHABLE; baseline rows do not affect priority.

```mermaid
flowchart LR
    A[Source records and human checks] --> B[Validate, normalize, deduplicate]
    B --> C[Distinct episodes per RW]
    D[Metric roads and verified access inputs] --> E[Baseline and closure routing]
    C --> F[Verification priority and reasons]
    E --> F
    F --> G[Styled GeoPackage and source provenance]
```

The core and QGIS adapters are implemented and tested on QGIS 3.44.15/Qt5 and 4.2.3/Qt6.
The plugin uses the four child Processing algorithms for its main pipeline; normalized
events preserve verification/source-inconsistency notes. Every spatial result carries
its default QML in the GeoPackage. Export requires explicit replacement consent for an
existing output and completes a temporary package before replacement.

For the current 2025 working set, Raynald explicitly accepted Claude's delegated
independent second check and authorized the 28 source rows as Y/RW. This exception
does not claim direct human visual checking; three Nihil impact pairs remain NULL.
Two source evacuation/affected-count inconsistencies are recorded without changing
JUMLAH TERDAMPAK values. Other source and candidate verifications are unaffected.

## Accepted 2025 run and robustness

Raynald accepted the Phase 4 results and framing on 2026-10-13. The 28 source rows
produce 56 normalized RW rows: two HIGH (04/05), two MEDIUM (07/08), five NO_RECORD.
Each of RW 04/05 has 16 episodes from the same 25 source rows for Jl. Kebon Pala II,
RT 12–13 in RW 04 and RT 10–11 in RW 05. These episode counts must not be added
across RW, and the RW polygons do not establish whole-RW inundation. RW 07/08 each
have one episode from three shared source rows. All nine RW require field checks:
252 RW/date access rows are UNKNOWN because no safe point is verified. No route or
average baseline distance is available under the verified-only default.

Nine sensitivity combinations (REC_HIGH 2/3/4 × DEPTH_HIGH_CM 30/50/80, keeping
REC_MED=2 and the two-day episode gap) leave every class unchanged. Excluding five
Genangan source rows removes ten normalized rows; RW 04/05 still have 15 episodes
each and remain HIGH. These checks assess stability within the accepted working set.

As context only, Satu Data publisher periods 2019–2020 list RW 04/05/07/08 in many
2020 months, RW 01–03/06 within January–February 2020, and no explicit RW 09; event
dates are unverified and excluded from classification, so NO_RECORD and one episode
in RW 07/08 reflect limitations of the 2025 data. No absence of flooding is inferred.

## Terrain context

Terrain explains why the recorded floods sit where they do. It never changes a class.
All 28 PPID rows name the Kali Ciliwung as the source of the water in the PENYEBAB
column, and 12 also cite rising alert levels at the Katulampa weir or the Depok gauge.

`scripts/terrain_context.py` warps the FABDEM bare-earth DEM (D8) to a 10 m grid in
EPSG:32748. It samples the Ciliwung centerline (D9) every 10 m and takes the lowest DEM
value within 30 m of each sample as the local river level. Each cell's height above the
river is its elevation minus the level at the nearest sample. Each RW then gets a median
elevation, a median and 10th-percentile height above the river, the share of cells within
3 m of the river level, and the distance from its polygon to the centerline.

| RW | Class | Median elevation (m) | Median height above river (m) | Share within 3 m | Distance to river (m) |
|---|---|---|---|---|---|
| 01 | NO_RECORD | 15.4 | 2.5 | 0.66 | 0 |
| 02 | NO_RECORD | 12.6 | 0.5 | 0.93 | 0 |
| 03 | NO_RECORD | 12.5 | 0.2 | 0.95 | 0 |
| 04 | HIGH | 13.2 | 0.9 | 1.00 | 0 |
| 05 | HIGH | 13.5 | 1.5 | 0.89 | 0 |
| 06 | NO_RECORD | 13.9 | 3.1 | 0.46 | 0 |
| 07 | MEDIUM | 11.2 | 0.3 | 1.00 | 0 |
| 08 | MEDIUM | 11.7 | 0.1 | 1.00 | 0 |
| 09 | NO_RECORD | 15.7 | 2.0 | 0.83 | 2 |

The Ciliwung forms the kelurahan's western edge, so distance does not separate the RW.
Height above the river does. RW 07 and RW 08 sit lowest. RW 02 and RW 03 are almost as
low but have no 2025 record, which fits the Satu Data 2020 context and makes them the
first NO_RECORD units to verify. RW 04 and RW 05 are HIGH because of 25 records on one
street, Jl. Kebon Pala II; OSM has no road with that name, so its own height is not
measured. The ordering of median heights holds for 5, 10 and 30 m grids and for 15, 30
and 60 m river-sampling radii.

Limits: the DEM has about 30 m native resolution and metre-level vertical error, the
river level is estimated from the DEM rather than measured, and visible diagonal seams
are DEM processing artifacts. Embankments, drains and pumps are not represented. Read
the table as relative exposure within the kelurahan, not as flood depth. Rebuild it
with QGIS Python:

```bat
python-qgis-ltr scripts/terrain_context.py --results data/processed/results.gpkg ^
  --dem data/raw/dem/S07E106_FABDEM_V1-2.tif ^
  --river data/raw/osm/ciliwung_centerline_20261207.geojson ^
  --figure docs/figures/F4_terrain_context.png
```

![Terrain context](figures/F4_terrain_context.png)

## Final score

Version 1.1.0 combines the record evidence and the terrain into one ordered list. The
class stays the evidence rule. The score decides the order inside and across classes.

```text
H = 0, 1/3, 2/3, 1 for NO_RECORD, VERIFY, MEDIUM, HIGH
T = share of the RW's cells with height above the river <= 3 m
final_score = (1 - w) * H + w * T,   w = TERRAIN_WEIGHT = 0.25
```

H reuses the accepted class instead of raw counts, because the class already passed the
nine-combination threshold test and because RW 04 and RW 05 share their 25 rows. T is
the low-ground share rather than the median height, because a median-height score lets
MEDIUM RW overtake HIGH RW from w = 0.42, while the share keeps the record order up to
w = 0.75. A 5 m band marks nearly every cell as low, so it no longer separates RW.

No published study gives weights for this combination. Flood-hazard studies set weights
per study, most often by AHP pairwise judgment followed by a sensitivity analysis. A
two-criterion AHP judgment that direct flood records are moderately more important than
a 30 m terrain proxy (Saaty value 3) gives 0.75 and 0.25. `scripts/weight_sensitivity.py`
shows that every weight from 0.01 to 0.75 yields the same order, so the 0.7/0.3 split
gives the same result.

| Rank | RW | Class | H | T | final_score |
|---|---|---|---|---|---|
| 1 | 04 | HIGH | 1.000 | 1.00 | 1.000 |
| 2 | 05 | HIGH | 1.000 | 0.89 | 0.973 |
| 3 | 07 | MEDIUM | 0.667 | 1.00 | 0.750 |
| 4 | 08 | MEDIUM | 0.667 | 1.00 | 0.750 |
| 5 | 03 | NO_RECORD | 0 | 0.95 | 0.237 |
| 6 | 02 | NO_RECORD | 0 | 0.93 | 0.233 |
| 7 | 09 | NO_RECORD | 0 | 0.83 | 0.207 |
| 8 | 01 | NO_RECORD | 0 | 0.66 | 0.165 |
| 9 | 06 | NO_RECORD | 0 | 0.46 | 0.115 |

The main effect is inside NO_RECORD. Without terrain these five RW tie at zero. With
terrain, low-lying RW 03 and RW 02 come first. RW 07 and RW 08 tie at 0.750 and keep
their evidence order. A final score is a verification order, not a flood probability.

![Method flow](figures/F3_method_flow.png)

F1/F2/F3 are headless exports of actual results. S1/S2 are genuine Windows UI
screenshots, operated by Claude under Raynald's instructions, reported on 2026-10-13.
The Windows pipeline took 1.72 s with three result tables identical to Phase 4,
according to Raynald. S2 shows the reopened package before the GUI style repair.
The repair restores embedded styles from the final package after Processing's GUI
loader has added the layers; it changes presentation only. Additional years require
resolved source/date/RW evidence and
new input acceptance. The report is `data/processed/results.sanity.json`, with
`result_review = "Accepted by Raynald 2026-10-13"` for this accepted run.

