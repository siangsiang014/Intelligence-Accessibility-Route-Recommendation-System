"""Turn a validated survey dataset into the processed files used by the app.

Reads nodes.csv, edges.csv, buildings.csv from --input, refuses to continue if validation finds
errors, then writes to --output (default data/processed/):
  nodes.csv, edges.csv, buildings.csv   normalised copies (same columns as the survey files)
  campus_graph.geojson                  Point features for nodes, LineString features for edges
  buildings.json                        building frames (lift hours, ramps, entrances)
  data_quality_report.json              validation report, completeness, unverified/stale counts

Synthetic data is refused unless --allow-synthetic is given, so sample data cannot end up in
data/processed/ by accident.

Usage:
  python scripts/prepare_graph.py --input data/raw/survey
  python scripts/prepare_graph.py --input data/samples/synthetic --output out/dev --allow-synthetic
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from iars_data import REPO_ROOT, load_dataset, load_fields, quality_report, validate, write_csv


def _csv_value(v):
    return ";".join(v) if isinstance(v, list) else v


def build_geojson(ds) -> dict:
    nodes = {n["node_id"]: n for n in ds.nodes}
    features = []
    for n in ds.nodes:
        props = {k: v for k, v in n.items() if k not in ("lat", "lon")}
        features.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [n["lon"], n["lat"]]},
                         "properties": {"kind": "node", **props}})
    for e in ds.edges:
        a, b = nodes[e["from_node"]], nodes[e["to_node"]]
        features.append({"type": "Feature",
                         "geometry": {"type": "LineString", "coordinates": [[a["lon"], a["lat"]], [b["lon"], b["lat"]]]},
                         "properties": {"kind": "edge", **e}})
    return {"type": "FeatureCollection",
            "attribution": "Contains data (c) OpenStreetMap contributors, ODbL 1.0, where source=osm",
            "features": features}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", type=Path, required=True)
    ap.add_argument("--output", type=Path, default=REPO_ROOT / "data" / "processed")
    ap.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    ap.add_argument("--allow-synthetic", action="store_true")
    args = ap.parse_args()

    fields = load_fields()
    ds = load_dataset(args.input, fields)
    issues = validate(ds, fields, as_of=args.as_of)
    report = quality_report(ds, issues, fields)

    if report["issue_counts"]["error"]:
        for i in issues:
            if i.level == "error":
                print(f"[ERROR] {i.code} {i.where}: {i.message}")
        print("Fix the errors above first (run scripts/validate_data.py for the full list).")
        return 1
    if ds.is_synthetic and not args.allow_synthetic:
        print("Input contains synthetic records; refusing to write processed data. Use --allow-synthetic for dev output elsewhere.")
        return 1

    args.output.mkdir(parents=True, exist_ok=True)
    for table, rows in (("nodes", ds.nodes), ("edges", ds.edges), ("buildings", ds.buildings)):
        norm = [{k: _csv_value(v) for k, v in r.items()} for r in rows]
        write_csv(args.output / f"{table}.csv", norm, list(fields[table]))
    (args.output / "campus_graph.geojson").write_text(json.dumps(build_geojson(ds), indent=2), encoding="utf-8")
    (args.output / "buildings.json").write_text(json.dumps(ds.buildings, indent=2), encoding="utf-8")
    (args.output / "data_quality_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    c = report["completeness"]
    print(f"wrote processed data to {args.output}")
    print(f"completeness {c['edges_complete']}/{c['edges_total']} edges; warnings={report['issue_counts']['warning']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
