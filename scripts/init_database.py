"""Initialize the SQLite database and import campus graph data.

Supports both:
1. Member 1's sample JSON graph (`data/sample/sample_graph.json`).
2. Member 4's CSV tables (`buildings.csv`, `nodes.csv`, `edges.csv`).

Usage examples:
    python scripts/init_database.py --json data/sample/sample_graph.json
    python scripts/init_database.py --csv-dir data/samples/synthetic
"""

from __future__ import annotations

import argparse
import csv
import json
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

_SURFACE_MAP = {
    "smooth": "smooth_paved",
    "smooth_paved": "smooth_paved",
    "rough": "rough_paved",
    "rough_paved": "rough_paved",
    "tiles": "tiles",
    "gravel": "gravel",
    "grass": "grass",
    "dirt": "dirt",
    "unknown": "unknown",
}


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
    if text in ("yes", "partial", "no", "unknown"):
        return text
    if text in ("true", "1"):
        return "yes"
    if text in ("false", "0"):
        return "no"
    return "unknown"


def _to_surface(value: Any) -> str:
    if not value:
        return "unknown"
    return _SURFACE_MAP.get(str(value).strip().lower(), "unknown")


def _to_verification_status(raw_status: Any = None, verified_flag: Any = None) -> str:
    if raw_status:
        text = str(raw_status).strip().lower()
        if text in ("verified", "unverified", "disputed"):
            return text
    if isinstance(verified_flag, bool):
        return "verified" if verified_flag else "unverified"
    return "unverified"


def _optional_float(value: Any) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    return float(value)


def _optional_int(value: Any) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    return int(float(value))


def import_sample_json(
    conn,
    json_path: str | Path,
) -> dict[str, int]:
    """Import Member 1's sample_graph.json into SQLite."""
    payload = json.loads(Path(json_path).read_text(encoding="utf-8"))
    meta = payload.get("meta", {})
    nodes = payload.get("nodes", [])
    edges = payload.get("edges", [])
    bidirectional = meta.get("edges_are") == "bidirectional"

    # Ensure referenced building frames exist before inserting nodes
    building_entrances: dict[str, list[str]] = {}
    for node in nodes:
        b_id = node.get("building")
        if b_id:
            building_entrances.setdefault(b_id, []).append(node["id"])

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

    for node in nodes:
        node_type = node.get("type", "junction")
        if node_type not in ("building", "entrance", "junction"):
            node_type = "junction"
        repository.upsert_node(
            conn,
            {
                "node_id": node["id"],
                "name": node.get("name", node["id"]),
                "node_type": node_type,
                "building_id": node.get("building"),
                "level": int(node.get("level", 0)),
                "lat": float(node["lat"]),
                "lon": float(node["lon"]),
                "source": "field_survey" if node.get("coords") == "measured" else "synthetic",
                "observed_date": meta.get("created"),
                "verification_status": (
                    "verified" if node.get("coords") == "measured" else "unverified"
                ),
                "notes": node.get("notes", ""),
            },
        )

    edges_inserted = 0
    for edge in edges:
        base_record = {
            "edge_id": edge["id"],
            "from_node": edge["from"],
            "to_node": edge["to"],
            "distance_m": float(edge["distance_m"]),
            "stairs": _to_yes_no_unknown(edge.get("stairs")),
            "stair_count": _optional_int(edge.get("steps")),
            "ramp": _to_yes_no_unknown(edge.get("ramp")),
            "slope_deg": _optional_float(edge.get("slope_deg")),
            "width_m": _optional_float(edge.get("width_m")),
            "surface": _to_surface(edge.get("surface")),
            "covered": _to_covered(edge.get("covered")),
            "obstacles": edge.get("obstacles"),
            "shared_with_vehicles": bool(edge.get("shared_with_vehicles", False)),
            "open_hours": edge.get("open_hours"),
            "in_service": bool(edge.get("in_service", True)),
            "is_blocked": False,
            "source": "synthetic",
            "observed_date": edge.get("survey_date") or meta.get("created"),
            "verification_status": _to_verification_status(
                verified_flag=edge.get("verified")
            ),
            "notes": edge.get("notes", ""),
        }
        repository.upsert_edge(conn, base_record)
        edges_inserted += 1

        if bidirectional:
            rev_record = dict(base_record)
            rev_record["edge_id"] = f"{edge['id']}_REV"
            rev_record["from_node"] = edge["to"]
            rev_record["to_node"] = edge["from"]
            repository.upsert_edge(conn, rev_record)
            edges_inserted += 1

    conn.commit()
    return {
        "buildings": len(building_entrances),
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
                        "description": row.get("notes", "").strip(),
                        "entrance_node_ids": row.get("entrance_node_ids", "").strip(),
                        "lift_available": _to_yes_no_unknown(row.get("lift_available")),
                        "lift_open": row.get("lift_open", "").strip() or None,
                        "lift_close": row.get("lift_close", "").strip() or None,
                        "lift_days": row.get("lift_days", "").strip() or "daily",
                        "ramp_locations": row.get("ramp_locations", "").strip(),
                        "source": row.get("source", "field_survey").strip() or "field_survey",
                        "observed_date": row.get("observed_date", "").strip() or None,
                        "verification_status": _to_verification_status(
                            raw_status=row.get("verification_status")
                        ),
                        "notes": row.get("notes", "").strip(),
                    },
                )
                counts["buildings"] += 1

    nodes_file = directory / "nodes.csv"
    if nodes_file.exists():
        with nodes_file.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                repository.upsert_node(
                    conn,
                    {
                        "node_id": row["node_id"].strip(),
                        "name": row.get("name", "").strip() or row["node_id"].strip(),
                        "node_type": row["node_type"].strip(),
                        "building_id": row.get("building_id", "").strip() or None,
                        "level": _optional_int(row.get("level")) or 0,
                        "lat": float(row["lat"]),
                        "lon": float(row["lon"]),
                        "source": row.get("source", "field_survey").strip() or "field_survey",
                        "osm_ref": row.get("osm_ref", "").strip() or None,
                        "observed_date": row.get("observed_date", "").strip() or None,
                        "verification_status": _to_verification_status(
                            raw_status=row.get("verification_status")
                        ),
                        "notes": row.get("notes", "").strip(),
                    },
                )
                counts["nodes"] += 1

    edges_file = directory / "edges.csv"
    if edges_file.exists():
        with edges_file.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                base_record = {
                    "edge_id": row["edge_id"].strip(),
                    "from_node": row["from_node"].strip(),
                    "to_node": row["to_node"].strip(),
                    "distance_m": float(row["distance_m"]),
                    "stairs": _to_yes_no_unknown(row.get("stairs")),
                    "stair_count": _optional_int(row.get("stair_count")),
                    "ramp": _to_yes_no_unknown(row.get("ramp")),
                    "slope_deg": _optional_float(row.get("slope_deg")),
                    "width_m": _optional_float(row.get("width_m")),
                    "surface": _to_surface(row.get("surface")),
                    "covered": _to_covered(row.get("covered")),
                    "obstacles": row.get("obstacles", "").strip() or None,
                    "source": row.get("source", "field_survey").strip() or "field_survey",
                    "osm_ref": row.get("osm_ref", "").strip() or None,
                    "observed_date": row.get("observed_date", "").strip() or None,
                    "verification_status": _to_verification_status(
                        raw_status=row.get("verification_status")
                    ),
                    "surveyor": row.get("surveyor", "").strip() or None,
                    "notes": row.get("notes", "").strip(),
                }
                repository.upsert_edge(conn, base_record)
                counts["edges"] += 1

                if bidirectional:
                    rev_record = dict(base_record)
                    rev_record["edge_id"] = f"{base_record['edge_id']}_REV"
                    rev_record["from_node"] = base_record["to_node"]
                    rev_record["to_node"] = base_record["from_node"]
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
    args = parser.parse_args(argv)

    conn = connect_db(args.db)
    try:
        apply_schema(conn)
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
