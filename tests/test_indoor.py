"""Tests for the 2D indoor navigation prototype (Option A — L.CRS.Simple).

Covers:
1. Pre-survey empty-node catalog & static floorplan asset serving (N28 & N28A Aras 1-5).
2. Forward compatibility when adding indoor nodes, edges, CSV/JSON imports, and
   destination selection (including hiding unnamed corridor bends & outdoor GPS snapping).
3. Cross-floor routing pointing to Lift (wheelchair) vs Stairs (pedestrian) with
   explicit target floor guidance.
4. Through-building shortcut routing (outdoor -> indoor N28 Aras 1 -> outdoor).
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from app.database import repository
from app.database.connection import connect_db
from scripts.init_database import import_csv_dir


def _recent_date(days_ago: int = 5) -> str:
    return (date.today() - timedelta(days=days_ago)).strftime("%Y-%m-%d")


def test_indoor_catalog_anchors_shared_entrances_before_survey(client):
    """Before field survey, Aras 1 anchors the shared outdoor entrance node while Aras 2-5 stay empty."""
    res = client.get("/api/indoor/buildings")
    assert res.status_code == 200
    payload = res.get_json()
    buildings = {b["building_id"]: b for b in payload["buildings"]}
    assert set(buildings.keys()) == {"N28", "N28A"}

    expected_entrances = {
        "N28": ("N28_ENT", (1344, 756), (1015.0, 355.0)),
        "N28A": ("N28A_ENT", (1152, 864), (673.0, 150.0)),
    }
    locs_by_id = {
        loc["node_id"]: loc for loc in client.get("/api/locations").get_json()["locations"]
    }

    for b_id, (ent_id, expected_size, expected_xy) in expected_entrances.items():
        bldg = buildings[b_id]
        assert bldg["survey_pending"] is True
        assert bldg["interior_node_count"] == 0
        assert bldg["indoor_node_count"] == 1
        assert bldg["entrance_node_id"] == ent_id
        assert (bldg["image_width"], bldg["image_height"]) == expected_size
        assert len(bldg["geofence"]) >= 10
        assert [f["level"] for f in bldg["floors"]] == [1, 2, 3, 4, 5]

        # Same node_id exists in /api/locations (stays on outdoor map: is_indoor == False)
        assert ent_id in locs_by_id
        assert locs_by_id[ent_id]["is_indoor"] is False
        assert (locs_by_id[ent_id]["indoor_x"], locs_by_id[ent_id]["indoor_y"]) == expected_xy

        for floor in bldg["floors"]:
            if floor["level"] == 1:
                assert len(floor["nodes"]) == 1
                ent_pin = floor["nodes"][0]
                assert ent_pin["node_id"] == ent_id
                assert ent_pin["role"] == "entrance"
                assert (ent_pin["indoor_x"], ent_pin["indoor_y"]) == expected_xy
                assert ent_pin["position"] == locs_by_id[ent_id]["position"]
            else:
                assert floor["nodes"] == []
            assert floor["edges"] == []
            img_res = client.get(floor["image_url"])
            assert img_res.status_code == 200
            assert img_res.mimetype == "image/png"
            img_res.close()

    # Index template renders indoor viewer shell & stylesheet cleanly
    page = client.get("/")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert 'id="indoor-view"' in html
    assert 'id="indoor-floors-list"' in html
    assert "css/indoor.css" in html


def test_future_indoor_nodes_edges_destination_selection_and_cross_floor_routing(app, client):
    """Adding surveyed indoor nodes/edges enables destination selection and lift/stair floor routing."""
    recent = _recent_date()
    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        # Add surveyed indoor nodes for N28 Aras 1 and Aras 3 using N28's reference lat/lon
        n28_lat, n28_lon = 1.563941, 103.638064
        indoor_nodes = [
            {
                "node_id": "N28_L1_FOYER",
                "name": "N28 Level 1 Foyer",
                "node_type": "level",
                "building_id": "N28",
                "level": 1,
                "lat": n28_lat,
                "lon": n28_lon,
                "indoor_x": 540.0,
                "indoor_y": 430.0,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
            {
                "node_id": "N28_L1_LIFT",
                "name": "N28 Main Lift (Aras 1)",
                "node_type": "level",
                "building_id": "N28",
                "level": 1,
                "lat": n28_lat,
                "lon": n28_lon,
                "indoor_x": 970.0,
                "indoor_y": 295.0,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
            {
                "node_id": "N28_L3_LIFT",
                "name": "N28 Main Lift (Aras 3)",
                "node_type": "level",
                "building_id": "N28",
                "level": 3,
                "lat": n28_lat,
                "lon": n28_lon,
                "indoor_x": 970.0,
                "indoor_y": 295.0,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
            {
                "node_id": "N28_L1_STAIRS",
                "name": "N28 Central Stairs (Aras 1)",
                "node_type": "level",
                "building_id": "N28",
                "level": 1,
                "lat": n28_lat,
                "lon": n28_lon,
                "indoor_x": 650.0,
                "indoor_y": 330.0,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
            {
                "node_id": "N28_L3_STAIRS",
                "name": "N28 Central Stairs (Aras 3)",
                "node_type": "level",
                "building_id": "N28",
                "level": 3,
                "lat": n28_lat,
                "lon": n28_lon,
                "indoor_x": 650.0,
                "indoor_y": 330.0,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
            {
                # Raw unnamed corridor turn: should be used in routing, hidden from destination list
                "node_id": "N28_L3_CORR_01",
                "name": "N28_L3_CORR_01",
                "node_type": "junction",
                "building_id": "N28",
                "level": 3,
                "lat": n28_lat,
                "lon": n28_lon,
                "indoor_x": 810.0,
                "indoor_y": 340.0,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
            {
                "node_id": "N28_L3_AI_LAB",
                "name": "AI Research Lab (N28-301)",
                "node_type": "level",
                "building_id": "N28",
                "level": 3,
                "lat": n28_lat,
                "lon": n28_lon,
                "indoor_x": 380.0,
                "indoor_y": 210.0,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
        ]
        for node in indoor_nodes:
            repository.upsert_node(conn, node)

        def add_bi_edge(eid: str, u: str, v: str, etype: str, dist: float, **extra):
            base = {
                "edge_id": eid,
                "from_node": u,
                "to_node": v,
                "edge_type": etype,
                "distance_m": dist,
                "stairs": "yes" if etype == "stairs" else "no",
                "stair_count": 28 if etype == "stairs" else 0,
                "ramp": "no",
                "slope_deg": 0.0,
                "width_m": 1.8,
                "surface": "tiles",
                "surface_score": 2.0,
                "kerb": "none",
                "covered": "yes",
                "slippery_when_wet": "no",
                "open_hours": "07:00-22:00" if etype == "lift" else None,
                "in_service": True,
                "is_blocked": False,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
                **extra,
            }
            repository.upsert_edge(conn, base)
            rev = dict(base, edge_id=f"{eid}_REV", from_node=v, to_node=u)
            repository.upsert_edge(conn, rev)

        # Connect indoor lift & stairs on Aras 1 DIRECTLY to the shared building entrance `N28_ENT`!
        add_bi_edge("E_N28_ENT_TO_LIFT", "N28_ENT", "N28_L1_LIFT", "corridor", 30.0)
        add_bi_edge("E_N28_ENT_TO_STAIRS", "N28_ENT", "N28_L1_STAIRS", "corridor", 10.0)
        # Vertical connectors L1 <-> L3
        add_bi_edge("E_N28_LIFT_1_3", "N28_L1_LIFT", "N28_L3_LIFT", "lift", 12.0)
        add_bi_edge("E_N28_STAIRS_1_3", "N28_L1_STAIRS", "N28_L3_STAIRS", "stairs", 14.0)
        # L3 connectors to AI Lab
        add_bi_edge("E_N28_L3_LIFT_CORR", "N28_L3_LIFT", "N28_L3_CORR_01", "corridor", 16.0)
        add_bi_edge("E_N28_L3_CORR_LAB", "N28_L3_CORR_01", "N28_L3_AI_LAB", "corridor", 24.0)
        add_bi_edge("E_N28_L3_STAIRS_LAB", "N28_L3_STAIRS", "N28_L3_AI_LAB", "corridor", 18.0)
        conn.commit()
    finally:
        conn.close()

    # 1. Selectable locations include named indoor destinations with 2D coordinates,
    #    while hiding raw unnamed corridor bends (`N28_L3_CORR_01`).
    locs = client.get("/api/locations").get_json()["locations"]
    by_id = {loc["node_id"]: loc for loc in locs}
    assert "N28_L3_AI_LAB" in by_id
    assert by_id["N28_L3_AI_LAB"]["is_indoor"] is True
    assert by_id["N28_L3_AI_LAB"]["level"] == 3
    assert by_id["N28_L3_AI_LAB"]["indoor_x"] == 380.0
    assert "N28_L3_CORR_01" not in by_id

    # 2. Outdoor GPS near N28 snaps to outdoor entrance N28_ENT, not 3rd-floor indoor room
    nearest = client.post(
        "/api/locations/nearest",
        json={"lat": 1.563941, "lon": 103.638064},
    ).get_json()
    assert nearest["nearest_node"]["node_id"] == "N28_ENT"

    # 3. Indoor catalog now populates N28 floors, roles (lift/stairs/room) and deduplicated 2D edges
    catalog = client.get("/api/indoor/buildings").get_json()
    n28_cat = next(b for b in catalog["buildings"] if b["building_id"] == "N28")
    assert n28_cat["survey_pending"] is False
    aras1 = next(f for f in n28_cat["floors"] if f["level"] == 1)
    aras3 = next(f for f in n28_cat["floors"] if f["level"] == 3)
    roles_l1 = {n["node_id"]: n["role"] for n in aras1["nodes"]}
    assert roles_l1["N28_L1_LIFT"] == "lift"
    assert roles_l1["N28_L1_STAIRS"] == "stairs"
    lift_meta = next(n for n in aras1["nodes"] if n["node_id"] == "N28_L1_LIFT")
    assert lift_meta["connects_to_levels"] == [3]
    assert len(aras3["edges"]) == 3  # deduplicated bidirectional pairs

    # 4. Wheelchair route from outdoor N28A to N28 Aras 3 AI Lab uses Lift and reports floor change
    wc_route = client.post(
        "/api/route",
        json={
            "start": "N28A",
            "destination": "N28_L3_AI_LAB",
            "profile": "wheelchair",
            "rain": False,
            "query_time": "10:00",
        },
    ).get_json()
    assert wc_route["reachable"] is True
    assert wc_route["uses_lift"] is True
    indoor_wc = wc_route["indoor"]
    assert indoor_wc["has_indoor"] is True
    assert indoor_wc["involved_buildings"] == ["N28"]
    assert len(indoor_wc["floor_transitions"]) == 1
    tr_wc = indoor_wc["floor_transitions"][0]
    assert tr_wc["via"] == "lift"
    assert tr_wc["from_level"] == 1 and tr_wc["to_level"] == 3
    assert "Aras 3" in tr_wc["instruction"]
    assert "lift" in tr_wc["instruction"].lower()

    # Segments split cleanly with N28_ENT shared as the end of Outdoor and start of N28 Aras 1!
    assert [(s["mode"], s["building_id"], s["level"]) for s in indoor_wc["segments"]] == [
        ("outdoor", None, 0),
        ("indoor", "N28", 1),
        ("indoor", "N28", 3),
    ]
    assert indoor_wc["segments"][0]["node_ids"][-1] == "N28_ENT"
    assert indoor_wc["segments"][1]["node_ids"] == ["N28_ENT", "N28_L1_LIFT"]
    assert indoor_wc["segments"][1]["indoor_points"][0] == [1015.0, 355.0]
    assert len(indoor_wc["segments"][2]["indoor_points"]) == 3  # Lift -> Corr -> AI Lab

    # 5. Pedestrian route from shared N28_ENT to N28_L3_AI_LAB chooses shorter Stairs and reports floor
    ped_route = client.post(
        "/api/route",
        json={
            "start": "N28_ENT",
            "destination": "N28_L3_AI_LAB",
            "profile": "pedestrian",
            "rain": False,
            "query_time": "10:00",
        },
    ).get_json()
    assert ped_route["reachable"] is True
    tr_ped = ped_route["indoor"]["floor_transitions"][0]
    assert tr_ped["via"] == "stairs"
    assert tr_ped["from_level"] == 1 and tr_ped["to_level"] == 3
    assert "stairs" in tr_ped["instruction"].lower()
    assert "Aras 3" in tr_ped["instruction"]


def test_through_building_shortcut_emits_enter_and_exit_transitions(app, client):
    """When cutting from an outdoor node through N28 Aras 1 to another outdoor destination, emits enter & exit."""
    recent = _recent_date()
    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        n28_lat, n28_lon = 1.563941, 103.638064
        for node in [
            {
                "node_id": "N28_NORTH_OUT",
                "name": "N28 North Exit Corridor",
                "node_type": "level",
                "building_id": "N28",
                "level": 1,
                "lat": n28_lat,
                "lon": n28_lon,
                "indoor_x": 520.0,
                "indoor_y": 350.0,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
            {
                "node_id": "OUT_PLAZA",
                "name": "North Computing Plaza",
                "node_type": "junction",
                "building_id": None,
                "level": 0,
                "lat": 1.564100,
                "lon": 103.638064,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
        ]:
            repository.upsert_node(conn, node)

        for eid, u, v, dist, covered in [
            ("E_IN_CORR", "N28_ENT", "N28_NORTH_OUT", 24.0, "yes"),
            ("E_OUT_1", "N28_NORTH_OUT", "OUT_PLAZA", 20.0, "no"),
            ("E_LONG_DETOUR", "N28_ENT", "OUT_PLAZA", 140.0, "no"),
        ]:
            edge = {
                "edge_id": eid,
                "from_node": u,
                "to_node": v,
                "edge_type": "corridor" if "IN" in eid else "walkway",
                "distance_m": dist,
                "stairs": "no",
                "stair_count": 0,
                "ramp": "no",
                "slope_deg": 0.0,
                "width_m": 2.2,
                "surface": "smooth_paved",
                "surface_score": 1.0,
                "kerb": "none",
                "covered": covered,
                "slippery_when_wet": "no",
                "in_service": True,
                "is_blocked": False,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            }
            repository.upsert_edge(conn, edge)
        conn.commit()
    finally:
        conn.close()

    res = client.post(
        "/api/route",
        json={
            "start": "J_RAMP",
            "destination": "OUT_PLAZA",
            "profile": "wheelchair",
            "rain": True,
            "query_time": "11:00",
        },
    ).get_json()
    assert res["reachable"] is True
    assert res["node_ids"] == ["J_RAMP", "N28_ENT", "N28_NORTH_OUT", "OUT_PLAZA"]
    b_trans = res["indoor"]["building_transitions"]
    assert [t["type"] for t in b_trans] == ["enter_building", "exit_building"]
    assert b_trans[0]["via_node_id"] == "N28_ENT"
    assert b_trans[0]["building_id"] == "N28"
    assert b_trans[1]["building_id"] == "N28"


def test_multi_floor_multi_entrance_support_including_n28_aras3(app, client):
    """Verify multiple entrances across different floors (e.g. N28 Aras 3 hillside entrances & bridge)."""
    recent = _recent_date()
    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        # Add two hillside Aras 3 entrances to N28 + an Aras 3 destination room
        for node in [
            {
                "node_id": "N28_L3_EAST_ENT",
                "name": "N28 Aras 3 East Entrance",
                "node_type": "entrance",
                "building_id": "N28",
                "level": 3,
                "lat": 1.563990,
                "lon": 103.638420,
                "indoor_x": 690.0,
                "indoor_y": 508.0,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
            {
                "node_id": "N28_L3_NORTH_ENT",
                "name": "N28 Aras 3 North Foyer Entrance",
                "node_type": "entrance",
                "building_id": "N28",
                "level": 3,
                "lat": 1.564220,
                "lon": 103.638310,
                "indoor_x": 685.0,
                "indoor_y": 262.0,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
            {
                "node_id": "N28_L3_ROOM",
                "name": "N28-310 Lecture Room",
                "node_type": "level",
                "building_id": "N28",
                "level": 3,
                "lat": 1.563990,
                "lon": 103.638420,
                "indoor_x": 820.0,
                "indoor_y": 335.0,
                "source": "field_survey",
                "observed_date": recent,
                "verification_status": "verified",
            },
        ]:
            repository.upsert_node(conn, node)

        for eid, u, v, etype, dist in [
            ("E_UPPER_ROAD", "J_RAMP", "N28_L3_EAST_ENT", "walkway", 65.0),
            ("E_L3_CORR", "N28_L3_EAST_ENT", "N28_L3_ROOM", "corridor", 25.0),
        ]:
            repository.upsert_edge(
                conn,
                {
                    "edge_id": eid,
                    "from_node": u,
                    "to_node": v,
                    "edge_type": etype,
                    "distance_m": dist,
                    "stairs": "no",
                    "stair_count": 0,
                    "ramp": "no",
                    "slope_deg": 1.0,
                    "width_m": 2.0,
                    "surface": "smooth_paved",
                    "surface_score": 1.0,
                    "kerb": "none",
                    "covered": "yes",
                    "slippery_when_wet": "no",
                    "in_service": True,
                    "is_blocked": False,
                    "source": "field_survey",
                    "observed_date": recent,
                    "verification_status": "verified",
                },
            )
        conn.commit()
    finally:
        conn.close()

    # Both Aras 3 entrances stay on outdoor map (`is_indoor == False`) AND appear on N28 Aras 3 floorplan!
    locs = {l["node_id"]: l for l in client.get("/api/locations").get_json()["locations"]}
    assert locs["N28_L3_EAST_ENT"]["is_indoor"] is False
    assert locs["N28_L3_NORTH_ENT"]["is_indoor"] is False
    assert locs["N28_L3_ROOM"]["is_indoor"] is True

    cat = client.get("/api/indoor/buildings").get_json()
    n28 = next(b for b in cat["buildings"] if b["building_id"] == "N28")
    assert {"N28_ENT", "N28_L3_EAST_ENT", "N28_L3_NORTH_ENT"}.issubset(
        set(n28["entrance_node_ids"])
    )
    aras3 = next(f for f in n28["floors"] if f["level"] == 3)
    aras3_roles = {n["node_id"]: n["role"] for n in aras3["nodes"]}
    assert aras3_roles["N28_L3_EAST_ENT"] == "entrance"
    assert aras3_roles["N28_L3_NORTH_ENT"] == "entrance"
    assert aras3_roles["N28_L3_ROOM"] == "room"

    # Route from outdoor J_RAMP enters N28 directly on Aras 3 without needing Aras 1!
    route = client.post(
        "/api/route",
        json={
            "start": "J_RAMP",
            "destination": "N28_L3_ROOM",
            "profile": "wheelchair",
            "query_time": "10:00",
        },
    ).get_json()
    assert route["reachable"] is True
    assert [(s["mode"], s["building_id"], s["level"]) for s in route["indoor"]["segments"]] == [
        ("outdoor", None, 0),
        ("indoor", "N28", 3),
    ]
    assert route["indoor"]["building_transitions"][0]["level"] == 3
    assert route["indoor"]["building_transitions"][0]["via_node_id"] == "N28_L3_EAST_ENT"


def test_csv_importer_supports_indoor_xy_and_default_building_latlon(tmp_path: Path):
    """Future field survey CSVs can specify indoor_x/indoor_y without manually repeating lat/lon."""
    (tmp_path / "buildings.csv").write_text(
        "building_id,name,lift_available,source,verification_status\n"
        "N28A,Block N28A,yes,field_survey,verified\n",
        encoding="utf-8",
    )
    (tmp_path / "nodes.csv").write_text(
        "node_id,name,node_type,building_id,level,lat,lon,indoor_x,indoor_y,verification_status\n"
        "N28A_L1_LIFT,N28A Lift L1,level,N28A,1,,,410,235,verified\n"
        "N28A_L4_LAB,N28A Cyber Lab,level,N28A,4,,,780,310,verified\n",
        encoding="utf-8",
    )
    (tmp_path / "edges.csv").write_text(
        "edge_id,from_node,to_node,edge_type,distance_m,stairs,verification_status\n"
        "E_LIFT_A,N28A_L1_LIFT,N28A_L4_LAB,lift,18.0,no,verified\n",
        encoding="utf-8",
    )

    db_file = tmp_path / "indoor_csv.db"
    conn = connect_db(db_file)
    try:
        from app.database.connection import apply_schema

        apply_schema(conn)
        counts = import_csv_dir(conn, tmp_path)
        assert counts == {"buildings": 1, "nodes": 2, "edges": 2}
        lab = repository.get_node(conn, "N28A_L4_LAB")
        assert lab is not None
        assert (lab["indoor_x"], lab["indoor_y"]) == (780.0, 310.0)
        assert abs(lab["lat"] - 1.564727) < 1e-5
    finally:
        conn.close()


def test_n28a_surveyed_poi_directory_api_and_main_viewer_shell(client):
    """GET /api/indoor/poi/N28A serves all 154 verified surveyed room POIs for interactive hover viewing."""
    res = client.get("/api/indoor/poi/N28A")
    assert res.status_code == 200
    payload = res.get_json()
    assert payload["building_id"] == "N28A"
    assert payload["interactive_only"] is True
    assert payload["summary"]["total_nodes"] == 154
    assert payload["summary"]["verified_nodes"] == 154
    assert payload["summary"]["per_floor"] == {
        "Aras 1": 25,
        "Aras 2": 49,
        "Aras 3": 22,
        "Aras 4": 27,
        "Aras 5": 31,
    }

    nodes = payload["nodes"]
    assert len(nodes) == 154
    for n in nodes:
        assert n["name"].strip() != ""
        assert n["name"] == n["name"].strip()
        assert 1 <= int(n["level"]) <= 5
        assert 0 <= float(n["indoor_x"]) <= 1152
        assert 0 <= float(n["indoor_y"]) <= 864

    by_code = {n["room_code"]: n for n in nodes if n.get("room_code")}
    assert by_code["02-34-01"]["name"] == "Makmal Pengajaran 2"
    assert by_code["01-06-01"]["name"] == "Dewan Seminar Kejora"
    assert by_code["03-27-01"]["name"] == "Pejabat Dekan"
    assert by_code["04-12-01"]["name"] == "UTM-CSM Cyber Security Lab"
    assert by_code["05-01-01"]["name"] == "AFCLAB"
    assert by_code["05-10-01"]["level"] == 5

    # N28 returns empty directory gracefully; unknown building returns 404
    n28_res = client.get("/api/indoor/poi/N28")
    assert n28_res.status_code == 200
    assert n28_res.get_json()["nodes"] == []

    bad_res = client.get("/api/indoor/poi/UNKNOWN")
    assert bad_res.status_code == 404

    # Main index page includes the interactive hover card, search input, and room key legend
    index_html = client.get("/").get_data(as_text=True)
    assert 'id="indoor-hover-card"' in index_html
    assert 'id="indoor-search-input"' in index_html
    assert 'id="indoor-poi-legend"' in index_html

    # Temporary data-collection survey tools are excluded from the production app
    for removed_route in ("/survey", "/osm-survey", "/indoor-survey", "/n28a-survey"):
        assert client.get(removed_route).status_code == 404


def test_indoor_anchors_match_poi_directory_and_css_stays_scoped(client):
    """Ensure N28A anchors match surveyed POI coords and indoor.css does not pollute outdoor labels or non-map pages."""
    from pathlib import Path

    cat = client.get("/api/indoor/buildings").get_json()
    n28a_cat = next(b for b in cat["buildings"] if b["building_id"] == "N28A")
    aras1_nodes = {
        n["node_id"]: (n["indoor_x"], n["indoor_y"])
        for n in next(f for f in n28a_cat["floors"] if f["level"] == 1)["nodes"]
    }
    poi_nodes = {
        n["node_id"]: (float(n["indoor_x"]), float(n["indoor_y"]))
        for n in client.get("/api/indoor/poi/N28A").get_json()["nodes"]
    }
    assert aras1_nodes["N28A_ENT"] == poi_nodes["N28A_ENT"] == (673.0, 150.0)
    assert poi_nodes["N28A_L2"] == (1003.0, 247.0)

    # indoor.css is loaded on '/' but NOT on '/report' or '/admin/login'
    assert "css/indoor.css" in client.get("/").get_data(as_text=True)
    assert "css/indoor.css" not in client.get("/report").get_data(as_text=True)
    assert "css/indoor.css" not in client.get("/admin/login").get_data(as_text=True)

    # indoor.css must not globally hide outdoor `.place-marker-content span`
    css_path = Path(__file__).resolve().parent.parent / "app" / "static" / "css" / "indoor.css"
    css_text = css_path.read_text(encoding="utf-8")
    assert ".place-marker-content span" not in css_text


