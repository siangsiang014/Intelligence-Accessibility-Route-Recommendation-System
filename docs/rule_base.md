# Rule base (hard IF-THEN constraints)

Implemented in `app/cognitive/rule_engine.py` with profile limits from
`app/cognitive/mobility_profiles.py`, following the Design report Table 3.2
plus rule R8. Evaluation order is fixed: the first failing rule wins and
returns its reason code. **Rules are never relaxed** — when no route
satisfies them the API returns `reachable: false` with the blocking
reasons and barriers instead of weakening a constraint (Design report
Section 3.2).

## Rules R1–R8

| Rule | Profiles | Condition | Reason code | Justification |
|------|----------|-----------|-------------|---------------|
| R1 | wheelchair | steps > 0 removes the edge | `stairs_excluded` | A wheelchair user cannot traverse steps at all. |
| R2 | wheelchair | uncut kerb removes the edge | `uncut_kerb_excluded` | A wheelchair cannot mount an uncut kerb without a drop curb. |
| R3 | stroller | steps > 0 removes the edge | `stairs_excluded` | Pushing a stroller up/down steps is unsafe; ramps required. |
| R4 | stroller | uncut kerb removes the edge | `uncut_kerb_excluded` | A stroller cannot mount an uncut kerb. |
| R5 | all | blocked walkway removes the edge | `edge_blocked` | Admin-verified blockage reports (Construction, flooding, obstacles). |
| R6 | all | broken lift, or query time outside lift operating hours | `facility_out_of_service` / `outside_operating_hours` | A broken or closed lift is impassable for every profile; hours ranges crossing midnight (e.g. `22:00-06:00`) are handled. |
| R7 | wheelchair | narrowest width < 0.815 m removes the edge | `width_too_narrow` | ADA 2010 section 403.5.1 minimum clear width (815 mm). |
| R8 | wheelchair | slope > 8° removes the edge | `slope_too_steep` | Wheelchair-propulsion safety limit; above 8° self-propulsion becomes unsafe, per Design report. |
| DATA | wheelchair | disputed verification status removes the edge | `disputed_data` | Data trust: disputed measurements are never assumed accessible for the most constrained profile. |

`DATA` is the id reported in `blocking_barriers[].rule` for disputed data.
The Design report gives this rule no R number, so the engine uses its own
label. It is checked after R1–R8 and before the missing-data warnings, so
a disputed edge is blocked for wheelchair even when its stairs or slope is
unknown.

Crutch/elderly has **no hard stairs rule** (Design report Table 3.2):
stairs are allowed and scored by the fuzzy system (rules F9/F10).

## Missing-data handling

Missing or unknown values are never silently trusted and never assumed
inaccessible (except where the profile explicitly distrusts unknown
data):

- `stairs = "unknown"` → usable with an `unknown_stairs` warning
  (stair_count > 0 still counts as steps for R1/R3).
- `slope_deg = None` → R8 is **not** triggered; the edge carries an
  `unknown_slope` warning and the fuzzy engine assumes a cautious
  default slope (Table 3.3 `default_slope_deg`).
- `width_m = None` → R7 is not triggered; warning only.
- `open_hours` missing on a lift edge → taken from the building frame (see
  below). If the frame has no usable hours either, the lift stays open
  with a "Lift hours are unknown" warning.
- `open_hours` missing on any other edge, or unparseable → always open.
- `verification_status = "disputed"` → blocked for wheelchair
  (`disputed_data`), usable with a warning for the other profiles.

An edge can have several of these problems at once. `check_edge` returns
only the first code, but the route warnings are built from the edge
attributes (`explanation.build_warnings`), so the user sees all of them.

Data older than 183 days (`explanation.DEFAULT_STALE_DAYS`, the same value
as the backend's `DATA_STALE_DAYS`) gives a warning and never blocks.

All enum comparisons are string comparisons (`edge.get("stairs") == "yes"`)
against the database enumerations in `app/database/schema.sql`; truthiness
is never used.

## Lift hours from building frames (R6)

Implemented in `app/cognitive/frames.py`. A lift edge belongs to the
building(s) of its two end nodes (`building_id`).

1. Hours on the edge (`open_hours`) always win.
2. Otherwise the building's `lift_open` and `lift_close` are used for R6.
3. If no building has usable hours, or the lift joins two buildings whose
   hours differ, the hours count as unknown: the lift stays usable and the
   route carries a warning.

If the building's `lift_available` is `"no"` but a route uses a lift there,
the route carries a warning. It is not blocked, because the two records
contradict each other and R6 only acts on a confirmed broken or closed
lift.

`lift_days` is not checked, because a route request has a time but no day.

## Barriers when no route exists

`blocking_barriers` lists the edges that fail a rule on the shortest path
by distance. That path normally leaves out blocked and out-of-service
edges. If those closed edges are what cuts off the destination, no such
path exists, so the search runs again over all edges to find the barriers.
This second path is used for diagnosis only and is never returned as a
route.

## Output

`filter_edges(edges, profile, query_time)` returns `(usable_edges,
blocking_reasons)`: the edges that pass every rule, and the set of
blocking reason codes found among excluded edges. Warning codes
(`unknown_stairs`, `unknown_slope`, `disputed_data`) surface as
per-route warnings in the API response, not as blocking reasons.
