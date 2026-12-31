"""Score System Usability Scale (SUS) responses.

Input CSV columns: participant_id, q1..q10 (answers 1-5), optional group (e.g. wheelchair, regular).
Use anonymous ids (P01, P02...); never put names in this file.

Scoring (Brooke, 1996): odd items contribute (answer - 1), even items contribute (5 - answer);
the sum of the 10 contributions is multiplied by 2.5, giving 0-100.

Usage:
  python scripts/score_sus.py evaluation/usability/sus_responses.csv --out evaluation/results/sus_summary.json
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

from iars_data import read_csv

TARGET = 68.0


def score_row(row: dict) -> float:
    total = 0
    for i in range(1, 11):
        raw = row.get(f"q{i}")
        if raw is None:
            raise ValueError(f"q{i} missing")
        a = int(float(raw))
        if not 1 <= a <= 5:
            raise ValueError(f"q{i}={a} outside 1-5")
        total += (a - 1) if i % 2 == 1 else (5 - a)
    return total * 2.5


def summarise(rows: list[dict]) -> dict:
    scores, bad = {}, []
    for r in rows:
        pid = r.get("participant_id") or "?"
        try:
            scores[pid] = score_row(r)
        except ValueError as exc:
            bad.append({"participant_id": pid, "problem": str(exc)})
    vals = list(scores.values())
    groups: dict[str, list[float]] = {}
    for r in rows:
        if r.get("group") and r.get("participant_id") in scores:
            groups.setdefault(r["group"], []).append(scores[r["participant_id"]])
    mean = statistics.mean(vals) if vals else None
    return {"n": len(vals), "mean": round(mean, 1) if mean is not None else None,
            "sd": round(statistics.stdev(vals), 1) if len(vals) > 1 else None,
            "min": min(vals) if vals else None, "max": max(vals) if vals else None,
            "target": TARGET, "pass": bool(vals) and mean >= TARGET,
            "by_group": {g: {"n": len(v), "mean": round(statistics.mean(v), 1)} for g, v in groups.items()},
            "scores": scores, "rejected_rows": bad,
            "warning": "fewer than 5 participants; treat as indicative only" if len(vals) < 5 else None}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("responses", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    s = summarise(read_csv(args.responses))
    print(f"n={s['n']} mean={s['mean']} sd={s['sd']} target>={TARGET} -> {'PASS' if s['pass'] else 'FAIL'}")
    for g, v in s["by_group"].items():
        print(f"  {g}: n={v['n']} mean={v['mean']}")
    if s["warning"]:
        print("WARNING:", s["warning"])
    for b in s["rejected_rows"]:
        print("REJECTED:", b)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        # aggregated output only: drop per-participant scores
        agg = {k: v for k, v in s.items() if k != "scores"}
        args.out.write_text(json.dumps(agg, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
