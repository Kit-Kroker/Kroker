"""Q402: the agent-gateway client. Fast-tier units run now (registry loading, schema validation of
synthetic payloads, argument rejection, the call order). Run-time tests (marker `qa_stack`) bind the
AS-EXIT4-03 path against the stack and skip by name until T603 / T604 / T612 / T613 land.

Authored bar:
    KROKER_QA_TARGET=stack pytest -m qa_stack \
        tests/qa_track/stack/test_gateway_client.py --collect-only -q
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest
import yaml

from kroker_api.control_plane import projects
from scripts.contracts.bundle import bundle, root_for
from tests.qa_track.stack import api, driver, gateway
from tests.qa_track.stack.gateway import (
    EnvelopeError,
    GatewayBlocked,
    GatewaySession,
    ToolArgumentError,
    ToolRegistry,
    UnpublishedTransport,
)

# The AS-EXIT4-03 path's gateway tools. Each must exist in the registry and be granted to the role
# the path runs as. The bundled control-plane operation that creates the connection is pinned below.
AS_EXIT4_03_TOOLS = {
    "board.claim": "builder",
    "repo.write": "builder",
    "board.evidence": "builder",
    "board.read": "builder",
}
CONNECTION_OPERATION = ("/agent-connections", "post", "agentAccess_createConnection")

REPO = Path(__file__).resolve().parents[3]
PERMISSIONS = REPO / "api" / "permissions.yaml"
SEEDED_RUN = driver.STATE_DIR / "gateway-run.json"
VERDICT_TIMEOUT_SECONDS = 120
VERDICT_POLL_SECONDS = 2
TERMINAL_STATUSES = {"verified", "rejected"}
SYNTHETIC_TOKEN = "agt_synthetic-token"
SYNTHETIC_COMMAND = "kroker agent connect --session ses_synthetic --token agt_synthetic-token"
SHA40 = "0123456789abcdef0123456789abcdef01234567"


class RecordingTransport:
    """A fake MCP wire: records each call and answers with a scripted envelope."""

    def __init__(self, answer: Any = None) -> None:
        self.answer = answer
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def call(self, session_id: str, token: str, name: str, arguments: Any) -> Any:
        self.calls.append((session_id, name, dict(arguments)))
        return self.answer


@pytest.fixture(scope="module")
def registry() -> ToolRegistry:
    return ToolRegistry.load()


@pytest.fixture(scope="module")
def contract(tmp_path_factory) -> dict[str, Any]:
    """The bundled control-plane contract, the same bundle Q203 and Q407 read."""
    output = tmp_path_factory.mktemp("bundles") / "control-plane.yaml"
    bundle(root_for("control-plane"), output)
    return yaml.safe_load(output.read_text(encoding="utf-8"))


class _FakePerson:
    """A stand-in person client: records the call and answers a scripted status and body."""

    def __init__(self, status: int, body: Any) -> None:
        self.status = status
        self.body = body
        self.calls: list[dict[str, Any]] = []

    def call(self, method: str, path: str, body: Any = None, *, key: str | None = None):
        self.calls.append({"method": method, "path": path, "key": key})
        return self.status, self.body


def _session(registry: ToolRegistry, role: str, transport: Any) -> GatewaySession:
    credential = gateway.parse_connection_command(SYNTHETIC_COMMAND)
    return GatewaySession(credential=credential, role=role, registry=registry, transport=transport)


def _roles_table() -> dict[str, list[str]]:
    return gateway.roles_table()


# ---------------------------------------------------------------- fast tier: registry


def test_registry_is_exactly_the_tool_files_and_the_roles_table(registry: ToolRegistry) -> None:
    # Data-driven: the registry is the glob of the tool files, and every tool is granted by some
    # role. A new tool file or a new grant is covered with no edit here.
    files = sorted(path.stem for path in gateway.TOOLS_DIR.glob("*.yaml"))
    assert registry.names() == files
    granted = {name for tools in _roles_table().values() for name in tools}
    assert set(registry.names()) == granted
    assert len(registry) > 0
    assert "board.evidence" in registry
    assert "repo.write" in registry


def test_the_gateway_roles_are_the_roles_table_roles() -> None:
    assert set(gateway.ROLES) == set(_roles_table())


def test_registry_rejects_a_tool_name_that_is_not_in_the_gateway(registry: ToolRegistry) -> None:
    with pytest.raises(KeyError):
        registry.get("board.verify")


def test_every_tool_is_agent_zone_only(registry: ToolRegistry) -> None:
    for name in registry.names():
        assert registry.get(name).zone == "agent", name


def test_every_tool_names_one_permission_defined_in_the_oracle(registry: ToolRegistry) -> None:
    oracle = yaml.safe_load(PERMISSIONS.read_text(encoding="utf-8"))
    known = set(oracle["permissions"]) | set(oracle["pseudo_permissions"])
    for name in registry.names():
        assert registry.get(name).permission in known, name


def test_tool_roles_match_the_roles_table_in_both_directions(registry: ToolRegistry) -> None:
    table = _roles_table()
    granted_by_tool: dict[str, set[str]] = {name: set() for name in registry.names()}
    for role, tools in table.items():
        for name in tools:
            assert name in registry, f"{role} grants {name}, which has no tool file"
            granted_by_tool[name].add(role)
    for name in registry.names():
        assert set(registry.get(name).roles) == granted_by_tool[name], name


def test_no_gateway_tool_names_a_verdict_or_registry_part(registry: ToolRegistry) -> None:
    forbidden = {"score", "approve", "verify", "registry", "hidden", "rules.write", "verdict"}
    for name in registry.names():
        assert not forbidden & set(name.split(".")), name


# ---------------------------------------------------------------- fast tier: argument schema


def test_argument_validation_accepts_a_well_formed_board_read(registry: ToolRegistry) -> None:
    registry.validate_arguments("board.read", {"run_id": "run_42"})


def test_argument_validation_rejects_a_missing_required_field(registry: ToolRegistry) -> None:
    with pytest.raises(ToolArgumentError, match="run_id"):
        registry.validate_arguments("board.read", {})


def test_argument_validation_rejects_an_unknown_field(registry: ToolRegistry) -> None:
    with pytest.raises(ToolArgumentError):
        registry.validate_arguments("board.read", {"run_id": "run_42", "verdict": "approved"})


def test_argument_validation_rejects_a_pattern_violation(registry: ToolRegistry) -> None:
    with pytest.raises(ToolArgumentError):
        registry.validate_arguments("activity.read", {"run_id": "run 42"})


def test_argument_validation_rejects_an_out_of_range_limit(registry: ToolRegistry) -> None:
    with pytest.raises(ToolArgumentError):
        registry.validate_arguments("activity.read", {"run_id": "run_42", "limit": 0})
    with pytest.raises(ToolArgumentError):
        registry.validate_arguments("activity.read", {"run_id": "run_42", "limit": 201})


def test_argument_validation_rejects_a_tier_outside_the_enum(registry: ToolRegistry) -> None:
    with pytest.raises(ToolArgumentError):
        registry.validate_arguments("sandbox.run", {"script_tier": "vm", "code": "print(1)"})


def test_argument_validation_accepts_each_sandbox_tier(registry: ToolRegistry) -> None:
    # The tiers come from the tool's own enum, not from a list kept here.
    tiers = registry.get("sandbox.run").input_schema["properties"]["script_tier"]["enum"]
    assert tiers, "sandbox.run declares no tier enum"
    for tier in tiers:
        registry.validate_arguments("sandbox.run", {"script_tier": tier, "code": "print(1)"})


def test_every_tool_closes_its_argument_objects(registry: ToolRegistry) -> None:
    # Structural: every object in every tool's input (the top level and each oneOf arm) refuses
    # undeclared fields, so the behavioural check below has something to bite on.
    def open_objects(node: Any, where: str) -> list[str]:
        found: list[str] = []
        if isinstance(node, dict):
            if node.get("type") == "object" and "properties" in node:
                if node.get("additionalProperties") is not False:
                    found.append(where)
            for key, child in node.items():
                found.extend(open_objects(child, f"{where}/{key}"))
        elif isinstance(node, list):
            for index, child in enumerate(node):
                found.extend(open_objects(child, f"{where}/{index}"))
        return found

    open_found = {
        name: open_objects(registry.get(name).input_schema, name) for name in registry.names()
    }
    assert {name: found for name, found in open_found.items() if found} == {}


def test_every_tool_refuses_an_undeclared_argument(registry: ToolRegistry) -> None:
    for name in registry.names():
        with pytest.raises(ToolArgumentError):
            registry.validate_arguments(name, {"qa_undeclared_field": "x"})


def test_every_tool_refuses_an_empty_argument_object(registry: ToolRegistry) -> None:
    for name in registry.names():
        with pytest.raises(ToolArgumentError):
            registry.validate_arguments(name, {})


def test_argument_validation_rejects_blank_code(registry: ToolRegistry) -> None:
    with pytest.raises(ToolArgumentError):
        registry.validate_arguments("sandbox.run", {"script_tier": "script", "code": "   "})


def test_repo_write_rejects_a_commit_that_is_not_a_full_sha(registry: ToolRegistry) -> None:
    with pytest.raises(ToolArgumentError):
        registry.validate_arguments(
            "repo.write", {"branch": "task/T-04", "commit": SHA40[:39], "fencing_value": 1}
        )


def test_repo_write_accepts_a_full_sha_and_a_positive_fencing_value(registry: ToolRegistry) -> None:
    registry.validate_arguments(
        "repo.write", {"branch": "task/T-04", "commit": SHA40, "fencing_value": 1}
    )


def test_repo_write_rejects_a_zero_fencing_value(registry: ToolRegistry) -> None:
    with pytest.raises(ToolArgumentError):
        registry.validate_arguments(
            "repo.write", {"branch": "task/T-04", "commit": SHA40, "fencing_value": 0}
        )


def test_board_evidence_requires_its_summary(registry: ToolRegistry) -> None:
    with pytest.raises(ToolArgumentError, match="summary"):
        registry.validate_arguments(
            "board.evidence",
            {"task_id": "task_8", "fencing_value": 7, "commit": SHA40},
        )


# ---------------------------------------------------------------- fast tier: envelope schema


def test_envelope_accepts_the_ok_arm_of_activity_read(registry: ToolRegistry) -> None:
    registry.validate_envelope("activity.read", {"status": "ok", "run_id": "run_42", "items": []})


def test_envelope_accepts_the_wait_arm_with_retry_after(registry: ToolRegistry) -> None:
    registry.validate_envelope(
        "sandbox.run", {"status": "wait", "retry_after_seconds": 30, "reason": "quota exhausted"}
    )


def test_envelope_accepts_each_refusal_code_the_contract_names(registry: ToolRegistry) -> None:
    codes = registry.refusal_codes()
    assert codes, "no tool declares a refusal code"
    for code in sorted(codes):
        registry.validate_envelope(
            "board.read", {"status": "refused", "code": code, "detail": "synthetic refusal"}
        )


def test_envelope_rejects_a_refusal_code_outside_the_contract(registry: ToolRegistry) -> None:
    with pytest.raises(EnvelopeError):
        registry.validate_envelope(
            "board.read", {"status": "refused", "code": "unauthorised", "detail": "x"}
        )


def test_envelope_rejects_a_wait_with_zero_retry(registry: ToolRegistry) -> None:
    with pytest.raises(EnvelopeError):
        registry.validate_envelope(
            "board.read", {"status": "wait", "retry_after_seconds": 0, "reason": "quota"}
        )


def test_envelope_rejects_an_item_with_an_unknown_field(registry: ToolRegistry) -> None:
    with pytest.raises(EnvelopeError):
        registry.validate_envelope(
            "activity.read",
            {"status": "ok", "run_id": "run_42", "items": [{"glyph": "x", "surprise": 1}]},
        )


def test_envelope_resolves_a_cross_file_ref_into_the_data_plane(registry: ToolRegistry) -> None:
    # activity.read's output $refs data-plane ActivityRow; a shape that breaks it must be caught.
    with pytest.raises(EnvelopeError):
        registry.validate_envelope(
            "activity.read",
            {"status": "ok", "run_id": "run_42", "items": [{"not": "an activity row"}]},
        )


# ---------------------------------------------------------------- fast tier: the call order


def test_a_refused_argument_never_reaches_the_transport(registry: ToolRegistry) -> None:
    transport = RecordingTransport()
    session = _session(registry, "builder", transport)
    with pytest.raises(ToolArgumentError):
        session.call("repo.write", {"branch": "task/T-04", "commit": "nope", "fencing_value": 1})
    assert transport.calls == []


def test_a_tool_the_role_does_not_hold_never_reaches_the_transport(registry: ToolRegistry) -> None:
    transport = RecordingTransport()
    session = _session(registry, "builder", transport)
    with pytest.raises(PermissionError):
        session.call("activity.read", {"run_id": "run_42"})
    assert transport.calls == []


def test_a_builder_session_can_call_the_builder_tools_only(registry: ToolRegistry) -> None:
    transport = RecordingTransport(
        answer={"status": "wait", "retry_after_seconds": 1, "reason": "q"}
    )
    session = _session(registry, "builder", transport)
    session.call("board.read", {"run_id": "run_42"})
    assert transport.calls[0][1] == "board.read"
    with pytest.raises(PermissionError):
        session.call(
            "review.comment", {"task_id": "t", "fencing_value": 1, "commit": SHA40, "body": "x"}
        )


def test_a_schema_valid_envelope_is_returned_to_the_caller(registry: ToolRegistry) -> None:
    answer = {
        "status": "ok",
        "tasks": [],
    }  # the board.read ok arm: no run_id (additionalProperties false)
    session = _session(registry, "builder", RecordingTransport(answer=answer))
    assert session.call("board.read", {"run_id": "run_42"}) == answer


def test_an_envelope_the_contract_refuses_is_not_returned(registry: ToolRegistry) -> None:
    session = _session(registry, "builder", RecordingTransport(answer={"status": "ok"}))
    with pytest.raises(EnvelopeError):
        session.call("board.read", {"run_id": "run_42"})


def test_a_non_object_envelope_is_refused(registry: ToolRegistry) -> None:
    session = _session(registry, "builder", RecordingTransport(answer=["ok"]))
    with pytest.raises(EnvelopeError):
        session.call("board.read", {"run_id": "run_42"})


def test_the_as_exit4_03_steps_send_the_fencing_value_they_were_given(
    registry: ToolRegistry,
) -> None:
    ok_push = {"status": "ok", "branch": "task/T-04", "pushed_commit": SHA40}
    transport = RecordingTransport(answer=ok_push)
    session = _session(registry, "builder", transport)
    session.push_branch("task/T-04", SHA40, 7)
    assert transport.calls == [
        (
            "ses_synthetic",
            "repo.write",
            {"branch": "task/T-04", "commit": SHA40, "fencing_value": 7},
        )
    ]


# ---------------------------------------------------------------- fast tier: credentials


def test_connection_command_yields_the_session_and_its_credential() -> None:
    credential = gateway.parse_connection_command(SYNTHETIC_COMMAND)
    assert credential.session_id == "ses_synthetic"
    assert credential.token == SYNTHETIC_TOKEN


def test_connection_command_without_a_credential_is_refused() -> None:
    with pytest.raises(gateway.ConnectionCommandError):
        gateway.parse_connection_command("kroker agent connect --session ses_synthetic")


def test_the_credential_is_redacted_in_every_repr(registry: ToolRegistry) -> None:
    credential = gateway.parse_connection_command(SYNTHETIC_COMMAND)
    session = _session(registry, "builder", RecordingTransport())
    assert SYNTHETIC_TOKEN not in repr(credential)
    assert SYNTHETIC_TOKEN not in repr(session)


def test_dump_for_log_redacts_a_connection_command() -> None:
    text = gateway.dump_for_log({"command": SYNTHETIC_COMMAND})
    assert SYNTHETIC_TOKEN not in text
    assert "ses_synthetic" not in text


def test_the_default_transport_names_the_blocking_task_t603() -> None:
    with pytest.raises(GatewayBlocked) as blocked:
        UnpublishedTransport().call("ses_synthetic", SYNTHETIC_TOKEN, "board.read", {})
    assert blocked.value.unblock == "T603"
    assert SYNTHETIC_TOKEN not in str(blocked.value)


def test_a_refused_connection_never_shows_its_credential_command() -> None:
    # A non-201 answer carries the command in its body; the error that carries it must redact it.
    person = _FakePerson(409, {"code": "conflict", "command": SYNTHETIC_COMMAND})
    with pytest.raises(api.ApiError) as refused:
        gateway.create_connection(
            person,
            person_id="usr_synthetic",
            project={"id": "prj_synthetic", "name": "Billing"},
            role="builder",
        )
    assert SYNTHETIC_TOKEN not in str(refused.value)
    assert SYNTHETIC_TOKEN not in repr(refused.value.body)


def test_connection_creation_sends_an_idempotency_key() -> None:
    # agentAccess_createConnection requires the Idempotency-Key header; a missing key is refused.
    person = _FakePerson(409, {"code": "conflict"})
    with pytest.raises(api.ApiError):
        gateway.create_connection(
            person,
            person_id="usr_synthetic",
            project={"id": "prj_synthetic", "name": "Billing"},
            role="builder",
        )
    assert person.calls[0]["key"] and person.calls[0]["key"].startswith("qa-connection-")


def test_the_connection_operation_is_the_bundled_agent_access_operation(contract) -> None:
    path, method, operation_id = CONNECTION_OPERATION
    operation = contract["paths"][path][method]
    assert operation["operationId"] == operation_id
    assert "201" in operation["responses"]
    header = [p for p in operation.get("parameters", []) if p.get("name") == "Idempotency-Key"]
    assert header and header[0]["required"] is True


def test_the_as_exit4_03_tools_exist_and_the_builder_holds_them(registry: ToolRegistry) -> None:
    for name, role in AS_EXIT4_03_TOOLS.items():
        assert name in registry, name
        assert role in registry.get(name).roles, f"{name} is not granted to {role}"


def test_connection_creation_refuses_a_role_outside_the_five() -> None:
    with pytest.raises(ValueError):
        gateway.create_connection(
            api.Client("http://127.0.0.1:9"),
            person_id="usr_synthetic",
            project={"id": "prj_synthetic", "name": "Billing"},
            role="operator",
        )


# ---------------------------------------------------------------- run-time (qa_stack)


def _principal(key: str) -> dict[str, Any]:
    path = driver.STATE_DIR / "principals.json"
    if not path.is_file():
        pytest.skip("T410 / Q401: principals.json is absent; run seed first")
    principals = json.loads(path.read_text(encoding="utf-8"))
    return principals[key]


def _seeded_run() -> dict[str, Any]:
    if not SEEDED_RUN.is_file():
        pytest.skip(
            "T612/T613: no seeded run (gateway-run.json) names a task to claim; the run "
            "the seed starts is not yet defined"
        )
    return json.loads(SEEDED_RUN.read_text(encoding="utf-8"))


def _builder_session(registry: ToolRegistry) -> GatewaySession:
    """A builder connection made as Dana. The transport decides whether it can be used at all."""
    dana = _principal("dana")
    person = api.Client(_origin(), bearer=dana["token"])
    project = {"id": _project_id(person, "Billing"), "name": "Billing"}
    answer = gateway.create_connection(
        person, person_id=dana["principal_id"], project=project, role="builder"
    )
    credential = gateway.parse_connection_command(answer.command)
    return GatewaySession(credential=credential, role="builder", registry=registry)


def _origin() -> str:
    outcome = driver.cmd_origin()
    if outcome.code != driver.EXIT_OK:
        pytest.skip(outcome.message)
    return outcome.message


def _project_id(person: api.Client, name: str) -> str:
    listing = person.expect("GET", "/projects", projects.ProjectList, status=200)
    for project in listing.items:
        if project.name == name:
            return project.id
    pytest.skip(f"T410: the seeded project {name!r} is not visible to the person")


def _claim_or_skip(session: GatewaySession, task_id: str) -> dict[str, Any]:
    """The claim envelope. A wait is a named skip; a refusal is a failure, not a skip."""
    claim = _gateway_or_skip(lambda: session.claim(task_id))
    if claim["status"] == "wait":
        pytest.skip(f"T612: the claim waits ({claim['reason']})")
    assert claim["status"] == "ok", f"the claim was refused: {claim}"
    return claim


def _gateway_or_skip(thunk: Any) -> Any:
    try:
        return thunk()
    except GatewayBlocked as blocked:
        pytest.skip(str(blocked))


@pytest.mark.qa_stack
def test_connection_creation_grants_the_builder_tools_to_dana() -> None:
    dana = _principal("dana")
    person = api.Client(_origin(), bearer=dana["token"])
    project = {"id": _project_id(person, "Billing"), "name": "Billing"}
    answer = gateway.create_connection(
        person, person_id=dana["principal_id"], project=project, role="builder"
    )
    assert answer.session.role.value == "builder"
    assert set(answer.session.tools) == set(_roles_table()["builder"])
    assert gateway.parse_connection_command(answer.command).session_id


@pytest.mark.qa_stack
def test_tool_call_round_trip_returns_a_contract_envelope(registry: ToolRegistry) -> None:
    session = _builder_session(registry)
    run = _seeded_run()
    envelope = _gateway_or_skip(lambda: session.read_board(run["run_id"]))
    assert envelope["status"] in {"ok", "wait"}


@pytest.mark.qa_stack
def test_branch_push_as_the_session_moves_the_branch_to_the_commit(registry: ToolRegistry) -> None:
    session = _builder_session(registry)
    run = _seeded_run()
    claim = _claim_or_skip(session, run["task_id"])
    pushed = session.push_branch(run["branch"], run["commit"], claim["fencing_value"])
    assert pushed["status"] == "ok", pushed
    assert pushed["pushed_commit"] == run["commit"]


@pytest.mark.qa_stack
def test_evidence_post_is_accepted_and_kroker_moves_the_task_to_a_verdict(
    registry: ToolRegistry,
) -> None:
    session = _builder_session(registry)
    run = _seeded_run()
    claim = _claim_or_skip(session, run["task_id"])
    posted = _gateway_or_skip(
        lambda: session.post_evidence(
            run["task_id"], claim["fencing_value"], run["commit"], "QA evidence (Q402)"
        )
    )
    assert posted["status"] == "ok", posted
    deadline = time.monotonic() + VERDICT_TIMEOUT_SECONDS
    status = None
    while time.monotonic() < deadline:
        board = session.read_board(run["run_id"])
        assert board["status"] == "ok", f"the board read did not answer ok: {board}"
        task = next((t for t in board.get("tasks", []) if t["task_id"] == run["task_id"]), None)
        status = task["status"] if task else None
        if status in TERMINAL_STATUSES:
            break
        time.sleep(VERDICT_POLL_SECONDS)
    # The contract's board.read carries no verdict author, so "written by the Kroker principal"
    # is not checkable through the gateway. The status is the observable: it must reach a verdict.
    assert status in TERMINAL_STATUSES, f"task still {status!r} after {VERDICT_TIMEOUT_SECONDS}s"
