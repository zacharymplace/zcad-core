"""A cable clip: a row of open rings on a back plate, each of which a cable snaps into.

Each ring stands on a narrow neck, so its two arms are free from the neck round to the lips at the
opening, and a cable pushed in from the room spreads them. The opening is narrower than the cable
by the engagement at each lip, and a 45-degree lead-in is cut from each lip out to the ring's outer
circle, so the cable finds its way in. :mod:`cable_clip_arm` says what that spreading costs the arm.

The clip prints on its end: its whole outline is one extrusion along the cables, so the arms bend
along the layers, not across them, and nothing overhangs but the screw holes, which are teardrops.

The engine says nothing about how hard a cable is held, whether a clip relieves a strain on what the
cable plugs into, or what its screws or pad bear; a trial records what happened.

Frame: as :mod:`cable_clip_file`.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cadquery as cq

from zcad_core.features.cable_clip_arm import (
    arm_flexure,
    largest_engagement,
    lead_in_width,
    lip_height,
    opening_for,
)
from zcad_core.features.cable_clip_file import CableClipSpec, CableSpec
from zcad_core.features.cable_clip_trial import cable_clip_checks
from zcad_core.features.guide_bores import printer_numbers
from zcad_core.features.holder_mounts import COUNTERSINK_FLOOR_MM
from zcad_core.features.holder_shapes import box, teardrop, xz_prism
from zcad_core.features.mounts import (
    Flexure,
    flexure_payload,
    strain_limit_source,
)

CABLE_CLIP_RECORD = "cable-clip.json"
CABLE_CLIP_RECORD_SCHEMA_VERSION = "1.0.0"
RECORD_KIND = "cable_clip_build"
# The neck is this many arms wide, wide enough to stand on and narrow enough to free the arms.
NECK_WIDTH_ARMS = 1.5
# Design values for a trial to replace: air between two spread rings, the plate's margin round a
# screw head and beyond the end ring, and how far a mouth must pass the cable to find it.
RING_GAP_MM = 0.8
EDGE_MARGIN_MM = 1.5
LEAD_IN_MARGIN_MM = 0.3
MINIMUM_CLEARANCE_MM = 0.05
SWEEP_STEPS = 12
OVERLAP_MM3 = 1e-3
NOT_CLAIMED = (
    "Not claimed: how hard a cable is held, any strain relief for what it plugs into, or what the "
    "screws or pad bear. The arm's strain is a beam model, not a measurement; the engine's limit "
    "is provisional until a coupon measures it. A clip is unverified until a printed trial with "
    "the real cable says it snaps in, stays and comes out."
)


@dataclass(frozen=True)
class Ring:
    """One cable's ring: where it stands, its fit, and what the snap costs its arm."""

    cable: CableSpec
    centre_x_mm: float
    centre_y_mm: float
    bore_radius_mm: float
    opening_mm: float
    engagement_mm: float
    mouth_mm: float
    half_span_mm: float
    flexure: Flexure

    def to_dict(self) -> dict[str, Any]:
        return {
            "cable": self.cable.name,
            "readings_mm": list(self.cable.readings_mm),
            "source": self.cable.source,
            "diameter_mm": round(self.cable.diameter_mm, 3),
            "centre_x_mm": round(self.centre_x_mm, 3),
            "centre_y_mm": round(self.centre_y_mm, 3),
            "bore_diameter_mm": round(2 * self.bore_radius_mm, 3),
            "opening_mm": round(self.opening_mm, 3),
            "engagement_mm": round(self.engagement_mm, 3),
            "mouth_mm": round(self.mouth_mm, 3),
            "arm": flexure_payload(self.flexure),
        }


@dataclass(frozen=True)
class Ear:
    """A countersunk screw hole in the plate beside the rings."""

    x_mm: float
    z_mm: float
    hole_diameter_mm: float

    def to_dict(self) -> dict[str, float]:
        return {
            "x_mm": round(self.x_mm, 3),
            "z_mm": round(self.z_mm, 3),
            "hole_diameter_mm": round(self.hole_diameter_mm, 3),
        }


@dataclass(frozen=True)
class CableClip:
    """A built clip, with the checks made on its solid."""

    spec: CableClipSpec
    body: cq.Workplane
    rings: tuple[Ring, ...]
    ears: tuple[Ear, ...]
    clearance_mm: float
    clearance_from: str
    neck_width_mm: float
    checks: dict[str, bool]
    profile_id: str
    tolerance_status: str

    @property
    def passed(self) -> bool:
        return all(self.checks.values())

    @property
    def size_mm(self) -> tuple[float, float, float]:
        bounds = self.body.val().BoundingBox()

        return bounds.xlen, bounds.ylen, bounds.zlen


def clip_clearance(
    spec: CableClipSpec, profile: Mapping[str, Any], side_shortfall_mm: float | None
) -> tuple[float, str]:
    """The fit per side and where it came from: the file's, else the printer's sliding clearance
    with a measured side-gap shortfall added."""

    if spec.clearance_mm is not None:
        return spec.clearance_mm, f"clip file: {spec.clearance_source}"

    fits, _, _ = printer_numbers(profile)
    sliding = fits["sliding_clearance_per_side"]

    if side_shortfall_mm is None:
        return sliding, "printer profile sliding clearance"

    return (
        max(MINIMUM_CLEARANCE_MM, sliding + side_shortfall_mm),
        (
            "printer profile sliding clearance with a measured side-gap shortfall of "
            f"{side_shortfall_mm:+.3f} mm"
        ),
    )


def _engagement(
    spec: CableClipSpec, cable: CableSpec, radius: float, neck_width: float
) -> float:
    """The file's engagement, or the largest the arm takes; refused if the arm cannot take it."""

    if spec.engagement_mm is not None:
        return spec.engagement_mm

    found = largest_engagement(cable.diameter_mm, radius, spec.arm_mm, neck_width)

    if found is None:
        raise ValueError(
            f"Cable {cable.name}: a {cable.diameter_mm:g} mm ring with a {spec.arm_mm:g} mm arm "
            "would strain over the limit at even the smallest snap; a thinner clip.arm_mm "
            "bends further, down to the printer's least wall"
        )

    return found


def _ring(
    spec: CableClipSpec,
    cable: CableSpec,
    clearance: float,
    neck_width: float,
    left_edge: float,
) -> Ring:
    """One ring, standing with its left edge at ``left_edge``; refused if it cannot snap."""

    radius = cable.diameter_mm / 2 + clearance
    engagement = _engagement(spec, cable, radius, neck_width)
    opening = opening_for(cable.diameter_mm, engagement)

    if opening <= 0:
        raise ValueError(
            f"Cable {cable.name}: an engagement of {engagement:g} mm closes a "
            f"{cable.diameter_mm:g} mm ring's opening altogether"
        )

    flexure = arm_flexure(radius, spec.arm_mm, opening, neck_width, engagement)

    if flexure.strain > flexure.strain_limit:
        raise ValueError(
            f"Cable {cable.name}: snapping {engagement:g} mm would strain the arm "
            f"{100 * flexure.strain:.2f} per cent, over the "
            f"{100 * flexure.strain_limit:g} per cent limit; leave clip.engagement_mm out "
            "to take the largest the arm can bear"
        )

    # Each arm swings out by the engagement, into the room beside the ring.
    half_span = radius + spec.arm_mm + engagement

    return Ring(
        cable=cable,
        centre_x_mm=left_edge + half_span,
        centre_y_mm=spec.neck_mm + spec.arm_mm + radius,
        bore_radius_mm=radius,
        opening_mm=opening,
        engagement_mm=engagement,
        mouth_mm=lead_in_width(radius, spec.arm_mm, opening),
        half_span_mm=half_span,
        flexure=flexure,
    )


def _ears(
    spec: CableClipSpec, row_left: float, row_right: float, oversize: float
) -> tuple[tuple[Ear, ...], float, float]:
    """The screw holes beside the row, and the plate's two ends; refused if a head will not sink
    in the plate or fit its height."""

    figures = spec.mount_figures
    hole = figures["shank_diameter_mm"] + oversize
    head = figures["head_diameter_mm"] + oversize
    depth = (head - hole) / 2

    if depth > spec.back_mm - COUNTERSINK_FLOOR_MM:
        raise ValueError(
            f"A {figures['head_diameter_mm']:g} mm head needs a back plate at least "
            f"{depth + COUNTERSINK_FLOOR_MM:.1f} mm thick to sink flush; clip.back_mm is "
            f"{spec.back_mm:g}"
        )

    if head + 2 * EDGE_MARGIN_MM > spec.width_mm:
        raise ValueError(
            f"A {figures['head_diameter_mm']:g} mm head needs a clip at least "
            f"{head + 2 * EDGE_MARGIN_MM:.1f} mm wide; clip.width_mm is {spec.width_mm:g}"
        )

    reach = head / 2 + EDGE_MARGIN_MM
    middle = spec.width_mm / 2
    right = Ear(row_right + reach, middle, hole)

    if spec.ears == 1:
        return (right,), row_left - EDGE_MARGIN_MM, right.x_mm + reach

    left = Ear(row_left - reach, middle, hole)

    return (left, right), left.x_mm - reach, right.x_mm + reach


def _plate_ends(
    spec: CableClipSpec, row_left: float, row_right: float
) -> tuple[float, float]:
    """A pad's plate: the row with a margin, grown to the pad's width; refused if it is taller."""

    pad_width = spec.mount_figures["width_mm"]
    pad_height = spec.mount_figures["height_mm"]

    if pad_height > spec.width_mm:
        raise ValueError(
            f"A {pad_height:g} mm pad is taller than the {spec.width_mm:g} mm clip: raise "
            "clip.width_mm or cut the pad down"
        )

    middle = (row_left + row_right) / 2
    half = max((row_right - row_left) / 2 + EDGE_MARGIN_MM, pad_width / 2)

    return middle - half, middle + half


def _ring_solid(ring: Ring, spec: CableClipSpec, neck_width: float) -> cq.Workplane:
    """A ring, opened and lead in, on its neck."""

    x, y, radius = ring.centre_x_mm, ring.centre_y_mm, ring.bore_radius_mm
    outer = radius + spec.arm_mm
    half = ring.opening_mm / 2
    lip = lip_height(radius, ring.opening_mm)
    reach = outer + 1.0
    annulus = (
        cq.Workplane("XY")
        .center(x, y)
        .circle(outer)
        .circle(radius)
        .extrude(spec.width_mm)
    )
    mouth = (
        cq.Workplane("XY")
        .workplane(offset=-1.0)
        .polyline(
            [
                (x - half, y),
                (x + half, y),
                (x + half, y + lip),
                (x + half + reach, y + lip + reach),
                (x - half - reach, y + lip + reach),
                (x - half, y + lip),
            ]
        )
        .close()
        .extrude(spec.width_mm + 2.0)
    )
    neck = box(
        x - neck_width / 2,
        x + neck_width / 2,
        -0.5,
        spec.neck_mm + spec.arm_mm / 2,
        0.0,
        spec.width_mm,
    )

    return annulus.cut(mouth).union(neck)


def _cut_ear(body: cq.Workplane, ear: Ear, spec: CableClipSpec, head: float) -> cq.Workplane:
    """A teardrop hole through the plate, and a countersink from its front face."""

    radius = ear.hole_diameter_mm / 2
    hole = xz_prism(
        teardrop(ear.x_mm, ear.z_mm, radius), -spec.back_mm - 1.0, 0.5
    )
    cone = cq.Solid.makeCone(
        head / 2 + 0.01,
        radius,
        (head - ear.hole_diameter_mm) / 2 + 0.01,
        pnt=cq.Vector(ear.x_mm, 0.01, ear.z_mm),
        dir=cq.Vector(0, -1, 0),
    )

    return body.cut(hole).cut(cq.Workplane("XY").add(cone))


def _cable_solid(ring: Ring, spec: CableClipSpec, rise_mm: float) -> cq.Workplane:
    return (
        cq.Workplane("XY")
        .center(ring.centre_x_mm, ring.centre_y_mm + rise_mm)
        .circle(ring.cable.diameter_mm / 2)
        .extrude(spec.width_mm)
    )


def _overlap(body: cq.Workplane, other: cq.Workplane) -> float:
    common = body.intersect(other)

    return sum(solid.Volume() for solid in common.solids().vals())


def _retained(body: cq.Workplane, ring: Ring, spec: CableClipSpec) -> bool:
    """A cable drawn straight out toward the room runs into a lip somewhere on its way."""

    travel = ring.bore_radius_mm + spec.arm_mm + ring.cable.diameter_mm

    return any(
        _overlap(body, _cable_solid(ring, spec, travel * step / SWEEP_STEPS))
        > OVERLAP_MM3
        for step in range(1, SWEEP_STEPS + 1)
    )


def _checks(
    spec: CableClipSpec,
    body: cq.Workplane,
    rings: tuple[Ring, ...],
    ears: tuple[Ear, ...],
) -> dict[str, bool]:
    """What the solid itself says: it is one piece, each cable fits, stays and finds its way in,
    each spread ring has room, and a driver can reach each screw."""

    checks = {
        "one_solid": len(body.solids().vals()) == 1,
        "cables_fit": all(
            _overlap(body, _cable_solid(ring, spec, 0.0)) <= OVERLAP_MM3
            for ring in rings
        ),
        "cables_retained": all(_retained(body, ring, spec) for ring in rings),
        "lead_in_finds_cable": all(
            ring.mouth_mm >= ring.cable.diameter_mm + LEAD_IN_MARGIN_MM
            for ring in rings
        ),
        "arms_within_strain": all(
            ring.flexure.strain <= ring.flexure.strain_limit for ring in rings
        ),
        "rings_clear_each_other": all(
            right.centre_x_mm - left.centre_x_mm
            >= left.half_span_mm + right.half_span_mm + RING_GAP_MM - 1e-9
            for left, right in zip(rings, rings[1:], strict=False)
        ),
    }

    if ears:
        height = max(ring.centre_y_mm + ring.bore_radius_mm for ring in rings) + 10.0
        checks["screws_reachable"] = all(
            _overlap(
                body,
                box(
                    ear.x_mm - ear.hole_diameter_mm / 2,
                    ear.x_mm + ear.hole_diameter_mm / 2,
                    0.1,
                    height,
                    ear.z_mm - ear.hole_diameter_mm / 2,
                    ear.z_mm + ear.hole_diameter_mm / 2,
                ),
            )
            <= OVERLAP_MM3
            for ear in ears
        )

    return checks


def build_cable_clip(
    spec: CableClipSpec,
    profile: Mapping[str, Any],
    *,
    side_shortfall_mm: float | None = None,
) -> CableClip:
    """The clip for a row of cables; refused if an arm or the plate is under the printer's
    minimum, an arm would strain over the limit, or the mount will not fit."""

    fits, least_wall, _ = printer_numbers(profile)

    if spec.arm_mm < least_wall:
        raise ValueError(
            f"clip.arm_mm is {spec.arm_mm:g}, under the printer's {least_wall:g} mm minimum wall"
        )

    if spec.back_mm < least_wall:
        raise ValueError(
            f"clip.back_mm is {spec.back_mm:g}, under the printer's {least_wall:g} mm minimum "
            "wall"
        )

    clearance, clearance_from = clip_clearance(spec, profile, side_shortfall_mm)
    neck_width = max(NECK_WIDTH_ARMS * spec.arm_mm, least_wall)
    rings: list[Ring] = []
    edge = 0.0

    for cable in spec.cables:
        ring = _ring(spec, cable, clearance, neck_width, edge)
        rings.append(ring)
        edge = ring.centre_x_mm + ring.half_span_mm + RING_GAP_MM

    row_right = edge - RING_GAP_MM
    ears: tuple[Ear, ...] = ()

    if spec.mount == "screws":
        ears, plate_left, plate_right = _ears(
            spec, 0.0, row_right, fits["hole_oversize"]
        )
    else:
        plate_left, plate_right = _plate_ends(spec, 0.0, row_right)

    body = box(plate_left, plate_right, -spec.back_mm, 0.0, 0.0, spec.width_mm)

    for ring in rings:
        body = body.union(_ring_solid(ring, spec, neck_width))

    if ears:
        head = spec.mount_figures["head_diameter_mm"] + fits["hole_oversize"]

        for ear in ears:
            body = _cut_ear(body, ear, spec, head)

    return CableClip(
        spec=spec,
        body=body,
        rings=tuple(rings),
        ears=ears,
        clearance_mm=clearance,
        clearance_from=clearance_from,
        neck_width_mm=neck_width,
        checks=_checks(spec, body, tuple(rings), ears),
        profile_id=str(profile.get("profile_id", "")),
        tolerance_status=str(profile.get("tolerance_status", "unknown")),
    )


def require_fits_bed(clip: CableClip, profile: Mapping[str, Any]) -> None:
    """Refuse a clip that will not stand on the printer's bed on its end."""

    volume = profile.get("build_volume_mm")

    if not volume:
        return

    length, depth, height = clip.size_mm
    bed = (float(volume["x"]), float(volume["y"]), float(volume["z"]))

    if length > bed[0] or depth > bed[1] or height > bed[2]:
        raise ValueError(
            f"The clip is {length:.1f} x {depth:.1f} x {height:.1f} mm on its end, larger than "
            f"the printer's {bed[0]:g} x {bed[1]:g} x {bed[2]:g} mm"
        )


def _nominal_measurements(clip: CableClip) -> dict[str, float]:
    """The sizes a trial measures with calipers, in mm."""

    length, depth, height = clip.size_mm
    nominal = {
        "overall_length_mm": round(length, 3),
        "overall_depth_mm": round(depth, 3),
        "width_mm": round(height, 3),
        "back_mm": clip.spec.back_mm,
    }

    for ring in clip.rings:
        nominal[f"{ring.cable.name}_bore_mm"] = round(2 * ring.bore_radius_mm, 3)
        nominal[f"{ring.cable.name}_opening_mm"] = round(ring.opening_mm, 3)

    return nominal


def cable_clip_record(
    clip: CableClip, files: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """What a build says of itself: the file by hash, each ring, and that it is unverified."""

    spec = clip.spec
    length, depth, height = clip.size_mm

    return {
        "schema_version": CABLE_CLIP_RECORD_SCHEMA_VERSION,
        "record_kind": RECORD_KIND,
        "design_name": spec.identifier.lower().replace("_", "-"),
        "clip_file": {"path": str(spec.file_path), "sha256": spec.file_sha256},
        "settings": {
            "width_mm": spec.width_mm,
            "arm_mm": spec.arm_mm,
            "back_mm": spec.back_mm,
            "neck_mm": spec.neck_mm,
            "neck_width_mm": round(clip.neck_width_mm, 3),
            "clearance_per_side_mm": round(clip.clearance_mm, 3),
            "clearance_from": clip.clearance_from,
            "strain_limit_source": strain_limit_source(),
            "mount": {
                "type": spec.mount,
                "figures": dict(spec.mount_figures),
                "source": spec.mount_source or None,
            },
        },
        "rings": [ring.to_dict() for ring in clip.rings],
        "ears": [ear.to_dict() for ear in clip.ears],
        "size_mm": [round(length, 3), round(depth, 3), round(height, 3)],
        "printer_profile_id": clip.profile_id,
        "tolerance_status": clip.tolerance_status,
        "parts": files,
        "fit_checks": clip.checks,
        "checks": cable_clip_checks(mount=spec.mount),
        "nominal_measurements_mm": _nominal_measurements(clip),
        "verified": False,
        "not_claimed": NOT_CLAIMED,
    }


def write_cable_clip_record(
    clip: CableClip, files: dict[str, dict[str, Any]], output_directory: Path
) -> Path:
    """Write ``cable-clip.json``; refuses to replace one."""

    path = output_directory / CABLE_CLIP_RECORD

    if path.exists():
        raise FileExistsError(f"Refusing to overwrite build record: {path}")

    path.write_text(
        json.dumps(cable_clip_record(clip, files), indent=2, sort_keys=True) + "\n",
        "utf-8",
    )

    return path
