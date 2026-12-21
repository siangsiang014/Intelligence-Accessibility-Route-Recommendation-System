"""Campus graph knowledge base (Issue #4).

Currently a thin helper that normalises repository rows into the lookups
the cognitive engine needs (nodes by id, adjacency by from_node). The
pipeline reads its knowledge directly from these structures; a persistent
cached/validated knowledge base (e.g. for admin-report refreshes) is a
future extension and is intentionally unused for now.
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
