"""Integration tests for location, pathway, profile and routing API endpoints."""

from __future__ import annotations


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


def test_pathways_geojson_coordinate_order(client):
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
            "weather": "clear",
            "query_time": "10:00",
        },
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body["reachable"] is True
    assert body["step_free"] is True
    assert "E_STAIRS" not in body["edge_ids"]
    assert body["edge_ids"] == ["E_RAMP_1", "E_RAMP_2"]
    assert body["distance_m"] == 150.0
    assert body["baseline_comparison"]["shortest_distance_m"] == 115.0
    assert body["baseline_comparison"]["barriers_avoided"] == 1
    assert any("E_RAMP_2" in w for w in body["warnings"])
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
    assert body["distance_m"] == 115.0


def test_wheelchair_unreachable_after_operating_hours(client):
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
    assert "outside_operating_hours" in body["blocking_reasons"]


def test_route_validation_errors(client):
    bad_profile = client.post(
        "/api/route",
        json={"start": "N28A", "destination": "N28", "profile": "bicycle"},
    )
    assert bad_profile.status_code == 400
    assert bad_profile.get_json()["error"] == "validation_error"

    same_loc = client.post(
        "/api/route",
        json={"start": "N28A", "destination": "N28A", "profile": "wheelchair"},
    )
    assert same_loc.status_code == 400

    unknown_loc = client.post(
        "/api/route",
        json={"start": "UNKNOWN_BLDG", "destination": "N28", "profile": "wheelchair"},
    )
    assert unknown_loc.status_code == 404
