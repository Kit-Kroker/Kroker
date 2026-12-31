"""027 T106 (stage BE-1): the board store on Postgres, one suite on both backends.

The contract is .workspace/tmp/be1-executor/t106/contract.md. Round A (qa-happy) wrote the shared
ground and h01-h12, Round B (qa-chaos) c01-c11, both RED before anything was implemented (the
fixture's `store.backend` assertion is what made the dev backend RED too). Every test that takes
the `board` fixture runs twice: `sqlite` (the dev backend, the default tier) and `postgres` (docker:
a migrated cluster, written as the kroker_system login). sdlc.board.store and sdlc.board.postgres
are imported lazily, through mod() and pg(); the docker tests carry the docker marker, and the
module's guard fails the run if a Postgres data volume outlived its container.
"""

import asyncio
import hashlib
import importlib
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from sdlc.artifacts.store import LocalFileStore
from sdlc.board.models import ArtifactStatus, Authority, TaskStatus
from sdlc.stages.plan.models import DevTask


def _meta(**fields):
    """An ArtifactMeta, imported here so a missing model fails its row, not the whole module."""
    from sdlc.board.models import ArtifactMeta

    return ArtifactMeta(**fields)


PG_IMAGE = "postgres:16.16"
REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DB = "t106_data"
DB_VARS = ("KROKER_CONTROL_DB", "KROKER_DATA_DB", "TEMPORAL_DB", "TEMPORAL_VISIBILITY_DB")
DB_VARS += ("HINDSIGHT_DB",)
RESET_TABLES = (
    "system.task_state", "agent.board_task", "system.board_artifact",
    "system.board_artifact_version", "system.board_event", "system.chain_evidence",
)  # fmt: skip
DATA_MOUNT = (
    '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}'
)
VOLUME_OF: dict[str, str] = {}  # the Postgres container's anonymous data volume, for the guard
BACKENDS = [
    pytest.param("dev", id="sqlite"),
    pytest.param("postgres", marks=pytest.mark.docker, id="postgres"),
]
# The two expectations of section 4 that a test reads: is a project visible after ensure_project
# alone, and which repo does it carry.
AFTER = {
    "dev": {"at_once": True, "repo": "git@h:r.git"},
    "postgres": {"at_once": False, "repo": ""},
}


def mod() -> Any:
    """sdlc.board.store, imported here so that each test is counted RED on its own."""
    return importlib.import_module("sdlc.board.store")


def pg() -> Any:
    """sdlc.board.postgres, imported here for the same reason."""
    return importlib.import_module("sdlc.board.postgres")


def docker(*argv: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", *argv], capture_output=True, text=True, timeout=300, check=False, env=env
    )


def poll(check: Callable[[], bool], what: str, seconds: float = 90) -> None:
    deadline = time.monotonic() + seconds
    while not check():
        if time.monotonic() > deadline:
            pytest.fail(f"timed out waiting for {what}")
        time.sleep(1)


def _tasks() -> list[DevTask]:
    return [
        DevTask(id="T01", title="config", description="d", acceptance_criteria=["a"]),
        DevTask(
            id="T02", title="api", description="d", acceptance_criteria=["a"], depends_on=["T01"]
        ),
        DevTask(id="T03", title="docs", description="d", acceptance_criteria=["a"]),
    ]


def run_two(fn_a: Callable[[], Any], fn_b: Callable[[], Any]) -> tuple[object, object]:
    """Runs two callables in two threads released together; returns each one's return value,
    or the exception it raised."""
    barrier = threading.Barrier(2)
    outcomes: list[object] = [None, None]

    def runner(slot: int, fn: Callable[[], Any]) -> None:
        barrier.wait(10)
        try:
            outcomes[slot] = fn()
        except Exception as exc:  # the outcome is the exception itself
            outcomes[slot] = exc

    threads = [
        threading.Thread(target=runner, args=(0, fn_a)),
        threading.Thread(target=runner, args=(1, fn_b)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    return outcomes[0], outcomes[1]


class Stack:
    """One throwaway Postgres: the migrated board stores, and kroker_system's login."""

    def __init__(self, net: str, pg_name: str, pw: str) -> None:
        self.net, self.pg, self.pw, self.port = net, pg_name, pw, 0
        self.login_pw = secrets.token_urlsafe(18)

    @property
    def dsn(self) -> str:
        """The DSN of kroker_system's login, to the board's data store."""
        return (
            f"postgresql://kroker_system_login:{self.login_pw}@127.0.0.1:{self.port}"
            f"/{DATA_DB}?connect_timeout=5"
        )

    def _connect(self, db: str) -> Any:
        psycopg = importlib.import_module("psycopg")
        return psycopg.connect(
            host="127.0.0.1", port=self.port, dbname=db, user="postgres",
            password=self.pw, autocommit=True, connect_timeout=5,
        )  # fmt: skip

    def run(self, sql: str, db: str = DATA_DB) -> None:
        """One statement that returns no rows, as postgres."""
        with self._connect(db) as conn:
            conn.execute(sql)

    def rows(self, sql: str, params: tuple[Any, ...] = ()) -> list[tuple]:
        """One statement that returns rows, as postgres, on the data store."""
        with self._connect(DATA_DB) as conn:
            return conn.execute(sql, params).fetchall()

    def count(self, table: str) -> int:
        return self.rows(f"SELECT count(*) FROM {table}")[0][0]

    def reset_board(self) -> None:
        """Empties the board's tables and restarts their identities, so ids start at 1. CASCADE:
        agent.task_claim references agent.board_task, and Postgres truncates referenced tables
        only together with their referrers."""
        self.run(f"TRUNCATE {', '.join(RESET_TABLES)} RESTART IDENTITY CASCADE")

    def install(self) -> None:
        """The real install: kroker_migrate applies both stores, then kroker_system's login is
        made by SQL, a member of the role the migration created."""
        env = {k: v for k, v in os.environ.items() if not k.startswith("KROKER_")}
        env = {k: v for k, v in env.items() if k not in DB_VARS}
        env |= {
            "KROKER_MIGRATE_DSN": (
                f"postgresql://postgres:{self.pw}@127.0.0.1:{self.port}/postgres?connect_timeout=5"
            ),
            "KROKER_CONTROL_DB": "t106_control",
            "KROKER_DATA_DB": DATA_DB,
            "TEMPORAL_DB": "t106_temporal",
            "TEMPORAL_VISIBILITY_DB": "t106_temporal_vis",
            "HINDSIGHT_DB": "t106_hindsight",
        }
        done = subprocess.run(
            [sys.executable, "-m", "kroker_migrate", "apply"], cwd=REPO_ROOT, env=env,
            capture_output=True, text=True, timeout=300, check=False,
        )  # fmt: skip
        assert done.returncode == 0, done.stderr
        login = f"CREATE ROLE kroker_system_login LOGIN PASSWORD '{self.login_pw}'"
        self.run(f"{login} IN ROLE kroker_system", db="postgres")


@pytest.fixture(autouse=True, scope="module")
def _no_leaked_volume() -> Iterator[None]:
    """Fails the module if the Postgres container's anonymous data volume outlived it."""
    yield
    volume = VOLUME_OF.pop("pg_data", "")
    if not volume or docker("volume", "inspect", volume).returncode != 0:
        return
    docker("volume", "rm", volume)
    pytest.fail(
        "the postgres anonymous /var/lib/postgresql/data volume outlived its container: "
        f"{volume[:12]}; remove containers with 'docker rm -f -v'"
    )


@pytest.fixture(scope="module")
def stack() -> Iterator[Stack]:
    """One Postgres container of the pinned image, migrated, removed with its volume."""
    if shutil.which("docker") is None:
        pytest.skip("docker not on PATH")
    pid = os.getpid()
    net, name = f"kroker-test-t106-net-{pid}", f"kroker-test-t106-pg-{pid}"
    made = Stack(net, name, secrets.token_urlsafe(18))
    assert docker("network", "create", net).returncode == 0
    try:
        run = ["run", "-d", "--name", name, "--network", net, "-e", "POSTGRES_PASSWORD"]
        started = docker(
            *run, "-p", "127.0.0.1:0:5432", PG_IMAGE,
            env={**os.environ, "POSTGRES_PASSWORD": made.pw},
        )  # fmt: skip
        assert started.returncode == 0, started.stderr
        VOLUME_OF["pg_data"] = docker("inspect", "-f", DATA_MOUNT, name).stdout.strip()
        made.port = int(docker("port", name, "5432").stdout.splitlines()[0].rsplit(":", 1)[1])
        ready = ["exec", name, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"]
        poll(lambda: docker(*ready).returncode == 0, "postgres ready")
        made.install()
        yield made
    finally:
        docker("rm", "-f", "-v", name)
        docker("network", "rm", net)


@pytest.fixture(params=BACKENDS)
def board(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[Any, str]]:
    """A BoardStore on one backend, empty; yields (store, backend) and closes the store."""
    backend = request.param
    blobs = LocalFileStore(root=tmp_path / "blobs")
    if backend == "postgres":
        stack = request.getfixturevalue("stack")
        monkeypatch.setenv("SDLC_BOARD_BACKEND", "postgres")
        monkeypatch.setenv("KROKER_DATA_DSN_SYSTEM", stack.dsn)
        pg().close_pools()
        stack.reset_board()
        store = mod().BoardStore(blobs=blobs)
    else:
        monkeypatch.setenv("SDLC_BOARD_BACKEND", "dev")
        monkeypatch.delenv("KROKER_DATA_DSN_SYSTEM", raising=False)
        store = mod().BoardStore(db=tmp_path / "board.sqlite3", blobs=blobs)
    try:
        assert store.backend == backend  # new attribute: RED on both backends until T106
        yield store, backend
    finally:
        store.close()
        if backend == "postgres":
            pg().close_pools()


# --- shared ground above; Round A (qa-happy) below ---------------------------------------------


def test_h01_a_project_is_visible_at_once_on_dev_and_only_after_a_sync_on_postgres(board):
    store, backend = board
    st = mod()
    with pytest.raises(st.NotFoundError):
        store.get_project("ghost")
    store.ensure_project("proj", repo="git@h:r.git")
    expect = AFTER[backend]
    if expect["at_once"]:
        assert store.get_project("proj") == ("proj", expect["repo"])
        assert store.list_projects() == [("proj", expect["repo"])]
        return
    with pytest.raises(st.NotFoundError):
        store.get_project("proj")
    assert store.list_projects() == []
    store.sync_plan_tasks("proj", 1, "run-1", _tasks(), actor="workflow:run-1")
    assert store.get_project("proj") == ("proj", expect["repo"])
    assert store.list_projects() == [("proj", expect["repo"])]


def test_h02_a_current_publish_versions_moves_the_pointer_and_lists_the_lineage(board):
    store, _ = board
    st = mod()
    ref, v1 = store.publish_artifact_version("proj", "plan", "run-1", b"{}", actor="workflow:run-1")
    assert (ref.kind, ref.sha256, v1) == ("board_artifact", hashlib.sha256(b"{}").hexdigest(), 1)
    _, v2 = store.publish_artifact_version("proj", "plan", "run-2", b"{}", actor="workflow:run-2")
    assert v2 == 2
    art = store.get_artifact("proj", "plan")
    assert (art.current_version, art.status) == (2, ArtifactStatus.CURRENT)
    lineage = [(v.id, v.n, v.supersedes) for v in store.list_versions("proj", "plan")]
    assert lineage == [(1, 1, None), (2, 2, 1)]
    assert store.get_version("proj", 2).n == 2
    with pytest.raises(st.NotFoundError):
        store.get_version("proj", 99)
    with pytest.raises(st.NotFoundError):
        store.get_artifact("proj", "ghost")
    assert store.list_artifacts("ghost") == []


def test_h03_a_rejected_publish_records_history_and_moves_no_pointer(board):
    store, _ = board
    _, v1 = store.publish_artifact_version(
        "proj", "plan", "run-1", b"bad", status=ArtifactStatus.REJECTED, actor="workflow:run-1"
    )
    art = store.get_artifact("proj", "plan")
    assert (art.current_version, art.status) == (None, ArtifactStatus.REJECTED)
    assert store.get_version("proj", v1).supersedes is None
    _, v2 = store.publish_artifact_version("proj", "plan", "run-2", b"good", actor="workflow:run-2")
    assert v2 == 2
    assert store.get_version("proj", v2).supersedes is None, "nothing was current to supersede"
    art = store.get_artifact("proj", "plan")
    assert (art.current_version, art.status) == (v2, ArtifactStatus.CURRENT)


def test_h04_the_publish_event_carries_its_fields_and_the_filters_hold(board):
    store, _ = board
    store.publish_artifact_version("proj", "plan", "run-1", b"{}", actor="workflow:run-1")
    (event,) = store.list_events("proj")
    assert event.subject == "artifact:plan"
    assert event.authority is Authority.AUTHORITATIVE
    assert (event.from_status, event.to_status) == (None, "current")
    assert event.actor == "workflow:run-1"
    assert event.detail.startswith("v1 sha256=")
    assert store.list_events("proj", since=event.id) == []
    assert [e.id for e in store.list_events("proj", subject="artifact:plan")] == [event.id]
    assert store.list_events("proj", subject="task:1:x") == []


def test_h05_a_sync_inserts_pending_rows_once_and_writes_one_event_per_row(board):
    store, _ = board
    assert store.sync_plan_tasks("proj", 3, "run-1", _tasks(), actor="workflow:run-1") == 3
    tasks = store.list_tasks("proj", 3)
    assert [t.task_id for t in tasks] == ["T01", "T02", "T03"]
    for task in tasks:
        state = (task.status, task.authoritative_status, task.row_version, task.fix_attempts)
        assert state == (TaskStatus.PENDING, TaskStatus.PENDING, 1, 0), task.task_id
        assert task.run_id == "run-1"
    events = store.list_events("proj", subject="task:3:T01")
    assert [(e.to_status, e.detail) for e in events] == [("pending", "config")]
    before = (store.list_tasks("proj", 3), len(store.list_events("proj")))
    assert store.sync_plan_tasks("proj", 3, "run-2", _tasks(), actor="workflow:run-2") == 0
    assert (store.list_tasks("proj", 3), len(store.list_events("proj"))) == before


def test_h06_get_and_list_filter_by_status_and_run_and_refuse_an_unknown_task(board):
    store, _ = board
    st = mod()
    store.sync_plan_tasks("proj", 3, "run-1", _tasks(), actor="workflow:run-1")
    store.set_task_authoritative("proj", 3, "T01", TaskStatus.IN_PROGRESS, actor="workflow:run-1")
    assert store.get_task("proj", 3, "T01").status is TaskStatus.IN_PROGRESS
    pending = store.list_tasks("proj", 3, status=TaskStatus.PENDING)
    assert [t.task_id for t in pending] == ["T02", "T03"]
    active = store.list_tasks("proj", 3, status=TaskStatus.IN_PROGRESS)
    assert [t.task_id for t in active] == ["T01"]
    assert len(store.list_tasks("proj", 3, run_id="run-1")) == 3
    assert store.list_tasks("proj", 3, run_id="run-9") == []
    with pytest.raises(st.NotFoundError):
        store.get_task("proj", 3, "T99")


def test_h07_the_workflow_moves_both_statuses_and_counts_the_row_version(board):
    store, _ = board
    store.sync_plan_tasks("proj", 3, "run-1", _tasks(), actor="workflow:run-1")
    task = store.set_task_authoritative(
        "proj", 3, "T01", TaskStatus.IN_PROGRESS, actor="workflow:run-1", branch="task/T01"
    )
    assert (task.status, task.authoritative_status, task.row_version) == (
        TaskStatus.IN_PROGRESS, TaskStatus.IN_PROGRESS, 2,
    )  # fmt: skip
    assert task.branch == "task/T01"
    task = store.set_task_authoritative(
        "proj", 3, "T01", TaskStatus.DONE, actor="workflow:run-1", fix_attempts=2
    )
    assert (task.status, task.authoritative_status, task.row_version) == (
        TaskStatus.DONE, TaskStatus.DONE, 3,
    )  # fmt: skip
    assert task.fix_attempts == 2
    moves = [
        (e.authority, e.from_status, e.to_status)
        for e in store.list_events("proj", subject="task:3:T01")
    ]
    assert moves == [
        (Authority.AUTHORITATIVE, None, "pending"),
        (Authority.AUTHORITATIVE, "pending", "in_progress"),
        (Authority.AUTHORITATIVE, "in_progress", "done"),
    ]


def test_h08_done_again_is_a_no_op_and_pending_to_done_is_refused_and_changes_nothing(board):
    store, _ = board
    st = mod()
    store.sync_plan_tasks("proj", 3, "run-1", _tasks(), actor="workflow:run-1")
    store.set_task_authoritative("proj", 3, "T01", TaskStatus.IN_PROGRESS, actor="workflow:r")
    done = store.set_task_authoritative("proj", 3, "T01", TaskStatus.DONE, actor="workflow:r")
    events = store.list_events("proj")
    again = store.set_task_authoritative("proj", 3, "T01", TaskStatus.DONE, actor="workflow:r")
    assert again == done
    assert store.list_events("proj") == events
    pending = store.get_task("proj", 3, "T02")
    with pytest.raises(st.InvalidTransition):
        store.set_task_authoritative("proj", 3, "T02", TaskStatus.DONE, actor="workflow:r")
    assert store.get_task("proj", 3, "T02") == pending
    assert store.list_events("proj") == events


def test_h09_an_agent_moves_the_live_status_only_and_a_stale_version_conflicts(board):
    store, _ = board
    st = mod()
    store.sync_plan_tasks("proj", 3, "run-1", _tasks(), actor="workflow:run-1")
    task = store.set_task_observational(
        "proj", 3, "T01", TaskStatus.IN_PROGRESS,
        actor="agent:worker-a", expect_row_version=1, detail="claimed",
    )  # fmt: skip
    assert (task.status, task.authoritative_status, task.row_version) == (
        TaskStatus.IN_PROGRESS, TaskStatus.PENDING, 2,
    )  # fmt: skip
    claimed = store.list_events("proj", subject="task:3:T01")[-1]
    assert (claimed.authority, claimed.detail, claimed.to_status) == (
        Authority.OBSERVATIONAL, "claimed", "in_progress",
    )  # fmt: skip
    with pytest.raises(st.ConflictError) as stale:
        store.set_task_observational(
            "proj", 3, "T01", TaskStatus.BLOCKED, actor="agent:worker-b", expect_row_version=1
        )
    assert str(stale.value) == "row_version 1 is stale; current is 2"
    with pytest.raises(st.InvalidTransition):
        store.set_task_observational(
            "proj", 3, "T02", TaskStatus.DONE, actor="agent:worker-a", expect_row_version=1
        )


def test_h10_an_agent_never_unlocks_the_workflow_and_the_workflow_may_block(board):
    store, _ = board
    st = mod()
    store.sync_plan_tasks("proj", 3, "run-1", _tasks(), actor="workflow:run-1")
    store.set_task_observational(
        "proj", 3, "T01", TaskStatus.IN_PROGRESS, actor="agent:a", expect_row_version=1
    )
    with pytest.raises(st.InvalidTransition):
        store.set_task_authoritative("proj", 3, "T01", TaskStatus.DONE, actor="workflow:run-1")
    task = store.set_task_authoritative("proj", 3, "T01", TaskStatus.BLOCKED, actor="workflow:r")
    assert (task.status, task.authoritative_status) == (TaskStatus.BLOCKED, TaskStatus.BLOCKED)


def test_h11_evidence_refuses_a_bad_kind_and_an_absent_task_and_dedupes(board):
    store, _ = board
    st = mod()
    store.sync_plan_tasks("proj", 3, "run-1", _tasks(), actor="workflow:run-1")
    with pytest.raises(ValueError):
        store.attach_task_evidence("proj", 3, "T01", "run-1", "bogus", b"x")
    with pytest.raises(st.NotFoundError):
        store.attach_task_evidence("proj", 3, "T99", "run-1", "qa", b"x")
    ref = store.attach_task_evidence("proj", 3, "T01", "run-1", "qa", b"report")
    assert ref.kind == "board_evidence"
    (row,) = store.list_evidence("proj", 3, "T01")
    assert (row.kind, row.sha256) == ("qa", hashlib.sha256(b"report").hexdigest())
    again = store.attach_task_evidence("proj", 3, "T01", "run-1", "qa", b"report")
    assert (again.kind, again.uri, again.sha256) == (ref.kind, ref.uri, ref.sha256)
    assert len(store.list_evidence("proj", 3, "T01")) == 1
    store.attach_task_evidence("proj", 3, "T01", "run-1", "qa", b"other report")
    assert len(store.list_evidence("proj", 3, "T01")) == 2


def test_h12_stats_count_by_authoritative_status_and_the_three_counters(board):
    store, _ = board
    store.sync_plan_tasks("proj", 3, "run-1", _tasks(), actor="workflow:run-1")
    store.set_task_authoritative("proj", 3, "T01", TaskStatus.IN_PROGRESS, actor="workflow:r")
    store.set_task_authoritative(
        "proj", 3, "T01", TaskStatus.FAILED, actor="workflow:r", fix_attempts=2, error="boom"
    )
    store.set_task_observational(
        "proj", 3, "T02", TaskStatus.IN_PROGRESS, actor="agent:a", expect_row_version=1
    )
    store.attach_task_evidence("proj", 3, "T01", "run-1", "qa", b"report")
    stats = store.stats("proj")
    assert stats.tasks_by_status == {"failed": 1, "pending": 2}
    assert stats.total_fix_attempts == 2
    assert stats.tasks_with_error == 1
    assert stats.diverged_tasks == 1, "T02 is live in_progress, authoritatively pending"
    assert stats.event_count == len(store.list_events("proj")) == 6


# --- Round B (qa-chaos): c01-c11, appended below Round A's tests --------------------------------


def _twin(backend: str, tmp_path: Path) -> Any:
    """A second store of the same backend on the same rows (dev: the same file)."""
    blobs = LocalFileStore(root=tmp_path / "blobs")
    if backend == "postgres":
        return mod().BoardStore(blobs=blobs)
    return mod().BoardStore(db=tmp_path / "board.sqlite3", blobs=blobs)


def _postgres(stack: Stack, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """A postgres store, set up as the board fixture sets it up."""
    monkeypatch.setenv("SDLC_BOARD_BACKEND", "postgres")
    monkeypatch.setenv("KROKER_DATA_DSN_SYSTEM", stack.dsn)
    pg().close_pools()
    stack.reset_board()
    return mod().BoardStore(blobs=LocalFileStore(root=tmp_path / "blobs"))


def _claim(store: Any) -> Any:
    return store.set_task_observational(
        "proj", 3, "T01", TaskStatus.IN_PROGRESS, actor="agent:a", expect_row_version=1
    )


def _attach(store: Any) -> Any:
    return store.attach_task_evidence("proj", 3, "T01", "run-1", "qa", b"report")


def _racer(backend: str, tmp_path: Path, call: Callable[[Any], Any]) -> Callable[[], Any]:
    """A racer for run_two: its own store, opened in the thread that runs it. A SQLite connection
    is bound to the thread that opened it, as an activity's store is; the postgres pools are the
    process's and are shared."""

    def run() -> Any:
        store = _twin(backend, tmp_path)
        try:
            return call(store)
        finally:
            store.close()

    return run


def _key_task(task_id: str) -> DevTask:
    return DevTask(id=task_id, title="t", description="d", acceptance_criteria=["a"])


def test_c01_two_claims_on_one_row_version_one_wins_and_one_conflicts(board, tmp_path):
    store, backend = board
    st = mod()
    store.sync_plan_tasks("proj", 3, "run-1", _tasks(), actor="workflow:run-1")
    outcomes = run_two(_racer(backend, tmp_path, _claim), _racer(backend, tmp_path, _claim))
    assert sum(isinstance(o, st.ConflictError) for o in outcomes) == 1, outcomes
    assert sum(not isinstance(o, Exception) for o in outcomes) == 1, outcomes
    assert store.get_task("proj", 3, "T01").row_version == 2
    observed = [
        e for e in store.list_events("proj", subject="task:3:T01")
        if e.authority is Authority.OBSERVATIONAL
    ]  # fmt: skip
    assert len(observed) == 1


def test_c02_two_publishes_at_once_get_both_versions_and_one_current_pointer(board, tmp_path):
    store, backend = board
    first, second = run_two(
        _racer(
            backend,
            tmp_path,
            lambda s: s.publish_artifact_version("proj", "plan", "run-a", b"a", actor="a"),
        ),
        _racer(
            backend,
            tmp_path,
            lambda s: s.publish_artifact_version("proj", "plan", "run-b", b"b", actor="b"),
        ),
    )
    assert not isinstance(first, Exception) and not isinstance(second, Exception), (first, second)
    assert {first[1], second[1]} == {1, 2}
    art = store.get_artifact("proj", "plan")
    assert art.status is ArtifactStatus.CURRENT and art.current_version in (1, 2)
    assert sorted(v.n for v in store.list_versions("proj", "plan")) == [1, 2]


def test_c03_two_identical_evidence_attaches_at_once_make_one_row(board, tmp_path):
    store, backend = board
    store.sync_plan_tasks("proj", 3, "run-1", _tasks(), actor="workflow:run-1")
    first, second = run_two(_racer(backend, tmp_path, _attach), _racer(backend, tmp_path, _attach))
    assert not isinstance(first, Exception) and not isinstance(second, Exception), (first, second)
    assert (first.uri, first.sha256) == (second.uri, second.sha256)
    assert len(store.list_evidence("proj", 3, "T01")) == 1


def test_c04_the_switch_reads_its_variable_and_refuses_what_it_does_not_know(tmp_path, monkeypatch):
    st = mod()
    assert st.board_backend({}) == "dev"
    assert st.board_backend({"SDLC_BOARD_BACKEND": "  "}) == "dev"
    assert st.board_backend({"SDLC_BOARD_BACKEND": "postgres"}) == "postgres"
    for bad in ("Postgres", "s3"):
        with pytest.raises(st.BoardConfigError) as refused:
            st.board_backend({"SDLC_BOARD_BACKEND": bad})
        assert "SDLC_BOARD_BACKEND" in str(refused.value) and bad in str(refused.value)
    monkeypatch.setenv("SDLC_BOARD_BACKEND", "postgres")
    assert st.board_backend() == "postgres"  # environ None reads the process
    with pytest.raises(st.BoardConfigError):
        st.BoardStore(db=tmp_path / "board.sqlite3")  # db= names a SQLite file: refused first


def test_c05_the_boot_check_refuses_a_missing_dsn_on_postgres_and_ignores_it_on_dev():
    st = mod()
    with pytest.raises(ValueError, match="KROKER_DATA_DSN_SYSTEM is required"):
        st.check_board_config({"SDLC_BOARD_BACKEND": "postgres"})
    st.check_board_config({"SDLC_BOARD_BACKEND": "dev", "KROKER_DATA_DSN_SYSTEM": "not a dsn"})


def test_c05_worker_main_on_postgres_without_a_dsn_exits_naming_the_variable(monkeypatch):
    from sdlc import worker

    monkeypatch.setenv("SDLC_BOARD_BACKEND", "postgres")
    monkeypatch.delenv("KROKER_DATA_DSN_SYSTEM", raising=False)
    started = time.monotonic()
    with pytest.raises(SystemExit) as exited:
        asyncio.run(asyncio.wait_for(worker.main(), 20))
    assert "KROKER_DATA_DSN_SYSTEM" in str(exited.value.code)
    assert time.monotonic() - started < 15


def test_c06_the_data_model_keys_are_refused_on_postgres_and_kept_on_dev(board, request):
    store, backend = board
    if backend == "dev":
        store.ensure_project("a:b")
        assert store.sync_plan_tasks("a:b", 3, "run-1", [_key_task("T 1")], actor="w") == 1
        return
    stack = request.getfixturevalue("stack")
    before = (stack.count("agent.board_task"), stack.count("system.task_state"))
    refused = [
        lambda: store.ensure_project("a:b"),
        lambda: store.ensure_project("p q"),
        lambda: store.sync_plan_tasks("proj", 3, "run-1", [_key_task("T 1")], actor="w"),
        lambda: store.sync_plan_tasks("a:b", 3, "run-1", _tasks(), actor="w"),
        lambda: store.sync_plan_tasks("proj", -1, "run-1", _tasks(), actor="w"),
        lambda: store.sync_plan_tasks("proj", "1", "run-1", _tasks(), actor="w"),
    ]
    for call in refused:
        with pytest.raises(ValueError):
            call()
    assert (stack.count("agent.board_task"), stack.count("system.task_state")) == before


@pytest.mark.docker
def test_c07_the_rows_are_written_as_the_system_login_and_never_as_postgres(
    stack, monkeypatch, tmp_path
):
    store = _postgres(stack, monkeypatch, tmp_path)
    try:
        store.sync_plan_tasks("proj", 3, "run-1", _tasks(), actor="workflow:run-1")
        seen = stack.rows(
            "SELECT usename, application_name FROM pg_stat_activity WHERE usename IS NOT NULL"
        )
    finally:
        store.close()
        pg().close_pools()
    assert ("kroker_system_login", "kroker_system") in seen, seen
    assert ("postgres", "kroker_system") not in seen, seen


@pytest.mark.docker
def test_c08_the_writes_land_in_the_frozen_tables_and_no_claim_is_taken(
    stack, monkeypatch, tmp_path
):
    store = _postgres(stack, monkeypatch, tmp_path)
    try:
        store.sync_plan_tasks("proj", 3, "run-1", _tasks(), actor="workflow:run-1")
        rows = stack.rows("SELECT id, graph FROM agent.board_task ORDER BY id")
        assert [row[0] for row in rows] == ["proj:3:T01", "proj:3:T02", "proj:3:T03"]
        assert rows[0][1] == _tasks()[0].model_dump(mode="json")
        states = stack.rows("SELECT task_id, status FROM system.task_state ORDER BY task_id")
        assert states == [("proj:3:T01", "pending"), ("proj:3:T02", "pending"),
                          ("proj:3:T03", "pending")]  # fmt: skip
        store.publish_artifact_version("proj", "plan", "run-1", b"{}", actor="workflow:run-1")
        assert stack.count("system.board_artifact_version") == 1
        store.set_task_observational(
            "proj", 3, "T01", TaskStatus.IN_PROGRESS, actor="agent:a", expect_row_version=1
        )
        assert stack.rows(
            "SELECT count(*) FROM system.board_event WHERE authority = 'observational'"
        ) == [(1,)]  # fmt: skip
        store.attach_task_evidence("proj", 3, "T01", "run-1", "qa", b"report")
        assert stack.count("system.chain_evidence") == 1
        assert stack.count("agent.task_claim") == 0
    finally:
        store.close()
        pg().close_pools()


@pytest.mark.docker
def test_c09_one_pools_object_serves_every_store_and_close_keeps_a_store_usable(
    stack, monkeypatch, tmp_path
):
    store = _postgres(stack, monkeypatch, tmp_path)
    twin = mod().BoardStore(blobs=LocalFileStore(root=tmp_path / "blobs"))
    first = pg().pools()
    assert pg().pools() is first and twin is not store
    store.sync_plan_tasks("proj", 3, "run-1", _tasks(), actor="workflow:run-1")
    store.close()
    assert len(store.list_tasks("proj", 3)) == 3, "close() must leave the store usable"
    pg().close_pools()
    assert first.pool(pg().ROLE).closed is True
    fresh = mod().BoardStore(blobs=LocalFileStore(root=tmp_path / "blobs"))
    try:
        assert pg().pools() is not first
        assert [t.task_id for t in fresh.list_tasks("proj", 3)] == ["T01", "T02", "T03"]
    finally:
        fresh.close()
        pg().close_pools()


def test_c10_a_second_store_sees_the_first_rows_and_a_re_run_adds_nothing(board, tmp_path):
    store, backend = board
    store.sync_plan_tasks("proj", 3, "run-1", _tasks(), actor="workflow:run-1")
    ref_id = store.publish_artifact_version("proj", "plan", "run-1", b"{}", actor="w")[1]
    twin = _twin(backend, tmp_path)
    try:
        assert [t.task_id for t in twin.list_tasks("proj", 3)] == ["T01", "T02", "T03"]
        assert twin.get_artifact("proj", "plan").current_version == 1
        before = (twin.list_events("proj"), twin.list_versions("proj", "plan"))
        assert twin.sync_plan_tasks("proj", 3, "run-2", _tasks(), actor="w") == 0
        assert twin.publish_artifact_version("proj", "plan", "run-1", b"{}", actor="w")[1] == ref_id
        assert (twin.list_events("proj"), twin.list_versions("proj", "plan")) == before
    finally:
        twin.close()


def test_c11_given_blobs_both_backends_write_under_them(board, tmp_path):
    store, _ = board
    ref, _ = store.publish_artifact_version("proj", "plan", "run-1", b"{}", actor="w")
    assert ref.sha256 == hashlib.sha256(b"{}").hexdigest()
    assert [p for p in (tmp_path / "blobs").rglob("*") if p.is_file()], "no blob under the root"


def test_c11_without_blobs_dev_keeps_local_files_and_postgres_asks_the_artifact_store(
    tmp_path, monkeypatch
):
    st = mod()
    store_error = importlib.import_module("sdlc.artifacts.store").StoreConfigError
    monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", "bogus")
    monkeypatch.setenv("SDLC_ARTIFACT_ROOT", str(tmp_path / "root"))
    monkeypatch.setenv("SDLC_BOARD_BACKEND", "dev")
    dev = st.BoardStore(db=tmp_path / "board.sqlite3")
    try:
        dev.publish_artifact_version("proj", "plan", "run-1", b"{}", actor="w")
    finally:
        dev.close()
    assert [p for p in (tmp_path / "root").rglob("*") if p.is_file()]
    monkeypatch.setenv("SDLC_BOARD_BACKEND", "postgres")
    monkeypatch.setenv("KROKER_DATA_DSN_SYSTEM", "postgresql://kroker_system_login@127.0.0.1:1/t")
    with pytest.raises(store_error):
        st.BoardStore()


# --- T426 (027): the artifact meta columns of the data store ------------------------------------

META_WHEN = datetime(2026, 12, 31, 8, 0, tzinfo=UTC)
META_COLUMNS = "kind, title, approved_by, soft_score, decided_at"


def _meta_row(stack_: Any, version: int) -> list[tuple]:
    """The five meta columns of one version row, as the data store holds them."""
    return stack_.rows(
        f"SELECT {META_COLUMNS} FROM system.board_artifact_version WHERE id = %s", (version,)
    )


def test_k01_a_publish_with_meta_is_accepted_and_postgres_writes_its_five_columns(board, request):
    """T426: kind, title, approval and decision time land in the five columns (Postgres); the dev
    store accepts the same call and answers its version."""
    store, backend = board
    store.ensure_project("proj", repo="git@example:acme/x")
    meta = _meta(kind="Plan", title="Billing export", approved_by="Ann Martin",
                        decided_at=META_WHEN)  # fmt: skip
    _, vid = store.publish_artifact_version(
        "proj", "plan", "run-1", b'{"tasks":[]}', actor="workflow:run-1", meta=meta
    )
    assert isinstance(vid, int)
    if backend == "postgres":
        stack_ = request.getfixturevalue("stack")
        assert _meta_row(stack_, vid) == [("Plan", "Billing export", "Ann Martin", None,
                                           META_WHEN)]  # fmt: skip


def test_k02_a_re_executed_publish_fills_the_approval_it_lacked_and_keeps_its_version(
    board, request
):
    """T426: the same run and bytes answer the prior version (Temporal re-execution); the approval
    the first execution did not have lands on that row."""
    store, backend = board
    store.ensure_project("proj", repo="git@example:acme/x")
    _, first = store.publish_artifact_version(
        "proj", "plan", "run-1", b'{"tasks":[]}', actor="workflow:run-1"
    )
    meta = _meta(kind="Plan", title="Billing export", approved_by="Ann Martin",
                        decided_at=META_WHEN)  # fmt: skip
    _, again = store.publish_artifact_version(
        "proj", "plan", "run-1", b'{"tasks":[]}', actor="workflow:run-1", meta=meta
    )
    assert again == first
    if backend == "postgres":
        stack_ = request.getfixturevalue("stack")
        assert _meta_row(stack_, first) == [("Plan", "Billing export", "Ann Martin", None,
                                             META_WHEN)]  # fmt: skip


def test_k03_a_re_executed_publish_never_overwrites_an_approval_already_recorded(board, request):
    """T426: the fill is for the fields the row lacks; a recorded approver stays as it is."""
    store, backend = board
    if backend != "postgres":
        pytest.skip("the dev store keeps no meta columns (T426: SQLite may ignore meta)")
    store.ensure_project("proj", repo="git@example:acme/x")
    first_meta = _meta(kind="Plan", title="Billing export", approved_by="Ann Martin",
                              decided_at=META_WHEN)  # fmt: skip
    _, first = store.publish_artifact_version(
        "proj", "plan", "run-1", b'{"tasks":[]}', actor="workflow:run-1", meta=first_meta
    )
    second_meta = _meta(kind="Plan", title="Billing export", approved_by="Bob Stone",
                               decided_at=META_WHEN)  # fmt: skip
    store.publish_artifact_version(
        "proj", "plan", "run-1", b'{"tasks":[]}', actor="workflow:run-1", meta=second_meta
    )
    stack_ = request.getfixturevalue("stack")
    assert _meta_row(stack_, first)[0][2] == "Ann Martin"
