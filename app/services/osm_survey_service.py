"""OpenStreetMap (OSM) outdoor field survey starter data, live fetch & DB export service.

Supports the dedicated `/survey` interactive OSM node & edge editor while keeping
core cognitive routing (`app/cognitive/`) and existing database tables untouched.
All OSM-derived candidates preserve ODbL 1.0 attribution (`osm_ref`, `source=osm`,
`verification_status=unverified`) and leave unmapped accessibility fields blank
(`unknown`) for physical on-site measurement.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.database import repository
from app.services.location_service import haversine_m
from app.services.validation import ValidationError

OSM_ATTRIBUTION = (
    "Contains data (c) OpenStreetMap contributors, licensed under ODbL 1.0 "
    "(https://www.openstreetmap.org/copyright)."
)

STARTER_DATA_PATH = (
    Path(__file__).resolve().parent.parent / "static" / "data" / "utm_osm_starter.json"
)

PEDESTRIAN_HIGHWAYS = {
    "footway",
    "path",
    "pedestrian",
    "steps",
    "corridor",
    "cycleway",
    "living_street",
    "track",
}
ROAD_HIGHWAYS = {"service", "residential", "unclassified", "tertiary", "tertiary_link"}

OSM_SURFACE_MAP: dict[str, str] = {
    "asphalt": "smooth_paved",
    "concrete": "smooth_paved",
    "paved": "smooth_paved",
    "paving_stones": "tiles",
    "tiles": "tiles",
    "sett": "rough_paved",
    "cobblestone": "rough_paved",
    "unpaved": "gravel",
    "gravel": "gravel",
    "fine_gravel": "gravel",
    "compacted": "gravel",
    "grass": "grass",
    "dirt": "dirt",
    "ground": "dirt",
    "earth": "dirt",
}

MAX_BBOX_SPAN_DEG = 0.015  # ~1.6 km guard to prevent oversized OSM queries


def load_osm_starter() -> dict[str, Any]:
    """Load the bundled UTM Skudai OSM study-zone starter graph & building footprints."""
    if not STARTER_DATA_PATH.exists():
        return {
            "meta": {
                "name": "UTM Skudai OSM Starter (fallback)",
                "attribution": OSM_ATTRIBUTION,
                "bbox_swne": [1.5618, 103.6365, 1.5655, 103.6408],
            },
            "buildings": {},
            "footprints": [],
            "nodes": [],
            "edges": [],
        }
    return json.loads(STARTER_DATA_PATH.read_text(encoding="utf-8"))


def _parse_incline_deg(raw: str | None) -> str:
    """Convert numeric OSM `incline` tag (% or deg) to absolute degrees string, else ''."""
    if not raw:
        return ""
    match = re.fullmatch(r"\s*[-+]?(\d+(?:\.\d+)?)\s*(%|°|deg)?\s*", str(raw))
    if not match:
        return ""
    val = float(match.group(1))
    unit = match.group(2)
    deg = val if unit in ("°", "deg") else math.degrees(math.atan(val / 100.0))
    return f"{round(abs(deg), 1)}"


def _parse_width_m(raw: str | None) -> str:
    if not raw:
        return ""
    match = re.match(r"\s*(\d+(?:\.\d+)?)", str(raw))
    if not match:
        return ""
    val = float(match.group(1))
    if 0.3 <= val <= 50.0:
        return f"{round(val, 2)}"
    return ""


def _parse_kerb(raw: str | None) -> str:
    if not raw:
        return ""
    text = str(raw).strip().lower()
    if text in ("no", "flush"):
        return "none"
    if text in ("lowered", "rolled", "cut"):
        return "cut"
    if text in ("raised", "regular", "uncut", "yes"):
        return "uncut"
    return ""


def convert_osm_elements_to_graph(
    data: dict[str, Any],
    *,
    observed_date: str | None = None,
    include_roads: bool = True,
) -> dict[str, Any]:
    """Convert raw OpenStreetMap JSON (Overpass or OSM 0.6) to editable survey graph.

    Preserves intermediate OSM way nodes as curved `waypoints` (`[[lat, lon], ...]`),
    keeps exact `osm_ref` provenance, and leaves unmapped accessibility attributes blank
    so surveyors never confuse assumptions with verified on-site measurements.
    """
    today = observed_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    elements = data.get("elements") or []

    allowed_highways = set(PEDESTRIAN_HIGHWAYS)
    if include_roads:
        allowed_highways |= ROAD_HIGHWAYS

    osm_nodes: dict[int, dict[str, Any]] = {
        int(e["id"]): e
        for e in elements
        if e.get("type") == "node" and "lat" in e and "lon" in e
    }
    walk_ways = [
        e
        for e in elements
        if e.get("type") == "way"
        and (e.get("tags") or {}).get("highway") in allowed_highways
        and len(e.get("nodes") or []) >= 2
    ]

    # Graph intersection/endpoint/entrance nodes; remaining way points become curved waypoints
    node_use = Counter(nid for w in walk_ways for nid in set(w["nodes"]))
    keep_ids: set[int] = set()
    for w in walk_ways:
        refs = w["nodes"]
        keep_ids.add(refs[0])
        keep_ids.add(refs[-1])
    keep_ids |= {nid for nid, count in node_use.items() if count >= 2}
    keep_ids |= {
        nid
        for nid in node_use
        if "entrance" in (osm_nodes.get(nid, {}).get("tags") or {})
    }

    graph_nodes: list[dict[str, Any]] = []
    for nid in sorted(keep_ids):
        raw_n = osm_nodes.get(nid)
        if raw_n is None:
            continue
        tags = raw_n.get("tags") or {}
        is_ent = "entrance" in tags
        label = str(tags.get("name") or "").strip()
        node_id = f"OSM{nid}"
        graph_nodes.append(
            {
                "node_id": node_id,
                "name": label or node_id,
                "node_type": "entrance" if is_ent else "junction",
                "role": "entrance" if is_ent else "junction",
                "selectable": bool(is_ent or label),
                "is_portal": False,
                "building_id": "",
                "level": 0,
                "lat": round(float(raw_n["lat"]), 6),
                "lon": round(float(raw_n["lon"]), 6),
                "indoor_x": None,
                "indoor_y": None,
                "source": "osm",
                "osm_ref": f"node/{nid}",
                "observed_date": today,
                "verification_status": "unverified",
                "notes": (
                    f"OSM entrance={tags.get('entrance')}"
                    if is_ent
                    else (f"OSM kerb={tags.get('kerb')}" if "kerb" in tags else "")
                ),
            }
        )

    graph_edges: list[dict[str, Any]] = []
    for w in walk_ways:
        tags = w.get("tags") or {}
        refs = w["nodes"]
        cuts = [i for i, r in enumerate(refs) if r in keep_ids]
        hw = str(tags.get("highway") or "footway")
        is_steps = hw == "steps"
        is_road = hw in ROAD_HIGHWAYS
        is_bridge = tags.get("bridge") == "yes"
        is_covered = (
            tags.get("covered") == "yes"
            or tags.get("tunnel") == "building_passage"
            or tags.get("indoor") == "yes"
        )
        edge_type = (
            "stairs"
            if is_steps
            else (
                "bridge"
                if is_bridge
                else ("road" if is_road else ("corridor" if hw == "corridor" else "walkway"))
            )
        )
        note_parts = [f"OSM highway={hw}"]
        if tags.get("name"):
            note_parts.append(str(tags["name"]))
        if tags.get("wheelchair"):
            note_parts.append(f"wheelchair={tags['wheelchair']}")
        if tags.get("foot"):
            note_parts.append(f"foot={tags['foot']}")

        seg_index = 0
        for a_idx, b_idx in zip(cuts, cuts[1:]):
            seg_nodes = [osm_nodes[r] for r in refs[a_idx : b_idx + 1] if r in osm_nodes]
            if len(seg_nodes) < 2:
                continue
            from_ref = refs[a_idx]
            to_ref = refs[b_idx]
            if from_ref == to_ref:
                continue
            seg_index += 1
            dist_m = sum(
                haversine_m(p["lat"], p["lon"], q["lat"], q["lon"])
                for p, q in zip(seg_nodes, seg_nodes[1:])
            )
            straight_m = haversine_m(
                seg_nodes[0]["lat"],
                seg_nodes[0]["lon"],
                seg_nodes[-1]["lat"],
                seg_nodes[-1]["lon"],
            )
            safe_dist = round(max(0.5, dist_m, straight_m), 1)
            waypoints = [
                [round(float(pt["lat"]), 6), round(float(pt["lon"]), 6)]
                for pt in seg_nodes[1:-1]
            ]

            step_count_raw = str(tags.get("step_count") or "").strip()
            stair_count = step_count_raw if step_count_raw.isdigit() else ""

            graph_edges.append(
                {
                    "edge_id": f"OSM_W{w['id']}_{seg_index}",
                    "from_node": f"OSM{from_ref}",
                    "to_node": f"OSM{to_ref}",
                    "edge_type": edge_type,
                    "distance_m": safe_dist,
                    "stairs": "yes" if is_steps else "",
                    "stair_count": stair_count,
                    "ramp": "yes" if tags.get("ramp") == "yes" else "",
                    "slope_deg": _parse_incline_deg(tags.get("incline")),
                    "width_m": _parse_width_m(tags.get("width")),
                    "surface": OSM_SURFACE_MAP.get(
                        str(tags.get("surface") or "").strip().lower(), ""
                    ),
                    "kerb": _parse_kerb(tags.get("kerb")),
                    "covered": "yes" if is_covered else "",
                    "slippery_when_wet": "",
                    "obstacles": "",
                    "shared_with_vehicles": "yes" if is_road else "no",
                    "open_hours": "",
                    "in_service": "yes",
                    "is_blocked": "no",
                    "source": "osm",
                    "osm_ref": f"way/{w['id']}",
                    "observed_date": today,
                    "verification_status": "unverified",
                    "surveyor": "",
                    "waypoints": waypoints,
                    "notes": "; ".join(note_parts),
                }
            )

    footprints: list[dict[str, Any]] = []
    for e in elements:
        if e.get("type") != "way":
            continue
        tags = e.get("tags") or {}
        if "building" not in tags:
            continue
        pts = [
            [round(float(osm_nodes[r]["lat"]), 6), round(float(osm_nodes[r]["lon"]), 6)]
            for r in (e.get("nodes") or [])
            if r in osm_nodes
        ]
        if len(pts) < 3:
            continue
        b_name = str(tags.get("name") or tags.get("ref") or f"Building {e['id']}").strip()
        footprints.append(
            {
                "building_id": f"OSM{e['id']}",
                "name": b_name,
                "osm_ref": f"way/{e['id']}",
                "polygon": pts,
            }
        )

    return {
        "nodes": graph_nodes,
        "edges": graph_edges,
        "footprints": footprints,
        "attribution": OSM_ATTRIBUTION,
    }


def validate_bbox(payload: dict[str, Any] | None) -> tuple[float, float, float, float, bool]:
    """Validate incoming bbox payload for live OpenStreetMap fetching."""
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object with south, west, north, east.")
    try:
        south = float(payload["south"])
        west = float(payload["west"])
        north = float(payload["north"])
        east = float(payload["east"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValidationError(
            "Bounding box coordinates (south, west, north, east) must be valid numbers."
        ) from exc

    if not (-90.0 <= south < north <= 90.0 and -180.0 <= west < east <= 180.0):
        raise ValidationError("Invalid bounding box order: require south < north and west < east.")
    if (north - south) > MAX_BBOX_SPAN_DEG or (east - west) > MAX_BBOX_SPAN_DEG:
        raise ValidationError(
            "Selected map area is too large for live OSM fetch. Zoom in closer (under ~1.5 km wide) and retry.",
            {"max_span_deg": MAX_BBOX_SPAN_DEG},
        )
    include_roads = bool(payload.get("include_roads", True))
    return south, west, north, east, include_roads


def fetch_live_osm_graph(
    south: float,
    west: float,
    north: float,
    east: float,
    *,
    include_roads: bool = True,
    timeout_s: float = 20.0,
) -> dict[str, Any]:
    """Fetch live OpenStreetMap elements for a bounded area via OSM API / Overpass fallback."""
    headers = {
        "User-Agent": "UTM-IARS-FieldSurvey/1.0 (SCSE3103 Academic Campus Accessibility Project)",
        "Accept": "application/json",
    }
    osm_url = (
        f"https://api.openstreetmap.org/api/0.6/map.json?"
        f"bbox={west:.6f},{south:.6f},{east:.6f},{north:.6f}"
    )

    last_error: str | None = None
    raw_json: dict[str, Any] | None = None

    try:
        req = Request(osm_url, headers=headers, method="GET")
        with urlopen(req, timeout=timeout_s) as resp:
            raw_json = json.loads(resp.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        last_error = f"OSM 0.6 API failed ({exc})"

    if raw_json is None:
        overpass_query = (
            f"[out:json][timeout:18];("
            f'way["highway"]({south:.6f},{west:.6f},{north:.6f},{east:.6f});'
            f'way["building"]({south:.6f},{west:.6f},{north:.6f},{east:.6f});'
            f");(._;>;);out body;"
        )
        try:
            body = urlencode({"data": overpass_query}).encode("utf-8")
            req = Request(
                "https://overpass-api.de/api/interpreter",
                data=body,
                headers={**headers, "Content-Type": "application/x-www-form-urlencoded"},
                method="POST",
            )
            with urlopen(req, timeout=timeout_s) as resp:
                raw_json = json.loads(resp.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, ValueError) as exc:
            raise RuntimeError(
                f"Could not fetch live OpenStreetMap data ({last_error}; Overpass failed: {exc})."
            ) from exc

    converted = convert_osm_elements_to_graph(raw_json, include_roads=include_roads)
    converted["bbox_swne"] = [south, west, north, east]
    return converted


def _parse_waypoints_json(raw: Any) -> list[list[float]]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw) if isinstance(raw, str) else raw
    except (ValueError, TypeError):
        return []
    if not isinstance(parsed, list):
        return []
    out: list[list[float]] = []
    for pt in parsed:
        if isinstance(pt, (list, tuple)) and len(pt) >= 2:
            out.append([round(float(pt[0]), 6), round(float(pt[1]), 6)])
    return out


def export_db_graph_for_survey(conn: sqlite3.Connection) -> dict[str, Any]:
    """Read current SQLite buildings, nodes and deduplicated edges for the OSM editor."""
    buildings_list = repository.list_buildings(conn)
    nodes_list = repository.list_nodes(conn)
    edges_list = repository.list_edges(conn, include_blocked=True)

    buildings_map: dict[str, dict[str, Any]] = {}
    for b in buildings_list:
        buildings_map[b["building_id"]] = {
            "building_id": b["building_id"],
            "name": b.get("name") or b["building_id"],
            "description": b.get("description") or "",
            "entrance_node_ids": b.get("entrance_node_ids") or "",
            "step_free_entrance_ids": b.get("step_free_entrance_ids") or "",
            "lift_available": b.get("lift_available") or "unknown",
            "lift_open": b.get("lift_open") or "",
            "lift_close": b.get("lift_close") or "",
            "lift_days": b.get("lift_days") or "daily",
            "ramp_locations": b.get("ramp_locations") or "",
            "accessible_toilet": b.get("accessible_toilet") or "unknown",
            "facilities": b.get("facilities") or "",
            "source": b.get("source") or "field_survey",
            "observed_date": b.get("observed_date") or "",
            "verification_status": b.get("verification_status") or "unverified",
            "notes": b.get("notes") or "",
        }

    nodes_out: list[dict[str, Any]] = []
    for n in nodes_list:
        raw_name = str(n.get("name") or "").strip()
        nid = str(n["node_id"])
        is_hidden_junc = n.get("node_type") == "junction" and (not raw_name or raw_name == nid)
        nodes_out.append(
            {
                "node_id": nid,
                "name": raw_name or nid,
                "node_type": n.get("node_type") or "junction",
                "role": "entrance" if n.get("node_type") == "entrance" else "junction",
                "selectable": not is_hidden_junc,
                "is_portal": bool(n.get("indoor_x") is not None and n.get("indoor_y") is not None),
                "building_id": n.get("building_id") or "",
                "level": int(n.get("level") or 0),
                "lat": round(float(n["lat"]), 6),
                "lon": round(float(n["lon"]), 6),
                "indoor_x": n.get("indoor_x"),
                "indoor_y": n.get("indoor_y"),
                "source": n.get("source") or "field_survey",
                "osm_ref": n.get("osm_ref") or "",
                "observed_date": n.get("observed_date") or "",
                "verification_status": n.get("verification_status") or "unverified",
                "notes": n.get("notes") or "",
            }
        )

    edge_ids_all = {e["edge_id"] for e in edges_list}
    edges_out: list[dict[str, Any]] = []
    for e in edges_list:
        eid = str(e["edge_id"])
        # Skip auto-generated bidirectional mirror rows when base edge is present
        if eid.endswith("_REV") and eid[:-4] in edge_ids_all:
            continue
        def _blank_if_unknown(val: Any) -> str:
            s = "" if val is None else str(val).strip()
            return "" if s.lower() == "unknown" else s

        edges_out.append(
            {
                "edge_id": eid,
                "from_node": e["from_node"],
                "to_node": e["to_node"],
                "edge_type": e.get("edge_type") or "walkway",
                "distance_m": round(float(e["distance_m"]), 1),
                "stairs": _blank_if_unknown(e.get("stairs")),
                "stair_count": "" if e.get("stair_count") is None else str(e["stair_count"]),
                "ramp": _blank_if_unknown(e.get("ramp")),
                "slope_deg": "" if e.get("slope_deg") is None else str(e["slope_deg"]),
                "width_m": "" if e.get("width_m") is None else str(e["width_m"]),
                "surface": _blank_if_unknown(e.get("surface")),
                "kerb": _blank_if_unknown(e.get("kerb")),
                "covered": _blank_if_unknown(e.get("covered")),
                "slippery_when_wet": _blank_if_unknown(e.get("slippery_when_wet")),
                "obstacles": e.get("obstacles") or "",
                "shared_with_vehicles": "yes" if e.get("shared_with_vehicles") else "no",
                "open_hours": e.get("open_hours") or "",
                "in_service": "yes" if e.get("in_service", 1) else "no",
                "is_blocked": "yes" if e.get("is_blocked") else "no",
                "source": e.get("source") or "field_survey",
                "osm_ref": e.get("osm_ref") or "",
                "observed_date": e.get("observed_date") or "",
                "verification_status": e.get("verification_status") or "unverified",
                "surveyor": e.get("surveyor") or "",
                "waypoints": _parse_waypoints_json(e.get("waypoints_json")),
                "notes": e.get("notes") or "",
            }
        )

    starter = load_osm_starter()
    return {
        "buildings": buildings_map,
        "nodes": nodes_out,
        "edges": edges_out,
        "footprints": starter.get("footprints") or [],
        "attribution": OSM_ATTRIBUTION,
    }


def build_portable_osm_survey_html(rendered_survey_html: str) -> str:
    """Package `/survey` into a single self-contained HTML file for teammates.

    Inlines all local CSS, the UTM OpenStreetMap starter dataset, and the editor JS
    (as a standard non-module script so it opens cleanly via `file://`, WhatsApp,
    Google Drive, or GitHub Pages on laptops and mobile phones without Python/Flask).
    """
    static_dir = Path(__file__).resolve().parent.parent / "static"

    css_files = [
        "css/style.css",
        "css/responsive.css",
        "css/indoor.css",
        "css/indoor_survey.css",
        "css/osm_survey.css",
    ]
    combined_css = "\n\n".join(
        f"/* === {rel} === */\n{(static_dir / rel).read_text(encoding='utf-8')}"
        for rel in css_files
        if (static_dir / rel).exists()
    )
    combined_css = combined_css.replace("</style>", "<\\/style>")

    starter_json = json.dumps(load_osm_starter(), separators=(",", ":")).replace(
        "</", "<\\/"
    )

    js_raw = (static_dir / "js" / "osm_survey.js").read_text(encoding="utf-8")
    js_no_export = re.sub(r"(?m)^export\s+", "", js_raw).replace("</script>", "<\\/script>")
    inline_js = (
        f"<script>\n"
        f"window.__UTM_PORTABLE_MODE__ = true;\n"
        f"window.__UTM_OSM_STARTER__ = {starter_json};\n"
        f"</script>\n"
        f"<script>\n(function () {{\n'use strict';\n{js_no_export}\n}})();\n</script>"
    )

    html = rendered_survey_html
    # Strip local stylesheet links and replace with one inline <style> block
    html = re.sub(
        r'<link\s+rel="stylesheet"\s+href="[^"]*?/static/css/[^"]+"\s*/?>\s*',
        "",
        html,
    )
    html = html.replace("</head>", f"<style>\n{combined_css}\n</style>\n</head>", 1)

    # Neutralize Flask-only top navigation links so teammates never hit broken file:// links
    html = re.sub(
        r'<nav aria-label="Main navigation">.*?</nav>',
        '<nav aria-label="Main navigation"><span style="font-size:13px;font-weight:600;color:var(--muted);">OSM Campus Graph Builder · Field Survey</span></nav>',
        html,
        flags=re.DOTALL,
    )
    html = re.sub(
        r'<a class="brand" href="[^"]*"',
        '<a class="brand" href="#main-content"',
        html,
    )

    # Replace external module script tag with self-contained inline bundle
    html = re.sub(
        r'<script\s+type="module"\s+src="[^"]*?/static/js/osm_survey\.js"\s*></script>',
        lambda _m: inline_js,
        html,
        count=1,
    )
    return html
