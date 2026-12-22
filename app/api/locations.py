"""Location, pathway GeoJSON, profile and GPS snapping API endpoints."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from app.database.connection import get_db
from app.services.location_service import (
    find_nearest_node,
    get_pathways_geojson,
    get_selectable_locations,
)
from app.services.validation import ValidationError, validate_nearest_request

locations_bp = Blueprint("locations_api", __name__)

MOBILITY_PROFILES = [
    {
        "id": "wheelchair",
        "label": "Wheelchair",
        "description": (
            "Excludes stairs (R1), uncut kerbs (R2), paths narrower than 0.815 m (R7), "
            "slopes steeper than 8 deg (R8) and disputed data; minimises moderate slopes "
            "and rough surfaces."
        ),
    },
    {
        "id": "crutch",
        "label": "Crutch / Elderly",
        "description": "Avoids stairs, steep slopes, uneven surfaces and wet exposure through fuzzy difficulty scoring.",
    },
    {
        "id": "stroller",
        "label": "Stroller",
        "description": "Excludes stairs (R3) and uncut kerbs (R4); prefers wide, smooth and covered walkways.",
    },
    {
        "id": "pedestrian",
        "label": "Regular Pedestrian",
        "description": "Allows stairs while factoring steep gradients, poor surfaces and rain exposure into route difficulty.",
    },
]


def _parse_optional_bool_param(name: str) -> bool | None:
    raw = request.args.get(name)
    if raw is None or raw.strip() == "":
        return None
    val = raw.strip().lower()
    if val in ("true", "1", "yes"):
        return True
    if val in ("false", "0", "no"):
        return False
    raise ValidationError(
        f"Invalid '{name}' query parameter.",
        {name: f"Query parameter '{name}' must be 'true' or 'false'."},
    )


@locations_bp.get("/locations")
def list_locations():
    include_junctions = _parse_optional_bool_param("include_junctions")
    conn = get_db()
    return (
        jsonify(
            {
                "locations": get_selectable_locations(
                    conn, include_junctions=include_junctions
                )
            }
        ),
        200,
    )


@locations_bp.get("/pathways")
def list_pathways():
    conn = get_db()
    return jsonify(get_pathways_geojson(conn)), 200


@locations_bp.get("/profiles")
def list_profiles():
    return jsonify({"profiles": MOBILITY_PROFILES}), 200


@locations_bp.post("/locations/nearest")
def nearest_location():
    payload = request.get_json(silent=True)
    coords = validate_nearest_request(payload)
    conn = get_db()
    max_snap = float(current_app.config.get("MAX_SNAP_DISTANCE_M", 100.0))
    result = find_nearest_node(
        conn, coords["lat"], coords["lon"], max_snap_distance_m=max_snap
    )
    return jsonify(result), 200
