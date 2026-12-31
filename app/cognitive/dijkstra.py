"""Distance-only Dijkstra baseline (Issue #4, search part).

Own implementation on top of ``heapq`` (no networkx). It computes the
shortest path by *whatever weight the caller puts in the adjacency map* —
the pure baseline uses raw ``distance_m`` as weight, mirroring Design
Section 3.4 Step 3 (only blocked walkways and broken lifts are removed,
no accessibility factors are applied).

The search is reused as the fallback in test scenarios where A* and the
baseline must agree when every difficulty factor is 1.0.
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Path:
    """Result of a successful graph search.

    Attributes:
        node_ids: Node ids in travel order, start first, goal last.
        edges: Edge dicts in travel order (one per hop; for parallel edges
            the cheapest one actually used).
        cost: Total accumulated weight of the path.
        expanded_nodes: Number of heap pops that led to a settled node —
            reported in the API as a search-effort statistic.
    """

    node_ids: list[str]
    edges: list[dict[str, Any]] = field(default_factory=list)
    cost: float = 0.0
    expanded_nodes: int = 0


def dijkstra(
    nodes_by_id: dict[str, dict[str, Any]],
    adjacency: dict[str, list[tuple[dict[str, Any], float]]],
    start_id: str,
    goal_id: str,
) -> Path | None:
    """Dijkstra shortest path from ``start_id`` to ``goal_id``.

    Args:
        nodes_by_id: Node dicts keyed by node_id (unused here, kept for a
            signature compatible with ``astar``).
        adjacency: Adjacency map keyed by from_node; each value is a list
            of ``(edge, weight)`` pairs. Parallel edges between the same
            pair of nodes simply appear as multiple entries and are handled
            by the standard relaxation step.
        start_id: Start node id (must exist in ``adjacency``'s key space).
        goal_id: Goal node id.

    Returns:
        ``Path`` when the goal is reachable, otherwise ``None``.
    """
    open_heap: list[tuple[float, int, str]] = [(0.0, 0, start_id)]
    g_score: dict[str, float] = {start_id: 0.0}
    came_from: dict[str, tuple[str, dict[str, Any]]] = {}
    expanded = 0
    tie_breaker = 0

    while open_heap:
        current_g, _, current = heapq.heappop(open_heap)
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
                tie_breaker += 1
                heapq.heappush(open_heap, (tentative, tie_breaker, neighbor))

    return None


def _reconstruct(
    goal_id: str,
    came_from: dict[str, tuple[str, dict[str, Any]]],
    cost: float,
    expanded: int,
) -> Path:
    """Walk the came_from chain back to the start and reverse it."""
    node_ids = [goal_id]
    edges: list[dict[str, Any]] = []
    current = goal_id
    while current in came_from:
        prev, edge = came_from[current]
        edges.append(edge)
        node_ids.append(prev)
        current = prev
    node_ids.reverse()
    edges.reverse()
    return Path(node_ids=node_ids, edges=edges, cost=cost, expanded_nodes=expanded)
