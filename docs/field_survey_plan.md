# UTM IARS Field Survey Plan (Outdoor + Indoor) and Post-Survey Roadmap

> **Version**: v1.0 (Standardized Execution Specification)  
> **Project**: SCSE3103 Intelligent Accessibility Route Recommendation System (IARS) — UTM Skudai Campus  
> **Aligned Baseline**: `app/database/schema.sql`, `app/cognitive/rule_engine.py` (R1–R8), `app/cognitive/fuzzy_engine.py` (F1–F12), `app/services/indoor_service.py`, `app/static/js/indoor_survey.js`, `scripts/init_database.py`, and the data/evaluation conventions on `feature/data-evaluation` and `feature/osm-candidates`.  
> **Status Note**: This document is an execution and standardization plan. It contains **no surveyed observations yet**; all sample coordinates, distances, and accessibility properties in the repository remain illustrative until replaced by verified survey data through this workflow.

---

## Contents

1. [Objectives, Scope, and Governance](#1-objectives-scope-and-governance)
2. [Unified Data Contract and Indoor–Outdoor Parity](#2-unified-data-contract-and-indooroutdoor-parity)
3. [Pre-Survey Preparation and Equipment](#3-pre-survey-preparation-and-equipment)
4. [Part A: Outdoor Campus Field Survey SOP](#4-part-a-outdoor-campus-field-survey-sop)
5. [Part B: Indoor 2D Floorplan Field Survey SOP](#5-part-b-indoor-2d-floorplan-field-survey-sop)
6. [Quality Assurance, Cross-Verification, and Field Schedule](#6-quality-assurance-cross-verification-and-field-schedule)
7. [Post-Survey Standardized Roadmap (Phase 1 to Phase 6)](#7-post-survey-standardized-roadmap-phase-1-to-phase-6)
8. [Appendix: Quick-Reference Checklist and Commands](#8-appendix-quick-reference-checklist-and-commands)

---

## 1. Objectives, Scope, and Governance

### 1.1 Survey Objectives

Build a **verified, traceable, A\*-admissible, and accessibility-rigorous** campus pedestrian and building graph for the selected UTM Skudai zone, replacing the illustrative graph (`data/sample/sample_graph.json`) to support:

- **Hard IF-THEN constraints (R1–R8)**: zero-stair routes for wheelchair and stroller users, uncut-kerb exclusion, minimum clear width $\ge 0.815\text{ m}$ (wheelchair R7), maximum slope $\le 8^\circ$ (wheelchair R8), lift availability/operating hours (R6), and blocked walkways (R5).
- **Mamdani fuzzy walkway difficulty (F1–F12)**: slope, narrowest width, surface rating, rain exposure (shelter + wet-slipperiness), and step count for crutch/elderly users.
- **Seamless outdoor + 2D indoor routing**: end-to-end accessible routing across outdoor landmarks and Block N28 / Block N28A interior floors via shared building portals.
- **Reproducible evaluation and ablation**: at least 30 (standard 32) unbiased benchmark queries and a System Usability Scale (SUS) study (target $\ge 68$).

### 1.2 Spatial Scope Tiers (Core vs. Extended)

Both outdoor and indoor geometries are stored in **one unified multigraph**, while evaluation metrics report core outdoor results separately from extended indoor cases:

| Tier | Coverage | Target Area | Governance and Reporting Role |
| --- | --- | --- | --- |
| **Layer 1: Core Outdoor Zone (Required)** | Selected UTM Skudai study zone | All pedestrian links among the 5 landmarks: **Block N28, Block N28A, Block N24, Nasi Kandar Osman, and UTM Digital (D07 CICT)** | Primary course scope (`docs/requirements.md`); used for the main 32-query benchmark and outdoor ground-truth walkthrough |
| **Layer 2: Extended 2D Indoor Zone (`prototype/indoor-2d`)** | Faculty of Computing buildings | **Block N28 (Aras 1–5)** and **Block N28A (Aras 1–5)** across the 10 floorplan images (`n28_aras1..5.png`, `n28a_aras1..5.png`), using backbone-level granularity aligned with outdoor | Supported by manual floor switching (`Aras 1–5`) and `/indoor-survey`; team to formally confirm merging into `main` during Phase 2 and update scope notes in `README.md` / `docs/requirements.md` |

> **Scope boundaries**: Background GPS tracking, automatic live rerouting, turn-by-turn voice navigation, vehicle/bus routing, and real-time indoor positioning (Wi-Fi/BLE) remain excluded.

### 1.3 Team Roles and Anonymous Surveyor Codes

| Surveyor Code | Owner (`docs/architecture.md`) | Field Survey Responsibilities | Post-Survey Lead Responsibilities |
| --- | --- | --- | --- |
| `S1` | Member 1 — Cognitive Engine (`app/cognitive/`) | Cross-check critical slopes, kerbs, stairs, and surface/fuzzy calibrations | Fuzzy threshold calibration, rule alignment, evaluation adapter |
| `S2` | Member 2 — Backend & SQLite (`app/api/`, `app/database/`, `app/services/`) | Verify building frames, lift operating hours, and shared portal coordinates | Schema/importer updates, SQLite ingestion, API & admin integration |
| `S3` | Member 3 — Frontend & PWA (`app/templates/`, `app/static/`) | Verify recognizable landmark names and on-device mobile usability | F1–F11 fixes, PWA implementation, geolocation & UI integration |
| `S4` | Member 4 — Data & Evaluation (`data/`, `scripts/`, `evaluation/`) | **Survey Coordinator & QA Lead**: consolidate CSVs and manage cross-checks | Validation/merge pipeline upgrade, benchmark/ablation, SUS study |

> **Anonymization rule**: Record only `S1`, `S2`, `S3`, or `S4` in the `surveyor` column. Never put real names, student IDs, phone numbers, or emails into any CSV or repository file.

### 1.4 Ethics, Privacy, and Repository Hygiene

1. **No identifiable people in photos**: Photograph only physical infrastructure (walkways, stairs, ramps, kerbs, lift notice boards). Keep raw field photos in a local team archive outside the Git repository unless explicitly anonymized.
2. **No personal location history**: Use phone GPS only to read static node coordinates on site; never persist or upload user tracking logs.
3. **Preserve OSM attribution**: Retain `source=osm`, `osm_ref`, and `ATTRIBUTION.md` (ODbL 1.0) whenever OSM-derived candidates are included.
4. **Repository language & local reference boundaries**: Keep all GitHub-tracked documentation and code in **English**. Never stage, commit, or upload the local root proposal PDF or leak personal details from it.

---

## 2. Unified Data Contract and Indoor–Outdoor Parity

### 2.1 Five Cross-Branch Discrepancies to Freeze Before Survey

Auditing `prototype/indoor-2d`, `origin/feature/data-evaluation`, and `origin/feature/osm-candidates` revealed 5 discrepancies that must be frozen under one contract before ingestion:

| # | Discrepancy | Current Mismatch | Standardized Resolution (Single Source of Truth) |
| --- | --- | --- | --- |
| 1 | **Missing edge columns in outdoor tools** | `fields.json` (v0.1.0) and `graph_builder.html` omit `edge_type`, `kerb`, `slippery_when_wet`, `shared_with_vehicles`, `open_hours`, `in_service`, `is_blocked`, and `waypoints_json` | Include all 26 columns in **Unified `edges.csv` v1.0**, matching `app/database/schema.sql` and `scripts/init_database.py` so R2/R4/R5/R6 and fuzzy rain exposure work reliably |
| 2 | **Missing node & building columns** | `fields.json` omits `nodes.level / indoor_x / indoor_y`, `node_type='level'`, and `buildings.description / step_free_entrance_ids / accessible_toilet / facilities` | Include all 14 columns in `nodes.csv` and 16 columns in `buildings.csv` (outdoor rows leave `indoor_x/indoor_y` blank and set `level=0`) |
| 3 | **Shared portal coordinate drift** | Starter coordinates for `N28_BRIDGE` and `N28A_L2` in `graph_builder.html` differ slightly from `indoor_service.py` and `sample_graph.json` | Lock Section 2.2 Portal Registry as the single coordinate baseline; any on-site correction updates both outdoor tables and `indoor_service.py` / `indoor_survey.js` together |
| 4 | **ID collision risk** | Outdoor `graph_builder.html` defaults to `E01..` / `J01..`, which can collide across merged files | Enforce symmetric, non-colliding ID prefixes (`OUT_*` / `OSM_*` vs `IN_<BLDG>_*` and `<BLDG>_L<n>_*`) in Section 2.4 |
| 5 | **Evaluation vs. cognitive thresholds & IDs** | Backend uses `crutch`/`pedestrian` and `DATA_STALE_DAYS = 183`; `barrier_definition.json` uses `crutch_elderly`/`regular`, `stale_days = 180`, and placeholder `4.8°` / `0.9 m` vs R7 `0.815 m` / R8 `8°` | Standardize profile IDs to **`wheelchair`, `crutch`, `stroller`, `pedestrian`** and `stale_days = 183`; finalize `barrier_definition.json` jointly with Member 1 in Phase 2 citing ADA 2010 / MS 1184 |

### 2.2 Shared Outdoor ↔ Indoor Portal Registry

These nodes stitch the outdoor campus graph to the 2D indoor floorplans. When outdoor and indoor CSVs are merged, each shared portal must keep its exact `node_id` and exist as **one unified node record**:

| `node_id` | Building | `level` | Baseline WGS84 `(lat, lon)` | Floorplan `(indoor_x, indoor_y)` | On-Site Verification Requirement |
| --- | --- | --- | --- | --- | --- |
| `N28_ENT` | `N28` | `1` | `1.563941, 103.638064` | `(1015.0, 355.0)` | N28 Aras 1 main foyer entrance (between Twin Lifts, Grand Stairs, Surau); verify alignment |
| `N28_BRIDGE` | `N28` | `1` | `1.564330, 103.637878` | `(480.0, 352.0)` | N28 Aras 1 portal to connecting bridge toward N28A; verify exact GPS & pixel position |
| `N28A_ENT` | `N28A` | `1` | `1.564727, 103.637297` | `(758.0, 362.0)` | N28A Aras 1 main entrance (outer edge of symmetrical stairs); verify step-free alternative |
| `N28A_L2` | `N28A` | `2` | `1.564685, 103.637470` | `(962.0, 252.0)` | N28A Aras 2 bridge landing; verify door width, threshold/kerb, and slope |
| `N28_ENT_L3` *(if present)* | `N28` | `3` | *measure on site* | *mark on `n28_aras3.png`* | If N28 Aras 3 has a direct hillside outdoor entrance, register with this ID (`indoor_service.py` supports multi-floor entrances) |
| `N24_ENT` | `N24` | `0` | `1.562968, 103.639172` *(est.)* | blank (outdoor only) | Measure exact main entrance and any step-free side entrance (`N24_ENT_2` if needed) |
| `OSMAN_ENT` | `OSMAN` | `0` | `1.562668, 103.639947` *(est.)* | blank (outdoor only) | Measure exact Nasi Kandar Osman entrance coordinates, steps, and kerbs |
| `UTM_DIGITAL_ENT` | `UTM_DIGITAL` | `0` | `1.562515, 103.638907` *(est.)* | blank (outdoor only) | Measure exact UTM Digital (D07 CICT) main and ramp entrance coordinates |

### 2.3 Indoor–Outdoor Parity Standard (Keep Indoor Aligned with Outdoor)

Indoor and outdoor nodes and edges must **not diverge significantly** in structure, naming style, or granularity. Follow this parity baseline:

| Parity Dimension | Outdoor Standard | Indoor Standard (N28 & N28A) | Only Permitted Differences |
| --- | --- | --- | --- |
| **CSV Schema & Enums** | Full `nodes.csv` (14 cols) + `edges.csv` (26 cols) | **100% identical headers & enums**, validated and imported by the same pipeline | Outdoor leaves `indoor_x/indoor_y` blank (`level=0`); indoor leaves `waypoints_json` blank (`level=1..5`) |
| **Accessibility Measurement** | Measure `stairs`, `ramp`, `slope_deg`, `width_m`, `surface`, `kerb`, `covered`, `slippery_when_wet`, `obstacles`, `open_hours`, `in_service`, `is_blocked` | **Exact same measurement definitions and thresholds** | Indoor typically has `covered=yes` and `shared_with_vehicles=no` (semi-open bridges recorded as `partial`) |
| **Graph Scale (~1:1 Balance)** | **~30–45 nodes, ~40–60 edges** | **~35–55 nodes, ~45–70 edges** (~18–28 nodes and ~22–35 edges per building) | Cap each indoor floor to **4–6 backbone nodes**; never explode into hundreds of per-room/doorway micro-nodes |
| **Segment Granularity** | Backbone walkway segments (~15–80 m), split only at junctions or attribute changes | Backbone corridor/vertical segments (~10–40 m), split only at main turns, shafts, or barrier changes | Do **not** add 1–2 m stub edges from corridor into every individual room door |
| **Node Types & IDs** | `entrance` / `junction` / `building`; prefixes `OUT_J01`, `OUT_E01` (or `OSM_E001`) | `entrance` / `junction` / `level`; prefixes `<BLDG>_L<n>_<ROLE>_<nn>`, `IN_<BLDG>_E01` | Lightweight `OUT_` / `IN_` prefixes solely to prevent merge collisions |

### 2.4 Global ID Naming Convention

- **Building IDs**: fixed uppercase — `N28`, `N28A`, `N24`, `OSMAN`, `UTM_DIGITAL`.
- **Outdoor Node IDs**:
  - Building entrances: `<BLDG>_ENT`, `<BLDG>_ENT_SIDE`, `<BLDG>_ENT_L3`
  - Named landmarks / outdoor junctions: `PARK_N28`, `OUT_J01`, `OUT_J02`, … (preserve `OSM<id>` if reusing OSM nodes)
- **Outdoor Edge IDs**:
  - Newly surveyed outdoor edges: `OUT_E01`, `OUT_E02`, …; parallel edges add functional suffixes (`OUT_E01_STAIRS`, `OUT_E01_RAMP`, `OUT_E01_ROAD`).
  - Reused filtered OSM edges: `OSM_E001`, … (retain `osm_ref`).
- **Indoor Node IDs** (directly compatible with `/indoor-survey`):
  - Pattern: `<BLDG>_L<floor>_<ROLE>_<NN>`
  - Examples: `N28_L1_CORR_01` (corridor junction), `N28_L1_LIFT_01` (main lift landing), `N28_L1_STAIRS_01` (main stair landing), `N28_L1_RAMP_01` (indoor ramp landing), `N28_L2_ROOM_01` (representative wing / key facility).
- **Indoor Edge IDs**:
  - Same-floor corridors: `IN_N28_E01`, `IN_N28A_E01`, …
  - Cross-floor vertical connectors: `IN_N28_V01`, … (or `IN_N28_LIFT_L1L2`, `IN_N28_STAIRS_L1L2`).
- **Bidirectional convention**: Record each undirected segment **once** in CSV. `scripts/init_database.py --csv-dir` automatically generates the symmetric `<edge_id>_REV` reverse edge (and reverses `waypoints_json`). Use `--directed-only` or explicit pairs only for strictly one-way access.

### 2.5 Unified Three-Table Data Dictionary (Unified CSV Contract v1.0)

> **Non-Negotiable Data Rules**:
> 1. **Blank = `unknown`**: Leave any unmeasured or unverified cell blank. Never guess numbers, and never enter `no` for stairs or kerbs you did not physically inspect.
> 2. **A\* Admissibility**: `distance_m` must be $\ge \text{Haversine}(u, v)$. `scripts/init_database.py` adjusts shortfalls $\le 0.5\text{ m}$ up to straight-line distance and rejects shortfalls $> 0.5\text{ m}$.
> 3. **Hidden Transit Junctions**: For pure routing corners/junctions that should not clutter the planner dropdown, set `node_type=junction` and `name == node_id` (in `/indoor-survey`, uncheck *Selectable as Start/Destination*).

#### Table 1: `buildings.csv` (16 columns)

| Column | Required | Type / Valid Values | Collection Notes & System Role |
| --- | :---: | --- | --- |
| `building_id` | Yes | `N28`, `N28A`, `N24`, `OSMAN`, `UTM_DIGITAL` | Primary key |
| `name` | Yes | text | Display name (e.g. `Block N28 (Faculty of Computing)`) |
| `description` | Rec. | text | Concise building summary (addresses F4 landmark clarity) |
| `entrance_node_ids` | Yes | `;`-separated `node_id` list | **Place main entrance first** (default resolution for building IDs) |
| `step_free_entrance_ids` | Yes | `;`-separated `node_id` list | Entrances verified to have no steps and no uncut kerbs |
| `lift_available` | Yes | `yes` / `no` / `unknown` | Public/student passenger lift availability |
| `lift_open`, `lift_close` | If lift=`yes` | `HH:MM` (24-hour) | Posted lift hours (e.g. `07:30`, `22:00`); note source |
| `lift_days` | If lift=`yes` | `daily` / `Mon-Fri` / `Sun-Thu` | Confirm Johor/UTM weekday vs. weekend operating schedule |
| `ramp_locations` | Rec. | text or `;`-separated IDs | Location of entrance and perimeter ramps |
| `accessible_toilet` | Yes | `yes` / `no` / `unknown` | OKU accessible toilet availability (note floor in `notes`) |
| `facilities` | Opt. | `;`-separated text | Key amenities (e.g. `Surau;Lecture Halls;Labs;OKU Toilet`) |
| `source` | Yes | `field_survey` / `osm` | Provenance |
| `observed_date` | Yes | `YYYY-MM-DD` | Survey date (`> 183` days triggers stale-data warning) |
| `verification_status` | Yes | `unverified` / `verified` / `disputed` | `unverified` on first pass; `verified` after independent cross-check |
| `notes` | Opt. | text | Record source of lift hours (e.g. posted lobby sign / security) |

#### Table 2: `nodes.csv` (14 columns)

| Column | Required | Type / Valid Values | Collection Notes & System Role |
| --- | :---: | --- | --- |
| `node_id` | Yes | unique text | Follow Section 2.4 namespace |
| `name` | Yes | text | Clear label for destinations; identical to `node_id` for hidden transit junctions |
| `node_type` | Yes | `building` / `entrance` / `junction` / `level` | `entrance` for portals, `level` for selectable indoor hubs, `junction` for turns/landings |
| `building_id` | If indoor/portal | `buildings.building_id` or blank | Required for all indoor nodes and building entrances |
| `level` | Yes | integer (`0` outdoor ground, `1`–`5` indoor) | Maps to `Aras 1–5`; drives cross-floor transition instructions |
| `lat`, `lon` | Yes | WGS84 decimal degrees (6 decimals) | Outdoor: GPS + satellite refinement; Indoor: auto-projected by `/indoor-survey` |
| `indoor_x`, `indoor_y` | If indoor | pixels $\ge 0$ (blank for outdoor) | N28: `0..1344 x 0..756`; N28A: `0..1152 x 0..864` |
| `source` | Yes | `field_survey` / `osm` | Use `osm` only for unedited OSM coordinates |
| `osm_ref` | If OSM | e.g. `node/123456` | Provenance reference |
| `observed_date` | Yes | `YYYY-MM-DD` | Observation date |
| `verification_status` | Yes | `unverified` / `verified` / `disputed` | Cross-verification state |
| `notes` | Opt. | text | Role tags (`[lift]`/`[stairs]`/`[ramp]`), wing/room summary |

#### Table 3: `edges.csv` (26 columns)

| Column | Required | Type / Valid Values | Engine Logic Driven |
| --- | :---: | --- | --- |
| `edge_id`, `from_node`, `to_node` | Yes | unique ID / node IDs | Parallel edges between the same endpoints are supported (e.g. stairs + ramp/lift) |
| `edge_type` | Yes | `walkway` / `ramp` / `stairs` / `bridge` / `lift` / `corridor` / `road` | Drives lift backup routes, indoor floor transitions, and map styling |
| `distance_m` | Yes | float $> 0$ (metres, 1 decimal) | Base A\* cost (`distance_m * fuzzy_factor`); must be $\ge$ straight-line distance |
| `stairs` | Core | `yes` / `no` / blank (`unknown`) | **Hard rules R1 (wheelchair) / R3 (stroller)** |
| `stair_count` | If `stairs=yes` | integer $\ge 0$ | **Fuzzy rules F9/F10 (crutch/elderly)** and R1/R3 |
| `ramp` | Core | `yes` / `no` / blank (`unknown`) | Marks ramp-assisted level changes |
| `slope_deg` | Core | float `0`–`45` (absolute degrees, 1 decimal) | **Hard rule R8 (wheelchair $>8^\circ$)** + **Fuzzy F1–F4, F8** |
| `width_m` | Core | float `0.3`–`50.0` (narrowest clear width, `0.01 m`) | **Hard rule R7 (wheelchair $<0.815\text{ m}$)** + **Fuzzy F1, F2, F5** |
| `surface` | Core | `smooth_paved` / `tiles` / `rough_paved` / `gravel` / `grass` / `dirt` / blank | Auto-mapped to `surface_score` (`1 / 3 / 6 / 9`), driving **Fuzzy F1–F2, F4, F6–F7, F11–F12** |
| `kerb` | Core | `none` / `cut` / `uncut` / blank (`unknown`) | **Hard rules R2 (wheelchair) / R4 (stroller)** (`uncut` excluded) |
| `covered` | Core | `yes` / `partial` / `no` / blank (`unknown`) | Rain exposure `cover_level` (`1.0 / 0.5 / 0.0`), driving **Fuzzy F1, F7, F8, F12** |
| `slippery_when_wet` | Core | `yes` / `no` / blank (`unknown`) | Raises rain exposure to $\ge 0.5$ when `yes` |
| `obstacles` | Rec. | `none` (verified clear) or brief text; blank=`unknown` | Evaluation barrier count (`barrier_definition.json`) |
| `shared_with_vehicles` | Core | `yes` / `no` | Flags pedestrian routes on roads/parking lots without footpaths |
| `open_hours` | If restricted/lift | `HH:MM-HH:MM` (supports overnight) or blank | **Hard rule R6** (all profiles) |
| `in_service` | Yes | `yes` / `no` (default `yes`) | **Hard rule R6** (`no` excludes broken lifts/facilities for all profiles) |
| `is_blocked` | Yes | `yes` / `no` (default `no`) | **Hard rule R5** (`yes` excludes construction/flooding/locked paths) |
| `waypoints_json` | Curved outdoor | JSON `[[lat,lon], ...]` (Leaflet order!) | Optional intermediate vertices for curved outdoor roads/paths (blank for indoor) |
| `source`, `osm_ref`, `observed_date`, `verification_status`, `surveyor`, `notes` | Provenance | See Table 2; `surveyor` in `S1`–`S4` | `disputed` blocks wheelchair edges; `observed_date > 183 d` triggers staleness warning |

---

## 3. Pre-Survey Preparation and Equipment

### 3.1 Field Kit (One Set per 2-Person Pair)

| Item | Specification | Calibration & Usage Notes |
| --- | --- | --- |
| **Measuring tape** | 3 m or 5 m steel tape | Measure narrowest clear width (`width_m`) including doors, lift openings, poles, bins, and parked motorbikes; record to `0.01 m` in the `0.75–0.95 m` critical band |
| **Inclinometer** | Smartphone inclinometer app (*Phyphox*, *Clinometer*, or iOS Measure) + optional 1 m spirit level & ruler | Zero-calibrate on a flat horizontal surface beforehand; place phone against a rigid straight edge/clipboard on the walkway. Spirit-level formula: $\theta = \arctan(\text{rise}/\text{run})$ |
| **Distance tool** | Measuring wheel, calibrated pace length, or tape | Calibrate 20-pace stride on flat ground before starting ($<5\%$ error); use tape or counted floor tiles (e.g. 60 cm tiles) on short/indoor segments |
| **Digital devices** | Charged phones + power bank + 1 laptop/tablet | Outdoor: `survey_map.html`, `graph_builder.html`, or Unified CSV v1.0 spreadsheet; Indoor: local Flask `/indoor-survey` |
| **Paper backup** | Printed outdoor satellite reference map + N28/N28A floorplans + marker + umbrella | Fallback for screen glare, low battery, or weak mobile signal |

### 3.2 Software Readiness and 15-Minute Pilot Calibration

1. **Outdoor reference**: Prepare `survey_map.html` / `graph_builder.html` from `origin/feature/osm-candidates` alongside a Unified CSV v1.0 entry sheet (ensuring `kerb`, `slippery_when_wet`, `edge_type`, `shared_with_vehicles`, `open_hours`, `in_service`, `is_blocked`, `waypoints_json` are not missed).
2. **Indoor survey server**: Launch Flask on the team laptop and confirm `/indoor-survey` loads all 10 floorplans cleanly (internet access required for Leaflet unpkg CDN):
   ```powershell
   .\.venv\Scripts\python.exe -m flask --app run run --debug --host 0.0.0.0 --port 5000
   ```
   Access locally at `http://127.0.0.1:5000/indoor-survey`, or from phones on the same hotspot at `http://<laptop-lan-ip>:5000/indoor-survey`.
3. **15-minute joint pilot calibration**: All 4 members jointly measure 2 segments outside N28 main entrance (stairs `E1` and parking slope road `E2`) to align inclinometer reading technique, narrowest-point selection, rain-shelter judgement, and surface classification within $\le 1.0^\circ$ slope and $\le 0.05\text{ m}$ width variance.

---

## 4. Part A: Outdoor Campus Field Survey SOP

### 4.1 Outdoor Survey Zones (Target: ~30–45 Nodes, ~40–60 Edges)

| Zone | Geographic Area | Priority Features & Checks | Assigned Pair |
| --- | --- | --- | --- |
| **Zone O1** | **N28 ↔ N28A Perimeter** | ① Parallel edges between `N28_ENT` and `PARK_N28` (outdoor stairs vs. vehicle slope road — verify whether slope exceeds R8 $8^\circ$); ② N28–N28A covered bridge (side rain exposure, width, thresholds); ③ N28A entrance steps & step-free alternative; ④ check for N28 Aras 3 hillside/rear entrances | Group A (`S1 + S2`) |
| **Zone O2** | **N28 ↔ N24 Links** | Covered walkways, open footpaths, road crossings (`cut` vs. `uncut` kerbs), bottlenecks from parked vehicles or fixtures | Group A (`S1 + S2`) |
| **Zone O3** | **N24 ↔ Nasi Kandar Osman** | Exact `N24_ENT` and `OSMAN_ENT` coordinates, entrance steps/ramps, drainage grates, uncut kerbs, exposed segments | Group B (`S3 + S4`) |
| **Zone O4** | **N24 / N28 ↔ UTM Digital (D07 CICT)** | Exact `UTM_DIGITAL_ENT` and ramp entrance, sustained slopes, wet-slippery tiles or ponding zones, lift hours | Group B (`S3 + S4`) |

### 4.2 Outdoor Segmentation Rules

Split a walkway into separate edges (inserting `OUT_Jxx`) only when needed:
1. At intersections/forks or building entrances.
2. At level-change transitions (flat path to stairs, ramp, or bridge); record parallel alternatives (e.g. stairs beside a ramp) as **two separate edges** sharing the same endpoints.
3. At major accessibility changes: slope jump $> 2^\circ$, width narrowing below `1.0 m`, cover change (`yes` ↔ `partial` ↔ `no`), or surface category change.
4. On very long uniform paths ($> 80\text{–}100\text{ m}$) for clearer reporting and rain-coverage granularity.

### 4.3 Outdoor Field Measurement Rules

| Attribute | Field Procedure | Critical Thresholds & Pitfalls |
| --- | --- | --- |
| **Coordinates `(lat, lon)`** | Stand at path/entrance center, wait 10–15 s for GPS stabilization, then refine pin on satellite imagery | Do not log drifted GPS under deep overhangs; keep shared portals aligned with Section 2.2 |
| **Curved `waypoints_json`** | Pick 2–6 intermediate `[lat, lon]` vertices along curved roads/walkways in `from -> to` order | Must use **`[lat, lon]`** (Leaflet order); `distance_m` must reflect the walked polyline length |
| **`stairs` / `stair_count`** | Walk the entire segment; even **1 single step** counts as `stairs=yes, stair_count=1` | Do not miss 1–2 low steps at doorways or bridge landings; write `no` only after walking it |
| **`kerb`** | `none` (flush), `cut` (dropped kerb $\le 2\text{ cm}$ lip), `uncut` (vertical kerb without ramp) | **`uncut` triggers R2/R4 hard exclusion** for wheelchair and stroller |
| **`slope_deg`** | Measure steepest sustained stretch (1–2 m) twice, take average, record absolute degrees | Triple-check and photograph any reading in **`4.0°–5.5°`** (ramp norm) or **`7.0°–9.0°`** (R8 $8^\circ$ boundary) |
| **`width_m`** | Measure **narrowest clear width** along the whole segment (accounting for bins, poles, fixed planters, recurring parked motorbikes) | Record to `0.01 m` in **`0.75–0.95 m`** (R7 `0.815 m` hard limit & `0.9 m` fuzzy boundary) |
| **`surface`** | Map strictly to: `smooth_paved` (1), `tiles` (3), `rough_paved` (6), `gravel` / `grass` / `dirt` (9) | Never invent non-enum strings (e.g. `asphalt`, `concrete`) |
| **`covered`** | Judge against tropical wind-driven rain: `yes` (continuous wide shelter), `partial` (narrow roof, open sides, or gaps), `no` (exposed) | Open-sided elevated bridges (e.g. N28↔N28A) should normally be verified as `partial` |
| **`slippery_when_wet`** | `yes` for glossy tiles, mossy concrete, or smooth metal plates/grates; `no` for textured/rough paving | Directly sets rain fuzzy exposure $\ge 0.5$ |
| **`shared_with_vehicles` & `obstacles`** | `shared_with_vehicles=yes` if pedestrians walk on carriageway/parking asphalt; `obstacles=none` only when inspected and clear | Blank `obstacles` means unchecked (`unknown`), not clear |

### 4.4 Building Frame Checklist (All 5 Buildings)

For each of `N28`, `N28A`, `N24`, `OSMAN`, and `UTM_DIGITAL`:
- [ ] Record all public entrance IDs (`entrance_node_ids`, main entrance first) and verified step-free entrances (`step_free_entrance_ids`).
- [ ] Verify `lift_available`, current working status, and posted `lift_open` / `lift_close` / `lift_days` (record information source in `notes`).
- [ ] Document `ramp_locations`, `accessible_toilet` (plus floor in `notes`), and key `facilities`.

---

## 5. Part B: Indoor 2D Floorplan Field Survey SOP

> **Scope**: Block N28 (`Aras 1–5`) and Block N28A (`Aras 1–5`) — 10 floors total.  
> **Target Scale (Parity with Outdoor)**: **~35–55 nodes, ~45–70 edges total** (~4–6 backbone nodes per floor).  
> **Tool**: Built-in `/indoor-survey` page (`app/templates/indoor_survey.html` + `app/static/js/indoor_survey.js`), exporting Unified CSV v1.0 tables directly compatible with `scripts/init_database.py --csv-dir`.

### 5.1 Indoor Coordinate System and A\* Admissibility

- Floorplan `L.CRS.Simple` pixel bounds:
  - **Block N28**: `1344 x 756 px` (~`0.090 m/px`), anchored at `N28_ENT (1015, 355)` and `N28_BRIDGE (480, 352)`.
  - **Block N28A**: `1152 x 864 px` (~`0.085 m/px`), anchored at `N28A_ENT (758, 362)` and `N28A_L2 (962, 252)`.
- `/indoor-survey` uses a **2-anchor 2D similarity transform (`projectIndoorToWgs84`)** to automatically derive admissible WGS84 `(lat, lon)` inside each building's real OSM footprint.
- **Surveyor rule**: Do not manually edit projected indoor `lat`/`lon` (except when correcting the shared portal anchors in Section 2.2); focus on accurate floorplan pin placement and physically measured `distance_m`.

### 5.2 Four-Step Indoor Backbone Workflow

#### Step 0: Verify Building Portals (10 min per building)

1. Stand physically at `N28_ENT`, `N28_BRIDGE`, `N28A_ENT`, and `N28A_L2` and confirm each pre-seeded pin matches the floorplan layout.
2. Check for any additional outdoor-to-indoor entrances (especially **N28 Aras 3 hillside access** or step-free side ramps); if present, place an `Entrance / Portal` node and coordinate the exact ID with the outdoor team.

#### Step 1: Model Main Vertical Shafts First (Lifts / Main Stairs / Indoor Ramps)

1. **Maintain outdoor-level backbone granularity**: Record only the **primary passenger lift bank (1 shaft)**, **1–2 main public staircases**, and any indoor accessibility ramps per building. Do not map locked or secondary fire-escape stairwells.
2. Place landings on `Aras 1`, then verify physically:
   - **Operational status (`in_service`)**: Press call buttons to verify every lift works (specifically re-verify **N28A's lift**, previously reported inoperable on 2026-12-17; if still broken, mark `in_service=no` with date and signage note).
   - **Floors served & access control**: Confirm which floors (`Aras 1–5`) each lift serves and whether any floor requires card access.
   - **Clear door opening width (`width_m`)**: Tape-measure open lift doors (often `0.80–0.90 m`, directly affecting R7 `0.815 m`!).
   - **Operating hours (`open_hours`)**: Record posted lift schedule (e.g. `07:30-22:00`).
3. Use **1-Click Vertical Shaft Cloning** across served floors and align pins using the **`L±1` Ghost Overlay**.
4. **Vertical edge defaults & counts**:
   - **Lift (`edge_type=lift`)**: `distance_m` ~ `4.0 m` per floor (must remain $\ge$ straight-line distance), `stairs=no, slope_deg=0, covered=yes`.
   - **Stairs (`edge_type=stairs`)**: Physically count **total steps per floor (`stair_count`)** across all flights (typically 18–26), `distance_m` ~ `7–10 m` per floor, `stairs=yes, covered=yes`.

#### Step 2: Connect Main Corridor Backbone (Strict Cap: 4–6 Nodes per Floor)

Walk `Aras 1` through `Aras 5` in each block:
1. Place `Corridor Turn` nodes only at major corridor forks, sharp turns, or barrier transitions (typically 1–2 per floor). Keep *Selectable as Start/Destination* **unchecked** so transit junctions stay hidden from planner dropdowns.
2. Connect portals, vertical landings, and corridor junctions using edges (~10–40 m backbone segments) measured with the **exact same criteria as outdoor edges**:
   - `distance_m`: measured via wheel, calibrated stride, or tile count.
   - `width_m`: narrowest clear bottleneck (half-locked double glass doors, fire-door frames, hallway benches/cabinets).
   - `slope_deg` / `stairs` / `ramp`: isolate any 1–3 indoor steps or short internal ramps as separate edges.
   - `kerb`: record doorway thresholds $> 2\text{ cm}$ without bevels as `kerb=uncut` (flush as `none`).
   - `slippery_when_wet`: flag smooth lobby/corridor tiles exposed to tracked-in rain near entrances, bridges, or washrooms as `yes`.

#### Step 3: Add Key Destinations by Wing/Zone Aggregation (No Per-Room Sprawl)

To keep indoor density aligned (~1:1) with outdoor density, add only **1–3 selectable destinations per floor** directly on the corridor backbone (**no 1–2 m doorway stub edges**; check *Selectable as Start/Destination* -> `node_type=level`):

| Priority | Indoor Facility Category | Granularity Rule (Parity with Outdoor) | Naming Examples |
| --- | --- | --- | --- |
| **P0 (Required Landmarks)** | All entrances & bridge portals, Faculty General Office (Pejabat Am), Surau, OKU Accessible Toilet, main lecture theatre/hall | Individual backbone nodes (~5–8 core hubs per building) | `Pejabat Am FC (N28 L2)`, `OKU Toilet (N28 L1)`, `Surau (N28 L1)` |
| **P1 (Aggregated Wings)** | Classroom blocks (BK rooms), teaching laboratory corridors (Makmal/Lab), upper-floor lecturer offices | **Aggregate rooms along the same corridor into 1 representative wing node**; list room ranges in `notes` | `BK Lecture Wing (N28 L2)`, `Teaching Labs East (N28A L3)`, `Lecturer Wing (N28 L4)` |
| **Excluded from Node Graph** | Individual staff offices, utility/storage rooms, locked plant rooms, individual small classrooms | Do not create individual nodes or stub edges | — |

### 5.3 Parallel Indoor Division and Merge Protocol

| Surveyor | Assigned Floors | Backup File Naming |
| --- | --- | --- |
| `S1` | Block N28: `Aras 1–3` (incl. `N28_ENT`, `N28_BRIDGE`, Aras 3 hillside check) | `indoor_N28_L1-L3_S1_YYYYMMDD.json` |
| `S2` | Block N28: `Aras 4–5` (aligned to `S1` vertical shaft node IDs) | `indoor_N28_L4-L5_S2_YYYYMMDD.json` |
| `S3` | Block N28A: `Aras 1–3` (incl. `N28A_ENT`, `N28A_L2`, lift status verification) | `indoor_N28A_L1-L3_S3_YYYYMMDD.json` |
| `S4` | Block N28A: `Aras 4–5` + final JSON merge & built-in audit | `indoor_N28A_L4-L5_S4_YYYYMMDD.json` |

**Merge & Audit Steps**:
1. Click **Save JSON** after completing every floor (protects against browser `localStorage` loss).
2. Load the base draft in `/indoor-survey`, then **Merge JSON** for the remaining 3 teammates' files.
3. Verify floor-seam vertical edges (`Aras 3 <-> Aras 4`) are linked with zero orphan nodes.
4. Run the built-in **Accessibility & Admissibility Audit**: resolve all admissibility errors and confirm step-free wheelchair reachability (documenting any genuine physical barriers such as an out-of-service lift in `notes`).
5. Export indoor `buildings.csv`, `nodes.csv`, `edges.csv` + merged JSON into `data/raw/survey/indoor/`.

---

## 6. Quality Assurance, Cross-Verification, and Field Schedule

### 6.1 Recommended 2-Day Field Schedule

| Slot | Duration | Team | Deliverables |
| --- | --- | --- | --- |
| **Day 0: Prep** | 1.0 h | All | Freeze Unified CSV v1.0 sheet, test `/indoor-survey`, run 15-min pilot calibration outside N28 |
| **Day 1 AM: Outdoor Pass 1** | 2.5 h | Group A (`S1+S2`), Group B (`S3+S4`) | Complete Zones O1–O4, curved `waypoints_json`, and all 5 building frames (`unverified`) |
| **Day 1 PM: Indoor Pass 1** | 1.5–2.0 h | 4-way parallel by floors | Complete N28 & N28A (`Aras 1–5`) backbone shafts, corridors, and aggregated wings; merge JSON & export draft CSVs |
| **Day 2 AM: Cross-Verification** | 1.5 h | **Swapped pairs** | Independently re-check 100% high-risk edges/portals + $\ge 30\%$ normal edges; promote to `verified` or flag `disputed` |
| **Day 2 PM: Merge & Smoke Test** | 2.0 h | `S4` + `S2` | Merge outdoor + indoor CSVs, pass `validate_data.py` & `init_database.py`, run end-to-end web route smoke test |

### 6.2 Independent Cross-Verification Protocol

- **100% mandatory second-surveyor re-check**:
  1. All 5 building entrance coordinates, `step_free_entrance_ids`, and lift status/hours.
  2. Every edge with `stairs=yes`, `kerb=uncut`, `is_blocked=yes`, or `in_service=no`.
  3. Every threshold-critical edge: `slope_deg >= 4.0°` (especially `7.0°–9.0°`) or `width_m <= 1.00 m` (especially `0.75–0.95 m`).
  4. All indoor vertical lift/stair edges and the N28↔N28A bridge.
- **Random audit**: At least **30%** of remaining standard flat walkways and corridors.
- **Resolution rules**:
  - Categorical fields match AND $|\Delta \text{slope}| \le 1.0^\circ$, $|\Delta \text{width}| \le 0.05\text{ m}$, $|\Delta \text{distance}| \le 10\%$ → set **`verified`** (average numeric readings).
  - Outside tolerance → joint re-measurement on site. If resolved → **`verified`**; if genuinely unstable/ambiguous (e.g. recurring temporary obstructions or inconsistent door locking) → mark **`disputed`** with explanation in `notes` (wheelchair mode will conservatively exclude it).

### 6.3 Survey Exit Criteria (Definition of Done)

1. **Connectivity & Indoor–Outdoor Parity**: All 5 outdoor landmarks are mutually connected; N28 & N28A `Aras 1–5` connect cleanly through shared portals (`N28_ENT`, `N28_BRIDGE`, `N28A_ENT`, `N28A_L2`) with zero coordinate/ID mismatch; identical CSV headers; balanced scale (~30–45 outdoor nodes / ~40–60 edges vs. ~35–55 indoor nodes / ~45–70 edges).
2. **Attribute Completeness**: $\ge 95\%$ (target 100%) on the 5 core attributes (`stairs`, `ramp`, `slope_deg`, `width_m`, `covered`) and $\ge 95\%$ on safety extensions (`kerb`, `slippery_when_wet`, `edge_type`, `shared_with_vehicles`).
3. **Verification Coverage**: 100% of critical/high-risk edges and building frames are `verified` (or honestly `disputed`), and $\ge 70\%$ of all edges are `verified`.
4. **Zero Admissibility Errors**: 100% of edges pass `validate_edge_distance()` (`distance_m >= straight_line - 0.5 m`).
5. **Privacy & Attribution Clean**: Zero personal identifiers in any CSV; OSM `osm_ref` and `ATTRIBUTION.md` preserved.
6. **Raw Archive Saved**: Raw outdoor/indoor CSVs and merged indoor JSON stored in `data/raw/survey/` (field photos archived locally outside Git).

---

## 7. Post-Survey Standardized Roadmap (Phase 1 to Phase 6)

```mermaid
flowchart LR
    S["Field Survey<br/>Outdoor O1-O4 + Indoor N28/N28A"] --> P1["Phase 1<br/>Schema v1.0 / Merge / SQLite Import"]
    P1 --> P2["Phase 2<br/>Branch Integration & Cognitive Calibration"]
    P2 --> P3["Phase 3<br/>Frontend F1-F11, PWA & E2E Wiring"]
    P3 --> P4["Phase 4<br/>3-Way Benchmark & Ablation (>=32 Queries)"]
    P4 --> P5["Phase 5<br/>SUS Usability Study & Field Walkthrough"]
    P5 --> P6["Phase 6<br/>CI Hardening, Final Docs & HTTPS Demo"]
```

---

### Phase 1: Data Pipeline Upgrade, Merge, and SQLite Ingestion

- **Leads**: Member 4 (`S4`) + Member 2 (`S2`)
- **Work Items**:
  1. Upgrade `data/schemas/fields.json` (v0.1.0 -> **v1.0.0**), `scripts/iars_data.py`, and `scripts/validate_data.py` to enforce the full Unified CSV v1.0 contract (14 node cols, 26 edge cols, 16 building cols, `stale_days = 183`).
  2. Add a deterministic merge script (e.g. `scripts/merge_survey.py`) to fuse `data/raw/survey/outdoor/` and `data/raw/survey/indoor/`, deduplicate and reconcile shared portal anchors, and fail fast on ID collisions, orphan nodes, or admissibility violations.
  3. Generate processed outputs and load the production SQLite database:
     ```powershell
     python scripts/validate_data.py data/raw/survey/merged --report data/processed/validation_report.json
     python scripts/prepare_graph.py --input data/raw/survey/merged --output data/processed
     .\.venv\Scripts\python.exe scripts/init_database.py --csv-dir data/processed --reset
     ```
  4. Retain `data/processed/data_quality_report.json` as verifiable evidence for the final report.
- **Exit Criteria**: `validate_data.py` exits `0` (0 errors); `init_database.py` loads cleanly; `/api/locations`, `/api/pathways`, and `/api/indoor/buildings` serve surveyed campus data.

### Phase 2: Branch Integration and Cognitive Engine Calibration

- **Leads**: Member 1 (`S1`) + Member 2 (`S2`) + Team Review
- **Work Items**:
  1. **Branch consolidation** (executed by repo maintainer per `AGENTS.md`): merge `feature/data-evaluation` and `feature/osm-candidates` assets into the integration branch; formally decide whether `prototype/indoor-2d` joins `main` and synchronize scope wording in `README.md`, `docs/requirements.md`, `PRODUCT.md`, and `docs/api_specification.md`.
  2. **Empirical parameter calibration**:
     - Inspect surveyed slope, width, and surface distributions against Table 3.3 parameters in `app/cognitive/mobility_profiles.py`, citing **MS 1184:2014** and **ADA 2010** for any calibrated adjustments.
     - Add the missing `"slope_too_steep": "R8"` entry to `_RULE_BY_REASON` in `app/cognitive/route_engine.py` so unreachable responses consistently report rule `R8`.
     - Align `evaluation/barrier_definition.json` with `mobility_profiles.py` (profile IDs `wheelchair / crutch / stroller / pedestrian`, hard rules R1–R8 including `uncut_kerb`, `width < 0.815 m`, `slope > 8°`).
  3. Re-run the full `pytest` suite, including the Mamdani grid-sweep totality test in `tests/test_fuzzy_engine.py`, confirming zero rule-coverage gaps after calibration.
- **Exit Criteria**: All unit and integration tests pass; `rule_base.md`, `fuzzy_design.md`, and `barrier_definition.json` match the live code.

### Phase 3: Frontend F1–F11 Fixes, PWA Implementation, and E2E Verification

- **Leads**: Member 3 (`S3`, Danial) + Member 2 (`S2`)
- **Work Items**:
  1. **Close F1–F11** (following `docs/agent_handoff.md` IDs, acceptance criteria, and fix order):
     - Batch 1: F1 (mobile result + limitation visibility), F2 (compact mobile planner), F10 (heading whitespace), F8 (readable label/warning/legend sizes).
     - Batch 2: F9 (off-state rain switch $\ge 3:1$ contrast), F11 ($\ge 44 \times 44\text{ px}$ keyboard-focusable marker targets).
     - Batch 3: F3 (preserve non-sensitive trip state across `/report`), F6 (prevent/validate matching endpoints early), F7 (disable location gracefully when Leaflet fails).
     - Batch 4: F4 (consistent descriptive landmark labels), F5 (contextual mobility profile guidance).
     - Replace illustrative-demo banners with truthful survey provenance (`observed_date`, dynamic unverified/disputed/stale warnings, and navigation disclaimer).
  2. **Implement PWA** (replacing current placeholders):
     - Complete `app/static/manifest.json` (app name, `#76243c` theme color, `display: standalone`), real PNG icons under `app/static/icons/` (`192x192`, `512x512`), `app/static/service-worker.js` (app-shell caching with explicit notice that offline map tiles and offline routing are not supported), and `app/static/js/pwa.js`.
  3. **Verify 4 end-to-end flows**:
     - Route calculation across all 4 profiles × dry/raining × `query_time` (including after-hours lift cutoff).
     - Report submission (`/report`) -> `pending` broken-lift backup promotion -> admin login (`/admin`) -> `approve` (bidirectional `in_service=0`/`is_blocked=1` + cache invalidation) -> `resolve` restoration.
     - Real-device HTTPS foreground geolocation (marker, accuracy circle, stop control, visibility-change stop, permission-denial fallback, zero persistence).
     - Indoor 2D route rendering & accessible text breakdown (if `prototype/indoor-2d` is merged).
- **Exit Criteria**: F1–F11 verified with recorded evidence in `docs/agent_handoff.md`; PWA installation and foreground location verified on at least one real smartphone.

### Phase 4: Automated Benchmark and Weighted-Baseline Ablation

- **Leads**: Member 4 (`S4`) + Member 1 (`S1`)
- **Work Items**:
  1. Implement `evaluation/adapters/iars_adapter.py` wrapping `app/cognitive/route_engine.recommend_route()` against the surveyed SQLite database.
  2. Implement `evaluation/weighted_baseline.py` (same R1–R8 hard rules + simple linear weights instead of Mamdani fuzzy inference) to run a **3-way comparison**:
     - Distance-only Dijkstra baseline
     - Simple accessibility-weighted baseline (ablation)
     - Full IARS cognitive engine (R1–R8 + Mamdani fuzzy + admissible A\*)
  3. Generate and run the unbiased **32-query core outdoor benchmark** (4 profiles × 2 weather × 4 random building-entrance pairs, fixed seed, unfiltered by outcome) plus separate edge-case and indoor/cross-floor test suites:
     ```powershell
     python scripts/generate_queries.py --data data/processed --out evaluation/queries/queries_final.json
     python scripts/run_benchmark.py --data data/processed --queries evaluation/queries/queries_final.json --adapter evaluation/adapters/iars_adapter.py --out evaluation/results/final
     ```
  4. Verify all targets in `docs/requirements.md`:
     - [ ] Data completeness (core 5 attributes $\ge 95\%$, target 100%).
     - [ ] Wheelchair stairs count $= 0$.
     - [ ] Median response time (3 repeats) $< 2000\text{ ms}$ for every query.
     - [ ] Fewer barriers than Dijkstra in $\ge 80\%$ of queries (report both all-query and baseline-has-barriers denominators per `evaluation/PROTOCOL.md`).
     - [ ] Extra distance $\le 50\%$ (flag queries where hard rules mathematically force larger detours).
     - [ ] 100% of routes include human-readable explanation and applicable warnings.
- **Exit Criteria**: Non-synthetic outputs archived in `evaluation/results/final/` (`per_query.csv`, `results.json`, `summary.md`).

### Phase 5: SUS Usability Study and Campus Ground-Truth Walkthrough

- **Leads**: Member 4 (`S4`) + Member 3 (`S3`)
- **Work Items**:
  1. **SUS Study** ($\ge 5$ participants, target 8–10; anonymous IDs `P01..P10` only):
     - Run 5 standardized tasks: (T1) wheelchair dry route + explanation check; (T2) rain toggle comparison; (T3) indoor floor lookup (if enabled); (T4) foreground location start/stop & permission-denial fallback; (T5) barrier report submission.
     - Compute aggregate mean and SD (target SUS $\ge 68$):
       ```powershell
       python scripts/score_sus.py evaluation/usability/sus_responses.csv --out evaluation/results/final/sus_summary.json
       ```
     - Publish only aggregate metrics and anonymized qualitative themes.
  2. **Physical Ground-Truth Walkthrough**:
     - Walk 4–5 representative recommended routes on campus (dry wheelchair, rainy shelter-prioritized, crutch/elderly, and N28↔N28A cross-floor route) to confirm no unmapped steps, locked doors, or unsafe obstacles exist. Fix any discrepancy in `data/processed/` and re-run Phase 4.
- **Exit Criteria**: `sus_summary.json` recorded; zero safety mismatches on walked verification routes.

### Phase 6: CI Hardening, Final Documentation, and HTTPS Demo Deployment

- **Leads**: All Members
- **Work Items**:
  1. **Upgrade `.github/workflows/tests.yml`** from syntax-only checks to automated `pytest -q`, `node --check app/static/js/*.js`, and `python scripts/validate_data.py data/processed`.
  2. **Finalize English documentation**: `README.md`, `docs/architecture.md`, `docs/data_dictionary.md`, `docs/requirements.md`, `docs/api_specification.md`, `docs/user_guide.md`, `docs/responsible_ai.md`, `docs/ai_use_statement.md`, and `docs/contribution_log.md`.
  3. **HTTPS Demo Deployment**:
     - Mobile Geolocation API and PWA installation require **HTTPS** on non-localhost devices.
     - Deploy using an HTTPS host (e.g. Render, Railway, PythonAnywhere) or a tunnel (`cloudflared`/`ngrok`) fronting a production WSGI server (`waitress`/`gunicorn`) with `FLASK_DEBUG=0` and a rotated `ADMIN_PASSWORD` in `.env`.
     - Record a 2-minute backup screen capture on a real smartphone (PWA install, foreground location, dry/rain comparison, admin approval live reroute) in case of demo-day network issues.

---

## 8. Appendix: Quick-Reference Checklist and Commands

### Appendix A: Unified `edges.csv` Header (Copy-Ready)

```csv
edge_id,from_node,to_node,edge_type,distance_m,stairs,stair_count,ramp,slope_deg,width_m,surface,kerb,covered,slippery_when_wet,obstacles,shared_with_vehicles,open_hours,in_service,is_blocked,waypoints_json,source,osm_ref,observed_date,verification_status,surveyor,notes
```

### Appendix B: Field Completion Checklist

#### Outdoor Zones & Building Frames (~30–45 nodes, ~40–60 edges)
- [ ] Zone O1: N28 ↔ N28A (stairs vs. parking road parallel edges, bridge, N28 Aras 3 hillside check)
- [ ] Zone O2: N28 ↔ N24 (walkways, road-crossing kerbs, covered breaks)
- [ ] Zone O3: N24 ↔ Nasi Kandar Osman (exact entrance coords, steps/kerbs, step-free check)
- [ ] Zone O4: N24/N28 ↔ UTM Digital (sustained slopes, entrance ramps, wet-slippery points)
- [ ] All 5 building frames verified (`N28`, `N28A`, `N24`, `OSMAN`, `UTM_DIGITAL`)

#### Indoor Backbone (~35–55 nodes, ~45–70 edges; 4–6 nodes/floor)
- [ ] Block N28: `Aras 1` (`N28_ENT`, `N28_BRIDGE`) / `Aras 2` / `Aras 3` / `Aras 4` / `Aras 5`
- [ ] Block N28 vertical shafts: main lift (door width, hours, working status) + 1–2 main stairs (counted steps)
- [ ] Block N28A: `Aras 1` (`N28A_ENT`) / `Aras 2` (`N28A_L2`) / `Aras 3` / `Aras 4` / `Aras 5`
- [ ] Block N28A vertical shafts: re-verify N28A lift status (2026-12-17 fault record), door width, hours + main stairs
- [ ] `/indoor-survey` Audit has 0 red admissibility errors; merged JSON + CSVs archived

### Appendix C: Engineering Commands (PowerShell, Repository Root)

```powershell
# 1. Run local Flask app (planner + /indoor-survey)
.\.venv\Scripts\python.exe -m flask --app run run --debug

# 2. Expose /indoor-survey on local hotspot for smartphone entry
.\.venv\Scripts\python.exe -m flask --app run run --debug --host 0.0.0.0 --port 5000

# 3. Rebuild SQLite database from merged surveyed CSVs
.\.venv\Scripts\python.exe scripts/init_database.py --csv-dir data/processed --reset

# 4. Run full automated test suite
.\.venv\Scripts\python.exe -m pytest -q

# 5. Syntax-check all frontend JS modules
Get-ChildItem app\static\js\*.js | ForEach-Object { node --check $_.FullName }
```
