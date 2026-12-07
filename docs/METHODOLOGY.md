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
  --osm data/raw/osm/corridor_flood_20261207.json ^
  --figure docs/figures/F4_terrain_context.png
```

![Terrain context](figures/F4_terrain_context.png)

## Ciliwung corridor

The lecturer asked for a larger study area: every kelurahan along the Kali Ciliwung. The
corridor stays inside Kota Jakarta Timur, the assignment unit and the PPID recap's area.
`scripts/select_corridor.py` keeps each Jakarta Timur kelurahan whose official polygon lies
within 50 m of the OSM Ciliwung along at least 500 m of river. Ten kelurahan pass: Bidara
Cina and Kampung Melayu (Jatinegara); Bale Kambang, Cawang and Cililitan (Kramat Jati);
Kebon Manggis (Matraman); Baru, Cijantung, Gedong and Kalisari (Pasar Rebo). Together they
cover 1,735 ha and 105 RW. Bali Mester was within 50 m but has only 84 m of river, so the
frontage rule drops it.

`scripts/run_corridor.py` runs the single-kelurahan scripts once per kelurahan, each in its
own data folder set by `KMFLOOD_DATA`, and then merges the ten `rw_priority` layers into
`data/corridor/corridor_results.gpkg` with a corridor-wide `corridor_rank`:

```bat
python-qgis-ltr scripts/select_corridor.py
python-qgis-ltr scripts/run_corridor.py inputs
python-qgis-ltr scripts/run_corridor.py events
python-qgis-ltr scripts/run_corridor.py factors
python-qgis-ltr scripts/run_corridor.py pipeline
python-qgis-ltr scripts/run_corridor.py merge
python-qgis-ltr scripts/render_corridor.py
python scripts/weight_sensitivity.py
```

PPID 2025 has rows for six of the ten kelurahan: Kampung Melayu 28, Bidara Cina 25,
Cawang 24, Cililitan 22, Bale Kambang 9 and Gedong 5. Kebon Manggis, Baru, Cijantung and
Kalisari have none, so all their RW are NO_RECORD. The 85 new rows were transcribed from
the rendered PDF by one model (Claude Opus) and checked cell by cell by another (Claude
Sonnet), at Moses's request. Both checks found 85 matches, no missed rows and no extra
rows. Bidara Cina p.11 NO 4 names no RW, so it stays unverified and uncounted. Gedong p.6
NO 6 lists "Jl. Jembatan 1 RW 5", a street that also appears under Balekambang. The row is
kept as printed and flagged, and it drives several of Gedong's five MEDIUM RW.

## Final score

The class stays the evidence rule. The final score orders RW inside and across classes:

```text
H = 0, 1/3, 2/3, 1 for NO_RECORD, VERIFY, MEDIUM, HIGH
F = share of the RW's area inside OSM RT or RW boundaries tagged flood_prone=yes
T = share of the RW's DEM cells at most 3 m above the nearest Ciliwung level
P = share of the RW's river frontage with an OSM man_made=embankment within 40 m
final_score = 0.6 H + 0.2 F + 0.2 T (1 - r P),   r = EMBANKMENT_REDUCTION = 0
```

The OSM flood-prone tags sit on RT and RW boundary relations together with `flood_depth`,
`flood_duration`, `flood:overflow` and `flood_latest=2014`, which points to a community
mapping project (an inference from the tags). They are evidence that is independent of the
PPID recap. Embankments are OSM `man_made=embankment` ways within 50 m of the Ciliwung.

The weights come from a three-criterion AHP judgment. Direct 2025 records count moderately
more than either the OSM flood tags or the terrain proxy (Saaty value 3), and those two
count equally. The pairwise matrix is perfectly consistent, so the consistency ratio is 0,
and the weights are 0.6, 0.2 and 0.2. No published study gives weights for this combination.
Flood-hazard studies set weights per study and then test them, so `weight_sensitivity.py`
tests 273 weight settings (record weight at least 0.4, embankment reduction 0, 0.5 or 1).
At least 8 of the default top 10 RW stay in the top 10 in 267 of them.

Two checks against the 2025 records decide how the OSM layers enter the score:

| Group | RW with PPID records |
|---|---|
| Flood-prone share at least 0.5 | 11 of 46 (24%) |
| Flood-prone share below 0.5 | 7 of 59 (12%) |
| River-fronting RW, embankment share at least 0.5 | 7 of 23 (30%) |
| River-fronting RW, embankment share below 0.5 | 10 of 28 (36%) |

RW that OSM marks flood-prone are twice as likely to have 2025 records, so F earns its
weight. Embanked and unembanked RW have records at similar rates, and embankments were
probably built where flooding was worst, so the data cannot show how much an embankment
protects. The default reduction r is therefore 0. The embankment share stays in the output,
and EMBANKMENT_REDUCTION lets a user test a protective effect.

| Rank | Kelurahan | RW | Class | H | F | T | P | final_score |
|---|---|---|---|---|---|---|---|---|
| 1 | Kampung Melayu | 04 | HIGH | 1.0 | 0.99 | 1.00 | 1.00 | 0.998 |
| 2 | Cililitan | 07 | HIGH | 1.0 | 1.00 | 0.91 | 0.00 | 0.982 |
| 3 | Bidara Cina | 07 | HIGH | 1.0 | 1.00 | 0.89 | 1.00 | 0.978 |
| 4 | Bidara Cina | 03 | HIGH | 1.0 | 1.00 | 0.89 | 1.00 | 0.978 |
| 5 | Bidara Cina | 11 | HIGH | 1.0 | 0.99 | 0.90 | 0.96 | 0.978 |
| 6 | Kampung Melayu | 05 | HIGH | 1.0 | 0.99 | 0.89 | 1.00 | 0.976 |
| 7 | Cililitan | 06 | HIGH | 1.0 | 1.00 | 0.77 | 0.00 | 0.954 |
| 8 | Bale Kambang | 05 | HIGH | 1.0 | 0.99 | 0.75 | 0.00 | 0.948 |
| 9 | Cawang | 03 | HIGH | 1.0 | 1.00 | 0.54 | 0.00 | 0.908 |
| 10 | Cawang | 05 | HIGH | 1.0 | 1.00 | 0.42 | 0.00 | 0.884 |
| 11 | Cawang | 08 | MEDIUM | 0.667 | 0.99 | 1.00 | 0.00 | 0.798 |
| 12 | Kampung Melayu | 08 | MEDIUM | 0.667 | 0.09 | 1.00 | 1.00 | 0.618 |
| 13 | Kampung Melayu | 07 | MEDIUM | 0.667 | 0.02 | 1.00 | 1.00 | 0.604 |
| 14 | Gedong | 03 | MEDIUM | 0.667 | 0.02 | 0.35 | 0.00 | 0.474 |
| 15 | Gedong | 05 | MEDIUM | 0.667 | 0.02 | 0.16 | 0.00 | 0.436 |

The full table is `data/corridor/corridor_results.csv`. The plugin writes the same score for a
single kelurahan when it receives that kelurahan's factor table. A final score is a
verification order, not a flood probability.

![Corridor final score](figures/F5_corridor_score.png)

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

