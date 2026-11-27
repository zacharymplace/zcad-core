"""A boat's trial: what the compensation profile pools, and what is kept beside."""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path
from types import ModuleType

import pytest

from zcad_core.cli import main
from zcad_core.features.benchmark_boat import BUILD_RECORD
from zcad_core.features.benchmark_boat_trial import (
    complete_boat_trial,
    measured_features,
    start_boat_trial,
)
from zcad_core.features.calibration_coupon import (
    TRIAL_RECORD,
    complete_coupon_trial,
    start_coupon_trial,
)
from zcad_core.profiles.compensation import (
    collect_samples,
    derive_compensation_profile,
    derive_strain_limit,
)

PRINTER = (
    Path(__file__).resolve().parents[2] / "profiles/printers/bambu-lab-a1-mini.json"
)
PRINTER_ID = "bambu-lab-a1-mini"
MATERIAL = "petg"
POOLED = {
    "funnel_port_bore_diameter_mm": 3.30,
    "funnel_starboard_bore_diameter_mm": 4.45,
    "cargo_pocket_width_mm": 7.70,
}
BESIDE = {
    "porthole_port_diameter_mm": 3.20,
    "scupper_port_085_height_mm": 0.70,
    "length_mm": 59.9,
    "diagonal_fore_port_to_aft_starboard_mm": 33.6,
}


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One boat and one coupon, built once; each test works on a copy."""

    root = tmp_path_factory.mktemp("built") / "evidence"

    for command, folder in (("boat", "boats/b1"), ("coupon", "coupons/c1")):
        assert (
            main(
                [
                    command,
                    "build",
                    "--output-directory",
                    str(root / folder),
                    "--printer-profile",
                    str(PRINTER),
                ]
            )
            == 0
        )

    return root


@pytest.fixture
def evidence(built: Path, tmp_path: Path) -> Path:
    # The copies' records still name the first build's STL, which is unchanged.
    return shutil.copytree(built, tmp_path / "evidence")


def fill(
    trial: Path,
    readings: dict[str, float],
    tongue: str = "skipped",
    eye: dict[str, str] | None = None,
    checks: str = "pass",
) -> None:
    observations = json.loads((trial / "observations.json").read_text("utf-8"))

    for name, entry in observations.items():
        if "strain" in entry:
            entry["result"] = tongue
        elif name in ("printed_cleanly", "features_open"):
            entry["result"] = checks
        else:
            entry["result"] = (eye or {}).get(name, "skipped")

    (trial / "observations.json").write_text(json.dumps(observations), "utf-8")
    measurements = json.loads((trial / "measurements.json").read_text("utf-8"))

    for name, value in readings.items():
        measurements[name]["value_mm"] = value

    (trial / "measurements.json").write_text(json.dumps(measurements), "utf-8")


def samples(evidence: Path) -> set[tuple[str, float]]:
    return {
        (sample.figure, round(sample.shortfall_mm, 3))
        for sample in collect_samples(
            evidence, printer_profile_id=PRINTER_ID, material_profile_id=MATERIAL
        )
    }


def test_a_trial_opens_with_every_reading_and_says_which_are_kept_beside(
    evidence: Path,
) -> None:
    trial = start_boat_trial(evidence / "boats/b1" / BUILD_RECORD)
    observations = json.loads((trial / "observations.json").read_text("utf-8"))
    measurements = json.loads((trial / "measurements.json").read_text("utf-8"))

    assert list(observations) == [
        "printed_cleanly",
        "features_open",
        "roof_bridge",
        "window_lintel",
        "door_lintels",
        "keel_line_legible",
        "transom_mark_open",
        "stem_clean",
        "stub_tears_clean",
        "stub_tongue",
    ]
    assert observations["stub_tongue"]["strain"] == 0.015
    assert "12 mm span" in observations["roof_bridge"]["guidance"]
    # Eleven features, the envelope's three sides, and five distances between
    # the crosses.
    assert len(measurements) == 19
    assert {n for n, m in measurements.items() if not m["recorded_only"]} == set(POOLED)
    assert measurements["length_mm"]["nominal_mm"] == 60.0
    assert all(m["guidance"] for m in measurements.values())
    assert start_boat_trial(evidence / "boats/b1" / BUILD_RECORD).name == "trial-002"


def test_a_trial_feeds_the_profile_only_what_the_coupon_also_measures(
    evidence: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(evidence.parent)
    trial = start_boat_trial(evidence / "boats/b1" / BUILD_RECORD)
    fill(trial, {**POOLED, **BESIDE}, tongue="pass", eye={"roof_bridge": "fail"})
    path = complete_boat_trial(trial, material_profile_id="petg", notes="first")
    record = json.loads(path.read_text("utf-8"))

    assert path.name == TRIAL_RECORD
    assert record["coupon"] == "benchmark-boat"
    assert [m["name"] for m in record["measurements"]] == list(POOLED)
    assert [m["name"] for m in record["recorded_measurements"]] == list(BESIDE)
    assert record["tongues"] == []
    assert record["recorded_tongues"] == [
        {"name": "stub_tongue", "strain": 0.015, "survived": True, "notes": ""}
    ]
    assert record["failed_checks"] == []
    assert record["failed_eye_checks"] == ["roof_bridge"]
    assert [e["check"] for e in record["eye_checks"]] == ["roof_bridge"]
    # Holes: modelled less measured. A pocket narrows on both sides, so half.
    # The scupper's 0.15 and the porthole's 0.2 are not here.
    assert samples(evidence) == {
        ("hole_shortfall_mm", 0.1),
        ("hole_shortfall_mm", 0.15),
        ("side_gap_shortfall_mm", 0.15),
    }
    # One tongue gives no limit, whether it survived or not.
    assert (
        derive_strain_limit(
            evidence, printer_profile_id=PRINTER_ID, material_profile_id=MATERIAL
        )
        is None
    )

    with pytest.raises(FileExistsError, match="already completed"):
        complete_boat_trial(trial, material_profile_id="petg")


def test_a_boat_and_a_coupon_make_a_profile_and_the_boat_cannot_lower_its_limit(
    evidence: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(evidence.parent)
    boat = start_boat_trial(evidence / "boats/b1" / BUILD_RECORD)
    fill(boat, POOLED, tongue="fail")
    complete_boat_trial(boat, material_profile_id="petg")

    with pytest.raises(ValueError, match="needs at least 2"):
        derive_compensation_profile(
            evidence, printer_profile_id=PRINTER_ID, material_profile_id=MATERIAL
        )

    coupon = start_coupon_trial(evidence / "coupons/c1" / "coupon.json")
    observations = json.loads((coupon / "observations.json").read_text("utf-8"))

    for entry in observations.values():
        # Every coupon tongue up to 3 per cent survived.
        entry["result"] = "fail" if entry.get("strain") == 0.04 else "pass"

    (coupon / "observations.json").write_text(json.dumps(observations), "utf-8")
    measurements = json.loads((coupon / "measurements.json").read_text("utf-8"))
    measurements["screw_hole_1_diameter_mm"]["value_mm"] = 3.20
    (coupon / "measurements.json").write_text(json.dumps(measurements), "utf-8")
    complete_coupon_trial(coupon, material_profile_id="petg")
    profile = derive_compensation_profile(
        evidence, printer_profile_id=PRINTER_ID, material_profile_id=MATERIAL
    )

    assert profile["figures"]["hole_shortfall_mm"]["samples"] == 3
    assert profile["figures"]["hole_shortfall_mm"]["trials"] == 2
    assert profile["figures"]["side_gap_shortfall_mm"]["trials"] == 1
    assert profile["figures"]["vertical_play_shortfall_mm"] is None
    # The boat's tongue failed at 1.5 per cent; the limit is still the coupon's.
    assert profile["strain_limit"]["value"] == 0.03
    assert profile["strain_limit"]["trials"] == 1
    assert len(profile["sources"]) == 2


def test_a_trial_that_measured_only_what_is_kept_beside_feeds_nothing(
    evidence: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(evidence.parent)
    trial = start_boat_trial(evidence / "boats/b1" / BUILD_RECORD)
    fill(trial, BESIDE)
    record = json.loads(
        complete_boat_trial(trial, material_profile_id="petg").read_text("utf-8")
    )

    assert record["measurements"] == []
    assert len(record["recorded_measurements"]) == len(BESIDE)
    assert samples(evidence) == set()


def test_a_trial_is_refused_until_it_is_answered_and_matches_its_build(
    evidence: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(evidence.parent)
    build_record = evidence / "boats/b1" / BUILD_RECORD
    trial = start_boat_trial(build_record)

    with pytest.raises(ValueError, match="printed_cleanly must be pass or fail"):
        complete_boat_trial(trial, material_profile_id="petg")

    fill(trial, {})

    with pytest.raises(ValueError, match="at least one measured feature"):
        complete_boat_trial(trial, material_profile_id="petg")

    measurements = json.loads((trial / "measurements.json").read_text("utf-8"))
    measurements["mast_height_mm"] = {"value_mm": 30.0}
    (trial / "measurements.json").write_text(json.dumps(measurements), "utf-8")

    with pytest.raises(ValueError, match="mast_height_mm is not a feature"):
        complete_boat_trial(trial, material_profile_id="petg")

    del measurements["mast_height_mm"]
    measurements["length_mm"]["value_mm"] = -1
    (trial / "measurements.json").write_text(json.dumps(measurements), "utf-8")

    with pytest.raises(ValueError, match="positive number"):
        complete_boat_trial(trial, material_profile_id="petg")

    fill(trial, {"length_mm": 59.9})
    build = json.loads(build_record.read_text("utf-8"))
    build["parts"]["boat"]["stl_sha256"] = "0" * 64
    build_record.write_text(json.dumps(build), "utf-8")

    with pytest.raises(ValueError, match="no longer matches its build record"):
        complete_boat_trial(trial, material_profile_id="petg")


def test_the_envelope_and_the_crosses_are_measured_but_read_by_no_figure(
    evidence: Path,
) -> None:
    build = json.loads((evidence / "boats/b1" / BUILD_RECORD).read_text("utf-8"))
    features = measured_features(build)
    unread = {n for n, f in features.items() if f["figure"] is None}

    assert unread == {
        "length_mm",
        "beam_mm",
        "height_mm",
        *build["datums_mm"],
    }
    assert all(features[name]["recorded_only"] for name in unread)
    assert build["tongue"]["recorded_only"] is True


def test_the_commands_open_and_complete_a_trial(
    evidence: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(evidence.parent)
    record = evidence / "boats/b1" / BUILD_RECORD

    assert main(["boat", "trial", "start", "--build-record", str(record)]) == 0

    trial = Path(json.loads(capsys.readouterr().out)["trial"])
    fill(trial, POOLED)

    assert main(["boat", "trial", "complete", "--trial-directory", str(trial)]) == 0
    assert (trial / TRIAL_RECORD).is_file()
    assert main(["boat", "trial", "complete", "--trial-directory", str(trial)]) == 1
    assert "already completed" in capsys.readouterr().err


def test_the_catalogue_lists_a_boat_as_a_design(evidence: Path, tmp_path: Path) -> None:
    script = Path(__file__).resolve().parents[2] / "scripts" / "build-catalog.py"
    spec = importlib.util.spec_from_file_location("build_catalog_for_boats", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    catalog = module.build_catalog(evidence, tmp_path / "catalog")
    (boat,) = (d for d in catalog["designs"] if d["id"] == "boats/b1")

    assert (boat["kind"], boat["known_kind"], boat["status"]) == (
        "Benchmark boat",
        True,
        "built",
    )
    assert boat["models"]
    assert all(check["passed"] for check in boat["checks"])


def recorder() -> ModuleType:
    script = Path(__file__).resolve().parents[2] / "scripts" / "record-print-day.py"
    spec = importlib.util.spec_from_file_location("record_print_day_for_boats", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Dataclasses look their module up while the module is still loading.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def checklist(tmp_path: Path, **changes: object) -> Path:
    """One boat's answers, as the Fixture Fit Trials checklist saves them."""

    answers = tmp_path / "answers"
    answers.mkdir(exist_ok=True)
    payload = {
        "candidate_id": "b1",
        "observations": {
            "printed_cleanly": {"passed": True, "notes": ""},
            "features_open": {"passed": True, "notes": ""},
            "roof_bridge": {"passed": False, "notes": "one strand hangs"},
            "stem_clean": {"passed": None, "notes": ""},
            "stub_tongue": {"passed": True, "notes": ""},
        },
        "measurements": {
            "funnel_port_bore_diameter_mm": {"value_mm": 3.3, "nominal_mm": 3.4},
            "scupper_port_085_height_mm": {"value_mm": 0.7, "nominal_mm": 0.85},
            "beam_mm": {"value_mm": None, "nominal_mm": 30.0},
        },
        "disposition": "measured",
        "operator_notes": "print day",
        **changes,
    }
    (answers / "boat.json").write_text(json.dumps(payload), "utf-8")

    return answers


def test_print_day_records_a_boat_from_its_checklist_answers(
    evidence: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(evidence.parent)
    module = recorder()
    build = evidence / "boats/b1"
    trial = start_boat_trial(build / BUILD_RECORD)
    (answer,) = module.read_answers(checklist(tmp_path))

    assert module.find_print(evidence, "b1") == ("boat", build)
    assert module.plan(answer, evidence) == ("boat", "record", build)

    module.record_boat(answer, build)
    record = json.loads((trial / TRIAL_RECORD).read_text("utf-8"))

    assert record["notes"] == "print day"
    assert [m["name"] for m in record["measurements"]] == [
        "funnel_port_bore_diameter_mm"
    ]
    assert [m["name"] for m in record["recorded_measurements"]] == [
        "scupper_port_085_height_mm"
    ]
    # Answered checks are recorded; the stem, left open, and the rest are skipped.
    assert record["eye_checks"] == [
        {"check": "roof_bridge", "passed": False, "notes": "one strand hangs"}
    ]
    assert record["recorded_tongues"][0]["survived"] is True
    assert module.plan(answer, evidence)[1] == "already recorded"


def test_print_day_skips_a_boat_that_is_not_answered_or_did_not_print(
    evidence: Path, tmp_path: Path
) -> None:
    module = recorder()
    start_boat_trial(evidence / "boats/b1" / BUILD_RECORD)

    def planned(**changes: object) -> str:
        (answer,) = module.read_answers(checklist(tmp_path, **changes))
        action: str = module.plan(answer, evidence)[1]
        return action

    assert planned(disposition="") == "skip: no disposition"
    assert planned(disposition="fail").startswith("skip: the boat did not print")
    assert planned(observations={"printed_cleanly": {"passed": True, "notes": ""}}) == (
        "skip: unanswered checks: features_open"
    )
    unmeasured = {
        "printed_cleanly": {"passed": True, "notes": ""},
        "features_open": {"passed": True, "notes": ""},
    }
    assert planned(observations=unmeasured, measurements={}) == (
        "skip: a measured needs at least one measurement"
    )
    # A coupon of the same name is found first, so a boat's folder must differ.
    (evidence / "coupons" / "b1").mkdir()
    (evidence / "coupons" / "b1" / "coupon.json").write_text("{}", "utf-8")
    assert module.find_print(evidence, "b1")[0] == "coupon"
