"""Convert an Overpass JSON export into CANDIDATE survey sheets (nodes, edges, buildings).

Everything that OSM tags give us is pre-filled (distance from geometry, stairs from highway=steps,
slope from incline, surface, width, covered). Everything else stays BLANK = unknown, for the field
survey to fill in. All rows get source=osm and verification_status=unverified. Nothing is guessed.

Graph nodes are way end points, nodes shared by two or more ways, and entrance-tagged nodes.
Candidates need human review (which paths are in the study zone, which entrance belongs to which
building) before they become data/raw/survey/*.csv.

Usage:
  python scripts/osm_to_candidates.py data/raw/osm/overpass_XXXX.json --out data/raw/osm/candidates
"""
from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from iars_data import haversine_m, load_fields, write_table

WALK = {"footway", "path", "pedestrian", "steps", "service", "living_street", "track", "corridor", "cycleway"}
ROAD = {"service", "living_street", "track"}
KERB = {"flush": "none", "no": "none", "lowered": "cut", "raised": "uncut"}
SURFACE = {"asphalt": "smooth_paved", "concrete": "smooth_paved", "paved": "smooth_paved", "paving_stones": "tiles",
           "sett": "rough_paved", "cobblestone": "rough_paved", "unpaved": "gravel", "gravel": "gravel",
           "fine_gravel": "gravel", "compacted": "gravel", "grass": "grass", "dirt": "dirt", "ground": "dirt", "earth": "dirt"}


def parse_incline(tag):
    """OSM incline -> absolute degrees, or None when missing/qualitative ('up', 'down')."""
    if not tag:
        return None
    m = re.fullmatch(r"\s*[-+]?(\d+(?:\.\d+)?)\s*(%|°|deg)?\s*", tag)
    if not m:
        return None
    val = float(m.group(1))
    return round(val if m.group(2) in ("°", "deg") else math.degrees(math.atan(val / 100.0)), 1)


def parse_width(tag):
    m = re.match(r"\s*(\d+(?:\.\d+)?)", tag or "")
    return float(m.group(1)) if m else None


def convert(data: dict, today: str):
    els = data.get("elements", [])
    nodes = {e["id"]: e for e in els if e["type"] == "node"}
    ways = [e for e in els if e["type"] == "way" and e.get("tags", {}).get("highway") in WALK and len(e.get("nodes", [])) >= 2]
    use = Counter(n for w in ways for n in set(w["nodes"]))
    keep = {n for w in ways for n in (w["nodes"][0], w["nodes"][-1])}
    keep |= {n for n, c in use.items() if c >= 2}
    keep |= {n for n in use if "entrance" in nodes.get(n, {}).get("tags", {})}

    node_rows = []
    for nid in sorted(keep):
        n = nodes.get(nid)
        if not n:
            continue
        ent = "entrance" in n.get("tags", {})
        node_rows.append({"node_id": f"OSM{nid}", "name": n.get("tags", {}).get("name") or f"OSM{nid}", "node_type": "entrance" if ent else "junction",
                          "building_id": None, "level": 0, "lat": n["lat"], "lon": n["lon"], "source": "osm", "osm_ref": f"node/{nid}",
                          "observed_date": today, "verification_status": "unverified",
                          "notes": "entrance: set building_id" if ent else None})
    edge_rows, seq = [], 0
    for w in ways:
        tags, refs = w["tags"], w["nodes"]
        cuts = [i for i, r in enumerate(refs) if r in keep]
        for a, b in zip(cuts, cuts[1:]):
            seg = [nodes[r] for r in refs[a:b + 1] if r in nodes]
            if len(seg) < 2:
                continue
            seq += 1
            dist = sum(haversine_m(p["lat"], p["lon"], q["lat"], q["lon"]) for p, q in zip(seg, seg[1:]))
            steps = tags["highway"] == "steps"
            covered = "yes" if tags.get("covered") == "yes" or tags.get("tunnel") == "building_passage" or tags.get("indoor") == "yes" else None
            edge_rows.append({
                "edge_id": f"OSM_E{seq:03d}", "from_node": f"OSM{refs[a]}", "to_node": f"OSM{refs[b]}",
                "edge_type": "stairs" if steps else "road" if tags["highway"] in ROAD else "walkway",
                "distance_m": round(dist, 1), "stairs": "yes" if steps else None, "stair_count": tags.get("step_count"),
                "ramp": "yes" if tags.get("ramp") == "yes" else None, "slope_deg": parse_incline(tags.get("incline")),
                "width_m": parse_width(tags.get("width")), "surface": SURFACE.get(tags.get("surface", "")),
                "covered": covered, "kerb": KERB.get(tags.get("kerb", "")), "obstacles": None,
                "shared_with_vehicles": "yes" if tags["highway"] in ROAD else None,
                "waypoints_json": [[p["lat"], p["lon"]] for p in seg[1:-1]] or None, "source": "osm", "osm_ref": f"way/{w['id']}",
                "observed_date": today, "verification_status": "unverified", "surveyor": None,
                "notes": f"OSM highway={tags['highway']}" + (f"; wheelchair={tags['wheelchair']}" if "wheelchair" in tags else "")})
    bld_rows = []
    for w in els:
        if w["type"] == "way" and "building" in w.get("tags", {}):
            t = w["tags"]
            bld_rows.append({"building_id": f"OSM{w['id']}", "name": t.get("name"), "entrance_node_ids": None, "lift_available": None,
                             "lift_open": None, "lift_close": None, "lift_days": None, "ramp_locations": None, "source": "osm",
                             "observed_date": today, "verification_status": "unverified", "notes": f"way/{w['id']}; building={t['building']}"})
    return node_rows, edge_rows, bld_rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("osm_json", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    data = json.loads(args.osm_json.read_text(encoding="utf-8"))
    today = datetime.now(timezone.utc).date().isoformat()
    fields = load_fields()
    nodes, edges, buildings = convert(data, today)
    for name, rows in (("nodes", nodes), ("edges", edges), ("buildings", buildings)):
        write_table(args.out / f"{name}.csv", rows, list(fields[name]))
    (args.out / "ATTRIBUTION.md").write_text(
        "Contains data (c) OpenStreetMap contributors, licensed under the Open Database License (ODbL) 1.0.\n"
        "https://www.openstreetmap.org/copyright\n", encoding="utf-8")
    print(f"candidates: {len(nodes)} nodes, {len(edges)} edges, {len(buildings)} buildings -> {args.out}")


if __name__ == "__main__":
    main()
