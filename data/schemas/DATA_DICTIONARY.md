# Data dictionary (Unified CSV Contract v1.0)

The machine-readable contract is [fields.json](fields.json); `scripts/validate_data.py` enforces it. It follows
section 2.5 of [docs/field_survey_plan.md](../../docs/field_survey_plan.md) and matches `app/database/schema.sql`.

A **blank cell means unknown**. Unknown is never treated as accessible; the app warns about it. The two exceptions
have a default: `in_service` = yes and `is_blocked` = no.

One directory per dataset with three CSV files. `*` = required.

## nodes.csv (14 columns)
| Column | Type | Notes |
|---|---|---|
| node_id* | text | `N28A_ENT`, `OUT_J01`, `N28_L1_CORR_01` |
| name* | text | label; same as `node_id` for hidden junctions |
| node_type* | building / entrance / junction / level | |
| building_id | text | required for entrances and indoor nodes; must exist in buildings.csv |
| level* | int | 0 outdoor ground, 1-5 indoor floors |
| lat*, lon* | decimal degrees | WGS84 |
| indoor_x, indoor_y | pixels >= 0 | floorplan position; blank outdoors |
| source* | osm / field_survey / synthetic | |
| osm_ref | text | e.g. `node/123` |
| observed_date* | YYYY-MM-DD | older than 183 days gives a stale warning |
| verification_status* | verified / unverified / disputed | |
| notes | text | |

## edges.csv (26 columns, undirected)
Record each segment once. `init_database.py` creates the `<edge_id>_REV` direction.

| Column | Type | Notes |
|---|---|---|
| edge_id*, from_node*, to_node* | text | `OUT_E01`; parallel edges between the same nodes are allowed |
| edge_type* | walkway / ramp / stairs / bridge / lift / corridor / road | `stairs` needs `stairs=yes` |
| distance_m* | metres | >= straight line; up to 0.5 m short is raised, more is an error |
| stairs, ramp | yes / no / unknown | stairs: rules R1, R3 |
| stair_count | int | when stairs = yes |
| slope_deg | 0-45 | absolute steepest sustained slope; rule R8 |
| width_m | 0.3-50 | narrowest clear width; rule R7 |
| surface | smooth_paved / rough_paved / tiles / gravel / grass / dirt / unknown | |
| kerb | none / cut / uncut / unknown | rules R2, R4 |
| covered | yes / partial / no / unknown | shelter from rain |
| slippery_when_wet | yes / no / unknown | |
| obstacles | text | `none` = checked and clear |
| shared_with_vehicles | yes / no | walking on a road or parking lot |
| open_hours | HH:MM-HH:MM | lifts and restricted paths; overnight allowed; rule R6 |
| in_service | yes / no | no = broken lift; rule R6 |
| is_blocked | yes / no | rule R5 |
| waypoints_json | `[[lat,lon],...]` | points between the two nodes of a curved path |
| source*, osm_ref, observed_date*, verification_status*, surveyor, notes | | surveyor is a code S1-S4 |

Success criterion 1 is measured over `stairs, ramp, slope_deg, width_m, covered`.

## buildings.csv (16 columns)
| Column | Type | Notes |
|---|---|---|
| building_id*, name* | text | `N28`, `N28A`, `N24`, `OSMAN` (Nasi Kandar Osman), `UTM_DIGITAL` |
| description | text | |
| entrance_node_ids* | `;` separated node ids | main entrance first |
| step_free_entrance_ids | `;` separated node ids | must also be in `entrance_node_ids` |
| lift_available* | yes / no / unknown | |
| lift_open, lift_close | HH:MM | needed when lift_available = yes |
| lift_days | text | `daily`, `Mon-Fri`, `Sun-Thu` |
| ramp_locations | text | |
| accessible_toilet* | yes / no / unknown | |
| facilities | `;` separated text | |
| source*, observed_date*, verification_status*, notes | | provenance |

## Processed outputs (`prepare_graph.py`)
Normalised CSVs, `nodes.geojson`, `edges.geojson` (waypoints included), `buildings.json` and
`data_quality_report.json`. GeoJSON positions are `[lon, lat]`; `waypoints_json` is `[lat, lon]`.
