# Data dictionary

The machine-readable contract is [fields.json](fields.json); `scripts/validate_data.py` enforces it.
Other members (SQLite tables, fuzzy inputs, map layers) should read from the same names.

A **blank cell means unknown**. Unknown is never treated as accessible; the recommender should
treat it as a risk and warn the user.

Three tables, all CSV, one directory per dataset: `nodes.csv`, `edges.csv`, `buildings.csv`.

## nodes.csv
| Column | Type | Notes |
|---|---|---|
| node_id* | text | unique, e.g. `J01`, `N28A_E1` |
| name | text | label |
| node_type* | building / entrance / junction | |
| building_id | text | required for `entrance`; must exist in buildings.csv |
| lat*, lon* | decimal degrees | WGS84 |
| source* | osm / field_survey / synthetic | |
| osm_ref | text | e.g. `node/123` |
| observed_date | YYYY-MM-DD | recommended; old dates trigger a stale warning |
| verification_status* | verified / unverified / disputed | |
| notes | text | |

## edges.csv (undirected walkway segments)
| Column | Type | Notes |
|---|---|---|
| edge_id*, from_node*, to_node* | text | parallel edges between the same nodes are allowed |
| distance_m* | metres | must be >= straight line (keeps the A* heuristic admissible) |
| stairs, ramp | yes / no / unknown | |
| stair_count | int | when stairs = yes |
| slope_deg | 0-45 | absolute steepest sustained slope |
| width_m | 0.3-10 | narrowest clear width |
| surface | smooth_paved / rough_paved / tiles / gravel / grass / dirt / unknown | |
| covered | yes / partial / no / unknown | shelter from rain |
| obstacles | text | `none` = checked and clear, blank = unknown |
| source*, osm_ref, observed_date, verification_status*, surveyor, notes | | provenance; surveyor is an anonymous code |

Success criterion 1 ("every walkway has stairs, ramp, slope, width and cover") is measured over
`stairs, ramp, slope_deg, width_m, covered` by `validate_data.py`.

## buildings.csv (frames)
| Column | Type | Notes |
|---|---|---|
| building_id*, name* | text | |
| entrance_node_ids | `;` separated node ids | |
| lift_available | yes / no / unknown | |
| lift_open, lift_close | HH:MM | needed when lift_available = yes |
| lift_days | text | `daily`, `Mon-Fri`, ... |
| ramp_locations | text | free text or `;` separated node/edge ids |
| source*, observed_date, verification_status*, notes | | provenance |

`*` = required.

## Processed outputs (`prepare_graph.py`)
`campus_graph.geojson` (Point per node, LineString per edge, all attributes in `properties`),
`buildings.json`, normalised CSVs and `data_quality_report.json`. Edge geometry is the straight line
between its two nodes.
