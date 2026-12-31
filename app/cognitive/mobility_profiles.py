"""Per-profile hard limits and fuzzy parameters (Issue #4, Design report).

Pure data module: Table 3.2 hard-rule limits enforced by ``rule_engine``
and Table 3.3 fuzzy parameters consumed by the Mamdani engine.

Table 3.2 (hard rules):
- R1 wheelchair: steps > 0 removes the edge.
- R2 wheelchair: uncut kerb removes the edge.
- R3 stroller: steps > 0 removes the edge.
- R4 stroller: uncut kerb removes the edge.
- R5 all: blocked walkway removes the edge.
- R6 all: broken lift or request time outside lift hours.
- R7 wheelchair: narrowest width below 0.815 m (ADA 2010 403.5.1).
- Crutch/elderly has no hard stairs rule.

Missing/unknown stairs values: per the API contract ("edges remain usable
unless excluded by hard rules R1-R7, and emit explicit warnings"), an
unknown ``stairs`` value never removes an edge; it surfaces as a warning.

All numeric thresholds are initial assumptions to be calibrated with
survey data; see docs/rule_base.md and docs/fuzzy_design.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

#: ADA 2010 section 403.5.1 minimum clear width for wheelchair (rule R7).
WHEELCHAIR_MIN_WIDTH_M = 0.815


@dataclass(frozen=True)
class MobilityProfile:
    """Hard limits (Table 3.2) and fuzzy parameters (Table 3.3) per profile.

    Attributes:
        profile_id: "wheelchair" | "crutch" | "stroller" | "pedestrian".
        exclude_steps: True for wheelchair (R1) and stroller (R3).
        exclude_uncut_kerb: True for wheelchair (R2) and stroller (R4).
        min_width_m: Hard minimum clear width; R7 uses 0.815 m for
            wheelchair. None means no hard width limit.
        max_slope_deg: Hard maximum slope; R8 uses 8 deg for wheelchair.
            None means no hard slope limit.
        allow_disputed: Disputed edges blocked for wheelchair, allowed
            with a warning for others.
        has_steps_input: True for crutch/elderly — the only profile whose
            fuzzy system has the steps (none/few/many) antecedent.
        fuzzy_params: Table 3.3 parameters (see FuzzyParams).
    """

    profile_id: str
    exclude_steps: bool
    exclude_uncut_kerb: bool
    min_width_m: float | None
    max_slope_deg: float | None
    allow_disputed: bool
    has_steps_input: bool
    fuzzy_params: Any = None


@dataclass(frozen=True)
class FuzzyParams:
    """Table 3.3 fuzzy parameters per profile.

    Attributes:
        slope_a: Slope (deg) where slope difficulty starts (not flat).
        slope_b: Slope (deg) where slope is very difficult.
        width_w: Narrow-width limit (m); widths below w are narrow.
        default_slope_deg: Cautious slope assumed when slope_deg is None.
    """

    slope_a: float
    slope_b: float
    width_w: float
    default_slope_deg: float


# Table 3.3: wheelchair a=3 b=5 w=0.9; crutch/elderly a=4 b=8 w=0.8;
# stroller a=5 b=8 w=0.7; pedestrian a=8 b=15 w=0.5.
WHEELCHAIR = MobilityProfile(
    profile_id="wheelchair",
    exclude_steps=True,
    exclude_uncut_kerb=True,
    min_width_m=WHEELCHAIR_MIN_WIDTH_M,
    max_slope_deg=8.0,
    allow_disputed=False,
    has_steps_input=False,
    fuzzy_params=FuzzyParams(slope_a=3.0, slope_b=5.0, width_w=0.9, default_slope_deg=4.0),
)

CRUTCH = MobilityProfile(
    profile_id="crutch",
    max_slope_deg=None,
    exclude_steps=False,
    exclude_uncut_kerb=False,
    min_width_m=None,
    allow_disputed=True,
    has_steps_input=True,
    fuzzy_params=FuzzyParams(slope_a=4.0, slope_b=8.0, width_w=0.8, default_slope_deg=5.0),
)

STROLLER = MobilityProfile(
    profile_id="stroller",
    max_slope_deg=None,
    exclude_steps=True,
    exclude_uncut_kerb=True,
    min_width_m=None,
    allow_disputed=True,
    has_steps_input=False,
    fuzzy_params=FuzzyParams(slope_a=5.0, slope_b=8.0, width_w=0.7, default_slope_deg=5.0),
)

PEDESTRIAN = MobilityProfile(
    profile_id="pedestrian",
    max_slope_deg=None,
    exclude_steps=False,
    exclude_uncut_kerb=False,
    min_width_m=None,
    allow_disputed=True,
    has_steps_input=False,
    fuzzy_params=FuzzyParams(slope_a=8.0, slope_b=15.0, width_w=0.5, default_slope_deg=6.0),
)

MOBILITY_PROFILES: dict[str, MobilityProfile] = {
    p.profile_id: p for p in (WHEELCHAIR, CRUTCH, STROLLER, PEDESTRIAN)
}

#: Profile names in API order.
VALID_PROFILES: tuple[str, ...] = ("wheelchair", "crutch", "stroller", "pedestrian")


def get_profile(profile: str) -> MobilityProfile:
    """Return the profile definition for ``profile``.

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
