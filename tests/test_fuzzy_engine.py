"""Tests for the Mamdani fuzzy difficulty engine (Issue #4)."""

from __future__ import annotations

import pytest

from app.cognitive.fuzzy_engine import (
    MAX_FACTOR,
    MIN_FACTOR,
    difficulty_factor,
    reset_cache,
)
from app.cognitive.membership_functions import surface_roughness
from app.cognitive.mobility_profiles import VALID_PROFILES


def _edge(**overrides) -> dict:
    base = {
        "edge_id": "E_TEST",
        "slope_deg": 2.0,
        "width_m": 2.0,
    }
    base.update(overrides)
    return base


@pytest.fixture(autouse=True)
def _fresh_cache():
    reset_cache()
    yield
    reset_cache()


# ---------------------------------------------------------------------------
# Range and monotonicity sanity
# ---------------------------------------------------------------------------

def test_factor_always_within_bounds():
    for slope in (0.0, 3.0, 5.0, 8.0, 12.0, 20.0, 29.9):
        for width in (0.3, 0.5, 0.9, 1.2, 1.8, 3.0):
            for surface in ("smooth_paved", "tiles", "rough_paved", "gravel"):
                for profile in VALID_PROFILES:
                    edge = _edge(slope_deg=slope, width_m=width, surface=surface)
                    f = difficulty_factor(edge, profile)
                    assert MIN_FACTOR <= f <= MAX_FACTOR, (
                        f"{profile} slope={slope} width={width} surface={surface}: {f}"
                    )


def test_steeper_slope_never_lowers_difficulty():
    for profile in VALID_PROFILES:
        factors = [
            difficulty_factor(_edge(slope_deg=s, width_m=1.5, surface="smooth_paved"), profile)
            for s in (0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 12.0, 15.0, 20.0)
        ]
        for prev, cur in zip(factors, factors[1:]):
            assert cur >= prev - 1e-9, (
                f"{profile}: difficulty dropped from {prev} to {cur} as slope increased"
            )


def test_wheelchair_difficulty_at_least_pedestrian_on_same_edge():
    for slope in (0.0, 3.0, 5.0, 8.0, 9.5):
        for width in (0.5, 0.9, 1.0, 1.5, 2.5):
            for surface in ("smooth_paved", "rough_paved", "gravel"):
                edge = _edge(slope_deg=slope, width_m=width, surface=surface)
                wc = difficulty_factor(edge, "wheelchair")
                ped = difficulty_factor(edge, "pedestrian")
                assert wc >= ped - 1e-9, (
                    f"slope={slope} width={width} surface={surface}: "
                    f"wheelchair {wc} < pedestrian {ped}"
                )


def test_wheelchair_steep_starts_lower_than_pedestrian():
    # 6 deg is "steep" for wheelchair (steep starts at 5) but flat-ish for
    # pedestrian (steep starts at 10) — wheelchair difficulty must be higher.
    edge = _edge(slope_deg=6.0, width_m=1.8, surface="smooth_paved")
    assert difficulty_factor(edge, "wheelchair") > difficulty_factor(edge, "pedestrian")


def test_narrower_width_never_lowers_difficulty():
    for profile in VALID_PROFILES:
        factors = [
            difficulty_factor(_edge(slope_deg=3.0, width_m=w, surface="smooth_paved"), profile)
            for w in (0.3, 0.6, 0.9, 1.2, 1.6, 2.0, 3.0)
        ]
        for prev, cur in zip(factors, factors[1:]):
            assert cur <= prev + 1e-9, (
                f"{profile}: difficulty rose as width increased ({prev} -> {cur})"
            )


def test_rougher_surface_never_lowers_difficulty():
    for profile in VALID_PROFILES:
        factors = [
            difficulty_factor(_edge(slope_deg=3.0, width_m=1.5, surface=s), profile)
            for s in ("smooth_paved", "tiles", "rough_paved", "gravel")
        ]
        for prev, cur in zip(factors, factors[1:]):
            assert cur >= prev - 1e-9


# ---------------------------------------------------------------------------
# Rain handling (crisp post-inference rule)
# ---------------------------------------------------------------------------

def test_rain_raises_difficulty_only_on_uncovered_edges():
    edge_uncovered = _edge(slope_deg=3.0, width_m=1.5, surface="smooth_paved", covered="no")
    edge_covered = _edge(slope_deg=3.0, width_m=1.5, surface="smooth_paved", covered="yes")
    edge_partial = _edge(slope_deg=3.0, width_m=1.5, surface="smooth_paved", covered="partial")

    for profile in VALID_PROFILES:
        clear_u = difficulty_factor(edge_uncovered, profile, "clear")
        rain_u = difficulty_factor(edge_uncovered, profile, "raining")
        assert rain_u > clear_u, f"{profile}: rain did not raise uncovered difficulty"

        clear_c = difficulty_factor(edge_covered, profile, "clear")
        rain_c = difficulty_factor(edge_covered, profile, "raining")
        assert rain_c == clear_c, f"{profile}: rain raised difficulty on a covered edge"

        rain_p = difficulty_factor(edge_partial, profile, "raining")
        clear_p = difficulty_factor(edge_partial, profile, "clear")
        assert rain_p > clear_p, (
            f"{profile}: partial cover should still carry a (small) rain penalty"
        )


def test_partial_cover_penalty_smaller_than_no_cover():
    edge = _edge(slope_deg=3.0, width_m=1.5, surface="smooth_paved")
    for profile in VALID_PROFILES:
        no_cover = difficulty_factor(_edge(**{**edge, "covered": "no"}), profile, "raining")
        partial = difficulty_factor(_edge(**{**edge, "covered": "partial"}), profile, "raining")
        assert partial < no_cover


def test_rain_penalty_is_profile_specific():
    # Wheelchair (1.30) is penalised more than pedestrian (1.15) in rain.
    edge = _edge(slope_deg=3.0, width_m=1.5, surface="smooth_paved", covered="no")
    wc = difficulty_factor(edge, "wheelchair", "raining")
    ped = difficulty_factor(edge, "pedestrian", "raining")
    assert wc > ped


def test_clamp_after_rain_penalty():
    # Base factor 3.0 with 1.30x penalty must clamp back to 3.0, not 3.9.
    steep_rough = _edge(slope_deg=29.9, width_m=0.35, surface="gravel", covered="no")
    for profile in VALID_PROFILES:
        f = difficulty_factor(steep_rough, profile, "raining")
        assert f <= MAX_FACTOR


# ---------------------------------------------------------------------------
# Missing-data cautious defaults
# ---------------------------------------------------------------------------

def test_missing_slope_uses_cautious_default():
    # Missing slope uses default_slope_deg (4-6 deg per profile, i.e. mild
    # but not assumed flat); result must stay in range and differ from the
    # explicitly flat edge for wheelchair.
    no_slope = _edge(slope_deg=None, width_m=1.5, surface="smooth_paved")
    flat = _edge(slope_deg=0.0, width_m=1.5, surface="smooth_paved")
    for profile in VALID_PROFILES:
        f_missing = difficulty_factor(no_slope, profile)
        f_flat = difficulty_factor(flat, profile)
        assert MIN_FACTOR <= f_missing <= MAX_FACTOR
    assert difficulty_factor(no_slope, "wheelchair") >= difficulty_factor(flat, "wheelchair")


def test_missing_width_uses_cautious_default():
    no_width = _edge(slope_deg=3.0, width_m=None, surface="smooth_paved")
    for profile in VALID_PROFILES:
        f = difficulty_factor(no_width, profile)
        assert MIN_FACTOR <= f <= MAX_FACTOR


def test_missing_surface_uses_midpoint_roughness():
    assert surface_roughness({"surface": "unknown"}) == 0.5
    assert surface_roughness({}) == 0.5


# ---------------------------------------------------------------------------
# Surface roughness mapping
# ---------------------------------------------------------------------------

def test_surface_roughness_mapping():
    assert surface_roughness({"surface": "smooth_paved"}) == 0.1
    assert surface_roughness({"surface": "tiles"}) == 0.3
    assert surface_roughness({"surface": "rough_paved"}) == 0.6
    assert surface_roughness({"surface": "gravel"}) == 0.9
    assert surface_roughness({"surface": "unknown"}) == 0.5


def test_surface_score_fallback():
    assert surface_roughness({"surface": None, "surface_score": 7.0}) == pytest.approx(0.7)


# ---------------------------------------------------------------------------
# Determinism / caching
# ---------------------------------------------------------------------------

def test_factor_is_deterministic_and_cached():
    edge = _edge(slope_deg=5.0, width_m=1.1, surface="tiles")
    first = difficulty_factor(edge, "stroller")
    second = difficulty_factor(edge, "stroller")
    assert first == second


def test_all_profiles_have_control_systems():
    edge = _edge(slope_deg=4.0, width_m=1.0, surface="rough_paved")
    for profile in VALID_PROFILES:
        assert MIN_FACTOR <= difficulty_factor(edge, profile) <= MAX_FACTOR
