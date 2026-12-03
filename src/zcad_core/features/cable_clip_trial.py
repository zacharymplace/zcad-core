"""Trials for cable clips: what was printed, how it took the real cable, and what the arm did.

``cable-clip build`` writes a build record (``cable-clip.json``). A trial records one print of
exactly those parts, as a holder's does:

1. :func:`start_cable_clip_trial` writes ``trials/trial-NNN/`` with ``observations.json``,
   ``measurements.json``, and ``use.json`` for how it was used: what it was fixed to, how many
   times a cable was snapped in and out, and whether an arm whitened or cracked.
2. Fill them in after printing it and using it with the real cable.
3. :func:`complete_cable_clip_trial` validates them and writes ``cable-clip-trial.json``. A
   completed trial is never overwritten.

:func:`cable_clip_verification` says whether a build is verified: two passing trials of that exact
build record.

The arm's reading is why a clip is worth printing early. The strain limit every flexure here is
held to is provisional, and a clip's arm is the shortest test of it: the record sets the strain the
model predicted beside the snaps the arm took, so a whitened arm says something about the limit.
The engine states no limit for any reading.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from zcad_core.features.enclosure_trial import (
    MEASUREMENTS,
    OBSERVATIONS,
    EnclosureTrialDisposition,
    _measurements,
    _observations,
    _read,
    sha256,
)

CABLE_CLIP_TRIAL_SCHEMA_VERSION = "1.0.0"
CABLE_CLIP_BUILD_RECORD = "cable-clip.json"
CABLE_CLIP_TRIAL_RECORD = "cable-clip-trial.json"
USE = "use.json"
MINIMUM_TRIALS_TO_VERIFY = 2

NO_LIMIT = (
    "The engine states no limit for any reading here: it records what was measured and seen, and "
    "says nothing about how hard a cable is held or what a mount bears."
)
_GUIDANCE = {
    "printed_cleanly": (
        "The clip came off the bed whole, stood through the print without leaning, and its "
        "arms and teardrop holes are clean"
    ),
    "cable_snaps_in": "Each cable pushes in by thumb, past the lips, with a click or a clear give",
    "cable_stays_in": "Each cable stays in when the clip is turned over and shaken",
    "cable_slides": "Each cable slides along its ring by hand, without catching",
    "cable_comes_out": "Each cable pulls out by hand without marking it or breaking an arm",
    "arms_unmarked": (
        "After ten snaps in and out, no arm has whitened at its root, cracked, or stayed spread"
    ),
    "screws_seat_flush": "Each screw's head sinks flush in its countersink",
    "pad_holds": "The pad or tape holds the plate flat to what it is stuck to",
}
_MOUNT_CHECKS = {"screws": "screws_seat_flush", "flat": "pad_holds"}


def cable_clip_checks(*, mount: str) -> list[str]:
    """The checks a trial asks of a clip: the same for each, and its mount's own."""

    return [
        "printed_cleanly",
        "cable_snaps_in",
        "cable_stays_in",
        "cable_slides",
        "cable_comes_out",
        "arms_unmarked",
        _MOUNT_CHECKS[mount],
    ]


def check_guidance(name: str) -> str:
    """What to do and look for in one check."""

    return _GUIDANCE[name]


def start_cable_clip_trial(build_record_path: Path) -> Path:
    """Write the next trial's observation, measurement and use templates."""

    build = _read(build_record_path)
    trials = build_record_path.parent / "trials"
    number = 1

    while (trials / f"trial-{number:03d}").exists():
        number += 1

    trial = trials / f"trial-{number:03d}"
    trial.mkdir(parents=True)
    observations = {
        check: {"result": "pending", "guidance": check_guidance(check), "notes": ""}
        for check in build["checks"]
    }
    measurements = {
        name: {"nominal_mm": nominal, "value_mm": None, "notes": ""}
        for name, nominal in build["nominal_measurements_mm"].items()
    }
    use = {
        "not_a_limit": NO_LIMIT,
        "guidance": (
            "mounted_on: what the clip was fixed to and how; snaps_counted: how many times a "
            "cable was snapped in and out; arm_whitened_or_cracked: whether any arm whitened, "
            "cracked or stayed spread; first_mark_at_snap: the snap at which it first showed. "
            "Leave a reading blank when it was not taken."
        ),
        "mounted_on": None,
        "snaps_counted": None,
        "arm_whitened_or_cracked": None,
        "first_mark_at_snap": None,
        "notes": "",
    }

    for name, content in (
        (OBSERVATIONS, observations),
        (MEASUREMENTS, measurements),
        (USE, use),
    ):
        (trial / name).write_text(
            json.dumps(content, indent=2) + "\n", encoding="utf-8"
        )

    return trial


def _whole(entry: dict[str, Any], name: str) -> int | None:
    value = entry.get(name)

    if value is None:
        return None

    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{USE}: {name} must be a whole number from 1")

    return value


def use_readings(trial: Path, build: dict[str, Any]) -> dict[str, Any] | None:
    """The trial's use readings, validated, beside the strain each arm was predicted to take;
    ``None`` when none was taken."""

    path = trial / USE
    entry = _read(path) if path.is_file() else {}
    mounted = entry.get("mounted_on")

    if mounted is not None and (not isinstance(mounted, str) or not mounted.strip()):
        raise ValueError(f"{USE}: mounted_on must say what the clip was fixed to")

    marked = entry.get("arm_whitened_or_cracked")

    if marked is not None and not isinstance(marked, bool):
        raise TypeError(f"{USE}: arm_whitened_or_cracked must be true or false")

    snaps = _whole(entry, "snaps_counted")
    first_mark = _whole(entry, "first_mark_at_snap")

    if first_mark is not None and marked is not True:
        raise ValueError(
            f"{USE}: first_mark_at_snap needs arm_whitened_or_cracked to be true"
        )

    if first_mark is not None and snaps is not None and first_mark > snaps:
        raise ValueError(f"{USE}: first_mark_at_snap is past snaps_counted")

    readings = {
        "mounted_on": mounted.strip() if isinstance(mounted, str) else None,
        "snaps_counted": snaps,
        "arm_whitened_or_cracked": marked,
        "first_mark_at_snap": first_mark,
    }

    if all(value is None for value in readings.values()):
        return None

    return {
        **readings,
        "predicted_strain_percent": {
            ring["cable"]: ring["arm"]["strain_percent"] for ring in build["rings"]
        },
        "notes": entry.get("notes", ""),
        "not_a_limit": NO_LIMIT,
    }


def complete_cable_clip_trial(
    trial: Path,
    *,
    disposition: EnclosureTrialDisposition,
    material_profile_id: str,
    notes: str = "",
) -> Path:
    """Validate a filled-in trial and write its record."""

    record_path = trial / CABLE_CLIP_TRIAL_RECORD

    if record_path.exists():
        raise FileExistsError(
            f"Trial already completed: {record_path}; record another print as the next trial"
        )

    build_path = trial.parent.parent / CABLE_CLIP_BUILD_RECORD
    build = _read(build_path)
    changed = [
        name
        for name, part in build["parts"].items()
        if not Path(part["stl_path"]).is_file()
        or sha256(Path(part["stl_path"])) != part["stl_sha256"]
    ]

    if changed:
        raise ValueError(
            f"The printed parts no longer match the build record: {changed}"
        )

    observations = _observations(trial, build["checks"])
    measurements = _measurements(trial)
    readings = use_readings(trial, build)
    failed = [entry["check"] for entry in observations if not entry["passed"]]

    if (
        disposition is not EnclosureTrialDisposition.FAIL
        and not measurements
        and readings is None
    ):
        raise ValueError(
            f"A {disposition.value} trial needs at least one measurement or reading"
        )

    if disposition is EnclosureTrialDisposition.PASS and failed:
        raise ValueError(f"A passing trial cannot have failed checks: {failed}")

    record = {
        "schema_version": CABLE_CLIP_TRIAL_SCHEMA_VERSION,
        "trial_id": trial.name,
        "design_name": build["design_name"],
        "build_record_path": str(build_path),
        "build_record_sha256": hashlib.sha256(build_path.read_bytes()).hexdigest(),
        "printer_profile_id": build["printer_profile_id"],
        "material_profile_id": material_profile_id,
        "disposition": disposition.value,
        "passed": disposition is EnclosureTrialDisposition.PASS,
        "failed_checks": failed,
        "observations": observations,
        "measurements": [
            {
                "name": m.name,
                "value_mm": m.value_mm,
                "nominal_mm": m.nominal_mm,
                "notes": m.notes,
                "deviation_mm": m.deviation_mm,
            }
            for m in measurements
        ],
        "use": readings,
        "notes": notes,
        "not_claimed": build.get("not_claimed", ""),
        "completed_at_utc": datetime.now(UTC).isoformat(),
    }
    record_path.write_text(
        json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    return record_path


def cable_clip_verification(build_record_path: Path) -> dict[str, Any]:
    """Whether a build is verified: at least two passing trials of this exact build record."""

    digest = sha256(build_record_path)
    found = []

    for path in sorted(
        build_record_path.parent.glob("trials/*/" + CABLE_CLIP_TRIAL_RECORD)
    ):
        record = _read(path)
        found.append(
            {
                "trial_id": record["trial_id"],
                "disposition": record["disposition"],
                "of_this_build": record["build_record_sha256"] == digest,
            }
        )

    passing = [t for t in found if t["disposition"] == "pass" and t["of_this_build"]]

    return {
        "build_record": str(build_record_path),
        "verified": len(passing) >= MINIMUM_TRIALS_TO_VERIFY,
        "passing_trials": len(passing),
        "needed": MINIMUM_TRIALS_TO_VERIFY,
        "trials": found,
    }
