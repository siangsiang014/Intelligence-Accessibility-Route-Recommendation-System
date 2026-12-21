"""Tests for the Mamdani fuzzy difficulty engine (Design report 3.3-3.4)."""

from __future__ import annotations

import pytest

from app.cognitive.fuzzy_engine import (
    FuzzyInferenceError,
    MAX_FACTOR,
    MIN_FACTOR,
    difficulty_factor,
    reset_cache,
)
from app.cognitive.membership_functions import exposure_score, surface_score
from app.cognitive.mobility_profiles import VALID_PROFILES


def _edge(**overrides) -> dict:
    base = {
        "edge_id": "E_TEST",
        "slope_deg": 2.0,
        "width_m": 2.0,
        "surface": "smooth_paved",
        "covered": "yes",
        "stair_count": 0,
    }
    base.update(overrides)
    return base


@pytest.fixture(autouse=True)
def _fresh_cache():
    reset_cache()
    yield
    reset_cache()


# ---------------------------------------------------------------------------
# Table 3.3 parameter effect on the MFs
# ---------------------------------------------------------------------------

def test_table_33_parameters_shape_slope_difficulty():
    # Same slope, different profiles: wheelchair (a=3) judges it steeper
    # than pedestrian (a=8). Difficulty must be non-decreasing in profile
    # constraint order at every slope in the transition band.
    for slope in (3.5, 4.0, 5.0, 6.0, 8.0, 12.0):
        edge = _edge(slope_deg=slope)
        wc = difficulty_factor(edge, "wheelchair")
        ped = difficulty_factor(edge, "pedestrian")
        assert wc >= ped, (
            f"slope={slope}: wheelchair {wc} < pedestrian {ped}"
        )


def test_wheelchair_steep_starts_lower_than_pedestrian():
    # 4 deg is past wheelchair's slope_a (3) but below pedestrian's (8):
    # the same edge must be judged harder for wheelchair.
    edge = _edge(slope_deg=4.0)
    assert difficulty_factor(edge, "wheelchair") > difficulty_factor(edge, "pedestrian")


# ---------------------------------------------------------------------------
# Core sanity: range and monotonicity
# ---------------------------------------------------------------------------

def test_factor_always_within_bounds():
    for slope in (0.0, 3.0, 5.0, 8.0, 12.0, 20.0, 29.9):
        for width in (0.3, 0.5, 0.9, 1.2, 1.8, 3.0):
            for surface in ("smooth_paved", "tiles", "rough_paved", "gravel"):
                for covered in ("yes", "partial", "no"):
                    for profile in VALID_PROFILES:
                        edge = _edge(
                            slope_deg=slope, width_m=width,
                            surface=surface, covered=covered,
                        )
                        for weather in ("clear", "raining"):
                            f = difficulty_factor(edge, profile, weather)
                            assert MIN_FACTOR <= f <= MAX_FACTOR


def test_steeper_slope_never_lowers_difficulty():
    for profile in VALID_PROFILES:
        factors = [
            difficulty_factor(_edge(slope_deg=s), profile)
            for s in (0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 12.0, 15.0, 20.0)
        ]
        for prev, cur in zip(factors, factors[1:]):
            assert cur >= prev - 1e-9, (
                f"{profile}: difficulty dropped from {prev} to {cur}"
            )


def test_narrower_width_never_lowers_difficulty():
    for profile in VALID_PROFILES:
        factors = [
            difficulty_factor(_edge(width_m=w), profile)
            for w in (0.3, 0.6, 0.9, 1.2, 1.6, 2.0, 3.0)
        ]
        for prev, cur in zip(factors, factors[1:]):
            assert cur <= prev + 1e-9


def test_rougher_surface_never_lowers_difficulty():
    for profile in VALID_PROFILES:
        factors = [
            difficulty_factor(_edge(surface=s), profile)
            for s in ("smooth_paved", "tiles", "rough_paved", "gravel")
        ]
        for prev, cur in zip(factors, factors[1:]):
            assert cur >= prev - 1e-9


# ---------------------------------------------------------------------------
# Report-specific behaviour
# ---------------------------------------------------------------------------

def test_steep_rough_wet_slope_scores_very_hard():
    # F4/F8: steep AND poor, or high exposure AND steep -> very hard
    # (>= hard plateau ~2.7). Slope 16 deg is unambiguously steep for every
    # profile (pedestrian's slope_b is 15; the others are lower).
    edge = _edge(
        slope_deg=16.0, width_m=1.0, surface="gravel",
        covered="no", slippery_when_wet="yes",
    )
    for profile in VALID_PROFILES:
        f = difficulty_factor(edge, profile, "raining")
        assert f >= 2.7, f"{profile}: steep+rough+wet scored {f}, expected very hard"


def test_f12_never_lowers_score_of_hard_segment():
    # F12 fires on high exposure + good surface + flat slope. On a hard
    # segment (steep or poor surface) the max aggregation must keep the
    # hard/very-hard output dominant — rain on a good flat segment is only
    # moderate, and adding rain to a steep segment must not reduce it.
    steep_wet = _edge(slope_deg=12.0, surface="rough_paved", covered="no")
    steep_dry = _edge(slope_deg=12.0, surface="rough_paved", covered="yes")
    for profile in VALID_PROFILES:
        wet = difficulty_factor(steep_wet, profile, "raining")
        dry = difficulty_factor(steep_dry, profile, "clear")
        assert wet >= dry, f"{profile}: rain lowered a hard segment ({dry} -> {wet})"


def test_crutch_difficulty_rises_with_step_count():
    # F9: many steps -> hard. The steps antecedent exists only for crutch.
    none = _edge(stairs="no", stair_count=0)
    few = _edge(stairs="yes", stair_count=4)
    many = _edge(stairs="yes", stair_count=16)
    f_none = difficulty_factor(none, "crutch")
    f_few = difficulty_factor(few, "crutch")
    f_many = difficulty_factor(many, "crutch")
    assert f_many > f_none, f"many steps ({f_many}) must beat no steps ({f_none})"
    assert f_many >= f_few >= f_none - 1e-9


def test_exposure_is_input_not_post_multiplier():
    # Exposure formula: 0 when clear; max(1-cover, slippery) when raining.
    assert exposure_score(_edge(covered="yes"), "clear") == 0.0
    assert exposure_score(_edge(covered="yes"), "raining") == 0.0
    assert exposure_score(_edge(covered="no"), "raining") == 1.0
    assert exposure_score(_edge(covered="partial"), "raining") == 0.5
    assert exposure_score(_edge(covered="unknown"), "raining") == 1.0
    # slippery_when_wet forces at least 0.5 even under partial cover
    edge = _edge(covered="partial", slippery_when_wet="yes")
    assert exposure_score(edge, "raining") == 0.5


def test_rain_raises_difficulty_only_on_exposed_edges():
    covered = _edge(slope_deg=3.0, surface="smooth_paved", covered="yes")
    uncovered = _edge(slope_deg=3.0, surface="smooth_paved", covered="no")
    for profile in VALID_PROFILES:
        assert (
            difficulty_factor(uncovered, profile, "raining")
            > difficulty_factor(uncovered, profile, "clear")
        )
        assert (
            difficulty_factor(covered, profile, "raining")
            == difficulty_factor(covered, profile, "clear")
        )


def test_no_rule_fires_raises_error(monkeypatch):
    # No silent fallback: if the rule base somehow fires nothing, the
    # engine must raise FuzzyInferenceError. Simulated by replacing the
    # cached control system with one that has an empty rule set.
    from skfuzzy import control as ctrl

    import app.cognitive.fuzzy_engine as fe
    from app.cognitive.mobility_profiles import get_profile

    profile = get_profile("pedestrian")
    fe._CONTROL_SYSTEMS[("pedestrian", "clear")] = ctrl.ControlSystem([])
    with pytest.raises(FuzzyInferenceError):
        fe.difficulty_factor(
            {"slope_deg": 2.0, "width_m": 2.0, "surface": "smooth_paved"},
            "pedestrian",
            "clear",
        )


# ---------------------------------------------------------------------------
# Surface score mapping (report 1/3/6/9)
# ---------------------------------------------------------------------------

def test_surface_score_mapping_1_3_6_9():
    assert surface_score({"surface": "smooth_paved"}) == 1.0
    assert surface_score({"surface": "tiles"}) == 3.0
    assert surface_score({"surface": "rough_paved"}) == 6.0
    assert surface_score({"surface": "gravel"}) == 9.0
    assert surface_score({"surface": "grass"}) == 9.0
    assert surface_score({"surface": "dirt"}) == 9.0
    # unknown -> cautious fair (3), never assumed good
    assert surface_score({"surface": "unknown"}) == 3.0
    assert surface_score({}) == 3.0


def test_surface_score_prefers_explicit_score():
    assert surface_score({"surface": "smooth_paved", "surface_score": 7.0}) == 7.0


# ---------------------------------------------------------------------------
# Missing-data cautious defaults
# ---------------------------------------------------------------------------

def test_missing_slope_uses_cautious_default():
    no_slope = _edge(slope_deg=None)
    flat = _edge(slope_deg=0.0)
    for profile in VALID_PROFILES:
        f = difficulty_factor(no_slope, profile)
        assert MIN_FACTOR <= f <= MAX_FACTOR
    # Wheelchair's default (4 deg) is past its slope_a (3), so a missing
    # slope is judged harder than an explicitly flat edge.
    assert (
        difficulty_factor(no_slope, "wheelchair")
        >= difficulty_factor(flat, "wheelchair")
    )


def test_missing_width_and_steps_use_cautious_defaults():
    for profile in VALID_PROFILES:
        f = difficulty_factor(_edge(width_m=None, stair_count=None), profile)
        assert MIN_FACTOR <= f <= MAX_FACTOR


# ---------------------------------------------------------------------------
# Determinism / caching
# ---------------------------------------------------------------------------

def test_factor_is_deterministic():
    edge = _edge(slope_deg=5.0, width_m=1.1, surface="tiles")
    assert difficulty_factor(edge, "stroller") == difficulty_factor(edge, "stroller")


def test_all_profiles_have_control_systems():
    edge = _edge(slope_deg=4.0, width_m=1.0, surface="rough_paved")
    for profile in VALID_PROFILES:
        for weather in ("clear", "raining"):
            assert MIN_FACTOR <= difficulty_factor(edge, profile, weather) <= MAX_FACTOR
