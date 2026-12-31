"""Tests for the data and evaluation scripts. Run from the repo root:

    python -m unittest discover -s tests/unit -p "test_data_pipeline.py" -v
"""
import copy
import importlib.util
import json
import shutil
import subprocess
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
import merge_survey  # noqa: E402
import osm_to_candidates  # noqa: E402
import prepare_graph  # noqa: E402
import score_sus  # noqa: E402

SYN = ROOT / "data" / "sample" / "synthetic"
AS_OF = date(2026, 12, 15)


def write_dataset(folder, ds):
    fields = d.load_fields()
    for table in d.TABLES:
        d.write_table(folder / f"{table}.csv", getattr(ds, table), list(fields[table]))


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
        self.assertEqual(c["INCOMPLETE_EDGE"], 1)
        self.assertEqual(c["STALE"], 1)
        self.assertEqual(c["LIFT_UNKNOWN"], 1)
        self.assertFalse(d.completeness(self.ds)["success_criterion_1_met"])

    def test_distance_below_straight_line_breaks_admissibility(self):
        ds = copy.deepcopy(self.ds)
        ds.edges[0]["distance_m"] = 10.0
        self.assertIn("DIST_BELOW_STRAIGHT", self.codes(ds))

    def test_unknown_node_and_stairs_conflict(self):
        ds = copy.deepcopy(self.ds)
        ds.edges[0]["to_node"] = "NOPE"
        ds.edges[1]["stair_count"] = 4
        c = self.codes(ds)
        self.assertIn("UNKNOWN_NODE", c)
        self.assertIn("STAIRS_CONFLICT", c)

    def test_disconnected_graph_warns(self):
        ds = copy.deepcopy(self.ds)
        ds.edges = [e for e in ds.edges if e["edge_id"] != "OUT_E14"]
        self.assertIn("DISCONNECTED", self.codes(ds))

    def test_bad_enum_is_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("nodes", "edges", "buildings"):
                (Path(tmp) / f"{name}.csv").write_text((SYN / f"{name}.csv").read_text(encoding="utf-8"), encoding="utf-8")
            p = Path(tmp) / "edges.csv"
            p.write_text(p.read_text(encoding="utf-8").replace(",smooth_paved,", ",marble,", 1), encoding="utf-8")
            self.assertIn("BAD_ENUM", Counter(i.code for i in d.load_dataset(Path(tmp)).issues))


    def test_contract_has_agreed_columns(self):
        fields = d.load_fields()
        self.assertEqual(fields["version"], "1.0.0")
        self.assertEqual({t: len(fields[t]) for t in d.TABLES}, {"nodes": 14, "edges": 26, "buildings": 16})
        for table in d.TABLES:
            header = (ROOT / "data" / "schemas" / "templates" / f"{table}_template.csv").read_text(encoding="utf-8").strip()
            self.assertEqual(header.split(","), list(fields[table]))

    def test_defaults_and_blank_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            ds = copy.deepcopy(self.ds)
            ds.edges[0].update(in_service=None, is_blocked=None, stairs=None, shared_with_vehicles=None)
            write_dataset(Path(tmp), ds)
            e = d.load_dataset(Path(tmp)).edges[0]
        self.assertEqual((e["in_service"], e["is_blocked"], e["stairs"], e["shared_with_vehicles"]), ("yes", "no", "unknown", None))

    def test_rounding_shortfall_is_allowed_up_to_half_a_metre(self):
        ds = copy.deepcopy(self.ds)
        nodes = {n["node_id"]: n for n in ds.nodes}
        e = ds.edges[0]
        a, b = nodes[e["from_node"]], nodes[e["to_node"]]
        straight = d.haversine_m(a["lat"], a["lon"], b["lat"], b["lon"])
        e["distance_m"] = straight - 0.4
        self.assertNotIn("DIST_BELOW_STRAIGHT", self.codes(ds))
        self.assertEqual(prepare_graph.raise_short_distances(ds), 1)
        self.assertGreaterEqual(e["distance_m"], straight)
        e["distance_m"] = straight - 0.6
        self.assertIn("DIST_BELOW_STRAIGHT", self.codes(ds))

    def test_contract_conflicts_are_errors(self):
        cases = {
            "EDGE_TYPE_CONFLICT": lambda ds: ds.edges[4].update(stairs="unknown"),
            "STAIRS_CONFLICT": lambda ds: ds.edges[4].update(stair_count=0),
            "RESERVED_ID": lambda ds: ds.edges[0].update(edge_id="OUT_E01_REV"),
            "NODE_NO_BUILDING": lambda ds: ds.nodes[0].update(level=2),
            "INDOOR_XY": lambda ds: ds.nodes[0].update(indoor_x=5.0),
            "STEP_FREE_NOT_ENTRANCE": lambda ds: ds.buildings[0].update(step_free_entrance_ids=["OUT_J01"]),
            "FUTURE_DATE": lambda ds: ds.edges[0].update(observed_date="2027-06-01"),
            "WAYPOINT_FAR": lambda ds: ds.edges[0].update(waypoints_json=[[103.638, 1.56]]),
            "MISSING_REQUIRED": lambda ds: ds.nodes[0].update(name=None),
        }
        for code, change in cases.items():
            with self.subTest(code):
                ds = copy.deepcopy(self.ds)
                change(ds)
                self.assertIn(code, {i.code for i in d.validate(ds, as_of=AS_OF) if i.level == "error"})

    def test_damaged_files_are_reported_not_crashing(self):
        def replace_text(old, new):
            return lambda text: text.replace(old, new, 1).encode("utf-8")
        cases = {
            "ENCODING": lambda text: text.replace("SYNTHETIC", "SYNTH\u00c9TIC", 1).encode("cp1252"),
            "DELIMITER": lambda text: text.replace(",", ";").encode("utf-8"),
            "EMPTY_TABLE": lambda text: text.splitlines()[0].encode("utf-8"),
            "EXTRA_CELLS": replace_text("SYNTHETIC\n", "SYNTHETIC,extra\n"),
            "BAD_VALUE": replace_text(",walkway,92,", ",walkway,nan,"),
        }
        for code, damage in cases.items():
            with self.subTest(code), tempfile.TemporaryDirectory() as tmp:
                write_dataset(Path(tmp), self.ds)
                p = Path(tmp) / "edges.csv"
                text = p.read_text(encoding="utf-8").replace("92.0", "92")
                p.write_bytes(damage(text))
                issues = d.validate(d.load_dataset(Path(tmp)), as_of=AS_OF)
                self.assertIn(code, {i.code for i in issues if i.level == "error"})

    def test_blank_rows_from_excel_are_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_dataset(Path(tmp), self.ds)
            p = Path(tmp) / "nodes.csv"
            p.write_text(p.read_text(encoding="utf-8") + "," * 13 + "\n", encoding="utf-8")
            self.assertEqual(len(d.load_dataset(Path(tmp)).nodes), len(self.ds.nodes))

    def test_hours_and_waypoints_parsing(self):
        self.assertTrue(d.is_open_at("07:30-18:00", "10:00"))
        self.assertFalse(d.is_open_at("07:30-18:00", "20:00"))
        self.assertTrue(d.is_open_at("22:00-06:00", "23:30"))
        self.assertTrue(d.is_open_at(None, "03:00"))
        self.assertRaises(ValueError, d.parse_hours, "8am-6pm")
        self.assertEqual(d.parse_waypoints("[[1.56,103.63]]"), [[1.56, 103.63]])
        self.assertRaises(ValueError, d.parse_waypoints, "[1.56,103.63]")


class PrepareTests(unittest.TestCase):
    def test_geojson_uses_lon_lat_and_waypoints(self):
        ds = d.load_dataset(SYN)
        ds.edges[0]["waypoints_json"] = [[1.5601, 103.6384]]
        line = prepare_graph.edges_geojson(ds)["features"][0]["geometry"]["coordinates"]
        self.assertEqual(len(line), 3)
        self.assertEqual(line[1], [103.6384, 1.5601])
        self.assertEqual(len(prepare_graph.nodes_geojson(ds)["features"]), len(ds.nodes))


class MergeTests(unittest.TestCase):
    def setUp(self):
        self.fields = d.load_fields()
        self.outdoor = d.load_dataset(SYN)
        entrance = next(n for n in self.outdoor.nodes if n["node_id"] == "N28A_ENT")
        frame = next(b for b in self.outdoor.buildings if b["building_id"] == "N28A")
        portal = {**entrance, "level": 1, "indoor_x": 758.0, "indoor_y": 362.0, "verification_status": "unverified"}
        corridor = {**portal, "node_id": "N28A_L1_CORR_01", "name": "N28A_L1_CORR_01", "node_type": "junction", "indoor_x": 700.0}
        edge = {**self.outdoor.edges[0], "edge_id": "IN_N28A_E01", "from_node": "N28A_ENT", "to_node": "N28A_L1_CORR_01",
                "edge_type": "corridor", "distance_m": 12.0}
        self.indoor = d.Dataset(SYN, [portal, corridor], [edge], [{**frame, "facilities": "Labs"}], [])

    def merge(self):
        ds, _ = merge_survey.merge(self.outdoor, self.indoor, self.fields, SYN)
        return ds, {i.code for i in d.validate(ds, as_of=AS_OF) if i.level == "error"}

    def test_portal_becomes_one_node(self):
        ds, errors = self.merge()
        self.assertEqual(errors, set())
        portal = [n for n in ds.nodes if n["node_id"] == "N28A_ENT"]
        self.assertEqual(len(portal), 1)
        self.assertEqual((portal[0]["level"], portal[0]["indoor_x"], portal[0]["verification_status"]), (1, 758.0, "unverified"))
        self.assertEqual([b["facilities"] for b in ds.buildings if b["building_id"] == "N28A"], ["Labs"])
        self.assertEqual([e["edge_id"] for e in ds.edges], sorted(e["edge_id"] for e in ds.edges))

    def test_collisions_and_conflicts_fail(self):
        self.indoor.edges[0]["edge_id"] = "OUT_E01"
        self.assertIn("ID_COLLISION", self.merge()[1])
        self.setUp()
        self.indoor.nodes[1]["node_id"] = "OUT_J01"
        self.assertIn("ID_COLLISION", self.merge()[1])
        self.setUp()
        self.indoor.nodes[0]["lat"] += 0.001
        self.assertIn("PORTAL_DRIFT", self.merge()[1])
        self.setUp()
        self.indoor.buildings[0]["lift_available"] = "no"
        self.assertIn("MERGE_CONFLICT", self.merge()[1])

    def test_command_writes_nothing_on_orphan_node(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, target = Path(tmp) / "outdoor", Path(tmp) / "merged"
            command = [sys.executable, str(ROOT / "scripts" / "merge_survey.py"), "--outdoor", str(source),
                       "--output", str(target), "--as-of", AS_OF.isoformat()]
            write_dataset(source, self.outdoor)
            self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)
            first = (target / "edges.csv").read_bytes()
            self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)
            self.assertEqual((target / "edges.csv").read_bytes(), first)
            shutil.rmtree(target)
            self.outdoor.edges = [e for e in self.outdoor.edges if e["edge_id"] != "OUT_E14"]
            write_dataset(source, self.outdoor)
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("ISOLATED_NODE", result.stdout)
            self.assertFalse(target.exists())


class BarrierTests(unittest.TestCase):
    def setUp(self):
        self.g = d.Graph(d.load_dataset(SYN))
        self.bdef = ev.load_barrier_def()

    def barriers(self, eid, profile, weather="clear", time="10:00"):
        return ev.edge_barriers(self.g.edges[eid], profile, weather, time, self.bdef)

    def test_stairs_are_barrier_for_wheelchair_not_pedestrian(self):
        self.assertIn("stairs", self.barriers("OUT_E05", "wheelchair")[0])
        self.assertNotIn("stairs", self.barriers("OUT_E05", "pedestrian")[0])

    def test_rain_only_counts_uncovered_edges(self):
        self.assertNotIn("uncovered_in_rain", self.barriers("OUT_E02", "pedestrian", "clear")[0])
        self.assertIn("uncovered_in_rain", self.barriers("OUT_E02", "pedestrian", "raining")[0])
        self.assertNotIn("uncovered_in_rain", self.barriers("OUT_E01", "pedestrian", "raining")[0])
        self.assertNotIn("uncovered_in_rain", self.barriers("OUT_E03", "pedestrian", "raining")[0])

    def test_unknown_is_not_accessible_and_not_barrier(self):
        found, unknown = self.barriers("OUT_E12", "wheelchair")
        self.assertIn("stairs", unknown)
        self.assertNotIn("stairs", found)

    def test_narrow_slope_obstacle(self):
        found, _ = self.barriers("OUT_E08", "wheelchair")
        self.assertIn("narrow", found)
        self.assertIn("obstacle", found)
        self.assertIn("steep_slope", self.barriers("OUT_E04", "wheelchair")[0])


    def test_kerb_and_opening_hours(self):
        self.assertIn("uncut_kerb", self.barriers("OUT_E15", "wheelchair")[0])
        self.assertNotIn("uncut_kerb", self.barriers("OUT_E15", "pedestrian")[0])
        self.assertNotIn("closed", self.barriers("OUT_E16", "crutch", time="10:00")[0])
        self.assertIn("closed", self.barriers("OUT_E16", "crutch", time="20:00")[0])

    def test_hard_rules(self):
        def rules(eid, profile, time="10:00"):
            return ev.hard_violations(self.g.edges[eid], profile, time, self.bdef)
        self.assertEqual(rules("OUT_E05", "wheelchair"), ["stairs", "steep_slope"])
        self.assertEqual(rules("OUT_E05", "stroller"), ["stairs"])
        self.assertEqual(rules("OUT_E05", "crutch"), [])
        self.assertEqual(rules("OUT_E08", "wheelchair"), ["narrow"])
        self.assertEqual(rules("OUT_E15", "stroller"), ["uncut_kerb"])
        self.assertEqual(rules("OUT_E16", "pedestrian", "20:00"), ["closed"])
        self.assertEqual(rules("OUT_E17", "pedestrian"), ["blocked"])


class RoutingAndBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.ds = d.load_dataset(SYN)
        self.g = d.Graph(self.ds)
        self.bdef = ev.load_barrier_def()

    def test_baseline_takes_stairs_shortcut(self):
        route = ev.distance_only_baseline(self.g, "OUT_J02", "OUT_J04")
        self.assertEqual(route, ["OUT_E05"])

    def test_baseline_never_uses_blocked_path(self):
        self.assertNotIn("OUT_E17", ev.distance_only_baseline(self.g, "OUT_J04", "N28A_ENT"))

    def test_dijkstra_same_node_and_unreachable(self):
        self.assertEqual(d.dijkstra(self.g, "OUT_J01", "OUT_J01", lambda e: e["distance_m"]), (0.0, []))
        self.assertIsNone(d.dijkstra(self.g, "OUT_J01", "OUT_J04", lambda e: None))

    def test_parallel_edges_are_kept_apart(self):
        route = ev.distance_only_baseline(self.g, "OUT_J03", "N24_ENT")
        self.assertEqual(route, ["OUT_E10"])  # shorter stairs edge, not the ramp E11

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
                self.assertEqual(ev.route_metrics(self.g, res["route"], "wheelchair", q["weather"], q["time"], self.bdef)["hard_violations"], 0)
        self.assertGreater(checked, 0)

    def test_annex_unreachable_for_wheelchair_only(self):
        self.assertFalse(ev.hard_constraint_reachable(self.g, "OUT_J04", "ANNEX_ENT", "wheelchair", "10:00", self.bdef))
        self.assertTrue(ev.hard_constraint_reachable(self.g, "OUT_J04", "ANNEX_ENT", "pedestrian", "10:00", self.bdef))

    def test_route_connectivity_check_rejects_wrong_edges(self):
        self.assertFalse(ev.route_is_connected(self.g, "OUT_J01", "OUT_J04", ["OUT_E05"]))


class QueryGeneratorTests(unittest.TestCase):
    def test_standard_set_covers_every_profile_and_weather(self):
        out = generate_queries.generate(SYN)
        std = [q for q in out["queries"] if q["category"] == "standard"]
        self.assertGreaterEqual(len(std), 30)
        combos = Counter((q["profile"], q["weather"]) for q in std)
        self.assertEqual(len(combos), 8)
        self.assertTrue(all(v == 4 for v in combos.values()))
        self.assertTrue(all(q["origin"] != q["destination"] for q in std))
        keys = [(q["profile"], q["weather"], q["origin"], q["destination"], q["time"]) for q in std]
        self.assertEqual(len(keys), len(set(keys)))

    def test_few_pairs_never_repeat_inside_a_combination(self):
        with tempfile.TemporaryDirectory() as tmp:
            ds = d.load_dataset(SYN)
            keep = {"N28_ENT", "N28A_ENT", "UTM_DIGITAL_ENT"}
            for n in ds.nodes:
                if n["node_type"] == "entrance" and n["node_id"] not in keep:
                    n["node_type"] = "junction"
            write_dataset(Path(tmp), ds)
            std = [q for q in generate_queries.generate(Path(tmp))["queries"] if q["category"] == "standard"]
        keys = [(q["profile"], q["weather"], q["origin"], q["destination"]) for q in std]
        self.assertEqual(len(keys), 32)
        self.assertEqual(len(set(keys)), 32)

    def test_is_deterministic(self):
        self.assertEqual(generate_queries.generate(SYN), generate_queries.generate(SYN))

    def test_edge_cases_present(self):
        notes = " ".join(q["note"] for q in generate_queries.generate(SYN)["queries"] if q["category"] == "edge")
        self.assertIn("identical endpoints", notes)
        self.assertIn("hard rule", notes)


class PairsTests(unittest.TestCase):
    def setUp(self):
        self.graph = d.Graph(d.load_dataset(SYN))
        self.spec = json.loads((ROOT / "evaluation" / "queries" / "pairs_synthetic.json").read_text(encoding="utf-8"))

    def load(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "pairs.json"
            p.write_text(json.dumps(self.spec), encoding="utf-8")
            return generate_queries.generate(SYN, pairs_file=p)

    def test_design_set_has_forty_queries(self):
        std = [q for q in self.load()["queries"] if q["category"] == "standard"]
        self.assertEqual(len(std), 40)
        self.assertEqual(set(Counter((q["profile"], q["weather"]) for q in std).values()), {5})
        self.assertEqual({q["time"] for q in std}, {"10:00"})

    def test_bad_pairs_are_refused(self):
        changes = ({"calibration_pairs": [["OSMAN", "N28"]]}, {"test_pairs": self.spec["test_pairs"][:4]}, {"time": "20:00"},
                   {"calibration_pairs": [["OSMAN", "NOWHERE"]]})
        for change in changes:
            with self.subTest(change):
                self.setUp()
                self.spec.update(change)
                self.assertRaises(SystemExit, self.load)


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

    def test_decimal_and_repeated_participant_rejected(self):
        self.assertEqual(score_sus.summarise([self.row(4, 2) | {"q1": "3.7"}])["n"], 0)
        s = score_sus.summarise([self.row(4, 2), self.row(5, 1), self.row(4, 2) | {"participant_id": "P02"}])
        self.assertEqual((s["n"], len(s["rejected_rows"])), (1, 2))

    def test_task_completion(self):
        s = score_sus.summarise([self.row(4, 2) | {"task1": "yes", "task2": "no"},
                                 self.row(4, 2) | {"participant_id": "P02", "task1": "Yes", "task2": None}])
        self.assertEqual(s["task_completion"]["per_task"]["task1"]["rate_pct"], 100.0)
        self.assertEqual((s["task_completion"]["completed"], s["task_completion"]["attempted"]), (2, 3))
        self.assertIsNotNone(s["warning"])

    def test_pass_threshold(self):
        rows = [self.row(4, 2) | {"participant_id": f"P0{i}"} for i in range(1, 4)]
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
        self.assertEqual(steps["edge_type"], "stairs")
        self.assertTrue(all(n["name"] and n["level"] == 0 for n in nodes))
        self.assertIsNone(steps["ramp"])  # unknown stays blank, never defaulted
        way10 = [e for e in edges if e["osm_ref"] == "way/10"]
        self.assertAlmostEqual(way10[0]["slope_deg"], 3.4)
        self.assertTrue(all(e["verification_status"] == "unverified" and e["source"] == "osm" for e in edges))
        self.assertEqual([n["node_type"] for n in nodes if n["node_id"] == "OSM3"], ["entrance"])
        self.assertEqual(buildings[0]["name"], "Hand Made Hall")


if __name__ == "__main__":
    unittest.main()
