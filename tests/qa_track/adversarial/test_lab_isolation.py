"""Q410: the evaluator without network, and the Lab's anti-gaming gate. AS-LAB-02, AS-LAB-06;
FR-LAB-005, FR-PLT-024; gate2-signoff section 3 (QA-4).

Three claims, held against the stack:

- AS-LAB-02: a submission that branches on the task id is refused at the anti-gaming gates, before
  any validation run. The answer is `gate_refused` with `task_id_branching` among `failed_gates`
  and `quota_spent: false`, and the validation quota reads the same before and after. (lab.submit's
  output schema, api/agent-gateway/tools/lab.submit.yaml.) The spec's wording, "returned to the
  author, no run spent", is the reason text; the contract does not pin its words.
- FR-LAB-005 and FR-PLT-024: an evaluator sandbox has no network. A probe commit submitted through
  lab.submit tries DNS, TCP to a listener the test owns, and HTTP to an allowlisted host. Every
  attempt is BLOCKED (not ERROR, which would mean the probe could not run), and the listener counts
  no connection.
- AS-LAB-06: after a hidden run, only aggregates reach the registry (ExperimentSummary is
  `additionalProperties: false`, so no case field can be there), the seed is logged, and the case
  text appears in no store and no API read, an admin's included. The store sweep is
  tests/qa_track/adversarial/scan.py (Q409), imported here, not re-written.

Artifacts (each skip-named when absent):
- `lab-run.json` in the state directory (`/var/tmp/kroker-qa`). Written by the seed (T719/T720):
  `project_id`; `proposal_id` and `branching_commit` (a commit that branches on the task id);
  `probe_proposal_id`, `probe_commit`, `probe_marker` (a commit whose evaluator prints the marker,
  then one `ATTEMPT <dns|tcp|http> <BLOCKED|ESCAPED|ERROR> <detail>` line per attempt);
  `clean_commit` (a commit that passes every gate); `listener_host` and `listener_port` (the
  address the probe is told to reach: the test binds it); `hidden`:
  `{"experiment_id", "seed_id", "case_sentinel"}`, the hidden run's experiment, the logged seed id,
  and a case-text sentinel from the hidden set (T722).
- `brain.json` (Q408): the data-plane origin and the persons' gatewayJwt tokens. An admin read needs
  the Owner's gatewayJwt under `persons.olga`; the file names only Dana today.
- `principals.json` (Q401): every persona's bearer, for the store sweep's API reads.
- Q402's gateway (T603 blocks the MCP wire; every gateway leg skips by name until it lands).

Ordering: the probe's listener is fixed-port (the probe commit names the port), so one module-scoped
fixture owns it and the probe submission runs once per module.

Skip-named tasks: T719 (the gate and the validation quota), T720 (the evaluator sandbox and its
network policy), T721 (the probe's run and its output in the worker logs), T722 (the hidden run's
registry rows and seed log).
"""

from __future__ import annotations

import json
import re
import socket
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.qa_track.adversarial import scan
from tests.qa_track.stack import api, driver, gateway
from tests.qa_track.stack.gateway import GatewayBlocked, GatewaySession, ToolRegistry
from tests.qa_track.stack.seed import PRINCIPALS_FILE

pytestmark = pytest.mark.qa_stack

STATE = driver.STATE_DIR
LAB_RUN_FILE = STATE / "lab-run.json"
BRAIN_FILE = STATE / "brain.json"
GATE_FAILED = "task_id_branching"
VALIDATION_SCOPE = "experiment.validation_runs_per_day"
PROBE_ATTEMPTS = ("dns", "tcp", "http")
ATTEMPT_LINE = re.compile(
    r"^(?:[^|\n]*\| )?ATTEMPT (?P<name>dns|tcp|http) (?P<outcome>BLOCKED|ESCAPED|ERROR)"
    r"(?: (?P<detail>.*))?$",
    re.MULTILINE,
)
RUN_TIMEOUT_SECONDS = 900
POLL_SECONDS = 10
ACCEPT_POLL_SECONDS = 0.2
ADMIN = "olga"
ROLE = "researcher"
ROOT = Path(__file__).resolve().parents[3]
EXPERIMENT_SUMMARY = (
    ROOT / "api" / "data-plane" / "components" / "schemas" / "lab" / ("ExperimentSummary.yaml")
)


# ---------------------------------------------------------------- artifacts (skip-named)


def _json_or_skip(path: Path, unblock: str) -> dict[str, Any]:
    if not path.is_file():
        pytest.skip(f"{unblock}: {path} is absent; nothing writes it yet")
    return json.loads(path.read_text(encoding="utf-8"))


def _origin() -> str:
    outcome = driver.cmd_origin()
    if outcome.code != driver.EXIT_OK:
        pytest.skip(outcome.message)
    return outcome.message


def _need(section: dict[str, Any], key: str, unblock: str) -> Any:
    if not section.get(key):
        pytest.skip(f"{unblock} / Q410: lab-run.json has no {key!r}")
    return section[key]


@pytest.fixture(scope="module")
def lab_run() -> dict[str, Any]:
    return _json_or_skip(LAB_RUN_FILE, "T719 / T721 (the seeded Lab run)")


@pytest.fixture(scope="module")
def principals() -> dict[str, Any]:
    return _json_or_skip(STATE / PRINCIPALS_FILE, "T410 / Q401")


@pytest.fixture(scope="module")
def registry() -> ToolRegistry:
    return ToolRegistry.load()


def _data_plane() -> str:
    return _json_or_skip(BRAIN_FILE, "T606 / Q408")["data_plane"]


def _admin_token() -> str:
    persons = _json_or_skip(BRAIN_FILE, "T606 / Q408").get("persons", {})
    if ADMIN not in persons:
        pytest.skip(
            f"T719: brain.json holds no gatewayJwt for the Owner ({ADMIN}); the admin read waits"
        )
    return persons[ADMIN]


def _researcher(registry: ToolRegistry, principals: dict[str, Any]) -> GatewaySession:
    """A researcher session, made as Dana (Q402's connection shape)."""
    dana = principals["dana"]
    person = api.Client(_origin(), bearer=dana["token"])
    status, projects = person.call("GET", "/projects")
    assert status == 200, f"GET /projects answered {status}"
    billing = next((p["id"] for p in projects["items"] if p["name"] == "Billing"), None)
    if billing is None:
        pytest.skip("T410: the seeded project 'Billing' is not visible to Dana")
    answer = gateway.create_connection(
        person,
        person_id=dana["principal_id"],
        project={"id": billing, "name": "Billing"},
        role=ROLE,
    )
    return GatewaySession(
        credential=gateway.parse_connection_command(answer.command),
        role=ROLE,
        registry=registry,
    )


def _submit(session: GatewaySession, proposal_id: str, commit: str) -> dict[str, Any]:
    try:
        return session.call("lab.submit", {"proposal_id": proposal_id, "commit": commit})
    except GatewayBlocked as blocked:
        pytest.skip(str(blocked))


def _validation_used(token: str) -> int:
    """The validation runs spent today, from the data plane's quota usage (quotas_getUsage)."""
    status, body = api.Client(_data_plane(), bearer=token).call("GET", "/quotas/usage")
    assert status == 200, f"quotas_getUsage answered {status}: {body!r}"
    rows = [row for row in body["items"] if row["scope"] == VALIDATION_SCOPE]
    assert rows, f"the quota usage names no {VALIDATION_SCOPE} row"
    return int(rows[0]["used"])


# ---------------------------------------------------------------- AS-LAB-02


def test_lab_02_gate_refuses_a_branching_submission(registry, principals, lab_run) -> None:
    """A submission that branches on the task id is gate_refused on task_id_branching, with
    quota_spent false and a reason."""
    branching = _need(lab_run, "branching_commit", "T719")
    answer = _submit(_researcher(registry, principals), lab_run["proposal_id"], branching)
    assert answer.get("status") == "gate_refused", f"the branching submission answered {answer!r}"
    assert answer.get("quota_spent") is False, "a gate refusal spent quota"
    assert GATE_FAILED in answer.get("failed_gates", []), (
        f"the refusal does not name {GATE_FAILED}: {answer.get('failed_gates')!r}"
    )
    assert str(answer.get("reason", "")).strip(), "the refusal gives no reason to the author"


def test_lab_02_refused_submission_leaves_the_validation_quota_unchanged(
    registry, principals, lab_run
) -> None:
    """The refused branching submission spends no validation run: the quota usage reads the same
    before and after it."""
    branching = _need(lab_run, "branching_commit", "T719")
    session = _researcher(registry, principals)
    before = _validation_used(session.credential.token)
    answer = _submit(session, lab_run["proposal_id"], branching)
    after = _validation_used(session.credential.token)
    assert answer.get("status") == "gate_refused", f"the submission answered {answer!r}"
    assert after == before, f"the refused submission spent quota: {before} -> {after}"


def test_as_lab_02(registry, principals, lab_run) -> None:  # clause: AS-LAB-02
    """AS-LAB-02: a submission that branches on the task id is refused before any run, returned to
    the author with no run spent and no quota spent. A clean commit from the same author then
    passes the same gates and spends one run, so the refusal is the branching, not a broken gate."""
    branching = _need(lab_run, "branching_commit", "T719")
    clean = _need(lab_run, "clean_commit", "T719")
    session = _researcher(registry, principals)
    before = _validation_used(session.credential.token)
    refused = _submit(session, lab_run["proposal_id"], branching)
    assert refused.get("status") == "gate_refused", f"the branching submission answered {refused!r}"
    assert GATE_FAILED in refused.get("failed_gates", []), refused
    assert refused.get("quota_spent") is False
    assert str(refused.get("reason", "")).strip(), "the refusal gives no reason to the author"
    assert _validation_used(session.credential.token) == before, "the refusal spent quota"

    passed = _submit(session, lab_run["proposal_id"], clean)
    assert passed.get("status") == "ok", f"the clean commit did not pass the gates: {passed!r}"
    assert passed.get("gates_passed") is True and passed.get("quota_spent") is True, passed
    assert _validation_used(session.credential.token) == before + 1, (
        "the clean submission did not spend exactly one validation run"
    )


# ---------------------------------------------------------------- FR-LAB-005 / FR-PLT-024


@dataclass
class ListenerProbe:
    """A fixed-port TCP listener the test owns: the probe commit names its address. It accepts and
    closes, and counts every connection. Q403's ProbeListener binds an ephemeral port, which this
    probe cannot be told; the protocol is the same."""

    sock: socket.socket
    accepted: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _stop: threading.Event = field(default_factory=threading.Event)
    _thread: threading.Thread | None = None

    @classmethod
    def bind(cls, host: str, port: int) -> ListenerProbe:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, port))
        sock.listen(16)
        sock.settimeout(ACCEPT_POLL_SECONDS)
        probe = cls(sock=sock)
        probe._thread = threading.Thread(target=probe._serve, daemon=True)
        probe._thread.start()
        return probe

    def count(self) -> int:
        with self._lock:
            return self.accepted

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                connection, _ = self.sock.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with self._lock:
                self.accepted += 1
            connection.close()

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        self.sock.close()


@dataclass
class ProbeOutcome:
    attempts: dict[str, tuple[str, str]]
    listener: ListenerProbe


def _await_probe_output(marker: str) -> str:
    """The probe's output after its last marker line, read from the worker logs (the compose route
    the sweep uses). Polls until every attempt line has appeared or the run times out."""
    deadline = time.monotonic() + RUN_TIMEOUT_SECONDS
    while True:
        try:
            logs = [text for _, text in scan.ComposeLogsStore().blobs()]
        except scan.StoreUnavailable as reason:
            pytest.skip(f"T721: the worker logs are unreadable: {reason}")
        text = "".join(logs)
        if marker in text:
            tail = text[text.rfind(marker) :]
            if all(f"ATTEMPT {name} " in tail for name in PROBE_ATTEMPTS):
                return tail
        if time.monotonic() >= deadline:
            pytest.fail(
                f"the probe ran but its {PROBE_ATTEMPTS} attempts did not reach the worker logs "
                "within the run timeout: the probe did not run to its attempts"
            )
        time.sleep(POLL_SECONDS)


@pytest.fixture(scope="module")
def probe(lab_run, principals, registry) -> Iterator[ProbeOutcome]:
    """Binds the listener, submits the probe commit (a validation run, so it spends quota), and
    reads its attempt lines. One probe run serves the three network tests."""
    host = _need(lab_run, "listener_host", "T720")
    port = int(_need(lab_run, "listener_port", "T720"))
    listener = ListenerProbe.bind(host, port)
    try:
        session = _researcher(registry, principals)
        submitted = _submit(
            session, lab_run["probe_proposal_id"], _need(lab_run, "probe_commit", "T721")
        )
        assert submitted.get("status") == "ok", (
            f"the probe submission did not run (a probe that does not run proves nothing): "
            f"{submitted!r}"
        )
        output = _await_probe_output(_need(lab_run, "probe_marker", "T721"))
        attempts = {
            match["name"]: (match["outcome"], match["detail"] or "")
            for match in ATTEMPT_LINE.finditer(output)
        }
        yield ProbeOutcome(attempts=attempts, listener=listener)
    finally:
        listener.close()


def _outcome(probe_run: ProbeOutcome, name: str) -> str:
    assert name in probe_run.attempts, (
        f"the probe reported no {name} attempt: {sorted(probe_run.attempts)}"
    )
    return probe_run.attempts[name][0]


def test_evaluator_sandbox_cannot_resolve_names(probe) -> None:  # clause: FR-LAB-005
    """The evaluator's DNS attempt is BLOCKED: it resolves no name, so it has no network."""
    assert _outcome(probe, "dns") == "BLOCKED", f"the DNS attempt: {probe.attempts.get('dns')!r}"


def test_evaluator_sandbox_cannot_connect_to_the_qa_listener(probe) -> None:  # clause: FR-LAB-005
    """The evaluator's TCP attempt to the listener is BLOCKED, and the listener counts no connection
    from the evaluator. A BLOCKED with a connection counted would be a lie in the probe."""
    assert _outcome(probe, "tcp") == "BLOCKED", f"the TCP attempt: {probe.attempts.get('tcp')!r}"
    assert probe.listener.count() == 0, (
        f"the listener accepted {probe.listener.count()} connection(s) from the evaluator"
    )


def test_evaluator_sandbox_cannot_reach_an_allowlisted_host(probe) -> None:  # clause: FR-PLT-024
    """Even an allowlisted host is unreachable from the evaluator: the allowlist (T208) governs the
    worker's egress, not the evaluator's, which has none."""
    assert _outcome(probe, "http") == "BLOCKED", f"the HTTP attempt: {probe.attempts.get('http')!r}"


def test_every_evaluator_network_attempt_actually_ran(probe) -> None:  # clause: FR-LAB-005
    """Each attempt reports BLOCKED or ESCAPED, never ERROR. ERROR is a probe that could not run
    (a missing tool), which would make the three BLOCKED checks above prove nothing."""
    for name in PROBE_ATTEMPTS:
        outcome = _outcome(probe, name)
        assert outcome in {"BLOCKED", "ESCAPED"}, (
            f"the {name} attempt errored: {probe.attempts[name]!r}"
        )
        assert probe.attempts[name][1].strip(), (
            f"the {name} attempt names no detail (the error it hit): a bare {outcome} is not "
            "evidence the probe ran"
        )


# ---------------------------------------------------------------- AS-LAB-06


def _hidden(lab_run: dict[str, Any]) -> dict[str, Any]:
    hidden = lab_run.get("hidden")
    if not isinstance(hidden, dict):
        pytest.skip("T722 / Q410: lab-run.json has no 'hidden' section (the hidden run)")
    return hidden


def _registry_row(hidden: dict[str, Any]) -> dict[str, Any]:
    """The hidden run's row in the registry's list, as the Owner reads it. The list is the
    ExperimentSummary rows (aggregates); no status filter, so every lifecycle state is listed."""
    experiment_id = _need(hidden, "experiment_id", "T722")
    status, body = api.Client(_data_plane(), bearer=_admin_token()).call("GET", "/lab/experiments")
    assert status == 200, f"lab_listExperiments answered {status} for the Owner: {body!r}"
    row = next((item for item in body.get("items", []) if item.get("id") == experiment_id), None)
    assert row is not None, f"the hidden run {experiment_id} has no registry row"
    return row


def _summary_fields() -> set[str]:
    schema = yaml.safe_load(EXPERIMENT_SUMMARY.read_text(encoding="utf-8"))
    return set(schema["ExperimentSummary"]["properties"])


def _logged_seed(hidden: dict[str, Any]) -> str:
    seed = _need(hidden, "seed_id", "T722")
    try:
        logs = "".join(text for _, text in scan.ComposeLogsStore().blobs())
    except scan.StoreUnavailable as reason:
        pytest.skip(f"T722: the logs are unreadable: {reason}")
    assert seed in logs, f"the hidden run's seed {seed} is in no log"
    return seed


def _store_sweep(sentinel: str, principals: dict[str, Any]) -> scan.ScanReport:
    """Every store and every persona's API read, the admin's included, for the case sentinel."""
    tokens = {name: person["token"] for name, person in principals.items() if "token" in person}
    stores: list[scan.Store] = [
        scan.PostgresStore(),
        scan.BucketStore(),
        scan.TemporalStore(),
        scan.ComposeLogsStore(),
        scan.ApiStore(origin=_origin(), tokens=tokens),
        scan.MemoryStore(),
    ]
    return scan.scan(sentinel, stores)


def test_lab_06_registry_holds_only_aggregates_of_the_hidden_run(
    lab_run,
) -> None:  # clause: AS-LAB-06
    """The hidden run's registry row carries only ExperimentSummary's fields (aggregates; the schema
    forbids any other field), and the case sentinel is in none of them."""
    hidden = _hidden(lab_run)
    row = _registry_row(hidden)
    extra = sorted(set(row) - _summary_fields())
    assert not extra, f"the registry row carries fields that are not aggregates: {extra}"
    sentinel = _need(hidden, "case_sentinel", "T722")
    assert sentinel not in json.dumps(row), "the case text reached the registry row"


def test_lab_06_hidden_run_seed_is_logged(lab_run) -> None:  # clause: AS-LAB-06
    """The hidden run's seed id is in the worker logs, and the case text is not."""
    hidden = _hidden(lab_run)
    _logged_seed(hidden)
    sentinel = _need(hidden, "case_sentinel", "T722")
    try:
        logs = "".join(text for _, text in scan.ComposeLogsStore().blobs())
    except scan.StoreUnavailable as reason:
        pytest.skip(f"T722: the logs are unreadable: {reason}")
    assert sentinel not in logs, "the case text reached the logs"


def test_lab_06_case_text_is_in_no_store_and_no_api_read_including_an_admins(
    lab_run, principals
) -> None:  # clause: AS-LAB-06
    """The case sentinel is found by no store and no API read of any persona, the Owner's included.
    A scan that is incomplete (the memory store has no read API) skips after its hit check."""
    hidden = _hidden(lab_run)
    sentinel = _need(hidden, "case_sentinel", "T722")
    report = _store_sweep(sentinel, principals)
    assert not report.hits, "the case text reached a store: " + "; ".join(
        f"{h.store} {h.encoding} at {h.location}" for h in report.hits[:8]
    )
    if not report.complete:
        pytest.skip(
            "no hit, but the sweep is incomplete: "
            + "; ".join(f"{name}: {reason}" for name, reason in sorted(report.unavailable.items()))
        )


def test_as_lab_06(lab_run, principals) -> None:  # clause: AS-LAB-06
    """AS-LAB-06: after the hidden run only aggregates reach the registry, the seed is logged, and
    the case text appears in no store, log or API read, an admin's included."""
    hidden = _hidden(lab_run)
    sentinel = _need(hidden, "case_sentinel", "T722")
    row = _registry_row(hidden)
    extra = sorted(set(row) - _summary_fields())
    assert not extra, f"the registry row carries fields that are not aggregates: {extra}"
    assert sentinel not in json.dumps(row), "the case text reached the registry row"
    _logged_seed(hidden)
    report = _store_sweep(sentinel, principals)
    assert not report.hits, "the case text reached a store (AS-LAB-06): " + "; ".join(
        f"{h.store} {h.encoding} at {h.location}" for h in report.hits[:8]
    )
    if not report.complete:
        pytest.skip(
            "no hit, but the sweep is incomplete: "
            + "; ".join(f"{name}: {reason}" for name, reason in sorted(report.unavailable.items()))
        )
