"""Q401: the stack driver. Fast-tier unit tests run now; run-time tests (marker `qa_stack`) skip by
name until the task they wait on lands.

Run the authored bar:
    KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/stack/test_driver.py --collect-only -q
Run the fast tier:
    pytest tests/qa_track/stack/test_driver.py

Skip reasons name the task (T117, M2, T407, T410, T412, T801, ruling 5) so Q904 shows the wait.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.qa_track.stack import driver, seed
from tests.qa_track.stack.api import origin_of

REPO = Path(__file__).resolve().parents[3]
CONTROL_PLANE_PATHS = REPO / "api" / "control-plane" / "paths"
EXPECTED_PERSONAS = {"olga", "tess", "pat", "dana", "vic", "ann", "ben"}
T117_REFUSAL = (
    "docs/operations/production.md is absent (T117): the install command is not authoritative yet"
)


def _doc_present() -> bool:
    return (REPO / "docs" / "operations" / "production.md").is_file()


def _stack_present(state_dir: Path = driver.STATE_DIR) -> bool:
    return (state_dir / seed.STACK_FILE).is_file()


def _contract_operations() -> dict[str, tuple[str, str]]:
    """operationId -> (METHOD, path) read from api/control-plane/paths/*.yaml."""
    found: dict[str, tuple[str, str]] = {}
    for file in sorted(CONTROL_PLANE_PATHS.glob("*.yaml")):
        document = yaml.safe_load(file.read_text(encoding="utf-8")) or {}
        for path, item in document.items():
            if not isinstance(item, dict):
                continue
            for method, operation in item.items():
                if isinstance(operation, dict) and "operationId" in operation:
                    found[operation["operationId"]] = (method.upper(), path)
    return found


# ---------------------------------------------------------------- fast tier: the CLI surface


def test_driver_cli_parses_up_seed_origin_and_down() -> None:
    parser = driver.build_parser()
    for command in ("up", "seed", "down"):
        assert parser.parse_args([command]).command == command
    assert parser.parse_args(["origin"]).command == "origin"


def test_driver_cli_rejects_a_command_it_does_not_name() -> None:
    with pytest.raises(SystemExit):
        driver.build_parser().parse_args(["restart"])


def test_driver_cli_topology_defaults_to_single() -> None:
    assert driver.build_parser().parse_args(["up"]).topology == "single"


@pytest.mark.parametrize("topology", ["single", "two-host", "split"])
def test_driver_cli_accepts_each_named_topology(topology: str) -> None:
    assert driver.build_parser().parse_args(["seed", "--topology", topology]).topology == topology


def test_driver_cli_rejects_an_unnamed_topology() -> None:
    with pytest.raises(SystemExit):
        driver.build_parser().parse_args(["up", "--topology", "three-host"])


# ---------------------------------------------------------------- fast tier: the project name


def test_compose_environment_pins_the_project_name_to_kroker_qa() -> None:
    env = driver.compose_environment({"COMPOSE_PROJECT_NAME": "kroker", "PATH": "/bin"})
    assert env["COMPOSE_PROJECT_NAME"] == "kroker-qa"
    assert env["PATH"] == "/bin"


def test_install_command_names_the_kroker_qa_project_with_p() -> None:
    argv = driver.INSTALL_COMMAND
    assert argv[argv.index("-p") + 1] == "kroker-qa"


def test_teardown_command_is_scoped_to_the_kroker_qa_project() -> None:
    argv = driver.TEARDOWN_COMMAND
    assert argv[argv.index("-p") + 1] == "kroker-qa"
    assert argv[-1] == "down"


def test_install_command_cites_its_source_and_its_missing_profile() -> None:
    assert "docker-compose.yml" in driver.INSTALL_COMMAND_SOURCE
    assert "M2" in driver.INSTALL_COMMAND_SOURCE


# ---------------------------------------------------------------- fast tier: artifact paths


def test_artifacts_are_written_under_the_qa_state_dir() -> None:
    assert driver.STATE_DIR == Path("/var/tmp/kroker-qa")
    assert seed.STACK_FILE == "stack.json"
    assert seed.PRINCIPALS_FILE == "principals.json"


def test_stack_origin_is_read_from_the_baseurl_key(tmp_path: Path) -> None:
    (tmp_path / "stack.json").write_text(json.dumps({"baseURL": "http://localhost:8080"}))
    outcome = driver.cmd_origin(state_dir=tmp_path)
    assert outcome.code == driver.EXIT_OK
    assert outcome.message == "http://localhost:8080"


def test_origin_is_blocked_by_t117_while_stack_json_is_absent(tmp_path: Path) -> None:
    outcome = driver.cmd_origin(state_dir=tmp_path)
    assert outcome.code == driver.EXIT_BLOCKED
    assert "T117" in outcome.message


def test_origin_fails_when_stack_json_has_no_http_baseurl(tmp_path: Path) -> None:
    (tmp_path / "stack.json").write_text(json.dumps({"base": "localhost"}))
    assert driver.cmd_origin(state_dir=tmp_path).code == driver.EXIT_FAILED


def test_origin_helper_rejects_a_non_http_baseurl() -> None:
    with pytest.raises(ValueError):
        origin_of({"baseURL": "file:///etc/passwd"})


# ---------------------------------------------------------------- fast tier: the T117 refusal


def test_up_refuses_loudly_while_the_production_doc_is_absent(tmp_path: Path) -> None:
    outcome = driver.cmd_up("single", repo=tmp_path)
    assert outcome.code == driver.EXIT_REFUSED
    assert outcome.message == T117_REFUSAL


def test_up_runs_no_compose_command_while_the_doc_is_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*_: Any, **__: Any) -> None:
        raise AssertionError("up ran a subprocess while docs/operations/production.md is absent")

    monkeypatch.setattr(driver, "_run", forbidden)
    assert driver.cmd_up("single", repo=tmp_path).code == driver.EXIT_REFUSED


def test_up_refuses_before_it_checks_a_topology(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(driver, "SPLIT_DIR", tmp_path / "absent")
    outcome = driver.cmd_up("split", repo=tmp_path)
    assert outcome.message == T117_REFUSAL


# ---------------------------------------------------------------- fast tier: topology skips


def test_split_topology_is_blocked_by_t801_while_its_deploy_files_are_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(driver, "SPLIT_DIR", tmp_path / "deploy" / "split")
    outcome = driver.topology_blocker("split")
    assert outcome is not None
    assert outcome.code == driver.EXIT_BLOCKED
    assert "T801" in outcome.message


def test_two_host_topology_is_blocked_by_ruling_5_when_its_context_is_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def absent(*_: Any, **__: Any) -> Any:
        return type("Done", (), {"returncode": 1})()

    monkeypatch.setattr(driver, "_run", absent)
    outcome = driver.topology_blocker("two-host")
    assert outcome is not None
    assert "ruling 5" in outcome.message
    assert driver.TWO_HOST_CONTEXT in outcome.message


def test_two_host_topology_is_not_probed_when_probing_is_off() -> None:
    assert driver.topology_blocker("two-host", probe=False) is None


def test_single_topology_has_no_blocker() -> None:
    assert driver.topology_blocker("single") is None


def test_unknown_topology_fails_by_name() -> None:
    outcome = driver.topology_blocker("three-host")
    assert outcome is not None
    assert outcome.code == driver.EXIT_FAILED


# ---------------------------------------------------------------- fast tier: seed skips


def test_seed_is_blocked_by_t117_while_the_stack_origin_is_absent(tmp_path: Path) -> None:
    outcome = driver.cmd_seed("single", state_dir=tmp_path)
    assert outcome.code == driver.EXIT_BLOCKED
    assert "T117" in outcome.message
    assert not (tmp_path / seed.PRINCIPALS_FILE).exists()


def test_seed_is_blocked_by_t117_while_the_bootstrap_link_is_absent(tmp_path: Path) -> None:
    (tmp_path / "stack.json").write_text(json.dumps({"baseURL": "http://localhost:8080"}))
    with pytest.raises(seed.SeedBlocked) as blocked:
        seed.run_seed(tmp_path)
    assert blocked.value.unblock == "T117"


def test_seed_writes_nothing_before_the_identity_provider_is_wired(tmp_path: Path) -> None:
    (tmp_path / "stack.json").write_text(json.dumps({"baseURL": "http://localhost:8080"}))
    (tmp_path / "bootstrap.json").write_text(json.dumps({"token": "synthetic-bootstrap"}))
    with pytest.raises(seed.SeedBlocked) as blocked:
        seed.run_seed(tmp_path)
    assert blocked.value.unblock == "T407"
    assert not (tmp_path / seed.PRINCIPALS_FILE).exists()


def test_seed_persona_roster_is_the_spec_seven() -> None:
    assert {persona.key for persona in seed.ROSTER} == EXPECTED_PERSONAS


def test_seed_roster_places_ben_in_search_only() -> None:
    ben = next(persona for persona in seed.ROSTER if persona.key == "ben")
    assert set(ben.memberships) == {"Search"}


def test_seed_roles_are_contract_role_ids() -> None:
    valid = {"owner", "tech_lead", "product_owner", "developer", "designer", "qa", "viewer"}
    for persona in seed.ROSTER:
        assert set(persona.memberships.values()) <= valid, persona.key


def test_principals_file_is_written_owner_only(tmp_path: Path) -> None:
    target = tmp_path / seed.PRINCIPALS_FILE
    seed.write_private_json(target, {"olga": {"token": "synthetic"}})
    assert target.stat().st_mode & 0o777 == 0o600


# ---------------------------------------------------------------- fast tier: contract mapping


@pytest.mark.parametrize("step", sorted(seed.OPERATIONS))
def test_seed_operation_exists_in_the_contract_with_its_method_and_path(step: str) -> None:
    method, path, operation_id = seed.OPERATIONS[step]
    contract = _contract_operations()
    assert operation_id in contract, f"{step}: {operation_id} is not in api/control-plane/paths"
    assert contract[operation_id] == (method, path), (
        f"{step}: contract says {contract[operation_id]}"
    )


# ---------------------------------------------------------------- run-time (qa_stack)


@pytest.mark.qa_stack
def test_up_brings_the_stack_up_under_the_kroker_qa_project() -> None:
    if not _doc_present():
        pytest.skip("T117/M2: docs/operations/production.md and the prod profile are absent")
    outcome = driver.cmd_up("single")
    assert outcome.code == driver.EXIT_OK, outcome.message


@pytest.mark.qa_stack
def test_seed_writes_the_artifacts_with_every_persona() -> None:
    if not _stack_present():
        pytest.skip("T117: stack.json is absent; run up and the install first")
    outcome = driver.cmd_seed("single")
    if outcome.code == driver.EXIT_BLOCKED:
        pytest.skip(outcome.message)
    assert outcome.code == driver.EXIT_OK, outcome.message
    principals = json.loads((driver.STATE_DIR / seed.PRINCIPALS_FILE).read_text())
    assert set(principals) == EXPECTED_PERSONAS
    for key, entry in principals.items():
        assert entry["token"], f"{key} has no token"


@pytest.mark.qa_stack
def test_origin_matches_the_baseurl_the_stack_wrote() -> None:
    if not _stack_present():
        pytest.skip("T117: stack.json is absent; run up and the install first")
    stack = json.loads((driver.STATE_DIR / seed.STACK_FILE).read_text())
    outcome = driver.cmd_origin()
    assert outcome.code == driver.EXIT_OK, outcome.message
    assert outcome.message == origin_of(stack)


@pytest.mark.qa_stack
def test_down_cleans_the_kroker_qa_project() -> None:
    if not _doc_present():
        pytest.skip("T117/M2: docs/operations/production.md and the prod profile are absent")
    outcome = driver.cmd_down("single")
    assert outcome.code == driver.EXIT_OK, outcome.message
