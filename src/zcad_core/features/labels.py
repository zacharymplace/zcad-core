"""Reusable label features: text raised on a top surface, or cut into it.

An embossed label stands out of the face; an engraved one leaves the face
flat, so a part can print with that face on the bed (a lid upside down)."""

import cadquery as cq

from zcad_core.geometry.cadquery_support import workplane_shape


def add_embossed_label(
    model: cq.Workplane,
    *,
    text: str,
    x: float,
    y: float,
    base_height: float,
    text_size: float,
    emboss_height: float,
) -> cq.Workplane:
    """Union centered embossed text onto the top surface of a model."""
    if not text.strip():
        raise ValueError("text cannot be empty")

    if base_height <= 0:
        raise ValueError("base_height must be greater than zero")

    if text_size <= 0:
        raise ValueError("text_size must be greater than zero")

    if emboss_height <= 0:
        raise ValueError("emboss_height must be greater than zero")

    label = (
        cq.Workplane("XY")
        .workplane(offset=base_height / 2)
        .center(
            x,
            y,
        )
        .text(
            text,
            text_size,
            emboss_height,
            halign="center",
            valign="center",
        )
    )

    return model.union(label)


# The cutter starts this far above the face, so the cut leaves no skin.
_CUTTER_OVERSHOOT_MM = 0.1
# Less removed volume than this means the cutter missed the part.
_NO_CUT_VOLUME_MM3 = 1e-6


def add_engraved_label(
    model: cq.Workplane,
    *,
    text: str,
    x: float,
    y: float,
    base_height: float,
    text_size: float,
    engrave_depth: float,
) -> cq.Workplane:
    """Cut centered text into the top surface of a model, engrave_depth deep,
    leaving the surface flat. The depth must stay inside base_height, and the
    top surface must be at base_height / 2. A cut that removes nothing, seals
    a hollow or frees a loose piece is rejected."""
    if not text.strip():
        raise ValueError("text cannot be empty")

    if base_height <= 0:
        raise ValueError("base_height must be greater than zero")

    if text_size <= 0:
        raise ValueError("text_size must be greater than zero")

    if engrave_depth <= 0:
        raise ValueError("engrave_depth must be greater than zero")

    if engrave_depth >= base_height:
        raise ValueError("engrave_depth must be less than base_height")

    cutter = (
        cq.Workplane("XY")
        .workplane(offset=base_height / 2 - engrave_depth)
        .center(
            x,
            y,
        )
        .text(
            text,
            text_size,
            engrave_depth + _CUTTER_OVERSHOOT_MM,
            halign="center",
            valign="center",
        )
    )

    result = model.cut(cutter)
    _require_open_cut(model.findSolid(), workplane_shape(result))

    return result


def _require_open_cut(before: cq.Shape, after: cq.Shape) -> None:
    """Reject an engraving that would not show as lettering in the face."""
    if before.Volume() - after.Volume() <= _NO_CUT_VOLUME_MM3:
        raise ValueError(
            "engraved text removed nothing; check x, y and that the top "
            "surface is at base_height / 2"
        )

    # Every sealed hollow and every loose piece adds a shell.
    if len(after.Shells()) > len(before.Shells()):
        raise ValueError(
            "engraved text sealed a hollow or freed a loose piece; check that "
            "the top surface is at base_height / 2"
        )
