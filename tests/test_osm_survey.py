"""End-to-end tests for the OpenStreetMap outdoor field survey website (/survey).

Covers:
1. Flask routes (`/survey`, `/osm-survey`) and static assets (`osm_survey.css`, `osm_survey.js`, `utm_osm_starter.json`).
2. Read-only APIs (`/api/osm-survey/starter`, `/api/osm-survey/db-graph`) and bbox validation on `/api/osm-survey/fetch`.
3. Pure OSM element -> editable graph conversion preserving curved intermediate waypoints, ODbL `osm_ref`,
   building footprints, and blank=`unknown` for unmapped attributes.
4. Full JS -> CSV -> SQLite `import_csv_dir` -> `/api/route` end-to-end verification (editing, splitting curved
   edges, merging OSM nodes onto entrances, renaming IDs, CSV round-trip, GeoJSON export, and wheelchair routing).
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from app.database import repository
from app.database.connection import apply_schema, connect_db
from app.services.osm_survey_service import convert_osm_elements_to_graph
from scripts.init_database import import_csv_dir


def test_osm_survey_page_and_static_assets(client):
    res = client.get("/survey")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert 'id="osm-survey-map"' in html
    assert 'data-mode="select"' in html
    assert 'data-mode="add-node"' in html
    assert 'data-mode="add-edge"' in html
    assert 'data-mode="split-edge"' in html
    assert 'id="btn-osm-export-csv"' in html
    assert 'id="btn-osm-import-csv"' in html
    assert 'id="btn-fetch-osm"' in html
    assert 'id="osm-quickstart"' in html
    assert 'data-zone="O1"' in html
    assert 'id="btn-next-unverified"' in html
    assert 'id="btn-copy-summary"' in html
    assert 'id="btn-download-portable"' in html
    assert "css/osm_survey.css" in html
    assert "js/osm_survey.js" in html

    alias = client.get("/osm-survey")
    assert alias.status_code == 302
    assert alias.headers["Location"].endswith("/survey")

    for asset in (
        "/static/css/osm_survey.css",
        "/static/js/osm_survey.js",
        "/static/data/utm_osm_starter.json",
    ):
        asset_res = client.get(asset)
        assert asset_res.status_code == 200
        asset_res.close()


def test_osm_starter_and_db_graph_endpoints(client):
    starter_res = client.get("/api/osm-survey/starter")
    assert starter_res.status_code == 200
    starter = starter_res.get_json()
    assert "OpenStreetMap" in starter["meta"]["attribution"]
    assert len(starter["nodes"]) >= 45
    assert len(starter["edges"]) >= 30
    assert len(starter["footprints"]) == 4

    node_ids = {n["node_id"] for n in starter["nodes"]}
    assert {"N28_ENT", "N28_BRIDGE", "N28A_ENT", "N28A_L2", "N24_ENT", "OSMAN_ENT", "UTM_DIGITAL_ENT"}.issubset(
        node_ids
    )
    curved_edges = [e for e in starter["edges"] if e.get("waypoints")]
    assert len(curved_edges) >= 15
    assert all(e["verification_status"] == "unverified" for e in starter["edges"])

    db_res = client.get("/api/osm-survey/db-graph")
    assert db_res.status_code == 200
    db_graph = db_res.get_json()
    assert len(db_graph["nodes"]) >= 4
    assert len(db_graph["edges"]) >= 4
    # Auto-generated _REV mirrors are collapsed when base edge exists
    assert not any(e["edge_id"].endswith("_REV") for e in db_graph["edges"])


def test_osm_fetch_bbox_validation_and_element_conversion(client, monkeypatch):
    # Reject oversized bbox (> 0.015 deg)
    too_big = client.post(
        "/api/osm-survey/fetch",
        json={"south": 1.50, "west": 103.60, "north": 1.60, "east": 103.70},
    )
    assert too_big.status_code == 400
    assert too_big.get_json()["error"] == "validation_error"

    # Reject reversed coordinates
    bad_order = client.post(
        "/api/osm-survey/fetch",
        json={"south": 1.565, "west": 103.639, "north": 1.562, "east": 103.637},
    )
    assert bad_order.status_code == 400

    # Verify raw OSM conversion preserves curved intermediate waypoints & ODbL metadata
    mock_osm_payload = {
        "elements": [
            {"type": "node", "id": 101, "lat": 1.563900, "lon": 103.638000, "tags": {"entrance": "main", "name": "Demo Gate"}},
            {"type": "node", "id": 102, "lat": 1.563950, "lon": 103.638080},
            {"type": "node", "id": 103, "lat": 1.564020, "lon": 103.638120},
            {"type": "node", "id": 104, "lat": 1.564100, "lon": 103.638200},
            {
                "type": "way",
                "id": 9001,
                "nodes": [101, 102, 103, 104],
                "tags": {
                    "highway": "footway",
                    "covered": "yes",
                    "surface": "paving_stones",
                    "width": "1.6 m",
                    "incline": "5%",
                    "kerb": "lowered",
                },
            },
            {
                "type": "way",
                "id": 9002,
                "nodes": [101, 102, 103, 101],
                "tags": {"building": "yes", "name": "Test Block"},
            },
        ]
    }
    converted = convert_osm_elements_to_graph(mock_osm_payload, observed_date="2026-12-28")
    assert len(converted["nodes"]) == 2  # endpoints 101 & 104 (102 & 103 become waypoints!)
    assert len(converted["edges"]) == 1
    edge = converted["edges"][0]
    assert edge["osm_ref"] == "way/9001"
    assert edge["source"] == "osm"
    assert edge["verification_status"] == "unverified"
    assert edge["covered"] == "yes"
    assert edge["surface"] == "tiles"
    assert edge["width_m"] == "1.6"
    assert edge["kerb"] == "cut"
    assert abs(float(edge["slope_deg"]) - 2.9) <= 0.1
    assert edge["stairs"] == ""  # unmapped -> blank = unknown
    assert edge["waypoints"] == [[1.56395, 103.63808], [1.56402, 103.63812]]
    assert len(converted["footprints"]) == 1
    assert converted["footprints"][0]["name"] == "Test Block"

    # Mock fetch_live_osm_graph to verify POST /api/osm-survey/fetch endpoint wiring
    import app.api.osm_survey as osm_api

    monkeypatch.setattr(
        osm_api,
        "fetch_live_osm_graph",
        lambda s, w, n, e, include_roads=True: {**converted, "bbox_swne": [s, w, n, e]},
    )
    ok_res = client.post(
        "/api/osm-survey/fetch",
        json={"south": 1.5635, "west": 103.6375, "north": 1.5645, "east": 103.6385},
    )
    assert ok_res.status_code == 200
    assert len(ok_res.get_json()["edges"]) == 1


def test_osm_survey_js_edit_split_merge_csv_roundtrip_and_route(tmp_path: Path, app, client):
    """Verify JS node/edge editing, curved split, node merge, CSV round-trip & SQLite routing."""
    node_bin = shutil.which("node")
    if not node_bin:
        return

    root_dir = Path(__file__).resolve().parent.parent
    js_url = (root_dir / "app" / "static" / "js" / "osm_survey.js").as_uri()
    starter_path = root_dir / "app" / "static" / "data" / "utm_osm_starter.json"

    script = f"""
      import fs from 'node:fs';
      import {{
        createPortalsOnlyState,
        mergeGraphPayload,
        renameNodeId,
        mergeNodes,
        splitEdgeAtPoint,
        reverseEdgeDirection,
        classifyEdgeRuleFlags,
        auditOutdoorGraph,
        buildUnifiedCsvBundle,
        importCsvFilesIntoState,
        buildGeoJsonFeatureCollection,
        edgePolylinePoints,
        polylineLengthMeters,
      }} from {json.dumps(js_url)};

      const starter = JSON.parse(fs.readFileSync({json.dumps(str(starter_path))}, 'utf8'));
      const state = createPortalsOnlyState('2026-12-28');
      mergeGraphPayload(state, starter, {{ preserveExisting: false }});

      // 1. Merge an OSM node directly near N28 into N28_ENT to link OSM network to building entrance
      const mergeRes = mergeNodes(state, 'OSM8556744205', 'N28_ENT');

      // 2. Rename a node ID and verify incident edges update
      const renameRes = renameNodeId(state, 'PARK_N28', 'N28_PARKING');

      // 3. Add two parallel edges between N28_ENT and N28_PARKING (stairs vs step-free curved ramp)
      const nMap = new Map(state.nodes.map(n => [n.node_id, n]));
      const stairsEdge = {{
        edge_id: 'OUT_E01_STAIRS',
        from_node: 'N28_ENT',
        to_node: 'N28_PARKING',
        edge_type: 'stairs',
        distance_m: 26.0,
        stairs: 'yes',
        stair_count: '12',
        ramp: 'no',
        slope_deg: '0',
        width_m: '2.0',
        surface: 'smooth_paved',
        kerb: 'none',
        covered: 'no',
        slippery_when_wet: 'no',
        obstacles: 'none',
        shared_with_vehicles: 'no',
        open_hours: '',
        in_service: 'yes',
        is_blocked: 'no',
        source: 'field_survey',
        osm_ref: '',
        observed_date: '2026-12-28',
        verification_status: 'verified',
        surveyor: 'S1',
        waypoints: [],
        notes: 'Outdoor stairs',
      }};
      const rampEdge = {{
        edge_id: 'OUT_E02_RAMP',
        from_node: 'N28_ENT',
        to_node: 'N28_PARKING',
        edge_type: 'ramp',
        distance_m: 44.5,
        stairs: 'no',
        stair_count: '',
        ramp: 'yes',
        slope_deg: '4.2',
        width_m: '1.6',
        surface: 'smooth_paved',
        kerb: 'cut',
        covered: 'yes',
        slippery_when_wet: 'no',
        obstacles: 'none',
        shared_with_vehicles: 'no',
        open_hours: '',
        in_service: 'yes',
        is_blocked: 'no',
        source: 'field_survey',
        osm_ref: '',
        observed_date: '2026-12-28',
        verification_status: 'verified',
        surveyor: 'S1',
        waypoints: [[1.56391, 103.63802], [1.56388, 103.63793]],
        notes: 'Curved covered step-free ramp',
      }};
      state.edges.push(stairsEdge, rampEdge);

      // 4. Reverse curved edge and reverse back to verify waypoint reversal
      reverseEdgeDirection(rampEdge);
      const reversedFirstWp = rampEdge.waypoints[0];
      reverseEdgeDirection(rampEdge);

      // 5. Split curved ramp edge at its first bend into two edges
      const splitRes = splitEdgeAtPoint(state, 'OUT_E02_RAMP', 1.56390, 103.63798);

      // 6. Verify rule flag detection on stairs edge
      const stairFlags = classifyEdgeRuleFlags(stairsEdge).map(f => f.code);

      // 7. Export Unified CSV bundle and verify round-trip CSV re-import
      const bundle = buildUnifiedCsvBundle(state);
      const reimported = createPortalsOnlyState('2026-12-28');
      reimported.nodes = [];
      reimported.edges = [];
      reimported.buildings = {{}};
      importCsvFilesIntoState(reimported, bundle);

      // 8. Export GeoJSON and run audit
      const geojson = buildGeoJsonFeatureCollection(state);
      const audit = auditOutdoorGraph(state);

      console.log(JSON.stringify({{
        mergeRes,
        renameRes,
        reversedFirstWp,
        splitNodeId: splitRes.node.node_id,
        splitEdgeIds: splitRes.edges.map(e => e.edge_id),
        stairFlags,
        nodeCount: state.nodes.length,
        edgeCount: state.edges.length,
        reimportedNodes: reimported.nodes.length,
        reimportedEdges: reimported.edges.length,
        reimportedCurved: reimported.edges.filter(e => e.waypoints.length > 0).length,
        geojsonCount: geojson.features.length,
        auditAdmissibilityErrors: audit.admissibilityErrors,
        bundle,
      }}));
    """

    proc = subprocess.run(
        [node_bin, "--input-type=module", "-e", script],
        check=True,
        capture_output=True,
        text=True,
    )
    out = json.loads(proc.stdout)
    assert out["mergeRes"]["ok"] is True
    assert out["mergeRes"]["rewired"] >= 1
    assert out["renameRes"]["ok"] is True
    assert out["reversedFirstWp"] == [1.56388, 103.63793]
    assert out["splitNodeId"].startswith("OUT_J")
    assert out["splitEdgeIds"] == ["OUT_E02_RAMP_A", "OUT_E02_RAMP_B"]
    assert "R1/R3" in out["stairFlags"]
    assert out["reimportedNodes"] == out["nodeCount"]
    assert out["reimportedEdges"] == out["edgeCount"]
    assert out["reimportedCurved"] >= 15
    assert out["geojsonCount"] == out["nodeCount"] + out["edgeCount"]
    assert out["auditAdmissibilityErrors"] == 0

    # Verify every cognitive engine field requested by @mvhdaniq is present in edges.csv header
    edge_header_cols = out["bundle"]["edgesCsv"].splitlines()[0].split(",")
    for required_col in (
        "edge_type",
        "kerb",
        "slippery_when_wet",
        "open_hours",
        "in_service",
        "is_blocked",
        "surface_score",
        "shared_with_vehicles",
        "waypoints_json",
    ):
        assert required_col in edge_header_cols

    # Import exported CSV bundle directly into SQLite via scripts/init_database.py!
    csv_dir = tmp_path / "osm_export"
    csv_dir.mkdir()
    (csv_dir / "buildings.csv").write_text(out["bundle"]["buildingsCsv"], encoding="utf-8")
    (csv_dir / "nodes.csv").write_text(out["bundle"]["nodesCsv"], encoding="utf-8")
    (csv_dir / "edges.csv").write_text(out["bundle"]["edgesCsv"], encoding="utf-8")

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        repository.clear_graph_data(conn, clear_reports=True)
        apply_schema(conn)
        counts = import_csv_dir(conn, csv_dir)
        assert counts["buildings"] == 5
        assert counts["nodes"] == out["nodeCount"]
        assert counts["edges"] == out["edgeCount"] * 2
    finally:
        conn.close()

    # Wheelchair route from N28_ENT to N28_PARKING avoids OUT_E01_STAIRS and uses split curved ramp!
    wc = client.post(
        "/api/route",
        json={
            "start": "N28_ENT",
            "destination": "N28_PARKING",
            "profile": "wheelchair",
            "rain": True,
            "query_time": "10:00",
        },
    ).get_json()
    assert wc["reachable"] is True
    assert wc["step_free"] is True
    assert "OUT_E01_STAIRS" not in wc["edge_ids"]
    assert wc["edge_ids"] == ["OUT_E02_RAMP_A", "OUT_E02_RAMP_B"]
    # Curved waypoints expanded into leaflet_points (more than just the 3 node vertices!)
    assert len(wc["leaflet_points"]) >= 4

    # Pedestrian route takes the shorter OUT_E01_STAIRS
    ped = client.post(
        "/api/route",
        json={
            "start": "N28_ENT",
            "destination": "N28_PARKING",
            "profile": "pedestrian",
            "rain": False,
            "query_time": "10:00",
        },
    ).get_json()
    assert ped["reachable"] is True
    assert ped["edge_ids"] == ["OUT_E01_STAIRS"]


def test_portable_html_download_and_teammate_workflow_helpers(tmp_path: Path, client):
    """Verify /survey/portable produces valid self-contained HTML and teammate JS helpers work."""
    import re

    res = client.get("/survey/portable")
    assert res.status_code == 200
    assert "attachment" in res.headers.get("Content-Disposition", "")
    html = res.get_data(as_text=True)
    assert "window.__UTM_PORTABLE_MODE__ = true;" in html
    assert "window.__UTM_OSM_STARTER__ = " in html
    assert "/static/css/" not in html
    assert "/static/js/osm_survey.js" not in html
    assert "OSM Campus Graph Builder" in html

    node_bin = shutil.which("node")
    if not node_bin:
        return

    # Verify every inline <script> block in the portable HTML passes `node --check`
    inline_scripts = re.findall(r"<script>\s*(.*?)\s*</script>", html, flags=re.DOTALL)
    assert len(inline_scripts) >= 2
    for idx, src in enumerate(inline_scripts):
        js_file = tmp_path / f"portable_inline_{idx}.js"
        js_file.write_text(src, encoding="utf-8")
        subprocess.run([node_bin, "--check", str(js_file)], check=True)

    # Verify teammate workflow helpers: nearest unverified jump, WhatsApp summary,
    # verified-preferring teammate JSON merge, and browser Overpass converter
    root_dir = Path(__file__).resolve().parent.parent
    js_url = (root_dir / "app" / "static" / "js" / "osm_survey.js").as_uri()
    starter_path = root_dir / "app" / "static" / "data" / "utm_osm_starter.json"
    script = f"""
      import fs from 'node:fs';
      import {{
        createPortalsOnlyState,
        mergeGraphPayload,
        findNearestUnverifiedEdge,
        buildWhatsAppProgressSummary,
        convertOverpassJsonInBrowser,
      }} from {json.dumps(js_url)};

      const starter = JSON.parse(fs.readFileSync({json.dumps(str(starter_path))}, 'utf8'));
      const lead = createPortalsOnlyState('2026-12-28');
      lead.session.surveyor = 'S1';
      mergeGraphPayload(lead, starter, {{ preserveExisting: false }});

      // Lead verifies edge 0; teammate S2 verifies edge 1
      lead.edges[0].verification_status = 'verified';
      lead.edges[0].width_m = '1.8';

      const teammate = JSON.parse(JSON.stringify(lead));
      teammate.edges[0].verification_status = 'unverified';
      teammate.edges[0].width_m = '';
      teammate.edges[1].verification_status = 'verified';
      teammate.edges[1].width_m = '1.45';
      teammate.edges[1].surveyor = 'S2';

      const mergeStats = mergeGraphPayload(lead, teammate, {{
        preserveExisting: true,
        preferVerified: true,
      }});
      const nearest = findNearestUnverifiedEdge(lead, 1.563941, 103.638064, null);
      const summary = buildWhatsAppProgressSummary(lead);
      const liveConverted = convertOverpassJsonInBrowser({{
        elements: [
          {{ type: 'node', id: 1, lat: 1.5630, lon: 103.6380 }},
          {{ type: 'node', id: 2, lat: 1.5631, lon: 103.6381 }},
          {{ type: 'node', id: 3, lat: 1.5632, lon: 103.6382 }},
          {{ type: 'way', id: 50, nodes: [1, 2, 3], tags: {{ highway: 'footway', covered: 'yes' }} }},
        ],
      }}, '2026-12-28', true);

      console.log(JSON.stringify({{
        mergeStats,
        leadEdge0Status: lead.edges[0].verification_status,
        leadEdge1Status: lead.edges[1].verification_status,
        leadEdge1Width: lead.edges[1].width_m,
        nearestId: nearest?.edge_id,
        nearestStatus: nearest?.verification_status,
        summary,
        liveEdgeWaypoints: liveConverted.edges[0]?.waypoints,
      }}));
    """
    proc = subprocess.run(
        [node_bin, "--input-type=module", "-e", script],
        check=True,
        capture_output=True,
        text=True,
    )
    out = json.loads(proc.stdout)
    assert out["mergeStats"]["updatedEdges"] == 1
    assert out["leadEdge0Status"] == "verified"  # Lead's verified edit preserved
    assert out["leadEdge1Status"] == "verified"  # Teammate S2's verified edit merged in!
    assert out["leadEdge1Width"] == "1.45"
    assert out["nearestId"] is not None
    assert out["nearestStatus"] == "unverified"
    assert "UTM Field Survey Update (S1" in out["summary"]
    assert "2/" in out["summary"]
    assert out["liveEdgeWaypoints"] == [[1.5631, 103.6381]]

