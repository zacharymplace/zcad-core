"""The benchmark boat: the coupon's sizes on a tug, its checks and its record."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import cadquery as cq
import pytest

from zcad_core.cli import main
from zcad_core.features.benchmark_boat import (
    BEAM_MM,
    BOX_POCKET_DEPTH_MM,
    BOX_TOP_MM,
    BUILD_RECORD,
    BULWARK_MM,
    CATALOGUE,
    CATALOGUE_SIZE_MM,
    DECK_MM,
    FONTS,
    FUNNEL_BORE_DEPTH_MM,
    HEIGHT_MM,
    HORIZONTAL_HOLE_FIGURE,
    HOUSE_WALL_MM,
    HOUSE_X_MM,
    LENGTH_MM,
    SCUPPER_SPAN_MM,
    SHEER_MM,
    STAMP_DEPTH_MM,
    STEM_ANGLE_DEG,
    STUB_MM,
    STUB_TONGUE_Y_MM,
    Boat,
    boat_checks,
    boat_features,
    build_boat,
    catalogue_lines,
    datums,
    face_path,
    hull_face_angles_deg,
    marks,
    stub_extent_mm,
    stub_post_x_mm,
)
from zcad_core.features.calibration_coupon import (
    HOLE,
    POCKET,
    POCKET_LENGTH_MM,
    POCKET_WIDTHS_MM,
    SLOT,
    SLOT_HEIGHTS_MM,
    TONGUE_LENGTH_MM,
    TONGUE_STOP_MM,
    TONGUE_STRAINS,
    TONGUE_THICKNESS_MM,
    TONGUE_WIDTH_MM,
    build_coupon,
    tongue_deflection_mm,
)
from zcad_core.features.mounts import PROVISIONAL_STRAIN_LIMIT, flexure_for
from zcad_core.geometry.cadquery_support import workplane_shape
from zcad_core.geometry.intersection import intersection_volume
from zcad_core.hardware import FastenerSpec, get_fastener

PRINTER = (
    Path(__file__).resolve().parents[2] / "profiles/printers/bambu-lab-a1-mini.json"
)
BED: dict[str, float] = {"x": 180.0, "y": 180.0, "z": 180.0}
# A probe this far inside a feature's modelled size finds no plastic; this far
# outside it, it finds the feature's wall.
INSIDE_MM = 0.02
OUTSIDE_MM = 0.1


@pytest.fixture(scope="module")
def boat() -> Boat:
    return build_boat(get_fastener("M3"))


def plastic(boat: Boat, probe: cq.Shape) -> float:
    return intersection_volume(workplane_shape(boat.solid), probe)


def box(
    x: tuple[float, float], y: tuple[float, float], z: tuple[float, float]
) -> cq.Solid:
    return cq.Solid.makeBox(
        x[1] - x[0], y[1] - y[0], z[1] - z[0], pnt=cq.Vector(x[0], y[0], z[0])
    )


def named(boat: Boat, prefix: str) -> list[float]:
    return [f.nominal_mm for f in boat.features if f.name.startswith(prefix)]


def test_its_measured_sizes_are_the_coupons_own(boat: Boat) -> None:
    m3 = get_fastener("M3")
    coupon = build_coupon(m3)
    holes = {f.nominal_mm for f in coupon.features if f.kind == HOLE}
    pockets = {f.nominal_mm for f in coupon.features if f.kind == POCKET}
    slots = [f.nominal_mm for f in coupon.features if f.kind == SLOT]

    assert named(boat, "funnel_") == [
        m3.clearance_hole_mm,
        m3.heat_set_insert_diameter_mm,
    ]
    assert named(boat, "porthole_") == named(boat, "funnel_")
    assert set(named(boat, "funnel_")) == holes
    assert named(boat, "cargo_pocket") == [POCKET_WIDTHS_MM[1]]
    assert set(named(boat, "cargo_pocket")) <= pockets
    assert named(boat, "scupper_port") == slots == list(SLOT_HEIGHTS_MM)
    assert named(boat, "scupper_starboard") == slots


def test_only_what_the_coupon_also_measures_feeds_a_figure(boat: Boat) -> None:
    feeds = {f.name: f.figure for f in boat.features if not f.recorded_only}
    held = {f.figure for f in boat.features if f.recorded_only}

    assert feeds == {
        "funnel_port_bore_diameter_mm": "hole_shortfall_mm",
        "funnel_starboard_bore_diameter_mm": "hole_shortfall_mm",
        "cargo_pocket_width_mm": "side_gap_shortfall_mm",
    }
    # The portholes lie on their sides and the scuppers span less than the
    # coupon's slots, so neither is pooled with the coupon's readings.
    assert held == {HORIZONTAL_HOLE_FIGURE, "vertical_play_shortfall_mm"}
    assert SCUPPER_SPAN_MM < 8.0


def test_a_fastener_with_no_insert_is_refused() -> None:
    bare = FastenerSpec("M3-bare", 3.0, 3.4, 2.5)

    with pytest.raises(ValueError, match="no heat-set insert"):
        boat_features(bare)


def test_each_funnel_is_bored_to_its_size_and_its_depth(boat: Boat) -> None:
    for feature in (f for f in boat.features if f.name.startswith("funnel_")):
        radius = feature.nominal_mm / 2
        floor = HEIGHT_MM - FUNNEL_BORE_DEPTH_MM
        mouth = cq.Vector(feature.x_mm, feature.y_mm, floor + INSIDE_MM)
        clear = cq.Solid.makeCylinder(radius - INSIDE_MM, FUNNEL_BORE_DEPTH_MM, mouth)
        wall = cq.Solid.makeCylinder(radius + OUTSIDE_MM, FUNNEL_BORE_DEPTH_MM, mouth)
        below = cq.Solid.makeCylinder(
            radius - INSIDE_MM, 0.5, cq.Vector(feature.x_mm, feature.y_mm, floor - 0.6)
        )

        assert plastic(boat, clear) == 0.0, feature.name
        assert plastic(boat, wall) > 0.0, feature.name
        assert plastic(boat, below) == pytest.approx(below.Volume()), feature.name


def test_each_porthole_is_open_through_the_aft_wall_on_its_side(boat: Boat) -> None:
    for feature in (f for f in boat.features if f.name.startswith("porthole_")):
        radius = feature.nominal_mm / 2
        start = cq.Vector(HOUSE_X_MM[0] - 0.5, feature.y_mm, feature.z_mm)
        along = cq.Vector(1.0, 0.0, 0.0)
        clear = cq.Solid.makeCylinder(
            radius - INSIDE_MM, HOUSE_WALL_MM + 1.0, start, along
        )
        wall = cq.Solid.makeCylinder(
            radius + OUTSIDE_MM, HOUSE_WALL_MM + 1.0, start, along
        )

        assert plastic(boat, clear) == 0.0, feature.name
        assert plastic(boat, wall) > 0.0, feature.name


def test_the_cargo_pocket_is_its_width_and_leaves_a_floor(boat: Boat) -> None:
    (pocket,) = (f for f in boat.features if f.kind == POCKET)
    half, along = pocket.nominal_mm / 2, POCKET_LENGTH_MM / 2 - INSIDE_MM
    x = (pocket.x_mm - along, pocket.x_mm + along)
    floor = BOX_TOP_MM - BOX_POCKET_DEPTH_MM
    clear = box(
        x, (-half + INSIDE_MM, half - INSIDE_MM), (floor + INSIDE_MM, BOX_TOP_MM)
    )
    wide = box(
        x, (-half - OUTSIDE_MM, half + OUTSIDE_MM), (floor + INSIDE_MM, BOX_TOP_MM)
    )
    under = box(x, (-half, half), (DECK_MM, floor - INSIDE_MM))

    assert plastic(boat, clear) == 0.0
    assert plastic(boat, wide) > 0.0
    assert plastic(boat, under) == pytest.approx(under.Volume())


def test_each_scupper_is_open_to_its_height_under_the_bulwark(boat: Boat) -> None:
    for feature in (f for f in boat.features if f.kind == SLOT):
        side = 1.0 if feature.y_mm > 0 else -1.0
        half = SCUPPER_SPAN_MM / 2 - INSIDE_MM
        x = (feature.x_mm - half, feature.x_mm + half)
        # Through the bulwark, from inside the well to outside the hull.
        inside, outside = feature.y_mm - side * 2 * BULWARK_MM, feature.y_mm + side
        y = (min(inside, outside), max(inside, outside))
        clear = box(
            x, y, (DECK_MM + INSIDE_MM, DECK_MM + feature.nominal_mm - INSIDE_MM)
        )
        roof = box(
            x,
            y,
            (DECK_MM + feature.nominal_mm + INSIDE_MM, SHEER_MM - INSIDE_MM),
        )

        assert plastic(boat, clear) == 0.0, feature.name
        assert plastic(boat, roof) > 0.0, feature.name


def test_the_stubs_tongue_swings_exactly_its_strain_before_its_stop(boat: Boat) -> None:
    deflection = tongue_deflection_mm(boat.tongue_strain)
    post_aft, post_forward = stub_post_x_mm()
    y = (
        STUB_TONGUE_Y_MM - TONGUE_WIDTH_MM / 2 + INSIDE_MM,
        STUB_TONGUE_Y_MM + TONGUE_WIDTH_MM / 2 - INSIDE_MM,
    )
    z = (STUB_MM + INSIDE_MM, STUB_MM + TONGUE_LENGTH_MM - INSIDE_MM)
    post = box((post_aft + INSIDE_MM, post_forward - INSIDE_MM), y, z)
    gap = box((post_aft - deflection + INSIDE_MM, post_aft - INSIDE_MM), y, z)
    stop = box(
        (
            post_aft - deflection - TONGUE_STOP_MM + INSIDE_MM,
            post_aft - deflection - INSIDE_MM,
        ),
        y,
        z,
    )

    assert boat.tongue_strain == PROVISIONAL_STRAIN_LIMIT.value
    assert boat.tongue_strain in TONGUE_STRAINS
    assert flexure_for(
        deflection, TONGUE_LENGTH_MM, TONGUE_THICKNESS_MM
    ).strain == pytest.approx(boat.tongue_strain)
    assert post_forward - post_aft == TONGUE_THICKNESS_MM
    assert plastic(boat, post) == pytest.approx(post.Volume())
    assert plastic(boat, gap) == 0.0
    assert plastic(boat, stop) == pytest.approx(stop.Volume())


def test_it_is_the_envelope_its_keel_states_once_the_stub_is_off(boat: Boat) -> None:
    assert boat.size_mm == pytest.approx((LENGTH_MM, BEAM_MM, HEIGHT_MM), abs=0.01)
    assert catalogue_lines() == (CATALOGUE, "60 · 30 · 48")
    forward, aft = stub_extent_mm()

    assert aft < -LENGTH_MM / 2 < forward
    assert boat.size_with_stub_mm[0] == pytest.approx(LENGTH_MM / 2 - aft, abs=0.01)
    assert boat.size_with_stub_mm[1:] == pytest.approx(boat.size_mm[1:], abs=0.01)


def test_the_keel_is_stamped_no_deeper_than_its_stamp(boat: Boat) -> None:
    # Under the catalogue line, a slab one stamp deep has lost some plastic, and
    # the slab above it none.
    x, y = (-18.0, 6.0), (-6.0, 6.0)
    stamped = box(x, y, (0.0, STAMP_DEPTH_MM))
    above = box(x, y, (STAMP_DEPTH_MM + INSIDE_MM, 2 * STAMP_DEPTH_MM))

    assert 0.5 * stamped.Volume() < plastic(boat, stamped) < 0.99 * stamped.Volume()
    assert plastic(boat, above) == pytest.approx(above.Volume())


def test_no_hull_face_overhangs_more_than_the_stem() -> None:
    angles = hull_face_angles_deg()

    assert min(angles) >= STEM_ANGLE_DEG
    assert max(angles) < 90.0


def test_the_crosses_diagonals_are_equal() -> None:
    distances = datums()

    assert distances["diagonal_fore_port_to_aft_starboard_mm"] == pytest.approx(
        distances["diagonal_fore_starboard_to_aft_port_mm"]
    )
    assert distances["cross_fore_port_to_fore_starboard_mm"] == 14.0
    assert distances["cross_aft_port_to_aft_starboard_mm"] == 18.4


def test_the_faces_ship_with_their_licences() -> None:
    for mark in marks():
        assert face_path(mark["face"]).is_file()

    licences = sorted(path.name for path in FONTS.glob("*-OFL.txt"))

    assert licences == ["AlfaSlabOne-OFL.txt", "CourierPrime-OFL.txt"]
    assert all(
        "SIL Open Font License" in (FONTS / name).read_text("utf-8")
        for name in licences
    )


def test_the_boat_passes_its_checks_and_says_why_it_would_not(boat: Boat) -> None:
    least = {"text_size": 3.0, "emboss_height": 0.4}
    checks = boat_checks(boat, BED, least)

    assert all(check["passed"] for check in checks.values()), checks
    assert not boat_checks(boat, {"x": 60.0, "y": 60.0, "z": 60.0})["fits_bed"][
        "passed"
    ]
    coarse = boat_checks(
        boat, BED, {"text_size": CATALOGUE_SIZE_MM, "emboss_height": 0.4}
    )
    assert not coarse["marks_printable"]["passed"]
    shallow = boat_checks(boat, BED, {"text_size": 3.0, "emboss_height": 0.6})
    assert not shallow["marks_printable"]["passed"]
    # An M5's funnels, were it built, would run into each other.
    wide = replace(
        boat,
        features=tuple(
            replace(f, nominal_mm=f.nominal_mm + 2.0)
            if f.name.startswith("funnel_")
            else f
            for f in boat.features
        ),
    )
    assert not boat_checks(wide, BED)["funnels_apart"]["passed"]


def test_the_build_writes_its_record_and_will_not_build_over_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    output = tmp_path / "evidence" / "boats" / "b1"
    command = [
        "boat",
        "build",
        "--output-directory",
        str(output),
        "--printer-profile",
        str(PRINTER),
        "--print-copies",
    ]

    assert main(command) == 0

    record = json.loads((output / BUILD_RECORD).read_text("utf-8"))

    assert record["catalogue"] == CATALOGUE
    assert record["hole_compensation_mm"] == 0.0
    assert record["size_mm"] == [60.0, 30.0, 48.0]
    assert len(record["features"]) == 11
    assert record["tongue"]["modelled_strain"] == record["tongue"]["strain"]
    assert {face["licence"] for face in record["faces"]} == {
        "SIL Open Font License 1.1"
    }
    assert record["references"][0]["licence"] == "CC0 1.0"
    assert all(check["passed"] for check in record["checks"].values())
    assert (output / "benchmark-boat.stl").is_file()
    assert (output / "benchmark-boat.step").is_file()
    assert (output / "print" / "benchmark-boat-boat.stl").is_file()
    capsys.readouterr()

    assert main(command) == 1
    assert "already built" in capsys.readouterr().err
