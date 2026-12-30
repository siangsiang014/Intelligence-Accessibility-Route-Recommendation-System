"""Initialize the SQLite database and import campus graph data.

Supports both:
1. Member 1's sample JSON graph (`data/sample/sample_graph.json`).
2. Member 4's CSV tables (`buildings.csv`, `nodes.csv`, `edges.csv`).

Implements Design Section 3.3 admissibility validation:
- Rejects any edge whose walking distance is more than 0.5 m shorter than the
  straight-line (Haversine) distance between its endpoints.
- Raises smaller rounding shortfalls (<= 0.5 m) to the straight-line distance
  so A*'s straight-line heuristic never overestimates remaining cost.

Usage examples:
    python scripts/init_database.py --json data/sample/sample_graph.json
    python scripts/init_database.py --csv-dir data/samples/synthetic
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path
from typing import Any

# Allow running directly as `python scripts/init_database.py`
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config import Config
from app.database import repository
from app.database.connection import apply_schema, connect_db, ensure_default_admin
from app.services.indoor_service import (
    get_building_reference_coords,
    get_default_entrance_indoor_coords,
)
from app.services.location_service import haversine_m

_SURFACE_MAP: dict[str, tuple[str, float | None]] = {
    "1": ("smooth_paved", 1.0),
    "1.0": ("smooth_paved", 1.0),
    "smooth": ("smooth_paved", 1.0),
    "smooth_paved": ("smooth_paved", 1.0),
    "3": ("tiles", 3.0),
    "3.0": ("tiles", 3.0),
    "even": ("tiles", 3.0),
    "even_paving": ("tiles", 3.0),
    "even paving": ("tiles", 3.0),
    "tiles": ("tiles", 3.0),
    "6": ("rough_paved", 6.0),
    "6.0": ("rough_paved", 6.0),
    "cracked": ("rough_paved", 6.0),
    "uneven": ("rough_paved", 6.0),
    "cracked_or_uneven": ("rough_paved", 6.0),
    "cracked or uneven": ("rough_paved", 6.0),
    "rough": ("rough_paved", 6.0),
    "rough_paved": ("rough_paved", 6.0),
    "9": ("gravel", 9.0),
    "9.0": ("gravel", 9.0),
    "gravel": ("gravel", 9.0),
    "grass": ("grass", 9.0),
    "dirt": ("dirt", 9.0),
    "soil": ("dirt", 9.0),
    "unknown": ("unknown", None),
}

_VALID_EDGE_TYPES = {
    "walkway",
    "ramp",
    "stairs",
    "bridge",
    "lift",
    "corridor",
    "road",
}

_VALID_NODE_TYPES = {"building", "entrance", "junction", "level"}


def _to_yes_no_unknown(value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if value is None:
        return "unknown"
    text = str(value).strip().lower()
    if text in ("yes", "true", "1"):
        return "yes"
    if text in ("no", "false", "0"):
        return "no"
    return "unknown"


def _to_covered(value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if value is None:
        return "unknown"
    text = str(value).strip().lower()
    if text in ("yes", "full", "true", "1"):
        return "yes"
    if text == "partial":
        return "partial"
    if text in ("no", "none", "false", "0"):
        return "no"
    return "unknown"


def _to_kerb(value: Any) -> str:
    if value is None:
        return "unknown"
    text = str(value).strip().lower()
    if text in ("none", "cut", "uncut", "unknown"):
        return text
    if text in ("no", "false", "0"):
        return "none"
    return "unknown"


def _to_edge_type(
    raw_type: Any,
    *,
    stairs: str = "unknown",
    ramp: str = "unknown",
) -> str:
    if raw_type is not None and str(raw_type).strip():
        text = str(raw_type).strip().lower()
        if text in _VALID_EDGE_TYPES:
            return text
    if stairs == "yes":
        return "stairs"
    if ramp == "yes":
        return "ramp"
    return "walkway"


def _to_surface_and_score(
    value: Any, explicit_score: Any = None
) -> tuple[str, float | None]:
    score = _optional_float(explicit_score)
    if value is None or str(value).strip() == "":
        if score is not None:
            key = str(int(round(score)))
            if key in _SURFACE_MAP:
                return _SURFACE_MAP[key][0], score
        return "unknown", score

    text = str(value).strip().lower()
    if text in _SURFACE_MAP:
        surface_enum, default_score = _SURFACE_MAP[text]
        return surface_enum, score if score is not None else default_score

    try:
        numeric = float(text)
    except ValueError:
        return "unknown", score

    if numeric <= 2.0:
        return "smooth_paved", numeric
    if numeric <= 4.5:
        return "tiles", numeric
    if numeric <= 7.5:
        return "rough_paved", numeric
    return "gravel", numeric


def _to_source(value: Any, default: str = "field_survey") -> str:
    if value is None or str(value).strip() == "":
        return default
    text = str(value).strip().lower().replace(" ", "_")
    if text in ("survey", "field_survey"):
        return "field_survey"
    if text == "osm":
        return "osm"
    if text in ("user_report", "report"):
        return "user_report"
    if text == "synthetic":
        return "synthetic"
    return default


def _to_verification_status(raw_status: Any = None, verified_flag: Any = None) -> str:
    if raw_status is not None and str(raw_status).strip():
        text = str(raw_status).strip().lower()
        if text in ("verified", "unverified", "disputed"):
            return text
        if text in ("yes", "true", "1"):
            return "verified"
        if text in ("no", "false", "0"):
            return "unverified"
    if isinstance(verified_flag, bool):
        return "verified" if verified_flag else "unverified"
    return "unverified"


def _to_open_hours(
    open_hours: Any = None,
    lift_open: Any = None,
    lift_close: Any = None,
) -> str | None:
    if open_hours is not None and str(open_hours).strip():
        return str(open_hours).strip()
    start = str(lift_open).strip() if lift_open is not None else ""
    end = str(lift_close).strip() if lift_close is not None else ""
    if start and end:
        return f"{start}-{end}"
    return None


def _parse_status_flags(
    raw_status: Any,
    *,
    is_blocked: Any = None,
    in_service: Any = None,
) -> tuple[bool, bool]:
    """Return (is_blocked, in_service) supporting Section 3.1 status strings."""
    blocked = bool(is_blocked) if is_blocked is not None else False
    service = bool(in_service) if in_service is not None else True

    if raw_status is not None and str(raw_status).strip():
        text = str(raw_status).strip().lower()
        if text == "blocked":
            blocked = True
        elif text == "open":
            blocked = False
        elif text == "broken":
            service = False
        elif text == "working":
            service = True

    return blocked, service


def _normalize_waypoints(raw: Any) -> list[list[float]] | None:
    """Parse optional intermediate [[lat, lon], ...] waypoints for curved walkways."""
    if raw is None or raw == "":
        return None
    parsed = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(parsed, list) or not parsed:
        return None
    cleaned: list[list[float]] = []
    for pt in parsed:
        if isinstance(pt, (list, tuple)) and len(pt) >= 2:
            cleaned.append([float(pt[0]), float(pt[1])])
    return cleaned or None


def _optional_float(value: Any) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    return float(value)


def _optional_int(value: Any) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    return int(float(value))


def validate_edge_distance(
    edge_id: str,
    distance_m: float,
    from_node: dict[str, Any] | None,
    to_node: dict[str, Any] | None,
    *,
    reject_tolerance_m: float = Config.STRAIGHT_LINE_REJECT_TOLERANCE_M,
) -> float:
    """Enforce Design Section 3.3 straight-line distance admissibility check.

    - Rejects edges whose distance is more than `reject_tolerance_m` (0.5 m)
      shorter than the straight-line distance between endpoints.
    - Raises smaller rounding shortfalls (<= 0.5 m) to the straight-line value.
    """
    if distance_m <= 0:
        raise ValueError(f"Edge '{edge_id}' must have positive distance_m (got {distance_m}).")
    if from_node is None or to_node is None:
        return distance_m

    straight_m = haversine_m(
        float(from_node["lat"]),
        float(from_node["lon"]),
        float(to_node["lat"]),
        float(to_node["lon"]),
    )
    shortfall = straight_m - distance_m
    if shortfall > reject_tolerance_m:
        raise ValueError(
            f"Edge '{edge_id}' distance_m ({distance_m:.2f} m) is {shortfall:.2f} m "
            f"shorter than straight-line distance ({straight_m:.2f} m), exceeding "
            f"the {reject_tolerance_m:.2f} m tolerance."
        )
    if shortfall > 0:
        # Round up to 2 decimal places so stored distance_m >= exact straight_m
        return math.ceil(straight_m * 100.0) / 100.0
    return distance_m


def import_sample_json(
    conn,
    json_path: str | Path,
) -> dict[str, int]:
    """Import Member 1's sample_graph.json into SQLite."""
    payload = json.loads(Path(json_path).read_text(encoding="utf-8"))
    meta = payload.get("meta", {})
    nodes = payload.get("nodes", [])
    edges = payload.get("edges", [])
    buildings_list = payload.get("buildings", [])
    bidirectional = meta.get("edges_are") == "bidirectional"

    # Explicit buildings array if present, otherwise derive from node building tags
    if buildings_list:
        for b in buildings_list:
            entrances = b.get("entrances") or b.get("entrance_node_ids") or ""
            if isinstance(entrances, list):
                entrances = ";".join(str(x) for x in entrances)
            step_free = b.get("step_free_entrances") or b.get("step_free_entrance_ids") or ""
            if isinstance(step_free, list):
                step_free = ";".join(str(x) for x in step_free)
            facilities = b.get("facilities") or ""
            if isinstance(facilities, list):
                facilities = ";".join(str(x) for x in facilities)
            repository.upsert_building(
                conn,
                {
                    "building_id": b.get("id") or b["building_id"],
                    "name": b.get("name") or b.get("id") or b["building_id"],
                    "description": b.get("description", ""),
                    "entrance_node_ids": entrances,
                    "step_free_entrance_ids": step_free,
                    "lift_available": _to_yes_no_unknown(b.get("lift_available")),
                    "lift_open": b.get("lift_open"),
                    "lift_close": b.get("lift_close"),
                    "lift_days": b.get("lift_days", "daily"),
                    "ramp_locations": b.get("ramp_locations", ""),
                    "accessible_toilet": _to_yes_no_unknown(b.get("accessible_toilet")),
                    "facilities": facilities,
                    "source": _to_source(b.get("source"), default="synthetic"),
                    "observed_date": b.get("survey_date") or b.get("observed_date") or meta.get("created"),
                    "verification_status": _to_verification_status(
                        raw_status=b.get("verification_status"),
                        verified_flag=b.get("verified"),
                    ),
                    "notes": b.get("notes", ""),
                },
            )
        building_count = len(buildings_list)
    else:
        building_entrances: dict[str, list[str]] = {}
        for node in nodes:
            b_id = node.get("building")
            if b_id:
                entries = building_entrances.setdefault(b_id, [])
                # Keep main entrance nodes ahead of internal/junction nodes
                if node.get("type") == "entrance":
                    entries.insert(0, node["id"])
                else:
                    entries.append(node["id"])

        for b_id, node_ids in building_entrances.items():
            repository.upsert_building(
                conn,
                {
                    "building_id": b_id,
                    "name": b_id,
                    "description": f"Campus building ({b_id})",
                    "entrance_node_ids": ";".join(node_ids),
                    "lift_available": "unknown",
                    "source": "synthetic",
                    "observed_date": meta.get("created"),
                    "verification_status": "unverified",
                    "notes": "Auto-created from sample_graph.json",
                },
            )
        building_count = len(building_entrances)

    nodes_by_id: dict[str, dict[str, Any]] = {}
    for node in nodes:
        node_type = str(node.get("type", "junction")).strip().lower()
        if node_type not in _VALID_NODE_TYPES:
            node_type = "junction"
        b_id = node.get("building")
        ref_coords = get_building_reference_coords(b_id)
        lat_raw = node.get("lat")
        lon_raw = node.get("lon")
        lat_val = float(lat_raw) if lat_raw not in (None, "") else (ref_coords[0] if ref_coords else 0.0)
        lon_val = float(lon_raw) if lon_raw not in (None, "") else (ref_coords[1] if ref_coords else 0.0)
        ix_val = _optional_float(node.get("indoor_x"))
        iy_val = _optional_float(node.get("indoor_y"))
        default_ent = get_default_entrance_indoor_coords(node["id"], b_id)
        if ix_val is None and iy_val is None and default_ent is not None:
            ix_val, iy_val = default_ent[2], default_ent[3]
        record = {
            "node_id": node["id"],
            "name": node.get("name", node["id"]),
            "node_type": node_type,
            "building_id": b_id,
            "level": int(node.get("level", default_ent[1] if default_ent else 0)),
            "lat": lat_val,
            "lon": lon_val,
            "indoor_x": ix_val,
            "indoor_y": iy_val,
            "source": _to_source(
                node.get("source"),
                default="field_survey" if node.get("coords") == "measured" else "synthetic",
            ),
            "observed_date": node.get("survey_date") or meta.get("created"),
            "verification_status": _to_verification_status(
                raw_status=node.get("verification_status"),
                verified_flag=(
                    node.get("verified")
                    if "verified" in node
                    else node.get("coords") == "measured"
                ),
            ),
            "notes": node.get("notes", ""),
        }
        repository.upsert_node(conn, record)
        nodes_by_id[record["node_id"]] = record

    edges_inserted = 0
    for edge in edges:
        from_id = edge["from"]
        to_id = edge["to"]
        validated_dist = validate_edge_distance(
            edge["id"],
            float(edge["distance_m"]),
            nodes_by_id.get(from_id),
            nodes_by_id.get(to_id),
        )
        stairs = _to_yes_no_unknown(edge.get("stairs"))
        ramp = _to_yes_no_unknown(edge.get("ramp"))
        surface, surface_score = _to_surface_and_score(
            edge.get("surface"), edge.get("surface_score")
        )
        is_blocked, in_service = _parse_status_flags(
            edge.get("status"),
            is_blocked=edge.get("is_blocked", False),
            in_service=edge.get("in_service", True),
        )
        waypoints = _normalize_waypoints(edge.get("waypoints"))
        base_record = {
            "edge_id": edge["id"],
            "from_node": from_id,
            "to_node": to_id,
            "edge_type": _to_edge_type(edge.get("type"), stairs=stairs, ramp=ramp),
            "distance_m": validated_dist,
            "stairs": stairs,
            "stair_count": _optional_int(edge.get("steps")),
            "ramp": ramp,
            "slope_deg": _optional_float(edge.get("slope_deg")),
            "width_m": _optional_float(edge.get("width_m")),
            "surface": surface,
            "surface_score": surface_score,
            "kerb": _to_kerb(edge.get("kerb")),
            "covered": _to_covered(edge.get("covered")),
            "slippery_when_wet": _to_yes_no_unknown(edge.get("slippery_when_wet")),
            "obstacles": edge.get("obstacles"),
            "shared_with_vehicles": bool(edge.get("shared_with_vehicles", False)),
            "open_hours": _to_open_hours(
                edge.get("open_hours") or edge.get("lift_hours"),
                edge.get("lift_open"),
                edge.get("lift_close"),
            ),
            "in_service": in_service,
            "is_blocked": is_blocked,
            "source": _to_source(edge.get("source"), default="synthetic"),
            "observed_date": edge.get("survey_date") or meta.get("created"),
            "verification_status": _to_verification_status(
                raw_status=edge.get("verification_status"),
                verified_flag=edge.get("verified"),
            ),
            "waypoints_json": json.dumps(waypoints) if waypoints else None,
            "notes": edge.get("notes", ""),
        }
        repository.upsert_edge(conn, base_record)
        edges_inserted += 1

        if bidirectional:
            rev_record = dict(base_record)
            rev_record["edge_id"] = f"{edge['id']}_REV"
            rev_record["from_node"] = to_id
            rev_record["to_node"] = from_id
            rev_record["waypoints_json"] = (
                json.dumps(list(reversed(waypoints))) if waypoints else None
            )
            repository.upsert_edge(conn, rev_record)
            edges_inserted += 1

    conn.commit()
    return {
        "buildings": building_count,
        "nodes": len(nodes),
        "edges": edges_inserted,
    }


def import_csv_dir(
    conn,
    csv_dir: str | Path,
    *,
    bidirectional: bool = True,
) -> dict[str, int]:
    """Import Member 4's CSV tables (buildings.csv, nodes.csv, edges.csv) into SQLite."""
    directory = Path(csv_dir)
    counts = {"buildings": 0, "nodes": 0, "edges": 0}

    buildings_file = directory / "buildings.csv"
    if buildings_file.exists():
        with buildings_file.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                repository.upsert_building(
                    conn,
                    {
                        "building_id": row["building_id"].strip(),
                        "name": row["name"].strip(),
                        "description": row.get("description", row.get("notes", "")).strip(),
                        "entrance_node_ids": row.get("entrance_node_ids", "").strip(),
                        "step_free_entrance_ids": row.get("step_free_entrance_ids", "").strip(),
                        "lift_available": _to_yes_no_unknown(row.get("lift_available")),
                        "lift_open": row.get("lift_open", "").strip() or None,
                        "lift_close": row.get("lift_close", "").strip() or None,
                        "lift_days": row.get("lift_days", "").strip() or "daily",
                        "ramp_locations": row.get("ramp_locations", "").strip(),
                        "accessible_toilet": _to_yes_no_unknown(row.get("accessible_toilet")),
                        "facilities": row.get("facilities", "").strip(),
                        "source": _to_source(row.get("source"), default="field_survey"),
                        "observed_date": (
                            row.get("observed_date") or row.get("survey_date") or ""
                        ).strip()
                        or None,
                        "verification_status": _to_verification_status(
                            raw_status=row.get("verification_status") or row.get("verified")
                        ),
                        "notes": row.get("notes", "").strip(),
                    },
                )
                counts["buildings"] += 1

    nodes_by_id: dict[str, dict[str, Any]] = {}
    nodes_file = directory / "nodes.csv"
    if nodes_file.exists():
        with nodes_file.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                node_type = row["node_type"].strip().lower()
                if node_type not in _VALID_NODE_TYPES:
                    node_type = "junction"
                b_id = row.get("building_id", "").strip() or None
                ref_coords = get_building_reference_coords(b_id)
                lat_opt = _optional_float(row.get("lat"))
                lon_opt = _optional_float(row.get("lon"))
                if lat_opt is None and ref_coords is not None:
                    lat_opt = ref_coords[0]
                if lon_opt is None and ref_coords is not None:
                    lon_opt = ref_coords[1]
                ix_opt = _optional_float(row.get("indoor_x"))
                iy_opt = _optional_float(row.get("indoor_y"))
                default_ent = get_default_entrance_indoor_coords(row["node_id"].strip(), b_id)
                if ix_opt is None and iy_opt is None and default_ent is not None:
                    ix_opt, iy_opt = default_ent[2], default_ent[3]
                node_record = {
                    "node_id": row["node_id"].strip(),
                    "name": row.get("name", "").strip() or row["node_id"].strip(),
                    "node_type": node_type,
                    "building_id": b_id,
                    "level": _optional_int(row.get("level")) or (default_ent[1] if default_ent else 0),
                    "lat": float(lat_opt if lat_opt is not None else row["lat"]),
                    "lon": float(lon_opt if lon_opt is not None else row["lon"]),
                    "indoor_x": ix_opt,
                    "indoor_y": iy_opt,
                    "source": _to_source(row.get("source"), default="field_survey"),
                    "osm_ref": row.get("osm_ref", "").strip() or None,
                    "observed_date": (
                        row.get("observed_date") or row.get("survey_date") or ""
                    ).strip()
                    or None,
                    "verification_status": _to_verification_status(
                        raw_status=row.get("verification_status") or row.get("verified")
                    ),
                    "notes": row.get("notes", "").strip(),
                }
                repository.upsert_node(conn, node_record)
                nodes_by_id[node_record["node_id"]] = node_record
                counts["nodes"] += 1

    edges_file = directory / "edges.csv"
    if edges_file.exists():
        with edges_file.open(encoding="utf-8", newline="") as f:
            raw_edge_rows = list(csv.DictReader(f))
        explicit_edge_ids = {r["edge_id"].strip() for r in raw_edge_rows if r.get("edge_id")}
        for row in raw_edge_rows:
                edge_id = row["edge_id"].strip()
                from_id = row["from_node"].strip()
                to_id = row["to_node"].strip()
                from_node = nodes_by_id.get(from_id) or repository.get_node(conn, from_id)
                to_node = nodes_by_id.get(to_id) or repository.get_node(conn, to_id)
                validated_dist = validate_edge_distance(
                    edge_id,
                    float(row["distance_m"]),
                    from_node,
                    to_node,
                )

                stairs = _to_yes_no_unknown(row.get("stairs"))
                stair_count = _optional_int(row.get("stair_count") or row.get("steps"))
                if stairs == "unknown" and stair_count is not None:
                    stairs = "yes" if stair_count > 0 else "no"
                ramp = _to_yes_no_unknown(row.get("ramp"))
                surface, surface_score = _to_surface_and_score(
                    row.get("surface"), row.get("surface_score")
                )
                is_blocked, in_service = _parse_status_flags(
                    row.get("status"),
                    is_blocked=(
                        _to_yes_no_unknown(row.get("is_blocked")) == "yes"
                        if row.get("is_blocked") not in (None, "")
                        else None
                    ),
                    in_service=(
                        _to_yes_no_unknown(row.get("in_service")) != "no"
                        if row.get("in_service") not in (None, "")
                        else None
                    ),
                )
                waypoints = _normalize_waypoints(
                    row.get("waypoints_json") or row.get("waypoints")
                )
                base_record = {
                    "edge_id": edge_id,
                    "from_node": from_id,
                    "to_node": to_id,
                    "edge_type": _to_edge_type(
                        row.get("edge_type") or row.get("type"),
                        stairs=stairs,
                        ramp=ramp,
                    ),
                    "distance_m": validated_dist,
                    "stairs": stairs,
                    "stair_count": stair_count,
                    "ramp": ramp,
                    "slope_deg": _optional_float(row.get("slope_deg")),
                    "width_m": _optional_float(row.get("width_m")),
                    "surface": surface,
                    "surface_score": surface_score,
                    "kerb": _to_kerb(row.get("kerb")),
                    "covered": _to_covered(row.get("covered") or row.get("cover")),
                    "slippery_when_wet": _to_yes_no_unknown(row.get("slippery_when_wet")),
                    "obstacles": row.get("obstacles", "").strip() or None,
                    "shared_with_vehicles": _to_yes_no_unknown(
                        row.get("shared_with_vehicles")
                    )
                    == "yes",
                    "open_hours": _to_open_hours(
                        row.get("open_hours") or row.get("lift_hours"),
                        row.get("lift_open"),
                        row.get("lift_close"),
                    ),
                    "in_service": in_service,
                    "is_blocked": is_blocked,
                    "source": _to_source(row.get("source"), default="field_survey"),
                    "osm_ref": row.get("osm_ref", "").strip() or None,
                    "observed_date": (
                        row.get("observed_date") or row.get("survey_date") or ""
                    ).strip()
                    or None,
                    "verification_status": _to_verification_status(
                        raw_status=row.get("verification_status") or row.get("verified")
                    ),
                    "surveyor": row.get("surveyor", "").strip() or None,
                    "waypoints_json": json.dumps(waypoints) if waypoints else None,
                    "notes": row.get("notes", "").strip(),
                }
                repository.upsert_edge(conn, base_record)
                counts["edges"] += 1

                if (
                    bidirectional
                    and not edge_id.endswith("_REV")
                    and f"{edge_id}_REV" not in explicit_edge_ids
                ):
                    rev_record = dict(base_record)
                    rev_record["edge_id"] = f"{edge_id}_REV"
                    rev_record["from_node"] = to_id
                    rev_record["to_node"] = from_id
                    rev_record["waypoints_json"] = (
                        json.dumps(list(reversed(waypoints))) if waypoints else None
                    )
                    repository.upsert_edge(conn, rev_record)
                    counts["edges"] += 1

    conn.commit()
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Initialize IARS SQLite database.")
    parser.add_argument(
        "--db",
        default=Config.DATABASE_PATH,
        help="Target SQLite database path (default: instance/iars.db).",
    )
    parser.add_argument(
        "--json",
        dest="json_path",
        help="Import a sample_graph.json file.",
    )
    parser.add_argument(
        "--csv-dir",
        dest="csv_dir",
        help="Import buildings.csv, nodes.csv and edges.csv from a directory.",
    )
    parser.add_argument(
        "--directed-only",
        action="store_true",
        help="For CSV import, do not auto-generate reverse edges.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Clear existing buildings, nodes, edges and reports before importing.",
    )
    args = parser.parse_args(argv)

    conn = connect_db(args.db)
    try:
        apply_schema(conn)
        if args.reset:
            repository.clear_graph_data(conn, clear_reports=True)
        ensure_default_admin(conn, Config.ADMIN_USERNAME, Config.ADMIN_PASSWORD)
        if args.json_path:
            counts = import_sample_json(conn, args.json_path)
            print(f"Imported JSON into {args.db}: {counts}")
        elif args.csv_dir:
            counts = import_csv_dir(
                conn, args.csv_dir, bidirectional=not args.directed_only
            )
            print(f"Imported CSV directory into {args.db}: {counts}")
        else:
            default_sample = ROOT_DIR / "data" / "sample" / "sample_graph.json"
            if default_sample.exists():
                data = json.loads(default_sample.read_text(encoding="utf-8"))
                if data.get("nodes"):
                    counts = import_sample_json(conn, default_sample)
                    print(f"Initialized {args.db} with default sample graph: {counts}")
                    return 0
            print(f"Initialized empty schema in {args.db}.")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
