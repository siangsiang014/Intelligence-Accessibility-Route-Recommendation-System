# API Specification (v1.1 — Aligned with Design Sections 2.0 & 3.0)

This document defines the REST API contract between Frontend (Member 3),
Backend (Member 2), Cognitive Engine (Member 1) and Data Layer (Member 4).

## Conventions

- **Base URL**: `/api`
- **Content-Type**: `application/json`
- **Coordinate order**:
  - GeoJSON `geometry.coordinates` strictly uses `[longitude, latitude]` (RFC 7946).
  - Convenience Leaflet fields (`position`, `leaflet_points`) explicitly use `[latitude, longitude]`.
- **Profiles**: `wheelchair`, `crutch`, `stroller`, `pedestrian`.
- **Weather / Rain**: accepts `weather` (`"clear"` or `"raining"`), `rain` (boolean, per Section 3.4), or `raining` (boolean).
- **Query time**: optional `query_time` (or `time`) in `"HH:MM"` 24-hour format (defaults to current server local time), used by hard rule **R6** to evaluate lift/edge operating hours.
- **Stale data threshold**: edges surveyed more than **183 days** ago (or undated) trigger a staleness warning (`DATA_STALE_DAYS = 183`).
- **Missing data semantics**: unknown or unverified attributes are never assumed to be accessible; edges remain usable unless excluded by hard rules **R1–R8** (including wheelchair disputed-data exclusion), and emit explicit warnings.
- **Privacy**: Foreground GPS tracking stays in the browser. The backend never stores personal location history.
- **Error envelope**:

```json
{
  "error": "validation_error",
  "message": "Human-readable description of the problem.",
  "details": {}
}
```

---

## Endpoints

### 1. `GET /api/locations`

Returns selectable campus nodes enriched with building frame details (entrances with main entrance first, step-free entrances, lift availability/hours, ramps, and accessible toilet). Each entry uses its unique `node_id` as `id` so buildings with multiple entrances remain individually selectable.

Optional query parameter `?include_junctions=true|false`:
- Omitted (default): hides unnamed raw transit junctions (where `node_type == "junction"`, `building_id` is null, and `name == node_id`) while keeping named campus landmarks and all building/entrance nodes.
- `true`: returns all nodes including raw transit junctions.
- `false`: strictly excludes all `junction` nodes.

**Response `200 OK`**:
```json
{
  "locations": [
    {
      "id": "N28A_ENT",
      "node_id": "N28A_ENT",
      "name": "N28A Entrance",
      "description": "Faculty of Computing (N28A)",
      "node_type": "entrance",
      "building_id": "N28A",
      "level": 1,
      "position": [1.564727, 103.637297],
      "coordinates": [103.637297, 1.564727],
      "verification_status": "verified",
      "observed_date": "2026-12-15",
      "facilities": {
        "entrance_node_ids": "N28A_ENT",
        "step_free_entrance_ids": "N28A_ENT",
        "lift_available": "yes",
        "lift_open": "07:00",
        "lift_close": "22:00",
        "lift_days": "daily",
        "ramp_locations": "Main entrance ramp",
        "accessible_toilet": "yes",
        "facilities": ""
      }
    }
  ]
}
```

### 2. `GET /api/pathways`

Returns campus edges as a GeoJSON `FeatureCollection` with accessibility attributes (`edge_type`, `distance_m`, `stairs`, `stair_count`, `ramp`, `slope_deg`, `width_m`, `surface`, `surface_score`, `kerb`, `covered`, `slippery_when_wet`, `open_hours`, `in_service`, `is_blocked`, `verification_status`, `observed_date`, `source`).

### 3. `GET /api/profiles`

Returns the four supported mobility profiles (`wheelchair`, `crutch`, `stroller`, `pedestrian`) and their constraint summaries aligned with Rules **R1–R8**.

### 4. `POST /api/locations/nearest`

Maps a browser foreground GPS coordinate to the nearest campus node without storing the coordinate.

**Request**: `{"lat": 1.56405, "lon": 103.63802}`

### 5. `POST /api/route`

Computes an accessible route following the Design Section 3.4 pipeline:
1. Validate start, destination, profile, rain/weather, and time; convert building IDs to their first listed entrance node.
2. If start and destination resolve to the same node, return `200 OK` immediately with `distance_m: 0.0`.
3. Compute the distance-only Dijkstra baseline (removing only blocked walkways and broken lifts).
4. Filter edges using hard rules **R1–R8** (`width < 0.815 m` for wheelchair R7, `slope > 8 deg` for wheelchair R8, wheelchair disputed-edge exclusion, uncut kerbs R2/R4, stairs R1/R3, blocked R5, broken/closed lift R6) and run admissible A\*.
5. If the route uses a lift edge, compute a lift-free backup route (`alternative_route`). If a lift on the route has a pending unverified barrier report, show the backup route first and place the lift route in `alternative_route`.
6. If no route exists, never relax hard rules: return `reachable: false` with `blocking_barriers` on the shortest path and `nearest_reachable_node`.
7. Generate template-based explanation (distance delta, avoided barriers, covered share) and warnings (difficult segments `>= 2.0`, unverified/incomplete edges, stale `> 183 days` edges, lift dependency, pending reports).

**Request**:
```json
{
  "start": "N28A",
  "destination": "UTM_DIGITAL",
  "profile": "wheelchair",
  "rain": true,
  "query_time": "14:30"
}
```

**Response `200 OK`** (feasible route):
```json
{
  "reachable": true,
  "engine": "cognitive_astar",
  "start": "N28A",
  "destination": "UTM_DIGITAL",
  "profile": "wheelchair",
  "weather": "raining",
  "rain": true,
  "query_time": "14:30",
  "distance_m": 245.0,
  "accessibility_cost": 281.5,
  "step_free": true,
  "covered_ratio": 0.82,
  "difficult_segments": 0,
  "uses_lift": false,
  "expanded_nodes": 4,
  "node_ids": ["N28A_ENT", "J01", "UTM_DIGITAL_ENT"],
  "edge_ids": ["E01", "E05"],
  "geometry": {
    "type": "LineString",
    "coordinates": [[103.637297, 1.564727], [103.638907, 1.562515]]
  },
  "leaflet_points": [[1.564727, 103.637297], [1.562515, 103.638907]],
  "explanation": "This route is 45 m longer than the shortest route because it avoids 1 stair section(s). 82% of the route is covered for rain.",
  "warnings": [
    "1 segment(s) have unverified or incomplete accessibility data: E05."
  ],
  "baseline_comparison": {
    "shortest_distance_m": 200.0,
    "extra_distance_m": 45.0,
    "extra_distance_pct": 22.5,
    "barriers_avoided": 1,
    "baseline_expanded_nodes": 5
  },
  "alternative_route": null,
  "response_time_ms": 14.2
}
```

**Response `200 OK`** (no feasible route — no hard rules relaxed):
```json
{
  "reachable": false,
  "engine": "cognitive_astar",
  "start": "N28A",
  "destination": "N28",
  "profile": "wheelchair",
  "weather": "clear",
  "rain": false,
  "query_time": "23:30",
  "explanation": "No feasible route found for the wheelchair profile under active constraints at 23:30. Shortest path blocked by: E_STAIRS (R1: stairs_excluded). Nearest reachable point is N28A Entrance (122.1 m from destination).",
  "blocking_reasons": ["stairs_excluded"],
  "blocking_barriers": [
    { "edge_id": "E_STAIRS", "rule": "R1", "reason": "stairs_excluded" }
  ],
  "nearest_reachable_node": {
    "node_id": "N28A_ENT",
    "name": "N28A Entrance",
    "distance_to_destination_m": 122.1,
    "distance_from_start_m": 0.0,
    "position": [1.564727, 103.637297],
    "coordinates": [103.637297, 1.564727]
  },
  "warnings": [
    "Hard accessibility constraints were not relaxed. Try another time window, check alternative entrances, or verify temporary blocks."
  ],
  "response_time_ms": 4.1
}
```

**Error statuses**: `400` (invalid input), `404` (unknown start or destination), `500` (internal error).

### 6. `POST /api/reports`

Submits a user report of an inaccessible or blocked walkway or broken lift. Reports enter `pending` status and do **not** modify the graph until an administrator approves them.
Valid `issue_type` values: `blocked`, `stairs_unmarked`, `broken_lift`, `uncut_kerb`, `narrow_path`, `steep_slope`, `surface_damage`, `flooding`, `other`.

### 7. `POST /api/admin/login`, `POST /api/admin/logout` & `GET /api/admin/session`

Authenticates an administrator using a server-side session cookie (`HttpOnly`, `SameSite=Lax`).

### 8. `GET /api/admin/reports` (Admin session required)

Lists submitted reports. Optional query parameter `?status=pending|approved|rejected|resolved`.

### 9. `PATCH /api/admin/reports/<report_id>` (Admin session required)

Approves, rejects, or resolves a report and synchronizes paired bidirectional edges (`edge_id` and `edge_id_REV`). Enforces valid state transitions (`pending → approve|reject`, `approved → resolve`); invalid transitions return `409 Conflict` (`invalid_state_transition`):
- `action: "approve"` (from `pending` only):
  - For `issue_type == "broken_lift"`, sets `edges.in_service = 0` (**R6**).
  - For other edge reports, sets `edges.is_blocked = 1` (**R5**).
  - Triggers cognitive engine cache refresh if registered.
- `action: "reject"` (from `pending` only) → marks report `rejected`; graph unchanged.
- `action: "resolve"` (from `approved` only) → marks report `resolved`; restores `in_service = 1` or `is_blocked = 0` once no other approved reports of that category remain on the edge pair, and triggers cognitive cache refresh.
