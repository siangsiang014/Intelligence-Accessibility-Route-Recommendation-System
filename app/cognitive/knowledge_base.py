"""Campus graph knowledge base (Issues #4 and #10).

Turns repository rows into the lookups ``route_engine.recommend_route``
works with: nodes by id, and every edge (closed ones included) by
from_node. The engine rebuilds it per request from the rows it is given;
caching the graph is the repository's job.
"""

from __future__ import annotations

from typing import Any


def build_knowledge_base(
    nodes: list[dict[str, Any]], edges: list[dict[str, Any]]
) -> tuple[dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    """Return (nodes_by_id, adjacency) from repository rows."""
    nodes_by_id = {n["node_id"]: n for n in nodes}
    adjacency: dict[str, list[dict[str, Any]]] = {}
    for edge in edges:
        adjacency.setdefault(edge["from_node"], []).append(edge)
    return nodes_by_id, adjacency
