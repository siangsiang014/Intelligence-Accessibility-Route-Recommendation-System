"""Run the evaluation: project engine vs distance-only Dijkstra vs simple weighted baseline.

For every query it records barriers, extra distance, response time, explanation presence and
wheelchair stair avoidance, then checks the proposal's success criteria (section 2.2).

Usage:
  python scripts/run_benchmark.py --data data/processed --queries evaluation/queries/queries.json \
      --out evaluation/results/final
  python scripts/run_benchmark.py --data data/sample/synthetic --queries evaluation/queries/queries_synthetic.json \
      --out evaluation/results/dev_runs/engine

The default adapter (project engine) and the weighted baseline need requirements.txt. Without it, test the
harness with --adapter evaluation/adapters/dev_stub.py --no-ablation. Synthetic or stub runs are NOT evidence.

Outputs in --out: per_query.csv, comparison.csv, results.json, summary.md
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import statistics
import sys
import time
from datetime import date
from pathlib import Path

from iars_data import REPO_ROOT, Graph, completeness, load_dataset, validate
from iars_eval import (distance_only_baseline, hard_constraint_reachable, load_barrier_def,
                       route_is_connected, route_metrics, PROFILES, WEATHERS)

DEFAULT_ADAPTER = REPO_ROOT / "evaluation" / "adapters" / "iars_adapter.py"
DEFAULT_ABLATION = REPO_ROOT / "evaluation" / "weighted_baseline.py"
TARGETS = {"response_ms": 2000.0, "barrier_win_pct": 80.0, "extra_distance_pct": 50.0, "sus": 68.0}


def load_adapter(path: Path):
    spec = importlib.util.spec_from_file_location(f"benchmark_{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def pct(n, d):
    return round(100.0 * n / d, 1) if d else None


def p95(values):
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, math.ceil(0.95 * len(s)) - 1)]


def evaluate_query(q, graph, recommend, bdef, repeats):
    row = {"query_id": q["query_id"], "category": q["category"], "profile": q["profile"], "weather": q["weather"],
           "time": q["time"], "origin": q["origin"], "destination": q["destination"], "status": "", "found": False}
    base_route = distance_only_baseline(graph, q["origin"], q["destination"])
    if base_route is None:
        row["status"] = "no_baseline_route"  # dataset gap, not a recommender failure
        return row
    base = route_metrics(graph, base_route, q["profile"], q["weather"], q["time"], bdef)
    row.update(base_length_m=base["length_m"], base_barriers=base["barriers"], base_hard_violations=base["hard_violations"])

    times, result = [], None
    for _ in range(max(1, repeats)):
        t0 = time.perf_counter()
        result = recommend(q)
        times.append((time.perf_counter() - t0) * 1000.0)
    row["time_ms"] = round(statistics.median(times), 3)
    row["first_call_ms"] = round(times[0], 3)

    if not result.get("found"):
        row["status"] = "no_route"
        row["reachable_under_hard_constraints"] = hard_constraint_reachable(
            graph, q["origin"], q["destination"], q["profile"], q["time"], bdef)
        return row
    route = list(result.get("route") or [])
    if not route_is_connected(graph, q["origin"], q["destination"], route):
        row["status"] = "invalid_route"  # adapter returned edges that do not link origin to destination
        return row

    rec = route_metrics(graph, route, q["profile"], q["weather"], q["time"], bdef)
    expl = result.get("explanation")
    row.update(found=True, status="ok", rec_length_m=rec["length_m"], rec_barriers=rec["barriers"],
               rec_hard_violations=rec["hard_violations"], unknown_attribute_edges=rec["unknown_attribute_edges"],
               has_explanation=bool(expl and str(expl).strip()), n_warnings=len(result.get("warnings") or []),
               rec_hard_violation_list=" ".join(rec["hard_violation_list"]),
               rec_stairs=rec["stairs_edges"], base_route=" ".join(base_route), rec_route=" ".join(route))
    if base["length_m"] > 0:
        row["extra_distance_pct"] = round(100.0 * (rec["length_m"] - base["length_m"]) / base["length_m"], 1)
    else:
        row["extra_distance_pct"] = 0.0
    row["fewer_barriers"] = rec["barriers"] < base["barriers"]
    row["not_worse"] = rec["barriers"] <= base["barriers"]
    return row


def compare_systems(rows, ablation_rows):
    """Barriers and distance of the three systems over the standard queries all of them answered."""
    other = {r["query_id"]: r for r in ablation_rows}
    pairs = [(r, other[r["query_id"]]) for r in rows
             if r["category"] == "standard" and r["status"] == "ok" and other[r["query_id"]]["status"] == "ok"]
    if not pairs:
        return None
    n = len(pairs)

    def line(barriers, lengths, violations, times):
        base = [e["base_length_m"] for e, _ in pairs]
        extra = [100.0 * (x - b) / b if b else 0.0 for x, b in zip(lengths, base)]
        return {"barriers_total": sum(barriers), "barriers_mean": round(sum(barriers) / n, 2),
                "length_mean_m": round(sum(lengths) / n, 1), "extra_distance_mean_pct": round(sum(extra) / n, 1),
                "extra_distance_max_pct": round(max(extra), 1), "routes_breaking_hard_rules": sum(v > 0 for v in violations),
                "fewer_barriers_than_distance_only_pct": pct(sum(x < e["base_barriers"] for x, (e, _) in zip(barriers, pairs)), n),
                "median_ms": round(statistics.median(times), 3) if times else None}

    def system(rs):
        return line([r["rec_barriers"] for r in rs], [r["rec_length_m"] for r in rs],
                    [r["rec_hard_violations"] for r in rs], [r["time_ms"] for r in rs])

    engine, weighted = [e for e, _ in pairs], [w for _, w in pairs]
    return {"queries_compared": n,
            "systems": {"distance_only": line([e["base_barriers"] for e in engine], [e["base_length_m"] for e in engine],
                                              [e["base_hard_violations"] for e in engine], []),
                        "weighted": system(weighted), "engine": system(engine)},
            "engine_vs_weighted": {"same_route": sum(e["rec_route"] == w["rec_route"] for e, w in pairs),
                                   "engine_fewer_barriers": sum(e["rec_barriers"] < w["rec_barriers"] for e, w in pairs),
                                   "equal_barriers": sum(e["rec_barriers"] == w["rec_barriers"] for e, w in pairs),
                                   "engine_more_barriers": sum(e["rec_barriers"] > w["rec_barriers"] for e, w in pairs)}}


def summarise(rows, sus, completeness_info):
    std = [r for r in rows if r["category"] == "standard"]
    ok = [r for r in std if r["status"] == "ok"]
    s = {"queries_total": len(rows), "standard": len(std), "edge": len(rows) - len(std),
         "standard_ok": len(ok), "standard_no_route": sum(r["status"] == "no_route" for r in std),
         "standard_invalid_route": sum(r["status"] == "invalid_route" for r in std),
         "standard_no_baseline": sum(r["status"] == "no_baseline_route" for r in std)}
    s["hard_rule_violations"] = [{"query_id": r["query_id"], "profile": r["profile"], "violations": r["rec_hard_violation_list"]}
                                 for r in rows if r.get("rec_hard_violations")]
    s["no_route_but_reachable"] = [r["query_id"] for r in rows if r.get("reachable_under_hard_constraints")]
    s["coverage"] = {f"{p}/{w}": sum(r["profile"] == p and r["weather"] == w for r in std) for p in PROFILES for w in WEATHERS}

    wc = [r for r in ok if r["profile"] == "wheelchair"]
    stair_fail = [r["query_id"] for r in wc if r["rec_stairs"] > 0 or r["rec_hard_violations"] > 0]
    wc_nr = [r["query_id"] for r in std if r["profile"] == "wheelchair" and r["status"] == "no_route"]
    s["c2_wheelchair_no_stairs"] = {"checked": len(wc), "violations": stair_fail, "no_route": wc_nr, "pass": bool(wc) and not stair_fail}

    times = [r["time_ms"] for r in rows if "time_ms" in r]
    first = [r["first_call_ms"] for r in rows if "first_call_ms" in r]
    s["c3_response_time"] = {"max_ms": max(times) if times else None, "p95_ms": p95(times),
                             "median_ms": statistics.median(times) if times else None,
                             "max_first_call_ms": max(first) if first else None,
                             "pass": bool(times) and max(times) < TARGETS["response_ms"]}

    wins = sum(r["fewer_barriers"] for r in ok)
    base_has = [r for r in ok if r["base_barriers"] > 0]
    s["c4_barriers"] = {"strict_fewer_pct_all": pct(wins, len(ok)),
                        "strict_fewer_pct_where_baseline_has_barriers": pct(sum(r["fewer_barriers"] for r in base_has), len(base_has)),
                        "baseline_already_barrier_free": len(ok) - len(base_has),
                        "worse": sum(r["rec_barriers"] > r["base_barriers"] for r in ok),
                        "pass_literal": bool(ok) and pct(wins, len(ok)) >= TARGETS["barrier_win_pct"],
                        "pass_where_baseline_has_barriers": bool(base_has) and
                        pct(sum(r["fewer_barriers"] for r in base_has), len(base_has)) >= TARGETS["barrier_win_pct"]}

    over = [r for r in ok if r["extra_distance_pct"] > TARGETS["extra_distance_pct"]]
    s["c5_extra_distance"] = {"max_pct": max((r["extra_distance_pct"] for r in ok), default=None),
                              "mean_pct": round(statistics.mean(r["extra_distance_pct"] for r in ok), 1) if ok else None,
                              "exceeding": [{"query_id": r["query_id"], "extra_pct": r["extra_distance_pct"],
                                             "baseline_violates_hard_constraint": r["base_hard_violations"] > 0} for r in over],
                              "pass": bool(ok) and not over,
                              "pass_excluding_hard_constraint_detours": bool(ok) and not [r for r in over if r["base_hard_violations"] == 0]}

    found = [r for r in rows if r["found"]]
    s["c6_explanations"] = {"routes": len(found), "with_explanation": sum(r["has_explanation"] for r in found),
                            "pass": bool(found) and all(r["has_explanation"] for r in found)}
    s["c1_data_completeness"] = completeness_info
    s["c7_sus"] = sus
    s["edge_cases"] = [{"query_id": r["query_id"], "note": r.get("note", ""), "status": r["status"],
                        "length_m": r.get("rec_length_m")} for r in rows if r["category"] == "edge"]
    return s


def write_summary(path, s, meta):
    def mark(v):
        return "PASS" if v is True else "FAIL" if v is False else "n/a"

    L = ["# Benchmark summary", ""]
    if meta["synthetic"] or meta["stub"]:
        L += ["> **NOT EVIDENCE.** " + ("Data is SYNTHETIC. " if meta["synthetic"] else "")
              + ("Recommender is the DEV STUB, not the project system. " if meta["stub"] else "")
              + "This run only checks that the harness works.", ""]
    L += [f"- Data: `{meta['data']}`", f"- Queries: `{meta['queries']}` ({s['standard']} standard, {s['edge']} edge)",
          f"- Recommender: {meta['adapter']}", f"- Barrier definition v{meta['barrier_version']}: {meta['barrier_status']}", "",
          f"Standard queries answered: {s['standard_ok']}/{s['standard']} "
          f"(no route: {s['standard_no_route']}, invalid route: {s['standard_invalid_route']}, no baseline: {s['standard_no_baseline']})", "",
          "| # | Criterion (proposal 2.2) | Target | Measured | Result |", "|---|---|---|---|---|"]
    c1, c2, c3, c4, c5, c6, c7 = (s[k] for k in ("c1_data_completeness", "c2_wheelchair_no_stairs", "c3_response_time",
                                                 "c4_barriers", "c5_extra_distance", "c6_explanations", "c7_sus"))
    L += [f"| 1 | Walkways have stairs/ramp/slope/width/cover | every walkway | {c1['edges_complete']}/{c1['edges_total']} edges complete ({c1['edges_complete_pct']}%) | {mark(c1['success_criterion_1_met'])} (>= {c1['target_pct']}% survey target: {mark(c1['target_met'])}) |",
          f"| 2 | Wheelchair routes contain no stairs | every query | {len(c2['violations'])} violations in {c2['checked']} routes; {len(c2['no_route'])} no-route | {mark(c2['pass'])} |",
          f"| 3 | Response time | < 2 s per request | max of medians {c3['max_ms']} ms, p95 {c3['p95_ms']} ms, slowest first call {c3['max_first_call_ms']} ms | {mark(c3['pass'])} |",
          f"| 4 | Fewer barriers than Dijkstra | >= 80% of queries | {c4['strict_fewer_pct_all']}% of all; {c4['strict_fewer_pct_where_baseline_has_barriers']}% where baseline had barriers | {mark(c4['pass_literal'])} (literal) / {mark(c4['pass_where_baseline_has_barriers'])} (where baseline had barriers) |",
          f"| 5 | Extra distance vs shortest | <= 50% | max {c5['max_pct']}%, mean {c5['mean_pct']}%, {len(c5['exceeding'])} over | {mark(c5['pass'])} ({mark(c5['pass_excluding_hard_constraint_detours'])} excluding hard-constraint detours) |",
          f"| 6 | Route has explanation | every route | {c6['with_explanation']}/{c6['routes']} | {mark(c6['pass'])} |",
          f"| 7 | SUS score | >= 68 | {('mean %.1f from %d participants' % (c7['mean'], c7['n'])) if c7 else 'no SUS data'} | {mark(c7['pass']) if c7 else 'n/a'} |", "",
          "Criteria for live location and PWA installation are manual checks and are not measured here.", "",
          "## Notes", "",
          f"- {c4['baseline_already_barrier_free']} queries already had a barrier-free shortest route, so strictly fewer barriers was impossible for them; the table shows both readings of the 80% target.",
          f"- Queries exceeding 50% extra distance: {json.dumps(c5['exceeding'])}",
          f"- Wheelchair no-route queries: {c2['no_route']}",
          f"- Routes that break a hard rule (any profile): {json.dumps(s['hard_rule_violations'])}",
          f"- 'No route' answers although a rule-abiding route exists: {s['no_route_but_reachable']}"]
    cmp_ = s.get("comparison")
    if cmp_:
        L += ["", f"## Three-way comparison ({cmp_['queries_compared']} standard queries answered by all)", "",
              "| System | Barriers (total / mean) | Fewer than distance-only | Mean length | Extra distance (mean / max) | Routes breaking hard rules | Median time |",
              "|---|---|---|---|---|---|---|"]
        labels = {"distance_only": "Distance-only Dijkstra", "weighted": "Weighted baseline", "engine": "Project engine"}
        for key, label in labels.items():
            r = cmp_["systems"][key]
            share = "-" if key == "distance_only" else f"{r['fewer_barriers_than_distance_only_pct']}%"
            ms = "-" if r["median_ms"] is None else f"{r['median_ms']} ms"
            L.append(f"| {label} | {r['barriers_total']} / {r['barriers_mean']} | {share} | {r['length_mean_m']} m | "
                     f"{r['extra_distance_mean_pct']}% / {r['extra_distance_max_pct']}% | {r['routes_breaking_hard_rules']} | {ms} |")
        v = cmp_["engine_vs_weighted"]
        L += ["", f"Engine against weighted baseline: same route {v['same_route']}, fewer barriers {v['engine_fewer_barriers']}, "
              f"equal {v['equal_barriers']}, more {v['engine_more_barriers']}."]
    if s["edge_cases"]:
        L += ["", "## Edge-case queries", ""] + [f"- {e['query_id']}: {e['note']} -> {e['status']}" for e in s["edge_cases"]]
    Path(path).write_text("\n".join(L) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--queries", type=Path, required=True)
    ap.add_argument("--adapter", type=Path, default=DEFAULT_ADAPTER)
    ap.add_argument("--ablation", type=Path, default=DEFAULT_ABLATION, help="second system for the 3-way comparison")
    ap.add_argument("--no-ablation", action="store_true")
    ap.add_argument("--barrier-def", type=Path, default=REPO_ROOT / "evaluation" / "barrier_definition.json")
    ap.add_argument("--sus", type=Path, help="sus_summary.json from scripts/score_sus.py")
    ap.add_argument("--repeats", type=int, default=3, help="timing repeats per query (median is reported)")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    ds = load_dataset(args.data)
    issues = validate(ds)
    if any(i.level == "error" for i in issues):
        print("Dataset has validation errors; run scripts/validate_data.py first.")
        return 1
    graph, bdef = Graph(ds), load_barrier_def(args.barrier_def)
    adapter = load_adapter(args.adapter)
    recommend = adapter.make_recommender(args.data, graph, bdef)
    queries = json.loads(args.queries.read_text(encoding="utf-8"))["queries"]
    rows = [evaluate_query(q, graph, recommend, bdef, args.repeats) | {"note": q.get("note", "")} for q in queries]
    ablation_rows = []
    if not args.no_ablation:
        weighted = load_adapter(args.ablation).make_recommender(args.data, graph, bdef)
        ablation_rows = [evaluate_query(q, graph, weighted, bdef, args.repeats) for q in queries]

    sus = json.loads(args.sus.read_text(encoding="utf-8")) if args.sus else None
    s = summarise(rows, sus, completeness(ds))
    s["comparison"] = compare_systems(rows, ablation_rows) if ablation_rows else None
    meta = {"data": args.data.as_posix(), "queries": args.queries.as_posix(), "synthetic": ds.is_synthetic,
            "stub": bool(getattr(adapter, "IS_STUB", False)), "adapter": getattr(adapter, "NAME", args.adapter.name),
            "barrier_status": bdef["status"], "barrier_version": bdef["version"],
            "run_date": date.today().isoformat()}

    args.out.mkdir(parents=True, exist_ok=True)
    cols = ["query_id", "category", "profile", "weather", "time", "origin", "destination", "status", "found", "base_length_m",
            "rec_length_m", "extra_distance_pct", "base_barriers", "rec_barriers", "fewer_barriers", "base_hard_violations",
            "rec_hard_violations", "rec_hard_violation_list", "rec_stairs", "unknown_attribute_edges", "has_explanation",
            "n_warnings", "time_ms", "first_call_ms", "reachable_under_hard_constraints", "base_route", "rec_route", "note"]
    with open(args.out / "per_query.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    (args.out / "results.json").write_text(json.dumps({"meta": meta, "summary": s, "rows": rows,
                                                         "ablation_rows": ablation_rows}, indent=2), encoding="utf-8")
    if s["comparison"]:
        with open(args.out / "comparison.csv", "w", encoding="utf-8", newline="") as fh:
            systems = s["comparison"]["systems"]
            w = csv.DictWriter(fh, fieldnames=["system", *systems["engine"]])
            w.writeheader()
            w.writerows({"system": name, **values} for name, values in systems.items())
    write_summary(args.out / "summary.md", s, meta)
    print((args.out / "summary.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
