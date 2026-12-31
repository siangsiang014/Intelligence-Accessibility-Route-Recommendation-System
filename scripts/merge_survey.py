"""Merge the outdoor and indoor survey tables into one dataset (docs/field_survey_plan.md, Phase 1).

Shared portals (fields.json "shared_portals") may appear in both inputs and become ONE node:
outdoor supplies lat/lon, indoor supplies level and floorplan pixels, the weaker verification status
and the older date are kept. Building frames are merged cell by cell. The result is sorted, so the
same input always gives the same files.

Nothing is written when there is an ID collision, contradicting values, a portal more than 5 m apart,
an orphan node or any validation error. Without --indoor the outdoor tables are only checked and sorted.

Usage:
  python scripts/merge_survey.py --outdoor data/raw/survey/outdoor --indoor data/raw/survey/indoor \
      --output data/raw/survey/merged
  python scripts/merge_survey.py --outdoor data/raw/survey/outdoor --output data/raw/survey/merged
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path
from typing import Optional

from iars_data import REPO_ROOT, Dataset, Issue, haversine_m, load_dataset, load_fields, validate, write_table

SURVEY = REPO_ROOT / "data" / "raw" / "survey"
TRUST = ("disputed", "unverified", "verified")
INDOOR_FIRST = ("level", "indoor_x", "indoor_y")
OUTDOOR_FIRST = ("name", "node_type", "lat", "lon", "description", "ramp_locations", "source")
UNION = ("entrance_node_ids", "step_free_entrance_ids")


def _blank(value) -> bool:
    return value in (None, "unknown", [])


def _join_notes(a: Optional[str], b: Optional[str]) -> Optional[str]:
    parts = []
    for text in (a, b):
        if text and text not in parts:
            parts.append(text)
    return " | ".join(parts) or None


def merge_row(outdoor: dict, indoor: dict, where: str, issues: list[Issue]) -> dict:
    merged = {}
    for col in outdoor:
        a, b = outdoor[col], indoor[col]
        if col == "verification_status":
            known = [v for v in (a, b) if v in TRUST]
            merged[col] = min(known, key=TRUST.index) if known else None
        elif col == "observed_date":
            merged[col] = min((v for v in (a, b) if v), default=None)
        elif col == "notes":
            merged[col] = _join_notes(a, b)
        elif col in UNION:
            merged[col] = list(dict.fromkeys((a or []) + (b or []))) or None
        elif col in INDOOR_FIRST:
            merged[col] = a if _blank(b) else b
        elif _blank(a):
            merged[col] = b
        else:
            if not _blank(b) and a != b and col not in OUTDOOR_FIRST:
                issues.append(Issue("error", "MERGE_CONFLICT", where, f"{col}: outdoor '{a}' but indoor '{b}'"))
            merged[col] = a
    return merged


def merge(outdoor: Dataset, indoor: Optional[Dataset], fields: dict, output: Path) -> tuple[Dataset, list[str]]:
    issues = list(outdoor.issues) + (list(indoor.issues) if indoor else [])
    portals = set(fields["shared_portals"])
    max_drift = fields["limits"]["portal_drift_m"]
    log: list[str] = []
    tables: dict[str, list[dict]] = {}
    for table in ("nodes", "edges", "buildings"):
        id_col = list(fields[table])[0]
        rows = list(getattr(outdoor, table))
        position = {row[id_col]: i for i, row in enumerate(rows)}
        for row in getattr(indoor, table) if indoor else []:
            rid = row[id_col]
            if rid not in position:
                rows.append(row)
                continue
            where = f"{table}:{rid}"
            other = rows[position[rid]]
            if table == "edges" or (table == "nodes" and rid not in portals):
                issues.append(Issue("error", "ID_COLLISION", where, "id exists in both the outdoor and the indoor survey"))
                continue
            if table == "nodes" and None not in (other["lat"], other["lon"], row["lat"], row["lon"]):
                drift = haversine_m(other["lat"], other["lon"], row["lat"], row["lon"])
                log.append(f"portal {rid}: indoor position is {drift:.1f} m from the outdoor one; outdoor kept")
                if drift > max_drift:
                    issues.append(Issue("error", "PORTAL_DRIFT", where, f"{drift:.1f} m apart (limit {max_drift} m)"))
            rows[position[rid]] = merge_row(other, row, where, issues)
        tables[table] = sorted(rows, key=lambda r: str(r[id_col]))
    return Dataset(output, tables["nodes"], tables["edges"], tables["buildings"], issues), log


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--outdoor", type=Path, default=SURVEY / "outdoor")
    ap.add_argument("--indoor", type=Path)
    ap.add_argument("--output", type=Path, default=SURVEY / "merged")
    ap.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    args = ap.parse_args()

    fields = load_fields()
    outdoor = load_dataset(args.outdoor, fields)
    indoor = load_dataset(args.indoor, fields) if args.indoor else None
    ds, log = merge(outdoor, indoor, fields, args.output)
    issues = validate(ds, fields, as_of=args.as_of)
    fatal = [i for i in issues if i.level == "error" or i.code == "ISOLATED_NODE"]
    for line in log:
        print(line)
    if fatal:
        for i in fatal:
            print(f"[ERROR] {i.code} {i.where}: {i.message}")
        print(f"{len(fatal)} problem(s); nothing was written.")
        return 1

    for table, rows in (("nodes", ds.nodes), ("edges", ds.edges), ("buildings", ds.buildings)):
        write_table(args.output / f"{table}.csv", rows, list(fields[table]))
    notices = [d / "ATTRIBUTION.md" for d in (args.outdoor, args.indoor) if d and (d / "ATTRIBUTION.md").exists()]
    if notices:
        (args.output / "ATTRIBUTION.md").write_text(notices[0].read_text(encoding="utf-8"), encoding="utf-8")
    print(f"merged {len(ds.nodes)} nodes, {len(ds.edges)} edges, {len(ds.buildings)} buildings -> {args.output}")
    print(f"warnings: {sum(i.level == 'warning' for i in issues)}; run scripts/validate_data.py to list them")
    return 0


if __name__ == "__main__":
    sys.exit(main())
