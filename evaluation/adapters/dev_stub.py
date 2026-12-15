"""DEVELOPMENT STUB recommender - NOT the project's A* + fuzzy system.

Only exists so the benchmark harness (scripts/run_benchmark.py) can be run and tested before
Member 1's recommender is ready. It removes hard-barrier edges and multiplies each edge's
distance by (1 + 0.5 * number of barriers). Do not report its numbers as project results.

Adapter contract (copy this file to write the real adapter, e.g. iars_adapter.py):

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
from iars_eval import edge_barriers

NAME = "dev_stub (not the project recommender)"
IS_STUB = True


def make_recommender(data_dir, graph, barrier_def):
    def recommend(query: dict) -> dict:
        profile, weather = query["profile"], query["weather"]
        hard = set(barrier_def["profiles"][profile]["hard_barriers"])

        def cost(edge):
            found, _ = edge_barriers(edge, profile, weather, barrier_def)
            if hard & set(found):
                return None
            return edge["distance_m"] * (1 + 0.5 * len(found))

        res = dijkstra(graph, query["origin"], query["destination"], cost)
        if res is None:
            return {"found": False, "route": [], "explanation": None,
                    "warnings": ["no route satisfies the hard constraints"]}
        route = res[1]
        n = sum(len(edge_barriers(graph.edges[e], profile, weather, barrier_def)[0]) for e in route)
        return {"found": True, "route": route, "warnings": [],
                "explanation": f"Stub route of {len(route)} segments with {n} remaining barrier(s) for {profile}."}

    return recommend
