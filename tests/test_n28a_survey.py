"""Tests for the Block N28A Indoor Node (POI / Room Directory) Field Survey tool.

Covers:
1. Flask `/n28a-survey` page, `/indoor-n28a` alias, static assets, and zero external CDN reliance.
2. `/n28a-survey/portable` 100% offline bundle with all 5 N28A floorplans base64-embedded
   and valid inline JavaScript syntax.
3. End-to-end Node.js verification of node creation, vertical floor copying, teammate JSON merge,
   JSON/CSV export & round-trip parsing, and direct ingestion into SQLite + `/api/indoor/buildings`.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from app.database.connection import connect_db
from scripts.init_database import import_csv_dir


def test_n28a_survey_page_and_assets_serve_cleanly(client):
    """GET /n28a-survey serves the node-only N28A field survey without edge or CDN dependencies."""
    res = client.get("/n28a-survey")
    assert res.status_code == 200
    html = res.get_data(as_text=True)

    assert 'id="n28a-viewport"' in html
    assert 'id="n28a-hover-card"' in html
    assert 'data-mode="select"' in html
    assert 'data-mode="add"' in html
    assert 'data-mode="preview"' in html
    assert 'data-mode="add-edge"' not in html
    assert "unpkg.com" not in html  # Zero CDN dependencies — works offline
    assert "css/n28a_survey.css" in html
    assert "js/n28a_survey.js" in html

    alias_res = client.get("/indoor-n28a")
    assert alias_res.status_code in (301, 302)
    assert alias_res.headers["Location"].endswith("/n28a-survey")

    for asset in ("/static/css/n28a_survey.css", "/static/js/n28a_survey.js"):
        asset_res = client.get(asset)
        assert asset_res.status_code == 200
        asset_res.close()


def test_n28a_portable_offline_html_embeds_all_five_floors_and_valid_js(client, tmp_path: Path):
    """GET /n28a-survey/portable returns a 100% offline HTML bundle with 5 base64 N28A floorplans."""
    res = client.get("/n28a-survey/portable")
    assert res.status_code == 200
    assert "utm_n28a_indoor_survey.html" in res.headers.get("Content-Disposition", "")
    html = res.get_data(as_text=True)

    assert "window.__UTM_N28A_PORTABLE__ = true;" in html
    assert "window.__UTM_N28A_CONFIG__ =" in html
    assert 'href="/static/css/' not in html
    assert 'src="/static/js/' not in html
    assert 'src="/static/img/floorplans/' not in html
    assert "https://" not in html

    # All 5 N28A floorplans are embedded inside the config JSON (+1 in the initial img tag = 6 occurrences)
    b64_matches = re.findall(r"data:image/png;base64,[A-Za-z0-9+/=]{100,}", html)
    assert len(b64_matches) >= 6

    node_bin = shutil.which("node")
    if node_bin:
        scripts = re.findall(r"<script>(.*?)</script>", html, flags=re.DOTALL)
        assert len(scripts) >= 2
        for idx, body in enumerate(scripts):
            js_file = tmp_path / f"portable_inline_{idx}.js"
            js_file.write_text(body, encoding="utf-8")
            subprocess.run([node_bin, "--check", str(js_file)], check=True)


def test_n28a_survey_js_workflow_exports_and_loads_into_indoor_catalog(tmp_path: Path, app, client):
    """Verify node creation, floor cloning, verified-preferring merge, CSV round-trip, and DB import."""
    node_bin = shutil.which("node")
    if not node_bin:
        return

    root_dir = Path(__file__).resolve().parent.parent
    js_url = (root_dir / "app" / "static" / "js" / "n28a_survey.js").as_uri()
    script = f"""
      import {{
        createStarterState,
        projectN28AToWgs84,
        generateNodeId,
        duplicateNodeToLevels,
        mergeSurveyStates,
        buildN28AJsonPayload,
        buildNodesCsv,
        parseNodesCsv,
        buildWhatsAppSummary,
      }} from {json.dumps(js_url)};

      const state = createStarterState('2026-12-30');
      const existingIds = new Set(state.nodes.map(n => n.node_id));

      // 1. Add Makmal Pengajaran 2 on Aras 2
      const mp2Id = generateNodeId(2, 'lab', existingIds);
      existingIds.add(mp2Id);
      const mp2Proj = projectN28AToWgs84(620, 415);
      state.nodes.push({{
        node_id: mp2Id,
        name: 'Makmal Pengajaran 2',
        room_code: 'MP2',
        category: 'lab',
        level: 2,
        indoor_x: 620,
        indoor_y: 415,
        lat: mp2Proj.lat,
        lon: mp2Proj.lon,
        description: 'Undergraduate teaching computer lab, double-door entry.',
        wheelchair_access: 'yes',
        tags: ['Step-free door', 'Lift nearby'],
        open_hours: '08:00-17:00',
        is_portal: false,
        surveyor: 'S1',
        observed_date: '2026-12-30',
        verification_status: 'verified',
        notes: 'Near main corridor',
      }});

      // 2. Add main passenger lift on Aras 1 and copy across Aras 2-5
      const liftId = generateNodeId(1, 'lift', existingIds);
      const liftProj = projectN28AToWgs84(455, 228);
      const liftNode = {{
        node_id: liftId,
        name: 'N28A Main Lift (Aras 1)',
        room_code: 'LIFT-L1',
        category: 'lift',
        level: 1,
        indoor_x: 455,
        indoor_y: 228,
        lat: liftProj.lat,
        lon: liftProj.lon,
        description: 'Passenger lift serving Aras 1 to Aras 5.',
        wheelchair_access: 'yes',
        tags: ['Step-free door'],
        open_hours: '07:30-22:00',
        is_portal: false,
        surveyor: 'S1',
        observed_date: '2026-12-30',
        verification_status: 'verified',
        notes: '',
      }};
      state.nodes.push(liftNode);
      const cloneRes = duplicateNodeToLevels(state, liftNode, [1, 2, 3, 4, 5]);
      // Calling again should skip all 4 because pins already exist within 8px
      const cloneAgain = duplicateNodeToLevels(state, liftNode, [2, 3, 4, 5]);

      // 3. Merge teammate JSON: verified N28A_ENT overrides draft, while draft MP2 cannot overwrite verified MP2
      const mergeRes = mergeSurveyStates(state, {{
        nodes: [
          {{
            node_id: 'N28A_ENT',
            name: 'N28A Main Entrance',
            room_code: 'ENT-L1',
            category: 'entrance',
            level: 1,
            indoor_x: 758,
            indoor_y: 362,
            description: 'Verified step-free entrance.',
            wheelchair_access: 'yes',
            verification_status: 'verified',
          }},
          {{
            node_id: mp2Id,
            name: 'Draft MP2 Overwrite Attempt',
            category: 'lab',
            level: 2,
            indoor_x: 600,
            indoor_y: 400,
            verification_status: 'unverified',
          }},
          {{
            node_id: 'N28A_L3_WC_01',
            name: 'Tandas OKU (Aras 3)',
            room_code: 'OKU-L3',
            category: 'toilet',
            level: 3,
            indoor_x: 345,
            indoor_y: 318,
            wheelchair_access: 'yes',
            tags: ['OKU Toilet', 'Step-free door'],
            verification_status: 'verified',
          }},
        ],
      }});
      state.nodes = mergeRes.mergedNodes;

      const jsonPayload = buildN28AJsonPayload(state);
      const nodesCsv = buildNodesCsv(state);
      const reparsed = parseNodesCsv(nodesCsv);
      const summary = buildWhatsAppSummary(state);

      console.log(JSON.stringify({{
        mp2Id,
        cloneRes,
        cloneAgain,
        mergeRes: {{ added: mergeRes.added, updated: mergeRes.updated, kept: mergeRes.kept }},
        jsonPayload,
        nodesCsv,
        reparsed,
        summary,
      }}));
    """

    proc = subprocess.run(
        [node_bin, "--input-type=module", "-e", script],
        check=True,
        capture_output=True,
        text=True,
    )
    out = json.loads(proc.stdout)

    assert out["mp2Id"] == "N28A_L2_LAB_01"
    assert out["cloneRes"]["created"] == 4
    assert out["cloneAgain"] == {"created": 0, "skipped": 4, "createdIds": []}
    assert out["mergeRes"] == {"added": 1, "updated": 1, "kept": 1}

    # Verified MP2 was protected against unverified teammate overwrite
    mp2_node = next(n for n in out["jsonPayload"]["nodes"] if n["node_id"] == "N28A_L2_LAB_01")
    assert mp2_node["name"] == "Makmal Pengajaran 2"
    assert mp2_node["room_code"] == "MP2"
    assert mp2_node["wheelchair_access"] == "yes"
    assert mp2_node["tags"] == ["Step-free door", "Lift nearby"]

    # CSV round-trip preserves category, room_code, wheelchair_access, tags, and open_hours
    reparsed_mp2 = next(n for n in out["reparsed"] if n["node_id"] == "N28A_L2_LAB_01")
    assert reparsed_mp2["name"] == "Makmal Pengajaran 2"
    assert reparsed_mp2["category"] == "lab"
    assert reparsed_mp2["room_code"] == "MP2"
    assert reparsed_mp2["wheelchair_access"] == "yes"
    assert reparsed_mp2["tags"] == ["Step-free door", "Lift nearby"]
    assert reparsed_mp2["open_hours"] == "08:00-17:00"
    assert "Block N28A Indoor Node Survey" in out["summary"]

    # Exported nodes.csv imports directly into SQLite (with zero edges!) and populates /api/indoor/buildings
    csv_dir = tmp_path / "n28a_export"
    csv_dir.mkdir()
    (csv_dir / "nodes.csv").write_text(out["nodesCsv"], encoding="utf-8")

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        counts = import_csv_dir(conn, csv_dir)
        assert counts["nodes"] == 9
        assert counts["edges"] == 0
    finally:
        conn.close()

    cat = client.get("/api/indoor/buildings").get_json()
    n28a = next(b for b in cat["buildings"] if b["building_id"] == "N28A")
    assert n28a["survey_pending"] is False
    aras2 = next(f for f in n28a["floors"] if f["level"] == 2)
    mp2_api = next(n for n in aras2["nodes"] if n["node_id"] == "N28A_L2_LAB_01")
    assert mp2_api["name"] == "Makmal Pengajaran 2"
    assert (mp2_api["indoor_x"], mp2_api["indoor_y"]) == (620.0, 415.0)
    assert mp2_api["role"] == "room"
    lift_l2 = next(n for n in aras2["nodes"] if n["role"] == "lift")
    assert (lift_l2["indoor_x"], lift_l2["indoor_y"]) == (455.0, 228.0)


def test_n28a_surveyed_poi_directory_api_and_main_viewer_shell(client):
    """GET /api/indoor/poi/N28A serves all 154 verified surveyed room POIs cleanly for hover viewing."""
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
