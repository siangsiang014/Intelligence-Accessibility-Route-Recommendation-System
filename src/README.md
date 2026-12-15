# Source layout

`iars/` holds the planned Python application. Each component directory is a
placeholder; no algorithms or application entry points are implemented yet.

| Directory | Responsibility |
| --- | --- |
| `knowledge/` | Graph nodes and walkways, building facility frames, schema validation and verification metadata. |
| `reasoning/` | Auditable IF-THEN constraints for mobility profiles and lift operating hours. |
| `fuzzy/` | Mamdani inference using slope, width, surface condition and weather, with cover considered during rain. |
| `routing/` | A* over accessibility costs, plus a separate distance-only Dijkstra baseline. |
| `services/` | Coordinate routing requests and produce explanations and uncertainty warnings. |
| `reports/` | Collect inaccessible-path reports and apply map changes only after administrator verification. |
| `storage/` | Load and persist map data, building frames, reports and verification records. |
| `web/` | Web entry points and interface, including profile selection, map, rain toggle and report review. |

Keep core algorithms independent of the eventual web framework. Use consistent
units for coordinates, distance, slope and width. A*'s straight-line heuristic
requires valid distance data and compatible units; difficulty factors must be
at least 1. Unknown accessibility attributes must remain distinguishable from
verified absence of a barrier.
