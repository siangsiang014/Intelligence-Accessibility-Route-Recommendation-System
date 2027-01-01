# Shared Codex / OpenCode handoff

Last updated: 15 December 2026, Asia/Kuala_Lumpur.

## Active task and ownership

- User intends to use OpenCode for implementation and Codex for important tasks
  and review. Both agents should read and update this file.
- Next implementer: OpenCode, when the user starts that session and authorizes it.
- Requested implementation scope: Impeccable critique findings F1-F11 below.
- Codex has prepared this handoff and is not concurrently editing the frontend.
- All F1-F11 are currently **open**. No fixes from this critique have been applied.
- Keep the current `frontend` branch. Existing frontend and Flask changes are
  uncommitted. Do not overwrite or revert them. The user handles staging/commits.

## Confirmed decisions and project context

- SCSE3103 Intelligent Accessibility Route Recommendation System, UTM campus.
- User Danial owns frontend: `app/templates/` and `app/static/`.
- Member 1: `app/cognitive/`, including hard constraints, fuzzy difficulty,
  A*, Dijkstra and explanations. The frontend must not implement real routing.
- Member 2: Flask APIs, SQLite, validation, services and admin authentication.
- Member 4: campus data collection/preparation and evaluation.
- Approved structure is the Flask `app/` tree, with `app/database/` and `docs/`.
  Earlier `src/iars/`, `doc/`, and extra report/presentation folders were removed.
- Stack: Flask/Jinja, HTML, CSS, plain JavaScript modules, Leaflet; planned
  NetworkX/scikit-fuzzy/SQLite backend. No frontend framework migration requested.
- User selected AccessMap as interface inspiration and UTM-inspired maroon/white.
  Preserve that identity. Exact current tokens and direction are in `DESIGN.md`.
- Foreground location and PWA are in revised project scope. Background tracking,
  automatic rerouting, turn-by-turn directions and indoor navigation are excluded.
- Root proposal PDF predates revised scope and is reference only: never stage or
  upload. It is not an output or part of the scaffold commit.

## Current implementation

- `app/__init__.py`: minimal `create_app()` with `/` and `/report` template routes.
- `run.py`: development entry point. No database required for frontend preview.
- `base.html`: shared navigation, inline SVG icon symbols and shared styles.
- `index.html`: planner, profile radios, rain switch, Leaflet map and result area.
- `report.html`: client-side demo form and preview confirmation; nothing is sent
  or persisted. Admin templates remain placeholders, with no admin routes exposed.
- `app/static/js/api.js`: synthetic demo adapter, **not** a backend client yet.
  Example locations, geometry, distances and accessibility properties are not
  surveyed. Retain obvious demo labels and warnings through all fixes.
- `map.js`: online OSM tiles, example markers, route overlay and location marker.
- `routing.js`: async demo result, stale-request generation guard and validation.
- `geolocation.js`: opt-in foreground watch, accuracy circle, stop controls and
  manual start selection. Stops tracking on visibility change/page exit.
- `reports.js`: form validation and preview/edit state. No actual report API.
- PWA manifest, service worker, icons and admin UI remain pending. Do not expand
  this critique-fix task into implementing them without a user request.

## Run locally

The current virtual environment uses MSYS2 Python: executable is under `bin`,
not Windows `Scripts`. Flask is already installed.

```powershell
.\.venv\bin\python.exe -m flask --app run run --debug
```

Open http://127.0.0.1:5000/. Check whether a server already exists before starting
another. Use development/debug mode locally only. The earlier preview server's
continued availability is not guaranteed between agent sessions.

## Impeccable critique: F1-F11 implementation checklist

Independent review score: **29/40, Good**. This was a heuristic review, not a
usability-study score or accessibility certification. Preserve IDs below.

### F1 - P1 - Reveal the mobile result and uncertainty together

**Status:** open. **Where:** `routing.js`, mobile `.planner` styles.

At 390 x 844, a successful result showed reassuring distance/step-free information
while the navigation disclaimer and clear action extended below view. The result
is appended after the form and no focus/scroll strategy reveals it.

**Acceptance:** after calculation, the result heading, demo limitation and primary
result action are easy to discover. Implement a deliberate result/focus/scroll
strategy, respect reduced motion, and keep editing the trip obvious. The user has
not picked between a result view with Edit route and an expanded sheet; choose a
reasonable reversible solution or ask if that choice materially blocks work.

### F2 - P2 - Reduce mobile planner scrolling

**Status:** open. **Where:** `index.html`, `responsive.css`.

The initial 390 x 844 view hides weather and Find a route below the sheet edge.
The introductory heading takes space needed for the task.

**Acceptance:** compact the mobile intro and keep the primary action reachable
while editing. Avoid covering inputs, warnings or map attribution with sticky UI.
Check 390 x 844 and a shorter phone, plus desktop for regressions.

### F3 - P2 - Preserve trip setup across report navigation

**Status:** open. **Where:** `app.js`, report navigation.

Returning from Report a barrier resets start/destination/profile/weather.

**Acceptance:** preserve non-sensitive selections and restore a consistent state
on return. Do not persist GPS coordinates/history or a stale route that disagrees
with the restored inputs. A client-side solution is enough; no backend needed.

### F4 - P2 - Make destinations recognizable

**Status:** open. **Where:** location options in `api.js` and `app.js`.

N28A/N28/N24 appear as bare codes; descriptions are only available in map popups.

**Acceptance:** include concise useful descriptions where they are known, using
consistent names in options and map labels. Do not invent facilities or surveyed
entrances to fill missing information. The example locations remain illustrative.

### F5 - P2 - Explain mobility profile effects

**Status:** open. **Where:** mobility fieldset and result copy.

Crutch / elderly groups distinct needs without saying what selecting it changes.
The demo models step-policy/shelter examples, not real slope/width assessment.

**Acceptance:** give short contextual guidance explaining demo assumptions and
limitations. Keep real profile/routing logic with Member 1; do not claim fuzzy
inference or clinical accessibility thresholds are implemented.

### F6 - P2 - Prevent matching endpoints earlier

**Status:** open. **Where:** endpoint controls and `routing.js`.

The current closed-list selectors permit equal endpoints and only flag on submit.

**Acceptance:** prevent that combination or validate immediately when endpoints
change; preserve a predictable swap action and useful keyboard/error feedback.
Retain defensive submit-time validation.

### F7 - P2 - Handle location when the map is unavailable

**Status:** open. **Where:** `map.js`, `geolocation.js`.

If Leaflet fails to initialize, location remains enabled and success can announce
Marker only even though `showUserLocation` silently draws nothing.

**Acceptance:** communicate map availability to location controls. Do not request
location for a marker that cannot be displayed. Explain the failure and keep
manual start selection available. Use mocks rather than real GPS for testing.

### F8 - P2 - Increase important reading sizes

**Status:** open. **Where:** both stylesheets, labels/result warnings/map legend.

Important text is often 11-12px; the mobile map legend is 9px. This is a reading
concern for outdoor/elderly use, not a measured user-study failure.

**Acceptance:** raise essential labels, explanations and warnings to a readable
scale; simplify secondary copy where needed. Verify narrow screens and enlarged
text without hiding key controls, clipping copy or horizontal scrolling.

### F9 - P2 - Improve off-state rain switch contrast

**Status:** open. **Where:** `.switch` in `style.css`.

Track #9ca1aa against white measured approximately 2.595:1, below 3:1 for identifying
the control. Thumb is also white.

**Acceptance:** adjust off-state styling to at least 3:1 against surrounding
surface. Preserve visible on/off distinction, focus and maroon selected state.

### F10 - P2 - Fix joined mobile heading words

**Status:** open. **Where:** `index.html`, mobile heading styles.

`campus.<br>Your` becomes Your campus.Your way. when mobile CSS hides the break.

**Acceptance:** retain whitespace in mobile visible text and accessible name,
while keeping an intentional desktop line break if the heading is retained.

### F11 - P2 - Enlarge marker interaction targets

**Status:** open. **Where:** `map.js` `placeIcon`, marker styles.

Leaflet iconSize is [16,16]. Labels extend beyond the declared focusable box.
This is a source-confirmed target-size concern; no separate pointer miss-rate
measurement was performed.

**Acceptance:** provide adequately sized, keyboard-focusable interaction targets
(aim for 44 x 44 CSS px) without unnecessarily enlarging the visual dots. Check
label alignment, closely spaced markers, route overlays and popup activation.

## Verification history and limits

Codex implementation checks before critique:
- Flask `/`, `/report` and frontend CSS/JS assets returned HTTP 200.
- JavaScript syntax checks passed via `node --check`.
- Demo adapter checks passed for profile, rain, reversed endpoints and invalid
  requests. This verifies demo behavior, not real routing correctness.
- Browser exercised dry/rain results, equal-endpoint error, swap, mobile sheet
  collapse, and report preview/edit. Phone document dimensions matched 390 x 844
  without document overflow at that time. Planner has its own scroll area.
- Git whitespace checks passed; no changes staged or committed by Codex.

Critique evidence:
- Assessment A reviewed source independently; its browser was unavailable.
- Assessment B later loaded a fresh browser at 1366 x 900 and 390 x 844,
  confirmed F1's mobile result visibility issue and F10's joined heading, tested
  success and matching-endpoint validation, and observed no console errors.
- No actual device geolocation, screen reader or outdoor readability test.
- Impeccable CLI engine 0.1.51 was missing and could not create its cache at
  `C:/Users/Danial/.impeccable/bin/0.1.51`. Detector and critique-storage attempts
  failed. No clean automated scan, overlay, snapshot or trend was claimed.
- Written Impeccable guidance remains available at
  `C:/Users/Danial/.codex/skills/impeccable/SKILL.md`. OpenCode should locate its
  own installed skill if that path is not available in its environment.

## Suggested fix order and review handback

1. F1/F2 mobile flow, F10 heading, F8 reading sizes.
2. F9 switch contrast and F11 marker targets.
3. F3 state restoration, F6 endpoint prevention and F7 unavailable-map recovery.
4. F4/F5 destination/profile guidance, then a unified polish pass.

Before handing back, list files changed and update each finding's status with
evidence. Test desktop/mobile, keyboard access, dry/rain results, rapid input
changes during loading, swap, return from report, map failure, and report preview.
State exactly which checks were unavailable. Leave all changes unstaged and
uncommitted. Tell the user to ask Codex to review the resulting working-tree diff.

## Agent activity log

### Codex - 15 December 2026 - Handoff preparation

- Added root `AGENTS.md` and this file so agents share decisions and F1-F11.
- Inspected current branch and status; no prior handoff or AGENTS.md existed.
- No UI changes, index changes, commits or PDF changes during this handoff task.
- Next: OpenCode implements authorized fixes, records evidence here, then Codex
  reviews on the user's request. Full chat histories are not automatically synced.

### Antigravity - 24 December 2026 - 2D Indoor Navigation Prototype (`prototype/indoor-2d`)

- Created isolated branch `prototype/indoor-2d` merging `origin/frontend` onto `fix/backend-updates` per user request for a minimally invasive 2D indoor navigation prototype (Option A: `L.CRS.Simple` 2D floorplans, manual floor selection, empty nodes pending field survey, forward-compatible with future indoor nodes/edges/destinations).
- Added 10 static floorplans under `app/static/img/floorplans/` (`n28_aras1..5.png`, `n28a_aras1..5.png`), modular backend `app/services/indoor_service.py` + `app/api/indoor.py` (`GET /api/indoor/buildings`, additive `indoor` breakdown on `POST /api/route`), nullable `indoor_x`/`indoor_y` on `nodes`, and modular frontend `app/static/js/indoor.js` + `app/static/css/indoor.css` (manual floor switcher `Aras 1-5`, cross-floor lift/stairs guidance, endpoint selection from indoor pins, `?survey=1` coordinate helper, and foreground GPS geofence auto-switch with hysteresis and manual override).
- Unified shared building entrance nodes across outdoor & 2D indoor maps by cross-referencing UTM Faculty of Computing facility layouts and OSM indoor/footprint geometry: `N28_ENT` anchored on `n28_aras1.png` at `(1015, 355)` (Aras 1 main entrance foyer between Twin Lifts, Grand Stairs, Surau & central corridor) and `N28A_ENT` anchored on `n28a_aras1.png` at `(665, 166)` (Aras 1 main double-door entrance lobby beside Main Lift/Stairs). Both remain on the outdoor campus map while serving directly as the Aras 1 graph vertex for indoor edges.
- Added outdoor `Satellite` / `Street` basemap toggle (`Esri World Imagery` <-> `OpenStreetMap`), optional curved edge `waypoints_json` polyline support (`schema.sql`, `connection.py`, `repository.py`, `init_database.py`, `location_service.py`, `indoor_service.py`), and calibrated `data/sample/sample_graph.json` node positions (`PARK_N28`, `N28_BRIDGE`, `N28A_L2`) and road/parking/bridge waypoints against real OSM/satellite geometry while preserving all 34 routing/API/DB tests.
- Switched from split-screen back to spacious full-pane click-to-switch mode per user feedback: outdoor map is shown full-pane by default with clickable N28/N28A footprints; clicking a building opens full-pane 2D indoor view; a unified non-blocking top-right `[ Campus | N28 | N28A ]` capsule (plus `Esc`) switches effortlessly between outdoor campus and indoor buildings.
- Updated `N28A_ENT` to `(758, 362)` on `n28a_aras1.png` (center of the outer edge of the symmetrical entrance staircase), anchored connecting bridge portals (`N28_BRIDGE` on N28 Aras 1 at `(480, 352)`, `N28A_L2` on N28A Aras 2 at `(962, 252)`), and expanded `indoor_service.py` to support multiple entrances across multiple floors (e.g. N28 Aras 1 and Aras 3 hillside entrances, tested in `test_multi_floor_multi_entrance_support_including_n28_aras3`).
- Verification: full `pytest` suite passes (97 passed, including 4 new end-to-end indoor tests in `tests/test_indoor.py`), `node --check` passes on all frontend JS modules, and Node.js geofence/hysteresis assertions pass. Changes left uncommitted on `prototype/indoor-2d` for user review.

### Antigravity - 25 December 2026 - 2D Indoor Node & Edge Field Survey Page (`/indoor-survey`)

- Task: Built a dedicated on-site field survey web page (`/indoor-survey`) focused on surveying indoor nodes and edges across Block N28 & Block N28A (Aras 1-5) for 2D indoor navigation.
- Affected files: `app/__init__.py`, `app/templates/indoor_survey.html`, `app/static/css/indoor_survey.css`, `app/static/js/indoor_survey.js`, `app/static/js/indoor.js` (`?survey=1` popup link), `tests/test_indoor.py`, and `docs/agent_handoff.md`. F1-F11 statuses remain unchanged (`open` per prior scope).
- Decisions:
  - Kept the approved Flask `app/` tree and `DESIGN.md` maroon/white tokens (`#76243c`, `#ffffff`, `#272b30`, >=44px mobile touch controls, collapsible bottom sheet on <=700px viewports, zero telemetry or location persistence).
  - Pre-seeded the 4 shared outdoor/indoor portal anchors (`N28_ENT`, `N28_BRIDGE`, `N28A_ENT`, `N28A_L2`) and implemented a 2-anchor 2D similarity projection (`projectIndoorToWgs84`) mapping floorplan `(indoor_x, indoor_y)` to admissible WGS84 `(lat, lon)` (~0.090 m/px for N28, ~0.085 m/px for N28A) so multi-portal indoor corridors always pass `scripts/init_database.py` `validate_edge_distance()` and A* Haversine admissibility.
  - Added indoor-specific survey ergonomics: cross-floor edge linking, 1-click vertical lift/stairs/ramp shaft cloning across Aras 1-5 (`cloneVerticalShaft`), adjacent-floor (`L±1`) ghost pin alignment overlay, explicit "Selectable as Start/Destination" toggle (mapping internal corridor turns & shaft landings to `node_type='junction'` with `name == node_id` so they stay hidden from planner dropdowns while preserving role icons), full R1-R8/fuzzy edge attributes with blank=`unknown` preservation, live wheelchair step-free reachability & admissibility audit, `localStorage` draft persistence, teammate JSON merge, and `init_database.py --csv-dir`-ready CSV bundle export (`nodes.csv`, `edges.csv`, `buildings.csv`).
- Checks and results:
  - `node --check` passed on `app/static/js/indoor_survey.js` and `app/static/js/indoor.js`.
  - `pytest` passed (`tests/test_indoor.py` 7 passed, including `test_indoor_survey_page_and_static_assets_serve_cleanly` and `test_indoor_survey_js_export_imports_and_routes_end_to_end` verifying JS shaft cloning -> CSV export -> `import_csv_dir` -> `/api/locations` -> `/api/route` wheelchair lift routing; full suite 100 passed).
- Limitations: Impeccable skill/CLI is not installed on this machine (`C:/Users/siang/.codex/skills/impeccable/SKILL.md` absent); Leaflet loads from unpkg CDN so live map interaction requires internet access on the survey device; physical on-site mobile touch testing inside N28/N28A was not available in this session.
- Next steps: Run Flask locally (`.venv\Scripts\python.exe -m flask --app run run --debug`), open `http://127.0.0.1:5000/indoor-survey` on laptop/mobile to survey N28 & N28A Aras 1-5, export CSVs (or merge teammates' JSON drafts first), and import via `.venv\Scripts\python.exe scripts/init_database.py --csv-dir <exported_dir>`. All changes left unstaged and uncommitted per `AGENTS.md`.

### Antigravity - 26 December 2026 - Standardized Outdoor + Indoor Field Survey Plan & Post-Survey Roadmap (`docs/field_survey_plan.md`)

- Task: Authored a standardized, end-to-end field survey plan (covering both outdoor campus zone and 2D indoor Block N28 / N28A Aras 1–5) and a 6-phase post-survey execution roadmap in `docs/field_survey_plan.md` per user request.
- Affected files: `docs/field_survey_plan.md` (new), `docs/agent_handoff.md` (appended log entry). F1–F11 statuses remain unchanged (`open`). No code, schema, git index, or PDF files were modified.
- Decisions & cross-branch standardization gaps flagged:
  - Audited `prototype/indoor-2d`, `origin/feature/data-evaluation` (`SURVEY_PROTOCOL.md`, `DATA_DICTIONARY.md`, `fields.json`, `evaluation/PROTOCOL.md`, `barrier_definition.json`), and `origin/feature/osm-candidates` (`graph_builder.html`, `survey_map.html`, filtered OSM CSVs) read-only without switching branches.
  - Defined Unified CSV Contract v1.0 reconciling 5 cross-branch discrepancies before survey ingestion: (1) missing R2/R4/R5/R6 & fuzzy attributes (`edge_type`, `kerb`, `slippery_when_wet`, `shared_with_vehicles`, `open_hours`, `in_service`, `is_blocked`, `waypoints_json`) in v0.1.0 `fields.json` / `graph_builder.html`; (2) missing node/building columns (`level`, `indoor_x`, `indoor_y`, `node_type='level'`, `description`, `step_free_entrance_ids`, `accessible_toilet`, `facilities`); (3) locked shared outdoor/indoor portal coordinates (`N28_ENT`, `N28_BRIDGE`, `N28A_ENT`, `N28A_L2`) to prevent drift between outdoor `graph_builder.html` and `indoor_service.py`; (4) non-colliding ID namespaces (`OUT_*`/`OSM_*` vs `<BLDG>_L<n>_<ROLE>_<nn>`); (5) profile IDs (`wheelchair`/`crutch`/`stroller`/`pedestrian`), `DATA_STALE_DAYS = 183`, and barrier thresholds (`0.815 m` R7, `8°` R8) alignment between cognitive engine and evaluation configs.
  - Kept scope governance explicit: Layer 1 (Outdoor 5-landmark core zone) remains the primary course evaluation scope, while Layer 2 (N28 & N28A Aras 1–5 2D indoor prototype) is documented as an integrated extended prototype pending formal team decision to merge into `main` and update `README.md`/`docs/requirements.md`.
  - User decision (26 Dec 2026): keep indoor nodes and edges closely aligned with outdoor ones in schema, naming, and scale/granularity (~1:1 parity). Codified in Section 2.3 & Section 5.2 of `docs/field_survey_plan.md`: identical 14-col `nodes.csv` and 26-col `edges.csv` headers/enums, backbone-level indoor granularity (4–6 nodes/floor; ~35–55 indoor nodes / ~45–70 indoor edges matching ~30–45 outdoor nodes / ~40–60 outdoor edges), aggregated wing/zone destinations instead of per-room/doorway stub edges, and concise symmetric IDs (`OUT_E01` vs `IN_N28_E01`).
  - User decision (26 Dec 2026): keep all GitHub-bound repository documentation strictly in English (no Chinese documents uploaded to GitHub). Rewrote `docs/field_survey_plan.md` fully in English and verified zero Chinese characters across all tracked/untracked workspace files and remote branches (`origin/main`, `origin/frontend`, `origin/feature/data-evaluation`, `origin/feature/osm-candidates`, `origin/feature/cognitive-engine`).
  - Documented 2-day outdoor+indoor survey execution SOP, independent cross-verification (`unverified` -> `verified` / `disputed`), exit criteria, and post-survey Phases 1–6 (Data Consolidation & DB Ingestion, Branch Integration & Cognitive Calibration, F1–F11 & PWA & E2E Integration, Benchmark & Weighted-Baseline Ablation, SUS Usability & Field Walkthrough, CI Hardening & HTTPS Demo Deployment).
- Checks and results: Verified exact schema enums, anchor coordinates, floorplan asset inventory (10 PNGs under `app/static/img/floorplans/`), rule IDs (R1–R8), fuzzy rules (F1–F12), and script interfaces directly against source files and `git show` on teammate branches. Verified zero CJK characters remain in any tracked/untracked repository file. No runtime code changed; pytest not re-run.
- Limitations: No actual on-site measurements have been recorded yet.
- Next steps: Team aligns on Unified CSV v1.0 & upgrades `graph_builder.html`/`fields.json` (or uses unified spreadsheet template for outdoor + `/indoor-survey` for indoor), executes the 2-day field survey with cross-verification, then advances through Phases 1–6. All changes left unstaged and uncommitted per `AGENTS.md`.

### Antigravity - 28 December 2026 - OpenStreetMap Outdoor Node & Edge Field Survey Website (`/survey`)

- Task: Built a dedicated OpenStreetMap (OSM) outdoor field survey web application (`/survey`, alias `/osm-survey`) enabling surveyors to visually create, move, split, merge, delete, and edit OSM nodes, curved edges, and Unified CSV v1.0 accessibility attributes on an interactive Leaflet map.
- Affected files:
  - New: `app/static/data/utm_osm_starter.json`, `app/services/osm_survey_service.py`, `app/api/osm_survey.py`, `app/templates/osm_survey.html`, `app/static/css/osm_survey.css`, `app/static/js/osm_survey.js`, `scripts/export_portable_osm_survey.py`, `tests/test_osm_survey.py`.
  - Modified: `app/__init__.py` (`/survey`, `/survey/portable` & `/osm-survey` routes), `app/api/__init__.py` (registered `osm_survey_bp`), `app/templates/indoor_survey.html` (cross-link to `/survey`), `docs/agent_handoff.md`.
  - F1–F11 statuses remain unchanged (`open` per prior scope; public planner `base.html`, `index.html`, `style.css`, `responsive.css` were not modified).
- Decisions:
  - Kept the approved Flask `app/` structure and `DESIGN.md` maroon/white tokens (`#76243c`, `#ffffff`, `#272b30`, >=44px mobile touch controls, collapsible bottom sheet on <=700px viewports, zero telemetry or location persistence).
  - Derived `app/static/data/utm_osm_starter.json` directly from the real UTM OpenStreetMap snapshot and filtered study zone on `origin/feature/osm-candidates`, preserving 49 nodes (8 locked shared campus portals/entrances from `docs/field_survey_plan.md` Section 2.2 + 41 OSM nodes), 36 OSM edges hydrated with their real curved intermediate `waypoints` (18 curved segments), 4 real OSM building footprint polygons (`N28`, `N28A`, `N24`, `UTM_DIGITAL`), and ODbL 1.0 attribution (`osm_ref`, `source=osm`, `verification_status=unverified`).
  - Added read-only survey API endpoints (`GET /api/osm-survey/starter`, `GET /api/osm-survey/db-graph`, `POST /api/osm-survey/fetch` with `0.015 deg` bbox guard and OSM 0.6 / Overpass fallback) so the browser editor never writes directly to SQLite without admin authentication or `scripts/init_database.py`.
  - Implemented full interactive node & edge editing: 4 modes (`1. Select / Edit`, `2. + Add Point`, `3. + Draw Path` with visually offset parallel edges, `4. Split Path`), draggable node pins, interactive curved edge waypoint handles (click `+` midpoint to insert bend, drag vertex to reshape, right-click/double-click to remove), `renameNodeId`, `mergeNodes` (snap OSM junction onto named entrance), `reverseEdgeDirection`, 40-step Undo/Redo (`Ctrl+Z`/`Ctrl+Y`), 3 basemaps (`OSM`, `Satellite`, `Clean`), 3 edge color overlays (`Accessibility`, `Checked vs Unchecked`, `Rain shelter`), live R1–R8 barrier badges & A* admissibility/completeness audit, click-only foreground GPS (never persisted), and Unified CSV v1.0 (`buildings.csv`, `nodes.csv`, `edges.csv` with `waypoints_json`) + GeoJSON + JSON import/export.
  - Teammate usability upgrade (28 Dec 2026, user request for easy English workflow for teammates): replaced technical jargon with plain Malaysian-campus English labels & inline measurement guidance (keeping 100% exact Unified CSV v1.0 enum values underneath), added a collapsible 4-step Quick Start guide, upfront `S1`–`S4` surveyor picker, UTM Zone quick-jump pills (`All UTM`, `O1: N28 <-> N28A`, `O2: N28 <-> N24`, `O3: N24 <-> Osman`, `O4: UTM Digital`), green `Verify & Next` workflow jumping to the nearest unverified path, verification progress bar, 1-click `Copy WhatsApp Update`, smart `verified`-preferring teammate JSON merge, and zero-install **Standalone Portable HTML** download (`GET /survey/portable` and `scripts/export_portable_osm_survey.py`, ~268 KB self-contained HTML with embedded UTM OSM starter and direct browser Overpass fallback so teammates can open it on any phone or laptop via WhatsApp / Google Drive / GitHub Pages without installing Python or Flask).
  - Cognitive-engine field alignment & GitHub Pages deployment (28 Dec 2026, user request in response to Member 1 feedback): moved `open_hours` onto the main visible Edge form beside `in_service` and `is_blocked`, added auto-derived `surface_score` (`1`/`3`/`6`/`9`/blank) to `edges.csv` export, and added `ramp_locations` to the Building Details editor so 100% of `app/cognitive/` inputs (`edge_type`, `kerb`, `slippery_when_wet`, `open_hours`, `in_service`, `is_blocked`, `surface_score`, `shared_with_vehicles`, `waypoints_json`, plus all 7 `FRAME_SLOTS`) are visibly editable and exported. Built standalone `index.html` + `.nojekyll` in an isolated scratch repo and pushed ONLY to a new orphan `gh-pages` branch on `siangsiang014/Intelligence-Accessibility-Route-Recommendation-System` per user request for a direct shareable link (workspace `prototype/indoor-2d` branch, index, and `main` remain untouched). Enabling GitHub Pages via API returned HTTP 404 because local `gh` is authenticated as collaborator `NgZhiSiang` (`admin: false`); repo owner `siangsiang014` enables Pages from `gh-pages / root` in repo Settings -> Pages to activate `https://siangsiang014.github.io/Intelligence-Accessibility-Route-Recommendation-System/`.
  - Kept all repository files strictly in English (verified zero CJK characters in all new files per Dec 26 user decision).
- Checks and results:
  - `node --check app/static/js/osm_survey.js`: passed with 0 errors.
  - `pytest tests/test_osm_survey.py -v`: 5 passed (page/asset serving, starter & DB graph endpoints, bbox validation & raw OSM element conversion with curved waypoints, full Node.js JS edit/rename/merge/split/CSV round-trip -> `import_csv_dir` -> `/api/route` wheelchair/pedestrian routing on curved waypoints, plus `/survey/portable` self-contained HTML download, `node --check` on all inline portable scripts, verified-preferring teammate merge, `findNearestUnverifiedEdge`, `buildWhatsAppProgressSummary`, and browser Overpass conversion).
  - CLI `scripts/export_portable_osm_survey.py`: generated valid 268 KB standalone HTML cleanly.
  - Full `pytest -q` regression suite: 105 passed.
  - Live Flask WSGI server smoke check: HTTP 200 on `/survey`, `/indoor-survey`, `/api/osm-survey/starter`, `/api/osm-survey/db-graph`, `/static/js/osm_survey.js`, `/static/css/osm_survey.css`, and `/static/data/utm_osm_starter.json`.
- Limitations: Impeccable skill/CLI is not installed on this machine; live map tiles (OSM/Esri/CARTO) and Leaflet CDN require internet access on the survey device; live Overpass/OSM upstream fetch was verified with unit tests and mocked endpoint (external network blocked inside sandbox); physical on-site mobile touch testing outdoors at UTM was not performed in this session.
- Next steps: Run Flask locally (`.\.venv\Scripts\python.exe -m flask --app run run --debug --host 0.0.0.0 --port 5000`) for team hotspot access at `/survey`, OR export a single portable HTML file via `.\.venv\Scripts\python.exe scripts/export_portable_osm_survey.py --out utm_osm_field_survey.html` (or click **Download Portable HTML** in `/survey`) to send directly to teammates on WhatsApp / host on GitHub Pages. Teammates share back their JSON backups, team lead clicks **Merge Teammate JSON** and exports Unified CSV v1.0 for `scripts/init_database.py --csv-dir <dir> --reset`. All changes left unstaged and uncommitted per `AGENTS.md`.

### Antigravity - 29 December 2026 - Block N28A Interactive Indoor Node Field Survey (`/n28a-survey`)

- Task: Built a dedicated, node-only Block N28A indoor room/facility field survey web application (`/n28a-survey`, alias `/indoor-n28a`, offline portable download `/n28a-survey/portable`) tailored for on-site recording across Block N28A Aras 1–5 without indoor edges or route calculation.
- Material user decision (29 Dec 2026): Team currently plans to implement indoor as an interactive floorplan viewer without indoor route calculation (flow: outdoor routing -> click building -> floorplan opens -> hover a node to display room details such as *Makmal Pengajaran 2*), while keeping indoor routing optionally possible later. Therefore, this field survey tool focuses purely on placing and editing indoor room/facility nodes on N28A Aras 1–5 with no edge authoring required.
- Affected files:
  - New: `app/services/n28a_survey_service.py`, `app/templates/n28a_survey.html`, `app/static/css/n28a_survey.css`, `app/static/js/n28a_survey.js`, `scripts/export_portable_n28a_survey.py`, `tests/test_n28a_survey.py`.
  - Modified: `app/__init__.py` (registered `/n28a-survey`, `/n28a-survey/portable`, `/indoor-n28a`), `app/services/indoor_service.py` (updated `classify_indoor_node_role` to honor explicit structured `[category=...]` metadata in `notes` so room descriptions mentioning "Lift nearby" stay classified as `room`), `docs/agent_handoff.md`.
  - F1–F11 statuses remain unchanged (`open` per prior scope; public planner `base.html`, `index.html`, `style.css`, `responsive.css` were not modified; existing `/indoor-survey` and `/survey` pages remain untouched).
- Decisions:
  - Kept the approved Flask `app/` structure, `DESIGN.md` maroon/white tokens (`#76243c`, `#ffffff`, `#272b30`, `>=44px` touch controls, collapsible mobile bottom sheet on `<=700px`), zero telemetry/location persistence, and strictly English repository source/docs.
  - Implemented a zero-dependency native pointer-event pan/zoom/pinch floorplan canvas (`1152 × 864` pixel coordinate space matching `indoor_service.py` and `n28a_aras1..5.png`) so both Flask mode and the standalone portable HTML bundle (`/n28a-survey/portable`, ~781 KB with all 5 N28A floorplan PNGs base64-embedded) work **100% offline** with zero CDN or server requirement inside Block N28A.
  - Focused workflow on 3 streamlined modes (`1. Select / Move`, `2. + Add Node`, `3. Hover Preview`) with 8 campus-specific categories (`lab`, `lecture`, `office`, `facility`, `toilet`, `lift`, `stairs`, `entrance`), auto-focus on Room Name after tap-to-drop, live hover card preview replicating the end-user interactive floorplan flow, wheelchair access + quick accessibility tag toggles, `Verify & Add Next +`, adjacent-room `Duplicate`, multi-floor `Copy Pin to Selected Floors` (for vertical lifts/stairs/toilets with `L±1` ghost alignment), 40-step Undo/Redo, cross-floor search directory, `localStorage` autosave, verified-preferring JSON merge, and Unified CSV v1.0 `nodes.csv` export/import compatible with `scripts/init_database.py` and `GET /api/indoor/buildings`.
- Checks and results:
  - `node --check app/static/js/n28a_survey.js`: passed with 0 errors.
  - `pytest tests/test_n28a_survey.py -v`: 3 passed (route/asset serving with zero CDN links, 100% offline portable HTML bundle with 5 base64-embedded N28A floorplan PNGs and `node --check` on inline JS, and Node.js JS workflow covering node placement, multi-floor cloning, verified-preferring merge, CSV round-trip, and SQLite import -> `GET /api/indoor/buildings`).
  - Full `pytest -q` regression suite: 108 passed.
  - CLI `scripts/export_portable_n28a_survey.py`: generated valid 781 KB offline standalone HTML cleanly.
  - Live WSGI server smoke check: HTTP 200 on `/n28a-survey`, `/n28a-survey/portable`, `/indoor-n28a` (302 -> 200), `/static/css/n28a_survey.css`, `/static/js/n28a_survey.js`, and all 5 `n28a_aras1..5.png` assets.
  - Verified zero CJK characters across all new/modified repository files.
- Limitations: Impeccable skill/CLI is not installed on this machine; physical on-site mobile touch testing inside Block N28A was not performed in this session.
- Next steps: Run Flask locally (`.\.venv\Scripts\python.exe -m flask --app run run --debug`) and open `http://127.0.0.1:5000/n28a-survey`, OR export a 100% offline single-file HTML (`.\.venv\Scripts\python.exe scripts/export_portable_n28a_survey.py --out utm_n28a_indoor_survey.html` or click **Download Offline HTML**) to open directly on a phone/laptop during tomorrow's on-site N28A survey. After surveying, save the exported JSON / `nodes.csv` so the main app's interactive N28A floorplan hover viewer can load the real room directory. All changes left unstaged and uncommitted per `AGENTS.md`.

### Antigravity - 30 December 2026 - Block N28A Survey Integration (154 Verified Room Nodes) & Aras 4 Floorplan Fix

- Task: Integrated the user's completed on-site Block N28A field survey (154 verified nodes across Aras 1–5) into the main application's interactive 2D floorplan hover viewer (no indoor route calculation), and surgically corrected the two architectural discrepancies on `app/static/img/floorplans/n28a_aras4.png` verified against the real on-site Aras 4 Emergency Plan (*Pelan Kecemasan*) photo.
- Affected files:
  - New: `app/static/data/n28a_indoor_nodes.json` (cleaned 154 verified room/facility nodes across Aras 1–5: 25 / 49 / 22 / 27 / 31).
  - Modified: `app/static/img/floorplans/n28a_aras4.png` (replaced hallucinated 3-lift shaft block at the corridor junction with the real Male/OKU/Female toilet core matching Aras 3 & the Aras 4 Emergency Plan photo, and removed hallucinated toilet stalls inside the three bottom-left utility rooms while keeping exact `1152 × 864` geometry and 0 px pin drift), `app/services/n28a_survey_service.py` (added `load_indoor_poi_directory` and updated calibrated N28A anchor defaults), `app/api/indoor.py` (added read-only `GET /api/indoor/poi/<building_id>`), `app/templates/index.html` (added `#indoor-hover-card`, `#indoor-search-wrap`, and `#indoor-poi-legend` inside the hidden `#indoor-view` container), `app/static/css/indoor.css`, `app/static/js/indoor.js` (category-colored 22 px POI pins, floating room detail hover/tap card, cross-floor room search & category filter pills, and outdoor-route shortcut button to open N28A floorplan), `app/static/js/n28a_survey.js` (auto-hydrates from `/api/indoor/poi/N28A` when no local draft exists), `tests/test_n28a_survey.py`, `docs/agent_handoff.md`.
  - F1–F11 statuses remain unchanged (`open` per prior scope; outdoor planner form, `base.html`, `style.css`, `responsive.css`, and `routing.js` were not modified).
- Decisions:
  - Kept outdoor routing (`GET /api/locations`, `POST /api/route`) and existing indoor DB tests (`GET /api/indoor/buildings`) 100% intact and outdoor-only while serving the 154-room interactive N28A directory via `GET /api/indoor/poi/N28A`, honoring the team's interactive-only indoor scope without indoor route calculation.
  - Applied only 13 unambiguous hygiene fixes to the raw survey JSON (whitespace trimming across 52 names, empty `N28A_L5_STAIRS_01` -> `Stair`, `N28a Lift` -> `N28A Lift`, `UTM-UC Satellite Lav` -> `UTM-UC Satellite Lab`, `Dicussion` -> `Discussion`, `06-10-01` on Aras 5 -> `05-10-01`, and `is_portal=false` on upper-floor emergency exits / technician office); flagged ambiguous room labels back to the user instead of guessing.
- Checks and results:
  - Visual QC on patched `app/static/img/floorplans/n28a_aras4.png` with all 27 Aras 4 pins overlaid confirmed zero coordinate drift and exact alignment of the 5 toilet pins inside the restored corridor-junction toilet core.
  - Live browser inspection on `http://127.0.0.1:5055/` and `http://127.0.0.1:5055/n28a-survey` verified: 0 console errors, 0 failed local requests, Wheelchair `N28 entrance` -> `N28A level 2 (bridge landing)` displays `Open N28A ->` opening directly to Aras 2, search `"Makmal Pengajaran 2"` highlights `02-34-01` with Room Detail Card, floor `4` switch cleanly refits the corrected Aras 4 floorplan, `OKU / Toilet` filter dims non-matching pins, and `/n28a-survey` renders all 154 verified nodes with zero overlap between the top-right floor rail and bottom-right zoom controls.
  - `node --check` passed on `app/static/js/indoor.js` and `app/static/js/n28a_survey.js`.
  - `pytest tests/test_n28a_survey.py tests/test_indoor.py -v`: 11 passed; full `pytest -q` regression suite: 109 passed.
  - Verified zero CJK characters across all modified/new repository files.
- Limitations: Impeccable skill/CLI is not installed on this machine; Block N28 interactive room POI directory has not been surveyed yet (gracefully returns empty `nodes: []`).
- Next steps: User authorized commit and push to `main`; exclude local generated `utm_n28a_indoor_survey.html` from commit, verify zero PDF/CJK leakage, merge `prototype/indoor-2d` cleanly into `main`, and push `origin/main`.

### Antigravity - 30 December 2026 - Remove Temporary Survey Pages from `main`

- Material user decision (30 Dec 2026): Field survey editors (`/survey`, `/osm-survey`, `/indoor-survey`, `/n28a-survey`) are temporary data-collection utilities only and are NOT part of the production website on `main`.
- Affected files:
  - Removed from `main` (preserved in commit `ff38fbf` on `prototype/indoor-2d`): `app/api/osm_survey.py`, `app/services/osm_survey_service.py`, `app/services/n28a_survey_service.py`, `app/templates/indoor_survey.html`, `app/templates/osm_survey.html`, `app/templates/n28a_survey.html`, `app/static/css/*_survey.css`, `app/static/js/*_survey.js`, `app/static/data/utm_osm_starter.json`, `scripts/export_portable_*.py`, `tests/test_osm_survey.py`, `tests/test_n28a_survey.py`.
  - Updated: `app/__init__.py` (production routes `/`, `/report`, `/admin/login`, `/admin` only), `app/api/__init__.py` (removed `osm_survey_bp`), `app/services/indoor_service.py` (inlined `load_indoor_poi_directory` serving `app/static/data/n28a_indoor_nodes.json`), `app/api/indoor.py`, `app/static/js/indoor.js` (removed `?survey=1` link), `tests/test_indoor.py` (verified `/api/indoor/poi/N28A` 154 rooms + HTTP 404 on removed survey routes), `docs/agent_handoff.md`.
- Kept on `main`: Full outdoor route planner, cognitive engine, reporting/admin APIs, interactive 2D building floorplans (`N28` & `N28A`, including the corrected `n28a_aras4.png`), and the 154 verified Block N28A room nodes (`app/static/data/n28a_indoor_nodes.json`) with hover cards and cross-floor search.

### Antigravity - 1 January 2027 - Full Codebase Inspection & Critical Review (`main`)

- Task: Conducted a read-only full-stack code audit and critical review of `main` (`app/cognitive/`, `app/api/`, `app/services/`, `app/database/`, `app/templates/`, `app/static/`, `scripts/`, `evaluation/`, `tests/`, `.github/workflows/tests.yml`, and documentation).
- Affected files: `docs/agent_handoff.md` (appended review log entry only; zero runtime, test, schema, or index files modified).
- F1-F11 reconciliation note: Top-of-file summary predates the `origin/frontend` merge (`20e3214`). In current `main` source, F1 (`revealResult` + `.planner.has-result`), F2 (sticky `#find-route` + compact mobile heading), F3 (`sessionStorage` `utm-access-trip-setup-v1`), F4 (`locationLabel` descriptions), F5 (`profileGuidance`), F6 (immediate `validateEndpoints`), F7 (`isMapAvailable` guard in `geolocation.js`), F8 (13-14px outdoor base scale), F9 (`#6b7178` switch track contrast), F10 (`Your campus. <br>Your way.`), and F11 (`44x44` `placeIcon` + `labelFlipped`) are **implemented** in outdoor planner code — **except** `indoor.css` currently regresses outdoor marker label visibility (`.place-marker-content span { opacity: 0; visibility: hidden }` hides labels on touch devices) and introduces sub-44px indoor controls (`22-34px`) and `10.5-11.5px` text. Live browser re-verification was not run during this code review, so F1-F11 should not be marked `verified` until those regressions are resolved and browser-tested.
- Key technical findings flagged to user:
  1. Cognitive engine bugs: `app/cognitive/rule_engine.py` returns `(True, "unknown_stairs")` / `(True, "unknown_slope")` before checking `verification_status == "disputed"`, allowing disputed edges with missing stair/slope values to bypass wheelchair hard exclusion; `app/cognitive/fuzzy_engine.py` defines `DEFAULT_STEP_COUNT = 12.0` for `stairs == "yes"` with `stair_count is None` but never uses it (defaults to `0.0` steps for `crutch`); `app/cognitive/route_engine.py` omits `R8` (`slope_too_steep`) and `disputed_data` from `_RULE_BY_REASON`; `app/cognitive/frames.py` and `knowledge_base.py` are unused and `resolve_location_to_node` ignores `profile` / `step_free_entrance_ids`.
  2. Backend & data issues: `app/services/report_service.py` marks every approved non-lift report (`uncut_kerb`, `stairs_unmarked`, `surface_damage`, etc.) as `is_blocked = 1` (blocking all profiles including `pedestrian`) and `_notify_cognitive_graph_updated()` calls nonexistent hooks on `route_engine`; `POST /api/route` reloads all SQLite tables per request and emits an invalid 1-point GeoJSON `LineString` when `start == destination`; `N28A_ENT` pixel coordinates diverge between `indoor_service.py` `(758, 362)` and `n28a_indoor_nodes.json` `(673, 150)`; `create_app()` seeds default `admin`/`admin123` credentials on an empty DB without loading `sample_graph.json`, and `config.py` relies on deprecated `FLASK_ENV`.
  3. Frontend, CI & evaluation gaps: `indoor.css` globally hides outdoor marker labels until `:hover` and hides `.map-demo-tag`, while using `22-34px` touch targets; `geolocation.js` never calls `POST /api/locations/nearest`; `routing.js` ignores `alternative_route` and `nearest_reachable_node` and offers no `query_time` UI; PWA files (`manifest.json`, `service-worker.js`, `pwa.js`), data pipeline scripts (`import_osm.py`, `preprocess_data.py`, `validate_data.py`), and `evaluation/*` remain placeholders; `.github/workflows/tests.yml` still runs `compileall` only instead of `pytest` and `node --check`; `README.md` is severely outdated.
- Checks and results:
  - `.\.venv\Scripts\python.exe -m pytest -q`: 99 passed in 28.45s.
  - `node --check` across all `app/static/js/*.js`: passed with 0 errors.
  - Inspected local `instance/iars.db` row counts (`buildings: 2, nodes: 5, edges: 14, reports: 0, admins: 1`) and verified zero CJK characters in `docs/agent_handoff.md`.
- Limitations: Static source + test execution audit only; no live browser or mobile hardware test executed in this session.
- Next steps: Prioritize fixing the `rule_engine.py` disputed-edge bypass and `fuzzy_engine.py` `DEFAULT_STEP_COUNT` bug, scoping `indoor.css` so outdoor labels and `>=44px` targets are preserved, wiring CI to run `pytest` + `node --check`, and completing the 5-landmark survey dataset and `evaluation/` benchmark scripts. All changes left unstaged and uncommitted per `AGENTS.md`.

### Antigravity - 1 January 2027 - Backend & Indoor Frontend Fixes (`main`)

- Task: Fixed backend and 2D indoor frontend review findings per user direction while leaving `app/cognitive/` untouched so its owner (Member 1) can apply cognitive engine fixes independently.
- Affected files:
  - Modified: `app/__init__.py`, `app/config.py`, `app/api/admin.py`, `app/api/reports.py`, `app/api/routes.py`, `app/database/connection.py`, `app/database/repository.py`, `app/database/schema.sql`, `app/services/indoor_service.py`, `app/services/report_service.py`, `app/templates/base.html`, `app/templates/index.html`, `app/static/css/indoor.css`, `app/static/js/indoor.js`, `data/sample/sample_graph.json`, `tests/test_api.py`, `tests/test_indoor.py`, `tests/test_reports.py`, `docs/agent_handoff.md`.
  - New: `app/services/security.py`.
  - Untouched by design: `app/cognitive/*` (Member 1 scope) and outdoor planner styles/scripts (`style.css`, `responsive.css`, `map.js`, `routing.js`, `geolocation.js`, `reports.js`, `admin.js`).
- Decisions & fixes applied:
  - Backend:
    - Profile-aware building frame entrance resolution (`repository.resolve_location_to_node`): `wheelchair` and `stroller` now prefer `step_free_entrance_ids` before falling back to `entrance_node_ids`.
    - Attribute-aware report moderation & baseline restoration (`report_service.py`, `schema.sql`, `connection.py`, `repository.py`): added `reports.edge_snapshot_json` additive migration so approving profile-specific barriers (`stairs_unmarked`, `uncut_kerb`, `narrow_path`, `steep_slope`, `surface_damage`) updates only the corresponding edge attributes instead of hard-blocking `pedestrian` with `is_blocked = 1`, and `resolve` restores the exact pre-report survey baseline (preserving pre-existing survey blocks). Wired `_notify_cognitive_graph_updated()` to `fuzzy_engine.reset_cache()` and `repository.invalidate_graph_cache()`.
    - Version-checked graph snapshot cache (`repository.get_graph_snapshot` keyed by `(db_path, mutation_version, PRAGMA data_version)`), RFC 7946-valid `Point` GeoJSON on same-location `/api/route` shortcut, Flask 3-compatible `IARS_ENV` / `SESSION_COOKIE_SECURE` config with production default-secret warnings, automatic `sample_graph.json` seeding on empty non-test development databases (`AUTO_SEED_SAMPLE_GRAPH`), per-IP sliding-window rate limits on failed `/api/admin/login` and `/api/reports` (`429`), and same-origin / form-MIME / CSRF-token protection on state-changing `/api/admin/*` endpoints (`403`).
  - Indoor frontend & coordinates:
    - Unified `N28A_ENT` `(673.0, 150.0)` and `N28A_L2` `(1003.0, 247.0)` across `indoor_service.py` and `data/sample/sample_graph.json` to match the verified on-site survey in `app/static/data/n28a_indoor_nodes.json`.
    - Scoped `indoor.css` strictly to `index.html` (removed from `base.html`), deleted the global `.place-marker-content span` hover-only override and `.map-demo-tag { display: none }` override so outdoor campus labels and prototype tags remain visible on touch devices, raised all indoor buttons, pills, inputs, and Leaflet `divIcon` marker hit boxes (`iconSize: [44, 44]`) to `>= 44 x 44 px` with readable `12-16px` text, added keyboard `Tab` / `Enter` / `Space` access on indoor POI markers, and removed the early `return` in `indoor.js` so surveyed POI directories coexist with routed `floor.nodes` and endpoint selection.
- Checks and results:
  - `python -m compileall -q app scripts tests run.py`: passed with 0 errors.
  - `node --check` on all `app/static/js/*.js`: passed with 0 errors.
  - `pytest -v`: **104 passed** (including 5 new backend & indoor regression tests).
  - Verified zero CJK characters across all modified/new repository files and left all changes unstaged and uncommitted per `AGENTS.md`.

### Claude Code - 1 January 2027 - Member 4 Data Contract v1.0 and Three-Way Benchmark

- Task: finish the Member 4 tooling on `feature/data-evaluation` (user request), covering issue #6, Phase 1, the barrier-definition part of Phase 2 and the Phase 4 tooling of `docs/field_survey_plan.md`. `origin/main` was merged into the branch first.
- Affected files:
  - Moved: `data/samples/synthetic/` -> `data/sample/synthetic/`, `doc/evaluation/` -> `docs/evaluation/`, `evaluation/sus/` -> `evaluation/usability/`.
  - New: `scripts/merge_survey.py`, `scripts/iars_app.py`, `evaluation/adapters/iars_adapter.py`, `tests/test_evaluation_engine.py`.
  - Modified: `data/schemas/*` (contract v1.0.0), the Member 4 scripts, `evaluation/weighted_baseline.py`, `evaluation/barrier_definition.json`, `evaluation/PROTOCOL.md`, synthetic data and queries, `tests/unit/test_data_pipeline.py`, `README.md` (tree only), `data/README.md`, `docs/data_dictionary.md`, `docs/ai_use_statement.md`, `docs/contribution_log.md`, `.gitignore`, and one path in the `scripts/init_database.py` docstring.
  - Scaffold placeholders kept as pointers to their replacements: `scripts/import_osm.py`, `scripts/preprocess_data.py`, `evaluation/benchmark.py`, `evaluation/metrics.py`, `evaluation/test_cases.csv`, `data/raw/field_survey.csv`.
- Decisions:
  - Barrier thresholds are Table 3.3 `slope_b` / `width_w` and hard limits are Table 3.2, both read from `mobility_profiles.py`; a test fails if they drift apart. Counting uncut kerbs for crutch, rough surfaces and obstacles is an evaluation choice that still needs Member 1's agreement.
  - The weighted baseline uses the same hard rules, inputs, defaults and A* as the engine with equal linear weights, fixed before any real run.
  - Indoor input to `merge_survey.py` is optional because the team chose an interactive floorplan without indoor routing.
  - `prepare_graph.py` now writes `nodes.geojson` and `edges.geojson` (scaffold names) instead of `campus_graph.geojson`.
- Checks and results: 
  - Full `pytest` suite at 00:48 local time: 141 passed, 1 failed. The failure is the clock-dependent test listed below; it also failed before these changes and passes with the clock set to 12:00.
  - `tests/unit/test_data_pipeline.py`: 36 passed with the standard library only. `tests/test_evaluation_engine.py`: 7 passed, including a hard-rule grid compared with `rule_engine.check_edge`.
  - Synthetic graph through merge -> validate -> prepare -> `init_database.py` (temporary database) -> `POST /api/route`: works.
  - `run_benchmark.py` with the real engine and the weighted baseline on synthetic data: runs end to end, 0 hard-rule violations. Labelled NOT EVIDENCE.
  - `osm_to_candidates.py` on the raw OSM export from `feature/osm-candidates`: 115 nodes, 104 edges; it still needs human completion (building entrances, all accessibility attributes).
  - `python -m compileall` (the current CI check): passed.
- Findings for other members (not changed here):
  - Member 1, `app/cognitive/rule_engine.py` `check_edge`: the unknown-stairs and unknown-slope returns come before the disputed-data check, so a wheelchair route may use a `disputed` edge when its stairs or slope is unknown. The disputed check should run first.
  - Member 1, `app/cognitive/route_engine.py` `_RULE_BY_REASON`: `slope_too_steep` -> `R8` is still missing (already listed in Phase 2).
  - Member 2, `tests/test_api.py` `test_difficult_threshold_forwarded_and_error_content_negotiation`: sends no `query_time`, so it fails when the suite runs outside the test lift's opening hours. Pass a fixed `query_time`.
- Limitations: no surveyed outdoor graph and no SUS responses exist yet, so there are no reportable evaluation results. Synthetic benchmark numbers are not evidence.
- Next steps: field survey (issue #3) into `data/raw/survey/outdoor/`, then the commands in `scripts/USAGE.md`; agree `barrier_definition.json` and the reading of criterion 4 before the final run; SUS sessions. All changes left unstaged and uncommitted for the user.

### Claude Code - 1 January 2027 - Member 4 Evaluation Aligned with the Design Report

- Task: fix input-checking bugs and add the metrics, failure cases and usability forms of design report draft v0.2 (user request), on `feature/data-evaluation` (PR #8).
- Affected files:
  - New: `scripts/iars_design.py`, `scripts/run_failure_cases.py`, `scripts/run_sensitivity.py`, `evaluation/queries/pairs_template.json`, `evaluation/queries/pairs_synthetic.json`, `docs/evaluation/PARTICIPANT_INFORMATION.md`, `docs/evaluation/CONSENT_FORM.md`, `docs/evaluation/TASK_SCRIPT.md`.
  - Modified: `scripts/iars_data.py`, `generate_queries.py`, `run_benchmark.py`, `score_sus.py`, `validate_data.py`, `USAGE.md`, `data/schemas/fields.json` (adds `design_attributes`), `evaluation/PROTOCOL.md`, the SUS template and questionnaire, both Member 4 test files, `docs/ai_use_statement.md`, `docs/contribution_log.md`.
- Fixed: NaN/infinite numbers, `stairs=yes` with 0 steps, empty tables, non-UTF-8 files, semicolon files, extra cells and blank Excel rows in the survey CSVs; decimal answers and repeated participant ids in the SUS file.
- Decisions:
  - The design report criteria (Table 3) come first in `summary.md`; the proposal criteria and the independent barrier count stay as a second view, because the design report's barrier uses the engine's own fuzzy score.
  - The final query set is 5 chosen pairs x 4 profiles x 2 weather states. Test pairs and calibration pairs may not overlap.
- Checks and results:
  - Full `pytest`: 150 passed, 1 failed at 02:04 local time. The failure is the clock-dependent Member 2 test already listed; all of `tests/test_api.py` passes with the clock at 12:00.
  - `run_failure_cases.py` on synthetic data: E2, E4, E6, E7, E8 pass; E1 and E3 fail (below); E5 is a manual browser check.
  - `run_benchmark.py` and `run_sensitivity.py` run end to end on synthetic data. NOT EVIDENCE.
- Findings for other members (not changed here):
  - Member 1, E1, `app/cognitive/route_engine.py` `_unreachable_response`: when approved blocks cut off the destination, `blocking_barriers` is empty because `_baseline_adjacency` already removed the blocked edges. The design report expects the barriers in the response.
  - Member 2, E3, `app/config.py` and `.env.example`: `MAX_SNAP_DISTANCE_M` is 100, the design report says 50 m.
  - Member 1, fuzzy rule F11: a flat, wide, covered path with tiles (or an unknown surface) gets a factor of exactly 2.0, so it counts as a difficult edge in 6a and 6b.
  - Team, criterion 6a: it can be impossible to meet when the shortest route breaks a hard rule. Its stairs count as a hard violation, not as a difficult edge, so a legal detour may have more difficult edges. All 10 misses on the synthetic set are of this kind. Decide the reading before the final run.
- Limitations: no surveyed graph and no SUS responses exist yet. The report button (E1), E5, live location and PWA installation need a check on a device.
- Next steps: field survey (issue #3), fill in `evaluation/queries/pairs_final.json`, the commands in `scripts/USAGE.md`, SUS sessions with at least 8 participants. All changes left unstaged and uncommitted for the user.

### Antigravity - 1 January 2027 - Align 50m Snap Limit, Fix Clock-Dependent Tests & Merge PR #8 (`main`)

- Task: Resolved Member 2 backend/test items flagged in PR #8 (`feature/data-evaluation`), resolved the `docs/agent_handoff.md` merge conflict, verified the combined test and failure-case suites, and merged PR #8 into `main` per user request.
- Affected files:
  - Pre-merge fix (`f2aae06`): `app/config.py`, `.env.example`, `tests/conftest.py`, `tests/test_api.py`, `tests/test_indoor.py`, `tests/test_reports.py`.
  - Merged from `origin/feature/data-evaluation` (`456d016`, PR #8, closes #6): Member 4 data schemas v1.0.0, synthetic sample graph, pipeline & evaluation scripts (`scripts/*`, `evaluation/*`), usability evaluation protocol/forms (`docs/evaluation/*`), and unit/integration test suites (`tests/unit/test_data_pipeline.py`, `tests/test_evaluation_engine.py`), with `docs/agent_handoff.md` conflict resolved preserving both branches' entries.
- Decisions & fixes applied:
  - Lowered `MAX_SNAP_DISTANCE_M` default from `100` to `50` in `app/config.py`, `.env.example`, and `tests/conftest.py` to match Design Report Table 12 (50 m snap threshold, fixing failure case `E3`).
  - Added explicit `"query_time": "10:00"` to route requests in `tests/test_api.py`, `tests/test_reports.py`, and `tests/test_indoor.py` so automated tests remain deterministic outside `E_RAMP_1`'s `07:00-22:00` opening hours.
  - Preserved cognitive-engine ownership boundaries (`app/cognitive/*` untouched; failure case `E1` tracked on Member 1's GitHub Issue #9).
- Checks and results:
  - Full `pytest` suite after merge (executed after 22:00 local time): all 156 tests passed (`0` failures).
  - `scripts/run_failure_cases.py` on `data/sample/synthetic`: `E2`, `E3`, `E4`, `E6`, `E7`, and `E8` all `PASS` (`E1` tracked under Member 1 Issue #9; `E5` manual browser check).
  - `python -m compileall -q app scripts tests evaluation run.py`: passed with 0 errors; zero CJK characters across repository files.
- Limitations: Field survey outdoor graph (`#3`), cognitive engine fixes (`#9`, `#10`), outdoor frontend/PWA completion (`#11`-`#13`), and real benchmark/SUS runs (`#14`, `#15`) remain tracked on GitHub Issues.
- Next steps: Complete outdoor field survey and teammate issues `#9`-`#15`.

### Claude Code - 1 January 2027 - Cognitive Engine Fixes for Issue #9 and Part of Issue #10

- Task: fix every item of Issue #9 and the first item of Issue #10 (user request, Member 1, owner of `app/cognitive/`), on `fix/cognitive-issues-9-10`. The user authorized creating, committing to and pushing this branch only; no push to `main`, merge or force-push.
- Affected files: `app/cognitive/` (`rule_engine.py`, `fuzzy_engine.py`, `route_engine.py`, `explanation.py`, `frames.py`, `knowledge_base.py`), `tests/test_rule_engine.py`, `tests/test_fuzzy_engine.py`, `tests/test_routing.py`, `tests/test_knowledge_base.py`, `docs/rule_base.md`, `docs/fuzzy_design.md`, `docs/ai_use_statement.md`, `docs/contribution_log.md`. Nothing in `app/api`, `app/database`, `app/services`, `evaluation/` or `scripts/` was changed.
- Issue #9 (implemented and covered by tests that failed before the fix):
  - Disputed data is checked before unknown stairs and unknown slope, after R1-R8. Wheelchair is blocked; other profiles pass and keep every warning.
  - Crutch edges with `stairs = "yes"` and no count use 12 steps instead of 0.
  - Barriers report `R8` for `slope_too_steep` and `DATA` for `disputed_data` (user decision: the report has no R number for it).
  - `blocking_barriers` is filled when blocked or out-of-service edges cut off the destination (E1). The extra search is for diagnosis only.
  - `DEFAULT_STALE_DAYS` is 183, matching `DATA_STALE_DAYS`.
  - Fuzzy control systems are cached by profile only.
- Issue #10, first item (implemented and tested): a lift edge without `open_hours` uses `lift_open`/`lift_close` of its end nodes' building for R6. Edge hours win. Unknown hours, and `lift_available = "no"`, give a warning and never block.
- Decision made during the work: a lift joining two buildings with different hours counts as having unknown hours, so both directions behave the same and no hours are guessed.
- Checks and results:
  - Full `pytest`: 156 passed before, 177 after Issue #9, 194 after Issue #10.
  - `scripts/run_failure_cases.py` on `data/sample/synthetic` (output kept outside the repository): E1 was FAIL and is now PASS; E2, E3, E4, E6, E7 and E8 PASS; E5 remains a manual browser check.
  - 704 route queries on the two sample graphs, compared before and after: no route, cost or barrier changed. The only difference is "183 days" instead of "180 days" in the stale-data warning.
- Limitations: `lift_days` (for example `Mon-Fri`) is not checked, because a request has no day. The sample graphs do not contain the data that triggers most of these fixes, so surveyed data may give different routes. Manual review by Member 1 is still to be completed.
- Open, not changed here:
  - Fuzzy rule F11 (not UI finding F11), surface scores and `DIFFICULT_SEGMENT_THRESHOLD`: team decision.
  - `evaluation/barrier_definition.json` and criterion 6a: Member 1 and Member 4 to agree.
  - Fuzzy thresholds: wait for survey data (issue #3).
  - Member 4, `evaluation/weighted_baseline.py`: it calls `filter_edges` directly and does not use building lift hours, so it can use a lift the engine treats as closed when only the building has hours.
- Next steps: Member 1 reviews and opens the pull request (closes #9, part of #10).
