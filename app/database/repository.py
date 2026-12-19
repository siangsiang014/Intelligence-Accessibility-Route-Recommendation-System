"""Parameterized SQLite repository functions for IARS entities."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


# ---------------------------------------------------------------------------
# Buildings (Frames)
# ---------------------------------------------------------------------------

def list_buildings(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM buildings ORDER BY building_id").fetchall()
    return [dict(r) for r in rows]


def get_building(conn: sqlite3.Connection, building_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM buildings WHERE building_id = ?",
        (building_id,),
    ).fetchone()
    return _row_to_dict(row)


def upsert_building(conn: sqlite3.Connection, data: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO buildings (
            building_id, name, description, entrance_node_ids,
            lift_available, lift_open, lift_close, lift_days,
            ramp_locations, source, observed_date, verification_status, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(building_id) DO UPDATE SET
            name = excluded.name,
            description = excluded.description,
            entrance_node_ids = excluded.entrance_node_ids,
            lift_available = excluded.lift_available,
            lift_open = excluded.lift_open,
            lift_close = excluded.lift_close,
            lift_days = excluded.lift_days,
            ramp_locations = excluded.ramp_locations,
            source = excluded.source,
            observed_date = excluded.observed_date,
            verification_status = excluded.verification_status,
            notes = excluded.notes
        """,
        (
            data["building_id"],
            data["name"],
            data.get("description", ""),
            data.get("entrance_node_ids", ""),
            data.get("lift_available", "unknown"),
            data.get("lift_open"),
            data.get("lift_close"),
            data.get("lift_days", "daily"),
            data.get("ramp_locations", ""),
            data.get("source", "field_survey"),
            data.get("observed_date"),
            data.get("verification_status", "unverified"),
            data.get("notes", ""),
        ),
    )


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------

def list_nodes(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM nodes ORDER BY node_id").fetchall()
    return [dict(r) for r in rows]


def get_node(conn: sqlite3.Connection, node_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM nodes WHERE node_id = ?",
        (node_id,),
    ).fetchone()
    return _row_to_dict(row)


def resolve_location_to_node(
    conn: sqlite3.Connection, identifier: str
) -> dict[str, Any] | None:
    """Resolve either a node_id (e.g. N28A_ENT) or building_id (e.g. N28A)."""
    clean_id = identifier.strip()
    if not clean_id:
        return None

    # Exact node_id match
    node = get_node(conn, clean_id)
    if node is not None:
        return node

    # Legacy alias: OSMAN -> OTHMAN
    alias_candidates = [clean_id]
    if clean_id.upper() == "OSMAN":
        alias_candidates.append("OTHMAN")
    elif clean_id.upper() == "OTHMAN":
        alias_candidates.append("OSMAN")

    for candidate in alias_candidates:
        row = conn.execute(
            """
            SELECT * FROM nodes
            WHERE UPPER(building_id) = UPPER(?)
            ORDER BY CASE node_type WHEN 'entrance' THEN 0 WHEN 'building' THEN 1 ELSE 2 END, node_id
            LIMIT 1
            """,
            (candidate,),
        ).fetchone()
        if row is not None:
            return dict(row)

    return None


def upsert_node(conn: sqlite3.Connection, data: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO nodes (
            node_id, name, node_type, building_id, level, lat, lon,
            source, osm_ref, observed_date, verification_status, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(node_id) DO UPDATE SET
            name = excluded.name,
            node_type = excluded.node_type,
            building_id = excluded.building_id,
            level = excluded.level,
            lat = excluded.lat,
            lon = excluded.lon,
            source = excluded.source,
            osm_ref = excluded.osm_ref,
            observed_date = excluded.observed_date,
            verification_status = excluded.verification_status,
            notes = excluded.notes
        """,
        (
            data["node_id"],
            data["name"],
            data["node_type"],
            data.get("building_id"),
            int(data.get("level", 0)),
            float(data["lat"]),
            float(data["lon"]),
            data.get("source", "field_survey"),
            data.get("osm_ref"),
            data.get("observed_date"),
            data.get("verification_status", "unverified"),
            data.get("notes", ""),
        ),
    )


# ---------------------------------------------------------------------------
# Edges (Walkways)
# ---------------------------------------------------------------------------

def list_edges(
    conn: sqlite3.Connection, *, include_blocked: bool = True
) -> list[dict[str, Any]]:
    if include_blocked:
        rows = conn.execute("SELECT * FROM edges ORDER BY edge_id").fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM edges WHERE is_blocked = 0 AND in_service = 1 ORDER BY edge_id"
        ).fetchall()
    return [dict(r) for r in rows]


def get_edge(conn: sqlite3.Connection, edge_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM edges WHERE edge_id = ?",
        (edge_id,),
    ).fetchone()
    return _row_to_dict(row)


def set_edge_blocked(
    conn: sqlite3.Connection, edge_id: str, blocked: bool
) -> bool:
    cursor = conn.execute(
        "UPDATE edges SET is_blocked = ? WHERE edge_id = ?",
        (1 if blocked else 0, edge_id),
    )
    return cursor.rowcount > 0


def upsert_edge(conn: sqlite3.Connection, data: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO edges (
            edge_id, from_node, to_node, distance_m,
            stairs, stair_count, ramp, slope_deg, width_m,
            surface, covered, obstacles, shared_with_vehicles,
            open_hours, in_service, is_blocked,
            source, osm_ref, observed_date, verification_status, surveyor, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(edge_id) DO UPDATE SET
            from_node = excluded.from_node,
            to_node = excluded.to_node,
            distance_m = excluded.distance_m,
            stairs = excluded.stairs,
            stair_count = excluded.stair_count,
            ramp = excluded.ramp,
            slope_deg = excluded.slope_deg,
            width_m = excluded.width_m,
            surface = excluded.surface,
            covered = excluded.covered,
            obstacles = excluded.obstacles,
            shared_with_vehicles = excluded.shared_with_vehicles,
            open_hours = excluded.open_hours,
            in_service = excluded.in_service,
            is_blocked = excluded.is_blocked,
            source = excluded.source,
            osm_ref = excluded.osm_ref,
            observed_date = excluded.observed_date,
            verification_status = excluded.verification_status,
            surveyor = excluded.surveyor,
            notes = excluded.notes
        """,
        (
            data["edge_id"],
            data["from_node"],
            data["to_node"],
            float(data["distance_m"]),
            data.get("stairs", "unknown"),
            data.get("stair_count"),
            data.get("ramp", "unknown"),
            data.get("slope_deg"),
            data.get("width_m"),
            data.get("surface", "unknown"),
            data.get("covered", "unknown"),
            data.get("obstacles"),
            int(bool(data.get("shared_with_vehicles", False))),
            data.get("open_hours"),
            int(bool(data.get("in_service", True))),
            int(bool(data.get("is_blocked", False))),
            data.get("source", "field_survey"),
            data.get("osm_ref"),
            data.get("observed_date"),
            data.get("verification_status", "unverified"),
            data.get("surveyor"),
            data.get("notes", ""),
        ),
    )


# ---------------------------------------------------------------------------
# Reports & Admins
# ---------------------------------------------------------------------------

def create_report(conn: sqlite3.Connection, data: dict[str, Any]) -> dict[str, Any]:
    cursor = conn.execute(
        """
        INSERT INTO reports (
            edge_id, node_id, location_label, issue_type, description, is_temporary, status
        ) VALUES (?, ?, ?, ?, ?, ?, 'pending')
        """,
        (
            data.get("edge_id"),
            data.get("node_id"),
            data["location_label"],
            data["issue_type"],
            data["description"],
            int(bool(data.get("is_temporary", True))),
        ),
    )
    conn.commit()
    return get_report(conn, cursor.lastrowid)  # type: ignore[return-value]


def get_report(conn: sqlite3.Connection, report_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM reports WHERE report_id = ?",
        (report_id,),
    ).fetchone()
    return _row_to_dict(row)


def list_reports(
    conn: sqlite3.Connection, status: str | None = None
) -> list[dict[str, Any]]:
    if status:
        rows = conn.execute(
            "SELECT * FROM reports WHERE status = ? ORDER BY created_at DESC, report_id DESC",
            (status,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM reports ORDER BY created_at DESC, report_id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def update_report_status(
    conn: sqlite3.Connection,
    *,
    report_id: int,
    status: str,
    admin_id: int,
    admin_note: str = "",
) -> dict[str, Any] | None:
    now = _utc_now_iso()
    if status == "resolved":
        conn.execute(
            """
            UPDATE reports
            SET status = ?, admin_note = ?, reviewed_by = ?, resolved_at = ?
            WHERE report_id = ?
            """,
            (status, admin_note, admin_id, now, report_id),
        )
    else:
        conn.execute(
            """
            UPDATE reports
            SET status = ?, admin_note = ?, reviewed_by = ?, reviewed_at = ?
            WHERE report_id = ?
            """,
            (status, admin_note, admin_id, now, report_id),
        )
    return get_report(conn, report_id)


def count_approved_reports_for_edge(conn: sqlite3.Connection, edge_id: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM reports WHERE edge_id = ? AND status = 'approved'",
        (edge_id,),
    ).fetchone()
    return int(row["cnt"])


def get_admin_by_username(
    conn: sqlite3.Connection, username: str
) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM admins WHERE username = ?",
        (username,),
    ).fetchone()
    return _row_to_dict(row)


def create_admin(
    conn: sqlite3.Connection, username: str, password_hash: str
) -> dict[str, Any]:
    cursor = conn.execute(
        "INSERT INTO admins (username, password_hash) VALUES (?, ?)",
        (username, password_hash),
    )
    conn.commit()
    row = conn.execute(
        "SELECT admin_id, username, created_at FROM admins WHERE admin_id = ?",
        (cursor.lastrowid,),
    ).fetchone()
    return dict(row)
