"""Q505: the old-queue drain. FR-PLT-031; gate2-signoff section 3 (QA-5).

FR-PLT-031: "Renaming today's queues MUST drain, not cut over: old queues stay served until their
last run closes." No scenario row; this module's bindings are the FR text and the gate2 item.

The drill, in order (one module-scoped fixture, so the two tests read one drill):

1. The OLD image: the parent commit of T220 (routing on by default) is found by executing
   `git log --grep 'T220' -1 --format=%P`, never by reading a file. A scratch worktree is checked
   out
   at that parent, and the runtime image is built from it. The old image is the one that predates
   routing.
2. Install the old image, then start a run on the old harness queue. The run must have started
   on an old queue and have an activity underway before the upgrade.
3. Upgrade to the current image, where routing is on. Old queues must still have pollers right after
   the upgrade: a cut-over would leave none.
4. The run must complete while the old queues still have pollers (the drain window).
5. After the run closes, the old queues must have no poller, for either task-queue type.

Run-time bindings (each skip-named when absent):
- T220 has not landed when no commit on the branch names it: the parent is unknown, so the drill
  skips by name. Today this is the case.
- T117: docs/operations/production.md is absent (driver.cmd_up refuses without it).
- `drain.json` in the state directory, written by the drain drill (T203 / T220). Shape:
  {
    "old_queues": ["ai-sdlc", "ai-sdlc-harness"],
    "namespace": "default",
    "new_image_tag": "latest",
    "install": {"argv": [...]},
    "run": {"argv": [...], "workflow_line": "workflow "},
    "upgrade": {"argv": [...]}
  }
  The image tag travels in the environment (KROKER_IMAGE_TAG), not in argv: the compose file reads
  it. The old image is built locally under the tag OLD_TAG.

The old queue names come from `drain.json` `old_queues`, written by the drain drill from the old
image's own queue constants. The test does not import sdlc (test isolation), and it does not
hard-code
the names: today's `sdlc.task_queue.TASK_QUEUE` ("ai-sdlc") is the new default, not a source of the
old one.

Poller evidence: `temporal task-queue describe --task-queue Q --task-queue-type {activity,workflow}
--output json` through compose exec. Its `pollers` field is assumed (not verified against the pinned
Temporal CLI). A describe that fails is a failure, never an empty poller list.

Scratch worktree: created under the state directory, removed by the fixture's finaliser (the git
worktree metadata is removed with it). The worktree operations touch the shared repository's
worktree list; they do not change any branch or commit.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.qa_track.stack import driver, seed

pytestmark = pytest.mark.qa_stack

REPO = driver.REPO_ROOT
DRAIN_FILE = driver.STATE_DIR / "drain.json"
PRODUCTION_DOC = REPO / "docs" / "operations" / "production.md"
SCRATCH_WORKTREE = driver.STATE_DIR / "drain-old-worktree"
OLD_TAG = "qa-old-queue"
IMAGE_REPOSITORY = "ghcr.io/kit-kroker/kroker-worker"
# A commit that names T220 as a whole token (not T2201 or T22), matched with extended regex.
T220_PATTERN = "(^|[^0-9])T220([^0-9]|$)"
TEMPORAL_SERVICE = "temporal"
GIT_TIMEOUT_SECONDS = 120
BUILD_TIMEOUT_SECONDS = 2400
COMMAND_TIMEOUT_SECONDS = 900
RUN_TIMEOUT_SECONDS = 1800
DRAIN_TIMEOUT_SECONDS = 1800
POLL_SECONDS = 10
TASK_QUEUE_TYPES = ("activity", "workflow")
TERMINAL_EVENTS = (
    "WORKFLOW_EXECUTION_COMPLETED",
    "WORKFLOW_EXECUTION_FAILED",
    "WORKFLOW_EXECUTION_CANCELED",
    "WORKFLOW_EXECUTION_TERMINATED",
    "WORKFLOW_EXECUTION_TIMED_OUT",
)


# ---------------------------------------------------------------- subprocess hygiene


def _run(
    argv: list[str], *, timeout: int, cwd: Path = REPO, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - argv is constant or comes from the drill's artifact
        argv,
        cwd=cwd,
        env=driver.compose_environment(env if env is not None else dict(os.environ)),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _compose(
    *args: str, timeout: int = COMMAND_TIMEOUT_SECONDS
) -> subprocess.CompletedProcess[str]:
    return _run(["docker", "compose", "-p", driver.PROJECT_NAME, *args], timeout=timeout)


# ---------------------------------------------------------------- the old image's parent


def _parent_of_t220() -> str:
    """The first parent of the commit that names T220, found by running git. Skips by name when no
    commit names it (T220 has not landed)."""
    found = _run(
        ["git", "log", "-E", "--grep", T220_PATTERN, "-1", "--format=%P"],
        timeout=GIT_TIMEOUT_SECONDS,
    )
    if found.returncode != 0:
        pytest.fail(f"git log could not find the T220 commit: {found.stderr.strip()[-300:]}")
    parents = found.stdout.split()
    if not parents:
        pytest.skip(
            "T220: no commit on this branch names T220, so its parent (the old image's source) is "
            "unknown; routing on by default has not landed"
        )
    return parents[0]


def _worktree_remove(path: Path) -> None:
    """Removes the scratch worktree if present; best effort, the drill's finaliser."""
    _run(["git", "worktree", "remove", "--force", str(path)], timeout=GIT_TIMEOUT_SECONDS)
    _run(["git", "worktree", "prune"], timeout=GIT_TIMEOUT_SECONDS)


def _worktree_add(path: Path, commit: str) -> None:
    _worktree_remove(path)
    added = _run(
        ["git", "worktree", "add", "--detach", str(path), commit],
        timeout=GIT_TIMEOUT_SECONDS,
    )
    assert added.returncode == 0, f"the scratch worktree at {commit} failed: {added.stderr[-300:]}"


# ---------------------------------------------------------------- the artifact and the reads


def _drain_config() -> dict[str, Any]:
    try:
        config = seed.read_json(
            DRAIN_FILE, unblock="T203 / T220 (the drain drill)", what=DRAIN_FILE.name
        )
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))
    if not isinstance(config, dict):
        pytest.skip(f"T203 / T220: {DRAIN_FILE.name} is not an object")
    queues = config.get("old_queues")
    if not isinstance(queues, list) or not queues:
        pytest.skip("T203: drain.json names no old_queues")
    for key in ("install", "run", "upgrade"):
        if not isinstance(config.get(key), dict) or not config[key].get("argv"):
            pytest.skip(f"T203 / T220: drain.json names no argv for {key!r}")
    if not config.get("new_image_tag"):
        pytest.skip("T220: drain.json names no new_image_tag; the upgrade target is unknown")
    new_queues = config.get("new_queues")
    if not isinstance(new_queues, list) or not new_queues:
        pytest.skip("T220: drain.json names no new_queues; the routed queues are unknown")
    if set(new_queues) & set(queues):
        pytest.fail(
            f"drain.json names the same queue as old and new: {set(new_queues) & set(queues)}"
        )
    return config


def _event_type(event: dict[str, Any]) -> str:
    return str(event.get("eventType", ""))


def _history(workflow_id: str, namespace: str) -> list[dict[str, Any]] | None:
    shown = _compose(
        "exec",
        "-T",
        TEMPORAL_SERVICE,
        "temporal",
        "workflow",
        "show",
        "--workflow-id",
        workflow_id,
        "--namespace",
        namespace,
        "--output",
        "json",
    )
    if shown.returncode != 0:
        return None
    try:
        document = json.loads(shown.stdout)
    except ValueError:
        return None
    events = document.get("events") if isinstance(document, dict) else None
    return events if isinstance(events, list) else None


def _started_queue(events: list[dict[str, Any]]) -> str | None:
    for event in events:
        if _event_type(event) == "WORKFLOW_EXECUTION_STARTED":
            attributes = event.get("workflowExecutionStartedEventAttributes") or {}
            return str((attributes.get("taskQueue") or {}).get("name", "")) or None
    return None


def _terminal(events: list[dict[str, Any]] | None) -> str | None:
    for event in events or []:
        if _event_type(event) in TERMINAL_EVENTS:
            return _event_type(event)
    return None


def _has_activity_start(events: list[dict[str, Any]]) -> bool:
    return any(_event_type(event) == "ACTIVITY_TASK_STARTED" for event in events)


def _pollers(queue: str, kind: str, namespace: str) -> list[dict[str, Any]]:
    """The pollers on one task queue of one type. A describe that fails fails the test: an error
    is not an empty poller list."""
    described = _compose(
        "exec",
        "-T",
        TEMPORAL_SERVICE,
        "temporal",
        "task-queue",
        "describe",
        "--task-queue",
        queue,
        "--task-queue-type",
        kind,
        "--namespace",
        namespace,
        "--output",
        "json",
    )
    if described.returncode != 0:
        pytest.fail(f"describing {kind} queue {queue!r} failed: {described.stderr.strip()[-300:]}")
    try:
        document = json.loads(described.stdout)
    except ValueError as error:
        pytest.fail(f"describing {kind} queue {queue!r} gave no JSON: {error}")
    return list(document.get("pollers") or []) if isinstance(document, dict) else []


def _all_pollers(queues: list[str], namespace: str) -> dict[str, list[dict[str, Any]]]:
    """Pollers keyed `<queue>/<type>`, for every old queue and both task-queue types."""
    return {
        f"{queue}/{kind}": _pollers(queue, kind, namespace)
        for queue in queues
        for kind in TASK_QUEUE_TYPES
    }


def _activity_queues(events: list[dict[str, Any]]) -> set[str]:
    """The task queues the history's scheduled activities were sent to."""
    queues: set[str] = set()
    for event in events:
        if _event_type(event) == "ACTIVITY_TASK_SCHEDULED":
            attributes = event.get("activityTaskScheduledEventAttributes") or {}
            name = str((attributes.get("taskQueue") or {}).get("name", ""))
            if name:
                queues.add(name)
    return queues


def _worker_image_id() -> str:
    """The image id the running worker container was started from."""
    listed = _compose("ps", "-q", "worker")
    container = listed.stdout.strip()
    assert container, "no worker container is running to read its image"
    inspected = _run(
        ["docker", "inspect", "-f", "{{.Image}}", container], timeout=COMMAND_TIMEOUT_SECONDS
    )
    assert inspected.returncode == 0, f"docker inspect failed: {inspected.stderr[-300:]}"
    return inspected.stdout.strip()


def _image_id(reference: str) -> str:
    inspected = _run(
        ["docker", "image", "inspect", "-f", "{{.Id}}", reference], timeout=COMMAND_TIMEOUT_SECONDS
    )
    assert inspected.returncode == 0, f"docker image inspect failed: {inspected.stderr[-300:]}"
    return inspected.stdout.strip()


def _busy(snapshot: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    return {key: len(value) for key, value in snapshot.items() if value}


# ---------------------------------------------------------------- the drill (one fixture)


@pytest.fixture(scope="module")
def drain() -> Iterator[dict[str, Any]]:
    if not PRODUCTION_DOC.is_file():
        pytest.skip(
            f"T117: {PRODUCTION_DOC.relative_to(REPO)} is absent; the stack cannot be installed"
        )
    config = _drain_config()
    queues: list[str] = list(config["old_queues"])
    namespace = config.get("namespace", "default")
    parent = _parent_of_t220()
    new_tag = str(config["new_image_tag"])
    new_queues: list[str] = list(config["new_queues"])

    try:
        _worktree_add(SCRATCH_WORKTREE, parent)
        built = _run(
            [
                "docker",
                "build",
                "--target",
                "runtime",
                "-t",
                f"{IMAGE_REPOSITORY}:{OLD_TAG}",
                str(SCRATCH_WORKTREE),
            ],
            timeout=BUILD_TIMEOUT_SECONDS,
        )
        assert built.returncode == 0, f"building the old image failed: {built.stderr[-400:]}"

        old_env = {**os.environ, "KROKER_IMAGE_TAG": OLD_TAG}
        installed = _run(config["install"]["argv"], timeout=COMMAND_TIMEOUT_SECONDS, env=old_env)
        assert installed.returncode == 0, (
            f"installing the old image failed: {installed.stderr[-400:]}"
        )

        started = _run(config["run"]["argv"], timeout=COMMAND_TIMEOUT_SECONDS, env=old_env)
        assert started.returncode == 0, f"the run did not start: {started.stderr[-400:]}"
        prefix = config["run"].get("workflow_line", "workflow ")
        workflow_id = next(
            (
                line[len(prefix) :].strip()
                for line in started.stdout.splitlines()
                if line.startswith(prefix)
            ),
            None,
        )
        if not workflow_id:
            pytest.fail(f"the run printed no {prefix.strip()!r} line naming its workflow")
        old_image = _image_id(f"{IMAGE_REPOSITORY}:{OLD_TAG}")
        assert _worker_image_id() == old_image, "the running worker is not the old image"

        deadline = time.monotonic() + RUN_TIMEOUT_SECONDS
        while True:
            events = _history(workflow_id, namespace) or []
            if _has_activity_start(events):
                break
            if time.monotonic() >= deadline:
                pytest.fail(f"run {workflow_id} never had an activity underway on the old image")
            time.sleep(POLL_SECONDS)
        started_on = _started_queue(events)
        assert started_on in queues, (
            f"the run started on {started_on!r}, not on an old queue {queues}: "
            "it cannot test the drain"
        )
        assert _activity_queues(events) & set(queues), (
            "the activity underway was scheduled on a new queue, so it is not drained from the old"
        )
        before = _busy(_all_pollers(queues, namespace))
        assert before, "no old queue had a poller before the upgrade (vacuous: nothing to drain)"

        new_env = {**os.environ, "KROKER_IMAGE_TAG": new_tag}
        upgraded = _run(config["upgrade"]["argv"], timeout=COMMAND_TIMEOUT_SECONDS, env=new_env)
        assert upgraded.returncode == 0, f"the upgrade failed: {upgraded.stderr[-400:]}"
        # The flip: the worker is now the new image, and routing is on, so the new queues have
        # pollers; the old queues still do, which is the drain.
        assert _worker_image_id() != old_image, (
            "the upgrade did not change the worker's image: routing was not turned on (vacuous)"
        )
        after_upgrade = _busy(_all_pollers(queues, namespace))
        new_pollers = _busy(_all_pollers(new_queues, namespace))

        deadline = time.monotonic() + RUN_TIMEOUT_SECONDS
        while True:
            events = _history(workflow_id, namespace) or []
            if _terminal(events) is not None:
                break
            if time.monotonic() >= deadline:
                pytest.fail(f"run {workflow_id} had no terminal event after the upgrade")
            time.sleep(POLL_SECONDS)
        completion = _terminal(events)
        at_completion = _busy(_all_pollers(queues, namespace))

        deadline = time.monotonic() + DRAIN_TIMEOUT_SECONDS
        while True:
            final = _all_pollers(queues, namespace)
            if not _busy(final) or time.monotonic() >= deadline:
                break
            time.sleep(POLL_SECONDS)

        yield {
            "new_pollers": new_pollers,
            "workflow_id": workflow_id,
            "completion": completion,
            "before": before,
            "after_upgrade": after_upgrade,
            "at_completion": at_completion,
            "final": _busy(final),
            "final_snapshot": final,
        }
    finally:
        _worktree_remove(SCRATCH_WORKTREE)


# ---------------------------------------------------------------- the two claims


def test_the_run_completes_during_the_drain(drain: dict[str, Any]) -> None:
    """The run that started on an old queue completes while the old queues are still served: the
    old queues have pollers right after the upgrade and at the run's completion."""
    assert drain["completion"] == "WORKFLOW_EXECUTION_COMPLETED", (
        f"the run did not complete through the upgrade: {drain['completion']!r}"
    )
    assert drain["after_upgrade"], (
        "the old queues had no poller right after the upgrade: that is a cut-over, not a drain"
    )
    assert drain["at_completion"], (
        "the old queues had no poller when the run completed: the run closed outside the drain"
    )


def test_the_upgrade_turns_routing_on_for_the_new_queues(drain: dict[str, Any]) -> None:
    """After the upgrade the routed (new) queues have pollers while the old queues are still
    served: the flip happened, and the old queues were not cut over."""
    assert drain["new_pollers"], "the new queues have no poller after the upgrade: routing is off"
    assert drain["after_upgrade"], "the old queues were cut over at the upgrade"


def test_the_old_queue_has_no_poller_after_the_drain(drain: dict[str, Any]) -> None:
    """Once the last run on the old queues has closed, no poller remains on any old queue, for
    either task-queue type."""
    assert not drain["final"], f"pollers remain on the old queues after the drain: {drain['final']}"
