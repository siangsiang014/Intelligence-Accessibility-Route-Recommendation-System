"""Integration tests for the cognitive route engine (Issue #4).

Loads data/sample/sample_graph.json into a temporary database via
scripts/init_database.py, then calls POST /api/route from N28_ENT to
N28A_ENT at 14:00 and checks the four scenario outcomes. If a fuzzy
result legitimately differs from an expected route, the test failure
should be read as a calibration finding, not forced to green.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app import create_app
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
# Scenario 3: wheelchair, clear -> reachable via the road (Design Table 3.2
# has NO hard slope rule: slope is handled purely by the fuzzy difficulty
# factor, so the 12-deg road edge is heavily penalised but never excluded).
# The earlier "unreachable + slope_too_steep" expectation came from the
# pre-report engine that had a hard 10-deg slope limit — removed to match
# the report. R1 (stairs), R6 (broken lift E7) and R2 still remove the
# alternatives, so the road edge is the only usable first hop.
# ---------------------------------------------------------------------------

def test_wheelchair_clear_uses_only_step_free_route(sample_client):
    body = _route(sample_client, "wheelchair", "clear")
    assert body["reachable"] is True
    # E1 (stairs, R1), E4/E5/E6-route (E6 stairs, R1), E7 (broken lift, R6)
    # are all excluded; the road edge E2 is the only usable first hop.
    assert body["node_ids"] == ["N28_ENT", "PARK_N28", "N28A_ENT"]
    assert body["edge_ids"] == ["E2", "E3"]
    assert body["step_free"] is True
    # The 12-deg road scores very hard for wheelchair (steep starts at 5 deg).
    assert body["difficult_segments"] >= 1


def test_wheelchair_unreachable_when_all_alternatives_blocked(sample_app, sample_client):
    """R1/R5/R6 still produce an unreachable verdict when nothing is left.

    Break the road edge too: then every N28_ENT -> PARK_N28 edge is gone
    (stairs + blocked) and the destination must become unreachable with
    the expected reason codes.
    """
    from app.database import repository
    from app.database.connection import connect_db

    conn = connect_db(sample_app.config["DATABASE_PATH"])
    try:
        for edge_id in ("E2", "E2_REV"):
            e = repository.get_edge(conn, edge_id)
            if e is not None:
                e["is_blocked"] = 1  # R5
                repository.upsert_edge(conn, e)
        conn.commit()
    finally:
        conn.close()

    body = _route(sample_client, "wheelchair", "clear")
    assert body["reachable"] is False
    assert "edge_blocked" in body["blocking_reasons"]
    assert "stairs_excluded" in body["blocking_reasons"]
    assert "facility_out_of_service" in body["blocking_reasons"]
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


def test_unreachable_response_shape(sample_app, sample_client):
    from app.database import repository
    from app.database.connection import connect_db

    conn = connect_db(sample_app.config["DATABASE_PATH"])
    try:
        for edge_id in ("E2", "E2_REV"):
            e = repository.get_edge(conn, edge_id)
            if e is not None:
                e["is_blocked"] = 1
                repository.upsert_edge(conn, e)
        conn.commit()
    finally:
        conn.close()

    body = _route(sample_client, "wheelchair", "clear")
    assert body["reachable"] is False
    assert body["explanation"] == str(body["explanation"])
    assert isinstance(body["warnings"], list)
    assert isinstance(body["blocking_reasons"], list)
    assert "response_time_ms" in body
