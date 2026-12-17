"""Q104: the example index, pinned RED before its implementation.

The index reads every `x-kroker-scenario` of `api/examples/**` and writes, per scenario, its
operations: `{plane, operationId, method, path, case}`. Method and path come from the plane's
OpenAPI document, with its `$ref` path items followed; the case comes from the file name
(`<operationId>.<case>.yaml`).

Pinned API (`tests.qa_track.plan.examples_index`, written by the executor):

- `build(root=ROOT) -> dict`: scenario id -> list of operation entries, sorted by scenario id.
- `OK_ONLY: frozenset[str]`: the screen scenarios that run on the `ok` cases.
- `main(argv=None) -> int`: without `--check`, writes the generated JSON; with `--check`, exits 0
  when the file at `--out` matches `build()`, 1 on drift. Options: `--root DIR` (default: the
  repository), `--out FILE` (default: `qa/e2e/fixtures/scenarios.generated.json`).
- `python -m tests.qa_track.plan.examples_index --check` runs the same from the repository root.

The coverage claim (tasks-qa.md Q104): every spec scenario with no example is covered by (a) an
exemption in `api/examples/scenario-exemptions.yaml`, (b) a map target other than `msw` in
`tests/qa_track/plan/scenario_map.yaml` (skipped while that file is absent), or (c) `OK_ONLY`.
The test helpers below are an independent oracle: they re-read the files rather than trusting
the index's own output.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.qa_track.plan import examples_index

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "api" / "examples"
SPEC_DIR = ROOT / ".specify" / "specs" / "027-p7-console"
PLANES = ("control-plane", "data-plane", "ingest")
ENTRY_KEYS = {"plane", "operationId", "method", "path", "case"}
OK_ONLY_NAMED = frozenset(
    {
        "AS-SH-01",
        "AS-SH-02",
        "AS-SH-03",
        "AS-HOME-02",
        "AS-FAC-07",
        "AS-FAC-08",
        "AS-SWM-03",
        "AS-SWM-05",
        "AS-SWM-08",
    }
)
SPEC_LINE = re.compile(r"^\s*\d+\. \*\*(AS-[A-Z][A-Z0-9]*-\d+)\*\*", re.MULTILINE)


# --- Oracle: re-reads the files, independent of the index -----------------------------------------


def _spec_scenarios(spec_dir: Path = SPEC_DIR) -> list[str]:
    ids: list[str] = []
    for path in sorted(spec_dir.glob("spec*.md")):
        ids += SPEC_LINE.findall(path.read_text(encoding="utf-8"))
    return ids


def _header_ids(root: Path) -> dict[str, list[str]]:
    """Scenario id -> the example files whose `x-kroker-scenario` names it."""
    found: dict[str, list[str]] = {}
    for path in sorted((root / "api" / "examples").rglob("*.yaml")):
        if path.name == "scenario-exemptions.yaml":
            continue
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        if isinstance(doc, dict) and "x-kroker-scenario" in doc:
            found.setdefault(doc["x-kroker-scenario"], []).append(str(path))
    return found


def _exemptions(root: Path) -> tuple[set[str], set[str]]:
    """(exact scenario ids, area prefixes of the wildcard entries such as `AS-PLT-`)."""
    path = root / "api" / "examples" / "scenario-exemptions.yaml"
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    exact: set[str] = set()
    prefixes: set[str] = set()
    for entry in doc["exemptions"]:
        entry_id = entry["id"]
        if entry_id.endswith("*"):
            prefixes.add(entry_id[:-1])
        else:
            exact.add(entry_id)
    return exact, prefixes


def _map_targets(root: Path) -> dict[str, set[str]] | None:
    """scenario -> its map targets, or None while scenario_map.yaml is absent."""
    path = root / "tests" / "qa_track" / "plan" / "scenario_map.yaml"
    if not path.is_file():
        return None
    rows = yaml.safe_load(path.read_text(encoding="utf-8"))["scenarios"]
    targets: dict[str, set[str]] = {}
    for scenario, row in rows.items():
        value = row["target"]
        targets[scenario] = set(value) if isinstance(value, list) else {value}
    return targets


def _coverage(root: Path = ROOT, spec_dir: Path = SPEC_DIR) -> dict[str, Any]:
    spec = _spec_scenarios(spec_dir)
    exemplified = set(_header_ids(root))
    exact, prefixes = _exemptions(root)
    targets = _map_targets(root)
    uncovered = sorted(set(spec) - exemplified)

    def exempt(scenario: str) -> bool:
        return scenario in exact or any(scenario.startswith(p) for p in prefixes)

    def mapped(scenario: str) -> bool:
        return targets is not None and any(t != "msw" for t in targets.get(scenario, ()))

    offenders = [
        s for s in uncovered if not (exempt(s) or s in examples_index.OK_ONLY or mapped(s))
    ]
    stale = sorted(e for e in exact if e in exemplified)
    return {
        "spec": spec,
        "exemplified": exemplified,
        "uncovered": uncovered,
        "offenders": offenders,
        "stale": stale,
        "map_present": targets is not None,
    }


def _copy_root(tmp_path: Path) -> Path:
    """A synthetic repository root holding the parts of api/ that the index reads: the examples,
    each plane's OpenAPI document and its path items. Copying the whole tree would cost a minute
    per test; these are what build() and the oracle touch."""
    api = tmp_path / "api"
    shutil.copytree(ROOT / "api" / "examples", api / "examples")
    for plane in ("control-plane", "data-plane", "ingest"):
        (api / plane).mkdir(parents=True)
        shutil.copy(ROOT / "api" / plane / "openapi.yaml", api / plane / "openapi.yaml")
        if (ROOT / "api" / plane / "paths").is_dir():
            shutil.copytree(ROOT / "api" / plane / "paths", api / plane / "paths")
    return tmp_path


def _gain_example(root: Path, scenario: str) -> None:
    """Add one example that carries `scenario`, copied from a real ok example."""
    source = _header_ids(ROOT)["AS-GW-01"][0]
    doc = yaml.safe_load(Path(source).read_text(encoding="utf-8"))
    doc["x-kroker-scenario"] = scenario
    target = root / "api" / "examples" / "control-plane" / "agent-access"
    (target / "agentAccess_createConnection.synthetic-gain.yaml").write_text(
        yaml.safe_dump(doc, sort_keys=False), encoding="utf-8"
    )


def _lose_example(root: Path, scenario: str) -> None:
    for path in _header_ids(root).get(scenario, []):
        Path(path).unlink()


def _run_check(*args: str) -> int:
    return examples_index.main(list(args))


# --- build(): shape, coverage of exemplified scenarios, spot checks per plane ---


def test_examples_index_build_lists_exactly_the_exemplified_scenarios():  # clause: Q104-BUILD-1
    built = examples_index.build(root=ROOT)
    assert set(built) == set(_header_ids(ROOT))
    assert len(built) == 124


def test_examples_index_each_operation_entry_has_the_five_fields():  # clause: Q104-SHAPE
    for scenario, entries in examples_index.build(root=ROOT).items():
        assert entries, scenario
        for entry in entries:
            assert set(entry) == ENTRY_KEYS, (scenario, entry)
            assert entry["plane"] in PLANES, (scenario, entry)


def test_examples_index_a_scenario_with_two_operations_lists_both():  # clause: Q104-BUILD-2
    ops = {e["operationId"] for e in examples_index.build(root=ROOT)["AS-ID-08"]}
    assert ops == {"projects_inviteMember", "projects_listMembers"}


def test_examples_index_control_plane_spot_check_resolves_method_path_and_case():  # clause: Q104-SPOT-CP  # noqa: E501
    entries = examples_index.build(root=ROOT)["AS-GW-01"]
    assert {
        "plane": "control-plane",
        "operationId": "agentAccess_createConnection",
        "method": "POST",
        "path": "/agent-connections",
        "case": "ok",
    } in entries


def test_examples_index_data_plane_spot_check_resolves_method_path_and_case():  # clause: Q104-SPOT-DP  # noqa: E501
    entries = examples_index.build(root=ROOT)["AS-RD-01"]
    assert {
        "plane": "data-plane",
        "operationId": "artifacts_listArtifacts",
        "method": "GET",
        "path": "/artifacts",
        "case": "ok",
    } in entries


def test_examples_index_ingest_spot_check_keeps_a_status_bearing_case_whole():  # clause: Q104-SPOT-IN  # noqa: E501
    entries = examples_index.build(root=ROOT)["AS-GW-03"]
    assert {
        "plane": "ingest",
        "operationId": "lookups_getAgentSession",
        "method": "GET",
        "path": "/agent-sessions/{session_id}",
        "case": "revoked-200",
    } in entries


def test_examples_index_build_is_deterministic_across_calls():  # clause: Q104-DET
    first = json.dumps(examples_index.build(root=ROOT), sort_keys=True)
    assert json.dumps(examples_index.build(root=ROOT), sort_keys=True) == first


# --- The coverage claim: 162 = 124 exemplified + 38 not, and each of the 38 has an out ------------


def test_examples_index_spec_defines_162_distinct_scenarios_once_each():  # clause: Q104-COUNT
    spec = _spec_scenarios()
    assert len(spec) == 162
    assert len(set(spec)) == 162, sorted({s for s in spec if spec.count(s) > 1})


def test_examples_index_exemplified_and_unexemplified_scenarios_add_up_to_the_spec():  # clause: Q104-COUNT  # noqa: E501
    report = _coverage()
    assert len(report["exemplified"]) + len(report["uncovered"]) == len(set(report["spec"]))
    assert set(report["exemplified"]) <= set(report["spec"])  # no example for an unknown id


def test_examples_index_coverage_every_uncovered_scenario_has_an_exemption_ok_only_or_map_target():  # clause: Q104-COVER  # noqa: E501
    # Not RED on coverage alone: scenario_map.yaml has landed (Q103), so the map-target leg is live
    # and covers the 16 scenarios that neither an exemption nor OK_ONLY reaches. Were the map
    # removed, those 16 would be named here as offenders (the leg is skipped, see the map tests).
    assert _coverage()["offenders"] == []


def test_examples_index_exemptions_name_no_scenario_that_has_an_example():  # clause: Q104-STALE
    assert _coverage()["stale"] == []


def test_examples_index_platform_wildcard_covers_each_of_its_ten_scenarios():  # clause: Q104-COVER-PLT  # noqa: E501
    report = _coverage()
    plt = [s for s in report["uncovered"] if s.startswith("AS-PLT-")]
    assert len(plt) == 10
    assert not [s for s in plt if s in report["offenders"]]


def test_examples_index_ok_only_is_exactly_the_nine_named_screen_scenarios():  # clause: Q104-OKONLY
    # The task text says "the eight ids" and then names nine; this pins the nine it names. Flagged.
    assert examples_index.OK_ONLY == OK_ONLY_NAMED


def test_examples_index_every_ok_only_scenario_is_uncovered_by_an_example():  # clause: Q104-OKONLY
    report = _coverage()
    assert set(examples_index.OK_ONLY) <= set(report["uncovered"]), sorted(
        set(examples_index.OK_ONLY) - set(report["uncovered"])
    )


# --- Synthetic trees: a gained example retires its exemption, a lost one is named ----------------


def test_examples_index_a_scenario_that_gains_an_example_makes_its_exemption_stale(
    tmp_path,
):  # clause: Q104-GAIN
    root = _copy_root(tmp_path)
    _gain_example(root, "AS-HYB-05")
    assert "AS-HYB-05" in examples_index.build(root=root)
    assert _coverage(root)["stale"] == ["AS-HYB-05"]


def test_examples_index_a_scenario_that_loses_its_example_is_named_as_an_offender(
    tmp_path,
):  # clause: Q104-LOSE
    root = _copy_root(tmp_path)
    _lose_example(root, "AS-ID-08")
    report = _coverage(root)
    assert "AS-ID-08" not in examples_index.build(root=root)
    assert "AS-ID-08" in report["offenders"], report["offenders"]


# --- The map-target leg: present covers a non-msw target; msw alone does not; absent is skipped --


def _without_exemption(root: Path, scenario: str) -> None:
    """Remove `scenario`'s exact exemption entry: every uncovered scenario of the real data is
    exempt or OK_ONLY, so only a stripped copy lets the map-target leg decide."""
    path = root / "api" / "examples" / "scenario-exemptions.yaml"
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    doc["exemptions"] = [e for e in doc["exemptions"] if e["id"] != scenario]
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")


def test_examples_index_map_target_leg_a_non_msw_target_covers_an_uncovered_scenario(
    tmp_path,
):  # clause: Q104-MAP
    root = _copy_root(tmp_path)
    _without_exemption(root, "AS-CLI-02")
    map_path = root / "tests" / "qa_track" / "plan" / "scenario_map.yaml"
    map_path.parent.mkdir(parents=True)
    map_path.write_text(yaml.safe_dump({"scenarios": {"AS-CLI-02": {"target": "stub"}}}))
    assert "AS-CLI-02" not in _coverage(root)["offenders"]


def test_examples_index_map_target_leg_an_msw_only_target_does_not_cover(
    tmp_path,
):  # clause: Q104-MAP
    root = _copy_root(tmp_path)
    _without_exemption(root, "AS-CLI-02")
    map_path = root / "tests" / "qa_track" / "plan" / "scenario_map.yaml"
    map_path.parent.mkdir(parents=True)
    map_path.write_text(yaml.safe_dump({"scenarios": {"AS-CLI-02": {"target": "msw"}}}))
    assert "AS-CLI-02" in _coverage(root)["offenders"]


def test_examples_index_map_target_leg_is_skipped_cleanly_while_the_map_is_absent(
    tmp_path,
):  # clause: Q104-MAP
    root = _copy_root(tmp_path)
    _without_exemption(root, "AS-CLI-02")
    report = _coverage(root)
    assert report["map_present"] is False
    assert "AS-CLI-02" in report["offenders"]


# --- --check and generation: the file is written, drift fails, regeneration clears it ------------


def test_examples_index_generation_writes_the_build_output_to_out(
    tmp_path,
):  # clause: Q104-CHECK-GEN
    out = tmp_path / "scenarios.generated.json"
    assert _run_check("--root", str(ROOT), "--out", str(out)) == 0
    assert json.loads(out.read_text(encoding="utf-8")) == json.loads(
        json.dumps(examples_index.build(root=ROOT))
    )


def test_examples_index_generation_is_byte_identical_across_runs(tmp_path):  # clause: Q104-DET
    first, second = tmp_path / "a.json", tmp_path / "b.json"
    _run_check("--root", str(ROOT), "--out", str(first))
    _run_check("--root", str(ROOT), "--out", str(second))
    assert first.read_bytes() == second.read_bytes()


def test_examples_index_check_exits_one_on_a_perturbed_generated_file(
    tmp_path,
):  # clause: Q104-CHECK-DRIFT
    out = tmp_path / "scenarios.generated.json"
    _run_check("--root", str(ROOT), "--out", str(out))
    doc = json.loads(out.read_text(encoding="utf-8"))
    doc["AS-GW-01"][0]["path"] = "/perturbed"
    out.write_text(json.dumps(doc), encoding="utf-8")
    assert _run_check("--check", "--root", str(ROOT), "--out", str(out)) == 1


def test_examples_index_check_exits_zero_once_regenerated(tmp_path):  # clause: Q104-CHECK-REGEN
    out = tmp_path / "scenarios.generated.json"
    _run_check("--root", str(ROOT), "--out", str(out))
    doc = json.loads(out.read_text(encoding="utf-8"))
    doc["AS-GW-01"][0]["path"] = "/perturbed"
    out.write_text(json.dumps(doc), encoding="utf-8")
    assert _run_check("--check", "--root", str(ROOT), "--out", str(out)) == 1
    _run_check("--root", str(ROOT), "--out", str(out))
    assert _run_check("--check", "--root", str(ROOT), "--out", str(out)) == 0


def test_examples_index_check_exits_one_when_the_generated_file_is_absent(
    tmp_path,
):  # clause: Q104-CHECK-DRIFT
    assert _run_check("--check", "--root", str(ROOT), "--out", str(tmp_path / "none.json")) == 1


def test_examples_index_check_detects_a_new_example_as_drift(tmp_path):  # clause: Q104-CHECK-DRIFT
    root = _copy_root(tmp_path / "tree")
    out = tmp_path / "scenarios.generated.json"
    _run_check("--root", str(root), "--out", str(out))
    _gain_example(root, "AS-HYB-05")
    assert _run_check("--check", "--root", str(root), "--out", str(out)) == 1


def test_examples_index_cli_check_runs_as_a_module_from_the_repository_root():  # clause: Q104-CLI
    # RED until the executor writes the module and the generated file under qa/e2e/fixtures/.
    result = subprocess.run(
        [sys.executable, "-m", "tests.qa_track.plan.examples_index", "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


# --- Per-scenario OK_ONLY reach, one test id per screen scenario (for -k selection) --------------


@pytest.mark.parametrize("scenario", sorted(OK_ONLY_NAMED))
def test_examples_index_ok_only_scenarios_are_not_offenders(scenario):  # clause: Q104-OKONLY
    assert scenario not in _coverage()["offenders"]
