"""Unit tests for app/cognitive/rule_engine.py hard rules (Issue #4, part 1).

Each test covers one rule with hand-made edge dicts shaped like the rows
returned by app.database.repository.list_edges (string enums, optional
slope_deg / width_m).
"""

from __future__ import annotations

import pytest

from app.cognitive import rule_engine
from app.cognitive.mobility_profiles import get_profile


def _edge(**overrides: object) -> dict:
    """Baseline edge that passes every rule for every profile."""
    base = {
        "edge_id": "E_TEST",
        "from_node": "A",
        "to_node": "B",
        "edge_type": "walkway",
        "distance_m": 50.0,
        "stairs": "no",
        "stair_count": 0,
        "ramp": "no",
        "slope_deg": 2.0,
        "width_m": 2.0,
        "surface": "smooth_paved",
        "kerb": "none",
        "covered": "no",
        "in_service": 1,
        "is_blocked": 0,
        "open_hours": None,
        "verification_status": "verified",
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# Rule 1: blocked walkway (R5)
# ---------------------------------------------------------------------------

def test_blocked_edge_is_excluded_for_all_profiles():
    edge = _edge(is_blocked=1)
    for profile in ("wheelchair", "crutch", "stroller", "pedestrian"):
        assert rule_engine.check_edge(edge, profile, "12:00") == (
            False,
            "edge_blocked",
        )


# ---------------------------------------------------------------------------
# Rule 2: out of service (R6)
# ---------------------------------------------------------------------------

def test_broken_lift_is_excluded_for_all_profiles():
    edge = _edge(edge_type="lift", in_service=0)
    for profile in ("wheelchair", "crutch", "stroller", "pedestrian"):
        assert rule_engine.check_edge(edge, profile, "12:00") == (
            False,
            "facility_out_of_service",
        )


# ---------------------------------------------------------------------------
# Rule 3: opening hours (R6)
# ---------------------------------------------------------------------------

def test_edge_closed_outside_opening_hours():
    edge = _edge(open_hours="07:00-22:00")
    assert rule_engine.check_edge(edge, "pedestrian", "23:30") == (
        False,
        "outside_operating_hours",
    )


def test_edge_open_inside_opening_hours():
    edge = _edge(open_hours="07:00-22:00")
    assert rule_engine.check_edge(edge, "pedestrian", "14:00") == (True, None)


def test_opening_hours_range_crossing_midnight():
    # 22:00-06:00 wraps past midnight: open late at night and early morning,
    # closed in the middle of the day.
    edge = _edge(open_hours="22:00-06:00")
    assert rule_engine.check_edge(edge, "pedestrian", "23:30") == (True, None)
    assert rule_engine.check_edge(edge, "pedestrian", "05:00") == (True, None)
    assert rule_engine.check_edge(edge, "pedestrian", "14:00") == (
        False,
        "outside_operating_hours",
    )


def test_malformed_open_hours_never_blocks():
    edge = _edge(open_hours="whenever")
    assert rule_engine.check_edge(edge, "pedestrian", "14:00") == (True, None)


# ---------------------------------------------------------------------------
# Rule 4: stairs (R1/R3)
# ---------------------------------------------------------------------------

def test_wheelchair_excludes_stairs():
    edge = _edge(stairs="yes", stair_count=12)
    assert rule_engine.check_edge(edge, "wheelchair", "12:00") == (
        False,
        "stairs_excluded",
    )


def test_stroller_excludes_stairs():
    edge = _edge(stairs="yes", stair_count=12)
    assert rule_engine.check_edge(edge, "stroller", "12:00") == (
        False,
        "stairs_excluded",
    )


def test_pedestrian_and_crutch_allow_stairs():
    edge = _edge(stairs="yes", stair_count=12)
    assert rule_engine.check_edge(edge, "pedestrian", "12:00") == (True, None)
    assert rule_engine.check_edge(edge, "crutch", "12:00") == (True, None)


def test_stair_count_without_stairs_flag_still_blocks():
    # stairs == "unknown" but stair_count > 0 counts as confirmed steps.
    edge = _edge(stairs="unknown", stair_count=5)
    assert rule_engine.check_edge(edge, "wheelchair", "12:00") == (
        False,
        "stairs_excluded",
    )


def test_wheelchair_excludes_unknown_stairs():
    edge = _edge(stairs="unknown", stair_count=None)
    assert rule_engine.check_edge(edge, "wheelchair", "12:00") == (
        False,
        "unknown_stairs_excluded",
    )


def test_stroller_allows_unknown_stairs_with_warning():
    edge = _edge(stairs="unknown", stair_count=None)
    assert rule_engine.check_edge(edge, "stroller", "12:00") == (
        True,
        "unknown_stairs",
    )


# ---------------------------------------------------------------------------
# Rule 4b: uncut kerb (R2/R4)
# ---------------------------------------------------------------------------

def test_uncut_kerb_excludes_wheelchair_and_stroller():
    edge = _edge(kerb="uncut")
    assert rule_engine.check_edge(edge, "wheelchair", "12:00") == (
        False,
        "uncut_kerb_excluded",
    )
    assert rule_engine.check_edge(edge, "stroller", "12:00") == (
        False,
        "uncut_kerb_excluded",
    )


def test_uncut_kerb_allowed_for_crutch_and_pedestrian():
    edge = _edge(kerb="uncut")
    assert rule_engine.check_edge(edge, "crutch", "12:00") == (True, None)
    assert rule_engine.check_edge(edge, "pedestrian", "12:00") == (True, None)


# ---------------------------------------------------------------------------
# Rule 5: slope hard limit
# ---------------------------------------------------------------------------

def test_wheelchair_excludes_slope_above_10_deg():
    edge = _edge(slope_deg=12.0)
    assert rule_engine.check_edge(edge, "wheelchair", "12:00") == (
        False,
        "slope_too_steep",
    )


def test_wheelchair_allows_slope_at_10_deg_boundary():
    edge = _edge(slope_deg=10.0)
    assert rule_engine.check_edge(edge, "wheelchair", "12:00") == (True, None)


def test_unknown_slope_never_blocks():
    edge = _edge(slope_deg=None)
    for profile in ("wheelchair", "crutch", "stroller", "pedestrian"):
        assert rule_engine.check_edge(edge, profile, "12:00") == (True, None)


# ---------------------------------------------------------------------------
# Rule 6: width hard limit
# ---------------------------------------------------------------------------

def test_wheelchair_excludes_width_below_0_9_m():
    edge = _edge(width_m=0.85)
    assert rule_engine.check_edge(edge, "wheelchair", "12:00") == (
        False,
        "width_too_narrow",
    )


def test_stroller_allows_width_below_wheelchair_limit():
    # 0.80 m passes the 0.7 m stroller minimum.
    edge = _edge(width_m=0.80)
    assert rule_engine.check_edge(edge, "stroller", "12:00") == (True, None)
    # but still fails the wheelchair 0.9 m minimum.
    assert rule_engine.check_edge(edge, "wheelchair", "12:00") == (
        False,
        "width_too_narrow",
    )


def test_unknown_width_never_blocks():
    edge = _edge(width_m=None)
    for profile in ("wheelchair", "crutch", "stroller", "pedestrian"):
        assert rule_engine.check_edge(edge, profile, "12:00") == (True, None)


# ---------------------------------------------------------------------------
# Rule 7: disputed verification status
# ---------------------------------------------------------------------------

def test_wheelchair_excludes_disputed_edges():
    edge = _edge(verification_status="disputed")
    assert rule_engine.check_edge(edge, "wheelchair", "12:00") == (
        False,
        "disputed_data",
    )


def test_disputed_edges_allowed_with_warning_for_other_profiles():
    edge = _edge(verification_status="disputed")
    for profile in ("crutch", "stroller", "pedestrian"):
        assert rule_engine.check_edge(edge, profile, "12:00") == (
            True,
            "disputed_data",
        )


# ---------------------------------------------------------------------------
# String-comparison contract
# ---------------------------------------------------------------------------

def test_stairs_never_evaluated_by_truthiness():
    # The string "unknown" is truthy; a truthiness check would wrongly count
    # it as stairs. String comparison must keep it unknown.
    edge = _edge(stairs="unknown", stair_count=None)
    assert rule_engine.check_edge(edge, "stroller", "12:00") == (
        True,
        "unknown_stairs",
    )


def test_rule_order_blocked_beats_out_of_service():
    # is_blocked is checked first: both flags set -> edge_blocked.
    edge = _edge(is_blocked=1, in_service=0)
    assert rule_engine.check_edge(edge, "pedestrian", "12:00") == (
        False,
        "edge_blocked",
    )


# ---------------------------------------------------------------------------
# filter_edges
# ---------------------------------------------------------------------------

def test_filter_edges_partitions_reasons_and_keeps_order():
    edges = [
        _edge(edge_id="E_OK"),
        _edge(edge_id="E_BLOCKED", is_blocked=1),
        _edge(edge_id="E_STAIRS", stairs="yes", stair_count=10),
        _edge(edge_id="E_STEEP", slope_deg=12.0),
    ]
    usable, reasons = rule_engine.filter_edges(edges, "wheelchair", "12:00")
    assert [e["edge_id"] for e in usable] == ["E_OK"]
    assert reasons == {"edge_blocked", "stairs_excluded", "slope_too_steep"}


def test_filter_edges_warnings_are_not_blocking_reasons():
    edges = [
        _edge(edge_id="E_UNKNOWN_STAIRS", stairs="unknown", stair_count=None),
        _edge(edge_id="E_DISPUTED", verification_status="disputed"),
    ]
    usable, reasons = rule_engine.filter_edges(edges, "stroller", "12:00")
    assert [e["edge_id"] for e in usable] == ["E_UNKNOWN_STAIRS", "E_DISPUTED"]
    assert reasons == set()


def test_unknown_profile_raises_value_error():
    with pytest.raises(ValueError):
        rule_engine.check_edge(_edge(), "bicycle", "12:00")


def test_get_profile_returns_hard_limits():
    wheelchair = get_profile("wheelchair")
    assert wheelchair.allow_stairs is False
    assert wheelchair.allow_unknown_stairs is False
    assert wheelchair.max_slope_deg == 10.0
    assert wheelchair.min_width_m == 0.9


def test_check_edge_accepts_profile_instance():
    edge = _edge(stairs="yes", stair_count=3)
    assert rule_engine.check_edge(edge, get_profile("wheelchair"), "12:00") == (
        False,
        "stairs_excluded",
    )
