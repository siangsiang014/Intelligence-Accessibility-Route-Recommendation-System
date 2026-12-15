"""Tests for the data and evaluation scripts. Run from the repo root:

    python -m unittest discover -s tests/unit -p "test_data_pipeline.py" -v
"""
import copy
import importlib.util
import json
import sys
import tempfile
import unittest
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import generate_queries  # noqa: E402
import iars_data as d  # noqa: E402
import iars_eval as ev  # noqa: E402
import osm_to_candidates  # noqa: E402
import score_sus  # noqa: E402

SYN = ROOT / "data" / "samples" / "synthetic"
AS_OF = date(2026, 12, 15)


def load_stub():
    spec = importlib.util.spec_from_file_location("dev_stub", ROOT / "evaluation" / "adapters" / "dev_stub.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.ds = d.load_dataset(SYN)

    def codes(self, ds):
        return Counter(i.code for i in d.validate(ds, as_of=AS_OF))

    def test_synthetic_sample_has_no_errors(self):
        issues = d.validate(self.ds, as_of=AS_OF)
        self.assertEqual([i for i in issues if i.level == "error"], [])

    def test_intentional_gaps_are_reported(self):
        c = self.codes(self.ds)
        self.assertEqual(c["INCOMPLETE_EDGE"], 1)  # E12
        self.assertEqual(c["STALE"], 1)  # E13
        self.assertEqual(c["LIFT_UNKNOWN"], 1)  # ANNEX
        self.assertFalse(d.completeness(self.ds)["success_criterion_1_met"])

    def test_distance_below_straight_line_breaks_admissibility(self):
        ds = copy.deepcopy(self.ds)
        ds.edges[0]["distance_m"] = 10.0
        self.assertIn("DIST_BELOW_STRAIGHT", self.codes(ds))

    def test_unknown_node_and_stairs_conflict(self):
        ds = copy.deepcopy(self.ds)
        ds.edges[0]["to_node"] = "NOPE"
        ds.edges[1]["stair_count"] = 4  # stairs=no
        c = self.codes(ds)
        self.assertIn("UNKNOWN_NODE", c)
        self.assertIn("STAIRS_CONFLICT", c)

    def test_disconnected_graph_warns(self):
        ds = copy.deepcopy(self.ds)
        ds.edges = [e for e in ds.edges if e["edge_id"] != "E14"]
        self.assertIn("DISCONNECTED", self.codes(ds))

    def test_bad_enum_is_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("nodes", "edges", "buildings"):
                (Path(tmp) / f"{name}.csv").write_text((SYN / f"{name}.csv").read_text(encoding="utf-8"), encoding="utf-8")
            p = Path(tmp) / "edges.csv"
            p.write_text(p.read_text(encoding="utf-8").replace(",smooth_paved,", ",marble,", 1), encoding="utf-8")
            self.assertIn("BAD_ENUM", Counter(i.code for i in d.load_dataset(Path(tmp)).issues))


class BarrierTests(unittest.TestCase):
    def setUp(self):
        self.g = d.Graph(d.load_dataset(SYN))
        self.bdef = ev.load_barrier_def()

    def barriers(self, eid, profile, weather="dry"):
        return ev.edge_barriers(self.g.edges[eid], profile, weather, self.bdef)

    def test_stairs_are_barrier_for_wheelchair_not_regular(self):
        self.assertIn("stairs", self.barriers("E05", "wheelchair")[0])
        self.assertNotIn("stairs", self.barriers("E05", "regular")[0])

    def test_rain_only_counts_uncovered_edges(self):
        self.assertNotIn("uncovered_in_rain", self.barriers("E02", "regular", "dry")[0])
        self.assertIn("uncovered_in_rain", self.barriers("E02", "regular", "rain")[0])
        self.assertNotIn("uncovered_in_rain", self.barriers("E01", "regular", "rain")[0])  # covered
        self.assertNotIn("uncovered_in_rain", self.barriers("E03", "regular", "rain")[0])  # partial

    def test_unknown_is_not_accessible_and_not_barrier(self):
        found, unknown = self.barriers("E12", "wheelchair")
        self.assertIn("stairs", unknown)
        self.assertNotIn("stairs", found)

    def test_narrow_slope_obstacle(self):
        found, _ = self.barriers("E08", "wheelchair")
        self.assertIn("narrow", found)
        self.assertIn("obstacle", found)
        self.assertIn("steep_slope", self.barriers("E04", "wheelchair")[0])


class RoutingAndBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.ds = d.load_dataset(SYN)
        self.g = d.Graph(self.ds)
        self.bdef = ev.load_barrier_def()

    def test_baseline_takes_stairs_shortcut(self):
        route = ev.distance_only_baseline(self.g, "J02", "J04")
        self.assertEqual(route, ["E05"])

    def test_dijkstra_same_node_and_unreachable(self):
        self.assertEqual(d.dijkstra(self.g, "J01", "J01", lambda e: e["distance_m"]), (0.0, []))
        self.assertIsNone(d.dijkstra(self.g, "J01", "J04", lambda e: None))

    def test_parallel_edges_are_kept_apart(self):
        route = ev.distance_only_baseline(self.g, "J03", "N24_E1")
        self.assertEqual(route, ["E10"])  # shorter stairs edge, not the ramp E11

    def test_stub_wheelchair_routes_never_use_stairs(self):
        recommend = load_stub().make_recommender(SYN, self.g, self.bdef)
        queries = generate_queries.generate(SYN)["queries"]
        checked = 0
        for q in queries:
            if q["profile"] != "wheelchair":
                continue
            res = recommend(q)
            if res["found"]:
                checked += 1
                self.assertTrue(ev.route_is_connected(self.g, q["origin"], q["destination"], res["route"]))
                self.assertEqual(ev.route_metrics(self.g, res["route"], "wheelchair", q["weather"], self.bdef)["hard_violations"], 0)
        self.assertGreater(checked, 0)

    def test_annex_unreachable_for_wheelchair_only(self):
        self.assertFalse(ev.hard_constraint_reachable(self.g, "J04", "ANNEX_E1", "wheelchair", "dry", self.bdef))
        self.assertTrue(ev.hard_constraint_reachable(self.g, "J04", "ANNEX_E1", "regular", "dry", self.bdef))

    def test_route_connectivity_check_rejects_wrong_edges(self):
        self.assertFalse(ev.route_is_connected(self.g, "J01", "J04", ["E05"]))


class QueryGeneratorTests(unittest.TestCase):
    def test_standard_set_covers_every_profile_and_weather(self):
        out = generate_queries.generate(SYN)
        std = [q for q in out["queries"] if q["category"] == "standard"]
        self.assertGreaterEqual(len(std), 30)
        combos = Counter((q["profile"], q["weather"]) for q in std)
        self.assertEqual(len(combos), 8)
        self.assertTrue(all(v == 4 for v in combos.values()))
        self.assertTrue(all(q["origin"] != q["destination"] for q in std))

    def test_is_deterministic(self):
        self.assertEqual(generate_queries.generate(SYN), generate_queries.generate(SYN))

    def test_edge_cases_present(self):
        notes = " ".join(q["note"] for q in generate_queries.generate(SYN)["queries"] if q["category"] == "edge")
        self.assertIn("identical endpoints", notes)
        self.assertIn("hard-barrier", notes)


class SusTests(unittest.TestCase):
    def row(self, odd, even):
        r = {"participant_id": "P01"}
        for i in range(1, 11):
            r[f"q{i}"] = str(odd if i % 2 else even)
        return r

    def test_extremes_and_midpoint(self):
        self.assertEqual(score_sus.score_row(self.row(5, 1)), 100.0)
        self.assertEqual(score_sus.score_row(self.row(1, 5)), 0.0)
        self.assertEqual(score_sus.score_row(self.row(3, 3)), 50.0)

    def test_invalid_answer_rejected(self):
        r = self.row(3, 3)
        r["q4"] = "6"
        self.assertEqual(score_sus.summarise([r])["rejected_rows"][0]["participant_id"], "P01")

    def test_pass_threshold(self):
        rows = [self.row(4, 2) | {"participant_id": f"P0{i}"} for i in range(1, 4)]  # 75 each
        s = score_sus.summarise(rows)
        self.assertEqual(s["mean"], 75.0)
        self.assertTrue(s["pass"])


class OsmConverterTests(unittest.TestCase):
    def test_fixture_conversion(self):
        data = json.loads((ROOT / "tests" / "fixtures" / "osm_tiny.json").read_text(encoding="utf-8"))
        nodes, edges, buildings = osm_to_candidates.convert(data, "2026-12-15")
        self.assertEqual(len(edges), 3)  # way 10 split at shared node 2; motorway ignored
        steps = [e for e in edges if e["osm_ref"] == "way/11"][0]
        self.assertEqual(steps["stairs"], "yes")
        self.assertIsNone(steps["ramp"])  # unknown stays blank, never defaulted
        way10 = [e for e in edges if e["osm_ref"] == "way/10"]
        self.assertAlmostEqual(way10[0]["slope_deg"], 3.4)
        self.assertTrue(all(e["verification_status"] == "unverified" and e["source"] == "osm" for e in edges))
        self.assertEqual([n["node_type"] for n in nodes if n["node_id"] == "OSM3"], ["entrance"])
        self.assertEqual(buildings[0]["name"], "Hand Made Hall")


if __name__ == "__main__":
    unittest.main()
