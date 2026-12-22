"""Building facility frames (Issue #4).

Slot-value frames over ``buildings`` rows (entrance nodes, step-free
entrances, lift availability/hours, ramps, accessible toilets). The
cognitive engine currently receives ``buildings`` for interface
compatibility only — per-building facility constraints (e.g. closing a
building's entrances when its lift hours exclude the query time) are a
future extension, so this module is unused for now. It is kept as the
designated home for that logic.
"""

from __future__ import annotations

from typing import Any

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
