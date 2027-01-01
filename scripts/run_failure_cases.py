"""Run the edge and failure cases E1-E8 of the design report (Table 12) against the Flask API.

Every case gets its own temporary SQLite database built from --data; the real database is not touched.
E5 (location permission denied) happens in the browser, so it stays MANUAL until --e5 is given.

Usage:
  python scripts/run_failure_cases.py --data data/processed --out evaluation/results/final
  python scripts/run_failure_cases.py --data data/processed --out evaluation/results/final --e5 pass --e5-note "Android 14, Chrome"

Outputs in --out: failure_cases.json, failure_cases.md. Exit code 1 when a case fails.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import secrets
import sys
import tempfile
from contextlib import closing
from pathlib import Path

import iars_app
from iars_data import haversine_m, load_dataset, validate
from iars_eval import PROFILES

from app import create_app
from app.database import repository
from app.database.connection import connect_db
from init_database import import_csv_dir

SNAP_LIMIT_M = 50.0


class Lab:
    def __init__(self, data_dir: Path, folder: Path):
        self.data_dir, self.folder, self.count = data_dir, folder, 0
        ds = load_dataset(data_dir)
        self.nodes = {n["node_id"]: n for n in ds.nodes}
        self.edges = {e["edge_id"]: e for e in ds.edges}
        entrances = [n for n in ds.nodes if n["node_type"] == "entrance"]
        self.pairs = [(a["node_id"], b["node_id"]) for a, b in itertools.permutations(entrances, 2)
                      if a["building_id"] != b["building_id"]]
        self.synthetic = ds.is_synthetic
        self.fresh()

    def fresh(self):
        self.count += 1
        self.db = self.folder / f"case{self.count}.db"
        self.password = secrets.token_hex(8)
        app = create_app({"TESTING": True, "SECRET_KEY": secrets.token_hex(8), "DATABASE_PATH": str(self.db),
                          "ADMIN_USERNAME": "case_runner", "ADMIN_PASSWORD": self.password})
        with closing(connect_db(self.db)) as conn:
            import_csv_dir(conn, self.data_dir)
        self.client = app.test_client()

    def route(self, start, destination, profile="pedestrian", time="10:00", rain=False):
        return self.client.post("/api/route", json={"start": start, "destination": destination, "profile": profile,
                                                    "rain": rain, "query_time": time}).get_json()

    def report(self, edge_id, issue):
        res = self.client.post("/api/reports", json={"edge_id": edge_id, "location_label": edge_id, "issue_type": issue,
                                                     "description": "Edge and failure case test report.", "is_temporary": True})
        return res.get_json()["report_id"]

    def approve(self, report_id):
        self.client.post("/api/admin/login", json={"username": "case_runner", "password": self.password})
        return self.client.patch(f"/api/admin/reports/{report_id}", json={"action": "approve", "admin_note": ""}).status_code

    def first_route(self, profile="pedestrian"):
        for a, b in self.pairs:
            res = self.route(a, b, profile)
            if res.get("reachable"):
                return a, b, res
        return None


def survey_id(edge_id):
    return iars_app.survey_edge_id(edge_id)


def verdict(checks: dict, detail: str) -> tuple[str, str]:
    failed = [name for name, ok in checks.items() if not ok]
    return ("FAIL", f"{detail} Not met: {'; '.join(failed)}.") if failed else ("PASS", detail)


def e1(lab):
    found = lab.first_route()
    if not found:
        return "NOT APPLICABLE", "no connected pair of buildings"
    a, b, _ = found
    cut = [e["edge_id"] for e in lab.edges.values() if b in (e["from_node"], e["to_node"])]
    codes = [lab.approve(lab.report(eid, "blocked")) for eid in cut]
    res = lab.route(a, b)
    return verdict({"reports approved": set(codes) == {200}, "no route returned": res.get("reachable") is False,
                    "explanation given": bool(res.get("explanation")), "barriers listed": bool(res.get("blocking_barriers")),
                    "nearest reachable point given": bool(res.get("nearest_reachable_node"))},
                   f"{a} -> {b} after blocking {', '.join(cut)}. The report button is a frontend check.")


def e2(lab):
    a, b = lab.pairs[0]
    good = {"start": a, "destination": b, "profile": "pedestrian", "query_time": "10:00"}
    calls = {"unknown node": {"json": {**good, "start": "NO_SUCH_NODE"}}, "unknown profile": {"json": {**good, "profile": "bicycle"}},
             "non-boolean rain": {"json": {**good, "rain": "yes"}},
             "malformed JSON": {"data": "{not json", "content_type": "application/json"}}
    checks, codes = {}, []
    for name, kwargs in calls.items():
        res = lab.client.post("/api/route", **kwargs)
        body = res.get_json(silent=True) or {}
        codes.append(f"{name} HTTP {res.status_code}")
        checks[name] = res.status_code in (400, 404) and bool(body.get("message")) and "edge_ids" not in body
    return verdict(checks, "; ".join(codes) + ". The API specification uses 404 for an unknown node; the design report says 400.")


def e3(lab):
    def nearest_distance(lat, lon):
        return min(haversine_m(lat, lon, n["lat"], n["lon"]) for n in lab.nodes.values())

    checks, notes = {}, []
    north = max(lab.nodes.values(), key=lambda n: n["lat"])
    for name, metres in (("60 m from the nearest node", 60.0), ("5 km away", 5000.0)):
        lat = north["lat"] + math.degrees(metres / 6371008.8)
        actual = nearest_distance(lat, north["lon"])
        body = lab.client.post("/api/locations/nearest", json={"lat": lat, "lon": north["lon"]}).get_json()
        checks[f"{name}: user asked to choose the start"] = body.get("within_zone") is False and bool(body.get("warning"))
        notes.append(f"{name} ({actual:.0f} m) -> within_zone={body.get('within_zone')}")
    return verdict(checks, "; ".join(notes) + f". Design limit {SNAP_LIMIT_M:.0f} m.")


def e4(lab):
    found = lab.first_route()
    if not found:
        return "NOT APPLICABLE", "no connected pair of buildings"
    a, b, _ = found
    checks = {}
    for name, sql, words in (("unverified", "UPDATE edges SET verification_status='unverified'", ("unverified", "not verified")),
                             ("old", "UPDATE edges SET observed_date='2020-01-01'", ("stale", "old", "days", "outdated"))):
        lab.fresh()
        with closing(connect_db(lab.db)) as conn:
            conn.execute(sql)
            conn.commit()
        res = lab.route(a, b)
        text = " ".join(res.get("warnings") or []).lower()
        checks[f"warning for {name} data"] = res.get("reachable") is True and any(w in text for w in words)
    return verdict(checks, f"{a} -> {b} with every edge set to unverified, then to an old date, in a temporary database.")


def e6(lab):
    a = lab.pairs[0][0]
    res = lab.route(a, a)
    return verdict({"message shown": bool(res.get("explanation")), "no segments returned": res.get("edge_ids") == []},
                   f"{a} -> {a}: {res.get('explanation')}")


def lifts(lab):
    return [e for e in lab.edges.values() if e["edge_type"] == "lift" and e["in_service"] == "yes" and e["is_blocked"] == "no"]


def lift_route(lab, lift, need_backup):
    time = (lift["open_hours"] or "10:00-10:00").split("-")[0]
    for (a, b), profile in itertools.product(lab.pairs, PROFILES):
        res = lab.route(a, b, profile, time)
        if lift["edge_id"] in map(survey_id, res.get("edge_ids") or []) and (res.get("alternative_route") or not need_backup):
            return a, b, profile, time
    return None


def e7(lab):
    for lift in lifts(lab):
        case = lift_route(lab, lift, need_backup=True)
        if not case:
            continue
        a, b, profile, time = case
        lab.report(lift["edge_id"], "broken_lift")
        res = lab.route(a, b, profile, time)
        with closing(connect_db(lab.db)) as conn:
            edge = repository.get_edge(conn, lift["edge_id"])
        return verdict({"first route has no lift": lift["edge_id"] not in map(survey_id, res.get("edge_ids") or []),
                        "lift route kept as alternative": bool(res.get("alternative_route")),
                        "graph unchanged": edge["in_service"] == 1 and edge["is_blocked"] == 0},
                       f"{a} -> {b}, {profile}, {time}, pending report on {lift['edge_id']}.")
    return "NOT APPLICABLE", "no route in this dataset uses a lift and has a lift-free backup"


def e8(lab):
    tested = []
    for lift in lifts(lab):
        if not lift["open_hours"] or not lift_route(lab, lift, need_backup=False):
            continue
        close = lift["open_hours"].split("-")[1]
        minutes = (int(close[:2]) * 60 + int(close[3:]) + 1) % 1440
        after = f"{minutes // 60:02d}:{minutes % 60:02d}"
        for (a, b), profile in itertools.product(lab.pairs, PROFILES):
            res = lab.route(a, b, profile, after)
            if lift["edge_id"] in map(survey_id, res.get("edge_ids") or []):
                return "FAIL", f"{a} -> {b}, {profile} still uses {lift['edge_id']} at {after}."
        tested.append(f"{lift['edge_id']} at {after}")
    if not tested:
        return "NOT APPLICABLE", "no route in this dataset uses a lift with recorded hours"
    return "PASS", f"All building pairs and profiles checked for {', '.join(tested)}."


CASES = (("E1", "An approved block cuts off the destination", "No-route response with barriers, nearest point, report button", e1),
         ("E2", "Unknown node or profile, non-boolean rain, malformed JSON", "Clear error; no route", e2),
         ("E3", "GPS outside the zone or over 50 m from any node", "User asked to pick the start on the map", e3),
         ("E4", "Route uses unverified or old data", "Route with warning", e4),
         ("E5", "Location permission denied", "Manual start works", None),
         ("E6", "Start equals destination", "Message; no route", e6),
         ("E7", "Unverified lift-broken report", "Route without lift first; graph unchanged", e7),
         ("E8", "Request outside lift hours", "Lift not used", e8))


def run(data_dir: Path, e5: str | None = None, e5_note: str = "") -> dict:
    results = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        lab = Lab(data_dir, Path(tmp))
        for case_id, title, expected, func in CASES:
            if func is None:
                status = e5.upper() if e5 else "MANUAL"
                detail = e5_note or "Deny location in the browser and check that a start can still be chosen by hand."
            else:
                lab.fresh()
                status, detail = func(lab)
            results.append({"id": case_id, "case": title, "expected": expected, "status": status, "detail": detail})
        synthetic = lab.synthetic
    count = {s: sum(r["status"] == s for r in results) for s in ("PASS", "FAIL", "MANUAL", "NOT APPLICABLE")}
    done = count["PASS"] + count["FAIL"]
    ok = False if count["FAIL"] else True if count["PASS"] == len(results) else None
    return {"synthetic": synthetic, "pass": ok, "results": results,
            "overview": f"{count['PASS']}/{done} passed; {count['MANUAL']} manual, {count['NOT APPLICABLE']} not applicable"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--e5", choices=("pass", "fail"), help="result of the manual browser check")
    ap.add_argument("--e5-note", default="", help="device and browser used for E5")
    args = ap.parse_args()
    if args.e5 and not args.e5_note:
        ap.error("--e5 needs --e5-note with the device and browser")
    if any(i.level == "error" for i in validate(load_dataset(args.data))):
        print("Dataset has validation errors; run scripts/validate_data.py first.")
        return 1
    summary = run(args.data, args.e5, args.e5_note)
    lines = ["# Edge and failure cases (design report Table 12)", ""]
    if summary["synthetic"]:
        lines += ["> Run on SYNTHETIC data. It checks behaviour of the software, not campus conditions.", ""]
    lines += [summary["overview"], "", "| ID | Case | Expected | Result | Detail |", "|---|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['case']} | {r['expected']} | {r['status']} | {r['detail']} |" for r in summary["results"]]
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "failure_cases.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (args.out / "failure_cases.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 1 if summary["pass"] is False else 0


if __name__ == "__main__":
    sys.exit(main())
