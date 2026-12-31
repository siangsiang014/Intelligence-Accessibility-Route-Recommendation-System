"""Simple accessibility-weighted baseline, used to measure what the fuzzy inference adds.

Same graph, hard rules R1-R8, crisp inputs, unknown-value defaults and A* as the project engine. Only the
difficulty factor differs: 1 + 2 * mean(normalised inputs), so it stays in the engine's range [1, 3].

  slope     slope_deg / slope_b                              (0 flat, 1 very difficult)
  width     (1.2 - width_m) / (1.2 - width_w)                (0 adequate, 1 narrow)
  surface   (surface_score - 1) / 8                          (0 smooth, 1 worst)
  exposure  rain exposure 0-1
  steps     stair_count / 12                                 (crutch only)

Every input has the same weight. The weights are fixed in advance and are not tuned on the results.
"""
from __future__ import annotations

from iars_app import AppGraph, same_place, survey_edge_id

from app.cognitive.astar import astar
from app.cognitive.fuzzy_engine import DEFAULT_STEP_COUNT, DEFAULT_WIDTH_M, _edge_crisp_inputs
from app.cognitive.mobility_profiles import get_profile
from app.cognitive.rule_engine import filter_edges

NAME = "Weighted baseline (R1-R8 + equal linear weights + A*)"
IS_STUB = False


def _unit(value: float) -> float:
    return max(0.0, min(1.0, value))


def linear_factor(edge: dict, profile, weather: str) -> float:
    slope, width, surface, exposure, steps = _edge_crisp_inputs(edge, profile, weather)
    limits = profile.fuzzy_params
    terms = [_unit(slope / limits.slope_b),
             _unit((DEFAULT_WIDTH_M - width) / (DEFAULT_WIDTH_M - limits.width_w)),
             _unit((surface - 1.0) / 8.0),
             _unit(exposure)]
    if steps is not None:
        terms.append(_unit(steps / DEFAULT_STEP_COUNT))
    return 1.0 + 2.0 * sum(terms) / len(terms)


def make_recommender(data_dir, graph, barrier_def):
    source = AppGraph(data_dir)

    def recommend(query: dict) -> dict:
        if query["origin"] == query["destination"]:
            return same_place()
        nodes, edges, _ = source.read()
        profile = get_profile(query["profile"])
        usable, reasons = filter_edges(edges, profile, query["time"])
        adjacency: dict[str, list] = {}
        for edge in usable:
            cost = float(edge["distance_m"]) * linear_factor(edge, profile, query["weather"])
            adjacency.setdefault(edge["from_node"], []).append((edge, cost))
        path = astar({n["node_id"]: n for n in nodes}, adjacency, query["origin"], query["destination"])
        if path is None:
            return {"found": False, "route": [], "explanation": None, "warnings": sorted(reasons)}
        return {"found": True, "route": [survey_edge_id(e["edge_id"]) for e in path.edges], "warnings": [],
                "explanation": f"Lowest weighted cost {path.cost:.1f} over {len(path.edges)} segments."}

    return recommend
