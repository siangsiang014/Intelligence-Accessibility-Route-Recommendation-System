"""Tests for app/cognitive/dijkstra.py and app/cognitive/astar.py (Issue #4)."""

from __future__ import annotations

import math

import pytest

from app.cognitive.astar import astar, haversine_m
from app.cognitive.dijkstra import Path, dijkstra


def _node(node_id: str, lat: float, lon: float) -> dict:
    return {"node_id": node_id, "lat": lat, "lon": lon}


def _edge(
    edge_id: str, from_node: str, to_node: str, distance_m: float
) -> dict:
    return {
        "edge_id": edge_id,
        "from_node": from_node,
        "to_node": to_node,
        "distance_m": distance_m,
    }


def _adj(
    edges: list[dict], factors: dict[str, float] | None = None
) -> dict[str, list[tuple[dict, float]]]:
    """Build adjacency with weight = distance_m x factor (default 1.0)."""
    factors = factors or {}
    adjacency: dict[str, list[tuple[dict, float]]] = {}
    for e in edges:
        weight = float(e["distance_m"]) * factors.get(e["edge_id"], 1.0)
        adjacency.setdefault(e["from_node"], []).append((e, weight))
    return adjacency


# Small hand-made graph: A -> B -> D is short but hard; A -> C -> D is longer
# but easy. Coordinates are ~1 m apart so the heuristic stays tiny relative
# to path costs.
NODES = {
    "A": _node("A", 1.560000, 103.638000),
    "B": _node("B", 1.560009, 103.638000),
    "C": _node("C", 1.560000, 103.638009),
    "D": _node("D", 1.560009, 103.638009),
}

EDGES = [
    _edge("E_AB", "A", "B", 10.0),
    _edge("E_BD", "B", "D", 10.0),
    _edge("E_AC", "A", "C", 15.0),
    _edge("E_CD", "C", "D", 15.0),
]


def test_astar_finds_cheapest_path_with_factors():
    # A-B-D: (10+10) m but factor 2.0 on E_BD -> cost 10+20=30.
    # A-C-D: 30 m, all easy -> cost 30. Tie in cost; make the hard route
    # strictly worse to assert ordering:
    adjacency = _adj(EDGES, factors={"E_BD": 2.5})  # A-B-D = 10+25 = 35
    result = astar(NODES, adjacency, "A", "D")
    assert isinstance(result, Path)
    assert result.node_ids == ["A", "C", "D"]
    assert result.edges[0]["edge_id"] == "E_AC"
    assert result.cost == pytest.approx(30.0)
    assert result.expanded_nodes >= 1


def test_astar_prefers_shortest_physical_route_when_factors_are_one():
    adjacency = _adj(EDGES)  # all factors 1.0
    result = astar(NODES, adjacency, "A", "D")
    assert result is not None
    assert result.node_ids == ["A", "B", "D"]
    assert result.cost == pytest.approx(20.0)


def test_astar_handles_parallel_edges():
    # Two parallel edges A->B: cheap smooth path (factor 1) and shorter but
    # rough path (factor 2.5). Cost 12 < 10 x 2.5 = 25, so E_AB_SMOOTH wins.
    nodes = {"A": NODES["A"], "B": NODES["B"]}
    edges = [
        _edge("E_AB_ROUGH", "A", "B", 10.0),
        _edge("E_AB_SMOOTH", "A", "B", 12.0),
    ]
    adjacency = _adj(edges, factors={"E_AB_ROUGH": 2.5})
    result = astar(nodes, adjacency, "A", "B")
    assert result is not None
    assert result.node_ids == ["A", "B"]
    assert [e["edge_id"] for e in result.edges] == ["E_AB_SMOOTH"]
    assert result.cost == pytest.approx(12.0)


def test_astar_returns_none_when_unreachable():
    nodes = {
        "A": _node("A", 1.56, 103.638),
        "Z": _node("Z", 1.57, 103.639),
    }
    adjacency: dict[str, list[tuple[dict, float]]] = {"A": []}
    assert astar(nodes, adjacency, "A", "Z") is None


def test_astar_equals_dijkstra_cost_when_all_factors_are_one():
    adjacency = _adj(EDGES)
    a = astar(NODES, adjacency, "A", "D")
    d = dijkstra(NODES, adjacency, "A", "D")
    assert a is not None and d is not None
    assert a.cost == pytest.approx(d.cost)
    assert a.node_ids == d.node_ids
    # Sanity on the shared fixture: shortest path is A-B-D at 20 m.
    assert a.cost == pytest.approx(20.0)


def test_astar_equals_dijkstra_cost_with_factors():
    factors = {"E_AB": 1.0, "E_BD": 2.5, "E_AC": 1.2, "E_CD": 1.1}
    adjacency = _adj(EDGES, factors)
    a = astar(NODES, adjacency, "A", "D")
    d = dijkstra(NODES, adjacency, "A", "D")
    assert a is not None and d is not None
    # Both search algorithms must agree on the optimal cost.
    assert a.cost == pytest.approx(d.cost)


def test_astar_start_equals_goal():
    result = astar(NODES, _adj(EDGES), "A", "A")
    assert result is not None
    assert result.node_ids == ["A"]
    assert result.edges == []
    assert result.cost == pytest.approx(0.0)


def test_dijkstra_returns_none_when_unreachable():
    nodes = {"A": NODES["A"], "Z": _node("Z", 1.57, 103.639)}
    assert dijkstra(nodes, {"A": []}, "A", "Z") is None


def test_haversine_known_distance():
    # ~111 km per degree of latitude at the equator of the mean Earth.
    d = haversine_m(0.0, 100.0, 1.0, 100.0)
    assert d == pytest.approx(111_194.9, rel=1e-3)
    assert haversine_m(1.5, 103.6, 1.5, 103.6) == 0.0
    assert not math.isnan(haversine_m(-89.0, 179.0, 89.0, -179.0))


def test_heuristic_missing_coordinates_degrades_to_dijkstra():
    # Nodes without lat/lon make h = 0; A* must still find the best path.
    nodes = {"A": {"node_id": "A"}, "B": {"node_id": "B"}}
    edges = [_edge("E1", "A", "B", 7.0)]
    result = astar(nodes, _adj(edges, factors={"E1": 2.0}), "A", "B")
    assert result is not None
    assert result.cost == pytest.approx(14.0)
