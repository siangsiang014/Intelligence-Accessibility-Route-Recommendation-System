"""Shared pytest fixtures for backend API and database testing."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from app import create_app
from app.config import TestConfig
from app.database import repository
from app.database.connection import connect_db


def _recent_date(days_ago: int = 10) -> str:
    return (date.today() - timedelta(days=days_ago)).strftime("%Y-%m-%d")


def _seed_test_campus(db_path: Path) -> None:
    """Populate a small representative UTM Faculty of Computing graph."""
    recent = _recent_date(10)
    conn = connect_db(db_path)
    try:
        buildings = [
            {
                "building_id": "N28A",
                "name": "N28A",
                "description": "Faculty of Computing (N28A)",
                "entrance_node_ids": "N28A_ENT",
                "step_free_entrance_ids": "N28A_ENT",
                "lift_available": "yes",
                "lift_open": "07:00",
                "lift_close": "22:00",
                "lift_days": "daily",
                "ramp_locations": "Main entrance ramp",
                "accessible_toilet": "yes",
                "source": "synthetic",
                "observed_date": recent,
                "verification_status": "verified",
            },
            {
                "building_id": "N28",
                "name": "N28",
                "description": "Faculty of Computing (N28)",
                "entrance_node_ids": "N28_ENT",
                "step_free_entrance_ids": "N28_ENT",
                "lift_available": "yes",
                "lift_open": "07:00",
                "lift_close": "22:00",
                "lift_days": "daily",
                "ramp_locations": "East entrance ramp",
                "accessible_toilet": "yes",
                "source": "synthetic",
                "observed_date": recent,
                "verification_status": "verified",
            },
            {
                "building_id": "UTM_DIGITAL",
                "name": "UTM Digital",
                "description": "UTM Digital Centre",
                "entrance_node_ids": "UTM_DIGITAL_ENT",
                "step_free_entrance_ids": "UTM_DIGITAL_ENT",
                "lift_available": "no",
                "accessible_toilet": "unknown",
                "source": "synthetic",
                "observed_date": recent,
                "verification_status": "verified",
            },
        ]
        for b in buildings:
            repository.upsert_building(conn, b)

        nodes = [
            {
                "node_id": "N28A_ENT",
                "name": "N28A Entrance",
                "node_type": "entrance",
                "building_id": "N28A",
                "level": 1,
                "lat": 1.564727,
                "lon": 103.637297,
                "source": "synthetic",
                "observed_date": recent,
                "verification_status": "verified",
            },
            {
                "node_id": "N28_ENT",
                "name": "N28 Entrance",
                "node_type": "entrance",
                "building_id": "N28",
                "level": 1,
                "lat": 1.563941,
                "lon": 103.638064,
                "source": "synthetic",
                "observed_date": recent,
                "verification_status": "verified",
            },
            {
                "node_id": "J_RAMP",
                "name": "Covered Ramp Junction",
                "node_type": "junction",
                "building_id": None,
                "level": 0,
                "lat": 1.564300,
                "lon": 103.637800,
                "source": "synthetic",
                "observed_date": recent,
                "verification_status": "verified",
            },
            {
                "node_id": "UTM_DIGITAL_ENT",
                "name": "UTM Digital Entrance",
                "node_type": "entrance",
                "building_id": "UTM_DIGITAL",
                "level": 0,
                "lat": 1.562515,
                "lon": 103.638907,
                "source": "synthetic",
                "observed_date": recent,
                "verification_status": "verified",
            },
        ]
        for n in nodes:
            repository.upsert_node(conn, n)

        edges = [
            # Short direct stair shortcut: N28A -> N28 (125 m >= 122.09 m Haversine)
            {
                "edge_id": "E_STAIRS",
                "from_node": "N28A_ENT",
                "to_node": "N28_ENT",
                "edge_type": "stairs",
                "distance_m": 125.0,
                "stairs": "yes",
                "stair_count": 14,
                "ramp": "no",
                "slope_deg": 0.0,
                "width_m": 2.0,
                "surface": "smooth_paved",
                "surface_score": 1.0,
                "kerb": "none",
                "covered": "no",
                "slippery_when_wet": "no",
                "source": "synthetic",
                "observed_date": recent,
                "verification_status": "verified",
            },
            # Step-free covered ramp detour: N28A -> J_RAMP -> N28 (150 m total)
            {
                "edge_id": "E_RAMP_1",
                "from_node": "N28A_ENT",
                "to_node": "J_RAMP",
                "edge_type": "ramp",
                "distance_m": 75.0,
                "stairs": "no",
                "stair_count": 0,
                "ramp": "yes",
                "slope_deg": 3.0,
                "width_m": 1.8,
                "surface": "smooth_paved",
                "surface_score": 1.0,
                "kerb": "cut",
                "covered": "yes",
                "slippery_when_wet": "no",
                "open_hours": "07:00-22:00",
                "source": "synthetic",
                "observed_date": recent,
                "verification_status": "verified",
            },
            {
                "edge_id": "E_RAMP_2",
                "from_node": "J_RAMP",
                "to_node": "N28_ENT",
                "edge_type": "ramp",
                "distance_m": 75.0,
                "stairs": "no",
                "stair_count": 0,
                "ramp": "yes",
                "slope_deg": 2.5,
                "width_m": 1.8,
                "surface": "smooth_paved",
                "surface_score": 1.0,
                "kerb": "none",
                "covered": "yes",
                "slippery_when_wet": "no",
                "source": "synthetic",
                "observed_date": recent,
                "verification_status": "unverified",
            },
            # Step-free walkway from N28 to UTM Digital (210 m)
            {
                "edge_id": "E_N28_DIGITAL",
                "from_node": "N28_ENT",
                "to_node": "UTM_DIGITAL_ENT",
                "edge_type": "walkway",
                "distance_m": 210.0,
                "stairs": "no",
                "stair_count": 0,
                "ramp": "yes",
                "slope_deg": 2.0,
                "width_m": 2.0,
                "surface": "smooth_paved",
                "surface_score": 1.0,
                "kerb": "none",
                "covered": "yes",
                "slippery_when_wet": "no",
                "source": "synthetic",
                "observed_date": recent,
                "verification_status": "verified",
            },
        ]
        for e in edges:
            repository.upsert_edge(conn, e)

        conn.commit()
    finally:
        conn.close()


@pytest.fixture()
def app(tmp_path: Path):
    db_file = tmp_path / "test_iars.db"
    application = create_app(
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
    _seed_test_campus(db_file)
    return application


@pytest.fixture()
def client(app):
    return app.test_client()
