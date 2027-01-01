"""Building facility frames (Issues #4 and #10).

Slot-value frames over ``buildings`` rows (entrance nodes, step-free
entrances, lift availability/hours, ramps, accessible toilets).
``route_engine`` uses the lift slots:

* ``lift_open`` / ``lift_close`` fill in the hours of a lift edge that has
  no ``open_hours`` of its own, so rule R6 can be applied to it;
* ``lift_available == "no"`` adds a warning to routes using that
  building's lift. It never blocks the lift.

A lift edge belongs to the building(s) of its two end nodes. The other
slots are not used by the engine.
"""

from __future__ import annotations

from typing import Any

from app.cognitive.rule_engine import _parse_hhmm

#: Frame slots exported per building.
FRAME_SLOTS: tuple[str, ...] = (
    "entrance_node_ids",
    "step_free_entrance_ids",
    "lift_available",
    "lift_open",
    "lift_close",
    "ramp_locations",
    "accessible_toilet",
)


def build_frames(buildings: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Return building_id -> frame dict with the slots above."""
    return {
        b["building_id"]: {slot: b.get(slot) for slot in FRAME_SLOTS}
        for b in buildings
    }


def is_lift_edge(edge: dict[str, Any]) -> bool:
    """True when the edge is a lift."""
    return str(edge.get("edge_type", "walkway")).strip().lower() == "lift"


def _edge_building_ids(
    edge: dict[str, Any], nodes_by_id: dict[str, dict[str, Any]]
) -> list[str]:
    """Sorted building ids of the edge's end nodes (none, one or two)."""
    ids = {
        nodes_by_id.get(edge[end], {}).get("building_id")
        for end in ("from_node", "to_node")
    }
    return sorted(b for b in ids if b)


def _frame_lift_hours(frame: dict[str, Any]) -> str | None:
    """The frame's lift hours as "HH:MM-HH:MM"; None if missing or invalid."""
    opens, closes = frame.get("lift_open"), frame.get("lift_close")
    if _parse_hhmm(opens) is None or _parse_hhmm(closes) is None:
        return None
    return f"{opens}-{closes}"


def fill_lift_hours(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    frames: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return the edges with missing lift hours taken from building frames.

    Hours already on an edge always win. Filled edges are copies, so the
    input is never mutated. A lift stays without hours when no frame has
    them, or when it joins two buildings whose hours differ.
    """
    nodes_by_id = {n["node_id"]: n for n in nodes}
    filled: list[dict[str, Any]] = []
    for edge in edges:
        if is_lift_edge(edge) and not edge.get("open_hours"):
            hours = {
                _frame_lift_hours(frames.get(building_id, {}))
                for building_id in _edge_building_ids(edge, nodes_by_id)
            } - {None}
            if len(hours) == 1:
                edge = {**edge, "open_hours": hours.pop()}
        filled.append(edge)
    return filled


def lift_warnings(
    path_edges: list[dict[str, Any]],
    nodes_by_id: dict[str, dict[str, Any]],
    frames: dict[str, dict[str, Any]],
) -> list[str]:
    """Warnings about the lifts on a route (edges from fill_lift_hours)."""
    warnings: list[str] = []
    lifts = [e for e in path_edges if is_lift_edge(e)]

    unknown_hours = [e["edge_id"] for e in lifts if not e.get("open_hours")]
    if unknown_hours:
        warnings.append(
            f"Lift hours are unknown for segment(s): {', '.join(unknown_hours)}. "
            "Check that the lift is running before you go."
        )

    for edge in lifts:
        for building_id in _edge_building_ids(edge, nodes_by_id):
            if frames.get(building_id, {}).get("lift_available") == "no":
                warnings.append(
                    f"Building {building_id} is recorded as having no lift "
                    f"available, but this route uses lift segment {edge['edge_id']}."
                )
    return warnings
