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
