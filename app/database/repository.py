"""Parameterized SQLite repository functions for IARS entities."""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from typing import Any


_STEP_EXCLUDED_PROFILES = frozenset({"wheelchair", "stroller"})

_EDITABLE_EDGE_COLUMNS = frozenset(
    {
        "is_blocked",
        "in_service",
        "stairs",
        "stair_count",
        "kerb",
        "width_m",
        "slope_deg",
        "surface",
        "surface_score",
    }
)

_GRAPH_MUTATION_VERSION: int = 0
_GRAPH_SNAPSHOT_CACHE: tuple[
    tuple[str, int, int],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
] | None = None


def _bump_graph_version() -> None:
    global _GRAPH_MUTATION_VERSION, _GRAPH_SNAPSHOT_CACHE
    _GRAPH_MUTATION_VERSION += 1
    _GRAPH_SNAPSHOT_CACHE = None


def get_graph_mutation_version() -> int:
    return _GRAPH_MUTATION_VERSION


def invalidate_graph_cache() -> None:
    """Explicitly invalidate the cached graph snapshot."""
    _bump_graph_version()


def get_graph_snapshot(
    conn: sqlite3.Connection, db_path: str | None = None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Return `(nodes, edges, buildings)` using a safe version-checked snapshot cache."""
    global _GRAPH_SNAPSHOT_CACHE
    if not db_path or str(db_path) == ":memory:":
        return (
            list_nodes(conn),
            list_edges(conn, include_blocked=True),
            list_buildings(conn),
        )

    ver_row = conn.execute("PRAGMA data_version").fetchone()
    data_version = int(ver_row[0]) if ver_row is not None else 0
    key = (str(db_path), _GRAPH_MUTATION_VERSION, data_version)
    if _GRAPH_SNAPSHOT_CACHE is not None and _GRAPH_SNAPSHOT_CACHE[0] == key:
        _, nodes, edges, buildings = _GRAPH_SNAPSHOT_CACHE
        return list(nodes), list(edges), list(buildings)

    nodes = list_nodes(conn)
    edges = list_edges(conn, include_blocked=True)
    buildings = list_buildings(conn)
    _GRAPH_SNAPSHOT_CACHE = (key, nodes, edges, buildings)
    return list(nodes), list(edges), list(buildings)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def clear_graph_data(conn: sqlite3.Connection, *, clear_reports: bool = True) -> None:
    """Remove existing edges, nodes, buildings (and optionally reports) before a clean import."""
    if clear_reports:
        conn.execute("DELETE FROM reports")
    conn.execute("DELETE FROM edges")
    conn.execute("DELETE FROM nodes")
    conn.execute("DELETE FROM buildings")
    conn.commit()
    _bump_graph_version()


# ---------------------------------------------------------------------------
# Buildings (Frames)
# ---------------------------------------------------------------------------

def list_buildings(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM buildings ORDER BY building_id").fetchall()
    return [dict(r) for r in rows]


def get_building(conn: sqlite3.Connection, building_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM buildings WHERE UPPER(building_id) = UPPER(?)",
        (building_id,),
    ).fetchone()
    return _row_to_dict(row)


def upsert_building(conn: sqlite3.Connection, data: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO buildings (
            building_id, name, description, entrance_node_ids,
            step_free_entrance_ids, lift_available, lift_open, lift_close,
            lift_days, ramp_locations, accessible_toilet, facilities,
            source, observed_date, verification_status, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(building_id) DO UPDATE SET
            name = excluded.name,
            description = excluded.description,
            entrance_node_ids = excluded.entrance_node_ids,
            step_free_entrance_ids = excluded.step_free_entrance_ids,
            lift_available = excluded.lift_available,
            lift_open = excluded.lift_open,
            lift_close = excluded.lift_close,
            lift_days = excluded.lift_days,
            ramp_locations = excluded.ramp_locations,
            accessible_toilet = excluded.accessible_toilet,
            facilities = excluded.facilities,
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
            data.get("step_free_entrance_ids", ""),
            data.get("lift_available", "unknown"),
            data.get("lift_open"),
            data.get("lift_close"),
            data.get("lift_days", "daily"),
            data.get("ramp_locations", ""),
            data.get("accessible_toilet", "unknown"),
            data.get("facilities", ""),
            data.get("source", "field_survey"),
            data.get("observed_date"),
            data.get("verification_status", "unverified"),
            data.get("notes", ""),
        ),
    )
    _bump_graph_version()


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


def _split_id_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [part.strip() for part in re.split(r"[;,]", str(raw)) if part.strip()]


def resolve_location_to_node(
    conn: sqlite3.Connection,
    identifier: str,
    *,
    profile: str | None = None,
) -> dict[str, Any] | None:
    """Resolve either a node_id (e.g. N28A_ENT) or building_id (e.g. N28A).

    Per Design Section 3.1, when a building ID is selected:
    - Step-excluded mobility profiles (`wheelchair`, `stroller`) prefer the first
      valid entrance in `step_free_entrance_ids` before falling back to
      `entrance_node_ids`.
    - Other profiles resolve to the first listed entrance in `entrance_node_ids`
      before falling back to node lookup by `building_id`.
    """
    clean_id = identifier.strip()
    if not clean_id:
        return None

    # Exact node_id match
    node = get_node(conn, clean_id)
    if node is not None:
        return node

    # Legacy alias: OSMAN <-> OTHMAN
    alias_candidates = [clean_id]
    if clean_id.upper() == "OSMAN":
        alias_candidates.append("OTHMAN")
    elif clean_id.upper() == "OTHMAN":
        alias_candidates.append("OSMAN")

    norm_profile = (profile or "").strip().lower()
    prefer_step_free = norm_profile in _STEP_EXCLUDED_PROFILES

    # Building frame entrance resolution (Section 3.1)
    for candidate in alias_candidates:
        building = get_building(conn, candidate)
        if building is not None:
            ordered_ids: list[str] = []
            if prefer_step_free:
                ordered_ids.extend(_split_id_list(building.get("step_free_entrance_ids")))
            for eid in _split_id_list(building.get("entrance_node_ids")):
                if eid not in ordered_ids:
                    ordered_ids.append(eid)
            for entrance_id in ordered_ids:
                entrance_node = get_node(conn, entrance_id)
                if entrance_node is not None:
                    return entrance_node

    # Fallback: match any node linked to that building_id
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
    indoor_x = float(data["indoor_x"]) if data.get("indoor_x") is not None else None
    indoor_y = float(data["indoor_y"]) if data.get("indoor_y") is not None else None
    conn.execute(
        """
        INSERT INTO nodes (
            node_id, name, node_type, building_id, level, lat, lon,
            indoor_x, indoor_y,
            source, osm_ref, observed_date, verification_status, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(node_id) DO UPDATE SET
            name = excluded.name,
            node_type = excluded.node_type,
            building_id = excluded.building_id,
            level = excluded.level,
            lat = excluded.lat,
            lon = excluded.lon,
            indoor_x = excluded.indoor_x,
            indoor_y = excluded.indoor_y,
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
            indoor_x,
            indoor_y,
            data.get("source", "field_survey"),
            data.get("osm_ref"),
            data.get("observed_date"),
            data.get("verification_status", "unverified"),
            data.get("notes", ""),
        ),
    )
    _bump_graph_version()


# ---------------------------------------------------------------------------
# Edges (Walkways, Ramps, Stairs, Bridges, Lifts)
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


def get_paired_edge_ids(conn: sqlite3.Connection, edge_id: str) -> list[str]:
    """Return existing edge_id plus its reverse counterpart (`_REV` / base) if present."""
    candidates = [edge_id]
    if edge_id.endswith("_REV"):
        candidates.append(edge_id[:-4])
    else:
        candidates.append(f"{edge_id}_REV")

    existing: list[str] = []
    for cid in candidates:
        if get_edge(conn, cid) is not None and cid not in existing:
            existing.append(cid)
    return existing


def set_edge_blocked(
    conn: sqlite3.Connection,
    edge_id: str,
    blocked: bool,
    *,
    include_reverse: bool = True,
) -> bool:
    target_ids = (
        get_paired_edge_ids(conn, edge_id) if include_reverse else [edge_id]
    )
    if not target_ids:
        return False
    updated = False
    for eid in target_ids:
        cursor = conn.execute(
            "UPDATE edges SET is_blocked = ? WHERE edge_id = ?",
            (1 if blocked else 0, eid),
        )
        updated = updated or (cursor.rowcount > 0)
    if updated:
        _bump_graph_version()
    return updated


def set_edge_in_service(
    conn: sqlite3.Connection,
    edge_id: str,
    in_service: bool,
    *,
    include_reverse: bool = True,
) -> bool:
    target_ids = (
        get_paired_edge_ids(conn, edge_id) if include_reverse else [edge_id]
    )
    if not target_ids:
        return False
    updated = False
    for eid in target_ids:
        cursor = conn.execute(
            "UPDATE edges SET in_service = ? WHERE edge_id = ?",
            (1 if in_service else 0, eid),
        )
        updated = updated or (cursor.rowcount > 0)
    if updated:
        _bump_graph_version()
    return updated


def update_edge_attributes(
    conn: sqlite3.Connection,
    edge_id: str,
    updates: dict[str, Any],
    *,
    include_reverse: bool = True,
) -> bool:
    """Update allowlisted accessibility attributes on an edge (and optionally its `_REV` pair)."""
    filtered = {k: v for k, v in updates.items() if k in _EDITABLE_EDGE_COLUMNS}
    if not filtered:
        return False
    target_ids = get_paired_edge_ids(conn, edge_id) if include_reverse else [edge_id]
    if not target_ids:
        return False

    cols = list(filtered.keys())
    set_clause = ", ".join(f"{col} = ?" for col in cols)
    values = [filtered[col] for col in cols]
    updated = False
    for eid in target_ids:
        cursor = conn.execute(
            f"UPDATE edges SET {set_clause} WHERE edge_id = ?",
            [*values, eid],
        )
        updated = updated or (cursor.rowcount > 0)
    if updated:
        _bump_graph_version()
    return updated


def upsert_edge(conn: sqlite3.Connection, data: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO edges (
            edge_id, from_node, to_node, edge_type, distance_m,
            stairs, stair_count, ramp, slope_deg, width_m,
            surface, surface_score, kerb, covered, slippery_when_wet,
            obstacles, shared_with_vehicles,
            open_hours, in_service, is_blocked,
            source, osm_ref, observed_date, verification_status, surveyor, waypoints_json, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(edge_id) DO UPDATE SET
            from_node = excluded.from_node,
            to_node = excluded.to_node,
            edge_type = excluded.edge_type,
            distance_m = excluded.distance_m,
            stairs = excluded.stairs,
            stair_count = excluded.stair_count,
            ramp = excluded.ramp,
            slope_deg = excluded.slope_deg,
            width_m = excluded.width_m,
            surface = excluded.surface,
            surface_score = excluded.surface_score,
            kerb = excluded.kerb,
            covered = excluded.covered,
            slippery_when_wet = excluded.slippery_when_wet,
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
            waypoints_json = excluded.waypoints_json,
            notes = excluded.notes
        """,
        (
            data["edge_id"],
            data["from_node"],
            data["to_node"],
            data.get("edge_type", "walkway"),
            float(data["distance_m"]),
            data.get("stairs", "unknown"),
            data.get("stair_count"),
            data.get("ramp", "unknown"),
            data.get("slope_deg"),
            data.get("width_m"),
            data.get("surface", "unknown"),
            data.get("surface_score"),
            data.get("kerb", "unknown"),
            data.get("covered", "unknown"),
            data.get("slippery_when_wet", "unknown"),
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
            data.get("waypoints_json"),
            data.get("notes", ""),
        ),
    )
    _bump_graph_version()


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


def count_approved_reports_for_edge(
    conn: sqlite3.Connection,
    edge_id: str,
    *,
    issue_type: str | None = None,
    exclude_issue_type: str | None = None,
    include_reverse: bool = True,
) -> int:
    target_ids = (
        get_paired_edge_ids(conn, edge_id) if include_reverse else [edge_id]
    )
    if not target_ids:
        target_ids = [edge_id]

    placeholders = ", ".join("?" for _ in target_ids)
    params: list[Any] = list(target_ids)
    sql = f"SELECT COUNT(*) AS cnt FROM reports WHERE edge_id IN ({placeholders}) AND status = 'approved'"

    if issue_type is not None:
        sql += " AND issue_type = ?"
        params.append(issue_type)
    if exclude_issue_type is not None:
        sql += " AND issue_type != ?"
        params.append(exclude_issue_type)

    row = conn.execute(sql, params).fetchone()
    return int(row["cnt"])


def list_approved_reports_for_edges(
    conn: sqlite3.Connection, edge_ids: list[str]
) -> list[dict[str, Any]]:
    """Return all currently approved reports targeting any of `edge_ids`, ordered by `report_id`."""
    if not edge_ids:
        return []
    placeholders = ", ".join("?" for _ in edge_ids)
    rows = conn.execute(
        f"SELECT * FROM reports WHERE edge_id IN ({placeholders}) AND status = 'approved' ORDER BY report_id ASC",
        list(edge_ids),
    ).fetchall()
    return [dict(r) for r in rows]


def set_report_edge_snapshot(
    conn: sqlite3.Connection, report_id: int, snapshot_json: str
) -> None:
    """Store the pre-report baseline edge attribute snapshot on a report row."""
    conn.execute(
        "UPDATE reports SET edge_snapshot_json = ? WHERE report_id = ?",
        (snapshot_json, report_id),
    )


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
