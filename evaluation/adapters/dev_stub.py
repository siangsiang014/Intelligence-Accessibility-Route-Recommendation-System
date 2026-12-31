"""DEVELOPMENT STUB recommender - NOT the project's A* + fuzzy system.

Only exists so the benchmark harness (scripts/run_benchmark.py) can be tested without installing
requirements.txt. The project system is iars_adapter.py. The stub removes hard-rule edges and multiplies each edge's
distance by (1 + 0.5 * number of barriers). Do not report its numbers as project results.

Adapter contract:

    def make_recommender(data_dir, graph, barrier_def) -> callable
    recommend(query: dict) -> dict

    query:  {"query_id", "profile", "weather", "origin", "destination", "time"}  (node ids)
    result: {"found": bool,
             "route": [edge_id, ...],      # ordered edge ids from origin to destination
             "explanation": str | None,    # required for every found route (success criterion)
             "warnings": [str, ...]}       # optional
"""
from __future__ import annotations

from iars_data import dijkstra
from iars_eval import edge_barriers, hard_violations

NAME = "dev_stub (not the project recommender)"
IS_STUB = True


def make_recommender(data_dir, graph, barrier_def):
    def recommend(query: dict) -> dict:
        profile, weather, time = query["profile"], query["weather"], query["time"]

        def cost(edge):
            if hard_violations(edge, profile, time, barrier_def):
                return None
            found, _ = edge_barriers(edge, profile, weather, time, barrier_def)
            return edge["distance_m"] * (1 + 0.5 * len(found))

        res = dijkstra(graph, query["origin"], query["destination"], cost)
        if res is None:
            return {"found": False, "route": [], "explanation": None,
                    "warnings": ["no route satisfies the hard constraints"]}
        route = res[1]
        n = sum(len(edge_barriers(graph.edges[e], profile, weather, time, barrier_def)[0]) for e in route)
        return {"found": True, "route": route, "warnings": [],
                "explanation": f"Stub route of {len(route)} segments with {n} remaining barrier(s) for {profile}."}

    return recommend
