"""How far a cable clip's arm bends as a cable snaps past it, and what that costs it.

A clip's ring stands on a narrow neck, so each arm is a curved beam from the neck round to the lip
at the opening. :func:`mounts.flexure_for` is the end-loaded straight cantilever every other flexure
here is; used on an arc it takes the arm's height for its length, and refuses clips a real ring can
make. So the strain here is the arc's: with the cable pushing the lip sideways, the bending moment
at a section is the force times the lip's height above that section, and Castigliano's theorem gives
the lip's travel from the same moment. With ``J`` the integral of that height squared along the arm
and ``h`` the height at the root,

    strain = deflection * h * thickness / (2 * J)

which is the cantilever's ``3 t d / (2 L^2)`` when the arm is straight. Winkler's correction then
raises it for the inner fibre of a curved section. The neck is taken as rigid and the cable as hard,
both of which overstate the strain, and the plastic as linear, which is a model and not a claim: a
printed clip's trial is what says whether the arm survives.

Frame: the bore's. X across the opening, Y out from the wall, the bore's centre at the origin.
"""

from __future__ import annotations

import math

from zcad_core.features.mounts import Flexure, flexure_strain_limit

# The snap a clip is given when its file names none: the most it may have, as a share of the cable
# and outright, and the least worth printing. Design values for a trial to replace.
MAXIMUM_ENGAGEMENT_SHARE = 0.15
MAXIMUM_ENGAGEMENT_MM = 0.8
MINIMUM_ENGAGEMENT_MM = 0.25
ENGAGEMENT_STEP_MM = 0.05


def opening_for(diameter_mm: float, engagement_mm: float) -> float:
    """The opening's width: the cable, less the engagement at each lip."""

    return diameter_mm - 2 * engagement_mm


def lip_height(bore_radius_mm: float, opening_mm: float) -> float:
    """The lip's inner corner above the bore's centre, where the opening meets the bore."""

    return math.sqrt(bore_radius_mm**2 - (opening_mm / 2) ** 2)


def lead_in_width(bore_radius_mm: float, arm_mm: float, opening_mm: float) -> float:
    """The mouth's width: a 45-degree lead-in from each lip, out to the ring's outer circle."""

    half = opening_mm / 2
    height = lip_height(bore_radius_mm, opening_mm)
    outer = bore_radius_mm + arm_mm
    middle = (half + height) / 2
    reach = -middle + math.sqrt(
        middle**2 - (half**2 + height**2 - outer**2) / 2
    )

    return 2 * (half + reach)


def curvature_factor(bore_radius_mm: float, arm_mm: float) -> float:
    """Winkler's factor for a rectangular section: the inner fibre's stress over a straight
    beam's under the same moment."""

    inner, outer = bore_radius_mm, bore_radius_mm + arm_mm
    neutral = arm_mm / math.log(outer / inner)
    offset = (inner + outer) / 2 - neutral

    return (neutral - inner) * arm_mm / (6 * offset * inner)


def arm_flexure(
    bore_radius_mm: float,
    arm_mm: float,
    opening_mm: float,
    neck_width_mm: float,
    engagement_mm: float,
) -> Flexure:
    """An arm from the neck's edge round to the lip, swung ``engagement_mm`` at the lip."""

    radius = bore_radius_mm + arm_mm / 2
    height = lip_height(bore_radius_mm, opening_mm)
    root = math.asin(neck_width_mm / 2 / radius)
    tip = math.pi - math.asin(opening_mm / 2 / bore_radius_mm)

    if tip <= root:
        raise ValueError("The opening leaves no arm above the neck")

    def integral(angle: float) -> float:
        """The antiderivative of (height + radius cos angle)^2, the lip's height above the
        section at ``angle``, measured from the ring's bottom."""

        return (
            height**2 * angle
            + 2 * height * radius * math.sin(angle)
            + radius**2 * (angle / 2 + math.sin(2 * angle) / 4)
        )

    moment_arm = radius * (integral(tip) - integral(root))
    root_height = height + radius * math.cos(root)
    strain = engagement_mm * root_height * arm_mm / (2 * moment_arm)

    return Flexure(
        thickness_mm=arm_mm,
        length_mm=radius * (tip - root),
        deflection_mm=engagement_mm,
        strain=strain * curvature_factor(bore_radius_mm, arm_mm),
        strain_limit=flexure_strain_limit(),
    )


def largest_engagement(
    diameter_mm: float, bore_radius_mm: float, arm_mm: float, neck_width_mm: float
) -> float | None:
    """The largest snap the arm takes within the strain limit, to the nearest step down from the
    most a clip may have; ``None`` if even the least worth printing is over it."""

    most = min(MAXIMUM_ENGAGEMENT_MM, MAXIMUM_ENGAGEMENT_SHARE * diameter_mm)
    steps = math.floor((most - MINIMUM_ENGAGEMENT_MM) / ENGAGEMENT_STEP_MM + 1e-9)

    for step in range(steps, -1, -1):
        engagement = MINIMUM_ENGAGEMENT_MM + step * ENGAGEMENT_STEP_MM
        flexure = arm_flexure(
            bore_radius_mm,
            arm_mm,
            opening_for(diameter_mm, engagement),
            neck_width_mm,
            engagement,
        )

        if flexure.strain <= flexure.strain_limit:
            return round(engagement, 3)

    return None
