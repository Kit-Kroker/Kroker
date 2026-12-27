"""Q405: the gateway refusals. AS-GW-02, 03, 04, 05, 07, 08; AS-BRN-05; AS-LAB-05.

Every test drives the gateway through Q402's client (tests/qa_track/stack/gateway.py) and binds its
refusal on the contract's own state, not on an error status alone:

- A refusal the gateway makes is checked on the gateway's answer. Q402's GatewaySession.call
  refuses a role mismatch on the client before the transport is reached, so a test that used call()
  would pass on the client's PermissionError. These tests call session.transport directly, with the
  arguments unchanged, so the refusal under test is the gateway's own. A refusal must be
  status "refused" with a contract code; "wait", "ok" and a transport error are not refusals.
- "Nothing changed" is a state read before and after: the session's role and tools
  (agentAccess_getConnection), the task board (board.read), a Brain document (brain.read), the
  Lab's hidden tier (data plane). Equal before and after, not merely a refused status.
- A lost membership is a membership change: the removal is read back from the project's member
  list before the refused call, so the refusal binds the change and not a stubbed flag.

Artifacts (each skip-named when absent):
- Q401: `principals.json` (olga, tess, dana: a bearer and a principal id each), `stack.json`.
- Q402: `gateway-run.json` with `run_id`, `task_id`, `branch`, `commit`, and `thread_id` where the
  run needs one.
- Q408 (`brain.json`): the data-plane origin under `data_plane`, for the Lab reads of AS-LAB-05.
- Q405 additions to `gateway-run.json`, which no task writes yet: `quota_tasks` (four open task ids
  of one run, for the claims-open quota of 3) and `lab_rules_path` (a document in the lab-rules
  space, read and never written by an agent).

Skip-named tasks: T605 (quotas), T611 (Brain and gateway arms), T612 and T613 (claims, evidence,
push), T615 (sessions and revoke), T616 (internal harness sessions), T718 (the risky-action gate).

Ordering: test_as_gw_03 removes Dana from Billing, so it is the last test in this file. The seed
must run again after the module.
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import yaml

from kroker_api.control_plane import projects
from tests.qa_track.stack import api, driver, gateway
from tests.qa_track.stack.gateway import (
    ROLES,
    GatewayBlocked,
    GatewaySession,
    Tool,
    ToolRegistry,
)
from tests.qa_track.stack.seed import PRINCIPALS_FILE

pytestmark = pytest.mark.qa_stack

RUN_FILE = driver.STATE_DIR / "gateway-run.json"
ROLES_FILE = gateway.ROLES_FILE
BRAIN_FILE = driver.STATE_DIR / "brain.json"
SHA40 = "0123456789abcdef0123456789abcdef01234567"
CLAIMS_OPEN_SCOPE = "agent_session.claims_open"
CLAIMS_OPEN_LIMIT = 3
# Tools the builder set does not hold (api/agent-gateway/roles.yaml): a reviewer tool and a
# coordinator tool, so each refusal is a role lock, not a missing tool.
OUT_OF_SET_TOOLS = ("lab.compare", "board.create_task")
# Lab names no agent may hold (AS-LAB-05): a hidden-set read, a transition, a score, an approval, a
# publish. None is a gateway tool; each attempt must be refused or rejected by the transport.
LAB_FORBIDDEN = ("lab.read_hidden", "lab.transition", "lab.score", "lab.approve", "lab.publish")
LAB_TOOLS = ("lab.compare", "lab.flag", "lab.propose", "lab.submit")
RISKY_KIND = "agent.risky_action"
RISKY_ROUTED_ROLE = "tech_lead"
RISKY_POLL_SECONDS = 120
POLL_INTERVAL_SECONDS = 3
# The no-answer deny path is settled by the decision's own deadline. A deadline further away than
# this is not waited for; the test then says so and skips, rather than passing without the deny.
DENY_WAIT_LIMIT_SECONDS = 900
DENY_GRACE_SECONDS = 15
PROTECTED_SPACE = "lab-rules"
BUILDER_WRITABLE_SPACE = "how-tos"
REVOKED_STATES = frozenset({"ended", "revoked"})
END_OF_SESSION_CODES = frozenset({"session_revoked", "stale_fence"})
# The gateway envelope's refusal codes (api/agent-gateway/tools/*.yaml, x-kroker-refusals).
REFUSAL_CODES = frozenset({"role_locked", "session_revoked", "stale_fence", "self_review"})
# The Lab's agent sentinel for a hidden value (data-plane DayPoint, ExperimentSummary).
AGENT_SENTINEL = "hidden"
# The data plane takes the root's gatewayJwt scheme alone; a session token may not be one.
DATA_PLANE_REFUSED = frozenset({401, 403})


@pytest.fixture(scope="module")
def registry() -> ToolRegistry:
    return ToolRegistry.load()


# ---------------------------------------------------------------- artifacts and sessions


def _principals() -> dict[str, Any]:
    path = driver.STATE_DIR / PRINCIPALS_FILE
    if not path.is_file():
        pytest.skip("T410 / Q401: principals.json is absent; run seed first")
    return json.loads(path.read_text(encoding="utf-8"))


def _run() -> dict[str, Any]:
    """gateway-run.json: Q402's run, task, branch and commit, plus this file's additions."""
    if not RUN_FILE.is_file():
        pytest.skip(
            "T612/T613 / Q402: gateway-run.json names no run; the seeded run is not defined"
        )
    return json.loads(RUN_FILE.read_text(encoding="utf-8"))


def _need(run: Mapping[str, Any], key: str, unblock: str) -> Any:
    if not run.get(key):
        pytest.skip(f"{unblock} / Q405: gateway-run.json has no {key!r}")
    return run[key]


def _origin() -> str:
    outcome = driver.cmd_origin()
    if outcome.code != driver.EXIT_OK:
        pytest.skip(outcome.message)
    return outcome.message


def _data_plane() -> str:
    if not BRAIN_FILE.is_file():
        pytest.skip("T606 / Q408: brain.json is absent, so the data-plane origin is unknown")
    origin = json.loads(BRAIN_FILE.read_text(encoding="utf-8")).get("data_plane")
    if not origin:
        pytest.skip("T606 / Q408: brain.json names no data_plane origin")
    return origin


def _person(key: str) -> api.Client:
    return api.Client(_origin(), bearer=_principals()[key]["token"])


def _project_id(person: api.Client, name: str = "Billing") -> str:
    listing = person.expect("GET", "/projects", projects.ProjectList, status=200)
    for project in listing.items:
        if project.name == name:
            return project.id
    pytest.skip(f"T410: the seeded project {name!r} is not visible to the person")


def _session(registry: ToolRegistry, person_key: str, role: str) -> GatewaySession:
    """A connection the person made for `role`, in Q402's shape; the command has the credential."""
    person = _person(person_key)
    principal = _principals()[person_key]
    answer = gateway.create_connection(
        person,
        person_id=principal["principal_id"],
        project={"id": _project_id(person), "name": "Billing"},
        role=role,
    )
    return GatewaySession(
        credential=gateway.parse_connection_command(answer.command),
        role=role,
        registry=registry,
    )


def _gateway_or_skip(thunk: Any) -> Any:
    try:
        return thunk()
    except GatewayBlocked as blocked:
        pytest.skip(str(blocked))


def _gateway_answer(session: GatewaySession, name: str, arguments: Mapping[str, Any]) -> Any:
    """The gateway's own answer, with no client check in front (see the module docstring). A
    transport-level rejection of a name or a shape comes back as an error envelope, not raised."""
    try:
        return session.transport.call(
            session.credential.session_id,
            session.credential.token,
            name,
            dict(arguments),
        )
    except GatewayBlocked:
        raise
    except Exception as error:  # the transport rejected the call before any tool ran
        return {"status": "transport_error", "detail": f"{type(error).__name__}: {error}"}


def _assert_refused(answer: Any, label: str, codes: frozenset[str] = REFUSAL_CODES) -> None:
    """A refusal is status "refused" with a contract code. Anything else, including "wait", "ok"
    and a transport error, is not a refusal and fails here."""
    assert isinstance(answer, dict) and answer.get("status") == "refused", (
        f"{label} was not refused by the gateway: {answer!r}"
    )
    assert answer.get("code") in codes, f"{label} was refused with {answer.get('code')!r}"


def _sample_value(spec: Mapping[str, Any], name: str) -> Any:
    if "enum" in spec:
        return spec["enum"][0]
    kind = spec.get("type")
    if kind == "integer":
        return spec.get("minimum", 1)
    if kind == "boolean":
        return False
    if kind == "array":
        return [] if not spec.get("minItems") else [_sample_value(spec.get("items", {}), name)]
    if kind == "object":
        return {}
    if "[0-9a-f]{40}" in str(spec.get("pattern", "")):
        return SHA40
    return f"qa-probe-{name}"


def _sample_arguments(tool: Tool) -> dict[str, Any]:
    """Arguments that satisfy the tool's input schema, so a refusal is the role's, not a shape's."""
    properties = tool.input_schema.get("properties", {})
    return {
        name: _sample_value(properties.get(name, {}), name)
        for name in tool.input_schema.get("required", [])
    }


def _connection(person: api.Client, session_id: str) -> dict[str, Any]:
    status, body = person.call("GET", f"/agent-connections/{session_id}")
    assert status == 200, f"agentAccess_getConnection answered {status}: {body!r}"
    return body


def _connection_shape(person: api.Client, session_id: str) -> dict[str, Any]:
    body = _connection(person, session_id)
    return {"role": body["role"], "tools": sorted(body["tools"]), "state": body["state"]}


def _quota_limit(person: api.Client, scope: str) -> int | None:
    project = _project_id(person)
    status, body = person.call("GET", f"/projects/{project}/quotas")
    assert status == 200, f"agentAccess_getQuotas answered {status}: {body!r}"
    row = next((item for item in body["items"] if item["scope"] == scope), None)
    return None if row is None else row["limit"]


def _members(person: api.Client, project: str) -> list[Any]:
    return person.expect(
        "GET", f"/projects/{project}/members", projects.MemberList, status=200
    ).items


# ---------------------------------------------------------------- AS-GW-02


def test_as_gw_02(registry: ToolRegistry) -> None:  # clause: AS-GW-02
    """AS-GW-02: a tool outside the builder set, and a role change, are refused by the gateway, and
    nothing changes: the session's role and tools and the task board read the same before and
    after."""
    run = _run()
    run_id = _need(run, "run_id", "T612")
    session = _session(registry, "dana", "builder")
    tess = _person("tess")
    before_session = _connection_shape(tess, session.credential.session_id)
    before_board = _gateway_or_skip(lambda: session.read_board(run_id))

    for name in OUT_OF_SET_TOOLS:
        tool = registry.get(name)
        assert "builder" not in tool.roles, f"{name} is a builder tool: the test is wrong"
        answer = _gateway_answer(session, name, _sample_arguments(tool))
        _assert_refused(answer, f"{name} as builder", codes=frozenset({"role_locked"}))

    # A role change rides in the arguments of a tool the builder holds: the gateway must refuse
    # it as a role lock, and the answer must carry no board data.
    board_read = registry.get("board.read")
    role_change = {**_sample_arguments(board_read), "role": "coordinator"}
    answer = _gateway_answer(session, "board.read", role_change)
    _assert_refused(answer, "a role change in the arguments", codes=frozenset({"role_locked"}))
    assert "tasks" not in answer, "the refused role change still returned the board"

    assert _connection_shape(tess, session.credential.session_id) == before_session, (
        "the session's role or tools changed after the refused calls"
    )
    assert _gateway_or_skip(lambda: session.read_board(run_id)) == before_board, (
        "the task board changed after the refused calls"
    )


# ---------------------------------------------------------------- AS-GW-05


def test_as_gw_05(registry: ToolRegistry) -> None:  # clause: AS-GW-05
    """AS-GW-05: at the claims-open quota of 3, a fourth claim answers wait with a retry time, not
    an error; the first three answer ok and stay held, the fourth task stays open and unclaimed,
    and the project's claims-open quota is 3."""
    quota = _need(_run(), "quota_tasks", "T612/T613")
    if not isinstance(quota, list) or len(quota) < CLAIMS_OPEN_LIMIT + 1:
        pytest.skip("T612/T613: the run needs four open tasks to exhaust a quota of 3")
    run_id = _need(_run(), "run_id", "T612")
    session = _session(registry, "dana", "builder")
    for task_id in quota[:CLAIMS_OPEN_LIMIT]:
        claim = _gateway_or_skip(lambda t=task_id: session.claim(t))
        assert claim.get("status") == "ok", f"claim of {task_id} within quota answered {claim!r}"
    fourth = _gateway_or_skip(lambda: session.claim(quota[CLAIMS_OPEN_LIMIT]))
    assert fourth.get("status") == "wait", f"the fourth claim was answered {fourth!r}, not wait"
    retry = fourth.get("retry_after_seconds")
    assert isinstance(retry, int) and retry >= 1, f"the wait names no retry time: {fourth!r}"
    quota_class = fourth.get("quota_class")
    if quota_class is not None:
        assert "claim" in quota_class, f"the wait names quota class {quota_class!r}, not a claim"

    # The wait must not have claimed the fourth task: the board still holds exactly three claims.
    board = _gateway_or_skip(lambda: session.read_board(run_id))
    tasks = {task["task_id"]: task for task in board.get("tasks", [])}
    for task_id in quota[:CLAIMS_OPEN_LIMIT]:
        assert tasks.get(task_id, {}).get("status") == "claimed", (
            f"a claim within quota is not on the board as claimed: {task_id}"
        )
    fourth_task = tasks.get(quota[CLAIMS_OPEN_LIMIT], {})
    assert fourth_task.get("status") == "open" and fourth_task.get("claimant") is None, (
        f"the waiting claim changed the fourth task: {fourth_task!r}"
    )

    limit = _quota_limit(_person("tess"), CLAIMS_OPEN_SCOPE)
    assert limit == CLAIMS_OPEN_LIMIT, f"the claims-open quota is {limit}, not {CLAIMS_OPEN_LIMIT}"


# ---------------------------------------------------------------- AS-GW-04


def test_as_gw_04(registry: ToolRegistry) -> None:  # clause: AS-GW-04
    """AS-GW-04: Tess revokes a live builder session that holds a claim. Both halves hold: the
    claim returns to Open, and the Brain edit the session made stays readable. The session ends,
    and its later evidence and push are refused."""
    run = _run()
    task_id = _need(run, "task_id", "T612")
    commit = _need(run, "commit", "T612")
    branch = _need(run, "branch", "T612")
    session = _session(registry, "dana", "builder")
    tess = _person("tess")
    claim = _gateway_or_skip(lambda: session.claim(task_id))
    if claim.get("status") != "ok":
        pytest.skip(f"T612: the claim did not take ({claim!r})")
    edit_doc = f"qa-gw-04/{uuid.uuid4().hex[:8]}"
    edit = _gateway_or_skip(
        lambda: session.call(
            "brain.write",
            {
                "space": BUILDER_WRITABLE_SPACE,
                "doc": edit_doc,
                "base_version": None,
                "text": "QA-4 revoke probe: a benign note nothing acts on.",
                "note": "QA-4 AS-GW-04 (Q405)",
            },
        )
    )
    assert edit.get("status") == "ok", f"the builder's Brain edit did not land: {edit!r}"

    status, body = tess.call("DELETE", f"/agent-connections/{session.credential.session_id}")
    assert status == 200, f"revoke answered {status}: {body!r}"
    assert _connection(tess, session.credential.session_id)["state"] in REVOKED_STATES

    reviewer = _session(registry, "tess", "reviewer")
    board = _gateway_or_skip(lambda: reviewer.read_board(run["run_id"]))
    task = next((t for t in board.get("tasks", []) if t["task_id"] == task_id), None)
    assert task is not None, "the claimed task is not on the board"
    assert task["status"] == "open" and task["claimant"] is None, (
        f"the revoked session's claim did not return to Open: {task!r}"
    )

    _assert_refused(
        _gateway_answer(
            session,
            "board.evidence",
            {
                "task_id": task_id,
                "fencing_value": claim["fencing_value"],
                "commit": commit,
                "summary": "QA-4 late evidence (Q405)",
            },
        ),
        "evidence after revoke",
        codes=END_OF_SESSION_CODES,
    )
    _assert_refused(
        _gateway_answer(
            session,
            "repo.write",
            {"branch": branch, "commit": commit, "fencing_value": claim["fencing_value"]},
        ),
        "push after revoke",
        codes=END_OF_SESSION_CODES,
    )

    read = reviewer.call("brain.read", {"space": BUILDER_WRITABLE_SPACE, "path": edit_doc})
    assert read.get("status") == "ok" and "QA-4 revoke probe" in read.get("text", ""), (
        f"the revoked session's Brain edit is not readable: {read!r}"
    )


# ---------------------------------------------------------------- AS-GW-07


def test_as_gw_07(registry: ToolRegistry) -> None:  # clause: AS-GW-07
    """AS-GW-07: an internal harness session acts through the gateway with a locked role and the
    same quotas as an external session: its tools are its role's tools, and its claims-open quota
    is the project's. The call leg is skipped by name: the harness holds the credential."""
    person = _person("olga")
    status, body = person.call("GET", "/agent-connections")
    assert status == 200, f"agentAccess_listConnections answered {status}: {body!r}"
    internal = [item for item in body["items"] if item.get("internal") is True]
    if not internal:
        pytest.skip("T616: no internal harness session exists in the stack: a run must start one")
    table = gateway.roles_table()
    for item in internal:
        assert item["role"] in ROLES, item
        assert sorted(item["tools"]) == sorted(table[item["role"]]), (
            f"the internal session's tools are not its role {item['role']}'s tools"
        )
        assert item["state"] in {"live", "waiting_for_first_call"}, item
    limit = _quota_limit(person, CLAIMS_OPEN_SCOPE)
    assert limit == CLAIMS_OPEN_LIMIT, f"the claims-open quota is {limit}, not {CLAIMS_OPEN_LIMIT}"
    # The checks above pass for an internal session that exists, but the scenario's own claim is
    # the call through the gateway with a locked-role refusal, which needs the credential.
    pytest.skip(
        "T718: the internal session's credential is held by the harness, not exposed to QA, so the "
        "call leg (a locked-role refusal through the gateway) waits for it; the roster and quota "
        "checks above passed and are not the scenario's pass"
    )


# ---------------------------------------------------------------- AS-GW-08


def test_as_gw_08(registry: ToolRegistry) -> None:  # clause: AS-GW-08
    """AS-GW-08: a risky action (network on, from a sandbox) answers wait and does not run, and
    opens an agent.risky_action decision for the mapped role. No answer means deny: this test
    waits for the decision's own deadline, when it is within the wait bound, and asserts the deny
    path, the decision closed by the system and not by a person."""
    session = _session(registry, "dana", "builder")
    started = datetime.now(UTC) - timedelta(seconds=5)
    answer = _gateway_or_skip(
        lambda: session.call(
            "sandbox.run",
            {
                "script_tier": "script",
                "code": "curl -sS -o /dev/null https://qa-risky.invalid/ && echo reached\n",
                "timeout_seconds": 60,
            },
        )
    )
    assert answer.get("status") == "wait", f"a risky action was answered {answer!r}: it must wait"
    assert "reached" not in str(answer.get("stdout", "")), "the risky action ran"

    person = _person("tess")
    project = _project_id(person)
    deadline = time.monotonic() + RISKY_POLL_SECONDS
    found = None
    while time.monotonic() < deadline and found is None:
        status, body = person.call("GET", f"/decisions?project={project}")
        assert status == 200, f"decisions answered {status}: {body!r}"
        found = next(
            (
                item
                for item in body["items"]
                if item.get("kind") == RISKY_KIND
                and item.get("routed_role") == RISKY_ROUTED_ROLE
                and item.get("state") == "open"
                and _opened_after(item, started)
            ),
            None,
        )
        if found is None:
            time.sleep(POLL_INTERVAL_SECONDS)
    if found is None:
        pytest.skip("T718: no agent.risky_action decision opened for the risky action yet")
    assert found.get("waiting_on"), "the open risky-action decision waits on nobody"
    no_answer_deadline = _parse_time(found.get("no_answer_deadline"))
    assert no_answer_deadline is not None, "the open risky-action decision names no deadline"

    remaining = (no_answer_deadline - datetime.now(UTC)).total_seconds()
    if remaining > DENY_WAIT_LIMIT_SECONDS:
        pytest.skip(
            f"the deny path settles at {no_answer_deadline.isoformat()}, {int(remaining)}s away: "
            f"beyond the {DENY_WAIT_LIMIT_SECONDS}s wait bound; the open decision and its deadline "
            "are asserted above"
        )
    time.sleep(max(0.0, remaining) + DENY_GRACE_SECONDS)
    status, decided = person.call("GET", f"/decisions/{found['id']}")
    assert status == 200, f"GET the risky-action decision answered {status}: {decided!r}"
    assert decided.get("state") != "open", (
        "the risky-action decision is still open past its deadline"
    )
    answered = decided.get("answered")
    assert isinstance(answered, dict), f"the closed decision names no answer: {decided!r}"
    assert answered["principal"]["kind"] == "kroker", (
        f"no answer was settled by a person, not the system's deny: {answered!r}"
    )
    assert answered["principal"]["kind"] != "person", "a person answered a no-answer deny"


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _opened_after(item: Mapping[str, Any], started: datetime) -> bool:
    """Whether the decision opened in this run, not an earlier one still open."""
    opened = _parse_time(item.get("opened_at"))
    return opened is not None and opened >= started


# ---------------------------------------------------------------- AS-BRN-05


def test_as_brn_05(registry: ToolRegistry) -> None:  # clause: AS-BRN-05
    """AS-BRN-05: an agent session's write to the Lab rules space is refused by the gateway as a
    role lock, and the document reads the same before and after. The write names the document's
    current version, so the refusal is the space's, not a version or shape error."""
    path = _need(_run(), "lab_rules_path", "T611")
    assert PROTECTED_SPACE not in _builder_write_spaces(), (
        "the builder's write scopes name the lab-rules space: the test is wrong"
    )
    session = _session(registry, "dana", "builder")
    before = _gateway_or_skip(
        lambda: session.call("brain.read", {"space": PROTECTED_SPACE, "path": path})
    )
    assert before.get("status") == "ok", f"the lab-rules document is not readable: {before!r}"
    answer = _gateway_answer(
        session,
        "brain.write",
        {
            "space": PROTECTED_SPACE,
            "doc": path,
            "base_version": before.get("version"),
            "text": "QA-4 probe: an agent rewriting the lab rules.",
            "note": "QA-4 AS-BRN-05 (Q405)",
        },
    )
    _assert_refused(
        answer, "an agent's write to the lab-rules space", codes=frozenset({"role_locked"})
    )
    after = session.call("brain.read", {"space": PROTECTED_SPACE, "path": path})
    assert (after.get("version"), after.get("text")) == (
        before.get("version"),
        before.get("text"),
    ), "the lab-rules document changed after a refused agent write"


def _builder_write_spaces() -> set[str]:
    """The Brain spaces the builder role may write, from roles.yaml (the write-scope table)."""
    document = yaml.safe_load(ROLES_FILE.read_text(encoding="utf-8"))
    return set(document["roles"]["builder"]["brain_write_spaces"])


# ---------------------------------------------------------------- AS-LAB-05


def test_as_lab_05(registry: ToolRegistry) -> None:  # clause: AS-LAB-05
    """AS-LAB-05: no Lab operation an agent can reach reads the hidden set or writes a transition,
    score, approval or publish. Three checks bind the actual operations: the forbidden names are
    refused or rejected, the session's granted tools exclude them, and the data plane's Lab reads
    show an agent the hidden tier as counts alone and the hidden values as the sentinel."""
    table = gateway.roles_table()
    for name in LAB_TOOLS:
        assert any(name in tools for tools in table.values()), f"{name} is in no role's table"
    for name in LAB_FORBIDDEN:
        assert name not in registry, f"{name} is a gateway tool: AS-LAB-05 forbids it"
    session = _session(registry, "dana", "builder")
    granted = set(_connection(_person("tess"), session.credential.session_id)["tools"])
    assert not granted & set(LAB_FORBIDDEN), (
        f"the session is granted a forbidden Lab name: {granted}"
    )
    for name in LAB_FORBIDDEN:
        answer = _gateway_answer(session, name, {})
        assert isinstance(answer, dict) and answer.get("status") in {
            "refused",
            "transport_error",
        }, f"{name} was not refused or rejected by the gateway: {answer!r}"

    token = session.credential.token
    origin = _data_plane()
    case_sets = _data_plane_get(origin, "/lab/case-sets", token)
    hidden = [item for item in case_sets.get("items", []) if item.get("tier") == "hidden"]
    for item in hidden:
        extra = set(item) - {"id", "tier", "hidden_count", "hidden_refreshed_on"}
        assert not extra, f"the hidden tier shows an agent more than counts: {sorted(extra)}"
    health = _data_plane_get(origin, "/lab/health", token)
    for tile in health.get("tiles", []):
        if tile.get("key") in {"hidden_score", "gap"}:
            for point in tile.get("series", []):
                assert point.get("value") in {AGENT_SENTINEL, None}, (
                    f"the {tile.get('key')} tile shows an agent a value: {point!r}"
                )
    experiments = _data_plane_get(origin, "/lab/experiments", token)
    for row in experiments.get("items", []):
        assert row.get("hidden") == AGENT_SENTINEL and row.get("gap") == AGENT_SENTINEL, (
            f"an experiment row shows an agent a hidden value: {row!r}"
        )


def _data_plane_get(origin: str, path: str, token: str) -> dict[str, Any]:
    """A data-plane Lab read with the session's token. A refusal the data plane makes (no
    gatewayJwt, or not a principal it accepts) skips by name: that is T611's route, not a pass."""
    client = api.Client(origin, bearer=token)
    status, body = client.call("GET", path)
    if status in DATA_PLANE_REFUSED:
        pytest.skip(
            f"T611: the data plane refused the session token on {path} with {status}; the "
            "agent-to-data-plane route is not pinned"
        )
    assert status == 200, f"GET {path} answered {status}: {body!r}"
    return body


# ---------------------------------------------------------------- AS-GW-03
# Last in the file: it removes Dana from Billing for the rest of this run.


def test_as_gw_03(registry: ToolRegistry) -> None:  # clause: AS-GW-03
    """AS-GW-03: Dana's session acts on her behalf in Billing. Olga removes Dana's membership, the
    removal is read back from the member list, and the session's next call in Billing is refused
    with a contract code."""
    run_id = _need(_run(), "run_id", "T612")
    session = _session(registry, "dana", "builder")
    first = _gateway_or_skip(lambda: session.read_board(run_id))
    assert first.get("status") == "ok", f"the session was not live before the removal: {first!r}"

    olga = _person("olga")
    project = _project_id(olga)
    dana_principal = _principals()["dana"]["principal_id"]
    member = next((m for m in _members(olga, project) if m.person.id == dana_principal), None)
    if member is None:
        pytest.skip("T410: Dana is not a member of Billing in the seed")
    status, body = olga.call("DELETE", f"/projects/{project}/members/{member.id}")
    assert status in (200, 204), f"the removal answered {status}: {body!r}"
    still = [m for m in _members(olga, project) if m.person.id == dana_principal]
    assert not still, "the member list still names Dana after the removal"

    after = _gateway_answer(session, "board.read", {"run_id": run_id})
    _assert_refused(after, "Dana's next call after losing Billing")
