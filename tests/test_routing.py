"""Integration tests for the cognitive route engine (Issue #4).

Loads data/sample/sample_graph.json into a temporary database via
scripts/init_database.py, then calls POST /api/route from N28_ENT to
N28A_ENT at 14:00 and checks the four scenario outcomes. If a fuzzy
result legitimately differs from an expected route, the test failure
should be read as a calibration finding, not forced to green.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from app import create_app
from app.cognitive.explanation import DEFAULT_STALE_DAYS, is_stale
from app.cognitive.route_engine import recommend_route
from app.config import TestConfig
from app.database.connection import apply_schema, connect_db
from scripts.init_database import import_sample_json

SAMPLE_GRAPH = (
    Path(__file__).resolve().parent.parent / "data" / "sample" / "sample_graph.json"
)


@pytest.fixture()
def sample_app(tmp_path: Path):
    db_file = tmp_path / "sample_iars.db"
    conn = connect_db(db_file)
    try:
        apply_schema(conn)
        counts = import_sample_json(conn, SAMPLE_GRAPH)
        assert counts["nodes"] == 5
        assert counts["edges"] == 14  # 7 base + 7 _REV
    finally:
        conn.close()
    return create_app(
        {
            "TESTING": True,
            "SECRET_KEY": TestConfig.SECRET_KEY,
            "DATABASE_PATH": str(db_file),
            "ADMIN_USERNAME": "admin",
            "ADMIN_PASSWORD": "secret-password",
            "MAX_SNAP_DISTANCE_M": 100.0,
            "DATA_STALE_DAYS": 183,
        }
    )


@pytest.fixture()
def sample_client(sample_app):
    return sample_app.test_client()


def _route(sample_client, profile: str, weather: str = "clear") -> dict:
    res = sample_client.post(
        "/api/route",
        json={
            "start": "N28_ENT",
            "destination": "N28A_ENT",
            "profile": profile,
            "weather": weather,
            "query_time": "14:00",
        },
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body["engine"] == "cognitive_astar"
    return body


# ---------------------------------------------------------------------------
# Scenario 1: pedestrian, clear -> parking-lot route (135 m)
# ---------------------------------------------------------------------------

def test_pedestrian_clear_uses_parking_lot_route(sample_client):
    body = _route(sample_client, "pedestrian", "clear")
    assert body["reachable"] is True
    assert body["node_ids"] == ["N28_ENT", "PARK_N28", "N28A_ENT"]
    assert body["distance_m"] == 135.0


# ---------------------------------------------------------------------------
# Scenario 2: pedestrian, raining -> covered bridge route (145 m)
# ---------------------------------------------------------------------------

def test_pedestrian_raining_uses_covered_bridge_route(sample_client):
    body = _route(sample_client, "pedestrian", "raining")
    assert body["reachable"] is True
    assert body["node_ids"] == ["N28_ENT", "N28_BRIDGE", "N28A_L2", "N28A_ENT"]
    assert body["distance_m"] == 145.0
    # The bridge route is fully covered; the parking route has none.
    assert body["covered_ratio"] == 1.0


# ---------------------------------------------------------------------------
# Scenario 3: wheelchair, clear -> unreachable. R8 (wheelchair slope > 8
# deg) removes the 12-deg road edge E2; R1 removes the stairs edges
# (E1, E6); R6 removes the broken lift (E7). Nothing remains.
# ---------------------------------------------------------------------------

def test_wheelchair_clear_unreachable_with_reasons(sample_client):
    body = _route(sample_client, "wheelchair", "clear")
    assert body["reachable"] is False
    assert "facility_out_of_service" in body["blocking_reasons"]
    assert "slope_too_steep" in body["blocking_reasons"]
    assert "stairs_excluded" in body["blocking_reasons"]
    assert body["blocking_reasons"] == sorted(body["blocking_reasons"])
    assert body["nearest_reachable_node"] is not None


# ---------------------------------------------------------------------------
# Scenario 4: stroller, clear -> road edge (155 m)
# ---------------------------------------------------------------------------

def test_stroller_clear_uses_road_edge(sample_client):
    body = _route(sample_client, "stroller", "clear")
    assert body["reachable"] is True
    # The road edge E2 (12 deg slope) is the only usable first hop: E1 is
    # stairs, so the route is N28_ENT -> PARK_N28 -> N28A_ENT via E2 + E3.
    assert body["node_ids"] == ["N28_ENT", "PARK_N28", "N28A_ENT"]
    assert body["edge_ids"] == ["E2", "E3"]
    assert body["distance_m"] == 155.0


# ---------------------------------------------------------------------------
# Shape contract
# ---------------------------------------------------------------------------

def test_reachable_response_shape(sample_client):
    body = _route(sample_client, "pedestrian", "clear")
    assert body["explanation"] == str(body["explanation"])
    assert isinstance(body["warnings"], list)
    assert "start" in body and "destination" in body  # endpoint adds them
    assert body["response_time_ms"] >= 0
    assert body["geometry"]["type"] == "LineString"
    assert body["geometry"]["coordinates"][0] == [103.63806438485148, 1.5639408682622038]
    assert body["leaflet_points"][0] == [1.5639408682622038, 103.63806438485148]
    assert body["baseline_comparison"]["shortest_distance_m"] == 135.0


def test_unreachable_response_shape(sample_client):
    body = _route(sample_client, "wheelchair", "clear")
    assert body["reachable"] is False
    assert body["explanation"] == str(body["explanation"])
    assert isinstance(body["warnings"], list)
    assert isinstance(body["blocking_reasons"], list)
    assert "response_time_ms" in body


# ---------------------------------------------------------------------------
# Lift backup route (Design report Section 3.4 step 5) on a hand-made graph.
# A is a level-1 entrance, B a level-2 junction: a short lift edge and a
# longer ramp detour connect them to the destination C.
# ---------------------------------------------------------------------------

_LIFT_GRAPH = {
    "meta": {"edges_are": "bidirectional", "created": "2026-12-17"},
    "nodes": [
        {"id": "A_ENT", "name": "A entrance", "type": "entrance", "building": "A",
         "level": 1, "lat": 1.5600, "lon": 103.6380, "coords": "measured"},
        {"id": "B_L2", "name": "A level 2 junction", "type": "junction", "building": "A",
         "level": 2, "lat": 1.5601, "lon": 103.6381, "coords": "approximate"},
        {"id": "A_RAMP", "name": "A ramp junction", "type": "junction", "building": "A",
         "level": 0, "lat": 1.56005, "lon": 103.6379, "coords": "approximate"},
        {"id": "C_ENT", "name": "C entrance", "type": "entrance", "building": "C",
         "level": 1, "lat": 1.5602, "lon": 103.6382, "coords": "measured"},
    ],
    "edges": [
        {"id": "L_LIFT", "from": "A_ENT", "to": "B_L2", "distance_m": 30,
         "type": "lift", "stairs": False, "steps": 0, "ramp": False,
         "slope_deg": 0.0, "width_m": 1.5, "surface": "smooth",
         "covered": True, "in_service": True, "verified": True},
        {"id": "R1", "from": "A_ENT", "to": "A_RAMP", "distance_m": 60,
         "type": "ramp", "stairs": False, "steps": 0, "ramp": True,
         "slope_deg": 6.0, "width_m": 1.8, "surface": "smooth",
         "covered": True, "in_service": True, "verified": True},
        {"id": "R2", "from": "A_RAMP", "to": "B_L2", "distance_m": 60,
         "type": "ramp", "stairs": False, "steps": 0, "ramp": True,
         "slope_deg": 6.0, "width_m": 1.8, "surface": "smooth",
         "covered": True, "in_service": True, "verified": True},
        {"id": "C_WALK", "from": "B_L2", "to": "C_ENT", "distance_m": 40,
         "type": "corridor", "stairs": False, "steps": 0, "ramp": False,
         "slope_deg": 0.0, "width_m": 2.0, "surface": "smooth",
         "covered": True, "in_service": True, "verified": True},
    ],
}


@pytest.fixture()
def lift_app(tmp_path: Path):
    import json

    graph_file = tmp_path / "lift_graph.json"
    graph_file.write_text(json.dumps(_LIFT_GRAPH), encoding="utf-8")
    db_file = tmp_path / "lift_iars.db"
    conn = connect_db(db_file)
    try:
        apply_schema(conn)
        import_sample_json(conn, graph_file)
    finally:
        conn.close()
    return create_app(
        {
            "TESTING": True,
            "SECRET_KEY": TestConfig.SECRET_KEY,
            "DATABASE_PATH": str(db_file),
            "ADMIN_USERNAME": "admin",
            "ADMIN_PASSWORD": "secret-password",
            "MAX_SNAP_DISTANCE_M": 100.0,
            "DATA_STALE_DAYS": 183,
        }
    )


@pytest.fixture()
def lift_client(lift_app):
    return lift_app.test_client()


def test_lift_route_gets_lift_free_backup(lift_client):
    """Route over the lift: primary uses the lift, alternative is lift-free."""
    body = lift_client.post(
        "/api/route",
        json={
            "start": "A_ENT",
            "destination": "C_ENT",
            "profile": "wheelchair",
            "weather": "clear",
            "query_time": "10:00",
        },
    ).get_json()
    assert body["engine"] == "cognitive_astar"
    assert body["reachable"] is True
    assert body["uses_lift"] is True
    assert body["edge_ids"] == ["L_LIFT", "C_WALK"]
    assert body["distance_m"] == 70.0
    # Lift-free backup is offered as the alternative route.
    alt = body["alternative_route"]
    assert alt is not None
    assert alt["reachable"] is True
    assert alt["uses_lift"] is False
    assert alt["edge_ids"] == ["R1", "R2", "C_WALK"]
    assert alt["distance_m"] == 160.0
    assert any("lift" in w.lower() for w in body["warnings"])


def test_pending_lift_report_promotes_backup_first(lift_client):
    """Pending unverified broken-lift report: backup becomes primary."""
    submit = lift_client.post(
        "/api/reports",
        json={
            "edge_id": "L_LIFT",
            "location_label": "A lift",
            "issue_type": "broken_lift",
            "description": "Lift stuck between floors.",
            "is_temporary": True,
        },
    )
    assert submit.status_code == 201

    body = lift_client.post(
        "/api/route",
        json={
            "start": "A_ENT",
            "destination": "C_ENT",
            "profile": "wheelchair",
            "weather": "clear",
            "query_time": "10:00",
        },
    ).get_json()
    assert body["engine"] == "cognitive_astar"
    assert body["reachable"] is True
    # Backup ramp route is now primary and lift-free.
    assert body["uses_lift"] is False
    assert body["edge_ids"] == ["R1", "R2", "C_WALK"]
    assert body["distance_m"] == 160.0
    # The lift route moved to the alternative slot.
    alt = body["alternative_route"]
    assert alt is not None
    assert alt["uses_lift"] is True
    assert alt["edge_ids"] == ["L_LIFT", "C_WALK"]
    assert any("pending" in w.lower() and "L_LIFT" in w for w in body["warnings"])


# ---------------------------------------------------------------------------
# Issue #9: direct recommend_route checks on a small line graph A - B - C.
# ---------------------------------------------------------------------------

def _node(node_id: str, index: int, building_id: str | None = None) -> dict:
    return {
        "node_id": node_id,
        "name": node_id,
        "building_id": building_id,
        "lat": 1.5600 + index * 0.0001,
        "lon": 103.6380,
    }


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


def _recommend(edges: list[dict], profile: str = "pedestrian", **kwargs) -> dict:
    nodes = kwargs.pop("nodes", None) or [_node("A", 0), _node("B", 1), _node("C", 2)]
    return recommend_route(
        nodes=nodes, edges=edges, start_node="A", end_node="C", profile=profile, **kwargs
    )


def test_disputed_edge_with_missing_data_keeps_every_warning():
    edges = [
        _edge("E1", "A", "B"),
        _edge(
            "E2", "B", "C", verification_status="disputed",
            stairs="unknown", stair_count=None, slope_deg=None,
        ),
    ]
    body = _recommend(edges)
    assert body["edge_ids"] == ["E1", "E2"]
    for text in ("disputed", "unknown stair status", "incomplete"):
        assert any(text in w and "E2" in w for w in body["warnings"]), text

    blocked = _recommend(edges, "wheelchair")
    assert blocked["reachable"] is False
    assert blocked["blocking_barriers"] == [
        {"edge_id": "E2", "rule": "DATA", "reason": "disputed_data"}
    ]


def test_steep_slope_barrier_reports_rule_r8():
    body = _recommend(
        [_edge("E1", "A", "B"), _edge("E2", "B", "C", slope_deg=9.0)], "wheelchair"
    )
    assert body["blocking_barriers"] == [
        {"edge_id": "E2", "rule": "R8", "reason": "slope_too_steep"}
    ]


@pytest.mark.parametrize(
    ("overrides", "barrier"),
    [
        ({"is_blocked": 1}, {"edge_id": "E2", "rule": "R5", "reason": "edge_blocked"}),
        (
            {"edge_type": "lift", "in_service": 0},
            {"edge_id": "E2", "rule": "R6", "reason": "facility_out_of_service"},
        ),
    ],
)
def test_closed_edge_that_cuts_off_destination_is_a_barrier(overrides, barrier):
    body = _recommend([_edge("E1", "A", "B"), _edge("E2", "B", "C", **overrides)])
    assert body["reachable"] is False
    assert body["blocking_barriers"] == [barrier]
    # The diagnostic path is never offered as a route.
    assert "edge_ids" not in body
    assert "node_ids" not in body


def test_barriers_use_normal_baseline_when_one_exists():
    # The blocked shortcut must not replace the open but too narrow baseline.
    edges = [
        _edge("SHORT", "A", "C", is_blocked=1, distance_m=25.0),
        _edge("E1", "A", "B"),
        _edge("E2", "B", "C", width_m=0.5),
    ]
    body = _recommend(edges, "wheelchair")
    assert [b["edge_id"] for b in body["blocking_barriers"]] == ["E2"]


def test_no_barriers_when_graph_is_disconnected():
    body = _recommend([_edge("E1", "A", "B")])
    assert body["reachable"] is False
    assert body["blocking_barriers"] == []


def test_default_stale_days_matches_backend_setting():
    assert DEFAULT_STALE_DAYS == 183
    at_limit = (date.today() - timedelta(days=183)).isoformat()
    past_limit = (date.today() - timedelta(days=184)).isoformat()
    assert is_stale({"observed_date": at_limit}) is False
    assert is_stale({"observed_date": past_limit}) is True
