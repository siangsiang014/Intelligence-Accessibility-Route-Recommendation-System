"""Generate the benchmark route queries for a dataset.

Main set (design report section 6): --pairs FILE with 5 chosen test pairs -> 5 x 4 profiles x 2 weather
states = 40 queries at one fixed time within lift hours. The file also lists calibration pairs, which must
not be test pairs (scripts/run_sensitivity.py uses them).

Second set (without --pairs), 32 random queries: 4 profiles x 2 weather states x 4 queries, origin/destination being
entrances of two different buildings. Pairs are drawn at random (fixed seed) WITHOUT looking at
the route outcome, so the set is not tuned to favour the recommender. When there are fewer pairs than
queries, each profile/weather combination draws its own pairs without repeating one. Plus edge-case queries
(identical endpoints; a pair unreachable under a profile's hard constraints), reported separately.

Usage:
  python scripts/generate_queries.py --data data/processed --pairs evaluation/queries/pairs_final.json --out evaluation/queries/queries_final.json
  python scripts/generate_queries.py --data data/processed --out evaluation/queries/queries.json
  python scripts/generate_queries.py --data data/sample/synthetic --out evaluation/queries/queries_synthetic.json
"""
from __future__ import annotations

import argparse
import itertools
import json
import random
from pathlib import Path

from iars_data import REPO_ROOT, Graph, is_open_at, load_dataset
from iars_eval import PROFILES, WEATHERS, hard_constraint_reachable, load_barrier_def, distance_only_baseline

TIMES = ("10:00", "20:00")  # one daytime and one after-hours query per combination pair


def resolve(graph: Graph, place: str) -> str:
    if place in graph.nodes:
        return place
    entrances = (graph.buildings.get(place) or {}).get("entrance_node_ids")
    if not entrances:
        raise SystemExit(f"pairs file: '{place}' is not a node_id or a building with entrances")
    return entrances[0]


def load_pairs(path: Path, graph: Graph) -> dict:
    spec = json.loads(Path(path).read_text(encoding="utf-8"))
    out = {"time": spec["time"]}
    for key in ("test_pairs", "calibration_pairs"):
        out[key] = [(resolve(graph, a), resolve(graph, b)) for a, b in spec[key]]
        if len({frozenset(pair) for pair in out[key]}) != len(out[key]):
            raise SystemExit(f"pairs file: {key} repeats a pair")
        for a, b in out[key]:
            if a == b or distance_only_baseline(graph, a, b) is None:
                raise SystemExit(f"pairs file: {a} -> {b} is not a connected pair of different places")
    if len(out["test_pairs"]) != 5:
        raise SystemExit(f"pairs file: the design report needs 5 test pairs, found {len(out['test_pairs'])}")
    if {frozenset(x) for x in out["test_pairs"]} & {frozenset(x) for x in out["calibration_pairs"]}:
        raise SystemExit("pairs file: a calibration pair is also a test pair")
    closed = [e["edge_id"] for e in graph.edges.values() if e["edge_type"] == "lift" and not is_open_at(e["open_hours"], out["time"])]
    if closed:
        raise SystemExit(f"pairs file: time {out['time']} is outside the hours of lift {', '.join(closed)}")
    return out


def generate(data_dir: Path, per_combo: int = 4, seed: int = 2026, pairs_file: Path | None = None) -> dict:
    ds = load_dataset(data_dir)
    graph = Graph(ds)
    bdef = load_barrier_def()
    entrances = sorted(n["node_id"] for n in ds.nodes if n["node_type"] == "entrance")
    pairs = [(a, b) for a, b in itertools.permutations(entrances, 2)
             if graph.nodes[a]["building_id"] != graph.nodes[b]["building_id"]
             and distance_only_baseline(graph, a, b) is not None]
    combos = [(p, w) for p in PROFILES for w in WEATHERS]
    need = per_combo * len(combos)
    rng = random.Random(seed)
    queries = []
    if pairs_file:
        spec = load_pairs(pairs_file, graph)
        for o, d in spec["test_pairs"]:
            for profile, weather in combos:
                queries.append({"query_id": f"Q{len(queries) + 1:02d}", "category": "standard", "profile": profile,
                                "weather": weather, "origin": o, "destination": d, "time": spec["time"], "note": ""})
        selection = "5 chosen pairs x every profile x every weather state (design report section 6)"
    else:
        if len(pairs) < per_combo:
            raise SystemExit(f"only {len(pairs)} connected entrance pairs between different buildings; need {per_combo}")
        if len(pairs) >= need:
            chosen = rng.sample(pairs, need)
        else:
            draws = [rng.sample(pairs, per_combo) for _ in combos]
            chosen = [draw[k] for k in range(per_combo) for draw in draws]
        for i, (o, d) in enumerate(chosen):
            profile, weather = combos[i % len(combos)]
            queries.append({"query_id": f"Q{i + 1:02d}", "category": "standard", "profile": profile, "weather": weather,
                            "origin": o, "destination": d, "time": TIMES[(i // len(combos)) % 2], "note": ""})

        selection = "random pairs of entrances from different buildings; not filtered by route outcome"

    standard = len(queries)
    n = len(queries)
    first = entrances[0]
    queries.append({"query_id": f"Q{n + 1:02d}", "category": "edge", "profile": "pedestrian", "weather": "clear",
                    "origin": first, "destination": first, "time": TIMES[0], "note": "identical endpoints (zero distance)"})
    n += 1
    for profile in PROFILES:
        for o, d in pairs:
            if not hard_constraint_reachable(graph, o, d, profile, TIMES[0], bdef):
                n += 1
                queries.append({"query_id": f"Q{n:02d}", "category": "edge", "profile": profile, "weather": "clear",
                                "origin": o, "destination": d, "time": TIMES[0],
                                "note": "reachable only by breaking a hard rule; expect 'no route'"})
                break
    return {"meta": {"data_dir": Path(data_dir).as_posix(), "seed": None if pairs_file else seed, "synthetic": ds.is_synthetic,
                     "standard_queries": standard, "edge_queries": len(queries) - standard, "selection": selection},
            "queries": queries}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=REPO_ROOT / "evaluation" / "queries" / "queries.json")
    ap.add_argument("--pairs", type=Path, help="JSON with time, test_pairs and calibration_pairs")
    ap.add_argument("--per-combo", type=int, default=4, help="queries per profile/weather combination (min 4 for 32)")
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()
    out = generate(args.data, args.per_combo, args.seed, args.pairs)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2), encoding="utf-8")
    m = out["meta"]
    print(f"wrote {m['standard_queries']} standard + {m['edge_queries']} edge queries to {args.out}"
          + (" (SYNTHETIC data)" if m["synthetic"] else ""))


if __name__ == "__main__":
    main()
