"""Route recommendation API endpoint.

Delegates to Member 1's `app.cognitive.route_engine.recommend_route` once
implemented, and falls back to a self-contained backend PoC router so the API
and frontend can be tested end-to-end before cognitive integration completes.
"""

from __future__ import annotations

import heapq
import time
from datetime import date, datetime
from typing import Any

from flask import Blueprint, current_app, jsonify, request

from app.cognitive import route_engine as cognitive_route_engine
from app.database import repository
from app.database.connection import get_db
from app.services.location_service import haversine_m
from app.services.validation import validate_route_request

routes_bp = Blueprint("routes_api", __name__)


def _parse_hhmm(value: str) -> int | None:
    try:
        hours, minutes = value.split(":")
        return int(hours) * 60 + int(minutes)
    except (ValueError, AttributeError):
        return None


def _is_edge_open_at(edge: dict[str, Any], query_time: str) -> bool:
    open_hours = edge.get("open_hours")
    if not open_hours or "-" not in str(open_hours):
        return True
    parts = str(open_hours).split("-", 1)
    start_m = _parse_hhmm(parts[0].strip())
    end_m = _parse_hhmm(parts[1].strip())
    query_m = _parse_hhmm(query_time)
    if start_m is None or end_m is None or query_m is None:
        return True
    if start_m <= end_m:
        return start_m <= query_m <= end_m
    return query_m >= start_m or query_m <= end_m


def _edge_is_allowed(
    edge: dict[str, Any], profile: str, query_time: str
) -> tuple[bool, str | None]:
    if edge.get("is_blocked"):
        return False, "edge_blocked"
    if not edge.get("in_service", 1):
        return False, "facility_out_of_service"
    if not _is_edge_open_at(edge, query_time):
        return False, "outside_operating_hours"

    stairs = edge.get("stairs", "unknown")
    if profile == "wheelchair" and stairs in ("yes", "unknown"):
        return False, "stairs_or_unknown_excluded"
    if profile == "stroller" and stairs == "yes":
        return False, "stairs_excluded"

    slope = edge.get("slope_deg")
    if profile == "wheelchair" and slope is not None and float(slope) > 10.0:
        return False, "slope_too_steep"

    width = edge.get("width_m")
    if profile == "wheelchair" and width is not None and float(width) < 0.9:
        return False, "width_too_narrow"

    return True, None


def _fallback_difficulty(
    edge: dict[str, Any], profile: str, weather: str
) -> float:
    """Guaranteed >= 1.0 difficulty multiplier for admissible A* fallback."""
    factor = 1.0
    slope = float(edge["slope_deg"]) if edge.get("slope_deg") is not None else 0.0
    surface = edge.get("surface", "unknown")
    covered = edge.get("covered", "unknown")
    stairs = edge.get("stairs", "unknown")

    if profile in ("wheelchair", "stroller"):
        factor += min(slope * 0.15, 1.5)
    elif profile == "crutch":
        factor += min(slope * 0.12, 1.2)
        if stairs == "yes":
            factor += 1.5
    else:
        factor += min(slope * 0.03, 0.3)

    if surface in ("gravel", "grass", "dirt"):
        factor += 0.8 if profile != "pedestrian" else 0.2
    elif surface == "rough_paved":
        factor += 0.3 if profile != "pedestrian" else 0.05

    if weather == "raining":
        if covered == "no":
            factor += 0.7 if profile != "pedestrian" else 0.45
        elif covered in ("partial", "unknown"):
            factor += 0.25

    if edge.get("verification_status") != "verified":
        factor += 0.1

    return max(1.0, round(factor, 4))


def _astar_search(
    nodes_by_id: dict[str, dict[str, Any]],
    adjacency: dict[str, list[tuple[dict[str, Any], float]]],
    start_id: str,
    goal_id: str,
    *,
    use_heuristic: bool = True,
) -> tuple[list[str], list[dict[str, Any]], float] | None:
    goal_node = nodes_by_id[goal_id]
    open_heap: list[tuple[float, float, str]] = [(0.0, 0.0, start_id)]
    g_score: dict[str, float] = {start_id: 0.0}
    came_from: dict[str, tuple[str, dict[str, Any]]] = {}

    while open_heap:
        _, current_g, current = heapq.heappop(open_heap)
        if current == goal_id:
            node_path = [current]
            edge_path: list[dict[str, Any]] = []
            while current in came_from:
                prev, edge = came_from[current]
                edge_path.append(edge)
                node_path.append(prev)
                current = prev
            node_path.reverse()
            edge_path.reverse()
            return node_path, edge_path, current_g

        if current_g > g_score.get(current, float("inf")):
            continue

        for edge, weight in adjacency.get(current, []):
            neighbor = edge["to_node"]
            tentative_g = current_g + weight
            if tentative_g < g_score.get(neighbor, float("inf")):
                g_score[neighbor] = tentative_g
                came_from[neighbor] = (current, edge)
                h = (
                    haversine_m(
                        nodes_by_id[neighbor]["lat"],
                        nodes_by_id[neighbor]["lon"],
                        goal_node["lat"],
                        goal_node["lon"],
                    )
                    if use_heuristic
                    else 0.0
                )
                heapq.heappush(open_heap, (tentative_g + h, tentative_g, neighbor))

    return None


def _is_stale(observed_date: str | None, stale_days: int) -> bool:
    if not observed_date:
        return True
    try:
        obs = datetime.strptime(observed_date, "%Y-%m-%d").date()
        return (date.today() - obs).days > stale_days
    except ValueError:
        return True


def _run_fallback_router(
    *,
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    start_node: dict[str, Any],
    end_node: dict[str, Any],
    profile: str,
    weather: str,
    query_time: str,
    stale_days: int,
) -> dict[str, Any]:
    nodes_by_id = {n["node_id"]: n for n in nodes}
    filtered_adj: dict[str, list[tuple[dict[str, Any], float]]] = {}
    baseline_adj: dict[str, list[tuple[dict[str, Any], float]]] = {}
    blocking_reasons: set[str] = set()

    for edge in edges:
        dist = float(edge["distance_m"])
        baseline_adj.setdefault(edge["from_node"], []).append((edge, dist))
        allowed, reason = _edge_is_allowed(edge, profile, query_time)
        if not allowed:
            if reason:
                blocking_reasons.add(reason)
            continue
        cost = dist * _fallback_difficulty(edge, profile, weather)
        filtered_adj.setdefault(edge["from_node"], []).append((edge, cost))

    result = _astar_search(
        nodes_by_id,
        filtered_adj,
        start_node["node_id"],
        end_node["node_id"],
        use_heuristic=True,
    )

    if result is None:
        return {
            "reachable": False,
            "engine": "backend_fallback_astar",
            "profile": profile,
            "weather": weather,
            "query_time": query_time,
            "explanation": (
                f"No feasible route found for the {profile} profile under active "
                f"constraints at {query_time}."
            ),
            "blocking_reasons": sorted(blocking_reasons),
            "warnings": [
                "Try another time window, check alternative entrances, or verify temporary blocks."
            ],
        }

    node_ids, edge_path, total_cost = result
    total_distance = round(sum(float(e["distance_m"]) for e in edge_path), 1)
    step_free = all(e.get("stairs") == "no" for e in edge_path)
    covered_dist = sum(
        float(e["distance_m"]) for e in edge_path if e.get("covered") == "yes"
    )
    covered_ratio = round(covered_dist / total_distance, 2) if total_distance > 0 else 0.0

    # Baseline Dijkstra comparison (distance-only)
    baseline = _astar_search(
        nodes_by_id,
        baseline_adj,
        start_node["node_id"],
        end_node["node_id"],
        use_heuristic=False,
    )
    baseline_comparison = None
    extra_m = 0.0
    barriers_avoided = 0
    if baseline is not None:
        _, base_edges, base_dist = baseline
        extra_m = round(max(0.0, total_distance - base_dist), 1)
        extra_pct = round((extra_m / base_dist) * 100.0, 1) if base_dist > 0 else 0.0
        base_barriers = sum(1 for e in base_edges if e.get("stairs") == "yes")
        route_barriers = sum(1 for e in edge_path if e.get("stairs") == "yes")
        barriers_avoided = max(0, base_barriers - route_barriers)
        baseline_comparison = {
            "shortest_distance_m": round(base_dist, 1),
            "extra_distance_m": extra_m,
            "extra_distance_pct": extra_pct,
            "barriers_avoided": barriers_avoided,
        }

    warnings: list[str] = []
    unverified_edges = [
        e["edge_id"] for e in edge_path if e.get("verification_status") != "verified"
    ]
    stale_edges = [
        e["edge_id"]
        for e in edge_path
        if _is_stale(e.get("observed_date"), stale_days)
    ]
    if unverified_edges:
        warnings.append(
            f"Unverified accessibility data on walkway(s): {', '.join(unverified_edges)}."
        )
    if stale_edges:
        warnings.append(
            f"Walkway data may be outdated (>{stale_days} days or undated): {', '.join(stale_edges)}."
        )

    reason_parts = [f"Recommended {total_distance:.0f} m route for {profile}."]
    if extra_m > 0 and barriers_avoided > 0:
        reason_parts.append(
            f"Adds {extra_m:.0f} m over the shortest path to avoid {barriers_avoided} stair barrier(s)."
        )
    elif step_free:
        reason_parts.append("Route is step-free.")
    if weather == "raining":
        reason_parts.append(f"{int(covered_ratio * 100)}% of the route is covered for rain.")

    coordinates = [[nodes_by_id[nid]["lon"], nodes_by_id[nid]["lat"]] for nid in node_ids]
    leaflet_points = [[nodes_by_id[nid]["lat"], nodes_by_id[nid]["lon"]] for nid in node_ids]

    return {
        "reachable": True,
        "engine": "backend_fallback_astar",
        "profile": profile,
        "weather": weather,
        "query_time": query_time,
        "distance_m": total_distance,
        "accessibility_cost": round(total_cost, 2),
        "step_free": step_free,
        "covered_ratio": covered_ratio,
        "node_ids": node_ids,
        "edge_ids": [e["edge_id"] for e in edge_path],
        "geometry": {"type": "LineString", "coordinates": coordinates},
        "leaflet_points": leaflet_points,
        "explanation": " ".join(reason_parts),
        "warnings": warnings,
        "baseline_comparison": baseline_comparison,
    }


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
                    "details": {"start": req["start"]},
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
                    "details": {"destination": req["destination"]},
                }
            ),
            404,
        )
    if start_node["node_id"] == end_node["node_id"]:
        return (
            jsonify(
                {
                    "error": "validation_error",
                    "message": "Start and destination resolve to the same node.",
                    "details": {"node_id": start_node["node_id"]},
                }
            ),
            400,
        )

    nodes = repository.list_nodes(conn)
    edges = repository.list_edges(conn, include_blocked=True)
    buildings = repository.list_buildings(conn)

    # Delegate to Member 1's cognitive engine automatically once implemented
    cognitive_fn = getattr(cognitive_route_engine, "recommend_route", None)
    if callable(cognitive_fn):
        result = cognitive_fn(
            nodes=nodes,
            edges=edges,
            buildings=buildings,
            start_node=start_node["node_id"],
            end_node=end_node["node_id"],
            profile=req["profile"],
            weather=req["weather"],
            query_time=req["query_time"],
        )
    else:
        stale_days = int(current_app.config.get("DATA_STALE_DAYS", 180))
        result = _run_fallback_router(
            nodes=nodes,
            edges=edges,
            start_node=start_node,
            end_node=end_node,
            profile=req["profile"],
            weather=req["weather"],
            query_time=req["query_time"],
            stale_days=stale_days,
        )

    result.setdefault("start", req["start"])
    result.setdefault("destination", req["destination"])
    result["response_time_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
    return jsonify(result), 200
