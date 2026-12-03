"""zcad-validation cable-clip template, check, build and trial: a clip that cables snap into, and
the record of printing it."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from zcad_core.cli._common import (
    add_compensation_profile_argument,
    add_joint_profile_argument,
    emit,
)
from zcad_core.exporters import ExportRequest, export_parts
from zcad_core.features.cable_clip import (
    CABLE_CLIP_RECORD,
    CableClip,
    build_cable_clip,
    require_fits_bed,
    write_cable_clip_record,
)
from zcad_core.features.cable_clip_file import (
    cable_clip_template,
    inspect_cable_clip_file,
)
from zcad_core.features.cable_clip_trial import (
    cable_clip_verification,
    complete_cable_clip_trial,
    start_cable_clip_trial,
)
from zcad_core.features.enclosure_trial import EnclosureTrialDisposition
from zcad_core.printing import SliceError, slice_models
from zcad_core.profiles import load_compensation_profile, load_printer_profile

DEFAULT_PRINTER_PROFILE = Path("profiles/printers/bambu-lab-a1-mini.json")
DEFAULT_SLICER_PROFILE = Path(
    "profiles/slicers/bambu-studio-a1-mini-petg-validation.json"
)


def _template(args: argparse.Namespace) -> int:
    """Print a valid example clip file to copy and edit, or write it."""

    template = cable_clip_template()

    if args.output is None:
        emit(template)

        return 0

    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite {args.output}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(template, indent=2) + "\n", encoding="utf-8")
    emit({"written": str(args.output)})

    return 0


def _side_shortfall(args: argparse.Namespace) -> float | None:
    """The measured side-gap shortfall of the compensation profile, if one was given."""

    if args.compensation_profile is None:
        return None

    return load_compensation_profile(args.compensation_profile).mean(
        "side_gap_shortfall_mm"
    )


def _summary(clip: CableClip) -> dict[str, Any]:
    return {
        "size_mm": [round(value, 3) for value in clip.size_mm],
        "clearance_per_side_mm": round(clip.clearance_mm, 3),
        "clearance_from": clip.clearance_from,
        "rings": [ring.to_dict() for ring in clip.rings],
        "ears": [ear.to_dict() for ear in clip.ears],
        "checks": clip.checks,
    }


def _check(args: argparse.Namespace) -> int:
    """Check a clip file, then try the build; exits 1 if it cannot be built."""

    profile = load_printer_profile(args.printer_profile)
    report, spec = inspect_cable_clip_file(args.file)
    errors = list(report.errors)
    clip: dict[str, Any] | None = None

    if spec is not None:
        try:
            built = build_cable_clip(
                spec, profile, side_shortfall_mm=_side_shortfall(args)
            )
            require_fits_bed(built, profile)
        except ValueError as error:
            errors.append(str(error))
        else:
            failed = sorted(name for name, ok in built.checks.items() if not ok)
            errors.extend(f"check failed: {name}" for name in failed)
            clip = _summary(built)

    emit(
        {
            "file": str(args.file),
            "valid": not errors,
            "errors": errors,
            "warnings": list(report.warnings),
            "clip": clip,
        }
    )

    return 0 if not errors else 1


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _slice(
    name: str,
    files: dict[str, dict[str, Any]],
    record: Path,
    slicer_profile: Path,
    copies: int,
) -> dict[str, Any]:
    """Slice the clip onto one plate, as it prints, and open the first trial of what was sliced."""

    try:
        sliced = slice_models(
            [Path(entry["stl_path"]) for entry in files.values()] * copies,
            record.parent / "slice",
            slicer_profile_path=slicer_profile,
            summary_fields={
                "design_name": name,
                "build_record_sha256": _sha256(record),
                "copies": copies,
            },
        )
    except SliceError as error:
        raise ValueError(str(error)) from error

    summary = sliced.summary

    return {
        "copies": copies,
        "gcode": str(sliced.gcode_path),
        "estimated_print_minutes": round(summary["estimated_print_time_seconds"] / 60),
        "filament_used_g": round(summary["filament_used_g"], 1),
        "slicer_warning": summary["slicer_warning"],
        "trial": str(start_cable_clip_trial(record)),
    }


def _build(args: argparse.Namespace) -> int:
    """Build, validate, and export a clip, with its record."""

    if args.copies < 1:
        raise ValueError("--copies must be 1 or more")

    if args.copies > 1 and not args.slice:
        raise ValueError("--copies says how many go on the sliced plate; add --slice")

    profile = load_printer_profile(args.printer_profile)
    report, spec = inspect_cable_clip_file(args.clip_file)

    if not report.valid or spec is None:
        raise ValueError("The clip cannot be built:\n- " + "\n- ".join(report.errors))

    clip = build_cable_clip(spec, profile, side_shortfall_mm=_side_shortfall(args))
    require_fits_bed(clip, profile)

    if not clip.passed:
        failed = sorted(name for name, ok in clip.checks.items() if not ok)
        raise ValueError(f"The clip fails its checks: {failed}")

    name = spec.identifier.lower().replace("_", "-")
    result = export_parts(
        ExportRequest(
            design_name=name,
            design_type="cable-clip",
            parts={"clip": clip.body},
            output_directory=args.output_directory,
            repository_root=Path.cwd(),
            printer_profile=profile,
            parameters={
                "cables": {
                    cable.name: cable.diameter_mm for cable in spec.cables
                },
                "mount": spec.mount,
                "clip_file_sha256": spec.file_sha256,
            },
            build_record_name=CABLE_CLIP_RECORD,
        )
    )
    files: dict[str, dict[str, Any]] = {
        exported.part_name: {
            "step_path": str(exported.step_path),
            "stl_path": str(exported.stl_path),
            "stl_sha256": _sha256(exported.stl_path),
            "bounds_mm": list(exported.bounds_mm),
        }
        for exported in result.parts
    }
    record = write_cable_clip_record(clip, files, args.output_directory)
    payload: dict[str, Any] = {
        "design_name": name,
        **_summary(clip),
        "warnings": list(report.warnings),
        "tolerance_status": clip.tolerance_status,
        "verified": False,
        "validation_status": (result.validation_report or {}).get("evaluated_status"),
        "build_record": str(record),
        "parts": files,
    }

    if args.slice:
        payload["print"] = _slice(name, files, record, args.slicer_profile, args.copies)

    emit(payload)

    return 0


def _trial_start(args: argparse.Namespace) -> int:
    trial = start_cable_clip_trial(args.build_record)
    emit(
        {
            "trial": str(trial),
            "observations": str(trial / "observations.json"),
            "measurements": str(trial / "measurements.json"),
            "use": str(trial / "use.json"),
        }
    )

    return 0


def _trial_complete(args: argparse.Namespace) -> int:
    record = complete_cable_clip_trial(
        args.trial_directory,
        disposition=EnclosureTrialDisposition(args.disposition),
        material_profile_id=args.material_profile,
        notes=args.notes,
    )
    emit(
        {
            "trial_record": str(record),
            "passed": json.loads(record.read_text(encoding="utf-8"))["passed"],
            "verification": cable_clip_verification(
                args.trial_directory.parent.parent / CABLE_CLIP_RECORD
            ),
        }
    )

    return 0


def _trial_status(args: argparse.Namespace) -> int:
    emit(cable_clip_verification(args.build_record))

    return 0


def register(
    subcommands: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    """Add the cable-clip commands to the zcad-validation parser."""

    clip = subcommands.add_parser(
        "cable-clip", help="build a clip that measured cables snap into"
    )
    commands = clip.add_subparsers(dest="cable_clip_command", required=True)
    template = commands.add_parser(
        "template", help="print a valid example clip file to edit"
    )
    template.add_argument(
        "--output", type=Path, help="write the example here instead of printing it"
    )
    template.set_defaults(handler=_template)
    check = commands.add_parser(
        "check", help="check a clip file; exits 1 if it cannot be built"
    )
    check.add_argument("file", type=Path)
    check.add_argument("--printer-profile", type=Path, default=DEFAULT_PRINTER_PROFILE)
    add_compensation_profile_argument(check)
    add_joint_profile_argument(check)
    check.set_defaults(handler=_check)
    build = commands.add_parser("build", help="build, validate, and export a clip")
    build.add_argument("--clip-file", required=True, type=Path)
    build.add_argument("--output-directory", required=True, type=Path)
    build.add_argument("--printer-profile", type=Path, default=DEFAULT_PRINTER_PROFILE)
    build.add_argument(
        "--slice",
        action="store_true",
        help="slice the clip with Bambu Studio and open the first trial",
    )
    build.add_argument("--slicer-profile", type=Path, default=DEFAULT_SLICER_PROFILE)
    build.add_argument(
        "--copies",
        type=int,
        default=1,
        help="how many of the clip go on the sliced plate",
    )
    add_compensation_profile_argument(build)
    add_joint_profile_argument(build)
    build.set_defaults(handler=_build)

    trial = commands.add_parser(
        "trial", help="record a print of a clip and how it took the cable"
    )
    trial_commands = trial.add_subparsers(dest="trial_command", required=True)
    trial_start = trial_commands.add_parser(
        "start",
        help="write the next trial's observation, measurement and use templates",
    )
    trial_start.add_argument("--build-record", required=True, type=Path)
    trial_start.set_defaults(handler=_trial_start)
    trial_complete = trial_commands.add_parser(
        "complete", help="validate a filled-in trial and write its record"
    )
    trial_complete.add_argument("--trial-directory", required=True, type=Path)
    trial_complete.add_argument(
        "--disposition",
        required=True,
        choices=[disposition.value for disposition in EnclosureTrialDisposition],
    )
    trial_complete.add_argument("--material-profile", default="petg")
    trial_complete.add_argument("--notes", default="")
    trial_complete.set_defaults(handler=_trial_complete)
    trial_status = trial_commands.add_parser(
        "status",
        help="whether a build is verified: two passing trials of that build record",
    )
    trial_status.add_argument("--build-record", required=True, type=Path)
    trial_status.set_defaults(handler=_trial_status)
