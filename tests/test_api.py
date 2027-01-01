"""Integration tests for location, pathway, profile and routing API endpoints."""

from __future__ import annotations

from datetime import date, timedelta

from app.database import repository
from app.database.connection import connect_db


def _recent_date(days_ago: int = 10) -> str:
    return (date.today() - timedelta(days=days_ago)).strftime("%Y-%m-%d")


def test_health_endpoint(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.get_json() == {"status": "ok"}


def test_locations_and_facilities(client):
    res = client.get("/api/locations")
    assert res.status_code == 200
    data = res.get_json()
    assert len(data["locations"]) == 4

    n28a = next(loc for loc in data["locations"] if loc["node_id"] == "N28A_ENT")
    assert n28a["position"] == [1.564727, 103.637297]
    assert n28a["coordinates"] == [103.637297, 1.564727]
    assert n28a["facilities"]["lift_available"] == "yes"
    assert n28a["facilities"]["lift_open"] == "07:00"
    assert n28a["facilities"]["step_free_entrance_ids"] == "N28A_ENT"
    assert n28a["facilities"]["accessible_toilet"] == "yes"


def test_pathways_geojson_coordinate_order_and_attributes(client):
    res = client.get("/api/pathways")
    assert res.status_code == 200
    fc = res.get_json()
    assert fc["type"] == "FeatureCollection"
    assert len(fc["features"]) == 4

    stairs_edge = next(f for f in fc["features"] if f["id"] == "E_STAIRS")
    # RFC 7946 GeoJSON uses [longitude, latitude]
    assert stairs_edge["geometry"]["type"] == "LineString"
    assert stairs_edge["geometry"]["coordinates"][0] == [103.637297, 1.564727]
    assert stairs_edge["properties"]["stairs"] == "yes"
    assert stairs_edge["properties"]["edge_type"] == "stairs"
    assert stairs_edge["properties"]["kerb"] == "none"
    assert stairs_edge["properties"]["slippery_when_wet"] == "no"
    assert stairs_edge["properties"]["surface_score"] == 1.0


def test_profiles_endpoint(client):
    res = client.get("/api/profiles")
    assert res.status_code == 200
    ids = [p["id"] for p in res.get_json()["profiles"]]
    assert ids == ["wheelchair", "crutch", "stroller", "pedestrian"]


def test_nearest_node_within_and_outside_zone(client):
    # Close to N28A_ENT
    inside = client.post(
        "/api/locations/nearest",
        json={"lat": 1.564720, "lon": 103.637300},
    )
    assert inside.status_code == 200
    body = inside.get_json()
    assert body["within_zone"] is True
    assert body["nearest_node"]["node_id"] == "N28A_ENT"
    assert body["distance_m"] < 20.0

    # Far away (outside UTM Faculty of Computing)
    outside = client.post(
        "/api/locations/nearest",
        json={"lat": 1.550000, "lon": 103.620000},
    )
    assert outside.status_code == 200
    out_body = outside.get_json()
    assert out_body["within_zone"] is False
    assert "manually" in out_body["warning"].lower()


def test_wheelchair_route_avoids_stairs_and_warns_unverified(client):
    res = client.post(
        "/api/route",
        json={
            "start": "N28A",
            "destination": "N28",
            "profile": "wheelchair",
            "rain": False,
            "time": "10:00",
        },
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body["reachable"] is True
    assert body["step_free"] is True
    assert body["rain"] is False
    assert "E_STAIRS" not in body["edge_ids"]
    assert body["edge_ids"] == ["E_RAMP_1", "E_RAMP_2"]
    assert body["distance_m"] == 150.0
    assert body["expanded_nodes"] >= 1
    assert body["baseline_comparison"]["shortest_distance_m"] == 125.0
    assert body["baseline_comparison"]["extra_distance_m"] == 25.0
    assert body["baseline_comparison"]["barriers_avoided"] == 1
    assert body["baseline_comparison"]["baseline_expanded_nodes"] >= 1
    assert any("E_RAMP_2" in w for w in body["warnings"])
    assert "25 m longer" in body["explanation"]
    assert body["response_time_ms"] < 2000.0


def test_pedestrian_clear_takes_shortest_path(client):
    res = client.post(
        "/api/route",
        json={
            "start": "N28A",
            "destination": "N28",
            "profile": "pedestrian",
            "weather": "clear",
            "query_time": "10:00",
        },
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body["reachable"] is True
    assert body["edge_ids"] == ["E_STAIRS"]
    assert body["distance_m"] == 125.0


def test_same_start_and_destination_returns_immediately(client):
    """Design Section 3.4 Step 2: identical start and destination return straight away."""
    res = client.post(
        "/api/route",
        json={"start": "N28A", "destination": "N28A", "profile": "wheelchair"},
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body["reachable"] is True
    assert body["distance_m"] == 0.0
    assert body["edge_ids"] == []
    assert body["node_ids"] == ["N28A_ENT"]
    assert body["geometry"]["type"] == "Point"
    assert body["geometry"]["coordinates"] == [103.637297, 1.564727]


def test_wheelchair_unreachable_returns_barriers_and_nearest_reachable_node(client):
    """Design Sections 3.2 & 3.4 Step 6: list shortest-path barriers & nearest reachable node."""
    res = client.post(
        "/api/route",
        json={
            "start": "N28A",
            "destination": "N28",
            "profile": "wheelchair",
            "weather": "clear",
            "query_time": "23:30",
        },
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body["reachable"] is False
    # Shortest path (E_STAIRS) is blocked by R1 for wheelchair
    assert any(
        b["edge_id"] == "E_STAIRS" and b["rule"] == "R1"
        for b in body["blocking_barriers"]
    )
    assert body["nearest_reachable_node"]["node_id"] == "N28A_ENT"
    assert body["nearest_reachable_node"]["distance_to_destination_m"] > 0


def test_rules_r2_r4_uncut_kerb_and_r7_ada_width(app, client):
    """Verify R2/R4 (uncut kerb) and R7 (wheelchair width < 0.815 m)."""
    recent = _recent_date(5)
    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        # Add a direct kerb-blocked shortcut and a 0.80 m narrow edge
        repository.upsert_edge(
            conn,
            {
                "edge_id": "E_UNCUT_KERB",
                "from_node": "N28A_ENT",
                "to_node": "N28_ENT",
                "edge_type": "walkway",
                "distance_m": 124.0,
                "stairs": "no",
                "stair_count": 0,
                "ramp": "no",
                "slope_deg": 1.0,
                "width_m": 1.5,
                "surface": "smooth_paved",
                "surface_score": 1.0,
                "kerb": "uncut",
                "covered": "yes",
                "slippery_when_wet": "no",
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
        )
        repository.upsert_edge(
            conn,
            {
                "edge_id": "E_NARROW_080",
                "from_node": "N28A_ENT",
                "to_node": "N28_ENT",
                "edge_type": "walkway",
                "distance_m": 126.0,
                "stairs": "no",
                "stair_count": 0,
                "ramp": "no",
                "slope_deg": 1.0,
                "width_m": 0.80,
                "surface": "smooth_paved",
                "surface_score": 1.0,
                "kerb": "none",
                "covered": "yes",
                "slippery_when_wet": "no",
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
        )
        conn.commit()
    finally:
        conn.close()

    # Wheelchair must exclude E_STAIRS (R1), E_UNCUT_KERB (R2), and E_NARROW_080 (R7)
    wc = client.post(
        "/api/route",
        json={
            "start": "N28A",
            "destination": "N28",
            "profile": "wheelchair",
            "rain": False,
            "query_time": "10:00",
        },
    ).get_json()
    assert wc["reachable"] is True
    assert wc["edge_ids"] == ["E_RAMP_1", "E_RAMP_2"]

    # Stroller excludes E_STAIRS (R3) and E_UNCUT_KERB (R4), but allows 0.80 m (>= 0.7 m)
    stroller = client.post(
        "/api/route",
        json={
            "start": "N28A",
            "destination": "N28",
            "profile": "stroller",
            "rain": False,
            "query_time": "10:00",
        },
    ).get_json()
    assert stroller["reachable"] is True
    assert stroller["edge_ids"] == ["E_NARROW_080"]


def test_building_frame_uses_first_entrance_node(app, client):
    """Design Section 3.1: building ID resolves to the first listed entrance."""
    recent = _recent_date(5)
    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        repository.upsert_node(
            conn,
            {
                "node_id": "N28_AAA_SIDE",
                "name": "N28 Side Door",
                "node_type": "entrance",
                "building_id": "N28",
                "level": 1,
                "lat": 1.563950,
                "lon": 103.638070,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
        )
        # Building frame explicitly lists N28_ENT first, ahead of alphabetically earlier N28_AAA_SIDE
        b = repository.get_building(conn, "N28")
        assert b is not None
        b["entrance_node_ids"] = "N28_ENT;N28_AAA_SIDE"
        repository.upsert_building(conn, b)
        conn.commit()
    finally:
        conn.close()

    res = client.post(
        "/api/route",
        json={"start": "N28", "destination": "N28", "profile": "wheelchair"},
    ).get_json()
    assert res["node_ids"] == ["N28_ENT"]


def test_stale_threshold_183_days_and_unknown_data_warning(app, client):
    """Design Section 3.1: >183 days triggers stale warning; unknown attributes warn, never silently trusted."""
    stale_date = (date.today() - timedelta(days=190)).strftime("%Y-%m-%d")
    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        e = repository.get_edge(conn, "E_N28_DIGITAL")
        assert e is not None
        e["observed_date"] = stale_date
        e["stairs"] = "unknown"
        repository.upsert_edge(conn, e)
        conn.commit()
    finally:
        conn.close()

    res = client.post(
        "/api/route",
        json={
            "start": "N28",
            "destination": "UTM_DIGITAL",
            "profile": "wheelchair",
            "rain": False,
            "query_time": "10:00",
        },
    ).get_json()
    assert res["reachable"] is True
    # Unknown stairs must NOT be marked verified step-free
    assert res["step_free"] is False
    assert any("183 days" in w and "E_N28_DIGITAL" in w for w in res["warnings"])
    assert any("unverified or incomplete" in w and "E_N28_DIGITAL" in w for w in res["warnings"])


def test_lift_backup_route_and_pending_lift_report_priority(app, client):
    """Design Section 3.4 Step 5: lift route gets backup; pending lift report promotes backup first."""
    recent = _recent_date(5)
    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        # Add a direct working lift edge between N28A_ENT and N28_ENT (shorter than 150 m ramp)
        repository.upsert_edge(
            conn,
            {
                "edge_id": "E_LIFT",
                "from_node": "N28A_ENT",
                "to_node": "N28_ENT",
                "edge_type": "lift",
                "distance_m": 124.0,
                "stairs": "no",
                "stair_count": 0,
                "ramp": "no",
                "slope_deg": 0.0,
                "width_m": 1.5,
                "surface": "smooth_paved",
                "surface_score": 1.0,
                "kerb": "none",
                "covered": "yes",
                "slippery_when_wet": "no",
                "open_hours": "07:00-22:00",
                "in_service": True,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
        )
        conn.commit()
    finally:
        conn.close()

    # 1. With working lift and no pending report -> lift is primary, ramp is alternative
    before = client.post(
        "/api/route",
        json={
            "start": "N28A",
            "destination": "N28",
            "profile": "wheelchair",
            "rain": False,
            "query_time": "10:00",
        },
    ).get_json()
    assert before["reachable"] is True
    assert before["edge_ids"] == ["E_LIFT"]
    assert before["uses_lift"] is True
    assert before["alternative_route"] is not None
    assert before["alternative_route"]["edge_ids"] == ["E_RAMP_1", "E_RAMP_2"]
    assert any("lift" in w.lower() for w in before["warnings"])

    # 2. Submit a pending (unverified) broken_lift report on E_LIFT
    submit = client.post(
        "/api/reports",
        json={
            "edge_id": "E_LIFT",
            "location_label": "N28A Lift",
            "issue_type": "broken_lift",
            "description": "Lift doors are stuck and not responding.",
            "is_temporary": True,
        },
    )
    assert submit.status_code == 201

    # 3. Backup ramp route is promoted to primary; lift route becomes alternative
    after = client.post(
        "/api/route",
        json={
            "start": "N28A",
            "destination": "N28",
            "profile": "wheelchair",
            "rain": False,
            "query_time": "10:00",
        },
    ).get_json()
    assert after["reachable"] is True
    assert after["edge_ids"] == ["E_RAMP_1", "E_RAMP_2"]
    assert after["alternative_route"] is not None
    assert after["alternative_route"]["edge_ids"] == ["E_LIFT"]
    assert any("pending" in w.lower() and "E_LIFT" in w for w in after["warnings"])


def test_route_validation_errors(client):
    bad_profile = client.post(
        "/api/route",
        json={"start": "N28A", "destination": "N28", "profile": "bicycle"},
    )
    assert bad_profile.status_code == 400
    assert bad_profile.get_json()["error"] == "validation_error"

    bad_rain = client.post(
        "/api/route",
        json={"start": "N28A", "destination": "N28", "profile": "wheelchair", "rain": "yes"},
    )
    assert bad_rain.status_code == 400

    unknown_loc = client.post(
        "/api/route",
        json={"start": "UNKNOWN_BLDG", "destination": "N28", "profile": "wheelchair"},
    )
    assert unknown_loc.status_code == 404

    null_start = client.post(
        "/api/route",
        json={"start": None, "destination": "N28", "profile": "wheelchair"},
    )
    assert null_start.status_code == 400
    assert "start" in null_start.get_json()["details"]

    bool_coords = client.post(
        "/api/locations/nearest",
        json={"lat": True, "lon": 103.6373},
    )
    assert bool_coords.status_code == 400
    assert "lat" in bool_coords.get_json()["details"]


def test_locations_unique_ids_and_junction_filtering(app, client):
    """Ensure multi-entrance buildings have unique IDs and raw transit junctions filter cleanly."""
    recent = _recent_date(3)
    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        repository.upsert_node(
            conn,
            {
                "node_id": "N28A_SIDE",
                "name": "N28A Side Entrance",
                "node_type": "entrance",
                "building_id": "N28A",
                "level": 1,
                "lat": 1.564700,
                "lon": 103.637350,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
        )
        repository.upsert_node(
            conn,
            {
                "node_id": "OSM1471623412",
                "name": "OSM1471623412",
                "node_type": "junction",
                "building_id": None,
                "level": 0,
                "lat": 1.564201,
                "lon": 103.638773,
                "source": "osm",
                "observed_date": recent,
                "verification_status": "unverified",
            },
        )
        conn.commit()
    finally:
        conn.close()

    # Default: includes named J_RAMP and both N28A entrances with unique IDs, hides OSM1471623412
    default_locs = client.get("/api/locations").get_json()["locations"]
    ids = [loc["id"] for loc in default_locs]
    assert len(ids) == len(set(ids))
    assert "N28A_ENT" in ids and "N28A_SIDE" in ids
    assert "J_RAMP" in ids
    assert "OSM1471623412" not in ids

    # include_junctions=true: includes raw transit junctions
    all_locs = client.get("/api/locations?include_junctions=true").get_json()["locations"]
    assert any(loc["node_id"] == "OSM1471623412" for loc in all_locs)

    # include_junctions=false: excludes all junctions (including J_RAMP)
    no_junc = client.get("/api/locations?include_junctions=false").get_json()["locations"]
    assert all(loc["node_type"] != "junction" for loc in no_junc)

    assert client.get("/api/locations?include_junctions=invalid").status_code == 400


def test_difficult_threshold_forwarded_and_error_content_negotiation(app, client):
    """Verify DIFFICULT_SEGMENT_THRESHOLD reaches the cognitive engine and HTML 404 stays HTML."""
    app.config["DIFFICULT_SEGMENT_THRESHOLD"] = 1.0
    res = client.post(
        "/api/route",
        json={
            "start": "N28A",
            "destination": "N28",
            "profile": "wheelchair",
            "rain": False,
            "query_time": "10:00",
        },
    ).get_json()
    assert res["reachable"] is True
    assert res["difficult_segments"] == len(res["edge_ids"])

    api_404 = client.get("/api/unknown-endpoint")
    assert api_404.status_code == 404
    assert api_404.is_json

    html_404 = client.get("/unknown-page", headers={"Accept": "text/html"})
    assert html_404.status_code == 404
    assert not html_404.is_json


def test_building_frame_prefers_step_free_entrance_for_wheelchair_and_stroller(app, client):
    """Wheelchair and stroller resolve building IDs to step_free_entrance_ids over stepped main entrances."""
    recent = _recent_date(3)
    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        repository.upsert_node(
            conn,
            {
                "node_id": "N28_STAIRS_MAIN",
                "name": "N28 Stepped Front Door",
                "node_type": "entrance",
                "building_id": "N28",
                "level": 1,
                "lat": 1.563950,
                "lon": 103.638050,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
        )
        b = repository.get_building(conn, "N28")
        assert b is not None
        b["entrance_node_ids"] = "N28_STAIRS_MAIN;N28_ENT"
        b["step_free_entrance_ids"] = "N28_ENT"
        repository.upsert_building(conn, b)
        conn.commit()
    finally:
        conn.close()

    wc = client.post(
        "/api/route",
        json={"start": "N28", "destination": "N28", "profile": "wheelchair"},
    ).get_json()
    assert wc["node_ids"] == ["N28_ENT"]

    stroller = client.post(
        "/api/route",
        json={"start": "N28", "destination": "N28", "profile": "stroller"},
    ).get_json()
    assert stroller["node_ids"] == ["N28_ENT"]

    ped = client.post(
        "/api/route",
        json={"start": "N28", "destination": "N28", "profile": "pedestrian"},
    ).get_json()
    assert ped["node_ids"] == ["N28_STAIRS_MAIN"]


def test_fresh_non_testing_db_auto_seeds_sample_graph(tmp_path):
    """A fresh non-testing database automatically loads sample_graph.json so new clones work."""
    from app import create_app

    fresh_db = tmp_path / "fresh_dev.db"
    dev_app = create_app(
        {
            "TESTING": False,
            "AUTO_SEED_SAMPLE_GRAPH": True,
            "DATABASE_PATH": str(fresh_db),
            "SECRET_KEY": "dev-test-secret",
        }
    )
    locs = dev_app.test_client().get("/api/locations").get_json()["locations"]
    assert len(locs) >= 2
    assert any(loc["node_id"] == "N28_ENT" for loc in locs)


