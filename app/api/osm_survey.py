"""OpenStreetMap outdoor field survey API endpoints (read-only + live OSM fetch)."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.database.connection import get_db
from app.services.osm_survey_service import (
    export_db_graph_for_survey,
    fetch_live_osm_graph,
    load_osm_starter,
    validate_bbox,
)

osm_survey_bp = Blueprint("osm_survey_api", __name__)


@osm_survey_bp.get("/osm-survey/starter")
def get_osm_starter():
    """Return bundled UTM Skudai OSM nodes, curved-waypoint edges, portals and footprints."""
    return jsonify(load_osm_starter()), 200


@osm_survey_bp.get("/osm-survey/db-graph")
def get_db_graph_for_survey():
    """Return current SQLite buildings, nodes and deduplicated edges for field review."""
    conn = get_db()
    return jsonify(export_db_graph_for_survey(conn)), 200


@osm_survey_bp.post("/osm-survey/fetch")
def fetch_live_osm():
    """Fetch live OpenStreetMap walkable ways and building footprints for a bounded viewport."""
    payload = request.get_json(silent=True)
    south, west, north, east, include_roads = validate_bbox(payload)
    try:
        result = fetch_live_osm_graph(
            south, west, north, east, include_roads=include_roads
        )
    except RuntimeError as exc:
        return (
            jsonify(
                {
                    "error": "osm_upstream_unavailable",
                    "message": str(exc),
                    "details": {},
                }
            ),
            502,
        )
    return jsonify(result), 200
