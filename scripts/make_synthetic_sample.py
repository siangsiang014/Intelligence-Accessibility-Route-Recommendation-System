"""Generate the SYNTHETIC development graph in data/sample/synthetic/.

Every value here is invented to exercise code paths (stairs shortcut, steep slope, narrow
path, parallel ramp, uncut kerb, lift with hours, blocked path, unknown attributes, stale record,
stairs-only annex). None of it is a
campus measurement. Coordinates are a placeholder grid near the campus, not surveyed.

Usage:  python scripts/make_synthetic_sample.py [--out data/sample/synthetic]
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from iars_data import REPO_ROOT, haversine_m, write_csv, load_fields

LAT0, LON0 = 1.5600, 103.6380
M_PER_DEG_LAT = 111_320.0
OBS = "2026-11-20"

# node_id: (name, type, building_id, x_east_m, y_north_m)
NODES = {
    "OUT_J01": ("Junction 1", "junction", None, 0, 0),
    "OUT_J02": ("Junction 2", "junction", None, 90, 0),
    "OUT_J03": ("Junction 3", "junction", None, 180, 0),
    "OUT_J04": ("Junction 4", "junction", None, 90, 80),
    "OUT_J05": ("Junction 5", "junction", None, 0, 80),
    "N28A_ENT": ("N28A main entrance", "entrance", "N28A", -30, 100),
    "N28_ENT": ("N28 entrance", "entrance", "N28", 0, -40),
    "N24_ENT": ("N24 entrance 1", "entrance", "N24", 200, -30),
    "N24_ENT_2": ("N24 entrance 2", "entrance", "N24", 200, 40),
    "OSMAN_ENT": ("Nasi Kandar Osman entrance", "entrance", "OSMAN", 90, 110),
    "UTM_DIGITAL_ENT": ("UTM Digital entrance", "entrance", "UTM_DIGITAL", 90, -50),
    "ANNEX_ENT": ("Annex entrance", "entrance", "ANNEX", 150, 120),
}

U = None  # unknown (blank cell)
# edge_id, from, to, length factor, stairs, stair_count, ramp, slope, width, surface, covered, obstacles, status, date, note
EDGES = [
    ("OUT_E01", "OUT_J01", "OUT_J02", 1.02, "no", U, "no", 0.5, 2.5, "smooth_paved", "yes", "none", "verified", OBS, "covered main spine"),
    ("OUT_E02", "OUT_J02", "OUT_J03", 1.02, "no", U, "no", 3.0, 2.0, "smooth_paved", "no", "none", "verified", OBS, ""),
    ("OUT_E03", "OUT_J01", "OUT_J05", 1.03, "no", U, "no", 2.0, 2.0, "tiles", "partial", "none", "verified", OBS, ""),
    ("OUT_E04", "OUT_J05", "OUT_J04", 1.03, "no", U, "no", 6.5, 2.0, "smooth_paved", "no", "none", "verified", OBS, "steep, no stairs"),
    ("OUT_E05", "OUT_J02", "OUT_J04", 1.05, "yes", 14, "no", 12.0, 1.8, "smooth_paved", "no", "none", "verified", OBS, "short stairs shortcut"),
    ("OUT_E06", "OUT_J05", "N28A_ENT", 1.05, "no", U, "yes", 4.5, 1.5, "smooth_paved", "partial", "none", "verified", OBS, "ramp to entrance"),
    ("OUT_E07", "OUT_J04", "OSMAN_ENT", 1.02, "no", U, "no", 1.0, 3.0, "tiles", "yes", "none", "verified", OBS, ""),
    ("OUT_E08", "OUT_J01", "N28_ENT", 1.05, "no", U, "no", 1.0, 0.8, "rough_paved", "no", "parked motorcycles", "verified", OBS, "narrow"),
    ("OUT_E09", "OUT_J02", "UTM_DIGITAL_ENT", 1.04, "no", U, "no", 2.0, 2.0, "smooth_paved", "yes", "none", "verified", OBS, ""),
    ("OUT_E10", "OUT_J03", "N24_ENT", 1.02, "yes", 3, "no", 10.0, 2.0, "smooth_paved", "no", "none", "verified", OBS, "3 steps"),
    ("OUT_E11", "OUT_J03", "N24_ENT", 1.45, "no", U, "yes", 4.0, 1.4, "smooth_paved", "no", "none", "verified", OBS, "parallel ramp, longer"),
    ("OUT_E12", "OUT_J03", "N24_ENT_2", 1.10, U, U, U, U, U, "gravel", U, U, "unverified", OBS, "survey incomplete on purpose"),
    ("OUT_E13", "N28_ENT", "UTM_DIGITAL_ENT", 1.04, "no", U, "no", 2.5, 1.6, "rough_paved", "no", "none", "verified", "2026-03-10", "stale on purpose"),
    ("OUT_E14", "OUT_J04", "ANNEX_ENT", 1.05, "yes", 8, "no", 14.0, 1.6, "smooth_paved", "partial", "none", "disputed", OBS, "only access to annex is stairs"),
    ("OUT_E15", "OUT_J03", "OUT_J04", 1.05, "no", U, "no", 2.0, 2.2, "smooth_paved", "no", "none", "verified", OBS, "road crossing"),
    ("OUT_E16", "OUT_J02", "OUT_J04", 1.20, "no", U, "no", 0.0, 1.1, "tiles", "yes", "none", "verified", OBS, "lift beside the stairs"),
    ("OUT_E17", "OUT_J04", "N28A_ENT", 1.02, "no", U, "no", 1.0, 2.0, "smooth_paved", "yes", "construction fence", "verified", OBS, "closed for works"),
]

DEFAULTS = {"edge_type": "walkway", "kerb": "none", "slippery_when_wet": "no", "shared_with_vehicles": "no"}
EXTRAS = {
    "OUT_E02": {"slippery_when_wet": "yes"},
    "OUT_E05": {"edge_type": "stairs", "slippery_when_wet": "yes"},
    "OUT_E06": {"edge_type": "ramp"},
    "OUT_E10": {"edge_type": "stairs"},
    "OUT_E11": {"edge_type": "ramp", "kerb": "cut"},
    "OUT_E12": {"kerb": U, "slippery_when_wet": U, "shared_with_vehicles": U},
    "OUT_E14": {"edge_type": "stairs"},
    "OUT_E15": {"edge_type": "road", "kerb": "uncut", "shared_with_vehicles": "yes"},
    "OUT_E16": {"edge_type": "lift", "open_hours": "07:30-18:00"},
    "OUT_E17": {"is_blocked": "yes"},
}

# building_id, name, entrances, lift, open, close, days, ramp_locations, status
BUILDINGS = [
    ("N28A", "N28A (SYNTHETIC)", "N28A_ENT", "yes", "07:30", "18:00", "Mon-Fri", "N28A_ENT main entrance", "verified"),
    ("N28", "N28 (SYNTHETIC)", "N28_ENT", "no", U, U, U, "none", "verified"),
    ("N24", "N24 (SYNTHETIC)", "N24_ENT;N24_ENT_2", "yes", "08:00", "22:00", "daily", "OUT_E11 beside N24_ENT", "verified"),
    ("OSMAN", "Nasi Kandar Osman (SYNTHETIC)", "OSMAN_ENT", "no", U, U, U, "none", "verified"),
    ("UTM_DIGITAL", "UTM Digital (SYNTHETIC)", "UTM_DIGITAL_ENT", "yes", "08:00", "17:00", "Mon-Fri", "none", "verified"),
    ("ANNEX", "Annex (SYNTHETIC)", "ANNEX_ENT", "unknown", U, U, U, U, "unverified"),
]

STEP_FREE = {"N28A": "N28A_ENT", "N24": "N24_ENT", "OSMAN": "OSMAN_ENT", "UTM_DIGITAL": "UTM_DIGITAL_ENT"}
TOILET = {"N28A": "yes", "N28": "yes", "N24": "no", "UTM_DIGITAL": "yes"}


def to_latlon(x: float, y: float) -> tuple[float, float]:
    return LAT0 + y / M_PER_DEG_LAT, LON0 + x / (M_PER_DEG_LAT * math.cos(math.radians(LAT0)))


def build() -> tuple[list[dict], list[dict], list[dict]]:
    coords, nodes = {}, []
    for nid, (name, ntype, bid, x, y) in NODES.items():
        lat, lon = to_latlon(x, y)
        coords[nid] = (lat, lon)
        nodes.append({"node_id": nid, "name": name, "node_type": ntype, "building_id": bid, "level": 0, "lat": f"{lat:.7f}",
                      "lon": f"{lon:.7f}", "source": "synthetic", "observed_date": OBS,
                      "verification_status": "verified", "notes": "SYNTHETIC placeholder coordinate"})
    edges = []
    for (eid, a, b, factor, stairs, count, ramp, slope, width, surface, covered, obst, status, date_, note) in EDGES:
        straight = haversine_m(*coords[a], *coords[b])
        edges.append({**DEFAULTS, "in_service": "yes", "is_blocked": "no", **EXTRAS.get(eid, {}), "edge_id": eid, "from_node": a, "to_node": b, "distance_m": math.ceil(straight * factor),
                      "stairs": stairs, "stair_count": count, "ramp": ramp, "slope_deg": slope, "width_m": width,
                      "surface": surface, "covered": covered, "obstacles": obst, "source": "synthetic",
                      "observed_date": date_, "verification_status": status, "surveyor": "SYN",
                      "notes": f"SYNTHETIC; {note}" if note else "SYNTHETIC"})
    buildings = []
    for bid, name, ents, lift, lo, lc, days, ramps, status in BUILDINGS:
        buildings.append({"building_id": bid, "name": name, "description": "SYNTHETIC building frame",
                          "entrance_node_ids": ents, "step_free_entrance_ids": STEP_FREE.get(bid),
                          "accessible_toilet": TOILET.get(bid), "facilities": U, "lift_available": lift,
                          "lift_open": lo, "lift_close": lc, "lift_days": days, "ramp_locations": ramps,
                          "source": "synthetic", "observed_date": OBS, "verification_status": status,
                          "notes": "SYNTHETIC"})
    return nodes, edges, buildings


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=REPO_ROOT / "data" / "sample" / "synthetic")
    args = ap.parse_args()
    fields = load_fields()
    nodes, edges, buildings = build()
    for name, rows in (("nodes", nodes), ("edges", edges), ("buildings", buildings)):
        write_csv(args.out / f"{name}.csv", rows, list(fields[name]))
    print(f"wrote {len(nodes)} nodes, {len(edges)} edges, {len(buildings)} buildings to {args.out}")


if __name__ == "__main__":
    main()
