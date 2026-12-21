"""A* search over the campus graph (Issue #4, search part).

Own implementation on top of ``heapq`` (not networkx). Edge cost is
``distance_m x factor`` where ``factor`` is the accessibility difficulty
computed by the fuzzy engine; the heuristic is the haversine straight-line
distance between node coordinates.

## Admissibility argument

The heuristic is admissible — it never overestimates the remaining cost —
provided every difficulty factor is **>= 1.0**:

1. The physical walking distance of any path between two nodes is at least
   the straight-line (great-circle) distance between them, and every edge
   stored in the database satisfies ``distance_m >= straight_line_m`` (the
   importer's ``validate_edge_distance`` enforces this, raising edges that
   fall short up to the straight-line value).
2. Edge cost = distance_m x factor with factor >= 1.0, so each edge's cost
   is at least its physical distance.
3. Therefore the true remaining cost from any node n (sum of edge costs
   along the best path) is >= sum of physical distances >= straight-line
   distance from n to the goal, which is exactly h(n).

With h admissible and consistent (the triangle inequality guarantees
h(n) <= cost(n, n') + h(n'), since cost(n, n') >= straight(n, n') and the
straight-line distance satisfies the triangle inequality), A* is optimal:
the first time the goal is popped from the heap, its g-score is the minimum
path cost. If any factor were below 1.0, an edge's cost could be shorter
than its physical distance, breaking both arguments, so the fuzzy engine
clamps difficulty factors to [1.0, 3.0].

## Implementation notes

Parallel edges between the same pair of nodes appear as multiple
``(edge, weight)`` entries under the same from_node key; standard relaxation
naturally keeps the cheapest one. Edges are keyed by ``from_node`` and the
goal is matched by ``to_node`` inside the loop.
"""

from __future__ import annotations

import heapq
import math
from typing import Any

from app.cognitive.dijkstra import Path, _reconstruct

_EARTH_RADIUS_M = 6_371_000.0


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres between two WGS84 points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * _EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def astar(
    nodes_by_id: dict[str, dict[str, Any]],
    adjacency: dict[str, list[tuple[dict[str, Any], float]]],
    start_id: str,
    goal_id: str,
) -> Path | None:
    """A* search from ``start_id`` to ``goal_id``.

    Args:
        nodes_by_id: Node dicts keyed by node_id; each must have ``lat`` and
            ``lon`` for the heuristic. Missing coordinates are treated as
            h = 0 (degrades gracefully to Dijkstra behaviour).
        adjacency: Adjacency map keyed by from_node; each value is a list of
            ``(edge, weight)`` pairs where weight = distance_m x factor.
            Parallel edges between the same pair of nodes are multiple
            entries and are handled by standard relaxation.
        start_id: Start node id.
        goal_id: Goal node id.

    Returns:
        ``Path`` when the goal is reachable, otherwise ``None``.
    """
    goal = nodes_by_id.get(goal_id, {})
    goal_lat = goal.get("lat")
    goal_lon = goal.get("lon")

    def heuristic(node_id: str) -> float:
        if goal_lat is None or goal_lon is None:
            return 0.0
        node = nodes_by_id.get(node_id, {})
        lat, lon = node.get("lat"), node.get("lon")
        if lat is None or lon is None:
            return 0.0
        return haversine_m(float(lat), float(lon), float(goal_lat), float(goal_lon))

    open_heap: list[tuple[float, float, int, str]] = [(0.0, 0.0, 0, start_id)]
    g_score: dict[str, float] = {start_id: 0.0}
    came_from: dict[str, tuple[str, dict[str, Any]]] = {}
    expanded = 0
    tie_breaker = 0

    while open_heap:
        f, current_g, _, current = heapq.heappop(open_heap)
        if current_g > g_score.get(current, float("inf")):
            continue  # stale heap entry

        expanded += 1
        if current == goal_id:
            return _reconstruct(current, came_from, current_g, expanded)

        for edge, weight in adjacency.get(current, []):
            neighbor = edge["to_node"]
            tentative = current_g + weight
            if tentative < g_score.get(neighbor, float("inf")):
                g_score[neighbor] = tentative
                came_from[neighbor] = (current, edge)
                h = heuristic(neighbor)
                tie_breaker += 1
                heapq.heappush(
                    open_heap, (tentative + h, tentative, tie_breaker, neighbor)
                )

    return None
