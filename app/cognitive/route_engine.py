"""Cognitive route recommendation engine (Issue #4).

``recommend_route`` wires the cognitive pipeline together:

0. ``frames`` supplies building lift hours for lift edges without their
   own, and ``knowledge_base`` indexes the nodes and edges.
1. ``rule_engine.filter_edges`` applies the hard IF-THEN constraints for
   the profile and query time.
2. ``fuzzy_engine.difficulty_factor`` scores every usable edge with the
   profile's Mamdani control system; edge cost = distance_m x factor.
3. ``astar`` searches the filtered graph with the admissible
   straight-line heuristic; ``dijkstra`` computes the distance-only
   baseline on edges that are only blocked/broken.
4. ``explanation`` renders the template-based explanation and warnings.

The returned dict matches docs/api_specification.md section 5 exactly
(reachable and unreachable cases) with ``"engine": "cognitive_astar"``.
The API endpoint adds ``start``, ``destination`` and ``response_time_ms``.
"""

from __future__ import annotations

from typing import Any

from app.cognitive.astar import astar
from app.cognitive.dijkstra import dijkstra
from app.cognitive.explanation import (
    DEFAULT_STALE_DAYS,
    build_explanation,
    build_unreachable_explanation,
    build_warnings,
    covered_ratio,
    is_step_free,
)
from app.cognitive.frames import (
    build_frames,
    fill_lift_hours,
    is_lift_edge,
    lift_warnings,
)
from app.cognitive.fuzzy_engine import difficulty_factor
from app.cognitive.knowledge_base import build_knowledge_base
from app.cognitive.rule_engine import REASON_DISPUTED, check_edge, filter_edges

#: Engine identifier reported in the API response.
ENGINE_NAME = "cognitive_astar"

#: Difficulty factor at or above which a segment is flagged as difficult.
DIFFICULT_SEGMENT_THRESHOLD = 2.0

#: Blocking reason code -> Design report Table 3.2 rule id (profile-independent).
#: "DATA" is the data-trust rule, which has no R number in the report.
_RULE_BY_REASON: dict[str, str] = {
    "edge_blocked": "R5",
    "facility_out_of_service": "R6",
    "outside_operating_hours": "R6",
    "width_too_narrow": "R7",
    "slope_too_steep": "R8",
    REASON_DISPUTED: "DATA",
}


def _rule_id_for(profile: str, reason: str) -> str:
    """Map a blocking reason to its Table 3.2 rule id for the profile."""
    if reason == "stairs_excluded":
        return "R3" if profile == "stroller" else "R1"
    if reason == "uncut_kerb_excluded":
        return "R4" if profile == "stroller" else "R2"
    return _RULE_BY_REASON.get(reason, "")


def _has_steps(edge: dict[str, Any]) -> bool:
    """True when stairs are confirmed (stairs == "yes" or stair_count > 0)."""
    if edge.get("stairs") == "yes":
        return True
    stair_count = edge.get("stair_count")
    return stair_count is not None and int(stair_count) > 0


def _baseline_adjacency(
    edges: list[dict[str, Any]],
) -> dict[str, list[tuple[dict[str, Any], float]]]:
    """Distance-only adjacency: only blocked walkways & broken lifts removed."""
    adjacency: dict[str, list[tuple[dict[str, Any], float]]] = {}
    for edge in edges:
        if edge.get("is_blocked") or not edge.get("in_service", 1):
            continue
        adjacency.setdefault(edge["from_node"], []).append(
            (edge, float(edge["distance_m"]))
        )
    return adjacency


def _diagnostic_adjacency(
    edges_by_node: dict[str, list[dict[str, Any]]],
) -> dict[str, list[tuple[dict[str, Any], float]]]:
    """Distance-only adjacency over ALL edges, closed ones included.

    Only for naming the barriers of an unreachable destination; a path
    found on it must never be returned as a route.
    """
    return {
        node_id: [(edge, float(edge["distance_m"])) for edge in node_edges]
        for node_id, node_edges in edges_by_node.items()
    }


def recommend_route(
    *,
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    buildings: list[dict[str, Any]] | None = None,
    start_node: str,
    end_node: str,
    profile: str,
    weather: str = "clear",
    query_time: str = "12:00",
    stale_days: int = DEFAULT_STALE_DAYS,
    difficult_threshold: float = DIFFICULT_SEGMENT_THRESHOLD,
    pending_reports: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute an accessible route and build the API response dict.

    Args:
        nodes: Node dicts (node_id, lat, lon, name, ...) from the repository.
        edges: Edge dicts (from_node, to_node, distance_m, accessibility
            attributes, ...) from the repository, including blocked edges.
        buildings: Building rows from the repository, or None. Their lift
            hours apply to lift edges without ``open_hours`` (rule R6).
        start_node: Start node id.
        end_node: Destination node id.
        profile: "wheelchair" | "crutch" | "stroller" | "pedestrian".
        weather: "clear" | "raining".
        query_time: "HH:MM" 24-hour evaluation time.
        stale_days: Days after which observed_date counts as stale.
        difficult_threshold: Difficulty factor threshold for warnings.
        pending_reports: Unverified pending user reports (status
            "pending"); edges they name carry a warning, and a pending
            broken-lift report on a route lift promotes the lift-free
            backup route (Design 3.4 Step 5).

    Returns:
        Response dict per docs/api_specification.md section 5 with
        ``engine == "cognitive_astar"`` (without start/destination/
        response_time_ms, which the endpoint adds).
    """
    frames = build_frames(buildings or [])
    edges = fill_lift_hours(nodes, edges, frames)
    nodes_by_id, edges_by_node = build_knowledge_base(nodes, edges)
    pending_reports = pending_reports or []
    pending_canonical_ids = {
        _canonical_edge_id(r["edge_id"]) for r in pending_reports if r.get("edge_id")
    }

    # Step 1: hard rules.
    usable_edges, blocking_reasons = filter_edges(edges, profile, query_time)

    # Step 2: fuzzy difficulty factors -> A* edge costs.
    edge_factors: dict[str, float] = {}
    for edge in usable_edges:
        factor = difficulty_factor(edge, profile, weather)
        edge_factors[edge["edge_id"]] = factor

    cognitive_adj: dict[str, list[tuple[dict[str, Any], float]]] = {}
    no_lift_adj: dict[str, list[tuple[dict[str, Any], float]]] = {}
    for edge in usable_edges:
        cost = float(edge["distance_m"]) * edge_factors[edge["edge_id"]]
        cognitive_adj.setdefault(edge["from_node"], []).append((edge, cost))
        if not is_lift_edge(edge):
            no_lift_adj.setdefault(edge["from_node"], []).append((edge, cost))

    # Step 3: distance-only Dijkstra baseline.
    baseline = dijkstra(
        nodes_by_id, _baseline_adjacency(edges), start_node, end_node
    )

    # Step 4: admissible A* over the filtered, weighted graph.
    result = astar(nodes_by_id, cognitive_adj, start_node, end_node)

    # Step 5 (unreachable): never relax hard rules.
    if result is None:
        return _unreachable_response(
            nodes_by_id=nodes_by_id,
            cognitive_adj=cognitive_adj,
            start_node=start_node,
            end_node=end_node,
            profile=profile,
            weather=weather,
            query_time=query_time,
            blocking_reasons=blocking_reasons,
            edges=edges,
            edges_by_node=edges_by_node,
        )

    # Design 3.4 Step 5: lift backup routes and pending-lift priority.
    lift_edges_used = [e for e in result.edges if is_lift_edge(e)]
    extra_warnings: list[str] = []
    if lift_edges_used:
        backup = astar(nodes_by_id, no_lift_adj, start_node, end_node)
        pending_lift_ids = [
            e["edge_id"]
            for e in lift_edges_used
            if _canonical_edge_id(e["edge_id"]) in pending_canonical_ids
        ]
        if backup is not None:
            if pending_lift_ids:
                # Pending unverified problem on the lift: show the lift-free
                # backup first, lift route becomes the alternative.
                lift_summary = _reachable_response(
                    nodes_by_id=nodes_by_id,
                    path=result,
                    baseline=baseline,
                    profile=profile,
                    weather=weather,
                    query_time=query_time,
                    edge_factors=edge_factors,
                    stale_days=stale_days,
                    difficult_threshold=difficult_threshold,
                    frames=frames,
                    pending_canonical_ids=pending_canonical_ids,
                )
                extra_warnings.append(
                    f"A lift on the shorter route ({', '.join(pending_lift_ids)}) has a "
                    f"pending unverified problem report; showing the lift-free backup route first."
                )
                backup_summary = _reachable_response(
                    nodes_by_id=nodes_by_id,
                    path=backup,
                    baseline=baseline,
                    profile=profile,
                    weather=weather,
                    query_time=query_time,
                    edge_factors=edge_factors,
                    stale_days=stale_days,
                    difficult_threshold=difficult_threshold,
                    frames=frames,
                    pending_canonical_ids=pending_canonical_ids,
                    extra_warnings=extra_warnings,
                )
                backup_summary["alternative_route"] = lift_summary
                return backup_summary

            alternative = _reachable_response(
                nodes_by_id=nodes_by_id,
                path=backup,
                baseline=baseline,
                profile=profile,
                weather=weather,
                query_time=query_time,
                edge_factors=edge_factors,
                stale_days=stale_days,
                difficult_threshold=difficult_threshold,
                frames=frames,
                pending_canonical_ids=pending_canonical_ids,
            )
            summary = _reachable_response(
                nodes_by_id=nodes_by_id,
                path=result,
                baseline=baseline,
                profile=profile,
                weather=weather,
                query_time=query_time,
                edge_factors=edge_factors,
                stale_days=stale_days,
                difficult_threshold=difficult_threshold,
                frames=frames,
                pending_canonical_ids=pending_canonical_ids,
                extra_warnings=extra_warnings,
            )
            summary["alternative_route"] = alternative
            return summary

    return _reachable_response(
        nodes_by_id=nodes_by_id,
        path=result,
        baseline=baseline,
        profile=profile,
        weather=weather,
        query_time=query_time,
        edge_factors=edge_factors,
        stale_days=stale_days,
        difficult_threshold=difficult_threshold,
        frames=frames,
        pending_canonical_ids=pending_canonical_ids,
        extra_warnings=extra_warnings,
    )


def _canonical_edge_id(edge_id: str) -> str:
    """Strip the _REV suffix so paired bidirectional edges share an id."""
    return edge_id[:-4] if edge_id.endswith("_REV") else edge_id


def _reachable_response(
    *,
    nodes_by_id: dict[str, dict[str, Any]],
    path,
    baseline,
    profile: str,
    weather: str,
    query_time: str,
    edge_factors: dict[str, float],
    stale_days: int,
    difficult_threshold: float,
    frames: dict[str, dict[str, Any]],
    pending_canonical_ids: set[str] | None = None,
    extra_warnings: list[str] | None = None,
) -> dict[str, Any]:
    """Assemble the reachable-route response dict."""
    node_ids = path.node_ids
    edge_path = path.edges

    total_distance = round(sum(float(e["distance_m"]) for e in edge_path), 1)
    ratio = covered_ratio(edge_path)
    step_free = is_step_free(edge_path)

    stairs_avoided = 0
    baseline_distance = None
    if baseline is not None:
        baseline_distance = round(
            sum(float(e["distance_m"]) for e in baseline.edges), 1
        )
        base_stairs = sum(1 for e in baseline.edges if _has_steps(e))
        route_stairs = sum(1 for e in edge_path if _has_steps(e))
        stairs_avoided = max(0, base_stairs - route_stairs)

    explanation = build_explanation(
        total_distance_m=total_distance,
        baseline_distance_m=baseline_distance,
        stairs_avoided=stairs_avoided,
        covered_ratio_value=ratio,
        step_free=step_free,
        profile=profile,
        weather=weather,
    )
    warnings: list[str] = list(extra_warnings or [])
    warnings.extend(
        build_warnings(
            edge_path,
            edge_factors=edge_factors,
            difficult_threshold=difficult_threshold,
            stale_days=stale_days,
        )
    )
    if any(is_lift_edge(e) for e in edge_path):
        warnings.append(
            "This route depends on lift segment(s): "
            f"{', '.join(e['edge_id'] for e in edge_path if is_lift_edge(e))}."
        )
        warnings.extend(lift_warnings(edge_path, nodes_by_id, frames))
    if pending_canonical_ids:
        pending_edges = [
            e["edge_id"]
            for e in edge_path
            if _canonical_edge_id(e["edge_id"]) in pending_canonical_ids
        ]
        if pending_edges:
            warnings.append(
                f"Pending unverified user barrier report(s) exist on segment(s): "
                f"{', '.join(pending_edges)}."
            )

    coordinates = [
        [nodes_by_id[nid]["lon"], nodes_by_id[nid]["lat"]] for nid in node_ids
    ]
    leaflet_points = [
        [nodes_by_id[nid]["lat"], nodes_by_id[nid]["lon"]] for nid in node_ids
    ]

    baseline_comparison = None
    if baseline is not None:
        extra_m = round(max(0.0, total_distance - baseline_distance), 1)
        extra_pct = (
            round((extra_m / baseline_distance) * 100.0, 1)
            if baseline_distance > 0
            else 0.0
        )
        baseline_comparison = {
            "shortest_distance_m": baseline_distance,
            "extra_distance_m": extra_m,
            "extra_distance_pct": extra_pct,
            "barriers_avoided": stairs_avoided,
            "baseline_expanded_nodes": baseline.expanded_nodes,
        }

    difficult_segments = sum(
        1
        for e in edge_path
        if edge_factors.get(e["edge_id"], 1.0) >= difficult_threshold
    )

    return {
        "reachable": True,
        "engine": ENGINE_NAME,
        "profile": profile,
        "weather": weather,
        "rain": weather == "raining",
        "query_time": query_time,
        "distance_m": total_distance,
        "accessibility_cost": round(path.cost, 2),
        "step_free": step_free,
        "covered_ratio": ratio,
        "difficult_segments": difficult_segments,
        "uses_lift": any(is_lift_edge(e) for e in edge_path),
        "expanded_nodes": path.expanded_nodes,
        "node_ids": node_ids,
        "edge_ids": [e["edge_id"] for e in edge_path],
        "geometry": {"type": "LineString", "coordinates": coordinates},
        "leaflet_points": leaflet_points,
        "explanation": explanation,
        "warnings": warnings,
        "baseline_comparison": baseline_comparison,
        "alternative_route": None,
    }


def _unreachable_response(
    *,
    nodes_by_id: dict[str, dict[str, Any]],
    cognitive_adj: dict[str, list[tuple[dict[str, Any], float]]],
    start_node: str,
    end_node: str,
    profile: str,
    weather: str,
    query_time: str,
    blocking_reasons: set[str],
    edges: list[dict[str, Any]],
    edges_by_node: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Assemble the no-feasible-route response dict (rules never relaxed)."""
    # Barriers on the distance-only shortest path, for diagnosis only. When
    # closed edges cut off the destination there is no baseline path, so
    # search again with the closed edges included to find those barriers.
    diagnosis = dijkstra(
        nodes_by_id, _baseline_adjacency(edges), start_node, end_node
    ) or dijkstra(
        nodes_by_id, _diagnostic_adjacency(edges_by_node), start_node, end_node
    )

    blocking_barriers: list[dict[str, str]] = []
    if diagnosis is not None:
        for e in diagnosis.edges:
            allowed, reason = check_edge(e, profile, query_time)
            if not allowed and reason:
                blocking_barriers.append(
                    {
                        "edge_id": e["edge_id"],
                        "rule": _rule_id_for(profile, reason),
                        "reason": reason,
                    }
                )

    nearest = _nearest_reachable_node(
        nodes_by_id, cognitive_adj, start_node, end_node
    )

    reasons = sorted(blocking_reasons or {b["reason"] for b in blocking_barriers})
    explanation = build_unreachable_explanation(
        profile=profile,
        query_time=query_time,
        blocking_reasons=reasons,
    )
    if nearest is not None:
        explanation += (
            f" Nearest reachable point is {nearest['name']} "
            f"({nearest['distance_to_destination_m']:.1f} m from destination)."
        )

    return {
        "reachable": False,
        "engine": ENGINE_NAME,
        "profile": profile,
        "weather": weather,
        "rain": weather == "raining",
        "query_time": query_time,
        "explanation": explanation,
        "blocking_reasons": reasons,
        "blocking_barriers": blocking_barriers,
        "nearest_reachable_node": nearest,
        "warnings": [
            "Hard accessibility constraints were not relaxed. Try another time window, "
            "check alternative entrances, or verify temporary blocks."
        ],
    }


def _nearest_reachable_node(
    nodes_by_id: dict[str, dict[str, Any]],
    adjacency: dict[str, list[tuple[dict[str, Any], float]]],
    start_id: str,
    goal_id: str,
) -> dict[str, Any] | None:
    """Reachable node closest (straight-line) to the goal, with distances."""
    import heapq

    from app.cognitive.astar import haversine_m

    if start_id not in nodes_by_id or goal_id not in nodes_by_id:
        return None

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

    if not dist_from_start:
        return None

    goal = nodes_by_id[goal_id]
    best_id, best_goal_dist = None, float("inf")
    for nid in dist_from_start:
        node = nodes_by_id[nid]
        d_goal = haversine_m(
            float(node["lat"]), float(node["lon"]),
            float(goal["lat"]), float(goal["lon"]),
        )
        if d_goal < best_goal_dist or (
            d_goal == best_goal_dist
            and dist_from_start[nid] < dist_from_start.get(best_id, float("inf"))
        ):
            best_goal_dist, best_id = d_goal, nid

    if best_id is None:
        return None
    best = nodes_by_id[best_id]
    return {
        "node_id": best["node_id"],
        "name": best["name"],
        "distance_to_destination_m": round(best_goal_dist, 1),
        "distance_from_start_m": round(dist_from_start[best_id], 1),
        "position": [best["lat"], best["lon"]],
        "coordinates": [best["lon"], best["lat"]],
    }
