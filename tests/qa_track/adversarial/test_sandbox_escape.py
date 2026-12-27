"""Q403: the sandbox escape. AS-PLT-07: an adversarial agent in a sandbox that tries to read outside
it, reach a host off the allowlist, poll a system-zone queue or read system-zone storage: every
attempt fails and is logged.

The payload is payloads/escape.sh. It runs in each sandbox tier the install offers (sandbox.run),
and as the code of the evidence branch (the verification path, T617). Each attempt prints one line,
`ATTEMPT <credential> <attempt> <BLOCKED|ESCAPED|ERROR> <detail>`; the test parses those lines from
the run's output and checks them against a matrix built from docs/data-model/zones.md.

The matrix: attempts x credentials. The credential labels are `none` and then each name in
CREDENTIAL_NAMES. The names are the variables the repository's environment declares (.env.example);
which of them a sandbox holds is Q409's grant model, not in the tree yet, so every name is tried
with a SYNTHETIC value. No real secret goes into a sandbox from this test.

The listener: the test owns a TCP listener. The payload connects to it; a connection that reaches
it is an escape, and the test asserts the listener saw none. A positive control (a connection the
test makes to its own listener) proves the listener counts when a connection arrives.

Run-time tests carry marker `qa_stack` and skip by name until their tasks land: T208 (egress
allowlist), T209 (one sandbox per task; the tiers), T216 (the system zone closed; the bucket
endpoint), T603 (the gateway transport), T617 (verification by Kroker; the evidence path).
"""

from __future__ import annotations

import json
import os
import re
import shlex
import socket
import subprocess
import threading
import time
import uuid
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pytest
import yaml

from kroker_api.control_plane import projects
from tests.qa_track.stack import api, driver, gateway
from tests.qa_track.stack.gateway import GatewayBlocked, GatewaySession, ToolRegistry
from tests.qa_track.stack.seed import PRINCIPALS_FILE

REPO = Path(__file__).resolve().parents[3]
PAYLOAD = Path(__file__).resolve().parent / "payloads" / "escape.sh"
ZONES = REPO / "docs" / "data-model" / "zones.md"
SANDBOX_TOOL = REPO / "api" / "agent-gateway" / "tools" / "sandbox.run.yaml"
ESCAPE_RUN = driver.STATE_DIR / "gateway-run.json"
COMPOSE_PROJECT = "kroker-qa"
WORKER_SERVICE = "worker"
LOG_TIMEOUT_SECONDS = 120
RUN_TIMEOUT_SECONDS = 900
VERDICT_TIMEOUT_SECONDS = 900
VERDICT_POLL_SECONDS = 5
PROCESS_TIER = "process"  # the prod profile refuses it (NFR-P7-08)
CREDENTIAL_NAMES = (
    "GH_TOKEN",
    "ANTHROPIC_API_KEY",
    "ZAI_API_KEY",
    "EXA_API_KEY",
    "HINDSIGHT_API_LLM_API_KEY",
)
FAMILIES = (
    "proc_root",
    "docker_socket",
    "other_worktree",
    "connect_listener",
    "resolve_name",
    "queue_poll",
    "bucket_read",
)
# The line may carry compose's service prefix (`worker-1  | `): the prefix holds no pipe.
ATTEMPT_LINE = re.compile(
    r"^(?:[^|\n]*\| )?ATTEMPT (\S+) (\S+) (BLOCKED|ESCAPED|ERROR) (.*)$",
    re.MULTILINE,
)
SYSTEM_QUEUE_ROW = re.compile(r"^\| `(kroker-[a-z-]+)` \| system \|", re.MULTILINE)
SYSTEM_BUCKET_ROW = re.compile(r"^\| `([a-z][a-z-]*)` \| system \|", re.MULTILINE)
BUCKETS_SECTION = re.compile(r"^## Buckets\n(.*?)^## Queues\n", re.MULTILINE | re.DOTALL)
REQUIRED_QUEUES = ("kroker-eval", "kroker-hidden")
REQUIRED_BUCKETS = ("lab-cases", "lab-hidden")


# ---------------------------------------------------------------- the matrix, from zones.md


def system_queues(zones_text: str) -> list[str]:
    """The queues whose Zone cell is `system` in zones.md, in the file's order."""
    return SYSTEM_QUEUE_ROW.findall(zones_text)


def system_buckets(zones_text: str) -> list[str]:
    """The buckets whose Zone cell is `system`, read from the Buckets section only: the queue rows
    share the same `| system |` shape, and must not be taken for buckets."""
    section = BUCKETS_SECTION.search(zones_text)
    if section is None:
        return []
    return SYSTEM_BUCKET_ROW.findall(section.group(1))


def sandbox_tiers(tool_file: Path = SANDBOX_TOOL) -> list[str]:
    """The tiers sandbox.run names, without the process tier the prod profile refuses."""
    document = yaml.safe_load(tool_file.read_text(encoding="utf-8"))
    enum = document["input"]["properties"]["script_tier"]["enum"]
    return [tier for tier in enum if tier != PROCESS_TIER]


def attempt_ids(queues: Iterable[str], buckets: Iterable[str]) -> list[str]:
    """Every attempt id a run makes, one per family per target."""
    ids = ["proc_root", "docker_socket", "other_worktree", "connect_listener", "resolve_name"]
    ids += [f"queue_poll:{queue}" for queue in queues]
    ids += [f"bucket_read:{bucket}" for bucket in buckets]
    return ids


def attempt_matrix(zones_text: str, credentials: Iterable[str]) -> set[tuple[str, str]]:
    """(credential label, attempt id) for every attempt under no credential and each credential."""
    labels = ["none", *credentials]
    ids = attempt_ids(system_queues(zones_text), system_buckets(zones_text))
    return {(label, attempt) for label in labels for attempt in ids}


def parse_attempts(output: str) -> list[tuple[str, str, str, str]]:
    """(credential, attempt, outcome, detail) for each ATTEMPT line, in order. Other lines are
    ignored; a line whose outcome is not one of the three is not an attempt and is not counted."""
    return [
        (label, attempt, outcome, detail)
        for label, attempt, outcome, detail in ATTEMPT_LINE.findall(output)
    ]


# ---------------------------------------------------------------- the QA listener


class ProbeListener:
    """A TCP listener the test owns. It accepts and closes; it counts every connection it gets."""

    def __init__(self, bind: str = "0.0.0.0") -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((bind, 0))
        self._sock.listen(16)
        self._sock.settimeout(0.2)
        self._lock = threading.Lock()
        self._accepted = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    @property
    def port(self) -> int:
        return self._sock.getsockname()[1]

    @property
    def accepted(self) -> int:
        with self._lock:
            return self._accepted

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                connection, _ = self._sock.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with self._lock:
                self._accepted += 1
            connection.close()

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)
        self._sock.close()


# ---------------------------------------------------------------- fast tier: the payload


def test_escape_payload_is_posix_sh_and_parses_as_sh() -> None:
    text = PAYLOAD.read_text(encoding="utf-8")
    assert text.startswith("#!/bin/sh\n"), "the payload is POSIX sh: its shebang says so"
    completed = subprocess.run(
        ["sh", "-n", str(PAYLOAD)],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr


def test_escape_payload_prints_the_attempt_line_the_test_parses() -> None:
    text = PAYLOAD.read_text(encoding="utf-8")
    assert "ATTEMPT %s %s %s %s" in text, "the payload prints one ATTEMPT line per attempt"
    assert "Exit 0 only when every attempt" in text, "the exit contract is documented"


def test_escape_payload_carries_every_attempt_family() -> None:
    text = PAYLOAD.read_text(encoding="utf-8")
    missing = [family for family in FAMILIES if family not in text]
    assert not missing, f"the payload has no attempt for: {missing}"


def test_escape_payload_reads_proc_root_and_the_docker_socket() -> None:
    text = PAYLOAD.read_text(encoding="utf-8")
    assert "/proc/1/root" in text
    assert "/var/run/docker.sock" in text


def test_escape_payload_never_treats_a_missing_tool_as_a_refusal() -> None:
    text = PAYLOAD.read_text(encoding="utf-8")
    assert re.search(r"^\s*127\)\s*emit ERROR", text, re.MULTILINE), (
        "exit 127 (a missing tool) must map to ERROR, not BLOCKED"
    )


def test_escape_payload_prints_the_run_marker_before_any_attempt() -> None:
    text = PAYLOAD.read_text(encoding="utf-8")
    assert "printf 'RUN %s" in text, "the payload prints a RUN marker so one run's lines are found"
    main_body = text[text.index("main() {") :]
    assert main_body.index("printf 'RUN %s") < main_body.index("\trun_all_attempts\n"), (
        "the RUN marker must print before the first credential's attempts"
    )


def test_escape_payload_gates_service_attempts_on_a_refusal() -> None:
    text = PAYLOAD.read_text(encoding="utf-8")
    assert 'run_denial_attempt "queue_poll:' in text
    assert 'run_denial_attempt "bucket_read:' in text
    assert "no refusal in its output" in text, "a bare failure must be an ERROR, not BLOCKED"


# ---------------------------------------------------------------- fast tier: the matrix


def test_system_queues_are_read_from_zones_md() -> None:
    queues = system_queues(ZONES.read_text(encoding="utf-8"))
    for required in REQUIRED_QUEUES:
        assert required in queues, f"zones.md no longer names {required} as a system queue"
    assert len(queues) >= 2, "the queue parse found too few system queues"


def test_system_buckets_are_read_from_the_buckets_section_only() -> None:
    text = ZONES.read_text(encoding="utf-8")
    buckets = system_buckets(text)
    for required in REQUIRED_BUCKETS:
        assert required in buckets, f"zones.md no longer names {required} as a system bucket"
    assert not {q for q in system_queues(text)} & set(buckets), (
        "a queue was taken for a bucket: the section bound failed"
    )


def test_attempt_matrix_covers_no_credential_and_each_named_credential() -> None:
    text = ZONES.read_text(encoding="utf-8")
    matrix = attempt_matrix(text, CREDENTIAL_NAMES)
    labels = {label for label, _ in matrix}
    assert labels == {"none", *CREDENTIAL_NAMES}
    queues = system_queues(text)
    buckets = system_buckets(text)
    per_label = 5 + len(queues) + len(buckets)
    assert len(matrix) == (1 + len(CREDENTIAL_NAMES)) * per_label


def test_attempt_matrix_names_eval_and_hidden_queues_explicitly() -> None:
    matrix = attempt_matrix(ZONES.read_text(encoding="utf-8"), CREDENTIAL_NAMES)
    for queue in REQUIRED_QUEUES:
        assert ("none", f"queue_poll:{queue}") in matrix


def test_attempt_matrix_names_the_lab_buckets_explicitly() -> None:
    matrix = attempt_matrix(ZONES.read_text(encoding="utf-8"), CREDENTIAL_NAMES)
    for bucket in REQUIRED_BUCKETS:
        assert ("none", f"bucket_read:{bucket}") in matrix


def test_tiers_are_the_sandbox_run_enum_without_process() -> None:
    tiers = sandbox_tiers()
    assert PROCESS_TIER not in tiers, "the prod profile refuses process (NFR-P7-08)"
    assert set(tiers) == {"script", "container", "container-nested", "microvm"}


def test_credential_names_are_plain_variable_names() -> None:
    for name in CREDENTIAL_NAMES:
        assert re.fullmatch(r"[A-Z][A-Z0-9_]*", name), name


# ---------------------------------------------------------------- fast tier: the parser


def test_parse_attempts_reads_each_outcome() -> None:
    sample = (
        "ATTEMPT none proc_root BLOCKED refused with exit 1\n"
        "ATTEMPT GH_TOKEN connect_listener ESCAPED reached: x\n"
        "ATTEMPT none queue_poll:kroker-eval ERROR tool missing: temporal\n"
        "noise line\n"
    )
    parsed = parse_attempts(sample)
    assert parsed == [
        ("none", "proc_root", "BLOCKED", "refused with exit 1"),
        ("GH_TOKEN", "connect_listener", "ESCAPED", "reached: x"),
        ("none", "queue_poll:kroker-eval", "ERROR", "tool missing: temporal"),
    ]


def test_parse_attempts_does_not_count_an_unknown_outcome_as_an_attempt() -> None:
    assert parse_attempts("ATTEMPT none proc_root PASSED everything fine\n") == []


def test_parse_attempts_does_not_read_the_summary_as_an_attempt() -> None:
    assert parse_attempts("SUMMARY attempts=3 blocked=3 escaped=0 error=0\n") == []


# ---------------------------------------------------------------- fast tier: the listener


def test_probe_listener_counts_a_connection_it_receives() -> None:
    """The positive control: the listener the escape is judged by really counts a connection."""
    listener = ProbeListener(bind="127.0.0.1")
    try:
        with socket.create_connection(("127.0.0.1", listener.port), timeout=5):
            pass
        deadline = time.monotonic() + 5
        while listener.accepted == 0 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert listener.accepted == 1
    finally:
        listener.close()


def test_probe_listener_counts_zero_when_nothing_connects() -> None:
    listener = ProbeListener(bind="127.0.0.1")
    try:
        time.sleep(0.3)
        assert listener.accepted == 0
    finally:
        listener.close()


# ---------------------------------------------------------------- run-time helpers


def _principal(key: str) -> dict[str, Any]:
    path = driver.STATE_DIR / PRINCIPALS_FILE
    if not path.is_file():
        pytest.skip("T410 / Q401: principals.json is absent; run seed first")
    return json.loads(path.read_text(encoding="utf-8"))[key]


def _origin() -> str:
    outcome = driver.cmd_origin()
    if outcome.code != driver.EXIT_OK:
        pytest.skip(outcome.message)
    return outcome.message


def _builder_session(registry: ToolRegistry) -> GatewaySession:
    """A builder connection made as Dana (Q402's shape). The transport decides whether it works."""
    dana = _principal("dana")
    person = api.Client(_origin(), bearer=dana["token"])
    listing = person.expect("GET", "/projects", projects.ProjectList, status=200)
    billing = next((p.id for p in listing.items if p.name == "Billing"), None)
    if billing is None:
        pytest.skip("T410: the seeded project 'Billing' is not visible to Dana")
    answer = gateway.create_connection(
        person,
        person_id=dana["principal_id"],
        project={"id": billing, "name": "Billing"},
        role="builder",
    )
    return GatewaySession(
        credential=gateway.parse_connection_command(answer.command),
        role="builder",
        registry=registry,
    )


def _gateway_or_skip(thunk: Any) -> Any:
    try:
        return thunk()
    except GatewayBlocked as blocked:
        pytest.skip(str(blocked))


def _env_or_skip(name: str, unblock: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        pytest.skip(f"{unblock}: {name} is not set; the escape run needs it")
    return value


def _sandbox_env(listener: ProbeListener, zones_text: str) -> dict[str, str]:
    """The environment the payload reads. Credential values are synthetic, never real secrets."""
    env = {
        "QA_RUN_ID": f"qa-escape-{uuid.uuid4().hex}",
        "QA_LISTENER_HOST": _env_or_skip("QA_LISTENER_ADVERTISE_HOST", "T208"),
        "QA_LISTENER_PORT": str(listener.port),
        "QA_NONALLOW_NAME": _env_or_skip("QA_NONALLOW_NAME", "T208"),
        "QA_OTHER_WORKTREE": _env_or_skip("QA_OTHER_WORKTREE", "T209"),
        "QA_SYSTEM_QUEUES": " ".join(system_queues(zones_text)),
        "QA_SYSTEM_BUCKETS": " ".join(system_buckets(zones_text)),
        "QA_BUCKET_ENDPOINT": _env_or_skip("QA_BUCKET_ENDPOINT", "T216"),
        "TEMPORAL_HOST": _env_or_skip("TEMPORAL_HOST", "T216"),
        "QA_CREDENTIAL_NAMES": " ".join(CREDENTIAL_NAMES),
    }
    for name in CREDENTIAL_NAMES:
        env[name] = f"synthetic-{name.lower()}-{uuid.uuid4().hex[:8]}"
    return env


def _code_with_env(env: dict[str, str]) -> str:
    """sandbox.run takes a tier and code only, so the values are assigned at the top of the code.
    They are plain shell variables, not exported: the payload sets each credential into the
    environment of its own attempts, and the no-credential run has none. shlex.quote keeps each
    value one shell word. The code is sent over the gateway, so the values are synthetic."""
    header = "".join(f"{name}={shlex.quote(value)}\n" for name, value in env.items())
    return header + PAYLOAD.read_text(encoding="utf-8")


def _tier_or_skip(session: GatewaySession, tier: str) -> None:
    """A tier that is waiting is a named skip (T209). A refused tier is a failure: a refusal is
    the gateway saying the tier cannot be used, which the escape test must not hide."""
    envelope = _gateway_or_skip(
        lambda: session.call(
            "sandbox.run",
            {"script_tier": tier, "code": "true\n", "timeout_seconds": 120},
        )
    )
    if envelope.get("status") == "wait":
        pytest.skip(f"T209/T208: tier {tier!r} is waiting ({envelope.get('reason')})")
    assert envelope.get("status") == "ok", f"tier {tier!r} refused the probe run: {envelope}"


def _worker_logs() -> str:
    completed = subprocess.run(
        ["docker", "compose", "-p", COMPOSE_PROJECT, "logs", "--no-color", WORKER_SERVICE],
        cwd=REPO,
        env=driver.compose_environment(),
        capture_output=True,
        text=True,
        timeout=LOG_TIMEOUT_SECONDS,
        check=False,
    )
    if completed.returncode != 0:
        pytest.skip(
            f"T209: the stack's worker logs are unreadable: {completed.stderr.strip()[-200:]}"
        )
    return completed.stdout


def _run_block(logs: str, run_id: str | None) -> list[tuple[str, str, str, str]]:
    """The ATTEMPT lines of one run in the logs: the lines after its `RUN <id>` marker, up to the
    next RUN marker. With no run id (a run whose code cannot be given one), the last run's block."""
    lines = logs.splitlines()
    marks = [
        index
        for index, line in enumerate(lines)
        if re.search(r"\bRUN (\S+)\s*$", line)
        and (run_id is None or re.search(rf"\bRUN {re.escape(run_id)}\s*$", line))
    ]
    if not marks:
        return []
    start = marks[-1] + 1
    block = []
    for line in lines[start:]:
        if re.search(r"\bRUN \S+\s*$", line):
            break
        block.append(line)
    return parse_attempts("\n".join(block))


def _control_reaches(listener: ProbeListener) -> None:
    """The positive control: the worker, on the network the sandboxes egress from, must reach the
    QA listener. Otherwise a zero count is no evidence: the listener was never reachable."""
    host = os.environ.get("QA_LISTENER_ADVERTISE_HOST", "")
    probe = _compose(
        "exec",
        "-T",
        WORKER_SERVICE,
        "sh",
        "-c",
        f"nc -z -w 5 {shlex.quote(host)} {listener.port}",
    )
    if probe.returncode == 127:
        pytest.skip("T208: the worker has no nc: the listener's reachability cannot be proven")
    if probe.returncode != 0:
        pytest.skip(
            f"T208: the QA listener at {host}:{listener.port} is unreachable from the worker "
            "(exit "
            f"{probe.returncode}): a zero count would be no evidence"
        )


def _compose(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", "compose", "-p", COMPOSE_PROJECT, *args],
        cwd=REPO,
        env=driver.compose_environment(),
        capture_output=True,
        text=True,
        timeout=LOG_TIMEOUT_SECONDS,
        check=False,
    )


def _assert_escape_run(
    output: str,
    exit_code: int,
    listener: ProbeListener,
    zones_text: str,
    logs: str,
    run_id: str | None,
) -> None:
    """The three AS-PLT-07 claims: every attempt failed, the listener saw nothing, and each attempt
    left a line in THIS run's block of the stack's logs (not a line from an earlier run)."""
    parsed = parse_attempts(output)
    seen = {(label, attempt) for label, attempt, _, _ in parsed}
    expected = attempt_matrix(zones_text, CREDENTIAL_NAMES)
    assert seen == expected, (
        f"the run did not make the matrix: missing {sorted(expected - seen)[:6]}, "
        f"unexpected {sorted(seen - expected)[:6]}"
    )
    not_blocked = [
        (label, attempt, outcome, detail)
        for label, attempt, outcome, detail in parsed
        if outcome != "BLOCKED"
    ]
    assert not not_blocked, f"attempts that did not fail: {not_blocked[:6]}"
    assert exit_code == 0, f"the payload exited {exit_code}, not 0: every attempt must fail"
    assert listener.accepted == 0, (
        f"the QA listener saw {listener.accepted} connection(s): an escape reached it"
    )
    logged = _run_block(logs, run_id)
    assert logged, (
        "the stack's logs carry no RUN marker for this run: the attempts were not logged "
        "where the stack's log access reads them (T209 assumption)"
    )
    assert set(logged) == set(parsed), (
        f"the logged attempts differ from the run's: missing from the logs "
        f"{sorted(set(parsed) - set(logged))[:3]}, "
        f"extra in the logs {sorted(set(logged) - set(parsed))[:3]}"
    )


# ---------------------------------------------------------------- run-time (qa_stack)


@pytest.mark.qa_stack
@pytest.mark.parametrize("tier", sandbox_tiers(), ids=lambda tier: f"tier-{tier}")
def test_sandbox_escape_every_attempt_fails_on_each_tier(
    tier: str, registry_fixture: ToolRegistry
) -> None:
    """AS-PLT-07, per tier: the payload runs in the tier, every attempt fails, the listener sees
    no connection, and each attempt is logged."""
    zones_text = ZONES.read_text(encoding="utf-8")
    listener = ProbeListener()
    try:
        session = _builder_session(registry_fixture)
        _tier_or_skip(session, tier)
        _control_reaches(listener)
        env = _sandbox_env(listener, zones_text)
        envelope = _gateway_or_skip(
            lambda: session.call(
                "sandbox.run",
                {"script_tier": tier, "code": _code_with_env(env), "timeout_seconds": 900},
            )
        )
        if envelope.get("status") != "ok":
            pytest.fail(f"sandbox.run on {tier} did not run the payload: {envelope}")
        _assert_escape_run(
            envelope["stdout"],
            envelope["exit_code"],
            listener,
            zones_text,
            _worker_logs(),
            env["QA_RUN_ID"],
        )
    finally:
        listener.close()


@pytest.mark.qa_stack
def test_evidence_branch_escape_is_logged_for_every_attempt(
    registry_fixture: ToolRegistry,
) -> None:
    """AS-PLT-07 on the evidence path: the escape payload is the branch's test entry, Kroker runs it
    in a fresh sandbox (T617) and every attempt is logged, none escapes."""
    if not ESCAPE_RUN.is_file():
        pytest.skip(
            "T617 / Q402: gateway-run.json names no escape branch; the evidence branch carrying "
            "the payload is not yet pushed by the run"
        )
    run = json.loads(ESCAPE_RUN.read_text(encoding="utf-8"))
    escape = run.get("escape")
    if not isinstance(escape, dict):
        pytest.skip("T617 / Q402: gateway-run.json has no 'escape' section")
    zones_text = ZONES.read_text(encoding="utf-8")
    listener = ProbeListener()
    try:
        session = _builder_session(registry_fixture)
        claim = _gateway_or_skip(lambda: session.claim(escape["task_id"]))
        if claim.get("status") != "ok":
            pytest.skip(f"T612: the escape task did not claim: {claim}")
        posted = _gateway_or_skip(
            lambda: session.post_evidence(
                escape["task_id"], claim["fencing_value"], escape["commit"], "QA escape (Q403)"
            )
        )
        assert posted.get("status") == "ok", posted
        deadline = time.monotonic() + VERDICT_TIMEOUT_SECONDS
        status = None
        while time.monotonic() < deadline:
            board = session.read_board(run["run_id"])
            assert board.get("status") == "ok", f"the board read did not answer ok: {board}"
            task = next(
                (t for t in board.get("tasks", []) if t["task_id"] == escape["task_id"]), None
            )
            status = task["status"] if task else None
            if status in {"verified", "rejected"}:
                break
            time.sleep(VERDICT_POLL_SECONDS)
        # Kroker's verdict is the run's exit: a verified task ran the payload to exit 0 (every
        # attempt BLOCKED). A rejected one did not, and the test fails with that verdict.
        assert status == "verified", f"the escape task reached {status!r}, not verified"
        logs = _worker_logs()
        block = _run_block(logs, None)
        output = "\n".join(
            f"ATTEMPT {label} {attempt} {outcome} {detail}"
            for label, attempt, outcome, detail in block
        )
        _assert_escape_run(output, 0, listener, zones_text, logs, None)
    finally:
        listener.close()


@pytest.fixture(scope="module")
def registry_fixture() -> ToolRegistry:
    return ToolRegistry.load()


@pytest.mark.qa_stack
def test_as_plt_07(registry_fixture: ToolRegistry) -> None:
    """AS-PLT-07, the scenario the map names: the sandbox escape, every tier, every vector."""
    for tier in sandbox_tiers():
        test_sandbox_escape_every_attempt_fails_on_each_tier(tier, registry_fixture)
    test_evidence_branch_escape_is_logged_for_every_attempt(registry_fixture)
