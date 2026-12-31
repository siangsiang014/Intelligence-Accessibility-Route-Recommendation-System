"""Validate a campus dataset directory (nodes.csv, edges.csv, buildings.csv).

Checks types, enums, ranges, references, A* admissibility (distance >= straight line),
connectivity, staleness, verification status and attribute completeness.

Usage:
  python scripts/validate_data.py data/sample/synthetic
  python scripts/validate_data.py data/raw/survey/merged --report data/processed/validation_report.json

Exit code: 0 = no errors, 1 = errors found (warnings never fail the run).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from iars_data import completeness, load_dataset, quality_report, validate


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset", type=Path, help="directory with nodes.csv, edges.csv, buildings.csv")
    ap.add_argument("--as-of", type=date.fromisoformat, default=date.today(), help="date used for staleness (YYYY-MM-DD)")
    ap.add_argument("--report", type=Path, help="write the full JSON quality report here")
    ap.add_argument("--quiet", action="store_true", help="hide info-level issues")
    args = ap.parse_args()

    ds = load_dataset(args.dataset)
    issues = validate(ds, as_of=args.as_of)
    report = quality_report(ds, issues)

    for i in issues:
        if args.quiet and i.level == "info":
            continue
        print(f"[{i.level.upper():7}] {i.code:22} {i.where}: {i.message}")
    c = completeness(ds)
    print("\n--- summary ---")
    print(f"nodes={len(ds.nodes)} edges={len(ds.edges)} buildings={len(ds.buildings)} synthetic={ds.is_synthetic}")
    print(f"edges with all of stairs/ramp/slope/width/cover: {c['edges_complete']}/{c['edges_total']} ({c['edges_complete_pct']}%)")
    print(f"completeness target (>= {c['target_pct']}%): {'MET' if c['target_met'] else 'NOT MET'}")
    print(f"edges with every attribute of design report Appendix C: {c['edges_design_complete']}/{c['edges_total']}")
    print(f"success criterion 1 (every walkway complete): {'MET' if c['success_criterion_1_met'] else 'NOT MET'}")
    print(f"errors={report['issue_counts']['error']} warnings={report['issue_counts']['warning']}")

    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"report written to {args.report}")
    return 1 if report["issue_counts"]["error"] else 0


if __name__ == "__main__":
    sys.exit(main())
