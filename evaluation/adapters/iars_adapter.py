"""Benchmark adapter for the project system: hard rules R1-R8, Mamdani fuzzy difficulty and A*.

Every call reads the graph from SQLite and runs app.cognitive.route_engine.recommend_route(), the same
work POST /api/route does. The adapter contract is described in dev_stub.py.
"""
from __future__ import annotations

from iars_app import AppGraph, same_place, survey_edge_id

from app.cognitive.route_engine import recommend_route

NAME = "IARS cognitive engine (R1-R8 + Mamdani fuzzy + A*)"
IS_STUB = False


def make_recommender(data_dir, graph, barrier_def):
    source = AppGraph(data_dir)

    def recommend(query: dict) -> dict:
        if query["origin"] == query["destination"]:
            return same_place()
        nodes, edges, buildings = source.read()
        res = recommend_route(nodes=nodes, edges=edges, buildings=buildings,
                              start_node=query["origin"], end_node=query["destination"],
                              profile=query["profile"], weather=query["weather"], query_time=query["time"])
        return {"found": res["reachable"],
                "route": [survey_edge_id(e) for e in res.get("edge_ids") or []],
                "explanation": res.get("explanation"),
                "warnings": res.get("warnings") or []}

    return recommend
