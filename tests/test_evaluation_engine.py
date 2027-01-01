"""Checks that the evaluation tools agree with the application (needs requirements.txt)."""
from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for folder in (ROOT, ROOT / "scripts"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import generate_queries
import iars_data
import iars_eval
import run_benchmark
import run_failure_cases
import run_sensitivity
from app.cognitive.mobility_profiles import MOBILITY_PROFILES, VALID_PROFILES
from app.cognitive.rule_engine import check_edge
from iars_app import AppGraph
from iars_design import DesignMetrics

SYN = ROOT / "data" / "sample" / "synthetic"
PAIRS = ROOT / "evaluation" / "queries" / "pairs_synthetic.json"
ADAPTERS = {"engine": ROOT / "evaluation" / "adapters" / "iars_adapter.py", "weighted": ROOT / "evaluation" / "weighted_baseline.py"}


@pytest.fixture(scope="module")
def bdef():
    return iars_eval.load_barrier_def()


@pytest.fixture(scope="module")
def graph():
    return iars_data.Graph(iars_data.load_dataset(SYN))


def load(path):
    return run_benchmark.load_adapter(path)


def test_profiles_and_thresholds_match_the_engine(bdef):
    assert iars_eval.PROFILES == VALID_PROFILES
    assert set(bdef["profiles"]) == set(VALID_PROFILES)
    for name, profile in MOBILITY_PROFILES.items():
        ours = bdef["profiles"][name]
        assert ours["max_slope_deg"] == profile.fuzzy_params.slope_b
        assert ours["min_width_m"] == profile.fuzzy_params.width_w
        assert ours["hard"] == {
            "stairs": profile.exclude_steps,
            "uncut_kerb": profile.exclude_uncut_kerb,
            "max_slope_deg": profile.max_slope_deg,
            "min_width_m": profile.min_width_m,
            "disputed": not profile.allow_disputed,
        }


def test_hard_rules_agree_with_rule_engine(bdef):
    grid = itertools.product(("yes", "no"), (None, 3), ("none", "uncut", "unknown"), (0.8, 0.815, 1.5, None),
                             (2.0, 8.0, 8.1), ("verified", "disputed"), (None, "07:30-18:00"), ("no", "yes"), ("yes", "no"))
    for stairs, count, kerb, width, slope, status, hours, blocked, service in grid:
        ours = {"stairs": stairs, "stair_count": count, "kerb": kerb, "width_m": width, "slope_deg": slope,
                "verification_status": status, "open_hours": hours, "is_blocked": blocked, "in_service": service}
        theirs = {**ours, "is_blocked": blocked == "yes", "in_service": service == "yes"}
        for profile in VALID_PROFILES:
            allowed, _ = check_edge(theirs, profile, "20:00")
            assert allowed == (not iars_eval.hard_violations(ours, profile, "20:00", bdef)), (profile, ours)


def test_synthetic_csv_imports_into_sqlite():
    source = AppGraph(SYN)
    assert source.counts == {"buildings": 6, "nodes": 12, "edges": 34}
    edges = {e["edge_id"]: e for e in source.read()[1]}
    assert edges["OUT_E16"]["open_hours"] == "07:30-18:00"
    assert edges["OUT_E17"]["is_blocked"] == 1
    assert edges["OUT_E15_REV"]["kerb"] == "uncut"
    assert edges["OUT_E12"]["stairs"] == "unknown"


@pytest.mark.parametrize("name", ADAPTERS)
def test_adapters_return_valid_routes(name, graph, bdef):
    recommend = load(ADAPTERS[name]).make_recommender(SYN, graph, bdef)
    answered = 0
    for q in generate_queries.generate(SYN)["queries"]:
        res = recommend(q)
        possible = iars_eval.hard_constraint_reachable(graph, q["origin"], q["destination"], q["profile"], q["time"], bdef)
        assert res["found"] == possible, q["query_id"]
        if res["found"]:
            answered += 1
            assert iars_eval.route_is_connected(graph, q["origin"], q["destination"], res["route"])
            metrics = iars_eval.route_metrics(graph, res["route"], q["profile"], q["weather"], q["time"], bdef)
            assert metrics["hard_violations"] == 0, metrics
            assert res["explanation"]
    assert answered > 20


def test_weighted_factor_stays_in_engine_range():
    module = load(ADAPTERS["weighted"])
    worst = {"slope_deg": 40.0, "width_m": 0.3, "surface": "dirt", "covered": "no", "stair_count": 40}
    best = {"slope_deg": 0.0, "width_m": 3.0, "surface": "smooth_paved", "covered": "yes", "stair_count": 0}
    for profile in MOBILITY_PROFILES.values():
        assert module.linear_factor(worst, profile, "raining") == pytest.approx(3.0)
        assert module.linear_factor(best, profile, "raining") == pytest.approx(1.0)


def test_benchmark_writes_three_way_comparison(tmp_path, monkeypatch):
    queries = tmp_path / "queries.json"
    queries.write_text(json.dumps(generate_queries.generate(SYN)), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["run_benchmark.py", "--data", str(SYN), "--queries", str(queries), "--repeats", "1",
                                      "--out", str(tmp_path / "out")])
    assert run_benchmark.main() == 0
    result = json.loads((tmp_path / "out" / "results.json").read_text(encoding="utf-8"))
    assert set(result["summary"]["comparison"]["systems"]) == {"distance_only", "weighted", "engine"}
    assert result["meta"]["synthetic"] is True
    assert "NOT EVIDENCE" in (tmp_path / "out" / "summary.md").read_text(encoding="utf-8")
    design = result["summary"]["design"]
    assert [c[0] for c in design["criteria"]] == ["1", "2", "3", "4", "5", "6a", "6b", "7", "8", "9", "10"]
    assert sum(p["queries"] for p in design["per_profile"].values()) == design["all"]["queries"] == 32
    for name in ("comparison.csv", "per_profile.csv", "per_query.csv", "failure_analysis.csv"):
        assert (tmp_path / "out" / name).exists()


def test_design_metrics_definitions(graph, bdef):
    metrics = DesignMetrics(SYN, graph, bdef)
    q = {"profile": "wheelchair", "weather": "clear", "time": "10:00", "origin": "OUT_J02", "destination": "OUT_J04"}
    stairs = metrics.barriers(["OUT_E05"], q)
    assert (stairs["hard"], stairs["difficult"], stairs["barriers"]) == (1, 0, 1)
    assert stairs["barrier_m"] == graph.edges["OUT_E05"]["distance_m"]
    for query in generate_queries.generate(SYN, pairs_file=PAIRS)["queries"]:
        if query["category"] != "standard":
            continue
        base = iars_eval.distance_only_baseline(graph, query["origin"], query["destination"])
        row = metrics.evaluate(query, base, base, repeats=1)
        assert row["search_cost_equal"] is True
        assert row["astar_expanded"] <= row["dijkstra_expanded"]
        assert row["d_6a"] is True
        assert row["d_6b"] in (None, False)
        if row["d_hard"] == 0:
            assert row["d_fewest_possible"] <= row["d_barriers"]


def test_failure_cases_on_synthetic_graph():
    summary = run_failure_cases.run(SYN)
    status = {r["id"]: r["status"] for r in summary["results"]}
    assert list(status) == [f"E{i}" for i in range(1, 9)]
    assert {status[c] for c in ("E2", "E4", "E6", "E7", "E8")} == {"PASS"}
    assert status["E5"] == "MANUAL"
    assert summary["pass"] is not True


def test_sensitivity_restores_the_engine_parameters():
    before = {name: p.fuzzy_params for name, p in MOBILITY_PROFILES.items()}
    rows, synthetic = run_sensitivity.run(SYN, PAIRS)
    assert synthetic and len(rows) == 24
    assert {name: p.fuzzy_params for name, p in MOBILITY_PROFILES.items()} == before
