"""Tests for the knowledge base and building frames (Issue #10).

Building frames supply lift hours for rule R6 when the lift edge itself has
none. Graph used below: A --lift--> B --walkway--> C, with the lift inside
building BLD.
"""

from __future__ import annotations

import copy
from datetime import date

import pytest

from app.cognitive.frames import build_frames
from app.cognitive.knowledge_base import build_knowledge_base
from app.cognitive.route_engine import recommend_route

HOURS_UNKNOWN = "Lift hours are unknown"
NO_LIFT = "no lift available"


def _nodes(a_building: str | None = "BLD", b_building: str | None = "BLD") -> list[dict]:
    buildings = {"A": a_building, "B": b_building, "C": None}
    return [
        {
            "node_id": node_id,
            "name": node_id,
            "building_id": building_id,
            "lat": 1.5600 + index * 0.0001,
            "lon": 103.6380,
        }
        for index, (node_id, building_id) in enumerate(buildings.items())
    ]


def _edge(edge_id: str, from_node: str, to_node: str, **overrides) -> dict:
    edge = {
        "edge_id": edge_id,
        "from_node": from_node,
        "to_node": to_node,
        "edge_type": "walkway",
        "distance_m": 20.0,
        "stairs": "no",
        "stair_count": 0,
        "slope_deg": 1.0,
        "width_m": 2.0,
        "surface": "smooth_paved",
        "kerb": "none",
        "covered": "yes",
        "slippery_when_wet": "no",
        "in_service": 1,
        "is_blocked": 0,
        "open_hours": None,
        "verification_status": "verified",
        "observed_date": date.today().isoformat(),
    }
    edge.update(overrides)
    return edge


def _edges(**lift_overrides) -> list[dict]:
    return [
        _edge("LIFT", "A", "B", edge_type="lift", **lift_overrides),
        _edge("WALK", "B", "C"),
    ]


def _building(building_id: str = "BLD", **overrides) -> dict:
    building = {
        "building_id": building_id,
        "lift_available": "yes",
        "lift_open": "08:00",
        "lift_close": "18:00",
    }
    building.update(overrides)
    return building


def _recommend(query_time: str, *, nodes=None, edges=None, **kwargs) -> dict:
    return recommend_route(
        nodes=nodes or _nodes(),
        edges=edges or _edges(),
        start_node="A",
        end_node="C",
        profile="pedestrian",
        query_time=query_time,
        **kwargs,
    )


def _has_warning(body: dict, text: str) -> bool:
    return any(text in w and "LIFT" in w for w in body["warnings"])


def test_build_knowledge_base_indexes_nodes_and_edges():
    nodes_by_id, adjacency = build_knowledge_base(_nodes(), _edges())
    assert set(nodes_by_id) == {"A", "B", "C"}
    assert [e["edge_id"] for e in adjacency["A"]] == ["LIFT"]


def test_build_frames_keeps_lift_slots():
    frame = build_frames([_building()])["BLD"]
    assert (frame["lift_available"], frame["lift_open"], frame["lift_close"]) == (
        "yes", "08:00", "18:00",
    )


def test_frame_hours_close_lift_under_r6():
    open_body = _recommend("10:00", buildings=[_building()])
    assert open_body["edge_ids"] == ["LIFT", "WALK"]
    assert not _has_warning(open_body, HOURS_UNKNOWN)

    closed = _recommend("20:00", buildings=[_building()])
    assert closed["reachable"] is False
    assert closed["blocking_barriers"] == [
        {"edge_id": "LIFT", "rule": "R6", "reason": "outside_operating_hours"}
    ]


@pytest.mark.parametrize(
    "nodes", [_nodes(a_building=None), _nodes(b_building=None)], ids=["to", "from"]
)
def test_building_found_from_either_end_node(nodes):
    assert _recommend("20:00", nodes=nodes, buildings=[_building()])["reachable"] is False


def test_edge_hours_override_frame_hours():
    edges = _edges(open_hours="19:00-23:00")
    assert _recommend("20:00", edges=edges, buildings=[_building()])["reachable"] is True
    assert _recommend("10:00", edges=edges, buildings=[_building()])["reachable"] is False


@pytest.mark.parametrize(
    "buildings",
    [
        None,
        [],
        [_building(lift_open=None, lift_close=None)],
        [_building(lift_close="")],
        [_building(lift_open="morning")],
        [_building("OTHER")],
    ],
)
def test_missing_hours_keep_lift_usable_with_warning(buildings):
    body = _recommend("23:00", buildings=buildings)
    assert body["edge_ids"] == ["LIFT", "WALK"]
    assert _has_warning(body, HOURS_UNKNOWN)


def test_conflicting_building_hours_count_as_unknown():
    # A lift joining two buildings with different hours: no guess is made.
    buildings = [_building("B1"), _building("B2", lift_close="22:00")]
    body = _recommend("20:00", nodes=_nodes("B1", "B2"), buildings=buildings)
    assert body["reachable"] is True
    assert _has_warning(body, HOURS_UNKNOWN)


def test_known_edge_hours_need_no_frame():
    body = _recommend("10:00", edges=_edges(open_hours="08:00-18:00"), buildings=None)
    assert body["reachable"] is True
    assert not _has_warning(body, HOURS_UNKNOWN)


def test_frame_hours_apply_to_lift_edges_only():
    edges = [_edge("E1", "A", "B"), _edge("WALK", "B", "C")]
    body = _recommend("23:00", edges=edges, buildings=[_building()])
    assert body["edge_ids"] == ["E1", "WALK"]
    assert not any("lift" in w.lower() for w in body["warnings"])


def test_lift_marked_unavailable_warns_but_does_not_block():
    body = _recommend("10:00", buildings=[_building(lift_available="no")])
    assert body["edge_ids"] == ["LIFT", "WALK"]
    assert _has_warning(body, NO_LIFT)
    for status in ("yes", "unknown"):
        other = _recommend("10:00", buildings=[_building(lift_available=status)])
        assert not _has_warning(other, NO_LIFT)


def test_inputs_are_not_mutated():
    nodes, edges, buildings = _nodes(), _edges(), [_building()]
    before = copy.deepcopy((nodes, edges, buildings))
    for query_time in ("10:00", "20:00"):
        _recommend(query_time, nodes=nodes, edges=edges, buildings=buildings)
    assert (nodes, edges, buildings) == before
