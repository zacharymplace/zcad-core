"""A benchmark boat: the calibration coupon's features on a 3DBenchy-sized tug.

The calibration coupon (:mod:`zcad_core.features.calibration_coupon`) measures a
printer on a flat plate. A plate cannot hold a hole on its side in a wall, a bridge
that carries something, or an overhanging face, and it is not a print anyone makes
unasked. A small boat is. This one (catalogue ``ZB-001``) keeps the 3DBenchy's
envelope and silhouette, so the two sit side by side, and sets each feature to a
size the coupon measures:

- **funnel bores**, upright: the fastener's screw hole to port and its insert
  pocket to starboard, the coupon's two holes, giving ``hole_shortfall_mm``;
- **the cargo pocket**: the coupon's middle pocket, giving
  ``side_gap_shortfall_mm``;
- **scuppers**, three through each bulwark at deck level: the coupon's slot
  heights under a shorter bridge, so they are recorded and held back from
  ``vertical_play_shortfall_mm`` until a boat and a coupon agree;
- **portholes** in the wheelhouse's aft wall: the two holes again, on their sides,
  recorded as ``horizontal_hole_shortfall_mm`` and read by nothing yet; and
- **the stub's tongue**: one coupon tongue and its stop, bent to the provisional
  strain limit, on a plate behind the transom that tears off along three tabs, so
  the boat does not carry a thin post once it is handled. One tongue cannot give
  a strain limit, so it too is recorded and read by nothing.

The roof, the window and the doors are bridges, the stem is an overhang, and four
crosses stamped in the deck stand at the corners of an isosceles trapezoid, whose
two diagonals are equal on a square printer.

It is dressed as a rubber stamp on chipboard, and every mark states something: the
keel's catalogue line gives the envelope a caliper checks, the transom carries the
catalogue's letters, and the stub is stamped with the strain its tongue tests. The
two faces, Alfa Slab One and Courier Prime, are under the SIL Open Font License
1.1 and ship beside this module with their licence texts.

Nothing of the 3DBenchy's geometry is used: only its published nominal sizes
(https://www.3dbenchy.com/, CC0 1.0 since February 2025).

The boat is built with no hole compensation, so it measures the printer itself.

Frame: bow toward +x, port toward +y, keel on ``z == 0``, midships at the origin.
The stub lies aft of the transom, beyond ``x == -LENGTH_MM / 2``.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import cadquery as cq

from zcad_core.features.calibration_coupon import (
    FIGURES,
    HOLE,
    POCKET,
    POCKET_LENGTH_MM,
    POCKET_WIDTHS_MM,
    SLOT,
    SLOT_HEIGHTS_MM,
    TONGUE_LENGTH_MM,
    TONGUE_ORIENTATION,
    TONGUE_STOP_MM,
    TONGUE_THICKNESS_MM,
    TONGUE_WIDTH_MM,
    sha256,
    tongue_deflection_mm,
)
from zcad_core.features.mounts import PROVISIONAL_STRAIN_LIMIT, flexure_for
from zcad_core.hardware import FastenerSpec

BOAT_SCHEMA_VERSION = "1.1.0"
BUILD_RECORD = "boat.json"
CATALOGUE = "ZB-001"

# The 3DBenchy's nominal length and height. Its beam is 31; this boat's is 30, so
# the sheer's half-breadth is a whole number of millimetres.
LENGTH_MM = 60.0
BEAM_MM = 30.0
HEIGHT_MM = 48.0
# The 3DBenchy's: how deep its funnel is bored, and how high its cargo box stands.
FUNNEL_BORE_DEPTH_MM = 11.0
BOX_TOP_MM = 15.5

# The hull, the boat's own choice: hard-chined, its faces ruled between a keel
# outline on the bed and a sheer outline at the top of the bulwark.
SHEER_MM = 14.0
DECK_MM = 10.0
BULWARK_MM = 1.6
# The stem, from the bed. The 3DBenchy's bow is 40 degrees; 45 is the overhang a
# printer is ordinarily asked for.
STEM_ANGLE_DEG = 45.0
_SHEER_HALF_MM = ((20.0, 10.5), (8.0, 15.0), (-22.0, 15.0), (-30.0, 11.0))
_KEEL_HALF_MM = ((10.0, 6.5), (2.0, 11.0), (-20.0, 11.0), (-26.0, 8.0))
# Scuppers: three a side fit the bulwark's straight run at this span. The coupon's
# slots span 8, which is why these are held back from its figure.
SCUPPER_SPAN_MM = 6.0
SCUPPER_PITCH_MM = 9.5
SCUPPER_MIDDLE_X_MM = -7.5

# The wheelhouse, the boat's own choice.
HOUSE_X_MM = (-8.0, 8.0)
HOUSE_HALF_BEAM_MM = 9.0
HOUSE_WALL_MM = 2.0
HOUSE_TOP_MM = 32.0
ROOF_MM = 2.4
EAVE_MM = 1.2
WINDOW_WIDTH_MM = 10.0
WINDOW_HEIGHT_MM = 9.0
WINDOW_SILL_MM = 20.0
DOOR_X_MM = (-5.0, 2.0)
DOOR_TOP_MM = 26.0
PORTHOLE_Z_MM = 25.0
PORTHOLE_Y_MM = 4.0
FUNNEL_X_MM = -2.0
FUNNEL_Y_MM = 4.5
FUNNEL_WALL_MM = 1.8
# The least air between the two funnels, so each is a wall of its own.
FUNNEL_GAP_MM = 0.8
BOX_X_MM = (-25.0, -12.0)
BOX_WALL_MM = 2.0
BOX_POCKET_DEPTH_MM = 4.0

# The marks, the boat's own choice, at or over the A1 mini profile's least emboss
# (0.4) and least text size (3.0); a build checks them against its own printer.
STAMP_DEPTH_MM = 0.4
CATALOGUE_SIZE_MM = 3.6
CATALOGUE_LEADING_MM = 5.2
CATALOGUE_X_MM = -6.0
DISPLAY_MARK = "ZB"
DISPLAY_SIZE_MM = 6.0
DISPLAY_Z_MM = 5.0
# To starboard, so the stub's post, to port, does not stand in front of it.
DISPLAY_Y_MM = -3.5
# Registration crosses: where the fore and the aft pair stand, as (x, |y|).
CROSS_FORE_MM = (11.0, 7.0)
CROSS_AFT_MM = (-18.5, 9.2)
CROSS_ARM_MM = 3.0
CROSS_LINE_MM = 0.8

# The stub, the boat's own choice: a plate on the bed, held by thin tabs across a
# gap. The tab's size is a guess until one has been torn.
STUB_MM = 1.6
STUB_HALF_WIDTH_MM = 7.0
STUB_GAP_MM = 1.2
STUB_TABS_Y_MM = (-5.0, 0.0, 5.0)
STUB_TAB_WIDTH_MM = 2.0
STUB_TAB_MM = 0.6
# From the plate's forward edge to the post, clear of the raked transom.
STUB_POST_OFFSET_MM = 6.0
STUB_MARGIN_MM = 2.0
STUB_TONGUE_Y_MM = 4.5
STUB_LABEL_Y_MM = -3.5
STUB_LABEL_SIZE_MM = 3.0

FONTS = Path(__file__).resolve().parent / "data" / "fonts"
DISPLAY_FACE = "Alfa Slab One"
MONO_FACE = "Courier Prime Bold"
FACE_LICENCE = "SIL Open Font License 1.1"
_FACE_FILES = {
    DISPLAY_FACE: "AlfaSlabOne-Regular.ttf",
    MONO_FACE: "CourierPrime-Bold.ttf",
}

HORIZONTAL_HOLE_FIGURE = "horizontal_hole_shortfall_mm"
BRIDGE = "bridge"
REFERENCES = (
    {
        "name": "3DBenchy",
        "source": "https://www.3dbenchy.com/",
        "licence": "CC0 1.0",
        "used": "nominal sizes and the feature list; no geometry",
    },
)


@dataclass(frozen=True)
class BoatFeature:
    """One measured feature: its measurement name, what it is, its modelled size,
    where its middle is, the figure it bears on, and whether that figure reads it
    yet."""

    name: str
    kind: str
    nominal_mm: float
    x_mm: float
    y_mm: float
    z_mm: float
    figure: str
    recorded_only: bool


@dataclass(frozen=True)
class Boat:
    """The boat as built: its features, its tongue, its size with the stub off and
    on, and its solid."""

    fastener: str
    features: tuple[BoatFeature, ...]
    tongue_strain: float
    size_mm: tuple[float, float, float]
    size_with_stub_mm: tuple[float, float, float]
    solid: cq.Workplane


def _mirrored(half: tuple[tuple[float, float], ...], bow_x: float) -> list[cq.Vector]:
    """An outline from its port half, stem first, round by the stern."""

    points = [(bow_x, 0.0), *half]
    points += [(x, -y) for x, y in reversed(half)]

    return [cq.Vector(x, y, 0.0) for x, y in points]


def keel_bow_mm() -> float:
    """Where the keel's stem is, for the sheer's stem to overhang it at
    ``STEM_ANGLE_DEG`` from the bed."""

    return LENGTH_MM / 2 - SHEER_MM / math.tan(math.radians(STEM_ANGLE_DEG))


def outline_at(z_mm: float) -> list[cq.Vector]:
    """The hull's outline at a height. Its faces are ruled, so the section is the
    polygon through the keel's vertices carried toward the sheer's in proportion."""

    t = z_mm / SHEER_MM
    keel = _mirrored(_KEEL_HALF_MM, keel_bow_mm())
    sheer = _mirrored(_SHEER_HALF_MM, LENGTH_MM / 2)

    return [k + (s - k) * t for k, s in zip(keel, sheer, strict=True)]


def hull_face_angles_deg() -> tuple[float, ...]:
    """Each hull face's angle from the bed, stem round by the stern; 90 is a
    vertical wall. A face is steeper than the stem's edge, which lies in it."""

    keel, sheer = outline_at(0.0), outline_at(SHEER_MM)
    angles = []

    for index, corner in enumerate(keel):
        along = keel[(index + 1) % len(keel)] - corner
        up = sheer[index] + cq.Vector(0.0, 0.0, SHEER_MM) - corner
        normal = along.cross(up).normalized()
        angles.append(90.0 - math.degrees(math.asin(abs(normal.z))))

    return tuple(angles)


def _box(
    x: tuple[float, float], y: tuple[float, float], z: tuple[float, float]
) -> cq.Workplane:
    return cq.Workplane("XY").add(
        cq.Solid.makeBox(
            x[1] - x[0], y[1] - y[0], z[1] - z[0], pnt=cq.Vector(x[0], y[0], z[0])
        )
    )


def _polygon(points: list[cq.Vector], z_mm: float) -> cq.Workplane:
    return (
        cq.Workplane("XY")
        .workplane(offset=z_mm)
        .polyline([(point.x, point.y) for point in points])
        .close()
    )


def scupper_x_mm(index: int) -> float:
    """A scupper's middle: the lowest slot forward, the highest aft."""

    return SCUPPER_MIDDLE_X_MM + (1 - index) * SCUPPER_PITCH_MM


def _hull() -> cq.Workplane:
    keel = _polygon(outline_at(0.0), 0.0)
    sheer = [(point.x, point.y) for point in outline_at(SHEER_MM)]
    solid = keel.workplane(offset=SHEER_MM).polyline(sheer).close().loft(ruled=True)
    well = (
        _polygon(outline_at(DECK_MM), DECK_MM)
        .offset2D(-BULWARK_MM, "intersection")
        .extrude(SHEER_MM - DECK_MM + 1.0)
    )
    solid = solid.cut(well)
    half = SCUPPER_SPAN_MM / 2

    for index, height in enumerate(SLOT_HEIGHTS_MM):
        x = scupper_x_mm(index)
        # Through both bulwarks at once: the well between them is already open.
        solid = solid.cut(
            _box(
                (x - half, x + half),
                (-BEAM_MM / 2 - 1.0, BEAM_MM / 2 + 1.0),
                (DECK_MM, DECK_MM + height),
            )
        )

    return solid


def _holes(fastener: FastenerSpec) -> tuple[float, float]:
    """The screw hole, to port, and the insert pocket, to starboard."""

    insert = fastener.heat_set_insert_diameter_mm

    if insert is None:
        raise ValueError(
            f"{fastener.identifier} has no heat-set insert; a boat measures its pocket"
        )

    return fastener.clearance_hole_mm, insert


def funnel_across_flats_mm(bore_mm: float) -> float:
    return bore_mm + 2 * FUNNEL_WALL_MM


def _funnels(fastener: FastenerSpec) -> cq.Workplane:
    """Twin funnels on the roof, eight-sided, each bored from the top."""

    base = HOUSE_TOP_MM + ROOF_MM
    funnels = None

    for side, bore in zip((1, -1), _holes(fastener), strict=True):
        funnel = (
            cq.Workplane("XY")
            .workplane(offset=base)
            .center(FUNNEL_X_MM, side * FUNNEL_Y_MM)
            .polygon(8, funnel_across_flats_mm(bore) / math.cos(math.pi / 8))
            .extrude(HEIGHT_MM - base)
            .faces(">Z")
            .workplane()
            .circle(bore / 2)
            .cutBlind(-FUNNEL_BORE_DEPTH_MM)
        )
        funnels = funnel if funnels is None else funnels.union(funnel)

    assert funnels is not None

    return funnels


def _wheelhouse(fastener: FastenerSpec) -> cq.Workplane:
    x0, x1 = HOUSE_X_MM
    beam, wall = HOUSE_HALF_BEAM_MM, HOUSE_WALL_MM
    house = _box((x0, x1), (-beam, beam), (DECK_MM, HOUSE_TOP_MM)).cut(
        _box(
            (x0 + wall, x1 - wall),
            (-beam + wall, beam - wall),
            (DECK_MM, HOUSE_TOP_MM),
        )
    )
    house = house.cut(
        _box(
            (x1 - wall - 1.0, x1 + 1.0),
            (-WINDOW_WIDTH_MM / 2, WINDOW_WIDTH_MM / 2),
            (WINDOW_SILL_MM, WINDOW_SILL_MM + WINDOW_HEIGHT_MM),
        )
    )
    house = house.cut(
        _box(DOOR_X_MM, (-beam - 1.0, beam + 1.0), (DECK_MM, DOOR_TOP_MM))
    )

    for side, diameter in zip((1, -1), _holes(fastener), strict=True):
        house = house.cut(
            cq.Workplane("YZ")
            .workplane(offset=x0 - 1.0)
            .center(side * PORTHOLE_Y_MM, PORTHOLE_Z_MM)
            .circle(diameter / 2)
            .extrude(wall + 2.0)
        )

    roof = (
        _box(
            (x0 - EAVE_MM, x1 + EAVE_MM),
            (-beam - EAVE_MM, beam + EAVE_MM),
            (HOUSE_TOP_MM, HOUSE_TOP_MM + ROOF_MM),
        )
        .faces("<Z")
        .edges()
        .chamfer(EAVE_MM)
    )

    return house.union(roof).union(_funnels(fastener))


def pocket_width_mm() -> float:
    """The cargo pocket: the coupon's middle pocket."""

    return POCKET_WIDTHS_MM[len(POCKET_WIDTHS_MM) // 2]


def _cargo_box() -> cq.Workplane:
    x0, x1 = BOX_X_MM
    width = pocket_width_mm()
    half = width / 2 + BOX_WALL_MM
    middle = (x0 + x1) / 2

    return _box((x0, x1), (-half, half), (DECK_MM, BOX_TOP_MM)).cut(
        _box(
            (middle - POCKET_LENGTH_MM / 2, middle + POCKET_LENGTH_MM / 2),
            (-width / 2, width / 2),
            (BOX_TOP_MM - BOX_POCKET_DEPTH_MM, BOX_TOP_MM + 1.0),
        )
    )


def face_path(face: str) -> Path:
    """The font file a face is cut from."""

    path = FONTS / _FACE_FILES[face]

    if not path.is_file():
        raise FileNotFoundError(f"The boat's {face} face is missing: {path}")

    return path


def _stamp(plane: cq.Plane, words: str, size_mm: float, face: str) -> cq.Workplane:
    """Type standing on a plane, to cut a stamp ``STAMP_DEPTH_MM`` below it."""

    sunk = cq.Plane(plane.origin - plane.zDir * STAMP_DEPTH_MM, plane.xDir, plane.zDir)

    return cq.Workplane(sunk).text(
        words,
        size_mm,
        STAMP_DEPTH_MM + 0.2,
        fontPath=str(face_path(face)),
        halign="center",
        valign="center",
    )


def catalogue_lines() -> tuple[str, str]:
    """The keel's two lines: the catalogue number, and the envelope it claims."""

    envelope = " · ".join(f"{size:.0f}" for size in (LENGTH_MM, BEAM_MM, HEIGHT_MM))

    return CATALOGUE, envelope


def stub_extent_mm() -> tuple[float, float]:
    """The stub plate's forward and aft edges."""

    forward = _KEEL_HALF_MM[-1][0] - STUB_GAP_MM
    aft = (
        forward
        - STUB_POST_OFFSET_MM
        - TONGUE_THICKNESS_MM
        - tongue_deflection_mm(PROVISIONAL_STRAIN_LIMIT.value)
        - TONGUE_STOP_MM
        - STUB_MARGIN_MM
    )

    return forward, aft


def stub_post_x_mm() -> tuple[float, float]:
    """The tongue's post, from its aft face to its forward one. It is pushed aft,
    away from the boat, against the stop."""

    forward = stub_extent_mm()[0] - STUB_POST_OFFSET_MM

    return forward - TONGUE_THICKNESS_MM, forward


def stub_label() -> str:
    return f"{100 * PROVISIONAL_STRAIN_LIMIT.value:g}%"


def _stub() -> cq.Workplane:
    forward, aft = stub_extent_mm()
    post_aft, post_forward = stub_post_x_mm()
    stop = post_aft - tongue_deflection_mm(PROVISIONAL_STRAIN_LIMIT.value)
    y = (
        STUB_TONGUE_Y_MM - TONGUE_WIDTH_MM / 2,
        STUB_TONGUE_Y_MM + TONGUE_WIDTH_MM / 2,
    )
    top = STUB_MM + TONGUE_LENGTH_MM
    plate = (
        _box((aft, forward), (-STUB_HALF_WIDTH_MM, STUB_HALF_WIDTH_MM), (0.0, STUB_MM))
        .union(_box((post_aft, post_forward), y, (STUB_MM, top)))
        .union(_box((stop - TONGUE_STOP_MM, stop), y, (STUB_MM, top)))
    )
    # Read from the starboard side, beside the tongue it describes.
    label = cq.Plane(
        ((forward + aft) / 2, STUB_LABEL_Y_MM, STUB_MM),
        (1.0, 0.0, 0.0),
        (0.0, 0.0, 1.0),
    )
    plate = plate.cut(_stamp(label, stub_label(), STUB_LABEL_SIZE_MM, MONO_FACE))

    for tab in STUB_TABS_Y_MM:
        # Across the gap and into the hull, so the tab and the hull are one solid.
        plate = plate.union(
            _box(
                (forward - 0.2, forward + STUB_GAP_MM + 0.6),
                (tab - STUB_TAB_WIDTH_MM / 2, tab + STUB_TAB_WIDTH_MM / 2),
                (0.0, STUB_TAB_MM),
            )
        )

    return plate


def cross_positions_mm() -> tuple[tuple[float, float], ...]:
    """The four crosses: fore port, fore starboard, aft port, aft starboard."""

    return tuple(
        (x, side * y) for x, y in (CROSS_FORE_MM, CROSS_AFT_MM) for side in (1, -1)
    )


def _crosses() -> cq.Workplane:
    arm, line = CROSS_ARM_MM / 2, CROSS_LINE_MM / 2
    z = (DECK_MM - STAMP_DEPTH_MM, DECK_MM + 0.2)
    marks = None

    for x, y in cross_positions_mm():
        mark = _box((x - arm, x + arm), (y - line, y + line), z).union(
            _box((x - line, x + line), (y - arm, y + arm), z)
        )
        marks = mark if marks is None else marks.union(mark)

    assert marks is not None

    return marks


def _stamps() -> cq.Workplane:
    """The keel's catalogue line, read from below, and the transom's mark."""

    marks = None

    for index, words in enumerate(catalogue_lines()):
        y = (0.5 - index) * CATALOGUE_LEADING_MM
        # The plane's x is the boat's and its normal is down, so its y runs to
        # starboard: the lines read bow to the right with the boat on its back.
        plane = cq.Plane((CATALOGUE_X_MM, -y, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, -1.0))
        line = _stamp(plane, words, CATALOGUE_SIZE_MM, MONO_FACE)
        marks = line if marks is None else marks.union(line)

    assert marks is not None
    keel_x, sheer_x = _KEEL_HALF_MM[-1][0], _SHEER_HALF_MM[-1][0]
    rake = cq.Vector(sheer_x - keel_x, 0.0, SHEER_MM).normalized()
    outward = cq.Vector(-rake.z, 0.0, rake.x)
    centre = cq.Vector(keel_x, DISPLAY_Y_MM, 0.0) + rake * (DISPLAY_Z_MM / rake.z)
    transom = cq.Plane(centre, (0.0, -1.0, 0.0), outward)

    return marks.union(_stamp(transom, DISPLAY_MARK, DISPLAY_SIZE_MM, DISPLAY_FACE))


def boat_features(fastener: FastenerSpec) -> tuple[BoatFeature, ...]:
    """Every measured feature: the funnel bores, the portholes, the cargo pocket,
    and the scuppers, port then starboard, forward to aft."""

    features = []
    funnel_top, aft_wall = HEIGHT_MM, HOUSE_X_MM[0] + HOUSE_WALL_MM / 2
    sides = (("port", 1), ("starboard", -1))

    for (side, sign), size in zip(sides, _holes(fastener), strict=True):
        features.append(
            BoatFeature(
                f"funnel_{side}_bore_diameter_mm",
                HOLE,
                size,
                FUNNEL_X_MM,
                sign * FUNNEL_Y_MM,
                funnel_top,
                FIGURES[HOLE],
                False,
            )
        )

    for (side, sign), size in zip(sides, _holes(fastener), strict=True):
        features.append(
            BoatFeature(
                f"porthole_{side}_diameter_mm",
                HOLE,
                size,
                aft_wall,
                sign * PORTHOLE_Y_MM,
                PORTHOLE_Z_MM,
                HORIZONTAL_HOLE_FIGURE,
                True,
            )
        )

    features.append(
        BoatFeature(
            "cargo_pocket_width_mm",
            POCKET,
            pocket_width_mm(),
            sum(BOX_X_MM) / 2,
            0.0,
            BOX_TOP_MM,
            FIGURES[POCKET],
            False,
        )
    )
    edge = outline_at(DECK_MM)[2].y

    for side, sign in sides:
        for index, height in enumerate(SLOT_HEIGHTS_MM):
            slug = f"{height:g}".replace(".", "")
            features.append(
                BoatFeature(
                    f"scupper_{side}_{slug}_height_mm",
                    SLOT,
                    height,
                    scupper_x_mm(index),
                    sign * edge,
                    DECK_MM + height / 2,
                    FIGURES[SLOT],
                    True,
                )
            )

    return tuple(features)


def _envelope_mm(solid: cq.Workplane) -> tuple[float, float, float]:
    """Measured off the mesh: a ruled face's own bounding box is loose."""

    shape = solid.val()
    assert isinstance(shape, cq.Shape)
    points = shape.tessellate(0.02)[0]
    spans = [
        max(axis) - min(axis)
        for axis in zip(*((p.x, p.y, p.z) for p in points), strict=True)
    ]

    return spans[0], spans[1], spans[2]


def build_boat(fastener: FastenerSpec, *, with_stub: bool = True) -> Boat:
    """The hull, the wheelhouse and the cargo box, stamped, with the stub behind."""

    boat = _hull().union(_wheelhouse(fastener)).union(_cargo_box())
    boat = boat.cut(_crosses()).cut(_stamps())
    size = _envelope_mm(boat)
    whole = boat.union(_stub()) if with_stub else boat

    return Boat(
        fastener=fastener.identifier,
        features=boat_features(fastener),
        tongue_strain=PROVISIONAL_STRAIN_LIMIT.value,
        size_mm=size,
        size_with_stub_mm=_envelope_mm(whole) if with_stub else size,
        solid=whole,
    )


def marks() -> tuple[dict[str, Any], ...]:
    """Each stamped mark: what it says, where, its face and its size."""

    return (
        {
            "name": "keel_catalogue_line",
            "text": list(catalogue_lines()),
            "face": MONO_FACE,
            "size_mm": CATALOGUE_SIZE_MM,
        },
        {
            "name": "transom_mark",
            "text": [DISPLAY_MARK],
            "face": DISPLAY_FACE,
            "size_mm": DISPLAY_SIZE_MM,
        },
        {
            "name": "stub_label",
            "text": [stub_label()],
            "face": MONO_FACE,
            "size_mm": STUB_LABEL_SIZE_MM,
        },
    )


def bridges() -> tuple[dict[str, Any], ...]:
    """Each bridge and its span: judged by eye, pass or fail."""

    return (
        {
            "name": "roof_bridge",
            "kind": BRIDGE,
            "span_mm": HOUSE_X_MM[1] - HOUSE_X_MM[0] - 2 * HOUSE_WALL_MM,
        },
        {"name": "window_lintel", "kind": BRIDGE, "span_mm": WINDOW_WIDTH_MM},
        {
            "name": "door_lintels",
            "kind": BRIDGE,
            "span_mm": DOOR_X_MM[1] - DOOR_X_MM[0],
        },
    )


def datums() -> dict[str, float]:
    """The distances between the deck's crosses, middle to middle."""

    fore_port, fore_starboard, aft_port, aft_starboard = cross_positions_mm()

    return {
        "cross_fore_port_to_aft_port_mm": math.dist(fore_port, aft_port),
        "cross_fore_port_to_fore_starboard_mm": math.dist(fore_port, fore_starboard),
        "cross_aft_port_to_aft_starboard_mm": math.dist(aft_port, aft_starboard),
        "diagonal_fore_port_to_aft_starboard_mm": math.dist(fore_port, aft_starboard),
        "diagonal_fore_starboard_to_aft_port_mm": math.dist(fore_starboard, aft_port),
    }


def boat_checks(
    boat: Boat,
    build_volume_mm: dict[str, float] | None,
    minimums_mm: dict[str, float] | None = None,
) -> dict[str, dict[str, Any]]:
    """What a boat must pass before it is worth printing."""

    length, width, height = boat.size_with_stub_mm
    fits = build_volume_mm is None or (
        length <= float(build_volume_mm["x"])
        and width <= float(build_volume_mm["y"])
        and height <= float(build_volume_mm["z"])
    )
    solids = len(boat.solid.solids().vals())
    shape = boat.solid.val()
    valid = isinstance(shape, cq.Shape) and shape.isValid()
    envelope = (LENGTH_MM, BEAM_MM, HEIGHT_MM)
    off = max(abs(a - b) for a, b in zip(boat.size_mm, envelope, strict=True))
    least = minimums_mm or {}
    text, emboss = (
        float(least.get("text_size", 0.0)),
        float(least.get("emboss_height", 0.0)),
    )
    smallest = min(float(mark["size_mm"]) for mark in marks())
    flats = [
        funnel_across_flats_mm(f.nominal_mm)
        for f in boat.features
        if f.name.startswith("funnel_")
    ]
    gap = 2 * FUNNEL_Y_MM - sum(flats) / 2

    return {
        "fits_bed": {
            "passed": fits,
            "detail": f"{length:.1f} x {width:.1f} x {height:.1f} mm with its stub",
        },
        "one_valid_solid": {
            "passed": solids == 1 and valid,
            "detail": f"{solids} solid(s), {'valid' if valid else 'not valid'}",
        },
        "envelope_as_stamped": {
            "passed": off <= 0.01,
            "detail": (
                "x".join(f"{size:.2f}" for size in boat.size_mm)
                + " mm with its stub off; the keel says "
                + catalogue_lines()[1]
            ),
        },
        "marks_printable": {
            "passed": smallest >= text and STAMP_DEPTH_MM >= emboss,
            "detail": (
                f"least type {smallest:g} mm (printer's least {text:g}), "
                f"stamped {STAMP_DEPTH_MM:g} mm (least {emboss:g})"
            ),
        },
        "funnels_apart": {
            "passed": gap >= FUNNEL_GAP_MM,
            "detail": f"{gap:.2f} mm between them, at least {FUNNEL_GAP_MM:g} mm",
        },
    }


def write_boat_record(
    boat: Boat,
    *,
    name: str,
    stl_path: Path,
    step_path: Path,
    output_directory: Path,
    printer_profile_id: str,
    checks: dict[str, dict[str, Any]],
) -> Path:
    """Write ``boat.json`` beside the boat's STL and STEP."""

    deflection = tongue_deflection_mm(boat.tongue_strain)
    angles = hull_face_angles_deg()
    record = {
        "schema_version": BOAT_SCHEMA_VERSION,
        "design_name": name,
        "catalogue": CATALOGUE,
        "built_at_utc": datetime.now(UTC).isoformat(),
        "printer_profile_id": printer_profile_id,
        "fastener": boat.fastener,
        # Built as modelled, so a trial measures the printer itself.
        "hole_compensation_mm": 0.0,
        "size_mm": [round(value, 3) for value in boat.size_mm],
        "size_with_stub_mm": [round(value, 3) for value in boat.size_with_stub_mm],
        "references": list(REFERENCES),
        "faces": [
            {"face": face, "file": file, "licence": FACE_LICENCE}
            for face, file in _FACE_FILES.items()
        ],
        "features": [
            {
                "name": feature.name,
                "kind": feature.kind,
                "figure": feature.figure,
                "recorded_only": feature.recorded_only,
                "nominal_mm": feature.nominal_mm,
                "x_mm": round(feature.x_mm, 3),
                "y_mm": round(feature.y_mm, 3),
                "z_mm": round(feature.z_mm, 3),
            }
            for feature in boat.features
        ],
        "nominal_measurements_mm": {
            feature.name: feature.nominal_mm for feature in boat.features
        },
        "scupper_span_mm": SCUPPER_SPAN_MM,
        "tongue_orientation": TONGUE_ORIENTATION,
        "tongue": {
            "name": "stub_tongue",
            # One tongue cannot give a limit; a trial keeps its result beside
            # what the compensation profile reads.
            "recorded_only": True,
            "strain": boat.tongue_strain,
            "deflection_mm": round(deflection, 3),
            "length_mm": TONGUE_LENGTH_MM,
            "thickness_mm": TONGUE_THICKNESS_MM,
            # The strain the engine's own formula gives this tongue, so the
            # record shows the two agree.
            "modelled_strain": round(
                flexure_for(deflection, TONGUE_LENGTH_MM, TONGUE_THICKNESS_MM).strain,
                6,
            ),
            "tabs": len(STUB_TABS_Y_MM),
            "tab_mm": [STUB_TAB_WIDTH_MM, STUB_TAB_MM],
        },
        "bridges": list(bridges()),
        "hull": {
            "stem_angle_from_bed_deg": STEM_ANGLE_DEG,
            "least_face_angle_from_bed_deg": round(min(angles), 1),
            "greatest_face_angle_from_bed_deg": round(max(angles), 1),
        },
        "datums_mm": {key: round(value, 2) for key, value in datums().items()},
        "marks": [{**mark, "depth_mm": STAMP_DEPTH_MM} for mark in marks()],
        "parts": {
            "boat": {
                "stl_path": str(stl_path),
                "stl_sha256": sha256(stl_path),
                "step_path": str(step_path),
                "step_sha256": sha256(step_path),
            }
        },
        "checks": checks,
    }
    path = output_directory / BUILD_RECORD
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")

    return path
