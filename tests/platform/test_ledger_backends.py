"""027 T107 (stage BE-1): the three ledgers on Postgres, one suite on both backends.

The contract is .workspace/tmp/be1-executor/t107/contract.md. Round A (qa-happy) wrote the shared
ground and h01-h07, Round B (qa-chaos) c01-c08, both RED before anything was implemented (the
`ledger` fixture's `backend` assertions were what made the dev backend RED too). Every test that
takes the `ledger` fixture runs twice: `dev` (SQLite, the default tier) and
`postgres` (docker: a migrated cluster, written as the kroker_system login). The sdlc store
modules are imported lazily, through cap(), dis(), cal() and board_pg(); the docker tests carry
the docker marker, and the module's guard fails the run if a Postgres data volume outlived its
container.
"""

import asyncio
import importlib
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from sdlc.calibration.models import CalibrationSample
from sdlc.capability.models import (
    CapabilityFingerprint,
    CapabilityIdentity,
    IdentityStatus,
    RetiredReason,
    SignalTier,
)
from sdlc.dispositions.models import Disposition, FindingDisposition
from sdlc.measurement import Measurement

PG_IMAGE = "postgres:16.16"
REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DB = "t107_data"
DATA_MOUNT = (
    '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}'
)
LEDGER_TABLES = (
    "system.capability_registry", "system.capability_identity", "system.capability_event",
    "system.finding_disposition_registry", "system.finding_disposition",
    "system.finding_disposition_event", "system.gate_calibration",
)  # fmt: skip
VOLUME_OF: dict[str, str] = {}  # the Postgres container's anonymous data volume, for the guard
BACKENDS = [
    pytest.param("dev", id="sqlite"),
    pytest.param("postgres", marks=pytest.mark.docker, id="postgres"),
]
KEY = "SS1:hardcoded-secret:src/a.py:"


def cap() -> Any:
    """sdlc.capability.store, imported here so that each test is counted RED on its own."""
    return importlib.import_module("sdlc.capability.store")


def dis() -> Any:
    """sdlc.dispositions.store, imported lazily for the same reason."""
    return importlib.import_module("sdlc.dispositions.store")


def cal() -> Any:
    """sdlc.calibration.store, imported lazily for the same reason."""
    return importlib.import_module("sdlc.calibration.store")


def board_pg() -> Any:
    """sdlc.board.postgres, the pools the Postgres backends borrow, imported lazily."""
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


def _fp(*contract: str) -> CapabilityFingerprint:
    """A fingerprint with the given contract signals, as the identity suites build them."""
    return CapabilityFingerprint(
        tiers={SignalTier.CONTRACT: list(contract)}, collected=Measurement.measured(1.0)
    )


def _identity(bc_id: str, fp: CapabilityFingerprint, **kw: Any) -> CapabilityIdentity:
    kw.setdefault("project", "p")
    return CapabilityIdentity(bc_id=bc_id, first_seen_run="r0", fingerprint=fp, **kw)


def _fd(kind: str = "vulnerability", key: str = KEY, **kw: Any) -> FindingDisposition:
    base = dict(
        kind=kind,
        key=key,
        disposition=Disposition.ACCEPTED_RISK,
        approved_by="maks",
        reason="reviewed, tolerated",
        decided_at=datetime.now(UTC),
    )
    base.update(kw)
    return FindingDisposition(**base)


def _sample(
    gate: str, bucket: str, confidence: float, label: float, run_id: str
) -> CalibrationSample:
    return CalibrationSample(
        gate=gate, bucket_key=bucket, confidence=confidence, outcome_label=label, run_id=run_id
    )


class Stack:
    """One throwaway Postgres: the migrated ledger stores, and kroker_system's login."""

    def __init__(self, net: str, pg_name: str, pw: str) -> None:
        self.net, self.pg, self.pw, self.port = net, pg_name, pw, 0
        self.login_pw = secrets.token_urlsafe(18)

    @property
    def dsn(self) -> str:
        """The DSN of kroker_system's login, to the data store."""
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

    def reset_ledgers(self) -> None:
        """Empties the seven ledger tables and restarts their identities. CASCADE: the registry
        tables are referenced by their event and identity tables."""
        self.run(f"TRUNCATE {', '.join(LEDGER_TABLES)} RESTART IDENTITY CASCADE")

    def install(self) -> None:
        """The real install: kroker_migrate applies the stores, then kroker_system's login is
        made by SQL, a member of the role the migration created."""
        env = {k: v for k, v in os.environ.items() if not k.startswith("KROKER_")}
        env |= {
            "KROKER_MIGRATE_DSN": (
                f"postgresql://postgres:{self.pw}@127.0.0.1:{self.port}/postgres?connect_timeout=5"
            ),
            "KROKER_CONTROL_DB": "t107_control",
            "KROKER_DATA_DB": DATA_DB,
            "TEMPORAL_DB": "t107_temporal",
            "TEMPORAL_VISIBILITY_DB": "t107_temporal_vis",
            "HINDSIGHT_DB": "t107_hindsight",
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
    net, name = f"kroker-test-t107-net-{pid}", f"kroker-test-t107-pg-{pid}"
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
def ledger(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[Any, Any, Any, str]]:
    """The three stores on one backend, empty: (identity, disposition, calibration, backend).
    The stores are closed on teardown."""
    backend = request.param
    if backend == "postgres":
        stack = request.getfixturevalue("stack")
        monkeypatch.setenv("SDLC_LEDGER_BACKEND", "postgres")
        monkeypatch.setenv("KROKER_DATA_DSN_SYSTEM", stack.dsn)
        board_pg().close_pools()
        stack.reset_ledgers()
    else:
        monkeypatch.setenv("SDLC_LEDGER_BACKEND", "dev")
        monkeypatch.delenv("KROKER_DATA_DSN_SYSTEM", raising=False)
    db = tmp_path / "board.sqlite3"  # the dev backend's file; postgres ignores it
    stores = (
        cap().BoardIdentityStore(db=db),
        dis().BoardFindingDispositionStore(db=db),
        cal().CalibrationLedger(db=db),
    )
    try:
        assert [s.backend for s in stores] == [backend] * 3  # new attribute: RED until T107
        yield (*stores, backend)
    finally:
        for store in stores:
            store.close()
        if backend == "postgres":
            board_pg().close_pools()


# --- shared ground above; Round A (qa-happy) below ---------------------------------------------


def test_h01_identities_load_empty_then_round_trip_upsert_and_isolate(ledger):
    identity, *_ = ledger
    assert identity.load("p") == []
    assert identity.registry_version("p") == 0
    fp = _fp("POST /a")
    rows = [_identity("BC-002", fp), _identity("BC-001", fp)]
    assert identity.apply("p", rows, expected_version=0) == 1
    loaded = identity.load("p")
    assert [(r.bc_id, r.status, r.first_seen_run) for r in loaded] == [
        ("BC-001", IdentityStatus.ACTIVE, "r0"),
        ("BC-002", IdentityStatus.ACTIVE, "r0"),
    ]
    retired = _identity(
        "BC-001", fp, status=IdentityStatus.RETIRED, retired_reason=RetiredReason.NOT_OBSERVED
    )
    assert identity.apply("p", [retired], expected_version=1) == 2
    upserted = identity.load("p")
    assert [(r.bc_id, r.status) for r in upserted] == [
        ("BC-001", IdentityStatus.RETIRED),
        ("BC-002", IdentityStatus.ACTIVE),
    ]
    assert identity.apply("q", [_identity("BC-001", fp, project="q")], expected_version=0) == 1
    assert [r.bc_id for r in identity.load("p")] == ["BC-001", "BC-002"]
    assert [r.bc_id for r in identity.load("q")] == ["BC-001"]
    assert identity.registry_version("q") == 1


def test_h02_each_row_writes_one_event_and_the_batch_detail_overrides_it(ledger):
    identity, *_ = ledger
    fp = _fp("GET /x")
    identity.apply("p", [_identity("BC-001", fp), _identity("BC-002", fp)], expected_version=0)
    assert identity.events("p", "BC-001") == ["active"]
    assert identity.events("p", "BC-002") == ["active"]
    retired = _identity(
        "BC-001", fp, status=IdentityStatus.RETIRED, retired_reason=RetiredReason.NOT_OBSERVED
    )
    identity.apply("p", [retired], expected_version=1)
    assert identity.events("p", "BC-001") == ["active", "retired"]
    identity.apply("p", [_identity("BC-002", fp)], expected_version=2, detail="batch review")
    assert identity.events("p", "BC-002") == ["active", "batch review"]
    assert identity.events("p", "BC-999") == []


def test_h03_a_stale_version_conflicts_and_a_foreign_row_is_refused(ledger):
    identity, *_ = ledger
    st = cap()
    fp = _fp("GET /x")
    identity.apply("p", [_identity("BC-001", fp)], expected_version=0)
    with pytest.raises(st.IdentityConflictError) as stale:
        identity.apply("p", [_identity("BC-002", fp)], expected_version=0)
    assert "is 1, caller expected 0" in str(stale.value)
    assert [r.bc_id for r in identity.load("p")] == ["BC-001"]
    assert identity.registry_version("p") == 1
    with pytest.raises(st.IdentityStoreError):
        identity.apply("p", [_identity("BC-003", fp, project="q")], expected_version=1)
    assert [r.bc_id for r in identity.load("p")] == ["BC-001"]
    assert identity.load("q") == []
    assert identity.registry_version("q") == 0


def test_h04_the_allocator_mints_in_order_and_never_repeats(ledger):
    identity, *_ = ledger
    fp = _fp("x")
    mint = identity.allocator("p")
    assert [mint(), mint()] == ["BC-001", "BC-002"]
    identity.apply("p", [_identity("BC-001", fp)], expected_version=0)
    after = mint()
    assert after.startswith("BC-") and len(after) == 6, after
    assert int(after[3:]) > 2, "a minted id was repeated after an apply"
    assert identity.allocator("q")() == "BC-001"


def test_h05_dispositions_round_trip_revise_and_do_not_collide(ledger):
    _, disposition, _, _ = ledger
    assert disposition.load("p") == []
    assert disposition.registry_version("p") == 0
    assert disposition.apply("p", _fd(), expected_version=0, actor="maks") == 1
    loaded = disposition.load("p")
    assert [(d.kind, d.key, d.disposition) for d in loaded] == [
        ("vulnerability", KEY, Disposition.ACCEPTED_RISK)
    ]
    revised = _fd(disposition=Disposition.FALSE_POSITIVE, reason="re-read")
    assert disposition.apply("p", revised, expected_version=1, actor="maks") == 2
    (only,) = disposition.load("p")
    assert only.disposition is Disposition.FALSE_POSITIVE
    assert disposition.apply("p", _fd("testability"), expected_version=2, actor="maks") == 3
    both = disposition.load("p")
    assert [(d.kind, d.key) for d in both] == [("testability", KEY), ("vulnerability", KEY)]


def test_h06_two_applies_leave_two_events_and_a_stale_version_conflicts(ledger):
    _, disposition, _, _ = ledger
    st = dis()
    disposition.apply("p", _fd(), expected_version=0, actor="maks", operation="dispose")
    revised = _fd(disposition=Disposition.FALSE_POSITIVE)
    disposition.apply("p", revised, expected_version=1, actor="maks", operation="revise")
    assert disposition.events("p", "vulnerability", KEY) == ["dispose", "revise"]
    with pytest.raises(st.FindingDispositionConflictError) as stale:
        disposition.apply("p", _fd(key="other"), expected_version=1, actor="maks")
    assert "is 2, caller expected 1" in str(stale.value)
    assert disposition.registry_version("p") == 2
    assert disposition.events("p", "vulnerability", "other") == []
    assert [d.key for d in disposition.load("p")] == [KEY]


def test_h07_the_ledger_appends_reads_the_newest_window_and_summarises(ledger):
    _, _, calibration, _ = ledger
    calibration.append([])
    assert calibration.summary() == []
    assert calibration.recent("g", "b") == []
    calibration.append([_sample("g", "b", 0.2, 0.0, "r1")])
    calibration.append([_sample("g", "b", 0.5, 1.0, "r2"), _sample("g", "b", 0.9, 1.0, "r3")])
    pairs = calibration.recent("g", "b")
    assert [(round(c, 6), round(v, 6)) for c, v in pairs] == [(0.2, 0.0), (0.5, 1.0), (0.9, 1.0)]
    newest = calibration.recent("g", "b", limit=2)
    assert [(round(c, 6), round(v, 6)) for c, v in newest] == [(0.5, 1.0), (0.9, 1.0)]
    calibration.append([_sample("g", "c", 0.3, 0.0, "r4")])
    rows = calibration.summary()
    assert [(r.gate, r.bucket_key) for r in rows] == [("g", "b"), ("g", "c")]
    for row in rows:
        assert isinstance(row.last_sample_at, str)
        datetime.fromisoformat(row.last_sample_at)


# --- Round B (qa-chaos): c01-c08, appended below Round A's tests --------------------------------


def _race(factories: list[Callable[[], Any]], actions: list[Callable[[Any], Any]]) -> list:
    """Each store is opened inside its own thread (a SQLite connection belongs to the thread that
    opened it), the threads are released together, and each outcome is the action's return value
    or the exception it raised."""
    barrier = threading.Barrier(len(factories))
    outcomes: list[object] = [None] * len(factories)

    def runner(slot: int) -> None:
        try:
            store = factories[slot]()
            try:
                barrier.wait(10)
                outcomes[slot] = actions[slot](store)
            finally:
                store.close()
        except Exception as exc:  # the outcome is the exception itself
            outcomes[slot] = exc

    threads = [threading.Thread(target=runner, args=(i,)) for i in range(len(factories))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    return outcomes


def test_c01_two_applies_on_one_expected_version_one_wins_and_one_conflicts(ledger, tmp_path):
    identity, disposition, _, _ = ledger
    st, db = cap(), tmp_path / "board.sqlite3"
    fp = _fp("GET /x")
    outcomes = _race(
        [lambda: cap().BoardIdentityStore(db=db)] * 2,
        [
            lambda s: s.apply("p", [_identity("BC-001", fp)], expected_version=0),
            lambda s: s.apply("p", [_identity("BC-002", fp)], expected_version=0),
        ],
    )
    assert sum(isinstance(o, st.IdentityConflictError) for o in outcomes) == 1, outcomes
    assert sum(not isinstance(o, Exception) for o in outcomes) == 1, outcomes
    assert identity.registry_version("p") == 1
    assert len(identity.load("p")) == 1, "the winner's rows, and only those"
    dstore = dis()
    outcomes = _race(
        [lambda: dstore.BoardFindingDispositionStore(db=db)] * 2,
        [
            lambda s: s.apply("p", _fd(), expected_version=0, actor="a"),
            lambda s: s.apply("p", _fd(reason="other"), expected_version=0, actor="b"),
        ],
    )
    conflicts = dstore.FindingDispositionConflictError
    assert sum(isinstance(o, conflicts) for o in outcomes) == 1, outcomes
    assert sum(not isinstance(o, Exception) for o in outcomes) == 1, outcomes
    assert disposition.registry_version("p") == 1
    assert len(disposition.load("p")) == 1


def _mint_twice(store: Any) -> list[str]:
    mint = store.allocator("p")
    return [mint(), mint()]


def test_c02_the_allocator_under_eight_threads_never_repeats_an_id(ledger, tmp_path):
    db = tmp_path / "board.sqlite3"
    outcomes = _race([lambda: cap().BoardIdentityStore(db=db)] * 8, [_mint_twice] * 8)
    assert not [o for o in outcomes if isinstance(o, Exception)], outcomes
    ids = [minted for pair in outcomes for minted in pair]
    assert len(ids) == 16 and len(set(ids)) == 16, ids


def test_c03_a_second_store_of_the_same_backend_sees_every_row(ledger, tmp_path):
    identity, disposition, calibration, _ = ledger
    identity.apply("p", [_identity("BC-001", _fp("x"))], expected_version=0)
    disposition.apply("p", _fd(), expected_version=0, actor="maks")
    calibration.append([_sample("g", "b", 0.4, 1.0, "r1")])
    db = tmp_path / "board.sqlite3"
    twins = (
        cap().BoardIdentityStore(db=db),
        dis().BoardFindingDispositionStore(db=db),
        cal().CalibrationLedger(db=db),
    )
    try:
        assert [r.bc_id for r in twins[0].load("p")] == ["BC-001"]
        assert twins[0].registry_version("p") == 1
        assert [d.key for d in twins[1].load("p")] == [KEY]
        assert [(round(c, 6), round(v, 6)) for c, v in twins[2].recent("g", "b")] == [(0.4, 1.0)]
    finally:
        for twin in twins:
            twin.close()


def test_c04_close_ends_a_dev_file_and_leaves_a_postgres_store_usable(ledger):
    identity, _, _, backend = ledger
    identity.close()
    if backend == "dev":
        with pytest.raises(sqlite3.ProgrammingError):
            identity.load("p")
        return
    assert identity.apply("p", [_identity("BC-001", _fp("x"))], expected_version=0) == 1
    assert [r.bc_id for r in identity.load("p")] == ["BC-001"]


def test_c05_the_switch_reads_the_process_and_under_postgres_ignores_db(ledger, tmp_path):
    _, _, _, backend = ledger
    st = cap()
    assert st.ledger_backend({}) == "dev"
    assert st.ledger_backend({"SDLC_LEDGER_BACKEND": "postgres"}) == "postgres"
    for bad in ("Ledger", "s3"):
        with pytest.raises(st.LedgerConfigError) as refused:
            st.ledger_backend({"SDLC_LEDGER_BACKEND": bad})
        assert "SDLC_LEDGER_BACKEND" in str(refused.value) and bad in str(refused.value)
    assert st.ledger_backend() == backend  # environ None reads the process: the fixture's value
    if backend == "postgres":
        store = st.BoardIdentityStore(db=tmp_path / "no-such-dir" / "gone.sqlite3")
        try:
            assert store.backend == "postgres"
            assert store.apply("p", [_identity("BC-001", _fp("x"))], expected_version=0) == 1
        finally:
            store.close()


def test_c06_the_boot_check_refuses_a_missing_dsn_on_postgres_and_ignores_it_on_dev(monkeypatch):
    from sdlc import worker

    st = cap()
    with pytest.raises(ValueError, match="KROKER_DATA_DSN_SYSTEM is required"):
        st.check_ledger_config({"SDLC_LEDGER_BACKEND": "postgres"})
    st.check_ledger_config({"SDLC_LEDGER_BACKEND": "dev", "KROKER_DATA_DSN_SYSTEM": "not a dsn"})
    monkeypatch.setenv("SDLC_LEDGER_BACKEND", "postgres")
    monkeypatch.delenv("KROKER_DATA_DSN_SYSTEM", raising=False)
    started = time.monotonic()
    with pytest.raises(SystemExit) as exited:
        asyncio.run(asyncio.wait_for(worker.main(), 20))
    assert "KROKER_DATA_DSN_SYSTEM" in str(exited.value.code)
    assert time.monotonic() - started < 15


@pytest.mark.docker
def test_c07_the_seven_tables_hold_the_rows_as_the_system_login_and_the_stores_share_pools(
    stack, monkeypatch, tmp_path
):
    monkeypatch.setenv("SDLC_LEDGER_BACKEND", "postgres")
    monkeypatch.setenv("KROKER_DATA_DSN_SYSTEM", stack.dsn)
    board_pg().close_pools()
    stack.reset_ledgers()
    db = tmp_path / "ignored.sqlite3"
    identity, disposition, calibration = (
        cap().BoardIdentityStore(db=db),
        dis().BoardFindingDispositionStore(db=db),
        cal().CalibrationLedger(db=db),
    )
    try:
        identity.apply("p", [_identity("BC-001", _fp("x"))], expected_version=0)
        disposition.apply("p", _fd(), expected_version=0, actor="maks")
        calibration.append([_sample("g", "b", 0.4, 1.0, "r1")])
        for table in LEDGER_TABLES:
            assert stack.count(table) == 1, table
        seen = stack.rows("SELECT usename, application_name FROM pg_stat_activity")
        assert ("kroker_system_login", "kroker_system") in seen, seen
        assert ("postgres", "kroker_system") not in seen, seen
        assert [u for u, _ in seen].count("kroker_system_login") == 1, "one pool, one connection"
    finally:
        for store in (identity, disposition, calibration):
            store.close()
        board_pg().close_pools()


def test_c08_importing_a_store_module_loads_no_storage_module():
    assert cap().BACKEND_ENV == "SDLC_LEDGER_BACKEND"  # the switch is part of the rule (RED now)
    script = (
        "import sys\n"
        "import sdlc.capability.store, sdlc.dispositions.store, sdlc.calibration.store\n"
        "print([m for m in sys.modules if m.startswith('sdlc.storage')])\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", script], cwd=REPO_ROOT, capture_output=True, text=True,
        timeout=120, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout.strip() == "[]", done.stdout


# --- 028 T004 (qa-happy): the confidence threshold on both backends, RED until T005 ------------


def test_h08_the_threshold_filter_applies_before_the_window_on_both_backends(ledger):
    from sdlc.calibration.verdict import WINDOW
    from sdlc.core.models import GateConfig

    threshold = GateConfig().threshold
    _, _, calibration, _ = ledger
    calibration.append([_sample("g", "b", 0.9, 0.9, f"c{i}") for i in range(20)])
    calibration.append([_sample("g", "b", 0.5, 1.0, f"l{i}") for i in range(WINDOW)])
    kept = calibration.recent("g", "b", min_confidence=threshold)
    assert [(round(c, 6), round(v, 6)) for c, v in kept] == [(0.9, 0.9)] * 20
    assert len(calibration.recent("g", "b")) == WINDOW  # unfiltered: the newest 200
    [row] = calibration.summary()
    assert (row.recorded, row.verdict.n, row.verdict.verdict) == (20 + WINDOW, 20, "calibrated")


def test_h09_a_sample_exactly_at_the_threshold_counts_on_both_backends(ledger):
    from sdlc.core.models import GateConfig

    threshold = GateConfig().threshold
    _, _, calibration, _ = ledger
    calibration.append(
        [_sample("g", "b", threshold, threshold, f"e{i}") for i in range(19)]
        + [_sample("g", "b", threshold - 0.01, threshold - 0.01, "below")]
    )
    kept = calibration.recent("g", "b", min_confidence=threshold)
    assert len(kept) == 19
    assert all(round(c, 6) == round(threshold, 6) for c, _ in kept)
    calibration.append([_sample("g", "b", threshold, threshold, "edge")])
    assert len(calibration.recent("g", "b", min_confidence=threshold)) == 20
