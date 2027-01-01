"""Unit tests for app/cognitive/rule_engine.py (Design report Table 3.2).

Each test covers one hard rule with hand-made edge dicts shaped like the
rows returned by app.database.repository.list_edges (string enums,
optional slope_deg / width_m).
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
# R1 / R3: steps > 0 removes the edge (wheelchair, stroller)
# ---------------------------------------------------------------------------

def test_r1_wheelchair_excludes_steps():
    edge = _edge(stairs="yes", stair_count=12)
    assert rule_engine.check_edge(edge, "wheelchair", "12:00") == (
        False,
        "stairs_excluded",
    )


def test_r3_stroller_excludes_steps():
    edge = _edge(stairs="yes", stair_count=12)
    assert rule_engine.check_edge(edge, "stroller", "12:00") == (
        False,
        "stairs_excluded",
    )


def test_crutch_and_pedestrian_have_no_hard_stairs_rule():
    edge = _edge(stairs="yes", stair_count=12)
    assert rule_engine.check_edge(edge, "crutch", "12:00") == (True, None)
    assert rule_engine.check_edge(edge, "pedestrian", "12:00") == (True, None)


def test_stair_count_without_stairs_flag_still_blocks():
    # stairs == "unknown" but stair_count > 0 counts as steps > 0.
    edge = _edge(stairs="unknown", stair_count=5)
    assert rule_engine.check_edge(edge, "wheelchair", "12:00") == (
        False,
        "stairs_excluded",
    )


def test_unknown_stairs_never_blocks_only_warns():
    # Unknown stairs must remain usable with a warning for every profile
    # (missing data never silently trusted, never assumed inaccessible).
    edge = _edge(stairs="unknown", stair_count=None)
    for profile in ("wheelchair", "crutch", "stroller", "pedestrian"):
        assert rule_engine.check_edge(edge, profile, "12:00") == (
            True,
            "unknown_stairs",
        )


# ---------------------------------------------------------------------------
# R2 / R4: uncut kerb removes the edge (wheelchair, stroller)
# ---------------------------------------------------------------------------

def test_r2_r4_uncut_kerb_excludes_wheelchair_and_stroller():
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
# R5: blocked walkway (all profiles)
# ---------------------------------------------------------------------------

def test_r5_blocked_edge_excluded_for_all_profiles():
    edge = _edge(is_blocked=1)
    for profile in ("wheelchair", "crutch", "stroller", "pedestrian"):
        assert rule_engine.check_edge(edge, profile, "12:00") == (
            False,
            "edge_blocked",
        )


# ---------------------------------------------------------------------------
# R6: broken lift or outside operating hours (all profiles)
# ---------------------------------------------------------------------------

def test_r6_broken_lift_excluded_for_all_profiles():
    edge = _edge(edge_type="lift", in_service=0)
    for profile in ("wheelchair", "crutch", "stroller", "pedestrian"):
        assert rule_engine.check_edge(edge, profile, "12:00") == (
            False,
            "facility_out_of_service",
        )


def test_r6_outside_operating_hours():
    edge = _edge(open_hours="07:00-22:00")
    assert rule_engine.check_edge(edge, "pedestrian", "23:30") == (
        False,
        "outside_operating_hours",
    )
    assert rule_engine.check_edge(edge, "pedestrian", "14:00") == (True, None)


def test_r6_opening_hours_range_crossing_midnight():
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
# R7: wheelchair width below 0.815 m (ADA 2010 403.5.1)
# ---------------------------------------------------------------------------

def test_r7_wheelchair_excludes_width_below_0_815_m():
    edge = _edge(width_m=0.81)
    assert rule_engine.check_edge(edge, "wheelchair", "12:00") == (
        False,
        "width_too_narrow",
    )
    # 0.9 m passes R7 (only the 0.815 hard floor applies), though the fuzzy
    # narrow MF starts at 0.9.
    edge_ok = _edge(width_m=0.9)
    assert rule_engine.check_edge(edge_ok, "wheelchair", "12:00") == (True, None)


def test_r7_not_applied_to_other_profiles():
    edge = _edge(width_m=0.81)
    for profile in ("crutch", "stroller", "pedestrian"):
        assert rule_engine.check_edge(edge, profile, "12:00") == (True, None)


def test_unknown_width_never_blocks():
    edge = _edge(width_m=None)
    for profile in ("wheelchair", "crutch", "stroller", "pedestrian"):
        assert rule_engine.check_edge(edge, profile, "12:00") == (True, None)


# ---------------------------------------------------------------------------
# R8: wheelchair slope above 8 deg removes the edge
# ---------------------------------------------------------------------------

def test_r8_wheelchair_excludes_slope_above_8_deg():
    edge = _edge(slope_deg=8.5)
    assert rule_engine.check_edge(edge, "wheelchair", "12:00") == (
        False,
        "slope_too_steep",
    )
    # Exactly 8 deg passes (strictly above).
    edge_ok = _edge(slope_deg=8.0)
    assert rule_engine.check_edge(edge_ok, "wheelchair", "12:00") == (True, None)


def test_r8_not_applied_to_other_profiles():
    edge = _edge(slope_deg=8.5)
    for profile in ("crutch", "stroller", "pedestrian"):
        assert rule_engine.check_edge(edge, profile, "12:00") == (True, None)


def test_r8_missing_slope_warns_but_never_blocks():
    edge = _edge(slope_deg=None)
    for profile in ("wheelchair", "crutch", "stroller", "pedestrian"):
        allowed, reason = rule_engine.check_edge(edge, profile, "12:00")
        assert allowed is True
        assert reason == "unknown_slope"


# ---------------------------------------------------------------------------
# Disputed verification status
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


@pytest.mark.parametrize(
    "missing",
    [
        {"stairs": "unknown", "stair_count": None},
        {"slope_deg": None},
        {"stairs": "unknown", "stair_count": None, "slope_deg": None},
    ],
)
def test_disputed_edge_with_missing_data_is_blocked_for_wheelchair_only(missing):
    # Issue #9: the missing-data returns must not hide the disputed check.
    edge = _edge(verification_status="disputed", **missing)
    assert rule_engine.check_edge(edge, "wheelchair", "12:00") == (
        False,
        "disputed_data",
    )
    for profile in ("crutch", "stroller", "pedestrian"):
        assert rule_engine.check_edge(edge, profile, "12:00") == (
            True,
            "disputed_data",
        )


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"stairs": "yes", "stair_count": 4}, "stairs_excluded"),  # R1
        ({"kerb": "uncut"}, "uncut_kerb_excluded"),  # R2
        ({"is_blocked": 1}, "edge_blocked"),  # R5
        ({"in_service": 0}, "facility_out_of_service"),  # R6
        ({"open_hours": "07:00-08:00"}, "outside_operating_hours"),  # R6
        ({"width_m": 0.5}, "width_too_narrow"),  # R7
        ({"slope_deg": 9.0}, "slope_too_steep"),  # R8
    ],
)
def test_hard_rules_keep_priority_over_disputed_data(overrides, reason):
    edge = _edge(verification_status="disputed", **overrides)
    assert rule_engine.check_edge(edge, "wheelchair", "12:00") == (False, reason)


# ---------------------------------------------------------------------------
# String-comparison contract and rule order
# ---------------------------------------------------------------------------

def test_string_enums_never_evaluated_by_truthiness():
    # The string "unknown" is truthy; string comparison keeps it unknown.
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
# Table 3.3 parameters
# ---------------------------------------------------------------------------

def test_table_33_parameters():
    expected = {
        "wheelchair": (3.0, 5.0, 0.9),
        "crutch": (4.0, 8.0, 0.8),
        "stroller": (5.0, 8.0, 0.7),
        "pedestrian": (8.0, 15.0, 0.5),
    }
    for profile_id, (a, b, w) in expected.items():
        fp = get_profile(profile_id).fuzzy_params
        assert (fp.slope_a, fp.slope_b, fp.width_w) == (a, b, w)


def test_crutch_is_the_only_profile_with_steps_input():
    for profile_id in ("wheelchair", "stroller", "pedestrian"):
        assert get_profile(profile_id).has_steps_input is False
    assert get_profile("crutch").has_steps_input is True


# ---------------------------------------------------------------------------
# filter_edges
# ---------------------------------------------------------------------------

def test_filter_edges_partitions_reasons_and_keeps_order():
    # E_STEEP (12 deg) now trips R8 for wheelchair; other profiles keep it.
    edges = [
        _edge(edge_id="E_OK"),
        _edge(edge_id="E_BLOCKED", is_blocked=1),
        _edge(edge_id="E_STAIRS", stairs="yes", stair_count=10),
        _edge(edge_id="E_STEEP", slope_deg=12.0),
    ]
    usable, reasons = rule_engine.filter_edges(edges, "wheelchair", "12:00")
    assert [e["edge_id"] for e in usable] == ["E_OK"]
    assert reasons == {"edge_blocked", "stairs_excluded", "slope_too_steep"}

    # Pedestrian has no R8 and no R1: steep and stairs edges stay usable.
    usable_p, reasons_p = rule_engine.filter_edges(edges, "pedestrian", "12:00")
    assert [e["edge_id"] for e in usable_p] == ["E_OK", "E_STAIRS", "E_STEEP"]
    assert "slope_too_steep" not in reasons_p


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


def test_check_edge_accepts_profile_instance():
    edge = _edge(stairs="yes", stair_count=3)
    assert rule_engine.check_edge(edge, get_profile("wheelchair"), "12:00") == (
        False,
        "stairs_excluded",
    )
