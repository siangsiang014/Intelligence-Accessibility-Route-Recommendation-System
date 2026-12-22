"""Route recommendation API endpoint.

Delegates to Member 1's `app.cognitive.route_engine.recommend_route` once
implemented, and falls back to a self-contained backend PoC router aligned
with Design Sections 2.3 and 3.1-3.5 (hard rules R1-R7, profile-specific
difficulty scoring in [1.0, 3.0], admissible A* search, distance-only
Dijkstra baseline, lift backup routes, pending-report handling, and
no-route fallback).
"""

from __future__ import annotations

import heapq
import inspect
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

# Design Section 3.3, Table 3.3: profile parameters (slope a, slope b, narrow width w)
_PROFILE_PARAMS: dict[str, dict[str, float]] = {
    "wheelchair": {"slope_a": 3.0, "slope_b": 5.0, "width_w": 0.9},
    "crutch": {"slope_a": 4.0, "slope_b": 8.0, "width_w": 0.8},
    "stroller": {"slope_a": 5.0, "slope_b": 8.0, "width_w": 0.7},
    "pedestrian": {"slope_a": 8.0, "slope_b": 15.0, "width_w": 0.5},
}

# Design Section 3.2, Rule R7: ADA 2010 section 403.5.1 minimum clear width (815 mm)
WHEELCHAIR_MIN_WIDTH_M = 0.815

_SURFACE_TO_SCORE: dict[str, float] = {
    "smooth_paved": 1.0,
    "tiles": 3.0,
    "rough_paved": 6.0,
    "gravel": 9.0,
    "grass": 9.0,
    "dirt": 9.0,
}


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


def _has_steps(edge: dict[str, Any]) -> bool:
    if edge.get("stairs") == "yes":
        return True
    stair_count = edge.get("stair_count")
    return stair_count is not None and int(stair_count) > 0


def _is_lift_edge(edge: dict[str, Any]) -> bool:
    return str(edge.get("edge_type", "walkway")).strip().lower() == "lift"


def _canonical_edge_id(edge_id: str) -> str:
    return edge_id[:-4] if edge_id.endswith("_REV") else edge_id


def _edge_is_allowed(
    edge: dict[str, Any], profile: str, query_time: str
) -> tuple[bool, str | None, str | None]:
    """Evaluate Design Section 3.2 hard production rules R1-R7.

    Returns (allowed, rule_id, reason_code).
    Missing or unknown values are not rejected; they trigger user warnings instead.
    """
    # R5 (All profiles): walkway status is blocked
    if edge.get("is_blocked"):
        return False, "R5", "edge_blocked"

    # R6 (All profiles): lift is broken, or request time is outside operating hours
    if not edge.get("in_service", 1):
        return False, "R6", "facility_out_of_service"
    if not _is_edge_open_at(edge, query_time):
        return False, "R6", "outside_operating_hours"

    # R1 (Wheelchair) & R3 (Stroller): one or more steps
    if profile == "wheelchair" and _has_steps(edge):
        return False, "R1", "stairs_excluded"
    if profile == "stroller" and _has_steps(edge):
        return False, "R3", "stairs_excluded"

    # R2 (Wheelchair) & R4 (Stroller): uncut kerb
    kerb = str(edge.get("kerb", "unknown")).strip().lower()
    if profile == "wheelchair" and kerb == "uncut":
        return False, "R2", "uncut_kerb_excluded"
    if profile == "stroller" and kerb == "uncut":
        return False, "R4", "uncut_kerb_excluded"

    # R7 (Wheelchair): narrowest clear width below 0.815 m (2010 ADA 403.5.1)
    width = edge.get("width_m")
    if (
        profile == "wheelchair"
        and width is not None
        and float(width) < WHEELCHAIR_MIN_WIDTH_M
    ):
        return False, "R7", "width_too_narrow"

    return True, None, None


def _compute_rain_exposure(edge: dict[str, Any], weather: str) -> float:
    """Design Section 3.3 rain exposure calculation in [0.0, 1.0]."""
    if weather != "raining":
        return 0.0
    covered = str(edge.get("covered", "unknown")).strip().lower()
    if covered == "yes":
        cover_level = 1.0
    elif covered == "partial":
        cover_level = 0.5
    else:
        cover_level = 0.0
    slippery = (
        0.5
        if str(edge.get("slippery_when_wet", "unknown")).strip().lower() == "yes"
        else 0.0
    )
    return max(1.0 - cover_level, slippery)


def _surface_numeric_score(edge: dict[str, Any]) -> float:
    raw_score = edge.get("surface_score")
    if raw_score is not None:
        return float(raw_score)
    surface = str(edge.get("surface", "unknown")).strip().lower()
    return _SURFACE_TO_SCORE.get(surface, 3.0)


def _fallback_difficulty(
    edge: dict[str, Any], profile: str, weather: str
) -> float:
    """Profile-specific difficulty factor in [1.0, 3.0] mirroring Section 3.3 rules.

    Uses max-style rule combination so moderate rules (such as F12 rain on an
    otherwise easy segment) never lower the factor of a hard segment.
    """
    params = _PROFILE_PARAMS.get(profile, _PROFILE_PARAMS["pedestrian"])
    slope_a = params["slope_a"]
    slope_b = params["slope_b"]
    width_w = params["width_w"]

    slope = float(edge["slope_deg"]) if edge.get("slope_deg") is not None else 0.0
    width = float(edge["width_m"]) if edge.get("width_m") is not None else None
    surface_score = _surface_numeric_score(edge)
    exposure = _compute_rain_exposure(edge, weather)

    is_steep = slope >= slope_b
    is_moderate_slope = slope_a < slope < slope_b
    is_narrow = width is not None and width < width_w
    is_poor_surface = surface_score >= 7.0
    is_fair_surface = 2.0 < surface_score < 7.0
    is_high_exposure = exposure >= 0.5

    # F1 baseline: easy = 1.0
    factor = 1.0

    # Smooth slope ramp between a and b (F2 / F3)
    if is_steep:
        factor = max(factor, 2.2)
    elif is_moderate_slope:
        ratio = (slope - slope_a) / max(slope_b - slope_a, 0.1)
        factor = max(factor, 1.2 + 0.6 * ratio)

    # F5: width is narrow -> hard
    if is_narrow:
        factor = max(factor, 2.15)

    # F6 / F11: surface poor -> hard, surface fair -> moderate
    if is_poor_surface:
        factor = max(factor, 2.25)
    elif is_fair_surface:
        factor = max(factor, 1.35)

    # F4: slope is steep AND surface is poor -> very hard
    if is_steep and is_poor_surface:
        factor = max(factor, 2.8)

    # F7 / F8 / F12: rain exposure interactions
    if is_high_exposure:
        if is_steep:
            # F8: exposure high AND slope steep -> very hard
            factor = max(factor, 2.75)
        elif is_fair_surface or is_poor_surface:
            # F7: exposure high AND imperfect surface -> hard
            factor = max(factor, 2.1)
        else:
            # F12: exposure high on an otherwise easy segment -> moderate
            factor = max(factor, 1.45 if profile != "pedestrian" else 1.35)

    # F9 / F10: stairs for crutch / elderly profile only
    if profile == "crutch" and _has_steps(edge):
        steps = edge.get("stair_count")
        if steps is not None and int(steps) <= 5:
            factor = max(factor, 2.2)
        else:
            factor = max(factor, 2.8)

    return min(3.0, max(1.0, round(factor, 4)))


def _astar_search(
    nodes_by_id: dict[str, dict[str, Any]],
    adjacency: dict[str, list[tuple[dict[str, Any], float]]],
    start_id: str,
    goal_id: str,
    *,
    use_heuristic: bool = True,
) -> tuple[list[str], list[dict[str, Any]], float, int] | None:
    """Shared A* / Dijkstra search returning (nodes, edges, cost, expanded_nodes)."""
    goal_node = nodes_by_id[goal_id]
    open_heap: list[tuple[float, float, str]] = [(0.0, 0.0, start_id)]
    g_score: dict[str, float] = {start_id: 0.0}
    came_from: dict[str, tuple[str, dict[str, Any]]] = {}
    expanded_nodes = 0

    while open_heap:
        _, current_g, current = heapq.heappop(open_heap)
        if current_g > g_score.get(current, float("inf")):
            continue

        expanded_nodes += 1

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
            return node_path, edge_path, current_g, expanded_nodes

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


def _find_nearest_reachable_node(
    nodes_by_id: dict[str, dict[str, Any]],
    adjacency: dict[str, list[tuple[dict[str, Any], float]]],
    start_id: str,
    goal_id: str,
) -> dict[str, Any]:
    """Find the reachable node closest (straight-line) to `goal_id` without relaxing rules."""
    goal_node = nodes_by_id[goal_id]
    dist_from_start: dict[str, float] = {start_id: 0.0}
    heap: list[tuple[float, str]] = [(0.0, start_id)]

    while heap:
        cur_dist, cur = heapq.heappop(heap)
        if cur_dist > dist_from_start.get(cur, float("inf")):
            continue
        for edge, _weight in adjacency.get(cur, []):
            nxt = edge["to_node"]
            new_dist = cur_dist + float(edge["distance_m"])
            if new_dist < dist_from_start.get(nxt, float("inf")):
                dist_from_start[nxt] = new_dist
                heapq.heappush(heap, (new_dist, nxt))

    best_id = start_id
    best_goal_dist = float("inf")
    for nid in dist_from_start:
        node = nodes_by_id[nid]
        d_goal = haversine_m(
            node["lat"], node["lon"], goal_node["lat"], goal_node["lon"]
        )
        if d_goal < best_goal_dist or (
            d_goal == best_goal_dist
            and dist_from_start[nid] < dist_from_start[best_id]
        ):
            best_goal_dist = d_goal
            best_id = nid

    best = nodes_by_id[best_id]
    return {
        "node_id": best["node_id"],
        "name": best["name"],
        "distance_to_destination_m": round(best_goal_dist, 1),
        "distance_from_start_m": round(dist_from_start[best_id], 1),
        "position": [best["lat"], best["lon"]],
        "coordinates": [best["lon"], best["lat"]],
    }


def _is_stale(observed_date: str | None, stale_days: int) -> bool:
    if not observed_date:
        return True
    try:
        obs = datetime.strptime(observed_date, "%Y-%m-%d").date()
        return (date.today() - obs).days > stale_days
    except ValueError:
        return True


def _covered_fraction(edge: dict[str, Any]) -> float:
    covered = str(edge.get("covered", "unknown")).strip().lower()
    if covered == "yes":
        return 1.0
    if covered == "partial":
        return 0.5
    return 0.0


def _edge_has_missing_data(edge: dict[str, Any]) -> bool:
    return (
        edge.get("stairs") == "unknown"
        or edge.get("kerb") == "unknown"
        or edge.get("surface") == "unknown"
        or edge.get("covered") == "unknown"
        or edge.get("slope_deg") is None
        or edge.get("width_m") is None
    )


def _format_route_summary(
    *,
    nodes_by_id: dict[str, dict[str, Any]],
    node_ids: list[str],
    edge_path: list[dict[str, Any]],
    total_cost: float,
    expanded_nodes: int,
    edge_factors: dict[str, float],
    difficult_threshold: float,
    stale_days: int,
    pending_canonical_ids: set[str],
    baseline: tuple[list[str], list[dict[str, Any]], float, int] | None,
    profile: str,
    weather: str,
    query_time: str,
    extra_warnings: list[str] | None = None,
) -> dict[str, Any]:
    total_distance = round(sum(float(e["distance_m"]) for e in edge_path), 1)
    step_free = all(
        e.get("stairs") == "no"
        and not _has_steps(e)
        and str(e.get("kerb", "unknown")).lower() != "uncut"
        for e in edge_path
    )
    covered_dist = sum(
        float(e["distance_m"]) * _covered_fraction(e) for e in edge_path
    )
    covered_ratio = (
        round(covered_dist / total_distance, 2) if total_distance > 0 else 0.0
    )

    difficult_edges = [
        e["edge_id"]
        for e in edge_path
        if edge_factors.get(e["edge_id"], 1.0) >= difficult_threshold
    ]
    lift_edges = [e["edge_id"] for e in edge_path if _is_lift_edge(e)]
    pending_edges = [
        e["edge_id"]
        for e in edge_path
        if _canonical_edge_id(e["edge_id"]) in pending_canonical_ids
    ]

    baseline_comparison = None
    extra_m = 0.0
    avoided_stairs = 0
    avoided_kerbs = 0
    avoided_narrow = 0
    avoided_difficult = 0
    barriers_avoided = 0

    if baseline is not None:
        _, base_edges, base_dist, base_expanded = baseline
        extra_m = round(max(0.0, total_distance - base_dist), 1)
        extra_pct = round((extra_m / base_dist) * 100.0, 1) if base_dist > 0 else 0.0

        base_stairs = sum(1 for e in base_edges if _has_steps(e))
        route_stairs = sum(1 for e in edge_path if _has_steps(e))
        avoided_stairs = max(0, base_stairs - route_stairs)

        base_kerbs = sum(
            1 for e in base_edges if str(e.get("kerb", "")).lower() == "uncut"
        )
        route_kerbs = sum(
            1 for e in edge_path if str(e.get("kerb", "")).lower() == "uncut"
        )
        avoided_kerbs = max(0, base_kerbs - route_kerbs)

        base_narrow = sum(
            1
            for e in base_edges
            if e.get("width_m") is not None
            and float(e["width_m"]) < WHEELCHAIR_MIN_WIDTH_M
        )
        route_narrow = sum(
            1
            for e in edge_path
            if e.get("width_m") is not None
            and float(e["width_m"]) < WHEELCHAIR_MIN_WIDTH_M
        )
        avoided_narrow = (
            max(0, base_narrow - route_narrow) if profile == "wheelchair" else 0
        )

        base_diff = sum(
            1
            for e in base_edges
            if edge_factors.get(e["edge_id"], _fallback_difficulty(e, profile, weather))
            >= difficult_threshold
        )
        avoided_difficult = max(0, base_diff - len(difficult_edges))

        barriers_avoided = avoided_stairs + avoided_kerbs + avoided_narrow
        if barriers_avoided == 0:
            barriers_avoided = avoided_difficult

        baseline_comparison = {
            "shortest_distance_m": round(base_dist, 1),
            "extra_distance_m": extra_m,
            "extra_distance_pct": extra_pct,
            "barriers_avoided": barriers_avoided,
            "baseline_expanded_nodes": base_expanded,
        }

    # Design Section 3.4 Step 7: template-based warnings
    warnings: list[str] = list(extra_warnings or [])
    if difficult_edges:
        warnings.append(
            f"{len(difficult_edges)} segment(s) may still be difficult "
            f"(difficulty >= {difficult_threshold:.1f}): {', '.join(difficult_edges)}."
        )

    unverified_edges = [
        e["edge_id"]
        for e in edge_path
        if e.get("verification_status") != "verified" or _edge_has_missing_data(e)
    ]
    stale_edges = [
        e["edge_id"]
        for e in edge_path
        if _is_stale(e.get("observed_date"), stale_days)
    ]
    if unverified_edges:
        warnings.append(
            f"{len(unverified_edges)} segment(s) have unverified or incomplete "
            f"accessibility data: {', '.join(unverified_edges)}."
        )
    if stale_edges:
        warnings.append(
            f"{len(stale_edges)} segment(s) were surveyed more than {stale_days} days "
            f"ago or are undated: {', '.join(stale_edges)}."
        )
    if lift_edges:
        warnings.append(
            f"This route depends on lift segment(s): {', '.join(lift_edges)}."
        )
    if pending_edges:
        warnings.append(
            f"Pending unverified user barrier report(s) exist on segment(s): "
            f"{', '.join(pending_edges)}."
        )

    # Design Section 3.4 Step 7: template-based explanation
    avoided_items: list[str] = []
    if avoided_stairs > 0:
        avoided_items.append(f"{avoided_stairs} stair section(s)")
    if avoided_kerbs > 0:
        avoided_items.append(f"{avoided_kerbs} uncut kerb(s)")
    if avoided_narrow > 0:
        avoided_items.append(f"{avoided_narrow} narrow segment(s)")
    if not avoided_items and avoided_difficult > 0:
        avoided_items.append(f"{avoided_difficult} difficult segment(s)")

    reason_parts: list[str] = []
    if extra_m > 0 and avoided_items:
        reason_parts.append(
            f"This route is {extra_m:.0f} m longer than the shortest route because "
            f"it avoids {', '.join(avoided_items)}."
        )
    else:
        reason_parts.append(
            f"Recommended {total_distance:.0f} m route for {profile}."
        )
        if step_free:
            reason_parts.append("Route is step-free.")

    cover_pct = int(round(covered_ratio * 100))
    if weather == "raining":
        reason_parts.append(f"{cover_pct}% of the route is covered for rain.")
    else:
        reason_parts.append(f"{cover_pct}% of the route is covered.")

    coordinates = [
        [nodes_by_id[nid]["lon"], nodes_by_id[nid]["lat"]] for nid in node_ids
    ]
    leaflet_points = [
        [nodes_by_id[nid]["lat"], nodes_by_id[nid]["lon"]] for nid in node_ids
    ]

    return {
        "reachable": True,
        "engine": "backend_fallback_astar",
        "profile": profile,
        "weather": weather,
        "rain": weather == "raining",
        "query_time": query_time,
        "distance_m": total_distance,
        "accessibility_cost": round(total_cost, 2),
        "step_free": step_free,
        "covered_ratio": covered_ratio,
        "difficult_segments": len(difficult_edges),
        "uses_lift": bool(lift_edges),
        "expanded_nodes": expanded_nodes,
        "node_ids": node_ids,
        "edge_ids": [e["edge_id"] for e in edge_path],
        "geometry": {"type": "LineString", "coordinates": coordinates},
        "leaflet_points": leaflet_points,
        "explanation": " ".join(reason_parts),
        "warnings": warnings,
        "baseline_comparison": baseline_comparison,
    }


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
    difficult_threshold: float,
    pending_reports: list[dict[str, Any]],
) -> dict[str, Any]:
    nodes_by_id = {n["node_id"]: n for n in nodes}
    filtered_adj: dict[str, list[tuple[dict[str, Any], float]]] = {}
    filtered_no_lift_adj: dict[str, list[tuple[dict[str, Any], float]]] = {}
    baseline_adj: dict[str, list[tuple[dict[str, Any], float]]] = {}
    all_edges_adj: dict[str, list[tuple[dict[str, Any], float]]] = {}
    edge_factors: dict[str, float] = {}
    all_blocked_reasons: set[str] = set()

    pending_canonical_ids = {
        _canonical_edge_id(r["edge_id"])
        for r in pending_reports
        if r.get("edge_id")
    }

    for edge in edges:
        dist = float(edge["distance_m"])
        all_edges_adj.setdefault(edge["from_node"], []).append((edge, dist))

        # Section 3.4 Step 3: Baseline Dijkstra removes only blocked walkways & broken lifts
        if not edge.get("is_blocked") and edge.get("in_service", 1):
            baseline_adj.setdefault(edge["from_node"], []).append((edge, dist))

        allowed, _rule_id, reason = _edge_is_allowed(edge, profile, query_time)
        if not allowed:
            if reason:
                all_blocked_reasons.add(reason)
            continue

        factor = _fallback_difficulty(edge, profile, weather)
        edge_factors[edge["edge_id"]] = factor
        cost = dist * factor
        filtered_adj.setdefault(edge["from_node"], []).append((edge, cost))
        if not _is_lift_edge(edge):
            filtered_no_lift_adj.setdefault(edge["from_node"], []).append((edge, cost))

    # Step 3: Distance-only Dijkstra baseline
    baseline = _astar_search(
        nodes_by_id,
        baseline_adj,
        start_node["node_id"],
        end_node["node_id"],
        use_heuristic=False,
    )

    # Step 4: Admissible A* with hard rules R1-R7 and difficulty factor
    primary_search = _astar_search(
        nodes_by_id,
        filtered_adj,
        start_node["node_id"],
        end_node["node_id"],
        use_heuristic=True,
    )

    # Step 6: No-route fallback (never relax hard rules)
    if primary_search is None:
        shortest_for_diag = baseline or _astar_search(
            nodes_by_id,
            all_edges_adj,
            start_node["node_id"],
            end_node["node_id"],
            use_heuristic=False,
        )
        blocking_barriers: list[dict[str, str]] = []
        shortest_reasons: set[str] = set()
        if shortest_for_diag is not None:
            for e in shortest_for_diag[1]:
                allowed, rule_id, reason = _edge_is_allowed(e, profile, query_time)
                if not allowed and reason:
                    blocking_barriers.append(
                        {
                            "edge_id": e["edge_id"],
                            "rule": rule_id or "",
                            "reason": reason,
                        }
                    )
                    shortest_reasons.add(reason)

        nearest_reachable = _find_nearest_reachable_node(
            nodes_by_id,
            filtered_adj,
            start_node["node_id"],
            end_node["node_id"],
        )

        reasons_list = sorted(shortest_reasons or all_blocked_reasons)
        barrier_summary = (
            ", ".join(
                f"{b['edge_id']} ({b['rule']}: {b['reason']})"
                for b in blocking_barriers
            )
            if blocking_barriers
            else ", ".join(reasons_list)
        )
        explanation = (
            f"No feasible route found for the {profile} profile under active "
            f"constraints at {query_time}."
        )
        if barrier_summary:
            explanation += f" Shortest path blocked by: {barrier_summary}."
        explanation += (
            f" Nearest reachable point is {nearest_reachable['name']} "
            f"({nearest_reachable['distance_to_destination_m']:.1f} m from destination)."
        )

        return {
            "reachable": False,
            "engine": "backend_fallback_astar",
            "profile": profile,
            "weather": weather,
            "rain": weather == "raining",
            "query_time": query_time,
            "explanation": explanation,
            "blocking_reasons": reasons_list,
            "blocking_barriers": blocking_barriers,
            "nearest_reachable_node": nearest_reachable,
            "warnings": [
                "Hard accessibility constraints were not relaxed. Try another time window, "
                "check alternative entrances, or verify temporary blocks."
            ],
        }

    # Step 5: Lift backup route & pending unverified lift report handling
    p_nodes, p_edges, p_cost, p_expanded = primary_search
    lift_edges_used = [e for e in p_edges if _is_lift_edge(e)]
    alternative_route: dict[str, Any] | None = None
    extra_warnings: list[str] = []

    if lift_edges_used:
        backup_search = _astar_search(
            nodes_by_id,
            filtered_no_lift_adj,
            start_node["node_id"],
            end_node["node_id"],
            use_heuristic=True,
        )
        pending_lift_ids = [
            e["edge_id"]
            for e in lift_edges_used
            if _canonical_edge_id(e["edge_id"]) in pending_canonical_ids
        ]

        if backup_search is not None:
            b_nodes, b_edges, b_cost, b_expanded = backup_search
            if pending_lift_ids:
                # Section 3.4 Step 5: backup route shown first, lift route becomes alternative
                lift_summary = _format_route_summary(
                    nodes_by_id=nodes_by_id,
                    node_ids=p_nodes,
                    edge_path=p_edges,
                    total_cost=p_cost,
                    expanded_nodes=p_expanded,
                    edge_factors=edge_factors,
                    difficult_threshold=difficult_threshold,
                    stale_days=stale_days,
                    pending_canonical_ids=pending_canonical_ids,
                    baseline=baseline,
                    profile=profile,
                    weather=weather,
                    query_time=query_time,
                )
                extra_warnings.append(
                    f"A lift on the shorter route ({', '.join(pending_lift_ids)}) has a "
                    f"pending unverified problem report; showing the lift-free backup route first."
                )
                primary_summary = _format_route_summary(
                    nodes_by_id=nodes_by_id,
                    node_ids=b_nodes,
                    edge_path=b_edges,
                    total_cost=b_cost,
                    expanded_nodes=b_expanded,
                    edge_factors=edge_factors,
                    difficult_threshold=difficult_threshold,
                    stale_days=stale_days,
                    pending_canonical_ids=pending_canonical_ids,
                    baseline=baseline,
                    profile=profile,
                    weather=weather,
                    query_time=query_time,
                    extra_warnings=extra_warnings,
                )
                primary_summary["alternative_route"] = lift_summary
                return primary_summary

            alternative_route = _format_route_summary(
                nodes_by_id=nodes_by_id,
                node_ids=b_nodes,
                edge_path=b_edges,
                total_cost=b_cost,
                expanded_nodes=b_expanded,
                edge_factors=edge_factors,
                difficult_threshold=difficult_threshold,
                stale_days=stale_days,
                pending_canonical_ids=pending_canonical_ids,
                baseline=baseline,
                profile=profile,
                weather=weather,
                query_time=query_time,
            )

    primary_summary = _format_route_summary(
        nodes_by_id=nodes_by_id,
        node_ids=p_nodes,
        edge_path=p_edges,
        total_cost=p_cost,
        expanded_nodes=p_expanded,
        edge_factors=edge_factors,
        difficult_threshold=difficult_threshold,
        stale_days=stale_days,
        pending_canonical_ids=pending_canonical_ids,
        baseline=baseline,
        profile=profile,
        weather=weather,
        query_time=query_time,
        extra_warnings=extra_warnings,
    )
    primary_summary["alternative_route"] = alternative_route
    return primary_summary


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

    # Delegate to Member 1's cognitive engine automatically once implemented
    cognitive_fn = getattr(cognitive_route_engine, "recommend_route", None)
    if callable(cognitive_fn):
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
        if has_var_kw or "rain" in sig.parameters:
            call_kwargs["rain"] = req["weather"] == "raining"
        result = cognitive_fn(**call_kwargs)
    else:
        result = _run_fallback_router(
            nodes=nodes,
            edges=edges,
            start_node=start_node,
            end_node=end_node,
            profile=req["profile"],
            weather=req["weather"],
            query_time=req["query_time"],
            stale_days=stale_days,
            difficult_threshold=difficult_threshold,
            pending_reports=pending_reports,
        )

    result.setdefault("start", req["start"])
    result.setdefault("destination", req["destination"])
    result.setdefault("rain", req["weather"] == "raining")
    result["response_time_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
    return jsonify(result), 200
