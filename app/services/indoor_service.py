"""2D indoor navigation metadata, catalog builder, and route floor segmentation.

Kept strictly modular so indoor prototype support does not alter core outdoor
cognitive routing (`app/cognitive/`). Indoor nodes share their building's WGS84
reference coordinates (`lat`, `lon`) for admissible A* heuristics while using
pixel coordinates (`indoor_x`, `indoor_y`) on 2D floorplan images (`L.CRS.Simple`).
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from app.database import repository

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
POI_DATA_FILES: dict[str, Path] = {
    "N28A": STATIC_DIR / "data" / "n28a_indoor_nodes.json",
}

#: Static 2D floorplan definitions and real UTM OSM building footprints for N28 & N28A.
INDOOR_BUILDINGS: dict[str, dict[str, Any]] = {
    "N28": {
        "building_id": "N28",
        "name": "N28",
        "title": "Block N28 · Faculty of Computing",
        "default_level": 1,
        "reference_position": [1.563941, 103.638064],
        "entrance_anchors": [
            {
                "node_id": "N28_ENT",
                "level": 1,
                "indoor_x": 1015.0,
                "indoor_y": 355.0,
            },
            {
                "node_id": "N28_BRIDGE",
                "level": 1,
                "indoor_x": 480.0,
                "indoor_y": 352.0,
            },
        ],
        "image_width": 1344,
        "image_height": 756,
        "floors": [
            {
                "level": lvl,
                "label": f"Aras {lvl}",
                "short_label": f"L{lvl}",
                "image_url": f"/static/img/floorplans/n28_aras{lvl}.png",
                "width": 1344,
                "height": 756,
            }
            for lvl in range(1, 6)
        ],
        # Real OpenStreetMap footprint (way 840401384: N28, School Of Computing)
        "geofence": [
            [1.56457, 103.637501],
            [1.564359, 103.637687],
            [1.564297, 103.637617],
            [1.564266, 103.637582],
            [1.564191, 103.637648],
            [1.564342, 103.63782],
            [1.564303, 103.637853],
            [1.564268, 103.637814],
            [1.564162, 103.637908],
            [1.56407, 103.637804],
            [1.563981, 103.637882],
            [1.563977, 103.637974],
            [1.564038, 103.637978],
            [1.564036, 103.638019],
            [1.564007, 103.638089],
            [1.563948, 103.638165],
            [1.564073, 103.638172],
            [1.5641, 103.638201],
            [1.563973, 103.638319],
            [1.563869, 103.638207],
            [1.563789, 103.638282],
            [1.563873, 103.638373],
            [1.563666, 103.638566],
            [1.563732, 103.638638],
            [1.563939, 103.638445],
            [1.563869, 103.638664],
            [1.563999, 103.638706],
            [1.564055, 103.638531],
            [1.564054, 103.638445],
            [1.564106, 103.638444],
            [1.564309, 103.638289],
            [1.564351, 103.638233],
            [1.564285, 103.638142],
            [1.564232, 103.638181],
            [1.564183, 103.638113],
            [1.564185, 103.638033],
            [1.564242, 103.637978],
            [1.56427, 103.638011],
            [1.564376, 103.637919],
            [1.5644, 103.637855],
            [1.564626, 103.637824],
            [1.564615, 103.637737],
            [1.564419, 103.637764],
            [1.564634, 103.637574],
            [1.56457, 103.637501],
        ],
    },
    "N28A": {
        "building_id": "N28A",
        "name": "N28A",
        "title": "Block N28A · Faculty of Computing",
        "default_level": 1,
        "reference_position": [1.564727, 103.637297],
        "entrance_anchors": [
            {
                "node_id": "N28A_ENT",
                "level": 1,
                "indoor_x": 673.0,
                "indoor_y": 150.0,
            },
            {
                "node_id": "N28A_L2",
                "level": 2,
                "indoor_x": 1003.0,
                "indoor_y": 247.0,
            },
        ],
        "image_width": 1152,
        "image_height": 864,
        "floors": [
            {
                "level": lvl,
                "label": f"Aras {lvl}",
                "short_label": f"L{lvl}",
                "image_url": f"/static/img/floorplans/n28a_aras{lvl}.png",
                "width": 1152,
                "height": 864,
            }
            for lvl in range(1, 6)
        ],
        # Real OpenStreetMap footprint (way 446796239: N28A, School Of Computing)
        "geofence": [
            [1.5647, 103.637627],
            [1.564715, 103.63773],
            [1.565171, 103.637664],
            [1.565146, 103.637487],
            [1.565062, 103.637499],
            [1.564997, 103.637046],
            [1.564925, 103.637056],
            [1.564914, 103.636974],
            [1.564687, 103.637006],
            [1.564738, 103.637364],
            [1.564676, 103.637459],
            [1.5647, 103.637627],
        ],
    },
}


def load_indoor_poi_directory(building_id: str) -> dict[str, Any] | None:
    """Load surveyed indoor room/facility POI directory for a supported building.

    Returns ``None`` if ``building_id`` is not a recognized indoor building.
    For recognized buildings without a surveyed POI file yet (e.g. N28), returns
    an empty directory structure so the frontend degrades gracefully.
    """
    norm = normalize_building_id(building_id)
    if norm is None:
        return None

    data_path = POI_DATA_FILES.get(norm)
    meta = INDOOR_BUILDINGS[norm]
    if data_path and data_path.exists():
        payload = json.loads(data_path.read_text(encoding="utf-8"))
        nodes = list(payload.get("nodes") or [])
        per_floor = {
            f"Aras {lvl}": sum(1 for n in nodes if int(n.get("level") or 0) == lvl)
            for lvl in range(1, 6)
        }
        return {
            "schema": payload.get("schema", "utm-iars-indoor-poi-v1"),
            "building_id": norm,
            "building_name": payload.get("building_name") or meta["title"],
            "image_dimensions": {
                "width": int(meta["image_width"]),
                "height": int(meta["image_height"]),
            },
            "interactive_only": True,
            "summary": {
                "total_nodes": len(nodes),
                "verified_nodes": sum(
                    1 for n in nodes if n.get("verification_status") == "verified"
                ),
                "per_floor": per_floor,
            },
            "nodes": nodes,
        }

    return {
        "schema": "utm-iars-indoor-poi-v1",
        "building_id": norm,
        "building_name": meta["title"],
        "image_dimensions": {
            "width": int(meta["image_width"]),
            "height": int(meta["image_height"]),
        },
        "interactive_only": True,
        "summary": {
            "total_nodes": 0,
            "verified_nodes": 0,
            "per_floor": {f"Aras {lvl}": 0 for lvl in range(1, 6)},
        },
        "nodes": [],
    }


def normalize_building_id(building_id: str | None) -> str | None:
    """Return canonical uppercase indoor building ID ('N28' or 'N28A') if supported."""
    if not building_id:
        return None
    upper = str(building_id).strip().upper()
    return upper if upper in INDOOR_BUILDINGS else None


def get_building_reference_coords(building_id: str | None) -> tuple[float, float] | None:
    """Return default (lat, lon) for an indoor building when survey rows omit WGS84 coords."""
    b_id = normalize_building_id(building_id)
    if b_id is None:
        return None
    pos = INDOOR_BUILDINGS[b_id]["reference_position"]
    return float(pos[0]), float(pos[1])


def floor_label_for(building_id: str | None, level: int) -> str:
    """Return human-readable floor label (e.g. 'Aras 3') for a building and level."""
    b_id = normalize_building_id(building_id)
    if b_id is not None:
        for fl in INDOOR_BUILDINGS[b_id]["floors"]:
            if int(fl["level"]) == int(level):
                return str(fl["label"])
    return f"Aras {level}" if level > 0 else "Ground"


def get_default_entrance_indoor_coords(
    node_id: str | None,
    building_id: str | None = None,
) -> tuple[str, int, float, float] | None:
    """Return (building_id, level, indoor_x, indoor_y) if node_id is a known building entrance/portal."""
    if not node_id:
        return None
    clean_nid = str(node_id).strip().upper()
    for b_id, meta in INDOOR_BUILDINGS.items():
        if building_id and normalize_building_id(building_id) not in (None, b_id):
            continue
        for anchor in meta.get("entrance_anchors", []):
            if clean_nid == str(anchor["node_id"]).upper():
                return (
                    b_id,
                    int(anchor["level"]),
                    float(anchor["indoor_x"]),
                    float(anchor["indoor_y"]),
                )
    return None


def resolve_node_indoor_coords(
    node: dict[str, Any] | None,
) -> tuple[str, int, float, float] | None:
    """Resolve (building_id, level, indoor_x, indoor_y) for an indoor or shared-entrance node."""
    if not node:
        return None
    b_id = normalize_building_id(node.get("building_id"))
    if node.get("indoor_x") is not None and node.get("indoor_y") is not None and b_id:
        lvl = int(node.get("level") or INDOOR_BUILDINGS[b_id]["default_level"])
        return (b_id, lvl, float(node["indoor_x"]), float(node["indoor_y"]))
    return get_default_entrance_indoor_coords(node.get("node_id"), node.get("building_id"))


def has_indoor_coords(node: dict[str, Any] | None) -> bool:
    """True when a node carries (or anchors to) 2D floorplan pixel coordinates."""
    return resolve_node_indoor_coords(node) is not None


def classify_indoor_node_role(
    node: dict[str, Any],
    connected_edge_types: set[str] | None = None,
) -> str:
    """Infer functional indoor role ('lift', 'stairs', 'ramp', 'entrance', 'room', 'junction')."""
    edge_types = {t.lower() for t in (connected_edge_types or set())}
    node_type = str(node.get("node_type") or "").strip().lower()
    raw_notes = str(node.get("notes") or "")

    # Honor explicit structured POI category metadata (e.g. "[category=lab; ...]") before
    # falling back to keyword matching so room descriptions mentioning "lift nearby" stay rooms.
    if "[category=" in raw_notes.lower() or "; category=" in raw_notes.lower():
        lower_notes = raw_notes.lower()
        for explicit_cat, mapped_role in (
            ("category=entrance", "entrance"),
            ("category=lift", "lift"),
            ("category=stairs", "stairs"),
            ("category=ramp", "ramp"),
            ("category=lab", "room"),
            ("category=lecture", "room"),
            ("category=office", "room"),
            ("category=facility", "room"),
            ("category=toilet", "room"),
            ("category=room", "room"),
        ):
            if explicit_cat in lower_notes:
                return mapped_role

    text = f"{node.get('node_id', '')} {node.get('name', '')} {raw_notes}".lower()

    if node_type == "entrance" or "bridge" in edge_types or "bridge" in text:
        return "entrance"
    if "lift" in edge_types or "lift" in text or "elevator" in text or "lif" in text.split():
        return "lift"
    if "stairs" in edge_types or "stair" in text or "tangga" in text:
        return "stairs"
    if "ramp" in edge_types or "ramp" in text:
        return "ramp"
    if node_type in ("building", "level"):
        return "room"
    return "junction"


def _is_selectable_indoor_node(node: dict[str, Any]) -> bool:
    """Return True if an indoor node should be selectable as a start/destination."""
    if node.get("node_type") != "junction":
        return True
    name = str(node.get("name") or "").strip()
    node_id = str(node.get("node_id") or "").strip()
    return bool(name) and name != node_id


def get_indoor_catalog(conn: sqlite3.Connection) -> dict[str, Any]:
    """Build the 2D indoor catalog for all indoor-enabled buildings and floors."""
    nodes = repository.list_nodes(conn)
    edges = repository.list_edges(conn, include_blocked=True)
    nodes_by_id = {n["node_id"]: n for n in nodes}

    edge_types_by_node: dict[str, set[str]] = {}
    connected_levels_by_node: dict[str, set[int]] = {}
    for edge in edges:
        etype = str(edge.get("edge_type") or "walkway").strip().lower()
        src_id, dst_id = edge["from_node"], edge["to_node"]
        edge_types_by_node.setdefault(src_id, set()).add(etype)
        edge_types_by_node.setdefault(dst_id, set()).add(etype)
        src_node = nodes_by_id.get(src_id)
        dst_node = nodes_by_id.get(dst_id)
        if (
            src_node
            and dst_node
            and normalize_building_id(src_node.get("building_id"))
            == normalize_building_id(dst_node.get("building_id"))
            and int(src_node.get("level", 0)) != int(dst_node.get("level", 0))
        ):
            connected_levels_by_node.setdefault(src_id, set()).add(int(dst_node["level"]))

    buildings_out: list[dict[str, Any]] = []
    for b_id, meta in INDOOR_BUILDINGS.items():
        resolved_nodes: list[tuple[dict[str, Any], int, float, float]] = []
        for n in nodes:
            coords = resolve_node_indoor_coords(n)
            if coords is not None and coords[0] == b_id:
                resolved_nodes.append((n, coords[1], coords[2], coords[3]))

        anchor_ids = {
            str(a["node_id"]).upper() for a in meta.get("entrance_anchors", [])
        }
        interior_nodes = [
            n
            for (n, _, _, _) in resolved_nodes
            if str(n.get("node_type", "")).lower() != "entrance"
            and str(n.get("node_id", "")).upper() not in anchor_ids
        ]
        entrance_node_ids = [
            n["node_id"]
            for (n, _, _, _) in resolved_nodes
            if str(n.get("node_type", "")).lower() == "entrance"
            or str(n.get("node_id", "")).upper() in anchor_ids
        ]
        resolved_by_id = {
            n["node_id"]: (n, lvl, ix, iy) for (n, lvl, ix, iy) in resolved_nodes
        }

        floors_out: list[dict[str, Any]] = []
        seen_edge_pairs: set[tuple[str, str, int]] = set()
        for fl in meta["floors"]:
            lvl = int(fl["level"])
            fl_nodes = [
                {
                    "node_id": n["node_id"],
                    "name": n["name"],
                    "node_type": n["node_type"],
                    "role": classify_indoor_node_role(n, edge_types_by_node.get(n["node_id"])),
                    "building_id": b_id,
                    "level": lvl,
                    "indoor_x": ix,
                    "indoor_y": iy,
                    "position": [float(n["lat"]), float(n["lon"])],
                    "verification_status": n["verification_status"],
                    "selectable": _is_selectable_indoor_node(n),
                    "connects_to_levels": sorted(connected_levels_by_node.get(n["node_id"], set())),
                    "notes": n.get("notes") or "",
                }
                for (n, n_lvl, ix, iy) in resolved_nodes
                if n_lvl == lvl
            ]

            fl_edges: list[dict[str, Any]] = []
            for edge in edges:
                src_info = resolved_by_id.get(edge["from_node"])
                dst_info = resolved_by_id.get(edge["to_node"])
                if not (src_info and dst_info):
                    continue
                src, src_lvl, sx, sy = src_info
                dst, dst_lvl, dx, dy = dst_info
                if src_lvl != lvl or dst_lvl != lvl:
                    continue
                pair_key = (min(src["node_id"], dst["node_id"]), max(src["node_id"], dst["node_id"]), lvl)
                if pair_key in seen_edge_pairs:
                    continue
                seen_edge_pairs.add(pair_key)
                fl_edges.append(
                    {
                        "edge_id": edge["edge_id"],
                        "from_node": src["node_id"],
                        "to_node": dst["node_id"],
                        "edge_type": edge.get("edge_type", "corridor"),
                        "distance_m": float(edge["distance_m"]),
                        "from_indoor": [sx, sy],
                        "to_indoor": [dx, dy],
                        "is_blocked": bool(edge.get("is_blocked")),
                        "in_service": bool(edge.get("in_service", 1)),
                    }
                )

            floors_out.append(
                {
                    **fl,
                    "nodes": fl_nodes,
                    "edges": fl_edges,
                }
            )

        buildings_out.append(
            {
                "building_id": b_id,
                "name": meta["name"],
                "title": meta["title"],
                "default_level": meta["default_level"],
                "entrance_node_id": meta["entrance_anchors"][0]["node_id"],
                "entrance_node_ids": entrance_node_ids,
                "reference_position": meta["reference_position"],
                "image_width": meta["image_width"],
                "image_height": meta["image_height"],
                "geofence": meta["geofence"],
                "survey_pending": len(interior_nodes) == 0,
                "indoor_node_count": len(resolved_nodes),
                "interior_node_count": len(interior_nodes),
                "floors": floors_out,
            }
        )

    return {"buildings": buildings_out}


def _describe_vertical_via(edge: dict[str, Any]) -> str:
    etype = str(edge.get("edge_type") or "").strip().lower()
    if etype == "lift":
        return "lift"
    if etype == "stairs" or edge.get("stairs") == "yes" or (edge.get("stair_count") or 0) > 0:
        return "stairs"
    if etype == "ramp" or edge.get("ramp") == "yes":
        return "ramp"
    return "connector"


def build_indoor_route_breakdown(
    route_result: dict[str, Any],
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute indoor/outdoor floor segments and lift/stair floor transitions for a route."""
    if not route_result.get("reachable"):
        return {
            "has_indoor": False,
            "involved_buildings": [],
            "segments": [],
            "floor_transitions": [],
            "building_transitions": [],
        }

    node_ids: list[str] = list(route_result.get("node_ids") or [])
    edge_ids: list[str] = list(route_result.get("edge_ids") or [])
    if not node_ids:
        return {
            "has_indoor": False,
            "involved_buildings": [],
            "segments": [],
            "floor_transitions": [],
            "building_transitions": [],
        }

    nodes_by_id = {n["node_id"]: n for n in nodes}
    edges_by_id = {e["edge_id"]: e for e in edges}

    def indoor_info(nid: str) -> tuple[str, int, float, float] | None:
        return resolve_node_indoor_coords(nodes_by_id.get(nid))

    known_portal_ids = {
        str(a["node_id"]).upper()
        for meta in INDOOR_BUILDINGS.values()
        for a in meta.get("entrance_anchors", [])
    }

    def is_interior_node(nid: str) -> bool:
        n = nodes_by_id.get(nid)
        return bool(
            n
            and indoor_info(nid) is not None
            and str(n.get("node_type", "")).lower() != "entrance"
            and str(nid).upper() not in known_portal_ids
        )

    segments: list[dict[str, Any]] = []
    if len(node_ids) == 1:
        only_nid = node_ids[0]
        only_n = nodes_by_id.get(only_nid)
        if only_n:
            info = indoor_info(only_nid)
            if info and is_interior_node(only_nid):
                b_id, lvl, ix, iy = info
                segments.append(
                    {
                        "mode": "indoor",
                        "building_id": b_id,
                        "level": lvl,
                        "floor_label": floor_label_for(b_id, lvl),
                        "node_ids": [only_nid],
                        "edge_ids": [],
                        "distance_m": 0.0,
                        "leaflet_points": [[float(only_n["lat"]), float(only_n["lon"])]],
                        "indoor_points": [[ix, iy]],
                    }
                )
            else:
                segments.append(
                    {
                        "mode": "outdoor",
                        "building_id": None,
                        "level": 0,
                        "floor_label": "Outdoor",
                        "node_ids": [only_nid],
                        "edge_ids": [],
                        "distance_m": 0.0,
                        "leaflet_points": [[float(only_n["lat"]), float(only_n["lon"])]],
                        "indoor_points": [],
                    }
                )

    for idx, eid in enumerate(edge_ids):
        if idx + 1 >= len(node_ids):
            break
        u_id = node_ids[idx]
        v_id = node_ids[idx + 1]
        u = nodes_by_id.get(u_id)
        v = nodes_by_id.get(v_id)
        edge = edges_by_id.get(eid)
        if not (u and v and edge):
            continue

        u_info = indoor_info(u_id)
        v_info = indoor_info(v_id)
        etype = str(edge.get("edge_type") or "walkway").strip().lower()
        dist = float(edge["distance_m"])

        # Vertical connector between two floors of the same indoor building
        if u_info and v_info and u_info[0] == v_info[0] and u_info[1] != v_info[1]:
            b_id = u_info[0]
            # Ensure departure floor has a segment anchored at u if not already open
            if not (
                segments
                and segments[-1]["mode"] == "indoor"
                and segments[-1]["building_id"] == b_id
                and segments[-1]["level"] == u_info[1]
            ):
                segments.append(
                    {
                        "mode": "indoor",
                        "building_id": b_id,
                        "level": u_info[1],
                        "floor_label": floor_label_for(b_id, u_info[1]),
                        "node_ids": [u_id],
                        "edge_ids": [],
                        "distance_m": 0.0,
                        "leaflet_points": [[float(u["lat"]), float(u["lon"])]],
                        "indoor_points": [[u_info[2], u_info[3]]],
                    }
                )
            # Open arrival floor segment anchored at v
            segments.append(
                {
                    "mode": "indoor",
                    "building_id": b_id,
                    "level": v_info[1],
                    "floor_label": floor_label_for(b_id, v_info[1]),
                    "node_ids": [v_id],
                    "edge_ids": [],
                    "distance_m": 0.0,
                    "leaflet_points": [[float(v["lat"]), float(v["lon"])]],
                    "indoor_points": [[v_info[2], v_info[3]]],
                }
            )
            continue

        # Same-floor indoor traversal (including shared entrance <-> interior node!)
        is_same_floor_indoor = bool(
            u_info
            and v_info
            and u_info[0] == v_info[0]
            and u_info[1] == v_info[1]
            and (
                is_interior_node(u_id)
                or is_interior_node(v_id)
                or etype in ("corridor", "lift", "ramp")
            )
        )

        if is_same_floor_indoor and u_info and v_info:
            b_id, lvl = u_info[0], u_info[1]
            if (
                segments
                and segments[-1]["mode"] == "indoor"
                and segments[-1]["building_id"] == b_id
                and segments[-1]["level"] == lvl
            ):
                seg = segments[-1]
                seg["node_ids"].append(v_id)
                seg["edge_ids"].append(eid)
                seg["distance_m"] = round(seg["distance_m"] + dist, 1)
                seg["leaflet_points"].append([float(v["lat"]), float(v["lon"])])
                seg["indoor_points"].append([v_info[2], v_info[3]])
            else:
                segments.append(
                    {
                        "mode": "indoor",
                        "building_id": b_id,
                        "level": lvl,
                        "floor_label": floor_label_for(b_id, lvl),
                        "node_ids": [u_id, v_id],
                        "edge_ids": [eid],
                        "distance_m": round(dist, 1),
                        "leaflet_points": [
                            [float(u["lat"]), float(u["lon"])],
                            [float(v["lat"]), float(v["lon"])],
                        ],
                        "indoor_points": [
                            [u_info[2], u_info[3]],
                            [v_info[2], v_info[3]],
                        ],
                    }
                )
        else:
            if segments and segments[-1]["mode"] == "outdoor":
                seg = segments[-1]
                seg["node_ids"].append(v_id)
                seg["edge_ids"].append(eid)
                seg["distance_m"] = round(seg["distance_m"] + dist, 1)
                seg["leaflet_points"].append([float(v["lat"]), float(v["lon"])])
            else:
                segments.append(
                    {
                        "mode": "outdoor",
                        "building_id": None,
                        "level": 0,
                        "floor_label": "Outdoor",
                        "node_ids": [u_id, v_id],
                        "edge_ids": [eid],
                        "distance_m": round(dist, 1),
                        "leaflet_points": [
                            [float(u["lat"]), float(u["lon"])],
                            [float(v["lat"]), float(v["lon"])],
                        ],
                        "indoor_points": [],
                    }
                )

    for seg in segments:
        first_name = nodes_by_id.get(seg["node_ids"][0], {}).get("name", seg["node_ids"][0])
        last_name = nodes_by_id.get(seg["node_ids"][-1], {}).get("name", seg["node_ids"][-1])
        if seg["mode"] == "indoor":
            if first_name == last_name:
                seg["summary"] = f"Block {seg['building_id']} · {seg['floor_label']} ({first_name})"
            else:
                seg["summary"] = f"Block {seg['building_id']} · {seg['floor_label']}: {first_name} → {last_name}"
        else:
            seg["summary"] = f"Outdoor campus walkway: {first_name} → {last_name}"

    floor_transitions: list[dict[str, Any]] = []
    for idx, eid in enumerate(edge_ids):
        if idx + 1 >= len(node_ids):
            break
        edge = edges_by_id.get(eid)
        src = nodes_by_id.get(node_ids[idx])
        dst = nodes_by_id.get(node_ids[idx + 1])
        if not (edge and src and dst):
            continue
        src_b = normalize_building_id(src.get("building_id"))
        dst_b = normalize_building_id(dst.get("building_id"))
        src_lvl = int(src.get("level") or 0)
        dst_lvl = int(dst.get("level") or 0)
        if src_b and src_b == dst_b and src_lvl != dst_lvl and src_lvl >= 1 and dst_lvl >= 1:
            via = _describe_vertical_via(edge)
            direction = "up" if dst_lvl > src_lvl else "down"
            to_label = floor_label_for(dst_b, dst_lvl)
            from_label = floor_label_for(src_b, src_lvl)
            via_phrase = (
                "take the lift"
                if via == "lift"
                else ("take the stairs" if via == "stairs" else f"use the {via}")
            )
            floor_transitions.append(
                {
                    "edge_id": eid,
                    "edge_type": edge.get("edge_type", "walkway"),
                    "via": via,
                    "direction": direction,
                    "building_id": src_b,
                    "from_node": src["node_id"],
                    "from_node_name": src["name"],
                    "from_level": src_lvl,
                    "from_floor_label": from_label,
                    "to_node": dst["node_id"],
                    "to_node_name": dst["name"],
                    "to_level": dst_lvl,
                    "to_floor_label": to_label,
                    "at_indoor": (
                        [u_coord[2], u_coord[3]]
                        if (u_coord := resolve_node_indoor_coords(src)) is not None
                        else None
                    ),
                    "to_indoor": (
                        [v_coord[2], v_coord[3]]
                        if (v_coord := resolve_node_indoor_coords(dst)) is not None
                        else None
                    ),
                    "instruction": f"At {src['name']}, {via_phrase} {direction} to {to_label}.",
                }
            )

    building_transitions: list[dict[str, Any]] = []
    for idx in range(1, len(segments)):
        prev_seg = segments[idx - 1]
        curr_seg = segments[idx]
        if prev_seg["mode"] == "outdoor" and curr_seg["mode"] == "indoor":
            entry_nid = curr_seg["node_ids"][0]
            entry_name = nodes_by_id.get(entry_nid, {}).get("name", entry_nid)
            building_transitions.append(
                {
                    "type": "enter_building",
                    "building_id": curr_seg["building_id"],
                    "level": curr_seg["level"],
                    "floor_label": curr_seg["floor_label"],
                    "via_node_id": entry_nid,
                    "via_node_name": entry_name,
                    "instruction": (
                        f"Enter Block {curr_seg['building_id']} ({curr_seg['floor_label']}) "
                        f"at {entry_name}."
                    ),
                }
            )
        elif prev_seg["mode"] == "indoor" and curr_seg["mode"] == "outdoor":
            exit_nid = prev_seg["node_ids"][-1]
            exit_name = nodes_by_id.get(exit_nid, {}).get("name", exit_nid)
            building_transitions.append(
                {
                    "type": "exit_building",
                    "building_id": prev_seg["building_id"],
                    "level": prev_seg["level"],
                    "floor_label": prev_seg["floor_label"],
                    "via_node_id": exit_nid,
                    "via_node_name": exit_name,
                    "instruction": (
                        f"Exit Block {prev_seg['building_id']} via {exit_name} "
                        f"back to the outdoor walkway."
                    ),
                }
            )
        elif (
            prev_seg["mode"] == "indoor"
            and curr_seg["mode"] == "indoor"
            and prev_seg["building_id"] != curr_seg["building_id"]
        ):
            entry_nid = curr_seg["node_ids"][0]
            entry_name = nodes_by_id.get(entry_nid, {}).get("name", entry_nid)
            building_transitions.append(
                {
                    "type": "switch_building",
                    "from_building_id": prev_seg["building_id"],
                    "building_id": curr_seg["building_id"],
                    "level": curr_seg["level"],
                    "floor_label": curr_seg["floor_label"],
                    "via_node_id": entry_nid,
                    "via_node_name": entry_name,
                    "instruction": (
                        f"Cross from Block {prev_seg['building_id']} into "
                        f"Block {curr_seg['building_id']} ({curr_seg['floor_label']})."
                    ),
                }
            )

    involved_buildings: list[str] = []
    for seg in segments:
        if seg["mode"] == "indoor" and seg["building_id"] not in involved_buildings:
            involved_buildings.append(seg["building_id"])
    for tr in floor_transitions:
        if tr["building_id"] and tr["building_id"] not in involved_buildings:
            involved_buildings.append(tr["building_id"])

    return {
        "has_indoor": len(involved_buildings) > 0 or len(floor_transitions) > 0,
        "involved_buildings": involved_buildings,
        "segments": segments,
        "floor_transitions": floor_transitions,
        "building_transitions": building_transitions,
    }


def _expand_route_waypoints(
    route_result: dict[str, Any],
    nodes_by_id: dict[str, dict[str, Any]],
    edges_by_id: dict[str, dict[str, Any]],
) -> None:
    """Expand route `leaflet_points` and `geometry.coordinates` using edge `waypoints_json` if present."""
    if not route_result.get("reachable"):
        return
    node_ids: list[str] = list(route_result.get("node_ids") or [])
    edge_ids: list[str] = list(route_result.get("edge_ids") or [])
    if len(node_ids) < 2 or len(edge_ids) != len(node_ids) - 1:
        return

    has_any_waypoints = False
    leaflet_pts: list[list[float]] = []
    geojson_coords: list[list[float]] = []

    first_n = nodes_by_id.get(node_ids[0])
    if not first_n:
        return
    leaflet_pts.append([float(first_n["lat"]), float(first_n["lon"])])
    geojson_coords.append([float(first_n["lon"]), float(first_n["lat"])])

    for idx, eid in enumerate(edge_ids):
        edge = edges_by_id.get(eid)
        dst = nodes_by_id.get(node_ids[idx + 1])
        if not dst:
            continue
        raw_wp = edge.get("waypoints_json") if edge else None
        if raw_wp:
            try:
                wps = json.loads(raw_wp) if isinstance(raw_wp, str) else raw_wp
                if isinstance(wps, list):
                    for pt in wps:
                        if isinstance(pt, (list, tuple)) and len(pt) >= 2:
                            has_any_waypoints = True
                            lat_v, lon_v = float(pt[0]), float(pt[1])
                            leaflet_pts.append([lat_v, lon_v])
                            geojson_coords.append([lon_v, lat_v])
            except (ValueError, TypeError):
                pass
        leaflet_pts.append([float(dst["lat"]), float(dst["lon"])])
        geojson_coords.append([float(dst["lon"]), float(dst["lat"])])

    if has_any_waypoints:
        route_result["leaflet_points"] = leaflet_pts
        if isinstance(route_result.get("geometry"), dict):
            route_result["geometry"]["coordinates"] = geojson_coords


def attach_indoor_breakdown(
    route_result: dict[str, Any],
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> dict[str, Any]:
    """Attach additive `indoor` metadata and expand curved walkway polylines on a route response."""
    nodes_by_id = {n["node_id"]: n for n in nodes}
    edges_by_id = {e["edge_id"]: e for e in edges}
    _expand_route_waypoints(route_result, nodes_by_id, edges_by_id)
    route_result["indoor"] = build_indoor_route_breakdown(route_result, nodes, edges)
    alt = route_result.get("alternative_route")
    if isinstance(alt, dict):
        _expand_route_waypoints(alt, nodes_by_id, edges_by_id)
        alt["indoor"] = build_indoor_route_breakdown(alt, nodes, edges)
    return route_result
