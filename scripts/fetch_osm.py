"""Download pedestrian paths and buildings for a bounding box from the OpenStreetMap Overpass API.

Saves the raw response plus a small .meta.json (bbox, time, endpoint, ODbL attribution) in
data/raw/osm/. Needs internet. The bounding box is deliberately required: choose it around the
study zone (N28A, N28, N24, Nasi Kandar Osman, UTM Digital) in a map viewer.

Usage:
  python scripts/fetch_osm.py --bbox SOUTH,WEST,NORTH,EAST
Example format (NOT the real zone): --bbox 1.5590,103.6370,1.5610,103.6390

Data (c) OpenStreetMap contributors, licensed under ODbL 1.0 - https://www.openstreetmap.org/copyright
"""
from __future__ import annotations

import argparse
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from iars_data import REPO_ROOT

ENDPOINT = "https://overpass-api.de/api/interpreter"
ATTRIBUTION = "Contains data (c) OpenStreetMap contributors, ODbL 1.0, https://www.openstreetmap.org/copyright"
HIGHWAYS = "footway|path|pedestrian|steps|service|living_street|track|corridor|cycleway"


def build_query(s: float, w: float, n: float, e: float) -> str:
    box = f"({s},{w},{n},{e})"
    return (f'[out:json][timeout:60];(way["highway"~"^({HIGHWAYS})$"]{box};way["building"]{box};'
            f'node["entrance"]{box};);(._;>;);out body;')


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bbox", required=True, help="SOUTH,WEST,NORTH,EAST in decimal degrees")
    ap.add_argument("--out-dir", type=Path, default=REPO_ROOT / "data" / "raw" / "osm")
    ap.add_argument("--endpoint", default=ENDPOINT)
    args = ap.parse_args()
    s, w, n, e = (float(x) for x in args.bbox.split(","))
    if not (s < n and w < e):
        raise SystemExit("bbox must be SOUTH,WEST,NORTH,EAST with south<north and west<east")
    if (n - s) > 0.02 or (e - w) > 0.02:
        raise SystemExit("bbox larger than ~2 km; the study zone is small, tighten it")

    body = urllib.parse.urlencode({"data": build_query(s, w, n, e)}).encode()
    req = urllib.request.Request(args.endpoint, data=body, headers={"User-Agent": "iars-coursework-data-script/0.1"})
    with urllib.request.urlopen(req, timeout=90) as resp:
        raw = resp.read()
    data = json.loads(raw)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / f"overpass_{stamp}.json"
    out.write_bytes(raw)
    meta = {"file": out.name, "retrieved_utc": stamp, "bbox_swne": [s, w, n, e], "endpoint": args.endpoint,
            "elements": len(data.get("elements", [])), "attribution": ATTRIBUTION}
    (args.out_dir / f"overpass_{stamp}.meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"saved {meta['elements']} elements to {out}")


if __name__ == "__main__":
    main()
