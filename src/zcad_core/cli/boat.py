"""zcad-validation boat: build a benchmark boat and record a print of it.

See :mod:`zcad_core.features.benchmark_boat` for what it measures, and
:mod:`zcad_core.features.benchmark_boat_trial` for which of its readings the
compensation profile pools.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import cadquery as cq

from zcad_core.cli._common import emit
from zcad_core.cli.slice_check import rebuild_recipe, write_print_copies
from zcad_core.features.benchmark_boat import (
    BUILD_RECORD,
    CATALOGUE,
    boat_checks,
    build_boat,
    write_boat_record,
)
from zcad_core.features.benchmark_boat_trial import (
    complete_boat_trial,
    start_boat_trial,
)
from zcad_core.features.calibration_coupon import sha256
from zcad_core.geometry.cadquery_support import workplane_shape
from zcad_core.hardware import get_fastener
from zcad_core.printing import SliceError, slice_models
from zcad_core.profiles import load_printer_profile

DEFAULT_PRINTER_PROFILE = Path("profiles/printers/bambu-lab-a1-mini.json")
DEFAULT_SLICER_PROFILE = Path(
    "profiles/slicers/bambu-studio-a1-mini-petg-validation.json"
)


def _slice(
    args: argparse.Namespace, models: dict[str, str], record: Path, stl: Path
) -> dict[str, object]:
    try:
        sliced = slice_models(
            [Path(path) for path in models.values()],
            args.output_directory / "slice",
            slicer_profile_path=args.slicer_profile,
            summary_fields={
                "design_name": args.name,
                "build_record_sha256": sha256(record),
                "rebuild": rebuild_recipe(getattr(args, "argv", None), {"boat": stl}),
            },
        )
    except SliceError as error:
        raise ValueError(str(error)) from error

    summary = sliced.summary

    return {
        "gcode": str(sliced.gcode_path),
        "estimated_print_minutes": round(summary["estimated_print_time_seconds"] / 60),
        "filament_used_g": round(summary["filament_used_g"], 1),
        "slicer_warning": summary["slicer_warning"],
    }


def _boat_build(args: argparse.Namespace) -> int:
    """Build the boat, write its record, and slice it if asked."""

    if (args.output_directory / BUILD_RECORD).exists():
        raise FileExistsError(
            f"A boat is already built in {args.output_directory}; build the next "
            "one in its own folder"
        )

    printer_profile = load_printer_profile(args.printer_profile)
    boat = build_boat(get_fastener(args.fastener))
    checks = boat_checks(
        boat,
        printer_profile.get("build_volume_mm"),
        printer_profile.get("minimums_mm"),
    )
    failed = sorted(name for name, check in checks.items() if not check["passed"])

    if failed:
        raise ValueError(f"The boat fails its checks: {', '.join(failed)}")

    args.output_directory.mkdir(parents=True, exist_ok=True)
    stl = args.output_directory / f"{args.name}.stl"
    step = args.output_directory / f"{args.name}.step"
    shape = workplane_shape(boat.solid)
    cq.exporters.export(shape, str(stl))
    cq.exporters.export(shape, str(step))
    record = write_boat_record(
        boat,
        name=args.name,
        stl_path=stl,
        step_path=step,
        output_directory=args.output_directory,
        printer_profile_id=str(printer_profile["profile_id"]),
        checks=checks,
    )
    payload: dict[str, object] = {
        "build_record": str(record),
        "catalogue": CATALOGUE,
        "parts": {"boat": {"stl": str(stl), "step": str(step)}},
        "size_mm": [round(value, 1) for value in boat.size_mm],
        "size_with_stub_mm": [round(value, 1) for value in boat.size_with_stub_mm],
        "features": len(boat.features),
        "checks": checks,
    }
    # It prints as built: keel on the bed, with its stub.
    shapes = {"boat": shape}

    if args.print_copies and not args.slice:
        payload["print_copies"] = write_print_copies(
            args.output_directory / "print", args.name, shapes
        )

    if args.slice:
        models = write_print_copies(args.output_directory / "print", args.name, shapes)
        payload["print"] = _slice(args, models, record, stl)
        payload["trial"] = str(start_boat_trial(record))

    emit(payload)

    return 0


def _boat_trial_start(args: argparse.Namespace) -> int:
    trial = start_boat_trial(args.build_record)
    emit(
        {
            "trial": str(trial),
            "observations": str(trial / "observations.json"),
            "measurements": str(trial / "measurements.json"),
        }
    )

    return 0


def _boat_trial_complete(args: argparse.Namespace) -> int:
    record = complete_boat_trial(
        args.trial_directory,
        material_profile_id=args.material_profile,
        notes=args.notes,
    )
    emit({"trial_record": str(record)})

    return 0


def register(
    subcommands: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    """Add the boat commands to the zcad-validation parser."""

    boat = subcommands.add_parser(
        "boat", help="build a benchmark boat, the calibration coupon as a tug"
    )
    commands = boat.add_subparsers(dest="subcommand", required=True)
    build = commands.add_parser(
        "build", help="build a benchmark boat and write its record"
    )
    build.add_argument("--output-directory", required=True, type=Path)
    build.add_argument("--name", default="benchmark-boat")
    build.add_argument(
        "--fastener",
        default="M3",
        help="whose screw hole and insert pocket the funnels and portholes are",
    )
    build.add_argument("--printer-profile", type=Path, default=DEFAULT_PRINTER_PROFILE)
    build.add_argument(
        "--slice",
        action="store_true",
        help=(
            "also slice it with Bambu Studio, in <output-directory>/slice, and "
            "open the first trial"
        ),
    )
    build.add_argument(
        "--print-copies",
        action="store_true",
        help=(
            "write the STL the slicer would be given, in <output-directory>/print, "
            "without slicing; slice check --rebuild uses it"
        ),
    )
    build.add_argument("--slicer-profile", type=Path, default=DEFAULT_SLICER_PROFILE)
    build.set_defaults(handler=_boat_build)
    trial = commands.add_parser("trial", help="record a print of a built boat")
    trial_commands = trial.add_subparsers(dest="trial_command", required=True)
    start = trial_commands.add_parser(
        "start", help="write the next trial's observation and measurement templates"
    )
    start.add_argument("--build-record", required=True, type=Path)
    start.set_defaults(handler=_boat_trial_start)
    complete = trial_commands.add_parser(
        "complete", help="validate a filled-in trial and write its record"
    )
    complete.add_argument("--trial-directory", required=True, type=Path)
    complete.add_argument("--material-profile", default="petg")
    complete.add_argument("--notes", default="")
    complete.set_defaults(handler=_boat_trial_complete)
