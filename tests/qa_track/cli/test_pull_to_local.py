"""Q313: the pull-to-local flow. AS-RUN-05 and AS-RUN-06 (spec-work.md).

Stack tier (`qa_stack`). Dana pulls T-04 with the CLI; the run waits under the task's lock; the
branch is fetched to a local clone; Tess's pull is refused; Dana pushes back; the run continues.

Driver interface assumed from tasks-qa.md (Q401) and qa/e2e/support/target.ts; each assumption is
named where it is used, and each fixture skips with the unblock name when its prerequisite is
absent. A prerequisite that is present but incomplete fails by name instead of skipping:

- `python -m tests.qa_track.stack.driver up|seed|origin` (Q401). `up` and `seed` write
  `/var/tmp/kroker-qa/stack.json` (key `baseURL`) and `/var/tmp/kroker-qa/principals.json`
  (`{persona: {"token": ...}}`). `origin` prints the git origin URL that holds `task/T-04`.
- The CLI's `pull` and `push` commands (T517), with `--run`, `--task` and (push) `--fencing`. The
  server setting and the token channel are discovered from `--help`, as Q312's conftest does. The
  flag names are checked against `--help`, not assumed.
- The task-lock endpoints (T510 and T522): `work_pullTask`, `work_pushTask` in api-v1.0.0.

Contract facts these tests bind to:

- A pull answers the TaskLock: `locked`, the `holder` (an object: `display_name`), the `fencing`
  value, `expires_at` eight hours on, and the `branch` (work_pullTask.ok). Its refusal for a task
  another person holds is 409 `task_locked` (work_pullTask.task-locked-409).
- The run read's `waiting_on` is the waiting party's name, or null when nothing waits (RunCard).
  The run's state is `outcome` (`running` is an outcome), not `state`. The read does not carry the
  lock's expiry, so the expiry is checked in the CLI's pull output.
- A push body is `{fencing: string}` (TaskFencing). A wrong or stale value is 409 `lock_not_held`
  (work_pushTask.lock-not-held-409).
- The run graph's nodes carry `id`, `status` (pending, active, done, blocked, failed, skipped).
  The contract's example graph names triage, plan, code and review. It names no frozen-tests node
  and no QA node: AS-RUN-06's "frozen tests run, then review and QA" binds to nodes the contract
  does not yet name, so those legs fail by name until the graph carries them.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from tests.qa_track.cli.conftest import (
    HELP_COMMANDS,
    CliSurface,
    ServerSetting,
    build_env,
    discover_server_setting,
)

pytestmark = pytest.mark.qa_stack

REPO = Path(__file__).resolve().parents[3]
STATE = Path("/var/tmp/kroker-qa")
STACK_FILE = STATE / "stack.json"
PRINCIPALS_FILE = STATE / "principals.json"
DRIVER = REPO / "tests" / "qa_track" / "stack" / "driver.py"
DRIVER_MODULE = "tests.qa_track.stack.driver"

API = "/api/v1"
RUN = "feature-billing-rate-limit"
TASK = "T-04"
BRANCH = f"task/{TASK}"
PULL = f"/runs/{RUN}/tasks/{TASK}/pull"
PUSH = f"/runs/{RUN}/tasks/{TASK}/push"
LOCK_HOURS = 8
LOCK_TOLERANCE = timedelta(minutes=10)
SUBPROCESS_TIMEOUT = 300
GIT_TIMEOUT = 120
GRAPH_WAIT_SECONDS = 120
GRAPH_POLL_SECONDS = 2

# The pull and push flags AS-RUN-05/06 pass. Each must appear in the command's own --help.
PULL_FLAGS = ("--run", "--task")
PUSH_FLAGS = ("--run", "--task", "--fencing")

_TOKEN_FLAG = re.compile(r"--token[ =]([A-Z][A-Z0-9_]*)")
_TOKEN_ENV = re.compile(r"\b([A-Z][A-Z0-9_]*TOKEN)\b")
_ISO = re.compile(r"\b\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})\b")

# The API is the stack's own origin: a proxy named in the environment must not route it.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        pytest.fail(
            f"{path} is unreadable or not JSON ({error}); rewrite it with the driver (Q401)"
        )


def _key() -> str:
    return str(uuid.uuid4())


def _as_dict(body: Any) -> dict[str, Any]:
    """A response body as a dict. A non-object body is a failure of the contract, read as empty."""
    return body if isinstance(body, dict) else {}


def _git(args: Sequence[str], timeout: int = GIT_TIMEOUT) -> subprocess.CompletedProcess[str]:
    """One git call that never prompts for credentials (a prompt would hang the leg)."""
    return subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        timeout=timeout,
        check=False,
    )


@dataclass(frozen=True)
class Stack:
    """The stack the driver brought up and seeded: the base URL, the git origin, and each persona's
    token from principals.json."""

    base_url: str
    origin: str
    principals: Mapping[str, Any]

    def token(self, persona: str) -> str:
        entry = self.principals.get(persona)
        token = entry.get("token") if isinstance(entry, dict) else None
        if not isinstance(token, str) or not token:
            pytest.fail(
                f"principals.json has no token for {persona!r}; the seed (Q401) writes one per "
                'persona as {persona: {"token": ...}}'
            )
        return token


@pytest.fixture(scope="module")
def stack() -> Stack:
    if not DRIVER.is_file():
        pytest.skip(
            f"the stack driver {DRIVER.relative_to(REPO)} is absent: Q401 writes it "
            f"(python -m {DRIVER_MODULE} up|seed|origin)"
        )
    for path in (STACK_FILE, PRINCIPALS_FILE):
        if not path.is_file():
            pytest.skip(
                f"{path} is absent: bring the stack up and seed it (Q401: python -m "
                f"{DRIVER_MODULE} up, then ... seed)"
            )
    base = _read_json(STACK_FILE).get("baseURL")
    if not isinstance(base, str) or not base.startswith("http"):
        pytest.fail(f"{STACK_FILE} has no HTTP baseURL; rewrite it with the driver (Q401)")
    origin = subprocess.run(
        [sys.executable, "-m", DRIVER_MODULE, "origin"],
        cwd=REPO,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=SUBPROCESS_TIMEOUT,
        check=False,
    )
    if origin.returncode != 0 or not origin.stdout.strip():
        pytest.fail(
            f"`driver origin` did not name the git origin (exit {origin.returncode}): "
            f"{origin.stderr[-400:]!r}"
        )
    return Stack(base, origin.stdout.strip(), _read_json(PRINCIPALS_FILE))


@pytest.fixture
def reseeded(stack: Stack) -> Stack:
    """Each test starts from the seeded state: T-04 unlocked. Without it, one test's pull would
    refuse the next (task_locked, by the caller). The seed resets the QA run (assumed; Q401).

    Requested after `cli` in every test: a capability skip happens before the stack is touched."""
    done = subprocess.run(
        [sys.executable, "-m", DRIVER_MODULE, "seed"],
        cwd=REPO,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=SUBPROCESS_TIMEOUT,
        check=False,
    )
    if done.returncode != 0:
        pytest.fail(f"`driver seed` failed (exit {done.returncode}): {done.stderr[-400:]!r}")
    return stack


@dataclass(frozen=True)
class CliDriver:
    """The CLI as a subprocess, pointed at the stack's origin through the discovered setting."""

    surface: CliSurface
    setting: ServerSetting
    token_kind: str
    token_name: str

    def run(
        self,
        argv: Sequence[str],
        stack: Stack,
        persona: str,
        graph_store: Path,
    ) -> subprocess.CompletedProcess[str]:
        full, extra = self.setting.apply(argv, stack.base_url)
        token = stack.token(persona)
        if self.token_kind == "flag":
            full = [*full, self.token_name, token]
            overrides: dict[str, str | None] = dict(extra)
        else:
            overrides = {**extra, self.token_name: token}
        return subprocess.run(
            [sys.executable, "-m", "sdlc.cli", *full],
            cwd=REPO,
            env=build_env(graph_store, overrides),
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=SUBPROCESS_TIMEOUT,
            check=False,
        )


def _help(command: tuple[str, ...]) -> str:
    """The command's --help on stdout. A command the CLI lacks prints its usage to stderr with an
    error, so its stdout is empty and the verb check below skips it by name."""
    completed = subprocess.run(
        [sys.executable, "-m", "sdlc.cli", *command, "--help"],
        cwd=REPO,
        env=build_env(Path("/nonexistent-graph-store")),
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=180,
        check=False,
    )
    return completed.stdout


@pytest.fixture(scope="module")
def cli(stack: Stack) -> CliDriver:
    helps = {command: _help(command) for command in (*HELP_COMMANDS, ("pull",), ("push",))}
    if "usage:" not in helps[()]:
        pytest.fail(
            "the top-level `python -m sdlc.cli --help` printed no usage: the CLI does not run"
        )
    surface = CliSurface(helps)
    setting = discover_server_setting(helps)
    if setting is None:
        pytest.skip("the CLI's --help names no server setting: T517 adds it")
    for verb, flags in ((("pull",), PULL_FLAGS), (("push",), PUSH_FLAGS)):
        if not surface.has_verb(verb):
            pytest.skip(f"the CLI has no `{verb[0]}` command: T517 adds it (with T510/T522)")
        missing = [flag for flag in flags if not re.search(rf"{re.escape(flag)}\b", helps[verb])]
        assert not missing, (
            f"`{verb[0]} --help` names no {missing}: AS-RUN-05/06 pass those flags. T517 must add "
            "them to the command, not a different spelling"
        )
    text = "\n".join(helps.values())
    flag = _TOKEN_FLAG.search(text)
    if flag is not None:
        return CliDriver(surface, setting, "flag", "--token")
    env = _TOKEN_ENV.search(text)
    if env is not None:
        return CliDriver(surface, setting, "env", env.group(1))
    pytest.skip(
        "the CLI's --help names no token channel (a --token flag or *_TOKEN): T517 adds one"
    )


def _api(
    stack: Stack, method: str, path: str, persona: str, body: Any = None, key: str | None = None
) -> tuple[int, Any]:
    """One request as `persona`, with its token. A refusal is returned as its status and body."""
    headers = {"Authorization": f"Bearer {stack.token(persona)}", "Accept": "application/json"}
    if key is not None:
        headers["Idempotency-Key"] = key
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        stack.base_url.rstrip("/") + API + path, data=data, method=method, headers=headers
    )
    try:
        with _OPENER.open(request, timeout=30) as response:
            return response.status, _json_or_text(response.read())
    except urllib.error.HTTPError as error:
        return error.code, _json_or_text(error.read())


def _json_or_text(raw: bytes) -> Any:
    text = raw.decode("utf-8", errors="replace")
    try:
        return json.loads(text) if text else None
    except ValueError:
        return {"raw": text}


def _holder_name(stack: Stack) -> str:
    """Dana's own display name, from her identity (GET /me). The run card's `waiting_on` must equal
    it: the name is read, not guessed."""
    status, me = _api(stack, "GET", "/me", "dana")
    name = _as_dict(me).get("display_name")
    assert status == 200 and isinstance(name, str) and name, (
        f"GET /me as Dana answered {status} {me!r}; the holder's name cannot be read"
    )
    return name


def _expiry_stamps(text: str) -> list[datetime]:
    """The timestamps on the output lines that name the lock's expiry. A timestamp on any other line
    (a start time, a log stamp) does not count as the expiry."""
    stamps: list[datetime] = []
    for line in text.splitlines():
        if not re.search(r"expir", line, re.IGNORECASE):
            continue
        for match in _ISO.findall(line):
            stamps.append(datetime.fromisoformat(match.replace("Z", "+00:00")))
    return stamps


def _graph_nodes(stack: Stack) -> tuple[int, dict[str, dict[str, Any]]]:
    status, graph = _api(stack, "GET", f"/runs/{RUN}/graph", "dana")
    raw = _as_dict(graph).get("nodes", [])
    nodes = (
        {str(n.get("id")): n for n in raw if isinstance(n, dict)} if isinstance(raw, list) else {}
    )
    return status, nodes


def _named(nodes: Mapping[str, Mapping[str, Any]], word: str) -> list[str]:
    """Node ids whose id or type names `word` (for example `test` or `qa`)."""
    return sorted(
        node_id
        for node_id, node in nodes.items()
        if word in node_id.lower() or word in str(node.get("type", "")).lower()
    )


def _active_or_done(nodes: Mapping[str, Mapping[str, Any]], ids: Sequence[str]) -> bool:
    return bool(ids) and all(nodes[i].get("status") in {"active", "done"} for i in ids)


def test_as_run_05(cli, reseeded, tmp_path):  # clause: AS-RUN-05
    """AS-RUN-05 (spec-work.md): Dana pulls T-04 to local. The run waits under a lock whose expiry
    is eight hours on, the task branch is handed to her machine, and nobody else can pull it."""
    stack = reseeded
    pulled = cli.run(("pull", "--run", RUN, "--task", TASK), stack, "dana", tmp_path / "graphs")
    assert pulled.returncode == 0, (
        f"the CLI pull exited {pulled.returncode}; stderr tail {pulled.stderr[-500:]!r}"
    )

    # Given the lock, the run waits under the holder: waiting_on is Dana's own display name.
    holder = _holder_name(stack)
    status, run = _api(stack, "GET", f"/runs/{RUN}", "dana")
    assert status == 200, f"the run read answered {status}: {run!r}"
    waiting = _as_dict(run).get("waiting_on")
    assert waiting == holder, (
        f"the run does not wait under Dana's lock: waiting_on is {waiting!r}, expected the "
        "holder's "
        f"name {holder!r}. AS-RUN-05: the run waits under a lock while Dana holds the task."
    )

    # Then the lock's expiry is shown: a line naming the expiry carries a timestamp eight hours on.
    # The run read carries no expiry, so the CLI's own output is the place it is shown.
    output = pulled.stdout + pulled.stderr
    stamps = _expiry_stamps(output)
    assert stamps, (
        "the CLI's output has no line that names the lock's expiry with an ISO timestamp. "
        'AS-RUN-05: the run waits with an expiry shown ("lock expires in 8h"). '
        f"Output tail: {output[-400:]!r}"
    )
    now = datetime.now(UTC)
    remaining = [stamp - now for stamp in stamps]
    assert any(abs(left - timedelta(hours=LOCK_HOURS)) <= LOCK_TOLERANCE for left in remaining), (
        f"no expiry line in the CLI's output is {LOCK_HOURS}h from now (the contract's default, "
        f"F-T51-5); the expiry lines are {[str(left) for left in remaining]}"
    )

    # Then nobody else can pull it: Tess's pull is refused with the task_locked problem ...
    status, refused = _api(stack, "POST", PULL, "tess", body=None, key=_key())
    assert status == 409 and _as_dict(refused).get("code") == "task_locked", (
        f"Tess's pull was answered {status} {refused!r}, not 409 task_locked. AS-RUN-05: nobody "
        "else can pull the task."
    )
    # ... and the refusal did not move the lock: the run still waits under Dana.
    status, after = _api(stack, "GET", f"/runs/{RUN}", "dana")
    assert _as_dict(after).get("waiting_on") == holder, (
        f"after Tess's refused pull the run waits on {_as_dict(after).get('waiting_on')!r}, not "
        f"{holder!r}: a refused pull must not change the holder"
    )

    # Then the task branch is handed to Dana's machine: the local clone holds the origin's head.
    local = tmp_path / "local"
    init = _git(["init", "-q", str(local)], timeout=60)
    assert init.returncode == 0, f"git init failed (exit {init.returncode}): {init.stderr[-300:]!r}"
    fetched = _git(["-C", str(local), "fetch", "-q", stack.origin, f"{BRANCH}:refs/heads/{BRANCH}"])
    assert fetched.returncode == 0, (
        f"the task branch {BRANCH} did not fetch from {stack.origin} (exit {fetched.returncode}): "
        f"{fetched.stderr[-400:]!r}"
    )
    remote = _git(["ls-remote", stack.origin, f"refs/heads/{BRANCH}"])
    remote_sha = (
        remote.stdout.split()[0] if remote.returncode == 0 and remote.stdout.strip() else ""
    )
    assert remote_sha, (
        f"the origin has no {BRANCH} to hand over (ls-remote exit {remote.returncode})"
    )
    local_sha = _git(["-C", str(local), "rev-parse", f"refs/heads/{BRANCH}"]).stdout.strip()
    assert local_sha == remote_sha, (
        f"the fetched {BRANCH} is {local_sha!r}, not the origin's head {remote_sha!r}"
    )


def test_as_run_06(cli, reseeded, tmp_path):  # clause: AS-RUN-06
    """AS-RUN-06 (spec-work.md): T-04 pulled, Dana pushes back. The task's frozen tests run, then
    review and QA, and the run continues: the lock is gone and the run is no longer waiting."""
    stack = reseeded

    # Given T-04 pulled. The pull is the Given, so it goes through the API, not the CLI under test.
    status, lock_body = _api(stack, "POST", PULL, "dana", body=None, key=_key())
    lock = _as_dict(lock_body)
    assert status == 200 and lock.get("locked") is True, (
        f"the Given pull was answered {status} {lock_body!r}; T-04 must be pulled before the push"
    )
    fencing = lock.get("fencing")
    assert isinstance(fencing, str) and fencing, "the pull answered no fencing value"

    # When Dana pushes back, naming the pull's fencing value, through the CLI.
    pushed = cli.run(
        ("push", "--run", RUN, "--task", TASK, "--fencing", fencing),
        stack,
        "dana",
        tmp_path / "graphs",
    )
    assert pushed.returncode == 0, (
        f"the CLI push exited {pushed.returncode}; stderr tail {pushed.stderr[-500:]!r}"
    )

    # Then the lock is gone: a push naming the same fencing value is refused as lock_not_held.
    status, gone = _api(stack, "POST", PUSH, "dana", body={"fencing": fencing}, key=_key())
    assert status == 409 and _as_dict(gone).get("code") == "lock_not_held", (
        f"after the push the lock still answers {status} {gone!r}; the push must end the pull"
    )

    # Then the run continues: no waiting party, and the run's outcome is still running.
    status, run = _api(stack, "GET", f"/runs/{RUN}", "dana")
    assert status == 200, f"the run read answered {status}: {run!r}"
    assert _as_dict(run).get("waiting_on") is None, (
        f"the run still waits on {_as_dict(run).get('waiting_on')!r} after the push"
    )
    assert _as_dict(run).get("outcome") == "running", (
        f"the run's outcome is {_as_dict(run).get('outcome')!r} after the push, not 'running'"
    )

    # Then the frozen tests run, then review, then QA. The graph can lag the push, so the nodes are
    # read until the review and the frozen-tests node are no longer pending, or the wait runs out.
    deadline = time.monotonic() + GRAPH_WAIT_SECONDS
    while True:
        status, nodes = _graph_nodes(stack)
        review_ids = ["review"] if "review" in nodes else []
        tests_ids = _named(nodes, "test")
        if (
            status != 200
            or (_active_or_done(nodes, review_ids) and _active_or_done(nodes, tests_ids))
            or time.monotonic() >= deadline
        ):
            break
        time.sleep(GRAPH_POLL_SECONDS)

    assert status == 200, f"the run graph answered {status}"
    assert "review" in nodes, f"the run graph has no review node; its nodes are {sorted(nodes)}"
    assert nodes["review"].get("status") in {"active", "done"}, (
        f"review is {nodes['review'].get('status')!r} after the push; AS-RUN-06 says the review "
        "runs after the frozen tests"
    )
    assert tests_ids, (
        f"the run graph names no frozen-tests node (its nodes are {sorted(nodes)}). AS-RUN-06's "
        "frozen tests have no node in the contract yet: a graph gap, named here, not a pass"
    )
    assert _active_or_done(nodes, tests_ids), (
        f"the frozen-tests node(s) {tests_ids} are "
        f"{[nodes[i].get('status') for i in tests_ids]} after the push; AS-RUN-06 says they run"
    )
    qa_ids = _named(nodes, "qa")
    assert qa_ids, (
        f"the run graph names no QA node (its nodes are {sorted(nodes)}). AS-RUN-06 says review "
        "then QA run: a graph gap, named here"
    )
    if nodes["review"].get("status") == "done":
        assert _active_or_done(nodes, qa_ids), (
            f"review is done but the QA node(s) {qa_ids} are "
            f"{[nodes[i].get('status') for i in qa_ids]}; QA runs after review"
        )
