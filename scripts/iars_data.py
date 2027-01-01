"""Shared helpers for the IARS data and evaluation scripts (standard library only).

Contents: CSV IO, typed dataset loading, validation against data/schemas/fields.json,
completeness statistics, a multigraph and a generic Dijkstra.
"""
from __future__ import annotations

import csv
import heapq
import io
import json
import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
FIELDS_PATH = REPO_ROOT / "data" / "schemas" / "fields.json"
EARTH_RADIUS_M = 6371008.8
TABLES = ("nodes", "edges", "buildings")


def load_fields(path: Path = FIELDS_PATH) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


# ----------------------------------------------------------------------- CSV IO
def read_csv(path: Path) -> list[dict]:
    text = Path(path).read_bytes().decode("utf-8-sig")
    rows = []
    for raw in csv.DictReader(io.StringIO(text, newline="")):
        overflow = raw.pop(None, None) or []
        row = {(k or "").strip(): (v or "").strip() for k, v in raw.items()}
        if any(cell.strip() for cell in overflow):
            row[""] = ",".join(overflow)
        rows.append({k: (v if v != "" else None) for k, v in row.items()})
    return rows


def write_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({c: ("" if row.get(c) is None else row.get(c)) for c in columns})


# ---------------------------------------------------------------------- dataset
@dataclass
class Issue:
    level: str  # error | warning | info
    code: str
    where: str
    message: str

    def as_dict(self) -> dict:
        return {"level": self.level, "code": self.code, "where": self.where, "message": self.message}


@dataclass
class Dataset:
    path: Path
    nodes: list[dict]
    edges: list[dict]
    buildings: list[dict]
    issues: list[Issue]

    unknown_columns: dict = field(default_factory=dict)

    @property
    def is_synthetic(self) -> bool:
        return any(r.get("source") == "synthetic" for t in (self.nodes, self.edges, self.buildings) for r in t)


_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def parse_hours(raw: str) -> tuple[str, str]:
    start, sep, end = raw.partition("-")
    start, end = start.strip(), end.strip()
    if not sep or not _TIME_RE.match(start) or not _TIME_RE.match(end) or start == end:
        raise ValueError(raw)
    return start, end


def parse_waypoints(raw: str) -> list[list[float]]:
    points = json.loads(raw)
    if not isinstance(points, list):
        raise ValueError(raw)
    out = []
    for point in points:
        if not isinstance(point, list) or len(point) != 2:
            raise ValueError(raw)
        out.append([float(point[0]), float(point[1])])
    return out


def is_open_at(open_hours: Optional[str], time: str) -> bool:
    if not open_hours:
        return True
    start, end = parse_hours(open_hours)
    if start <= end:
        return start <= time <= end
    return time >= start or time <= end


def csv_value(value):
    if isinstance(value, list):
        if value and isinstance(value[0], list):
            return json.dumps(value)
        return ";".join(value)
    return value


def write_table(path: Path, rows: list[dict], columns: list[str]) -> None:
    write_csv(path, [{k: csv_value(v) for k, v in row.items()} for row in rows], columns)


def admissible_distance(distance_m: float, straight_m: float) -> float:
    return distance_m if distance_m >= straight_m else math.ceil(straight_m * 100) / 100


def _parse_value(spec: dict, enums: dict, raw, where: str, col: str, issues: list[Issue]):
    if raw is None:
        if "default" in spec:
            return spec["default"]
        return "unknown" if spec["type"] == "enum" and "unknown" in enums[spec["enum"]] else None
    kind = spec["type"]
    try:
        if kind == "float":
            number = float(raw)
            if not math.isfinite(number):
                raise ValueError
            return number
        if kind == "int":
            number = float(raw)
            if number != int(number):
                raise ValueError
            return int(number)
        if kind == "date":
            return datetime.strptime(raw, "%Y-%m-%d").date().isoformat()
        if kind == "time":
            if not _TIME_RE.match(raw):
                raise ValueError
            return raw
        if kind == "hours":
            return "-".join(parse_hours(raw))
        if kind == "waypoints":
            return parse_waypoints(raw) or None
        if kind == "enum":
            value = raw.lower()
            if value not in enums[spec["enum"]]:
                issues.append(Issue("error", "BAD_ENUM", where, f"{col}='{raw}' not in {enums[spec['enum']]}"))
                return None
            return value
        if kind == "list":
            return [p.strip() for p in raw.split(";") if p.strip()]
    except (ValueError, TypeError, OverflowError):
        issues.append(Issue("error", "BAD_VALUE", where, f"{col}='{raw}' is not a valid {kind}"))
        return None
    return raw


def load_dataset(directory: Path, fields: Optional[dict] = None) -> Dataset:
    """Load nodes.csv, edges.csv and buildings.csv from a directory into typed dicts."""
    fields = fields or load_fields()
    directory = Path(directory)
    issues: list[Issue] = []
    tables: dict[str, list[dict]] = {}
    extra: dict[str, list[str]] = {}
    for table in TABLES:
        file = directory / f"{table}.csv"
        if not file.exists():
            issues.append(Issue("error", "MISSING_FILE", str(file), f"{table}.csv not found"))
            tables[table] = []
            continue
        tables[table] = []
        try:
            rows = read_csv(file)
        except UnicodeDecodeError:
            issues.append(Issue("error", "ENCODING", f"{table}.csv", "not UTF-8; in Excel use Save As > CSV UTF-8"))
            continue
        spec = fields[table]
        if rows and len(rows[0]) == 1 and ";" in next(iter(rows[0])):
            issues.append(Issue("error", "DELIMITER", f"{table}.csv", "columns are separated by ';'; save with commas"))
            continue
        if not any(any(row.values()) for row in rows):
            issues.append(Issue("error", "EMPTY_TABLE", f"{table}.csv", "no records"))
            continue
        if rows:
            for col in spec:
                if col not in rows[0]:
                    issues.append(Issue("error", "MISSING_COLUMN", f"{table}.csv", f"column '{col}' missing"))
            extra[table] = [c for c in rows[0] if c and c not in spec]
        typed = []
        for i, raw in enumerate(rows, start=2):  # line 1 is the header
            id_col = list(spec)[0]
            where = f"{table}.csv:{i} ({raw.get(id_col) or '?'})"
            if not any(raw.values()):
                continue
            if raw.get(""):
                issues.append(Issue("error", "EXTRA_CELLS", where, "more cells than columns; quote text that contains a comma"))
            typed.append({col: _parse_value(s, fields["enums"], raw.get(col), where, col, issues) for col, s in spec.items()})
        tables[table] = typed
    return Dataset(directory, tables["nodes"], tables["edges"], tables["buildings"], issues, extra)


def edge_line(edge: dict, a: dict, b: dict) -> list[list[float]]:
    return [[a["lat"], a["lon"]], *(edge.get("waypoints_json") or []), [b["lat"], b["lon"]]]


# -------------------------------------------------------------------- validation
def validate(ds: Dataset, fields: Optional[dict] = None, as_of: Optional[date] = None) -> list[Issue]:
    fields = fields or load_fields()
    limits = fields["limits"]
    as_of = as_of or date.today()
    issues = list(ds.issues)

    for table, columns in ds.unknown_columns.items():
        if columns:
            issues.append(Issue("info", "EXTRA_COLUMN", f"{table}.csv", f"ignored columns: {', '.join(columns)}"))

    def add(level, code, where, msg):
        issues.append(Issue(level, code, where, msg))

    for table, rows in (("nodes", ds.nodes), ("edges", ds.edges), ("buildings", ds.buildings)):
        spec = fields[table]
        id_col = list(spec)[0]
        seen: set = set()
        for row in rows:
            rid = row.get(id_col)
            where = f"{table}:{rid}"
            if rid in seen:
                add("error", "DUPLICATE_ID", where, f"duplicate {id_col}")
            seen.add(rid)
            for col, s in spec.items():
                if s.get("required") and row.get(col) in (None, []):
                    add("error", "MISSING_REQUIRED", where, f"{col} is required")
            obs = row.get("observed_date")
            if obs is not None and date.fromisoformat(obs) > as_of:
                add("error", "FUTURE_DATE", where, f"observed_date {obs} is after {as_of.isoformat()}")
            elif obs is not None and (as_of - date.fromisoformat(obs)).days > limits["stale_days"]:
                add("warning", "STALE", where, f"observed {obs}, older than {limits['stale_days']} days")
            if row.get("verification_status") in ("unverified", "disputed"):
                add("info", "NOT_VERIFIED", where, f"verification_status={row['verification_status']}")

    node_by_id = {n["node_id"]: n for n in ds.nodes}
    building_ids = {b["building_id"] for b in ds.buildings}
    degree = {nid: 0 for nid in node_by_id}

    for n in ds.nodes:
        where = f"nodes:{n['node_id']}"
        if n["lat"] is not None and not -90 <= n["lat"] <= 90:
            add("error", "BAD_COORD", where, "lat out of range")
        if n["lon"] is not None and not -180 <= n["lon"] <= 180:
            add("error", "BAD_COORD", where, "lon out of range")
        if n["building_id"] and n["building_id"] not in building_ids:
            add("error", "UNKNOWN_BUILDING", where, f"building_id '{n['building_id']}' not in buildings.csv")
        if not n["building_id"] and (n["node_type"] == "entrance" or (n["level"] or 0) != 0):
            add("error", "NODE_NO_BUILDING", where, "entrance and indoor nodes need building_id")
        if (n["indoor_x"] is None) != (n["indoor_y"] is None):
            add("error", "INDOOR_XY", where, "indoor_x and indoor_y must be given together")
        if any(v is not None and v < 0 for v in (n["indoor_x"], n["indoor_y"])):
            add("error", "INDOOR_XY", where, "floorplan pixels must be >= 0")

    lo_s, hi_s = limits["slope_deg"]
    lo_w, hi_w = limits["width_m"]
    for e in ds.edges:
        where = f"edges:{e['edge_id']}"
        a, b = node_by_id.get(e["from_node"]), node_by_id.get(e["to_node"])
        for end, node in (("from_node", a), ("to_node", b)):
            if node is None:
                add("error", "UNKNOWN_NODE", where, f"{end} '{e[end]}' not in nodes.csv")
        if str(e["edge_id"]).endswith("_REV"):
            add("error", "RESERVED_ID", where, "record each segment once; init_database.py generates the _REV edge")
        if e["from_node"] == e["to_node"]:
            add("error", "SELF_LOOP", where, "edge starts and ends at the same node")
        if a and b and e["distance_m"] is not None:
            degree[a["node_id"]] += 1
            degree[b["node_id"]] += 1
            if e["distance_m"] <= 0:
                add("error", "BAD_DISTANCE", where, "distance_m must be > 0")
            elif a["lat"] is not None and b["lat"] is not None:
                straight = haversine_m(a["lat"], a["lon"], b["lat"], b["lon"])
                if straight - e["distance_m"] > limits["distance_reject_tolerance_m"]:
                    add("error", "DIST_BELOW_STRAIGHT", where,
                        f"distance_m={e['distance_m']:.1f} < straight line {straight:.1f}; breaks A* admissibility")
                elif e["distance_m"] < straight:
                    add("info", "DIST_ROUNDED_UP", where,
                        f"distance_m={e['distance_m']:.2f} is raised to the straight line {straight:.2f} on import")
                elif straight > 1 and e["distance_m"] > straight * limits["distance_warn_ratio"]:
                    add("warning", "DIST_FAR_ABOVE_STRAIGHT", where,
                        f"distance_m={e['distance_m']:.1f} is >{limits['distance_warn_ratio']}x straight line {straight:.1f}")
        if e["slope_deg"] is not None:
            if not lo_s <= e["slope_deg"] <= hi_s:
                add("error", "SLOPE_RANGE", where, f"slope_deg {e['slope_deg']} outside [{lo_s},{hi_s}]")
            elif e["slope_deg"] > limits["slope_deg_warn_above"]:
                add("warning", "SLOPE_VERY_STEEP", where, f"slope_deg {e['slope_deg']} is unusually steep; re-measure")
        if e["width_m"] is not None and not lo_w <= e["width_m"] <= hi_w:
            add("error", "WIDTH_RANGE", where, f"width_m {e['width_m']} outside [{lo_w},{hi_w}]")
        if e["stairs"] == "yes" and e["stair_count"] is None:
            add("warning", "NO_STAIR_COUNT", where, "stairs=yes but stair_count missing")
        if e["stairs"] == "yes" and e["stair_count"] == 0:
            add("error", "STAIRS_CONFLICT", where, "stairs=yes but stair_count is 0")
        if e["stairs"] == "no" and (e["stair_count"] or 0) > 0:
            add("error", "STAIRS_CONFLICT", where, "stairs=no but stair_count > 0")
        if e["stair_count"] is not None and e["stair_count"] < 0:
            add("error", "STAIR_COUNT", where, "stair_count must be >= 0")
        if e["edge_type"] == "stairs" and e["stairs"] != "yes":
            add("error", "EDGE_TYPE_CONFLICT", where, "edge_type=stairs needs stairs=yes, otherwise R1/R3 never exclude it")
        if e["edge_type"] == "lift" and not e["open_hours"]:
            add("warning", "LIFT_EDGE_NO_HOURS", where, "lift edge without open_hours is treated as always open by R6")
        if e["waypoints_json"] and a and b and None not in (a["lat"], a["lon"], b["lat"], b["lon"]):
            line = edge_line(e, a, b)
            if any(haversine_m(*point, *line[0]) > limits["waypoint_max_offset_m"] for point in line[1:-1]):
                add("error", "WAYPOINT_FAR", where, "waypoint is far from the edge; the order must be [lat, lon]")
            elif e["distance_m"] is not None:
                drawn = sum(haversine_m(*p, *q) for p, q in zip(line, line[1:]))
                if drawn > e["distance_m"] * 1.1 + 1:
                    add("warning", "WAYPOINTS_LONGER", where,
                        f"drawn path is {drawn:.1f} m but distance_m={e['distance_m']:.1f}")
        if e["surveyor"] and e["source"] != "synthetic" and not re.fullmatch(r"S[1-4]", e["surveyor"]):
            add("warning", "SURVEYOR_NOT_CODE", where, "use the anonymous code S1-S4, not a name")
        missing = [c for c in fields["completeness_attributes"] if e.get(c) in (None, "unknown")]
        if missing:
            add("warning", "INCOMPLETE_EDGE", where, f"unknown: {', '.join(missing)}")
        secondary = [c for c in fields["secondary_attributes"] if e.get(c) in (None, "unknown")]
        if secondary:
            add("info", "INCOMPLETE_SECONDARY", where, f"unknown: {', '.join(secondary)}")

    for nid, deg in degree.items():
        if deg == 0:
            add("warning", "ISOLATED_NODE", f"nodes:{nid}", "node has no walkway")
    comps = connected_components(ds)
    if len(comps) > 1:
        sizes = sorted((len(c) for c in comps), reverse=True)
        add("warning", "DISCONNECTED", "graph", f"{len(comps)} components (sizes {sizes}); unmarked gaps must be surveyed")

    for b in ds.buildings:
        where = f"buildings:{b['building_id']}"
        for nid in b["entrance_node_ids"] or []:
            if nid not in node_by_id:
                add("error", "UNKNOWN_NODE", where, f"entrance_node_ids '{nid}' not in nodes.csv")
        for nid in b["step_free_entrance_ids"] or []:
            if nid not in (b["entrance_node_ids"] or []):
                add("error", "STEP_FREE_NOT_ENTRANCE", where, f"step_free_entrance_ids '{nid}' not in entrance_node_ids")
        if b["lift_available"] == "unknown":
            add("warning", "LIFT_UNKNOWN", where, "lift availability unknown")
        if b["lift_available"] == "yes":
            if not (b["lift_open"] and b["lift_close"]):
                add("warning", "LIFT_NO_HOURS", where, "lift_available=yes but operating hours missing")
            elif b["lift_open"] == b["lift_close"]:
                add("error", "LIFT_HOURS", where, "lift_open equals lift_close")

    sources = {r.get("source") for t in (ds.nodes, ds.edges, ds.buildings) for r in t}
    if "osm" in sources and not (ds.path / "ATTRIBUTION.md").exists():
        add("warning", "OSM_ATTRIBUTION", str(ds.path), "OSM-derived records but no ATTRIBUTION.md (ODbL requires attribution)")
    if "synthetic" in sources:
        add("info", "SYNTHETIC", str(ds.path), "dataset contains synthetic records; not campus evidence")
    return issues


def completeness(ds: Dataset, fields: Optional[dict] = None) -> dict:
    fields = fields or load_fields()
    edges = ds.edges
    total = len(edges)
    target = fields["completeness_target_pct"]

    def known(e, c):
        return e.get(c) not in (None, "unknown")

    per_attr = {c: sum(known(e, c) for e in edges) for c in fields["completeness_attributes"] + fields["secondary_attributes"]}
    complete = sum(all(known(e, c) for c in fields["completeness_attributes"]) for e in edges)
    design = sum(all(known(e, c) for c in fields["design_attributes"]) for e in edges)
    return {
        "edges_total": total,
        "edges_complete": complete,
        "edges_complete_pct": round(100 * complete / total, 1) if total else 0.0,
        "edges_design_complete": design,
        "design_criterion_1_met": bool(total) and design == total,
        "target_pct": target,
        "target_met": bool(total) and 100 * complete / total >= target,
        "per_attribute_known": per_attr,
        "success_criterion_1_met": bool(total) and complete == total,
    }


def quality_report(ds: Dataset, issues: list[Issue], fields: Optional[dict] = None) -> dict:
    count = lambda lvl: sum(i.level == lvl for i in issues)  # noqa: E731
    edges = ds.edges
    return {
        "dataset": str(ds.path),
        "synthetic": ds.is_synthetic,
        "counts": {"nodes": len(ds.nodes), "edges": len(edges), "buildings": len(ds.buildings)},
        "verification": {s: sum(e["verification_status"] == s for e in edges) for s in ("verified", "unverified", "disputed")},
        "completeness": completeness(ds, fields),
        "issue_counts": {"error": count("error"), "warning": count("warning"), "info": count("info")},
        "issues": [i.as_dict() for i in issues],
    }


# ------------------------------------------------------------------------ graph
class Graph:
    """Undirected multigraph; parallel walkways between two nodes are kept apart by edge_id."""

    def __init__(self, ds: Dataset):
        self.nodes = {n["node_id"]: n for n in ds.nodes}
        self.edges = {e["edge_id"]: e for e in ds.edges}
        self.buildings = {b["building_id"]: b for b in ds.buildings}
        self.adj: dict[str, list[tuple[str, str]]] = {nid: [] for nid in self.nodes}
        for e in ds.edges:
            if e["from_node"] in self.adj and e["to_node"] in self.adj:
                self.adj[e["from_node"]].append((e["edge_id"], e["to_node"]))
                self.adj[e["to_node"]].append((e["edge_id"], e["from_node"]))

    def other_end(self, edge_id: str, node_id: str) -> str:
        e = self.edges[edge_id]
        return e["to_node"] if e["from_node"] == node_id else e["from_node"]


def connected_components(ds: Dataset) -> list[set]:
    adj: dict[str, set] = {n["node_id"]: set() for n in ds.nodes}
    for e in ds.edges:
        if e["from_node"] in adj and e["to_node"] in adj:
            adj[e["from_node"]].add(e["to_node"])
            adj[e["to_node"]].add(e["from_node"])
    seen, comps = set(), []
    for start in adj:
        if start in seen:
            continue
        stack, comp = [start], set()
        while stack:
            cur = stack.pop()
            if cur in comp:
                continue
            comp.add(cur)
            stack.extend(adj[cur] - comp)
        seen |= comp
        comps.append(comp)
    return comps


def dijkstra(graph: Graph, src: str, dst: str, edge_cost: Callable[[dict], Optional[float]]):
    """Lowest-cost path as (cost, [edge_id,...]); edge_cost returning None forbids an edge. None if unreachable."""
    if src not in graph.adj or dst not in graph.adj:
        return None
    if src == dst:
        return 0.0, []
    best = {src: 0.0}
    prev: dict[str, tuple[str, str]] = {}
    heap = [(0.0, src)]
    while heap:
        cost, node = heapq.heappop(heap)
        if cost > best.get(node, math.inf):
            continue
        if node == dst:
            path = []
            while node != src:
                eid, node = prev[node]
                path.append(eid)
            return cost, path[::-1]
        for eid, nxt in graph.adj[node]:
            c = edge_cost(graph.edges[eid])
            if c is None:
                continue
            new = cost + c
            if new < best.get(nxt, math.inf):
                best[nxt] = new
                prev[nxt] = (eid, node)
                heapq.heappush(heap, (new, nxt))
    return None
