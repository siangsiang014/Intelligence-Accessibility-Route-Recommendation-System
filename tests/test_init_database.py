"""Tests for scripts/init_database.py JSON and CSV importers."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.database import repository
from app.database.connection import apply_schema, connect_db
from app.services.location_service import haversine_m
from scripts.init_database import import_csv_dir, import_sample_json, main as init_db_main


def test_import_sample_json_bidirectional(tmp_path: Path):
    sample_file = tmp_path / "sample_graph.json"
    sample_file.write_text(
        json.dumps(
            {
                "meta": {"edges_are": "bidirectional", "created": "2026-12-17"},
                "nodes": [
                    {
                        "id": "N28_ENT",
                        "name": "N28 entrance",
                        "type": "entrance",
                        "building": "N28",
                        "level": 1,
                        "lat": 1.563941,
                        "lon": 103.638064,
                        "coords": "measured",
                    },
                    {
                        "id": "N28A_ENT",
                        "name": "N28A entrance",
                        "type": "entrance",
                        "building": "N28A",
                        "level": 1,
                        "lat": 1.564727,
                        "lon": 103.637297,
                        "coords": "measured",
                    },
                ],
                "edges": [
                    {
                        "id": "E1",
                        "from": "N28_ENT",
                        "to": "N28A_ENT",
                        "type": "ramp",
                        "distance_m": 125,
                        "stairs": False,
                        "steps": 0,
                        "ramp": True,
                        "slope_deg": 3.0,
                        "width_m": 2.0,
                        "surface": "smooth",
                        "kerb": "cut",
                        "covered": True,
                        "slippery_when_wet": False,
                        "shared_with_vehicles": False,
                        "open_hours": "07:00-22:00",
                        "in_service": True,
                        "verified": False,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    conn = connect_db(tmp_path / "json_test.db")
    try:
        apply_schema(conn)
        counts = import_sample_json(conn, sample_file)
        assert counts == {"buildings": 2, "nodes": 2, "edges": 2}
        e1 = repository.get_edge(conn, "E1")
        e1_rev = repository.get_edge(conn, "E1_REV")
        assert e1 is not None and e1_rev is not None
        assert e1["edge_type"] == "ramp"
        assert e1["stairs"] == "no"
        assert e1["surface"] == "smooth_paved"
        assert e1["surface_score"] == 1.0
        assert e1["kerb"] == "cut"
        assert e1["covered"] == "yes"
        assert e1["slippery_when_wet"] == "no"
        assert e1["verification_status"] == "unverified"
        assert e1_rev["from_node"] == "N28A_ENT"
        assert e1_rev["to_node"] == "N28_ENT"
    finally:
        conn.close()


def test_import_csv_dir_with_section3_attributes_and_rounding_raise(tmp_path: Path):
    """Test CSV import including numeric surface score and <=0.5 m distance auto-raise."""
    straight_m = haversine_m(1.5647, 103.6375, 1.5640, 103.6380)
    slightly_short = round(straight_m - 0.3, 2)

    (tmp_path / "buildings.csv").write_text(
        "building_id,name,entrance_node_ids,step_free_entrance_ids,lift_available,lift_open,lift_close,lift_days,ramp_locations,accessible_toilet,source,observed_date,verification_status,notes\n"
        "N28A,N28A,N28A_E1,N28A_E1,yes,07:30,18:00,Mon-Fri,Main ramp,yes,synthetic,2026-11-20,verified,Test\n",
        encoding="utf-8",
    )
    (tmp_path / "nodes.csv").write_text(
        "node_id,name,node_type,building_id,lat,lon,source,osm_ref,observed_date,verification_status,notes\n"
        "N28A_E1,N28A Entrance,entrance,N28A,1.5647,103.6375,synthetic,,2026-11-20,verified,\n"
        "J01,Junction 1,junction,,1.5640,103.6380,synthetic,,2026-11-20,verified,\n",
        encoding="utf-8",
    )
    (tmp_path / "edges.csv").write_text(
        "edge_id,from_node,to_node,edge_type,distance_m,stairs,stair_count,ramp,slope_deg,width_m,surface,kerb,covered,slippery_when_wet,obstacles,source,osm_ref,observed_date,verification_status,surveyor,notes\n"
        f"E01,N28A_E1,J01,walkway,{slightly_short},no,0,yes,2.5,2.0,3,cut,full,yes,none,survey,,2026-11-20,verified,S1,\n",
        encoding="utf-8",
    )

    conn = connect_db(tmp_path / "csv_test.db")
    try:
        apply_schema(conn)
        counts = import_csv_dir(conn, tmp_path, bidirectional=True)
        assert counts == {"buildings": 1, "nodes": 2, "edges": 2}
        b = repository.get_building(conn, "N28A")
        assert b["lift_open"] == "07:30"
        assert b["accessible_toilet"] == "yes"
        e01 = repository.get_edge(conn, "E01")
        assert e01["distance_m"] >= straight_m
        assert e01["surface"] == "tiles"
        assert e01["surface_score"] == 3.0
        assert e01["kerb"] == "cut"
        assert e01["covered"] == "yes"
        assert e01["slippery_when_wet"] == "yes"
        assert e01["source"] == "field_survey"
        assert repository.get_edge(conn, "E01_REV")["from_node"] == "J01"
    finally:
        conn.close()


def test_importer_rejects_edge_shorter_than_straight_line_by_more_than_half_metre(
    tmp_path: Path,
):
    """Design Section 3.3: edges > 0.5 m shorter than straight line must be rejected."""
    sample_file = tmp_path / "bad_graph.json"
    sample_file.write_text(
        json.dumps(
            {
                "meta": {"edges_are": "bidirectional"},
                "nodes": [
                    {
                        "id": "A",
                        "name": "Node A",
                        "type": "entrance",
                        "lat": 1.563941,
                        "lon": 103.638064,
                    },
                    {
                        "id": "B",
                        "name": "Node B",
                        "type": "entrance",
                        "lat": 1.564727,
                        "lon": 103.637297,
                    },
                ],
                "edges": [
                    {
                        "id": "E_BAD",
                        "from": "A",
                        "to": "B",
                        # Straight-line distance is ~122.09 m; 100 m is >0.5 m too short
                        "distance_m": 100.0,
                        "stairs": False,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    conn = connect_db(tmp_path / "bad.db")
    try:
        apply_schema(conn)
        with pytest.raises(ValueError, match="shorter than straight-line distance"):
            import_sample_json(conn, sample_file)
    finally:
        conn.close()


def test_import_repository_sample_graph(tmp_path: Path):
    """Verify the real data/sample/sample_graph.json passes validation and imports cleanly."""
    repo_sample = Path(__file__).resolve().parent.parent / "data" / "sample" / "sample_graph.json"
    conn = connect_db(tmp_path / "sample.db")
    try:
        apply_schema(conn)
        counts = import_sample_json(conn, repo_sample)
        assert counts["nodes"] == 5
        assert counts["edges"] == 14
        lift = repository.get_edge(conn, "E7")
        assert lift is not None
        assert lift["edge_type"] == "lift"
        assert lift["in_service"] == 0
    finally:
        conn.close()


def test_apply_schema_migrates_legacy_database(tmp_path: Path):
    """Ensure apply_schema upgrades an older SQLite database cleanly."""
    db_file = tmp_path / "legacy.db"
    conn = connect_db(db_file)
    try:
        conn.executescript(
            """
            CREATE TABLE buildings (
                building_id TEXT PRIMARY KEY,
                name TEXT NOT NULL
            );
            CREATE TABLE nodes (
                node_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                node_type TEXT NOT NULL,
                building_id TEXT,
                lat REAL NOT NULL,
                lon REAL NOT NULL
            );
            CREATE TABLE edges (
                edge_id TEXT PRIMARY KEY,
                from_node TEXT NOT NULL,
                to_node TEXT NOT NULL,
                distance_m REAL NOT NULL,
                is_blocked INTEGER NOT NULL DEFAULT 0,
                in_service INTEGER NOT NULL DEFAULT 1
            );
            """
        )
        apply_schema(conn)
        edge_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(edges)").fetchall()
        }
        assert {"edge_type", "surface_score", "kerb", "slippery_when_wet"}.issubset(
            edge_cols
        )
    finally:
        conn.close()


def test_init_database_reset_clears_previous_graph_and_allows_wide_plaza(tmp_path: Path):
    """Verify --reset removes prior graph records, avoids _REV_REV, and accepts >10 m widths."""
    db_file = tmp_path / "reset_test.db"
    repo_sample = Path(__file__).resolve().parent.parent / "data" / "sample" / "sample_graph.json"
    assert init_db_main(["--db", str(db_file), "--json", str(repo_sample)]) == 0

    csv_dir = tmp_path / "survey_csv"
    csv_dir.mkdir()
    (csv_dir / "nodes.csv").write_text(
        "node_id,name,node_type,building_id,lat,lon,source,observed_date,verification_status\n"
        "P1,Plaza North,entrance,,1.5640,103.6380,field_survey,2026-12-20,verified\n"
        "P2,Plaza South,entrance,,1.5638,103.6380,field_survey,2026-12-20,verified\n",
        encoding="utf-8",
    )
    (csv_dir / "edges.csv").write_text(
        "edge_id,from_node,to_node,edge_type,distance_m,stairs,width_m,surface,kerb,covered,source,observed_date,verification_status\n"
        "E_PLAZA,P1,P2,walkway,30.0,no,15.0,smooth_paved,none,no,field_survey,2026-12-20,verified\n"
        "E_PLAZA_REV,P2,P1,walkway,30.0,no,15.0,smooth_paved,none,no,field_survey,2026-12-20,verified\n",
        encoding="utf-8",
    )

    assert init_db_main(["--db", str(db_file), "--reset", "--csv-dir", str(csv_dir)]) == 0

    conn = connect_db(db_file)
    try:
        nodes = repository.list_nodes(conn)
        edges = repository.list_edges(conn)
        assert {n["node_id"] for n in nodes} == {"P1", "P2"}
        assert {e["edge_id"] for e in edges} == {"E_PLAZA", "E_PLAZA_REV"}
        assert repository.get_edge(conn, "E_PLAZA")["width_m"] == 15.0
    finally:
        conn.close()

