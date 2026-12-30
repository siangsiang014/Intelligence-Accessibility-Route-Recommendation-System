"""2D indoor floorplan catalog and interactive room POI directory API endpoints."""

from __future__ import annotations

from flask import Blueprint, jsonify

from app.database.connection import get_db
from app.services.indoor_service import get_indoor_catalog
from app.services.n28a_survey_service import load_indoor_poi_directory

indoor_bp = Blueprint("indoor_api", __name__)


@indoor_bp.get("/indoor/buildings")
def list_indoor_buildings():
    """Return 2D floorplans, geofences, and any surveyed indoor nodes/edges."""
    conn = get_db()
    return jsonify(get_indoor_catalog(conn)), 200


@indoor_bp.get("/indoor/poi/<building_id>")
def get_indoor_poi(building_id: str):
    """Return the interactive room/facility POI directory for a building (no routing edges)."""
    directory = load_indoor_poi_directory(building_id)
    if directory is None:
        return (
            jsonify(
                {
                    "error": "not_found",
                    "message": f"Unknown indoor building '{building_id}'.",
                    "details": {},
                }
            ),
            404,
        )
    return jsonify(directory), 200
