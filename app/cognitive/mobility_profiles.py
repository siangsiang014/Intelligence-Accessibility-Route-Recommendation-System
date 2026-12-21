"""Per-profile hard limits and fuzzy parameters for the four mobility
profiles (Issue #4).

Pure data module: it holds the numeric thresholds that ``rule_engine``
enforces and the membership-function breakpoints that the Mamdani fuzzy
engine (``membership_functions`` / ``fuzzy_rules`` / ``fuzzy_engine``)
consumes.

All thresholds are initial assumptions to be calibrated with survey data;
see docs/rule_base.md and docs/fuzzy_design.md for the justification of
each value.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class FuzzyParams:
    """Per-profile membership-function breakpoints and fuzzy constants.

    All values are initial assumptions to be calibrated with survey data
    (see docs/fuzzy_design.md). Each MF is given as parameter tuples:
    trimf ``(a, b, c)`` or trapmf ``(a, b, c, d)`` on the shared universes
    (slope 0-30 deg, width 0.3-3.0 m, roughness 0-1, difficulty 1-3).

    Attributes:
        slope: "flat" / "moderate" / "steep" breakpoints in degrees. The
            "steep" trapezoid starts lower for wheelchair and stroller than
            for pedestrian, so the same slope is judged steeper.
        width: "narrow" / "adequate" / "wide" breakpoints in metres.
        surface: "smooth" / "rough" breakpoints on the 0-1 roughness score.
        difficulty: "easy" / "moderate" / "hard" breakpoints for the output
            (factors used as A* edge-cost multipliers, clamped to [1.0, 3.0]).
        rain_penalty_no_cover: Post-inference multiplier for raining weather
            on an uncovered edge.
        rain_penalty_partial_cover: Reduced multiplier for "partial" or
            "unknown" cover.
        default_slope_deg: Cautious slope assumed when slope_deg is None.
        default_roughness: Cautious roughness assumed when the surface is
            unknown.
    """

    slope: dict[str, tuple[float, ...]]
    width: dict[str, tuple[float, ...]]
    surface: dict[str, tuple[float, ...]]
    difficulty: dict[str, tuple[float, ...]]
    rain_penalty_no_cover: float
    rain_penalty_partial_cover: float
    default_slope_deg: float
    default_roughness: float


@dataclass(frozen=True)
class MobilityProfile:
    """Hard accessibility limits applied by the rule engine for one profile.

    Attributes:
        profile_id: Profile name as used in the API
            ("wheelchair" | "crutch" | "stroller" | "pedestrian").
        allow_stairs: Whether edges with confirmed stairs may be used.
        allow_unknown_stairs: Whether edges whose ``stairs`` attribute is
            "unknown" may be used. When False, unknown-stairs edges are
            excluded; when True they stay usable but carry a warning.
        max_slope_deg: Hard maximum slope in degrees; steeper edges are
            excluded. ``None`` means no hard slope limit (fuzzy scoring only).
        min_width_m: Hard minimum clear width in metres; narrower edges are
            excluded. ``None`` means no hard width limit.
        excludes_uncut_kerb: Whether an uncut kerb blocks the profile
            (design rules R2/R4).
        allow_disputed: Whether edges with ``verification_status`` "disputed"
            may be used. When False they are excluded; when True they stay
            usable but carry a warning.
        fuzzy_params: Per-profile fuzzy membership breakpoints and constants
            used by the Mamdani engine (see FuzzyParams).
    """

    profile_id: str
    allow_stairs: bool
    allow_unknown_stairs: bool
    max_slope_deg: float | None
    min_width_m: float | None
    excludes_uncut_kerb: bool
    allow_disputed: bool
    fuzzy_params: FuzzyParams = field(
        default_factory=lambda: FuzzyParams(
            slope={}, width={}, surface={}, difficulty={},
            rain_penalty_no_cover=1.0, rain_penalty_partial_cover=1.0,
            default_slope_deg=0.0, default_roughness=0.5,
        )
    )


# ---------------------------------------------------------------------------
# Fuzzy parameters (initial assumptions, to be calibrated with survey data)
# ---------------------------------------------------------------------------
# Shared universes: slope 0-30 deg, width 0.3-3.0 m, roughness 0-1,
# difficulty 1-3. The "steep" trapezoid starts lower for wheelchair (5 deg)
# and stroller (6 deg) than for crutch (8 deg) and pedestrian (10 deg).

_WC_FUZZY = FuzzyParams(
    slope={
        "flat": (0.0, 0.0, 3.0),
        "moderate": (2.0, 5.0, 8.0),
        "steep": (5.0, 8.0, 30.0, 30.0),
    },
    width={
        "narrow": (0.3, 0.3, 0.9, 1.1),
        "adequate": (0.9, 1.1, 1.5),
        "wide": (1.4, 1.8, 3.0, 3.0),
    },
    surface={
        "smooth": (0.0, 0.0, 0.4),
        "rough": (0.3, 0.55, 1.0, 1.0),
    },
    difficulty={
        "easy": (1.0, 1.0, 1.6),
        "moderate": (1.5, 2.0, 2.5),
        "hard": (2.3, 2.7, 3.0, 3.0),
    },
    rain_penalty_no_cover=1.30,
    rain_penalty_partial_cover=1.10,
    default_slope_deg=4.0,
    default_roughness=0.5,
)

_CRUTCH_FUZZY = FuzzyParams(
    slope={
        "flat": (0.0, 0.0, 4.0),
        "moderate": (3.0, 6.0, 10.0),
        "steep": (8.0, 12.0, 30.0, 30.0),
    },
    width={
        "narrow": (0.3, 0.3, 0.8, 1.0),
        "adequate": (0.8, 1.0, 1.4),
        "wide": (1.3, 1.7, 3.0, 3.0),
    },
    surface={
        "smooth": (0.0, 0.0, 0.4),
        "rough": (0.3, 0.55, 1.0, 1.0),
    },
    difficulty={
        "easy": (1.0, 1.0, 1.6),
        "moderate": (1.5, 2.0, 2.5),
        "hard": (2.3, 2.7, 3.0, 3.0),
    },
    rain_penalty_no_cover=1.25,
    rain_penalty_partial_cover=1.10,
    default_slope_deg=5.0,
    default_roughness=0.5,
)

_STROLLER_FUZZY = FuzzyParams(
    slope={
        "flat": (0.0, 0.0, 4.0),
        "moderate": (3.0, 6.0, 10.0),
        "steep": (6.0, 9.0, 30.0, 30.0),
    },
    width={
        "narrow": (0.3, 0.3, 0.7, 0.9),
        "adequate": (0.7, 0.9, 1.3),
        "wide": (1.2, 1.6, 3.0, 3.0),
    },
    surface={
        "smooth": (0.0, 0.0, 0.4),
        "rough": (0.3, 0.55, 1.0, 1.0),
    },
    difficulty={
        "easy": (1.0, 1.0, 1.6),
        "moderate": (1.5, 2.0, 2.5),
        "hard": (2.3, 2.7, 3.0, 3.0),
    },
    rain_penalty_no_cover=1.25,
    rain_penalty_partial_cover=1.10,
    default_slope_deg=5.0,
    default_roughness=0.5,
)

_PEDESTRIAN_FUZZY = FuzzyParams(
    slope={
        "flat": (0.0, 0.0, 5.0),
        "moderate": (4.0, 8.0, 12.0),
        "steep": (10.0, 14.0, 30.0, 30.0),
    },
    width={
        "narrow": (0.3, 0.3, 0.5, 0.7),
        "adequate": (0.5, 0.7, 1.1),
        "wide": (1.0, 1.5, 3.0, 3.0),
    },
    surface={
        "smooth": (0.0, 0.0, 0.4),
        "rough": (0.3, 0.55, 1.0, 1.0),
    },
    difficulty={
        "easy": (1.0, 1.0, 1.6),
        "moderate": (1.5, 2.0, 2.5),
        "hard": (2.3, 2.7, 3.0, 3.0),
    },
    rain_penalty_no_cover=1.15,
    rain_penalty_partial_cover=1.05,
    default_slope_deg=6.0,
    default_roughness=0.5,
)


# Wheelchair (design rules R1, R2, R7; Issue #4 contract): no stairs, no
# unverified-stairs edges, max slope 10 deg, min clear width 0.9 m, and data
# marked "disputed" is never trusted.
WHEELCHAIR = MobilityProfile(
    profile_id="wheelchair",
    allow_stairs=False,
    allow_unknown_stairs=False,
    max_slope_deg=10.0,
    min_width_m=0.9,
    excludes_uncut_kerb=True,
    allow_disputed=False,
    fuzzy_params=_WC_FUZZY,
)

# Crutch: stairs allowed (penalised by fuzzy difficulty), tolerates steeper
# slopes and narrower paths than a wheelchair.
CRUTCH = MobilityProfile(
    profile_id="crutch",
    allow_stairs=True,
    allow_unknown_stairs=True,
    max_slope_deg=20.0,
    min_width_m=0.8,
    excludes_uncut_kerb=False,
    allow_disputed=True,
    fuzzy_params=_CRUTCH_FUZZY,
)

# Stroller (design rules R3, R4): no stairs, but "unknown" stairs stay usable
# with a warning because a stroller can usually be carried a few steps.
STROLLER = MobilityProfile(
    profile_id="stroller",
    allow_stairs=False,
    allow_unknown_stairs=True,
    max_slope_deg=15.0,
    min_width_m=0.7,
    excludes_uncut_kerb=True,
    allow_disputed=True,
    fuzzy_params=_STROLLER_FUZZY,
)

# Pedestrian baseline: only blocked/broken/closed edges are excluded; slope
# and width are scored softly by the fuzzy engine instead.
PEDESTRIAN = MobilityProfile(
    profile_id="pedestrian",
    allow_stairs=True,
    allow_unknown_stairs=True,
    max_slope_deg=30.0,
    min_width_m=0.5,
    excludes_uncut_kerb=False,
    allow_disputed=True,
    fuzzy_params=_PEDESTRIAN_FUZZY,
)

MOBILITY_PROFILES: dict[str, MobilityProfile] = {
    p.profile_id: p for p in (WHEELCHAIR, CRUTCH, STROLLER, PEDESTRIAN)
}

#: Profile names in API order.
VALID_PROFILES: tuple[str, ...] = ("wheelchair", "crutch", "stroller", "pedestrian")


def get_profile(profile: str) -> MobilityProfile:
    """Return the hard limits for ``profile``.

    Raises:
        ValueError: If ``profile`` is not one of VALID_PROFILES.
    """
    try:
        return MOBILITY_PROFILES[profile]
    except KeyError as exc:
        raise ValueError(
            f"Unknown mobility profile {profile!r}; "
            f"expected one of {', '.join(VALID_PROFILES)}."
        ) from exc
