"""Per-profile hard limits for the four mobility profiles (Issue #4, part 1).

Pure data module: it holds the numeric thresholds that ``rule_engine`` enforces
and reserves a ``fuzzy_params`` slot for the per-profile fuzzy parameters that
the membership-function part of the cognitive engine will fill in later.

All thresholds are initial assumptions to be calibrated with survey data;
see docs/rule_base.md for the justification of each value.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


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
        fuzzy_params: Reserved placeholder for per-profile fuzzy parameters
            (slope/width membership breakpoints, rain penalties); empty here.
    """

    profile_id: str
    allow_stairs: bool
    allow_unknown_stairs: bool
    max_slope_deg: float | None
    min_width_m: float | None
    excludes_uncut_kerb: bool
    allow_disputed: bool
    fuzzy_params: dict[str, Any] = field(default_factory=dict)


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
)

# Crutch: stairs allowed (penalised later by fuzzy difficulty), tolerates
# steeper slopes and narrower paths than a wheelchair.
CRUTCH = MobilityProfile(
    profile_id="crutch",
    allow_stairs=True,
    allow_unknown_stairs=True,
    max_slope_deg=20.0,
    min_width_m=0.8,
    excludes_uncut_kerb=False,
    allow_disputed=True,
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
