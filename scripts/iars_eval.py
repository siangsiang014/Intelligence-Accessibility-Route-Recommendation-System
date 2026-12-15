"""Barrier counting and route metrics used by the benchmark (standard library only)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from iars_data import REPO_ROOT, Graph, dijkstra

BARRIER_DEF_PATH = REPO_ROOT / "evaluation" / "barrier_definition.json"
PROFILES = ("wheelchair", "crutch_elderly", "stroller", "regular")
WEATHERS = ("dry", "rain")


def load_barrier_def(path: Path = BARRIER_DEF_PATH) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def edge_barriers(edge: dict, profile: str, weather: str, bdef: dict) -> tuple[list[str], list[str]]:
    """Return (barrier types present, attributes that were unknown but needed for this profile)."""
    p = bdef["profiles"][profile]
    found: list[str] = []
    unknown: list[str] = []

    def val(col):
        v = edge.get(col)
        return None if v in (None, "unknown") else v

    if p.get("stairs"):
        s = val("stairs")
        if s is None:
            unknown.append("stairs")
        elif s == "yes":
            found.append("stairs")
    if p.get("max_slope_deg") is not None:
        s = val("slope_deg")
        if s is None:
            unknown.append("slope_deg")
        elif s > p["max_slope_deg"]:
            found.append("steep_slope")
    if p.get("min_width_m") is not None:
        w = val("width_m")
        if w is None:
            unknown.append("width_m")
        elif w < p["min_width_m"]:
            found.append("narrow")
    if p.get("rough_surfaces"):
        s = val("surface")
        if s is None:
            unknown.append("surface")
        elif s in p["rough_surfaces"]:
            found.append("rough_surface")
    if p.get("obstacle"):
        o = edge.get("obstacles")
        if o is None:
            unknown.append("obstacles")
        elif o.strip().lower() != "none":
            found.append("obstacle")
    if p.get("uncovered_in_rain") and weather == "rain":
        c = val("covered")
        if c is None:
            unknown.append("covered")
        elif c == "no":
            found.append("uncovered_in_rain")
    return found, unknown


def route_is_connected(graph: Graph, origin: str, destination: str, route: list[str]) -> bool:
    node = origin
    for eid in route:
        e = graph.edges.get(eid)
        if e is None or node not in (e["from_node"], e["to_node"]):
            return False
        node = graph.other_end(eid, node)
    return node == destination


def route_metrics(graph: Graph, route: list[str], profile: str, weather: str, bdef: dict) -> dict:
    hard = set(bdef["profiles"][profile]["hard_barriers"])
    counts: dict[str, int] = {}
    unknown_edges = 0
    hard_violations = 0
    for eid in route:
        found, unknown = edge_barriers(graph.edges[eid], profile, weather, bdef)
        for t in found:
            counts[t] = counts.get(t, 0) + 1
        hard_violations += sum(t in hard for t in found)
        unknown_edges += bool(unknown)
    return {
        "length_m": sum(graph.edges[e]["distance_m"] for e in route),
        "barriers": sum(counts.values()),
        "barrier_types": counts,
        "hard_violations": hard_violations,
        "unknown_attribute_edges": unknown_edges,
    }


def distance_only_baseline(graph: Graph, origin: str, destination: str) -> Optional[list[str]]:
    """The proposal's baseline: Dijkstra on distance alone, ignoring every accessibility attribute."""
    res = dijkstra(graph, origin, destination, lambda e: e["distance_m"])
    return None if res is None else res[1]


def hard_constraint_reachable(graph: Graph, origin: str, destination: str, profile: str, weather: str, bdef: dict) -> bool:
    """True if some route exists that uses no hard-barrier edge for this profile."""
    hard = set(bdef["profiles"][profile]["hard_barriers"])

    def cost(e):
        found, _ = edge_barriers(e, profile, weather, bdef)
        return None if hard & set(found) else e["distance_m"]

    return dijkstra(graph, origin, destination, cost) is not None
