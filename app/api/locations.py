"""Location, pathway GeoJSON, profile and GPS snapping API endpoints."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from app.database.connection import get_db
from app.services.location_service import (
    find_nearest_node,
    get_pathways_geojson,
    get_selectable_locations,
)
from app.services.validation import validate_nearest_request

locations_bp = Blueprint("locations_api", __name__)

MOBILITY_PROFILES = [
    {
        "id": "wheelchair",
        "label": "Wheelchair",
        "description": "Step-free routes only; excludes stairs and avoids steep or narrow paths.",
    },
    {
        "id": "crutch",
        "label": "Crutch / Elderly",
        "description": "Minimises stairs, steep slopes, uneven surfaces and uncovered rain exposure.",
    },
    {
        "id": "stroller",
        "label": "Stroller",
        "description": "Prefers ramps, smooth surfaces and wide walkways; avoids stairs.",
    },
    {
        "id": "pedestrian",
        "label": "Regular Pedestrian",
        "description": "Allows stairs while preferring covered walkways during rain.",
    },
]


@locations_bp.get("/locations")
def list_locations():
    conn = get_db()
    return jsonify({"locations": get_selectable_locations(conn)}), 200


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
