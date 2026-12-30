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
        "N28A": ("N28A_ENT", (1152, 864), (758.0, 362.0)),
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
        json={"start": "J_RAMP", "destination": "N28_L3_ROOM", "profile": "wheelchair"},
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


def test_indoor_survey_page_and_static_assets_serve_cleanly(client):
    """GET /indoor-survey serves the dedicated 2D indoor node & edge field survey tool."""
    res = client.get("/indoor-survey")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert 'id="survey-map"' in html
    assert 'id="btn-export-csv"' in html
    assert 'data-mode="add-node"' in html
    assert 'data-mode="add-edge"' in html
    assert "css/indoor_survey.css" in html
    assert "js/indoor_survey.js" in html

    for asset in ("/static/css/indoor_survey.css", "/static/js/indoor_survey.js"):
        asset_res = client.get(asset)
        assert asset_res.status_code == 200
        asset_res.close()


def test_indoor_survey_js_export_imports_and_routes_end_to_end(tmp_path: Path, app, client):
    """Verify indoor_survey.js shaft cloning, 2-anchor WGS84 projection, and CSV export import cleanly."""
    import json
    import shutil
    import subprocess

    node_bin = shutil.which("node")
    if not node_bin:
        return

    root_dir = Path(__file__).resolve().parent.parent
    js_module_url = (root_dir / "app" / "static" / "js" / "indoor_survey.js").as_uri()
    script = f"""
      import {{
        createStarterState,
        projectIndoorToWgs84,
        estimateEdgeDistanceM,
        cloneVerticalShaft,
        auditBuildingAccessibility,
        buildCsvBundle,
      }} from {json.dumps(js_module_url)};

      const state = createStarterState('2026-12-25');

      // 1. Place a lift landing on N28 Aras 1 between N28_ENT (1015,355) and N28_BRIDGE (480,352)
      const liftProj = projectIndoorToWgs84('N28', 760, 340);
      const liftL1 = {{
        node_id: 'N28_L1_LIFT_01',
        name: 'N28 Central Lift (Aras 1)',
        role: 'lift',
        node_type: 'junction',
        selectable: false,
        is_portal: false,
        building_id: 'N28',
        level: 1,
        indoor_x: 760,
        indoor_y: 340,
        lat: liftProj.lat,
        lon: liftProj.lon,
        observed_date: '2026-12-25',
        verification_status: 'verified',
        notes: 'Twin passenger lift',
      }};
      state.nodes.push(liftL1);

      // Clone vertical lift shaft across Aras 1, 2, 3
      const clonedLift = cloneVerticalShaft(state, liftL1, {{
        targetLevels: [1, 2, 3],
        edgeType: 'lift',
        widthM: '1.2',
        openHours: '07:30-22:00',
      }});

      // Place a stair landing on N28 Aras 1 and clone to Aras 3
      const stairProj = projectIndoorToWgs84('N28', 790, 360);
      const stairL1 = {{
        node_id: 'N28_L1_STAIRS_01',
        name: 'N28 Central Stairs (Aras 1)',
        role: 'stairs',
        node_type: 'junction',
        selectable: false,
        is_portal: false,
        building_id: 'N28',
        level: 1,
        indoor_x: 790,
        indoor_y: 360,
        lat: stairProj.lat,
        lon: stairProj.lon,
        observed_date: '2026-12-25',
        verification_status: 'verified',
        notes: '',
      }};
      state.nodes.push(stairL1);
      cloneVerticalShaft(state, stairL1, {{
        targetLevels: [1, 3],
        edgeType: 'stairs',
        stairCountPerFloor: '20',
        widthM: '1.5',
      }});

      // Place a selectable room on N28 Aras 3
      const labProj = projectIndoorToWgs84('N28', 610, 300);
      const labL3 = {{
        node_id: 'N28_L3_ROOM_01',
        name: 'Cognitive Computing Lab (N28-305)',
        role: 'room',
        node_type: 'level',
        selectable: true,
        is_portal: false,
        building_id: 'N28',
        level: 3,
        indoor_x: 610,
        indoor_y: 300,
        lat: labProj.lat,
        lon: labProj.lon,
        observed_date: '2026-12-25',
        verification_status: 'verified',
        notes: 'Step-free doorway',
      }};
      state.nodes.push(labL3);

      const byId = Object.fromEntries(state.nodes.map(n => [n.node_id, n]));
      const addCorr = (id, a, b, distOverride = null) => {{
        state.edges.push({{
          edge_id: id,
          from_node: a,
          to_node: b,
          edge_type: 'corridor',
          distance_m: distOverride ?? estimateEdgeDistanceM(byId[a], byId[b], 'corridor'),
          stairs: 'no',
          stair_count: '',
          ramp: 'no',
          slope_deg: '0',
          width_m: '1.8',
          surface: 'tiles',
          kerb: 'none',
          covered: 'yes',
          slippery_when_wet: 'no',
          obstacles: 'none',
          open_hours: '',
          in_service: 'yes',
          is_blocked: 'no',
          surveyor: 'S1',
          observed_date: '2026-12-25',
          verification_status: 'verified',
          notes: '',
        }});
      }};

      // Connect liftL1 to BOTH N28_ENT and N28_BRIDGE (tests multi-portal A* distance admissibility!)
      addCorr('E_SURV_ENT_LIFT', 'N28_ENT', 'N28_L1_LIFT_01');
      addCorr('E_SURV_LIFT_BRIDGE', 'N28_L1_LIFT_01', 'N28_BRIDGE');
      addCorr('E_SURV_ENT_STAIR', 'N28_ENT', 'N28_L1_STAIRS_01', 22.0);
      addCorr('E_SURV_L3_LIFT_LAB', 'N28_L3_LIFT_01', 'N28_L3_ROOM_01');
      addCorr('E_SURV_L3_STAIR_LAB', 'N28_L3_STAIRS_01', 'N28_L3_ROOM_01', 18.5);

      const audit = auditBuildingAccessibility(state, 'N28');
      const bundle = buildCsvBundle(state);
      console.log(JSON.stringify({{ clonedLift, audit, bundle }}));
    """
    proc = subprocess.run(
        [node_bin, "--input-type=module", "-e", script],
        check=True,
        capture_output=True,
        text=True,
    )
    out = json.loads(proc.stdout)
    assert out["clonedLift"] == {"createdNodes": 2, "createdEdges": 2}
    assert out["audit"]["ok"] is True
    assert out["audit"]["stepFreeCount"] == 1

    csv_dir = tmp_path / "survey_export"
    csv_dir.mkdir()
    (csv_dir / "nodes.csv").write_text(out["bundle"]["nodesCsv"], encoding="utf-8")
    (csv_dir / "edges.csv").write_text(out["bundle"]["edgesCsv"], encoding="utf-8")
    (csv_dir / "buildings.csv").write_text(out["bundle"]["buildingsCsv"], encoding="utf-8")

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        counts = import_csv_dir(conn, csv_dir)
        assert counts["nodes"] >= 9
        assert counts["edges"] >= 16
    finally:
        conn.close()

    # Room is selectable in /api/locations, while non-selectable lift/stair shaft landings stay hidden
    locs = {loc["node_id"]: loc for loc in client.get("/api/locations").get_json()["locations"]}
    assert "N28_L3_ROOM_01" in locs
    assert locs["N28_L3_ROOM_01"]["is_indoor"] is True
    assert "N28_L1_LIFT_01" not in locs
    assert "N28_L1_STAIRS_01" not in locs

    # Wheelchair route from outdoor N28_ENT to N28_L3_ROOM_01 takes the cloned Lift shaft to Aras 3
    wc = client.post(
        "/api/route",
        json={
            "start": "N28_ENT",
            "destination": "N28_L3_ROOM_01",
            "profile": "wheelchair",
            "rain": False,
            "query_time": "10:30",
        },
    ).get_json()
    assert wc["reachable"] is True
    assert wc["uses_lift"] is True
    assert wc["indoor"]["has_indoor"] is True
    assert any(tr["via"] == "lift" for tr in wc["indoor"]["floor_transitions"])

