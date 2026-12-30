"""Route recommendation API endpoint.

Validates incoming route queries, resolves building or entrance identifiers
via building frames (Design Section 3.1), handles same-location shortcuts
(Design Section 3.4 Step 2), and delegates pathfinding, hard-rule filtering
(R1-R8), Mamdani fuzzy scoring, lift backup routing, and explanations to
`app.cognitive.route_engine.recommend_route`.
"""

from __future__ import annotations

import inspect
import time
from typing import Any

from flask import Blueprint, current_app, jsonify, request

from app.cognitive import route_engine as cognitive_route_engine
from app.database import repository
from app.database.connection import get_db
from app.services.indoor_service import attach_indoor_breakdown
from app.services.validation import validate_route_request

routes_bp = Blueprint("routes_api", __name__)


@routes_bp.post("/route")
def recommend_route_endpoint():
    t0 = time.perf_counter()
    payload = request.get_json(silent=True)
    req = validate_route_request(payload)

    conn = get_db()
    start_node = repository.resolve_location_to_node(conn, req["start"])
    end_node = repository.resolve_location_to_node(conn, req["destination"])

    if start_node is None:
        return (
            jsonify(
                {
                    "error": "not_found",
                    "message": f"Starting location '{req['start']}' was not found.",
                    "details": {"start": f"Starting location '{req['start']}' was not found."},
                }
            ),
            404,
        )
    if end_node is None:
        return (
            jsonify(
                {
                    "error": "not_found",
                    "message": f"Destination '{req['destination']}' was not found.",
                    "details": {"destination": f"Destination '{req['destination']}' was not found."},
                }
            ),
            404,
        )

    # Design Section 3.4 Step 2: if start and destination are the same, return immediately
    if start_node["node_id"] == end_node["node_id"]:
        point_lonlat = [start_node["lon"], start_node["lat"]]
        point_latlon = [start_node["lat"], start_node["lon"]]
        return (
            jsonify(
                {
                    "reachable": True,
                    "engine": "direct_same_location",
                    "start": req["start"],
                    "destination": req["destination"],
                    "profile": req["profile"],
                    "weather": req["weather"],
                    "rain": req["weather"] == "raining",
                    "query_time": req["query_time"],
                    "distance_m": 0.0,
                    "accessibility_cost": 0.0,
                    "step_free": True,
                    "covered_ratio": 1.0,
                    "difficult_segments": 0,
                    "uses_lift": False,
                    "expanded_nodes": 0,
                    "node_ids": [start_node["node_id"]],
                    "edge_ids": [],
                    "geometry": {"type": "LineString", "coordinates": [point_lonlat]},
                    "leaflet_points": [point_latlon],
                    "explanation": "Start and destination are the same location.",
                    "warnings": [],
                    "baseline_comparison": {
                        "shortest_distance_m": 0.0,
                        "extra_distance_m": 0.0,
                        "extra_distance_pct": 0.0,
                        "barriers_avoided": 0,
                        "baseline_expanded_nodes": 0,
                    },
                    "alternative_route": None,
                    "indoor": {
                        "has_indoor": False,
                        "involved_buildings": [],
                        "segments": [],
                        "floor_transitions": [],
                        "building_transitions": [],
                    },
                    "response_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                }
            ),
            200,
        )

    nodes = repository.list_nodes(conn)
    edges = repository.list_edges(conn, include_blocked=True)
    buildings = repository.list_buildings(conn)
    pending_reports = repository.list_reports(conn, status="pending")
    stale_days = int(current_app.config.get("DATA_STALE_DAYS", 183))
    difficult_threshold = float(
        current_app.config.get("DIFFICULT_SEGMENT_THRESHOLD", 2.0)
    )

    cognitive_fn = cognitive_route_engine.recommend_route
    call_kwargs: dict[str, Any] = {
        "nodes": nodes,
        "edges": edges,
        "buildings": buildings,
        "start_node": start_node["node_id"],
        "end_node": end_node["node_id"],
        "profile": req["profile"],
        "weather": req["weather"],
        "query_time": req["query_time"],
    }
    sig = inspect.signature(cognitive_fn)
    has_var_kw = any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
    )
    if has_var_kw or "pending_reports" in sig.parameters:
        call_kwargs["pending_reports"] = pending_reports
    if has_var_kw or "stale_days" in sig.parameters:
        call_kwargs["stale_days"] = stale_days
    if has_var_kw or "difficult_threshold" in sig.parameters:
        call_kwargs["difficult_threshold"] = difficult_threshold
    if has_var_kw or "rain" in sig.parameters:
        call_kwargs["rain"] = req["weather"] == "raining"

    result = cognitive_fn(**call_kwargs)
    result.setdefault("start", req["start"])
    result.setdefault("destination", req["destination"])
    result.setdefault("rain", req["weather"] == "raining")
    attach_indoor_breakdown(result, nodes, edges)
    result["response_time_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
    return jsonify(result), 200
