"""Score System Usability Scale (SUS) responses and task completion.

Input CSV columns: participant_id, group (profile role), q1..q10 (whole numbers 1-5) and optional
task1..task5 (yes = completed without help, no = not completed, blank = not attempted).
Use anonymous ids (P01, P02...); never put names in this file.

Scoring (Brooke, 1996): odd items contribute (answer - 1), even items contribute (5 - answer);
the sum of the 10 contributions is multiplied by 2.5, giving 0-100. A row with a missing or invalid answer,
or a repeated participant_id, is rejected and listed.

Usage:
  python scripts/score_sus.py evaluation/usability/sus_responses.csv --out evaluation/results/final/sus_summary.json

Exit code: 0 = all rows used, 1 = some rows rejected or the file cannot be read.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

from iars_data import read_csv

TARGET = 68.0
MIN_PARTICIPANTS = 8
TASKS = tuple(f"task{i}" for i in range(1, 6))


def score_row(row: dict) -> float:
    total = 0
    for i in range(1, 11):
        raw = row.get(f"q{i}")
        if raw is None:
            raise ValueError(f"q{i} missing")
        if raw not in ("1", "2", "3", "4", "5"):
            raise ValueError(f"q{i}='{raw}' is not a whole number from 1 to 5")
        answer = int(raw)
        total += (answer - 1) if i % 2 == 1 else (5 - answer)
    return total * 2.5


def check_tasks(row: dict) -> None:
    for task in TASKS:
        if (row.get(task) or "").lower() not in ("", "yes", "no"):
            raise ValueError(f"{task}='{row[task]}' must be yes, no or blank")


def task_completion(rows: list[dict]) -> dict:
    per_task = {}
    for task in TASKS:
        answers = [row[task].lower() for row in rows if row.get(task)]
        if answers:
            done = answers.count("yes")
            per_task[task] = {"attempted": len(answers), "completed": done, "rate_pct": round(100 * done / len(answers), 1)}
    attempted = sum(t["attempted"] for t in per_task.values())
    completed = sum(t["completed"] for t in per_task.values())
    return {"attempted": attempted, "completed": completed,
            "rate_pct": round(100 * completed / attempted, 1) if attempted else None, "per_task": per_task}


def summarise(rows: list[dict]) -> dict:
    rows = [r for r in rows if any(r.values())]
    seen = Counter(r.get("participant_id") for r in rows)
    scores, used, bad = {}, [], []
    for r in rows:
        pid = r.get("participant_id")
        try:
            if not pid:
                raise ValueError("participant_id missing")
            if seen[pid] > 1:
                raise ValueError("participant_id used more than once")
            check_tasks(r)
            scores[pid] = score_row(r)
            used.append(r)
        except ValueError as exc:
            bad.append({"participant_id": pid or "?", "problem": str(exc)})
    vals = list(scores.values())
    groups: dict[str, list[float]] = {}
    for r in used:
        if r.get("group"):
            groups.setdefault(r["group"], []).append(scores[r["participant_id"]])
    mean = statistics.mean(vals) if vals else None
    return {"n": len(vals), "mean": round(mean, 1) if mean is not None else None,
            "sd": round(statistics.stdev(vals), 1) if len(vals) > 1 else None,
            "min": min(vals) if vals else None, "max": max(vals) if vals else None,
            "target": TARGET, "pass": bool(vals) and mean >= TARGET,
            "by_group": {g: {"n": len(v), "mean": round(statistics.mean(v), 1)} for g, v in groups.items()},
            "task_completion": task_completion(used), "scores": scores, "rejected_rows": bad,
            "warning": (f"fewer than {MIN_PARTICIPANTS} participants (design report minimum); indicative only"
                        if len(vals) < MIN_PARTICIPANTS else None)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("responses", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    try:
        s = summarise(read_csv(args.responses))
    except UnicodeDecodeError:
        print("The file is not UTF-8; in Excel use Save As > CSV UTF-8.")
        return 1
    print(f"n={s['n']} mean={s['mean']} sd={s['sd']} target>={TARGET} -> {'PASS' if s['pass'] else 'FAIL'}")
    for g, v in s["by_group"].items():
        print(f"  {g}: n={v['n']} mean={v['mean']}")
    tasks = s["task_completion"]
    print(f"tasks completed: {tasks['completed']}/{tasks['attempted']} ({tasks['rate_pct']}%)")
    if s["warning"]:
        print("WARNING:", s["warning"])
    for b in s["rejected_rows"]:
        print("REJECTED:", b)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        public = {k: v for k, v in s.items() if k != "scores"}
        args.out.write_text(json.dumps(public, indent=2), encoding="utf-8")
    return 1 if s["rejected_rows"] else 0


if __name__ == "__main__":
    sys.exit(main())
