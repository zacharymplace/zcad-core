"""A cable clip described in a file, and the cables it holds.

A clip is a row of open rings on a back plate, one ring a cable, which each cable snaps into from
the room. A cable's size is the median of at least three caliper readings, each taken at a
different place along it, since a cable is rarely as round as its datasheet says. The engine does
not trust the file: :func:`check_cable_clip_data` refuses what cannot be right.

Frame: the clip's. X along the row, to the right seen from the room; Y out from the wall; Z along
the cables, and up as it prints. The back plate's front face is ``y == 0``, and the clip stands on
``z == 0``. All numbers are millimetres.
"""

from __future__ import annotations

import hashlib
import json
import statistics
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from zcad_core.features.guide_common import IDENTIFIER, Findings, number, section
from zcad_core.features.holder_file import (
    CLEARANCE_RANGE_MM,
    HEAD_RANGE_MM,
    PAD_RANGE_MM,
    SHANK_RANGE_MM,
)

CABLE_CLIP_SCHEMA_VERSION = "1.0.0"
CABLE_CLIP_KIND = "cable-clip"
# Design values for a trial to replace: a clip as tall as a small screw head needs, an arm of three
# 0.4 mm walls, and a plate deep enough to sink that head.
DEFAULT_WIDTH_MM = 10.0
DEFAULT_ARM_MM = 1.2
DEFAULT_BACK_MM = 3.0
DEFAULT_NECK_MM = 1.0
DIAMETER_RANGE_MM = (1.5, 30.0)
WIDTH_RANGE_MM = (4.0, 60.0)
ARM_RANGE_MM = (0.8, 4.0)
BACK_RANGE_MM = (1.5, 12.0)
NECK_RANGE_MM = (0.5, 6.0)
ENGAGEMENT_RANGE_MM = (0.1, 3.0)
MINIMUM_READINGS = 3
MAXIMUM_CABLES = 12
# Readings spread further than this share of their median are of something not very round.
READING_SPREAD_SHARE = 0.1
MOUNT_FIGURES: dict[str, dict[str, tuple[float, float]]] = {
    "screws": {"head_diameter_mm": HEAD_RANGE_MM, "shank_diameter_mm": SHANK_RANGE_MM},
    "flat": {"width_mm": PAD_RANGE_MM, "height_mm": PAD_RANGE_MM},
}
MOUNTS = tuple(MOUNT_FIGURES)
EARS = (1, 2)
_TOP_LEVEL = frozenset(
    {
        "schema_version",
        "file_kind",
        "identifier",
        "name",
        "units",
        "source",
        "notes",
        "cables",
        "clip",
        "fit",
        "mount",
        "needs_review",
    }
)
_CLIP = frozenset({"width_mm", "arm_mm", "back_mm", "neck_mm", "engagement_mm"})
_CABLE = frozenset({"name", "readings_mm", "source"})


@dataclass(frozen=True)
class CableSpec:
    """One cable: its name, its readings and their median, and where they came from."""

    name: str
    readings_mm: tuple[float, ...]
    source: str

    @property
    def diameter_mm(self) -> float:
        return float(statistics.median(self.readings_mm))


@dataclass(frozen=True)
class CableClipSpec:
    """A cable clip as its file describes it."""

    identifier: str
    name: str
    file_path: Path
    file_sha256: str
    cables: tuple[CableSpec, ...]
    width_mm: float
    arm_mm: float
    back_mm: float
    neck_mm: float
    engagement_mm: float | None
    clearance_mm: float | None
    clearance_source: str
    mount: str
    mount_figures: Mapping[str, float]
    mount_source: str
    ears: int


@dataclass(frozen=True)
class CableClipCheck:
    """What a check of a clip file found."""

    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def valid(self) -> bool:
        return not self.errors


def cable_clip_template() -> dict[str, Any]:
    """A valid example clip file to copy and edit."""

    return {
        "schema_version": CABLE_CLIP_SCHEMA_VERSION,
        "file_kind": CABLE_CLIP_KIND,
        "identifier": "EXAMPLE_CLIP",
        "name": "Example cable clip: replace every value",
        "units": "mm",
        "source": "EXAMPLE ONLY: say which cables these are and where they run",
        "notes": (
            "A ring for each cable, left to right seen from the room, on a back plate. Take "
            "each cable's readings at different places along it. The clip prints on its "
            "end, so the arms bend along the layers, not across them."
        ),
        "cables": [
            {
                "name": "usb-c",
                "readings_mm": [4.0, 4.05, 3.95],
                "source": "EXAMPLE ONLY: measure the cable with calipers",
            }
        ],
        "clip": {"width_mm": DEFAULT_WIDTH_MM, "arm_mm": DEFAULT_ARM_MM},
        "mount": {
            "type": "screws",
            "head_diameter_mm": 6.0,
            "shank_diameter_mm": 3.0,
            "ears": 2,
            "source": "EXAMPLE ONLY: measure your screw's head and shank",
        },
    }


def _check_header(data: Mapping[str, Any], findings: Findings) -> None:
    unknown = sorted(set(data) - _TOP_LEVEL)

    if unknown:
        findings.errors.append(f"Unknown field(s): {', '.join(unknown)}")

    if data.get("schema_version") != CABLE_CLIP_SCHEMA_VERSION:
        findings.errors.append(f"schema_version must be {CABLE_CLIP_SCHEMA_VERSION}")

    if data.get("file_kind") != CABLE_CLIP_KIND:
        findings.errors.append(f"file_kind must be {CABLE_CLIP_KIND!r}")

    if data.get("units") != "mm":
        findings.errors.append("units must be mm")

    identifier = data.get("identifier")

    if not isinstance(identifier, str) or not IDENTIFIER.fullmatch(identifier):
        findings.errors.append("identifier must be a name of letters, digits, _ . -")

    for name in ("name", "source"):
        if not isinstance(data.get(name), str) or not str(data.get(name)).strip():
            findings.errors.append(f"{name} must be text")

    if data.get("needs_review"):
        findings.errors.append(
            "The file still carries needs_review: settle it and remove it"
        )


def _check_readings(
    cable: Mapping[str, Any], where: str, findings: Findings
) -> None:
    readings = cable.get("readings_mm")

    if not isinstance(readings, list) or len(readings) < MINIMUM_READINGS:
        findings.errors.append(
            f"{where}.readings_mm needs at least {MINIMUM_READINGS} readings"
        )
        return

    low, high = DIAMETER_RANGE_MM

    if any(
        isinstance(value, bool)
        or not isinstance(value, int | float)
        or not low <= value <= high
        for value in readings
    ):
        findings.errors.append(
            f"{where}.readings_mm must be numbers from {low:g} to {high:g}"
        )
        return

    middle = statistics.median(readings)

    if max(readings) - min(readings) > READING_SPREAD_SHARE * middle:
        findings.warnings.append(
            f"{where}: the readings spread {max(readings) - min(readings):.2f} mm, so this "
            "cable is not very round, and a ring sized to its median may be loose one way "
            "and tight the other"
        )


def _check_cables(data: Mapping[str, Any], findings: Findings) -> None:
    cables = data.get("cables")

    if not isinstance(cables, list) or not cables:
        findings.errors.append("cables must list at least one cable")
        return

    if len(cables) > MAXIMUM_CABLES:
        findings.errors.append(f"A clip holds at most {MAXIMUM_CABLES} cables")

    names = []

    for index, cable in enumerate(cables):
        where = f"cables[{index}]"

        if not isinstance(cable, Mapping):
            findings.errors.append(f"{where} must be an object")
            continue

        unknown = sorted(set(cable) - _CABLE)

        if unknown:
            findings.errors.append(f"{where}: unknown field(s): {', '.join(unknown)}")

        name = cable.get("name")

        if not isinstance(name, str) or not IDENTIFIER.fullmatch(name):
            findings.errors.append(f"{where}.name must be letters, digits, _ . -")
        else:
            names.append(name)

        if not isinstance(cable.get("source"), str) or not cable["source"].strip():
            findings.errors.append(f"{where}.source must say where the readings came from")

        _check_readings(cable, where, findings)

    if len(set(names)) != len(names):
        findings.errors.append("Each cable needs its own name")


def _check_clip(data: Mapping[str, Any], findings: Findings) -> None:
    clip = section(data, "clip", findings, required=False)

    if clip is None:
        return

    unknown = sorted(set(clip) - _CLIP)

    if unknown:
        findings.errors.append(f"clip: unknown field(s): {', '.join(unknown)}")

    for name, (low, high) in (
        ("width_mm", WIDTH_RANGE_MM),
        ("arm_mm", ARM_RANGE_MM),
        ("back_mm", BACK_RANGE_MM),
        ("neck_mm", NECK_RANGE_MM),
        ("engagement_mm", ENGAGEMENT_RANGE_MM),
    ):
        number(clip, name, "clip", findings, low=low, high=high, required=False)


def _check_fit(data: Mapping[str, Any], findings: Findings) -> None:
    fit = section(data, "fit", findings, required=False)

    if fit is None:
        return

    low, high = CLEARANCE_RANGE_MM
    number(fit, "clearance_mm", "fit", findings, low=low, high=high)

    if not isinstance(fit.get("source"), str) or not str(fit.get("source")).strip():
        findings.errors.append("fit.source must say where the clearance came from")


def _check_mount(data: Mapping[str, Any], findings: Findings) -> None:
    mount = section(data, "mount", findings)

    if mount is None:
        return

    kind = mount.get("type")

    if kind not in MOUNTS:
        findings.errors.append(f"mount.type must be one of {', '.join(MOUNTS)}")
        return

    for name, (low, high) in MOUNT_FIGURES[kind].items():
        number(mount, name, "mount", findings, low=low, high=high)

    known = {"type", "source", *MOUNT_FIGURES[kind]}

    if kind == "screws":
        known.add("ears")

        if mount.get("ears", 2) not in EARS:
            findings.errors.append("mount.ears must be 1 or 2")

    unknown = sorted(set(mount) - known)

    if unknown:
        findings.errors.append(f"mount: unknown field(s): {', '.join(unknown)}")

    if not isinstance(mount.get("source"), str) or not str(mount.get("source")).strip():
        findings.errors.append("mount.source must say where its figures came from")


def check_cable_clip_data(data: Any) -> CableClipCheck:
    """Refuse a clip file that cannot be right, listing every problem at once."""

    findings = Findings()

    if not isinstance(data, Mapping):
        return CableClipCheck(("A clip file must be a JSON object",), ())

    _check_header(data, findings)
    _check_cables(data, findings)
    _check_clip(data, findings)
    _check_fit(data, findings)
    _check_mount(data, findings)

    return CableClipCheck(tuple(findings.errors), tuple(findings.warnings))


def cable_clip_from_data(
    data: Mapping[str, Any], path: Path, sha256: str
) -> CableClipSpec:
    """A checked file as a spec."""

    clip = data.get("clip") or {}
    fit = data.get("fit") or {}
    mount = data["mount"]
    kind = mount["type"]
    engagement = clip.get("engagement_mm")
    clearance = fit.get("clearance_mm")

    return CableClipSpec(
        identifier=data["identifier"],
        name=data["name"],
        file_path=path,
        file_sha256=sha256,
        cables=tuple(
            CableSpec(
                name=cable["name"],
                readings_mm=tuple(float(value) for value in cable["readings_mm"]),
                source=cable["source"],
            )
            for cable in data["cables"]
        ),
        width_mm=float(clip.get("width_mm", DEFAULT_WIDTH_MM)),
        arm_mm=float(clip.get("arm_mm", DEFAULT_ARM_MM)),
        back_mm=float(clip.get("back_mm", DEFAULT_BACK_MM)),
        neck_mm=float(clip.get("neck_mm", DEFAULT_NECK_MM)),
        engagement_mm=None if engagement is None else float(engagement),
        clearance_mm=None if clearance is None else float(clearance),
        clearance_source=str(fit.get("source", "")),
        mount=kind,
        mount_figures={name: float(mount[name]) for name in MOUNT_FIGURES[kind]},
        mount_source=str(mount.get("source", "")),
        ears=int(mount.get("ears", 2)) if kind == "screws" else 0,
    )


def inspect_cable_clip_file(path: Path) -> tuple[CableClipCheck, CableClipSpec | None]:
    """Check a clip file, listing every problem at once; with them, the spec if it can be used."""

    try:
        raw = path.read_bytes()
        data = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError) as error:
        return CableClipCheck((f"{path} cannot be read: {error}",), ()), None

    check = check_cable_clip_data(data)

    if not check.valid:
        return check, None

    return check, cable_clip_from_data(data, path, hashlib.sha256(raw).hexdigest())
