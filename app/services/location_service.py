"""Location, pathway GeoJSON and foreground GPS snapping services."""

from __future__ import annotations

import math
import sqlite3
from typing import Any

from app.database import repository

EARTH_RADIUS_M = 6_371_000.0


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in metres between two WGS84 coordinates."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _is_unnamed_transit_junction(node: dict[str, Any]) -> bool:
    """Return True for raw transit junctions without a building or human-readable label."""
    if node.get("node_type") != "junction" or node.get("building_id"):
        return False
    raw_name = str(node.get("name") or "").strip()
    node_id = str(node.get("node_id") or "").strip()
    return not raw_name or raw_name == node_id


def get_selectable_locations(
    conn: sqlite3.Connection,
    *,
    include_junctions: bool | None = None,
) -> list[dict[str, Any]]:
    """Return campus nodes enriched with their building frame facility details.

    Args:
        conn: Active SQLite connection.
        include_junctions:
            - `None` (default): include buildings, entrances, level nodes, and
              named landmark junctions, while excluding unnamed raw transit
              junctions (e.g. `OSM1471623412` where `name == node_id`).
            - `True`: include all nodes, including raw transit junctions.
            - `False`: strictly exclude all `junction` nodes.
    """
    buildings_by_id = {b["building_id"]: b for b in repository.list_buildings(conn)}
    nodes = repository.list_nodes(conn)

    locations: list[dict[str, Any]] = []
    for node in nodes:
        if include_junctions is False and node.get("node_type") == "junction":
            continue
        if include_junctions is None and _is_unnamed_transit_junction(node):
            continue

        building = (
            buildings_by_id.get(node["building_id"])
            if node.get("building_id")
            else None
        )
        facilities = None
        if building is not None:
            facilities = {
                "entrance_node_ids": building.get("entrance_node_ids", ""),
                "step_free_entrance_ids": building.get("step_free_entrance_ids", ""),
                "lift_available": building["lift_available"],
                "lift_open": building["lift_open"],
                "lift_close": building["lift_close"],
                "lift_days": building["lift_days"],
                "ramp_locations": building["ramp_locations"],
                "accessible_toilet": building.get("accessible_toilet", "unknown"),
                "facilities": building.get("facilities", ""),
            }

        locations.append(
            {
                "id": node["node_id"],
                "node_id": node["node_id"],
                "name": node["name"],
                "description": (
                    building["description"]
                    if building and building.get("description")
                    else node.get("notes") or node["node_type"].title()
                ),
                "node_type": node["node_type"],
                "building_id": node["building_id"],
                "level": node["level"],
                # Explicit coordinate formats to avoid GeoJSON vs Leaflet confusion
                "position": [node["lat"], node["lon"]],
                "coordinates": [node["lon"], node["lat"]],
                "verification_status": node["verification_status"],
                "observed_date": node["observed_date"],
                "facilities": facilities,
            }
        )
    return locations


def get_pathways_geojson(conn: sqlite3.Connection) -> dict[str, Any]:
    """Build a GeoJSON FeatureCollection of all walkways (RFC 7946 [lon, lat])."""
    nodes_by_id = {n["node_id"]: n for n in repository.list_nodes(conn)}
    edges = repository.list_edges(conn, include_blocked=True)

    features: list[dict[str, Any]] = []
    for edge in edges:
        src = nodes_by_id.get(edge["from_node"])
        dst = nodes_by_id.get(edge["to_node"])
        if src is None or dst is None:
            continue

        features.append(
            {
                "type": "Feature",
                "id": edge["edge_id"],
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [src["lon"], src["lat"]],
                        [dst["lon"], dst["lat"]],
                    ],
                },
                "properties": {
                    "edge_id": edge["edge_id"],
                    "from_node": edge["from_node"],
                    "to_node": edge["to_node"],
                    "edge_type": edge.get("edge_type", "walkway"),
                    "distance_m": edge["distance_m"],
                    "stairs": edge["stairs"],
                    "stair_count": edge["stair_count"],
                    "ramp": edge["ramp"],
                    "slope_deg": edge["slope_deg"],
                    "width_m": edge["width_m"],
                    "surface": edge["surface"],
                    "surface_score": edge.get("surface_score"),
                    "kerb": edge.get("kerb", "unknown"),
                    "covered": edge["covered"],
                    "slippery_when_wet": edge.get("slippery_when_wet", "unknown"),
                    "obstacles": edge["obstacles"],
                    "shared_with_vehicles": bool(edge["shared_with_vehicles"]),
                    "open_hours": edge["open_hours"],
                    "in_service": bool(edge["in_service"]),
                    "is_blocked": bool(edge["is_blocked"]),
                    "verification_status": edge["verification_status"],
                    "observed_date": edge["observed_date"],
                    "source": edge["source"],
                },
            }
        )

    return {"type": "FeatureCollection", "features": features}


def find_nearest_node(
    conn: sqlite3.Connection,
    lat: float,
    lon: float,
    max_snap_distance_m: float = 100.0,
) -> dict[str, Any]:
    """Find the closest campus node to a foreground GPS coordinate without storing it."""
    nodes = repository.list_nodes(conn)
    if not nodes:
        return {
            "within_zone": False,
            "distance_m": None,
            "max_snap_distance_m": max_snap_distance_m,
            "nearest_node": None,
            "warning": "No campus nodes are loaded in the database.",
        }

    best_node = None
    best_dist = float("inf")
    for node in nodes:
        dist = haversine_m(lat, lon, node["lat"], node["lon"])
        if dist < best_dist:
            best_dist = dist
            best_node = node

    within_zone = best_dist <= max_snap_distance_m
    warning = (
        "Proximity to a node does not guarantee a step-free connecting path from your exact spot."
        if within_zone
        else (
            f"Your current location is {best_dist:.1f} m from the nearest campus node "
            f"(limit {max_snap_distance_m:.0f} m). Please select a starting point manually."
        )
    )

    return {
        "within_zone": within_zone,
        "distance_m": round(best_dist, 1),
        "max_snap_distance_m": max_snap_distance_m,
        "nearest_node": (
            {
                "node_id": best_node["node_id"],
                "name": best_node["name"],
                "building_id": best_node["building_id"],
                "position": [best_node["lat"], best_node["lon"]],
                "coordinates": [best_node["lon"], best_node["lat"]],
            }
            if best_node is not None
            else None
        ),
        "warning": warning,
    }
