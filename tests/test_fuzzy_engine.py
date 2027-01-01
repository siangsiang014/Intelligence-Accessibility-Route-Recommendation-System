"""Tests for the Mamdani fuzzy difficulty engine (Design report 3.3-3.4)."""

from __future__ import annotations

import pytest

from app.cognitive.fuzzy_engine import (
    DEFAULT_STEP_COUNT,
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
    fe._CONTROL_SYSTEMS["pedestrian"] = ctrl.ControlSystem([])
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
# Rule-base totality: a grid sweep proves at least one rule always fires
# (the "raise if no rule fires" behaviour must never trigger on real input).
# Firing strengths are computed directly from the MFs (min for AND, max
# over rules) with numpy instead of full inference, and the grid values
# are the MF breakpoints plus midpoints between them, so every region is
# covered without a dense grid.
# ---------------------------------------------------------------------------

def _mf_value(variable, label: str, x: float) -> float:
    """Membership of crisp x in variable[label] (interp on its MF)."""
    import numpy as np
    return float(np.interp(x, variable.universe, variable[label].mf))


def _grid_from_variable(variable) -> list[float]:
    """Breakpoints of all terms plus midpoints between consecutive ones.

    Breakpoints come from the trimf/trapmf parameter tuples recorded in
    membership_functions.VARIABLE_BREAKPOINTS (falling back to the
    universe bounds); the engine clamps inputs strictly inside the
    universe, so the exact bounds are excluded.
    """
    from app.cognitive.membership_functions import VARIABLE_BREAKPOINTS

    bps: set[float] = {float(variable.universe[0]), float(variable.universe[-1])}
    for term_params in VARIABLE_BREAKPOINTS.get(variable.label, {}).values():
        bps.update(float(b) for b in term_params)
    ordered = sorted(bps)
    values = ordered + [(a + b) / 2.0 for a, b in zip(ordered, ordered[1:])]
    lo, hi = float(variable.universe[0]), float(variable.universe[-1])
    return [v for v in values if lo < v < hi]


def test_grid_sweep_always_fires_at_least_one_rule():
    from app.cognitive import membership_functions as mf
    from app.cognitive.mobility_profiles import MOBILITY_PROFILES

    checked = 0
    for profile in MOBILITY_PROFILES.values():
        fp = profile.fuzzy_params
        variables = mf.build_variables(
            fp.slope_a, fp.slope_b, fp.width_w,
            with_steps=profile.has_steps_input,
        )
        slope, width = variables["slope"], variables["width"]
        surface, exposure = variables["surface"], variables["exposure"]
        steps = variables.get("steps")

        slope_vals = _grid_from_variable(slope)
        width_vals = _grid_from_variable(width)
        surface_vals = _grid_from_variable(surface)
        exposure_vals = _grid_from_variable(exposure)
        steps_vals = _grid_from_variable(steps) if steps is not None else [None]

        for s in slope_vals:
            for w in width_vals:
                for sf in surface_vals:
                    for ex in exposure_vals:
                        for st in steps_vals:
                            m = {
                                "slope": {lab: _mf_value(slope, lab, s) for lab in slope.terms},
                                "width": {lab: _mf_value(width, lab, w) for lab in width.terms},
                                "surface": {lab: _mf_value(surface, lab, sf) for lab in surface.terms},
                                "exposure": {lab: _mf_value(exposure, lab, ex) for lab in exposure.terms},
                            }
                            has_steps = steps is not None
                            if has_steps:
                                m["steps"] = {
                                    lab: _mf_value(steps, lab, st) for lab in steps.terms
                                }

                            # Firing strength of each F1-F12 rule: min over
                            # the terms in its antecedent (AND), including
                            # the NOT in F2 (1 - membership of "poor").
                            poor = m["surface"]["poor"]
                            none_steps = m["steps"]["none"] if has_steps else 1.0
                            firing = [
                                # F1
                                min(m["slope"]["flat"], m["surface"]["good"],
                                    m["width"]["adequate"], m["exposure"]["low"],
                                    none_steps),
                                # F2: moderate AND adequate AND surface NOT poor
                                min(m["slope"]["moderate"], m["width"]["adequate"],
                                    1.0 - poor),
                                # F3
                                m["slope"]["steep"],
                                # F4
                                min(m["slope"]["steep"], poor),
                                # F5
                                m["width"]["narrow"],
                                # F6
                                poor,
                                # F7
                                min(m["exposure"]["high"], m["surface"]["fair"]),
                                # F8
                                min(m["exposure"]["high"], m["slope"]["steep"]),
                                # F9 (crutch/elderly only)
                                m["steps"]["few"] if has_steps else 0.0,
                                # F10 (crutch/elderly only)
                                m["steps"]["many"] if has_steps else 0.0,
                                # F11
                                min(m["slope"]["flat"], m["surface"]["fair"],
                                    m["width"]["adequate"], none_steps),
                                # F12
                                min(m["exposure"]["high"], m["surface"]["good"],
                                    m["slope"]["flat"], m["width"]["adequate"],
                                    none_steps),
                            ]
                            best = max(firing)
                            assert best > 0.0, (
                                f"{profile.profile_id}: no rule fires at "
                                f"slope={s} width={w} surface={sf} "
                                f"exposure={ex} steps={st}"
                            )
                            checked += 1

    # Breakpoints + midpoints across 5 inputs for 4 profiles: a few
    # thousand points, each a handful of numpy interps — fast.
    assert checked > 5_000

def test_factor_is_deterministic():
    edge = _edge(slope_deg=5.0, width_m=1.1, surface="tiles")
    assert difficulty_factor(edge, "stroller") == difficulty_factor(edge, "stroller")


def test_all_profiles_have_control_systems():
    edge = _edge(slope_deg=4.0, width_m=1.0, surface="rough_paved")
    for profile in VALID_PROFILES:
        for weather in ("clear", "raining"):
            assert MIN_FACTOR <= difficulty_factor(edge, profile, weather) <= MAX_FACTOR


# ---------------------------------------------------------------------------
# Issue #9: missing stair counts and control-system caching
# ---------------------------------------------------------------------------

def test_stairs_with_missing_count_use_default_step_count():
    known = _edge(stairs="yes", stair_count=int(DEFAULT_STEP_COUNT))
    missing = _edge(stairs="yes", stair_count=None)
    no_steps = _edge(stairs="no", stair_count=0)
    factor = difficulty_factor(missing, "crutch")
    assert factor == difficulty_factor(known, "crutch")
    assert factor > difficulty_factor(no_steps, "crutch")


@pytest.mark.parametrize("stairs", ["no", "unknown"])
def test_missing_count_without_confirmed_stairs_stays_zero(stairs):
    missing = _edge(stairs=stairs, stair_count=None)
    zero = _edge(stairs=stairs, stair_count=0)
    assert difficulty_factor(missing, "crutch") == difficulty_factor(zero, "crutch")


def test_control_system_is_shared_between_weathers():
    import app.cognitive.fuzzy_engine as fe

    edge = _edge(covered="no")
    clear = difficulty_factor(edge, "pedestrian", "clear")
    raining = difficulty_factor(edge, "pedestrian", "raining")
    assert list(fe._CONTROL_SYSTEMS) == ["pedestrian"]
    # The factor table still separates the two weather states.
    assert raining > clear
    assert {key[1] for key in fe._FACTOR_TABLE} == {"clear", "raining"}
