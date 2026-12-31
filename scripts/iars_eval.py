"""Barrier counting, hard rules and route metrics used by the benchmark (standard library only)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from iars_data import REPO_ROOT, Graph, dijkstra, is_open_at

BARRIER_DEF_PATH = REPO_ROOT / "evaluation" / "barrier_definition.json"
PROFILES = ("wheelchair", "crutch", "stroller", "pedestrian")
WEATHERS = ("clear", "raining")


def load_barrier_def(path: Path = BARRIER_DEF_PATH) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _known(edge: dict, col: str):
    value = edge.get(col)
    return None if value in (None, "unknown") else value


def has_stairs(edge: dict) -> Optional[bool]:
    if edge.get("stairs") == "yes" or (edge.get("stair_count") or 0) > 0:
        return True
    return None if _known(edge, "stairs") is None else False


def edge_barriers(edge: dict, profile: str, weather: str, time: str, bdef: dict) -> tuple[list[str], list[str]]:
    """Return (barrier types present, attributes that were unknown but needed for this profile)."""
    p = bdef["profiles"][profile]
    found: list[str] = []
    unknown: list[str] = []

    def check(enabled, col, barrier, test, value=None):
        if not enabled:
            return
        value = _known(edge, col) if value is None else value
        if value is None:
            unknown.append(col)
        elif test(value):
            found.append(barrier)

    stairs = has_stairs(edge)
    if p["stairs"]:
        if stairs is None:
            unknown.append("stairs")
        elif stairs:
            found.append("stairs")
    check(p["uncut_kerb"], "kerb", "uncut_kerb", lambda v: v == "uncut")
    check(p["max_slope_deg"] is not None, "slope_deg", "steep_slope", lambda v: v > p["max_slope_deg"])
    check(p["min_width_m"] is not None, "width_m", "narrow", lambda v: v < p["min_width_m"])
    check(bool(p["rough_surfaces"]), "surface", "rough_surface", lambda v: v in p["rough_surfaces"])
    check(p["obstacle"], "obstacles", "obstacle", lambda v: v.strip().lower() != "none")
    check(p["uncovered_in_rain"] and weather == "raining", "covered", "uncovered_in_rain", lambda v: v == "no")
    if not is_open_at(edge.get("open_hours"), time):
        found.append("closed")
    return found, unknown


def hard_violations(edge: dict, profile: str, time: str, bdef: dict) -> list[str]:
    """Hard rules R1-R8 (and disputed data for wheelchair) broken by this edge; empty = allowed."""
    hard = bdef["profiles"][profile]["hard"]
    out: list[str] = []
    if edge.get("is_blocked") == "yes":
        out.append("blocked")
    if edge.get("in_service") == "no":
        out.append("out_of_service")
    if not is_open_at(edge.get("open_hours"), time):
        out.append("closed")
    if hard["stairs"] and has_stairs(edge):
        out.append("stairs")
    if hard["uncut_kerb"] and edge.get("kerb") == "uncut":
        out.append("uncut_kerb")
    width, slope = edge.get("width_m"), edge.get("slope_deg")
    if hard["min_width_m"] is not None and width is not None and width < hard["min_width_m"]:
        out.append("narrow")
    if hard["max_slope_deg"] is not None and slope is not None and slope > hard["max_slope_deg"]:
        out.append("steep_slope")
    if hard["disputed"] and edge.get("verification_status") == "disputed":
        out.append("disputed")
    return out


def route_is_connected(graph: Graph, origin: str, destination: str, route: list[str]) -> bool:
    node = origin
    for eid in route:
        e = graph.edges.get(eid)
        if e is None or node not in (e["from_node"], e["to_node"]):
            return False
        node = graph.other_end(eid, node)
    return node == destination


def route_metrics(graph: Graph, route: list[str], profile: str, weather: str, time: str, bdef: dict) -> dict:
    counts: dict[str, int] = {}
    unknown_edges = 0
    broken: list[str] = []
    for eid in route:
        found, unknown = edge_barriers(graph.edges[eid], profile, weather, time, bdef)
        for t in found:
            counts[t] = counts.get(t, 0) + 1
        broken += [f"{eid}:{v}" for v in hard_violations(graph.edges[eid], profile, time, bdef)]
        unknown_edges += bool(unknown)
    return {
        "length_m": sum(graph.edges[e]["distance_m"] for e in route),
        "barriers": sum(counts.values()),
        "barrier_types": counts,
        "stairs_edges": sum(has_stairs(graph.edges[e]) is True for e in route),
        "hard_violations": len(broken),
        "hard_violation_list": broken,
        "unknown_attribute_edges": unknown_edges,
    }


def distance_only_baseline(graph: Graph, origin: str, destination: str) -> Optional[list[str]]:
    """Dijkstra on distance alone. Only blocked paths and broken lifts are removed (design section 3.4)."""
    def cost(e):
        return None if e.get("is_blocked") == "yes" or e.get("in_service") == "no" else e["distance_m"]

    res = dijkstra(graph, origin, destination, cost)
    return None if res is None else res[1]


def hard_constraint_reachable(graph: Graph, origin: str, destination: str, profile: str, time: str, bdef: dict) -> bool:
    """True if some route exists that breaks no hard rule for this profile at this time."""
    def cost(e):
        return None if hard_violations(e, profile, time, bdef) else e["distance_m"]

    return dijkstra(graph, origin, destination, cost) is not None
