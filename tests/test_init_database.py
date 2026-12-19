"""Tests for scripts/init_database.py JSON and CSV importers."""

from __future__ import annotations

import json
from pathlib import Path

from app.database import repository
from app.database.connection import apply_schema, connect_db
from scripts.init_database import import_csv_dir, import_sample_json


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
                        "distance_m": 120,
                        "stairs": False,
                        "steps": 0,
                        "ramp": True,
                        "slope_deg": 3.0,
                        "width_m": 2.0,
                        "surface": "smooth",
                        "covered": True,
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
        assert e1["stairs"] == "no"
        assert e1["surface"] == "smooth_paved"
        assert e1["covered"] == "yes"
        assert e1["verification_status"] == "unverified"
        assert e1_rev["from_node"] == "N28A_ENT"
        assert e1_rev["to_node"] == "N28_ENT"
    finally:
        conn.close()


def test_import_csv_dir(tmp_path: Path):
    (tmp_path / "buildings.csv").write_text(
        "building_id,name,entrance_node_ids,lift_available,lift_open,lift_close,lift_days,ramp_locations,source,observed_date,verification_status,notes\n"
        "N28A,N28A,N28A_E1,yes,07:30,18:00,Mon-Fri,Main ramp,synthetic,2026-11-20,verified,Test\n",
        encoding="utf-8",
    )
    (tmp_path / "nodes.csv").write_text(
        "node_id,name,node_type,building_id,lat,lon,source,osm_ref,observed_date,verification_status,notes\n"
        "N28A_E1,N28A Entrance,entrance,N28A,1.5647,103.6375,synthetic,,2026-11-20,verified,\n"
        "J01,Junction 1,junction,,1.5640,103.6380,synthetic,,2026-11-20,verified,\n",
        encoding="utf-8",
    )
    (tmp_path / "edges.csv").write_text(
        "edge_id,from_node,to_node,distance_m,stairs,stair_count,ramp,slope_deg,width_m,surface,covered,obstacles,source,osm_ref,observed_date,verification_status,surveyor,notes\n"
        "E01,N28A_E1,J01,95,no,,yes,2.5,2.0,smooth_paved,yes,none,synthetic,,2026-11-20,verified,S1,\n",
        encoding="utf-8",
    )

    conn = connect_db(tmp_path / "csv_test.db")
    try:
        apply_schema(conn)
        counts = import_csv_dir(conn, tmp_path, bidirectional=True)
        assert counts == {"buildings": 1, "nodes": 2, "edges": 2}
        assert repository.get_building(conn, "N28A")["lift_open"] == "07:30"
        assert repository.get_edge(conn, "E01_REV")["from_node"] == "J01"
    finally:
        conn.close()
