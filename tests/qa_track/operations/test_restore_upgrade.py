"""Q502: the restore drill and the failed upgrade. AS-PLT-05; NFR-P7-10, FR-PLT-017; gate2-signoff
section 3 (QA-5).

Two halves, each its own test, and test_as_plt_05 delegates to both:

- test_the_restore_meets_the_rto: back up with the documented command, destroy the stack, restore
  into a fresh one, and a smoke run passes within the 2-hour RTO. The daily backup schedule exists.
- test_the_failed_upgrade_keeps_serving: an upgrade to an image whose migration raises takes a
  backup first, exits non-zero, leaves the previous version serving, and lets a run in flight
  complete. The image is tests/qa_track/operations/fixtures/Dockerfile.failing-migration: the
  release image plus one versioned SQL file that raises.

The halves run in file order: the restore leaves a running stack for the upgrade half. Destroying
the stack is the drill; it runs only for the kroker-qa project (driver pins the name).

The documented interface is an artifact, not invented here. `operations.json` in the state
directory is written by T116/T117 from the documented backup and restore scripts:

    {
      "release_image": "<release image reference>",
      "backup":   {"argv": [...]},  # prints the backup id as its last stdout line
      "restore":  {"argv": [...]},  # argv may hold "{backup}"; restores and brings the stack up
      "smoke":    {"argv": [...]},  # a smoke run; exit 0 passes
      "schedule": {"cron": "m h * * *", "argv": [...]},  # the daily backup schedule
      "upgrade":  {"argv": [...], "backup_line": "backup "},  # argv holds "{image}"
      "in_flight": {"argv": [...], "run_line": "run "}  # starts a run, prints its id
    }

Skip-named tasks: T116 (the backup scripts and the schedule), T117 (the production profile and
docs/operations/production.md), T118 (the upgrade path). Run artifacts: Q401's principals.json.
"""

from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest

from tests.qa_track.stack import api, driver, seed

pytestmark = pytest.mark.qa_stack

REPO = driver.REPO_ROOT
FIXTURES = Path(__file__).resolve().parent / "fixtures"
FAILING_DOCKERFILE = FIXTURES / "Dockerfile.failing-migration"
OPERATIONS_FILE = driver.STATE_DIR / "operations.json"
PRINCIPALS_FILE = driver.STATE_DIR / "principals.json"
FAILING_IMAGE_TAG = "kroker-worker:qa-failing-migration"
RTO_SECONDS = 2 * 60 * 60
COMMAND_TIMEOUT_SECONDS = 1800
RUN_TIMEOUT_SECONDS = 900
POLL_SECONDS = 5
TERMINAL_OUTCOMES = frozenset({"completed", "failed", "rejected"})
DAILY_CRON = re.compile(r"^([0-5]?\d) (1?\d|2[0-3]) \* \* \*$")
ADMIN = "olga"


# ---------------------------------------------------------------- artifacts and commands


@pytest.fixture(scope="module")
def ops() -> dict[str, Any]:
    try:
        return seed.read_json(OPERATIONS_FILE, unblock="T116/T117", what=OPERATIONS_FILE.name)
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))


@pytest.fixture(scope="module")
def release_image(ops: dict[str, Any]) -> str:
    image = ops.get("release_image")
    if not image:
        pytest.skip("T118: operations.json names no release_image to upgrade from")
    return str(image)


def _operation(ops: dict[str, Any], name: str) -> dict[str, Any]:
    spec = ops.get(name)
    if not isinstance(spec, dict) or not spec.get("argv"):
        pytest.skip(f"T116: operations.json names no argv for {name!r}")
    return spec


def _run(
    argv: list[str], *, timeout: int = COMMAND_TIMEOUT_SECONDS
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        argv,
        cwd=REPO,
        env=driver.compose_environment(),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _fill(argv: list[str], **values: str) -> list[str]:
    """argv with each {name} replaced by its value; no other text is touched."""
    filled = []
    for part in argv:
        for name, value in values.items():
            part = part.replace("{" + name + "}", value)
        filled.append(part)
    return filled


def _last_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else ""


def _line_value(text: str, prefix: str) -> str | None:
    for line in text.splitlines():
        if line.startswith(prefix):
            return line[len(prefix) :].strip()
    return None


def _olga() -> api.Client:
    try:
        principals = seed.read_json(
            PRINCIPALS_FILE, unblock="T410 / Q401", what=PRINCIPALS_FILE.name
        )
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))
    outcome = driver.cmd_origin()
    if outcome.code != driver.EXIT_OK:
        pytest.skip(outcome.message)
    return api.Client(outcome.message, bearer=principals[ADMIN]["token"])


def _await_run(client: api.Client, run_id: str) -> dict[str, Any]:
    """Polls the run until its outcome is terminal (running and queued are not)."""
    deadline = time.monotonic() + RUN_TIMEOUT_SECONDS
    while True:
        status, body = client.call("GET", f"/runs/{run_id}")
        assert status == 200, f"GET the run {run_id} answered {status}: {body!r}"
        if body.get("outcome") in TERMINAL_OUTCOMES:
            return body
        if time.monotonic() >= deadline:
            pytest.fail(
                f"run {run_id} is still {body.get('outcome')!r} after {RUN_TIMEOUT_SECONDS}s"
            )
        time.sleep(POLL_SECONDS)


# ---------------------------------------------------------------- the restore drill (RTO)


def _restore_meets_rto(ops: dict[str, Any]) -> None:
    backup = _operation(ops, "backup")
    restore = _operation(ops, "restore")
    smoke = _operation(ops, "smoke")
    schedule = ops.get("schedule") or {}

    taken = _run(list(backup["argv"]))
    assert taken.returncode == 0, f"the backup failed: {taken.stderr[-400:]}"
    backup_id = _last_line(taken.stdout)
    assert backup_id, "the backup printed no backup id as its last line"
    assert " " not in backup_id, f"the last backup line is not an id: {backup_id!r}"

    destroyed = _run([*driver.TEARDOWN_COMMAND, "--volumes"])
    assert destroyed.returncode == 0, f"the teardown failed: {destroyed.stderr[-400:]}"
    still = _run(["docker", "compose", "-p", driver.PROJECT_NAME, "ps", "-q"])
    assert not still.stdout.strip(), "containers still run after the stack was destroyed"

    started = time.monotonic()
    restored = _run(_fill(list(restore["argv"]), backup=backup_id))
    assert restored.returncode == 0, f"the restore failed: {restored.stderr[-400:]}"
    passed = _run(list(smoke["argv"]))
    elapsed = time.monotonic() - started
    assert passed.returncode == 0, f"the smoke run failed after the restore: {passed.stderr[-400:]}"
    assert elapsed <= RTO_SECONDS, (
        f"the restore and smoke took {elapsed:.0f}s, over the {RTO_SECONDS}s RTO"
    )

    cron = schedule.get("cron", "")
    assert DAILY_CRON.match(cron), f"the backup schedule {cron!r} is not a daily cron"
    assert schedule.get("argv"), "the backup schedule names no command"


def test_the_restore_meets_the_rto(ops: dict[str, Any]) -> None:  # clause: NFR-P7-10
    """A backup, a destroyed stack, a restore into a fresh one, and a passing smoke run, all within
    the 2-hour RTO; and the daily backup schedule exists."""
    _restore_meets_rto(ops)


# ---------------------------------------------------------------- the failed upgrade


def _build_failing_image(release: str) -> str:
    built = _run(
        [
            "docker",
            "build",
            "-f",
            str(FAILING_DOCKERFILE),
            "--build-arg",
            f"RELEASE_IMAGE={release}",
            "-t",
            FAILING_IMAGE_TAG,
            str(FIXTURES),
        ],
        timeout=COMMAND_TIMEOUT_SECONDS,
    )
    assert built.returncode == 0, (
        f"the failing-migration fixture did not build: {built.stderr[-600:]}"
    )
    return FAILING_IMAGE_TAG


def _worker_image_id() -> str:
    container = _run(["docker", "compose", "-p", driver.PROJECT_NAME, "ps", "-q", "worker"])
    container_id = container.stdout.strip()
    assert container_id, "no worker container is running to serve"
    inspected = _run(["docker", "inspect", "-f", "{{.Image}}", container_id])
    assert inspected.returncode == 0, f"docker inspect failed: {inspected.stderr[-300:]}"
    return inspected.stdout.strip()


def _image_id(reference: str) -> str:
    inspected = _run(["docker", "image", "inspect", "-f", "{{.Id}}", reference])
    assert inspected.returncode == 0, f"docker image inspect failed: {inspected.stderr[-300:]}"
    return inspected.stdout.strip()


def _failed_upgrade_keeps_serving(ops: dict[str, Any], release: str) -> None:
    upgrade = _operation(ops, "upgrade")
    in_flight = _operation(ops, "in_flight")
    image = _build_failing_image(release)
    before = _worker_image_id()
    client = _olga()

    started = _run(list(in_flight["argv"]))
    assert started.returncode == 0, f"the in-flight run did not start: {started.stderr[-400:]}"
    run_line = in_flight.get("run_line", "run ")
    run_id = (_line_value(started.stdout, run_line) or "").strip()
    assert run_id, f"the in-flight run printed no {run_line.strip()!r} line with its id"

    assert any("{image}" in part for part in upgrade["argv"]), (
        "the upgrade argv does not take the image: it cannot be the failing upgrade"
    )
    upgraded = _run(_fill(list(upgrade["argv"]), image=image))
    assert upgraded.returncode != 0, "the upgrade to a failing migration exited zero"

    # Backup first: a backup line with an id, printed before any migration line.
    backup_line = upgrade.get("backup_line", "backup ")
    lines = upgraded.stdout.splitlines()
    backup_index = next((i for i, line in enumerate(lines) if line.startswith(backup_line)), None)
    assert backup_index is not None, (
        f"the upgrade printed no {backup_line.strip()!r} line: it took no backup before it failed"
    )
    assert (_line_value(upgraded.stdout, backup_line) or "").strip(), (
        "the backup line names no backup id"
    )
    migrate_index = next(
        (i for i, line in enumerate(lines) if re.search(r"migrat|V9999", line, re.IGNORECASE)),
        None,
    )
    assert migrate_index is None or backup_index < migrate_index, (
        "the migration ran before the backup was taken"
    )

    # Previous version still serving: the worker is the image it was, and not the failing one.
    failing_id = _image_id(image)
    assert before != failing_id, "the worker already runs the failing image before the upgrade"
    assert _worker_image_id() == before, "the worker's image changed on a failed upgrade"
    status, body = client.call("GET", "/projects")
    assert status == 200, f"the previous version stopped serving: GET /projects answered {status}"

    finished = _await_run(client, run_id)
    assert finished.get("outcome") == "completed", (
        "the run in flight did not complete through the failed upgrade: "
        f"{finished.get('outcome')!r}"
    )


def test_the_failed_upgrade_keeps_serving(ops: dict[str, Any], release_image: str) -> None:
    """A failed upgrade: a backup first, a non-zero exit, the previous worker still serving, and a
    run in flight that completes."""
    _failed_upgrade_keeps_serving(ops, release_image)


def test_as_plt_05(ops: dict[str, Any], release_image: str) -> None:  # clause: AS-PLT-05
    """AS-PLT-05: the restore meets the RTO, and a failed upgrade keeps the previous version serving
    with the run in flight completing."""
    _restore_meets_rto(ops)
    _failed_upgrade_keeps_serving(ops, release_image)
