"""Turn a validated survey dataset into the processed files used by the app.

Reads nodes.csv, edges.csv, buildings.csv from --input, refuses to continue if validation finds
errors, then writes to --output (default data/processed/):
  nodes.csv, edges.csv, buildings.csv   normalised copies (same columns as the survey files)
  nodes.geojson, edges.geojson          Point features and LineString features (waypoints included)
  buildings.json                        building frames (lift hours, ramps, entrances)
  data_quality_report.json              validation report, completeness, unverified/stale counts

A distance_m up to 0.5 m below the straight line is raised to it, like scripts/init_database.py does.

Synthetic data is refused unless --allow-synthetic is given, so sample data cannot end up in
data/processed/ by accident.

Usage:
  python scripts/prepare_graph.py --input data/raw/survey/merged
  python scripts/prepare_graph.py --input data/sample/synthetic --output out/dev --allow-synthetic
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import date
from pathlib import Path

from iars_data import (REPO_ROOT, admissible_distance, edge_line, haversine_m, load_dataset, load_fields,
                       quality_report, validate, write_table)


ATTRIBUTION = "Contains data (c) OpenStreetMap contributors, ODbL 1.0, where source=osm"


def raise_short_distances(ds) -> int:
    nodes = {n["node_id"]: n for n in ds.nodes}
    changed = 0
    for e in ds.edges:
        a, b = nodes[e["from_node"]], nodes[e["to_node"]]
        fixed = admissible_distance(e["distance_m"], haversine_m(a["lat"], a["lon"], b["lat"], b["lon"]))
        changed += fixed != e["distance_m"]
        e["distance_m"] = fixed
    return changed


def _collection(features) -> dict:
    return {"type": "FeatureCollection", "attribution": ATTRIBUTION, "features": features}


def nodes_geojson(ds) -> dict:
    return _collection([
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [n["lon"], n["lat"]]},
         "properties": {k: v for k, v in n.items() if k not in ("lat", "lon")}} for n in ds.nodes])


def edges_geojson(ds) -> dict:
    nodes = {n["node_id"]: n for n in ds.nodes}
    return _collection([
        {"type": "Feature",
         "geometry": {"type": "LineString",
                      "coordinates": [[lon, lat] for lat, lon in edge_line(e, nodes[e["from_node"]], nodes[e["to_node"]])]},
         "properties": {k: v for k, v in e.items() if k != "waypoints_json"}} for e in ds.edges])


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

    raised = raise_short_distances(ds)
    args.output.mkdir(parents=True, exist_ok=True)
    attribution = args.input / "ATTRIBUTION.md"
    if attribution.exists() and args.input.resolve() != args.output.resolve():
        shutil.copyfile(attribution, args.output / "ATTRIBUTION.md")
    for table, rows in (("nodes", ds.nodes), ("edges", ds.edges), ("buildings", ds.buildings)):
        write_table(args.output / f"{table}.csv", rows, list(fields[table]))
    (args.output / "nodes.geojson").write_text(json.dumps(nodes_geojson(ds), indent=2), encoding="utf-8")
    (args.output / "edges.geojson").write_text(json.dumps(edges_geojson(ds), indent=2), encoding="utf-8")
    (args.output / "buildings.json").write_text(json.dumps(ds.buildings, indent=2), encoding="utf-8")
    (args.output / "data_quality_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    c = report["completeness"]
    print(f"wrote processed data to {args.output}; distances raised to the straight line: {raised}")
    print(f"completeness {c['edges_complete']}/{c['edges_total']} edges; warnings={report['issue_counts']['warning']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
