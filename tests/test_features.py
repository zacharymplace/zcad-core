"""Tests for reusable CAD features."""

import cadquery as cq
import pytest

from zcad_core.features.holes import add_through_holes
from zcad_core.features.labels import add_embossed_label, add_engraved_label
from zcad_core.features.slots import cut_through_slot
from zcad_core.geometry.cadquery_support import workplane_shape


def test_through_hole_reduces_volume() -> None:
    base = cq.Workplane("XY").box(
        20,
        20,
        5,
    )

    result = add_through_holes(
        base,
        points=[(0, 0)],
        diameter=4,
    )

    assert workplane_shape(result).isValid()
    assert workplane_shape(result).Volume() < workplane_shape(base).Volume()


@pytest.mark.parametrize(
    ("points", "diameter"),
    [
        ([], 4),
        ([(0, 0)], 0),
        ([(0, 0)], -1),
    ],
)
def test_invalid_hole_inputs_are_rejected(
    points: list[tuple[float, float]],
    diameter: float,
) -> None:
    base = cq.Workplane("XY").box(
        20,
        20,
        5,
    )

    with pytest.raises(ValueError):
        add_through_holes(
            base,
            points=points,
            diameter=diameter,
        )


def test_embossed_label_increases_height() -> None:
    base = cq.Workplane("XY").box(
        30,
        20,
        4,
    )

    result = add_embossed_label(
        base,
        text="A1",
        x=0,
        y=0,
        base_height=4,
        text_size=4,
        emboss_height=0.6,
    )

    bounds = workplane_shape(result).BoundingBox()

    assert workplane_shape(result).isValid()
    assert bounds.zlen > 4


@pytest.mark.parametrize(
    ("text", "base_height", "text_size", "emboss_height"),
    [
        ("", 4, 3, 0.6),
        ("A", 0, 3, 0.6),
        ("A", 4, 0, 0.6),
        ("A", 4, 3, 0),
    ],
)
def test_invalid_label_inputs_are_rejected(
    text: str,
    base_height: float,
    text_size: float,
    emboss_height: float,
) -> None:
    base = cq.Workplane("XY").box(
        30,
        20,
        4,
    )

    with pytest.raises(ValueError):
        add_embossed_label(
            base,
            text=text,
            x=0,
            y=0,
            base_height=base_height,
            text_size=text_size,
            emboss_height=emboss_height,
        )


def test_through_slot_reduces_volume() -> None:
    base = cq.Workplane("XY").box(
        30,
        20,
        5,
    )

    result = cut_through_slot(
        base,
        x=0,
        y=0,
        length=12,
        width=4,
        base_height=5,
    )

    assert workplane_shape(result).isValid()
    assert workplane_shape(result).Volume() < workplane_shape(base).Volume()


@pytest.mark.parametrize(
    (
        "length",
        "width",
        "base_height",
    ),
    [
        (0, 4, 5),
        (12, 0, 5),
        (12, 4, 0),
        (4, 4, 5),
        (3, 4, 5),
    ],
)
def test_invalid_slot_inputs_are_rejected(
    length: float,
    width: float,
    base_height: float,
) -> None:
    base = cq.Workplane("XY").box(
        30,
        20,
        5,
    )

    with pytest.raises(ValueError):
        cut_through_slot(
            base,
            x=0,
            y=0,
            length=length,
            width=width,
            base_height=base_height,
        )


def test_engraved_label_cuts_in_and_leaves_the_top_flat() -> None:
    base = cq.Workplane("XY").box(30, 20, 4)

    result = add_engraved_label(
        base,
        text="A1",
        x=0,
        y=0,
        base_height=4,
        text_size=4,
        engrave_depth=0.6,
    )

    shape = workplane_shape(result)
    bounds = shape.BoundingBox()
    assert shape.isValid()
    assert shape.Volume() < workplane_shape(base).Volume()
    assert bounds.zmax == pytest.approx(2) and bounds.zlen == pytest.approx(4)
    # The letters' floors sit engrave_depth below the face, facing up.
    floors = {
        round(face.Center().z, 3) for face in shape.Faces() if face.normalAt().z > 0.999
    }
    assert floors == {2.0, 1.4}


@pytest.mark.parametrize(
    ("bottom_at_zero", "x", "message"),
    [
        # The top is at z=4, so a cutter aimed at z=2 would be buried.
        (True, 0, "sealed a hollow"),
        (False, 100, "removed nothing"),
    ],
)
def test_engraved_label_rejects_a_cut_that_would_not_show(
    bottom_at_zero: bool,
    x: float,
    message: str,
) -> None:
    base = cq.Workplane("XY").box(30, 20, 4, centered=(True, True, not bottom_at_zero))

    with pytest.raises(ValueError, match=message):
        add_engraved_label(
            base,
            text="A1",
            x=x,
            y=0,
            base_height=4,
            text_size=4,
            engrave_depth=0.6,
        )


@pytest.mark.parametrize(
    ("text", "base_height", "text_size", "engrave_depth"),
    [
        ("", 4, 3, 0.6),
        ("A", 0, 3, 0.6),
        ("A", 4, 0, 0.6),
        ("A", 4, 3, 0),
        ("A", 4, 3, 4),
    ],
)
def test_invalid_engraved_label_inputs_are_rejected(
    text: str,
    base_height: float,
    text_size: float,
    engrave_depth: float,
) -> None:
    base = cq.Workplane("XY").box(30, 20, 4)

    with pytest.raises(ValueError):
        add_engraved_label(
            base,
            text=text,
            x=0,
            y=0,
            base_height=base_height,
            text_size=text_size,
            engrave_depth=engrave_depth,
        )
