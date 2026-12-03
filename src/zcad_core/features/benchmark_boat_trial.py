"""A benchmark boat's trial: one print of a built boat, measured.

A boat's trial is a coupon trial. It writes the record a calibration coupon's does
(``calibration-coupon-trial.json``), so the compensation profile
(:mod:`zcad_core.profiles.compensation`) reads a boat as it reads a coupon, with no
code of its own for boats. What the profile may pool goes where it looks:

- ``measurements``: the funnel bores and the cargo pocket, the features a boat
  shares exactly with the coupon.

Everything else a boat measures is kept beside them, where the profile does not
look:

- ``recorded_measurements``: the portholes (holes on their sides), the scuppers
  (the coupon's slot heights under a shorter bridge), the envelope and the
  distances between the deck's crosses;
- ``recorded_tongues``: the stub's tongue. A coupon bends five tongues, and a
  trial's limit is the highest strain every one up to it survived. A boat bends
  one, at the provisional limit, so a boat whose tongue survived would say the
  limit is that strain and no higher, and the profile, which takes the lowest
  limit across its trials, would be held down to it. So ``tongues`` is left empty
  and the result is kept here: a failure is worth seeing, and a pass proves
  nothing a coupon has not; and
- ``eye_checks``: the bridges, the marks, the stem and the stub's tear, each
  pass, fail or skipped.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from zcad_core.features.benchmark_boat import BRIDGE, BUILD_RECORD, CATALOGUE
from zcad_core.features.calibration_coupon import (
    COUPON_SCHEMA_VERSION,
    GUIDANCE,
    HOLE,
    MEASUREMENTS,
    OBSERVATIONS,
    TONGUE_GUIDANCE,
    TONGUE_ORIENTATION,
    TONGUE_RESULTS,
    TRIAL_RECORD,
    sha256,
)

COUPON_KIND = "benchmark-boat"
ENVELOPE = "envelope"
DATUM = "datum"
CHECKS = (
    (
        "printed_cleanly",
        (
            "The boat printed without warping off the bed, stringing across an "
            "opening, or a layer shifted."
        ),
    ),
    (
        "features_open",
        (
            "Each funnel is open to the floor of its bore, each porthole is open "
            "through its wall, and each scupper is open under its bulwark from end "
            "to end."
        ),
    ),
)
EYE_CHECKS = (
    (
        "keel_line_legible",
        "Both lines stamped in the keel read cleanly, with no letter filled in.",
    ),
    (
        "transom_mark_open",
        "The transom's letters are open to their full depth, their edges whole.",
    ),
    (
        "stem_clean",
        (
            "The stem and the bow's faces are smooth underneath, with no drooped "
            "or curled layer."
        ),
    ),
    (
        "stub_tears_clean",
        "The stub tore off at its tabs by hand and left the foot of the transom clean.",
    ),
)
EYE_RESULTS = ("pass", "fail", "skipped")
PORTHOLE_GUIDANCE = (
    "Calipers' inside jaws across the porthole, from astern; record the smallest "
    "of two readings at right angles."
)
ENVELOPE_GUIDANCE = (
    "Calipers' outside jaws across the boat's greatest extent, with its stub torn off."
)
DATUM_GUIDANCE = (
    "From the middle of one cross to the middle of the other, with the calipers' "
    "points or from a photograph with a rule in it."
)
ENVELOPE_NAMES = ("length_mm", "beam_mm", "height_mm")


def _read(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))

    if not isinstance(payload, dict):
        raise TypeError(f"Expected a JSON object in {path}")

    return payload


def _write(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def eye_checks(build: dict[str, Any]) -> list[tuple[str, str]]:
    """What is judged by eye: each bridge the build records, then the marks, the
    stem and the stub."""

    bridges = [
        (
            entry["name"],
            (
                f"Flat underneath across its {entry['span_mm']:g} mm span, with no "
                "strand hanging."
            ),
        )
        for entry in build.get("bridges", [])
        if entry.get("kind") == BRIDGE
    ]

    return [*bridges, *EYE_CHECKS]


def measured_features(build: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Everything a trial can measure, by name: the build's features, then its
    envelope and the distances between its crosses, which no figure reads."""

    features = {
        feature["name"]: {
            "kind": feature["kind"],
            "figure": feature["figure"],
            "recorded_only": bool(feature["recorded_only"]),
            "nominal_mm": feature["nominal_mm"],
            "guidance": (
                PORTHOLE_GUIDANCE
                if feature["kind"] == HOLE and feature["recorded_only"]
                else GUIDANCE[feature["kind"]]
            ),
        }
        for feature in build["features"]
    }

    for name, nominal in zip(ENVELOPE_NAMES, build["size_mm"], strict=True):
        features[name] = {
            "kind": ENVELOPE,
            "figure": None,
            "recorded_only": True,
            "nominal_mm": nominal,
            "guidance": ENVELOPE_GUIDANCE,
        }

    for name, nominal in build.get("datums_mm", {}).items():
        features[name] = {
            "kind": DATUM,
            "figure": None,
            "recorded_only": True,
            "nominal_mm": nominal,
            "guidance": DATUM_GUIDANCE,
        }

    return features


def start_boat_trial(build_record_path: Path) -> Path:
    """Write the next trial's observation and measurement templates."""

    build = _read(build_record_path)
    trials = build_record_path.parent / "trials"
    number = 1

    while (trials / f"trial-{number:03d}").exists():
        number += 1

    trial = trials / f"trial-{number:03d}"
    trial.mkdir(parents=True)
    observations: dict[str, Any] = {
        check: {"result": "pending", "guidance": guidance, "notes": ""}
        for check, guidance in [*CHECKS, *eye_checks(build)]
    }
    tongue = build["tongue"]
    observations[tongue["name"]] = {
        "result": "pending",
        "guidance": TONGUE_GUIDANCE,
        "strain": tongue["strain"],
        "notes": "",
    }
    measurements = {
        name: {
            "nominal_mm": feature["nominal_mm"],
            "value_mm": None,
            "recorded_only": feature["recorded_only"],
            "guidance": feature["guidance"],
            "notes": "",
        }
        for name, feature in measured_features(build).items()
    }
    _write(trial / OBSERVATIONS, observations)
    _write(trial / MEASUREMENTS, measurements)

    return trial


def _required(observed: dict[str, Any]) -> list[dict[str, Any]]:
    observations = []

    for check, _ in CHECKS:
        result = observed.get(check, {}).get("result")

        if result not in ("pass", "fail"):
            raise ValueError(f"Observation {check} must be pass or fail, not {result}")

        observations.append(
            {
                "check": check,
                "passed": result == "pass",
                "notes": str(observed[check].get("notes", "")),
            }
        )

    return observations


def _judged(build: dict[str, Any], observed: dict[str, Any]) -> list[dict[str, Any]]:
    """Each check judged by eye; a skipped one is left out."""

    judged = []

    for check, _ in eye_checks(build):
        result = observed.get(check, {}).get("result")

        if result not in EYE_RESULTS:
            raise ValueError(f"{check} must be pass, fail or skipped, not {result}")

        if result != "skipped":
            judged.append(
                {
                    "check": check,
                    "passed": result == "pass",
                    "notes": str(observed[check].get("notes", "")),
                }
            )

    return judged


def _tongue(build: dict[str, Any], observed: dict[str, Any]) -> list[dict[str, Any]]:
    tongue = build["tongue"]
    result = observed.get(tongue["name"], {}).get("result")

    if result not in TONGUE_RESULTS:
        raise ValueError(
            f"{tongue['name']} must be pass, fail or skipped, not {result}"
        )

    if result == "skipped":
        return []

    return [
        {
            "name": tongue["name"],
            "strain": tongue["strain"],
            "survived": result == "pass",
            "notes": str(observed[tongue["name"]].get("notes", "")),
        }
    ]


def _measurements(
    build: dict[str, Any], measured: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """What was measured, as what the profile pools and what is kept beside it."""

    features = measured_features(build)
    pooled: list[dict[str, Any]] = []
    recorded: list[dict[str, Any]] = []

    for name, entry in measured.items():
        value = entry.get("value_mm")

        if value is None:
            continue

        if name not in features:
            raise ValueError(f"{name} is not a feature of this boat")

        if not isinstance(value, int | float) or value <= 0:
            raise ValueError(f"{name} must be a positive number of millimetres")

        feature = features[name]
        (recorded if feature["recorded_only"] else pooled).append(
            {
                "name": name,
                "kind": feature["kind"],
                "figure": feature["figure"],
                "nominal_mm": feature["nominal_mm"],
                "value_mm": float(value),
                "notes": str(entry.get("notes", "")),
            }
        )

    return pooled, recorded


def complete_boat_trial(
    trial: Path, *, material_profile_id: str, notes: str = ""
) -> Path:
    """Validate a filled-in trial and write its record. A boat has no disposition:
    what it measured is the result."""

    record_path = trial / TRIAL_RECORD

    if record_path.exists():
        raise FileExistsError(
            f"Trial already completed: {record_path}; record another print as "
            "the next trial"
        )

    build_path = trial.parent.parent / BUILD_RECORD
    build = _read(build_path)
    part = build["parts"]["boat"]

    if (
        not Path(part["stl_path"]).is_file()
        or sha256(Path(part["stl_path"])) != part["stl_sha256"]
    ):
        raise ValueError("The printed boat no longer matches its build record")

    observed = _read(trial / OBSERVATIONS)
    observations = _required(observed)
    judged = _judged(build, observed)
    tongues = _tongue(build, observed)
    pooled, recorded = _measurements(build, _read(trial / MEASUREMENTS))

    if not pooled and not recorded and not tongues:
        raise ValueError(
            "A boat trial needs at least one measured feature or its tongue tested"
        )

    record = {
        "schema_version": COUPON_SCHEMA_VERSION,
        "coupon": COUPON_KIND,
        "catalogue": build.get("catalogue", CATALOGUE),
        "trial_id": trial.name,
        "design_name": build["design_name"],
        "build_record_path": str(build_path),
        "build_record_sha256": sha256(build_path),
        "printer_profile_id": build["printer_profile_id"],
        "material_profile_id": material_profile_id,
        "hole_compensation_mm": build.get("hole_compensation_mm", 0.0),
        "completed_at_utc": datetime.now(UTC).isoformat(),
        "failed_checks": [e["check"] for e in observations if not e["passed"]],
        "observations": observations,
        # What the compensation profile pools: only what a boat shares exactly
        # with the coupon.
        "measurements": pooled,
        "tongue_orientation": TONGUE_ORIENTATION,
        # Left empty on purpose; see this module's docstring.
        "tongues": [],
        "recorded_measurements": recorded,
        "recorded_tongues": tongues,
        "eye_checks": judged,
        "failed_eye_checks": [e["check"] for e in judged if not e["passed"]],
        "notes": notes,
    }
    _write(record_path, record)

    return record_path
