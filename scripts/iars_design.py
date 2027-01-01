"""Route metrics of the design report (section 6 and Table 3). Needs requirements.txt.

A barrier here is a hard violation (edge breaks a hard rule for the profile) or a difficult edge (fuzzy
difficulty factor >= 2.0). They are counted separately and an edge is never counted twice.
"""
from __future__ import annotations

import statistics
import time

from iars_app import AppGraph
from iars_data import Graph, dijkstra
from iars_eval import hard_violations

from app.cognitive.astar import astar
from app.cognitive.dijkstra import dijkstra as app_dijkstra
from app.cognitive.explanation import covered_ratio
from app.cognitive.fuzzy_engine import difficulty_factor
from app.cognitive.route_engine import DIFFICULT_SEGMENT_THRESHOLD
from app.cognitive.rule_engine import filter_edges


class DesignMetrics:
    def __init__(self, data_dir, graph: Graph, bdef: dict):
        nodes, self.edges, _ = AppGraph(data_dir).read()
        self.graph, self.bdef = graph, bdef
        self.nodes = {n["node_id"]: n for n in nodes}
        self.by_id = {e["edge_id"]: e for e in self.edges}

    def factor(self, edge_id: str, q: dict) -> float:
        return difficulty_factor(self.by_id[edge_id], q["profile"], q["weather"])

    def kind(self, edge_id: str, q: dict):
        if hard_violations(self.graph.edges[edge_id], q["profile"], q["time"], self.bdef):
            return "hard"
        return "difficult" if self.factor(edge_id, q) >= DIFFICULT_SEGMENT_THRESHOLD else None

    def barriers(self, route: list[str], q: dict) -> dict:
        kinds = [(self.kind(e, q), self.graph.edges[e]["distance_m"]) for e in route]
        return {"hard": sum(k == "hard" for k, _ in kinds), "difficult": sum(k == "difficult" for k, _ in kinds),
                "barriers": sum(k is not None for k, _ in kinds), "barrier_m": round(sum(m for k, m in kinds if k), 1)}

    def fewest_barriers(self, q: dict):
        def cost(edge):
            kind = self.kind(edge["edge_id"], q)
            return None if kind == "hard" else float(kind == "difficult")

        res = dijkstra(self.graph, q["origin"], q["destination"], cost)
        return None if res is None else int(res[0])

    def trace(self, route: list[str], q: dict) -> str:
        parts = []
        for e in route:
            label = self.kind(e, q) or "ok"
            if label == "hard":
                label += "(" + ",".join(hard_violations(self.graph.edges[e], q["profile"], q["time"], self.bdef)) + ")"
            parts.append(f"{e} {self.graph.edges[e]['distance_m']:g}m x{self.factor(e, q):.2f} {label}")
        return " > ".join(parts)

    def covered(self, route: list[str]) -> float:
        return covered_ratio([self.by_id[e] for e in route])

    def search(self, q: dict, repeats: int) -> dict:
        usable, _ = filter_edges(self.edges, q["profile"], q["time"])
        adjacency: dict[str, list] = {}
        for edge in usable:
            cost = edge["distance_m"] * difficulty_factor(edge, q["profile"], q["weather"])
            adjacency.setdefault(edge["from_node"], []).append((edge, cost))
        out, costs = {}, []
        for name, algorithm in (("astar", astar), ("dijkstra", app_dijkstra)):
            times = []
            for _ in range(max(1, repeats)):
                t0 = time.perf_counter()
                path = algorithm(self.nodes, adjacency, q["origin"], q["destination"])
                times.append((time.perf_counter() - t0) * 1000.0)
            costs.append(None if path is None else path.cost)
            out[f"{name}_expanded"] = None if path is None else path.expanded_nodes
            out[f"{name}_ms"] = round(statistics.median(times), 4)
        out["search_cost_equal"] = costs[0] is costs[1] or (None not in costs and abs(costs[0] - costs[1]) < 1e-6)
        return out

    def evaluate(self, q: dict, route: list[str], base_route: list[str], repeats: int = 3) -> dict:
        ours, base = self.barriers(route, q), self.barriers(base_route, q)
        fewest = self.fewest_barriers(q)
        improvable = base["barriers"] > 0 and fewest is not None and fewest < base["barriers"]
        row = {f"d_{k}": v for k, v in ours.items()} | {f"d_base_{k}": v for k, v in base.items()}
        row.update(d_fewest_possible=fewest, d_in_6b=improvable,
                   d_6a=ours["difficult"] <= base["difficult"],
                   d_6b=ours["barriers"] < base["barriers"] if improvable else None,
                   covered_share=self.covered(route), base_covered_share=self.covered(base_route),
                   trace=self.trace(route, q), base_trace=self.trace(base_route, q))
        row.update(self.search(q, repeats))
        return row
