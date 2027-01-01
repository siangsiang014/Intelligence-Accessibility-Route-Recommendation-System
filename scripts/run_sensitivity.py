"""Sensitivity of the recommended route to the fuzzy parameters (design report section 6).

Changes slope_a and slope_b by +/-1 degree and width_w by +/-0.1 m, one at a time, and reports how often the
chosen route changes. Uses only the calibration pairs of the pairs file, never the test pairs. The parameters are
changed in memory; app/cognitive/mobility_profiles.py is not edited.

Usage:
  python scripts/run_sensitivity.py --data data/processed --pairs evaluation/queries/pairs_final.json --out evaluation/results/final

Outputs in --out: sensitivity.csv, sensitivity.md
"""
from __future__ import annotations

import argparse
import csv
import sys
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

from generate_queries import load_pairs
from iars_app import AppGraph
from iars_data import Graph, load_dataset, validate
from iars_eval import PROFILES, WEATHERS

from app.cognitive import fuzzy_engine
from app.cognitive.mobility_profiles import MOBILITY_PROFILES
from app.cognitive.route_engine import recommend_route

CHANGES = (("slope_a", -1.0), ("slope_a", 1.0), ("slope_b", -1.0), ("slope_b", 1.0), ("width_w", -0.1), ("width_w", 0.1))


@contextmanager
def changed(profile: str, parameter: str, delta: float):
    original = MOBILITY_PROFILES[profile]
    params = original.fuzzy_params
    MOBILITY_PROFILES[profile] = replace(original, fuzzy_params=replace(params, **{parameter: round(getattr(params, parameter) + delta, 3)}))
    fuzzy_engine.reset_cache()
    try:
        yield
    finally:
        MOBILITY_PROFILES[profile] = original
        fuzzy_engine.reset_cache()


def run(data_dir: Path, pairs_file: Path) -> tuple[list[dict], bool]:
    ds = load_dataset(data_dir)
    spec = load_pairs(pairs_file, Graph(ds))
    if not spec["calibration_pairs"]:
        raise SystemExit("pairs file: calibration_pairs is empty")
    nodes, edges, _ = AppGraph(data_dir).read()

    def routes(profile):
        out = []
        for a, b in spec["calibration_pairs"]:
            for weather in WEATHERS:
                res = recommend_route(nodes=nodes, edges=edges, start_node=a, end_node=b, profile=profile, weather=weather,
                                      query_time=spec["time"])
                out.append(res.get("edge_ids") if res["reachable"] else None)
        return out

    rows = []
    for profile in PROFILES:
        before = routes(profile)
        for parameter, delta in CHANGES:
            with changed(profile, parameter, delta):
                after = routes(profile)
            compared = [(x, y) for x, y in zip(before, after) if x is not None]
            moved = sum(x != y for x, y in compared)
            rows.append({"profile": profile, "parameter": parameter, "change": f"{delta:+g}", "routes": len(compared), "routes_changed": moved,
                         "changed_pct": round(100 * moved / len(compared), 1) if compared else None})
    return rows, ds.is_synthetic


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--pairs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if any(i.level == "error" for i in validate(load_dataset(args.data))):
        print("Dataset has validation errors; run scripts/validate_data.py first.")
        return 1
    rows, synthetic = run(args.data, args.pairs)
    total, moved = sum(r["routes"] for r in rows), sum(r["routes_changed"] for r in rows)
    lines = ["# Parameter sensitivity on the calibration pairs", ""]
    if synthetic:
        lines += ["> **NOT EVIDENCE.** Data is SYNTHETIC.", ""]
    lines += [f"The chosen route changed in {moved} of {total} comparisons.", "",
              "| Profile | Parameter | Change | Routes changed |", "|---|---|---|---|"]
    lines += [f"| {r['profile']} | {r['parameter']} | {r['change']} | {r['routes_changed']}/{r['routes']} |" for r in rows]
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "sensitivity.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (args.out / "sensitivity.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
