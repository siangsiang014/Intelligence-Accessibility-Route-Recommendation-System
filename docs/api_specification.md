# API Specification (Frozen v1.0 — Phase 2)

This document defines the agreed REST API contract between Frontend (Member 3),
Backend (Member 2), Cognitive Engine (Member 1) and Data Layer (Member 4).

## Conventions

- **Base URL**: `/api`
- **Content-Type**: `application/json`
- **Coordinate order**:
  - GeoJSON `geometry.coordinates` strictly uses `[longitude, latitude]` (RFC 7946).
  - Convenience Leaflet fields (`position`, `leaflet_points`) explicitly use `[latitude, longitude]`.
- **Profiles**: `wheelchair`, `crutch`, `stroller`, `pedestrian`.
- **Weather**: `"clear"` or `"raining"` (backend also accepts boolean `raining` for backwards compatibility with early frontend mocks).
- **Query time**: optional `query_time` in `"HH:MM"` 24-hour format (defaults to current server local time) used to evaluate building lift operating hours.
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

Returns selectable campus destinations/nodes and building facility frames.

**Response `200 OK`**:
```json
{
  "locations": [
    {
      "id": "N28A",
      "node_id": "N28A_ENT",
      "name": "N28A",
      "description": "Faculty of Computing (N28A)",
      "node_type": "entrance",
      "building_id": "N28A",
      "position": [1.564711, 103.637523],
      "coordinates": [103.637523, 1.564711],
      "verification_status": "verified",
      "facilities": {
        "lift_available": "yes",
        "lift_open": "07:00",
        "lift_close": "22:00",
        "lift_days": "daily",
        "ramp_locations": "Main entrance"
      }
    }
  ]
}
```

### 2. `GET /api/pathways`

Returns campus walkways as a GeoJSON `FeatureCollection` with accessibility attributes and status flags (`is_blocked`, `in_service`, `verification_status`).

**Response `200 OK`**:
```json
{
  "type": "FeatureCollection",
  "features": [
    {
      "type": "Feature",
      "id": "E01",
      "geometry": {
        "type": "LineString",
        "coordinates": [[103.638064, 1.563941], [103.637297, 1.564727]]
      },
      "properties": {
        "edge_id": "E01",
        "from_node": "N28_ENT",
        "to_node": "N28A_ENT",
        "distance_m": 120.0,
        "stairs": "no",
        "ramp": "yes",
        "slope_deg": 3.5,
        "width_m": 1.8,
        "surface": "smooth_paved",
        "covered": "yes",
        "is_blocked": false,
        "in_service": true,
        "verification_status": "verified",
        "observed_date": "2026-12-15"
      }
    }
  ]
}
```

### 3. `GET /api/profiles`

Returns the four supported mobility profiles and their hard-constraint summaries.

**Response `200 OK`**:
```json
{
  "profiles": [
    {
      "id": "wheelchair",
      "label": "Wheelchair",
      "description": "Step-free routes only; avoids stairs and steep slopes."
    }
  ]
}
```

### 4. `POST /api/locations/nearest`

Maps a browser foreground GPS coordinate to the nearest campus node without storing the coordinate.

**Request**:
```json
{
  "lat": 1.56405,
  "lon": 103.63802
}
```

**Response `200 OK`**:
```json
{
  "within_zone": true,
  "distance_m": 12.4,
  "max_snap_distance_m": 100.0,
  "nearest_node": {
    "node_id": "N28_ENT",
    "name": "N28 Entrance",
    "position": [1.563941, 103.638064]
  },
  "warning": "Proximity to a node does not guarantee a step-free connecting path from your exact spot."
}
```

### 5. `POST /api/route`

Computes an accessible route using the cognitive pipeline (rule engine → Mamdani fuzzy inference → A* search → explanation).

**Request**:
```json
{
  "start": "N28A",
  "destination": "UTM_DIGITAL",
  "profile": "wheelchair",
  "weather": "raining",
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
  "query_time": "14:30",
  "distance_m": 245.0,
  "accessibility_cost": 281.5,
  "step_free": true,
  "covered_ratio": 0.82,
  "node_ids": ["N28A_ENT", "J01", "UTM_DIGITAL_ENT"],
  "edge_ids": ["E01", "E05"],
  "geometry": {
    "type": "LineString",
    "coordinates": [[103.637523, 1.564711], [103.638907, 1.562515]]
  },
  "leaflet_points": [[1.564711, 103.637523], [1.562515, 103.638907]],
  "explanation": "This route is 45 m longer than the shortest path to avoid 1 flight of stairs and stay mostly covered during rain.",
  "warnings": [
    "Edge E05 has unverified survey data; please exercise caution."
  ],
  "baseline_comparison": {
    "shortest_distance_m": 200.0,
    "extra_distance_m": 45.0,
    "extra_distance_pct": 22.5,
    "barriers_avoided": 1
  },
  "response_time_ms": 14.2
}
```

**Response `200 OK`** (no feasible route — sensible fallback):
```json
{
  "reachable": false,
  "engine": "cognitive_astar",
  "start": "N28A",
  "destination": "UTM_DIGITAL",
  "profile": "wheelchair",
  "weather": "raining",
  "query_time": "23:00",
  "explanation": "No step-free route is currently available under the active constraints.",
  "blocking_reasons": ["stairs_excluded", "lift_closed_or_edge_blocked"],
  "warnings": ["Try another time window or check alternative entrances."]
}
```

**Error statuses**: `400` (invalid input / same start and destination), `404` (unknown start or destination), `500` (internal error).

### 6. `POST /api/reports`

Submits a user report of an inaccessible or blocked walkway. Reports enter `pending` status and do **not** modify the map until an administrator approves them.

**Request**:
```json
{
  "edge_id": "E01",
  "location_label": "Covered walkway between N28 and N28A",
  "issue_type": "blocked",
  "description": "Maintenance cones blocking ramp entrance.",
  "is_temporary": true
}
```

**Response `201 Created`**:
```json
{
  "report_id": 1,
  "status": "pending",
  "message": "Report submitted for administrator verification."
}
```

### 7. `POST /api/admin/login` & `POST /api/admin/logout`

Authenticates an administrator using a server-side session cookie (`HttpOnly`, `SameSite=Lax`).

**Login Request**:
```json
{
  "username": "admin",
  "password": "********"
}
```

**Response `200 OK`**: `{"authenticated": true, "username": "admin"}`
**Response `401 Unauthorized`**: `{"error": "unauthorized", "message": "Invalid username or password."}`

### 8. `GET /api/admin/reports` (Admin session required)

Lists submitted reports. Optional query parameter `?status=pending|approved|rejected|resolved`.

### 9. `PATCH /api/admin/reports/<report_id>` (Admin session required)

Approves, rejects, or resolves a report:
- `action: "approve"` → sets report `status = "approved"`; if linked to an `edge_id`, sets `edges.is_blocked = 1` so routing immediately excludes that walkway.
- `action: "reject"` → sets report `status = "rejected"`; map unchanged.
- `action: "resolve"` → sets report `status = "resolved"`; if linked to an `edge_id` with no other approved reports, sets `edges.is_blocked = 0` to re-open the walkway.

**Request**:
```json
{
  "action": "approve",
  "admin_note": "Confirmed construction barrier on site."
}
```

**Response `200 OK`**:
```json
{
  "report": { "report_id": 1, "status": "approved", "edge_id": "E01" },
  "edge_updated": true,
  "edge_is_blocked": true
}
```
