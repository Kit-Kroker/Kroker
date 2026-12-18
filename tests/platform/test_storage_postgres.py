"""027 T105 (stage BE-1): one connection pool per data-store role, sdlc.storage.postgres.

The contract is .workspace/tmp/be1-executor/t105/contract.md. Round A (qa-happy) wrote the shared
ground and h01-h10, both RED before anything was implemented; Round B (qa-chaos) appends c01-c08.
sdlc.storage.postgres and psycopg_pool are imported lazily, inside a test or helper, so a test is
counted RED on its own. The docker tests carry the docker marker and skip without Docker; the
container and network are removed in the fixture's finally, and the module's guard fails the run
if a Postgres data volume outlived its container.
"""

import ast
import importlib
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PG_IMAGE = "postgres:16.16"
CANARY = "canary-t105"
MAX_VAR = "KROKER_DATA_POOL_MAX_SIZE"
FIVE = ("kroker_agent", "kroker_gateway", "kroker_system", "kroker_secrets", "kroker_harness")
VAR_OF = {
    "kroker_agent": "KROKER_DATA_DSN_AGENT",
    "kroker_gateway": "KROKER_DATA_DSN_GATEWAY",
    "kroker_system": "KROKER_DATA_DSN_SYSTEM",
    "kroker_secrets": "KROKER_DATA_DSN_SECRETS",
    "kroker_harness": "KROKER_DATA_DSN_HARNESS",
}
# Each one a syntactically valid DSN to 127.0.0.1:1, where nothing listens; CANARY is the password.
DSNS = {
    var: f"postgresql://{role}_login:{CANARY}@127.0.0.1:1/postgres?connect_timeout=2"
    for role, var in VAR_OF.items()
}
VALID = dict(DSNS)
DATA_MOUNT = (
    '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}'
)
VOLUME_OF: dict[str, str] = {}  # the Postgres container's anonymous data volume, for the guard
requires_docker = pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH")


def mod() -> Any:
    """sdlc.storage.postgres, imported here so that each test is counted RED on its own."""
    return importlib.import_module("sdlc.storage.postgres")


def docker(*argv: str, env: Mapping[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", *argv], capture_output=True, text=True, timeout=300, check=False,
        env=dict(env) if env is not None else None,
    )  # fmt: skip


def poll(check: Callable[[], bool], what: str, seconds: float = 90) -> None:
    deadline = time.monotonic() + seconds
    while not check():
        if time.monotonic() > deadline:
            pytest.fail(f"timed out waiting for {what}")
        time.sleep(1)


def _apply(base: dict[str, str], over: Mapping[str, str | None]) -> dict[str, str]:
    for key, value in over.items():
        if value is None:
            base.pop(key, None)
        else:
            base[key] = value
    return base


def env(**over: str | None) -> dict[str, str]:
    """VALID plus the overrides; None unsets a variable."""
    return _apply(dict(VALID), over)


class Stack:
    """One throwaway Postgres on one network, with two roles and their logins."""

    def __init__(self, net: str, pg: str, pw: str) -> None:
        self.net, self.pg, self.pw, self.port = net, pg, pw, 0
        self.login_pw = secrets.token_urlsafe(18)

    def dsn(self, role: str) -> str:
        """The DSN of the role's own login, <role>_login, with the login password."""
        return (
            f"postgresql://{role}_login:{self.login_pw}@127.0.0.1:{self.port}"
            "/postgres?connect_timeout=5"
        )

    def _connect(self) -> Any:
        psycopg = importlib.import_module("psycopg")
        return psycopg.connect(
            host="127.0.0.1", port=self.port, dbname="postgres", user="postgres",
            password=self.pw, autocommit=True, connect_timeout=5,
        )  # fmt: skip

    def run(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        """One statement that returns no rows, as postgres, autocommit."""
        with self._connect() as conn:
            conn.execute(sql, params)

    def rows(self, sql: str, params: tuple[Any, ...] = ()) -> list[tuple]:
        """One statement that returns rows, as postgres."""
        with self._connect() as conn:
            return conn.execute(sql, params).fetchall()

    def backends(self, login: str) -> int:
        """The server connections of one login, from pg_stat_activity."""
        query = "SELECT count(*) FROM pg_stat_activity WHERE usename = %s"
        return self.rows(query, (login,))[0][0]

    def setup(self) -> None:
        """Two roles, each with its login: kroker_system may read and write t105_probe, and
        nothing grants kroker_agent anything. t105_plain carries no grant at all."""
        login = "CREATE ROLE {0}_login LOGIN PASSWORD '{1}' IN ROLE {0}"
        for sql in (
            "CREATE ROLE kroker_system NOLOGIN",
            "CREATE ROLE kroker_agent NOLOGIN",
            login.format("kroker_system", self.login_pw),
            login.format("kroker_agent", self.login_pw),
            "CREATE TABLE public.t105_plain (v text)",
            "CREATE TABLE public.t105_probe (v text)",
            "GRANT SELECT, INSERT ON public.t105_probe TO kroker_system",
        ):  # fmt: skip
            self.run(sql)


def live_env(stack: Stack, *roles: str) -> dict[str, str]:
    """The environment with the given roles pointed at their logins in the container."""
    return env(**{VAR_OF[role]: stack.dsn(role) for role in roles})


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
    """One Postgres container of the pinned image, polled ready, removed with its volume."""
    pid = os.getpid()
    net, pg = f"kroker-test-t105-net-{pid}", f"kroker-test-t105-pg-{pid}"
    made = Stack(net, pg, secrets.token_urlsafe(18))
    assert docker("network", "create", net).returncode == 0
    try:
        run = ["run", "-d", "--name", pg, "--network", net, "-e", "POSTGRES_PASSWORD"]
        started = docker(
            *run, "-p", "127.0.0.1:0:5432", PG_IMAGE,
            env={**os.environ, "POSTGRES_PASSWORD": made.pw},
        )  # fmt: skip
        assert started.returncode == 0, started.stderr
        VOLUME_OF["pg_data"] = docker("inspect", "-f", DATA_MOUNT, pg).stdout.strip()
        made.port = int(docker("port", pg, "5432").stdout.splitlines()[0].rsplit(":", 1)[1])
        ready = ["exec", pg, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"]
        poll(lambda: docker(*ready).returncode == 0, "postgres ready")
        made.setup()
        yield made
    finally:
        docker("rm", "-f", "-v", pg)
        docker("network", "rm", net)


# --- shared ground above; Round A (qa-happy) below ---------------------------------------------


def test_h01_roles_are_the_five_data_store_roles_in_order_and_map_to_their_variables():
    postgres = mod()
    assert postgres.ROLES == FIVE
    assert postgres.DSN_PREFIX == "KROKER_DATA_DSN_"
    assert postgres.MAX_SIZE_VAR == MAX_VAR
    assert postgres.DEFAULT_MAX_SIZE == 8
    assert postgres.dsn_variable("kroker_system") == "KROKER_DATA_DSN_SYSTEM"
    assert {role: postgres.dsn_variable(role) for role in FIVE} == VAR_OF


def test_h02_from_env_builds_five_closed_pools_that_connect_to_nothing():
    postgres = mod()
    started = time.monotonic()
    pools = postgres.RolePools.from_env(VALID, postgres.ROLES)
    try:
        assert time.monotonic() - started < 2
        assert pools.roles == frozenset(FIVE)
        for role in FIVE:
            pool = pools.pool(role)
            assert (pool.closed, pool.name, pool.min_size, pool.max_size) == (True, role, 0, 8)
    finally:
        pools.close()


def test_h03_a_repeated_role_counts_once_and_an_empty_list_reads_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    postgres = mod()
    for var in (*VAR_OF.values(), MAX_VAR):
        monkeypatch.delenv(var, raising=False)  # env is read alone
    roles = ("kroker_system", "kroker_system", "kroker_agent")
    twice = postgres.RolePools.from_env(VALID, roles)
    try:
        assert twice.roles == frozenset({"kroker_system", "kroker_agent"})
    finally:
        twice.close()
    one = postgres.RolePools.from_env(VALID, ("kroker_system",))
    try:
        assert one.roles == frozenset({"kroker_system"})
    finally:
        one.close()
    # No role asked for: nothing is read, so even a broken variable is no error.
    broken = {VAR_OF["kroker_system"]: "not a dsn", MAX_VAR: "abc"}
    empty = postgres.RolePools.from_env(broken, ())
    try:
        assert empty.roles == frozenset()
    finally:
        empty.close()


def test_h04_the_size_knob_sets_max_size_on_every_pool():
    postgres = mod()
    pools = postgres.RolePools.from_env(env(KROKER_DATA_POOL_MAX_SIZE="4"), FIVE)
    try:
        assert [pools.pool(role).max_size for role in FIVE] == [4] * 5
    finally:
        pools.close()


def test_h05_sdlc_storage_re_exports_the_five_names_of_the_postgres_module():
    package = importlib.import_module("sdlc.storage")
    postgres = mod()
    for name in ("ROLES", "DSN_PREFIX", "dsn_variable", "DataStoreConfigError", "RolePools"):
        assert getattr(package, name) is getattr(postgres, name), name


@requires_docker
@pytest.mark.docker
def test_h06_construction_opens_nothing_and_the_first_borrow_connects_as_the_login(stack):
    postgres = mod()
    pools = postgres.RolePools.from_env(live_env(stack, "kroker_system"), ("kroker_system",))
    try:
        assert stack.backends("kroker_system_login") == 0
        pool = pools.pool("kroker_system")
        assert pool.closed is True
        with pools.connection("kroker_system") as conn:
            who = conn.execute(
                "SELECT current_user, current_setting('application_name')"
            ).fetchone()
        assert who == ("kroker_system_login", "kroker_system")
        assert pool.closed is False
        assert stack.backends("kroker_system_login") == 1
    finally:
        pools.close()


@requires_docker
@pytest.mark.docker
def test_h07_a_second_borrow_reuses_the_server_connection_and_sees_the_first_commit(stack):
    postgres = mod()
    pools = postgres.RolePools.from_env(live_env(stack, "kroker_system"), ("kroker_system",))
    try:
        with pools.connection("kroker_system") as conn:
            first = conn.execute("SELECT pg_backend_pid()").fetchone()[0]
            conn.execute("INSERT INTO public.t105_probe (v) VALUES ('first')")
        with pools.connection("kroker_system") as conn:
            second = conn.execute("SELECT pg_backend_pid()").fetchone()[0]
            seen = conn.execute("SELECT v FROM public.t105_probe").fetchall()
        assert second == first
        assert ("first",) in seen
        assert stack.backends("kroker_system_login") == 1
    finally:
        pools.close()


@requires_docker
@pytest.mark.docker
def test_h08_a_connection_killed_on_the_server_is_replaced_at_the_next_borrow(stack):
    postgres = mod()
    pools = postgres.RolePools.from_env(live_env(stack, "kroker_system"), ("kroker_system",))
    try:
        with pools.connection("kroker_system") as conn:
            first = conn.execute("SELECT pg_backend_pid()").fetchone()[0]
        stack.rows("SELECT pg_terminate_backend(%s)", (first,))
        gone = "SELECT count(*) FROM pg_stat_activity WHERE pid = %s"
        poll(lambda: stack.rows(gone, (first,))[0][0] == 0, "the killed backend to go")
        with pools.connection("kroker_system") as conn:
            second = conn.execute("SELECT pg_backend_pid()").fetchone()[0]
        assert second != first
    finally:
        pools.close()


@requires_docker
@pytest.mark.docker
def test_h09_close_closes_every_pool_and_leaves_no_connection_and_with_does_the_same(stack):
    psycopg_pool = importlib.import_module("psycopg_pool")
    postgres = mod()
    roles = ("kroker_system", "kroker_agent")
    pools = postgres.RolePools.from_env(live_env(stack, *roles), roles)
    for role in roles:
        with pools.connection(role) as conn:
            conn.execute("SELECT 1")
    assert [stack.backends(f"{role}_login") for role in roles] == [1, 1]
    pools.close()
    poll(lambda: all(stack.backends(f"{r}_login") == 0 for r in roles), "the pools to close")
    assert all(pools.pool(role).closed for role in roles)
    with pytest.raises(psycopg_pool.PoolClosed), pools.connection("kroker_system"):
        pass
    with postgres.RolePools.from_env(live_env(stack, "kroker_system"), ("kroker_system",)) as held:
        with held.connection("kroker_system") as conn:
            conn.execute("SELECT 1")
    assert held.pool("kroker_system").closed is True
    poll(lambda: stack.backends("kroker_system_login") == 0, "the with-block to close")
    with pytest.raises(psycopg_pool.PoolClosed), held.connection("kroker_system"):
        pass


@requires_docker
@pytest.mark.docker
def test_h10_the_pool_adds_no_privilege_a_table_without_a_grant_is_refused(stack):
    psycopg = importlib.import_module("psycopg")
    postgres = mod()
    pools = postgres.RolePools.from_env(live_env(stack, "kroker_agent"), ("kroker_agent",))
    try:
        with pools.connection("kroker_agent") as conn:
            assert conn.execute("SELECT current_user").fetchone() == ("kroker_agent_login",)
        with pytest.raises(psycopg.errors.InsufficientPrivilege) as refused:
            with pools.connection("kroker_agent") as conn:
                conn.execute("SELECT count(*) FROM public.t105_plain")
        assert refused.value.sqlstate == "42501"
    finally:
        pools.close()


# --- Round B (qa-chaos): c01-c08, appended below Round A's tests --------------------------------


def _boot_refusals() -> list:
    """c01's table: a variable unset, empty, blank or unparsable; a role that is no data-store
    role; the size knob out of 1 to 100 or not a number."""
    cases = []
    for var in VAR_OF.values():
        for value in (None, "", "   ", f"bad key={CANARY}"):
            cases.append(pytest.param({var: value}, FIVE, var, id=f"{var}={value!r}"))
    for role in ("kroker_control", "", "system", "SYSTEM"):
        cases.append(pytest.param({}, (role,), role, id=f"role={role!r}"))
    # the last two are Unicode digits: str.isdigit() is true for them, int() is not kind
    for value in ("0", "-1", "101", "abc", "\u00b2", "\u0664"):
        cases.append(pytest.param({MAX_VAR: value}, FIVE, MAX_VAR, id=f"{MAX_VAR}={value}"))
    return cases


@pytest.mark.parametrize(("over", "roles", "named"), _boot_refusals())
def test_c01_a_broken_boot_environment_is_refused_naming_its_variable_never_a_value(
    over, roles, named
):
    postgres = mod()
    with pytest.raises(postgres.DataStoreConfigError) as refused:
        postgres.RolePools.from_env(env(**over), roles)
    message = str(refused.value)
    assert named in message and CANARY not in message and "\n" not in message, message


@requires_docker
@pytest.mark.docker
def test_c02_a_role_the_worker_was_not_given_is_refused_and_opens_no_connection(stack):
    postgres = mod()
    logins = ("kroker_system_login", "kroker_agent_login")
    before = {login: stack.backends(login) for login in logins}
    given = live_env(stack, "kroker_system", "kroker_agent")
    pools = postgres.RolePools.from_env(given, ("kroker_system",))
    try:
        with pytest.raises(postgres.DataStoreConfigError) as gate:
            pools.pool("kroker_agent")
        with pytest.raises(postgres.DataStoreConfigError) as again:
            with pools.connection("kroker_gateway"):
                pass
        with pytest.raises(postgres.DataStoreConfigError):
            with pools.connection("kroker_control"):
                pass
        assert "kroker_agent" in str(gate.value) and VAR_OF["kroker_agent"] in str(gate.value)
        assert "kroker_gateway" in str(again.value) and VAR_OF["kroker_gateway"] in str(again.value)
        assert {login: stack.backends(login) for login in logins} == before
    finally:
        pools.close()


@requires_docker
@pytest.mark.docker
def test_c03_the_bound_holds_one_connection_and_a_second_borrow_times_out_then_recovers(stack):
    postgres = mod()
    psycopg_pool = importlib.import_module("psycopg_pool")
    role = "kroker_system"
    pools = postgres.RolePools.from_env(
        {**live_env(stack, role), MAX_VAR: "1"}, (role,),
    )  # fmt: skip
    try:
        held = pools.connection(role)
        held.__enter__()
        try:
            started = time.monotonic()
            with pytest.raises(psycopg_pool.PoolTimeout):
                with pools.connection(role, timeout=0.5):
                    pass
            assert time.monotonic() - started < 5
        finally:
            held.__exit__(None, None, None)
        with pools.connection(role) as conn:
            assert conn.execute("SELECT 1").fetchone() == (1,)
    finally:
        pools.close()


@requires_docker
@pytest.mark.docker
def test_c04_a_wrong_password_surfaces_at_the_first_borrow_and_is_never_printed(stack):
    postgres = mod()
    psycopg = importlib.import_module("psycopg")
    wrong = f"{CANARY}-wrong"
    dsn = (
        f"postgresql://kroker_system_login:{wrong}@127.0.0.1:{stack.port}"
        "/postgres?connect_timeout=2"
    )
    pools = postgres.RolePools.from_env(env(**{VAR_OF["kroker_system"]: dsn}), ("kroker_system",))
    try:
        with pytest.raises(psycopg.OperationalError) as failed:
            with pools.connection("kroker_system", timeout=1):
                pass
        text = repr(failed.value) + str(failed.value.__cause__) + str(failed.value.__context__)
        assert CANARY not in text and wrong not in text, text
    finally:
        pools.close()


def test_c05_close_twice_is_harmless_and_a_closed_pool_is_never_reopened():
    postgres = mod()
    psycopg_pool = importlib.import_module("psycopg_pool")
    pools = postgres.RolePools.from_env(VALID, ("kroker_system",))
    pools.close()
    pools.close()
    for _ in range(2):
        # VALID points at nothing: a reopened pool would fail with another error, not PoolClosed.
        with pytest.raises(psycopg_pool.PoolClosed), pools.connection("kroker_system"):
            pass
    assert pools.pool("kroker_system").closed is True


def test_c06_importing_every_workflow_module_loads_no_storage_module():
    mod()  # the rule means nothing before the package exists
    script = (
        "import importlib, pkgutil, sys\n"
        "import sdlc.workflows as root\n"
        "for info in pkgutil.walk_packages(root.__path__, root.__name__ + '.'):\n"
        "    importlib.import_module(info.name)\n"
        "print(sorted(name for name in sys.modules if name.startswith('sdlc.storage')))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", script], cwd=REPO_ROOT, capture_output=True, text=True,
        timeout=180, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout.strip() == "[]", done.stdout


def _runs_at_import(tree: ast.Module) -> Iterator[ast.AST]:
    """The nodes that run when the module is imported: no function body, class bodies included."""

    def walk(body: list[ast.stmt]) -> Iterator[ast.AST]:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if isinstance(node, ast.ClassDef):
                yield from walk(node.body)
            else:
                yield from ast.walk(node)

    yield from walk(tree.body)


# The Postgres access: its modules import the standard library and their drivers, nothing else.
# Every module of the package runs nothing at import and reaches no package above its own. 027
# T110 put the payload offload here (it needs temporalio, and boto3 when asked); its own imports
# are pinned by tests/platform/test_payload_offload.py.
POSTGRES_ACCESS = frozenset({"__init__.py", "postgres.py"})


def test_c07_storage_imports_only_the_stdlib_and_its_drivers_and_runs_nothing_at_import():
    files = sorted((REPO_ROOT / "src/sdlc/storage").glob("*.py"))
    assert {p.name for p in files} >= POSTGRES_ACCESS, [p.name for p in files]
    allowed = set(sys.stdlib_module_names) | {"psycopg", "psycopg_pool"}
    problems = []
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        postgres_access = path.name in POSTGRES_ACCESS
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                problems += [
                    f"{path.name}:{node.lineno} imports {alias.name}"
                    for alias in node.names
                    if postgres_access and alias.name.split(".")[0] not in allowed
                ]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                if postgres_access and (node.module or "").split(".")[0] not in allowed:
                    problems.append(f"{path.name}:{node.lineno} imports {node.module}")
            elif isinstance(node, ast.ImportFrom) and node.level > 1:
                problems.append(f"{path.name}:{node.lineno} reaches above its package")
        for node in _runs_at_import(tree):
            name = getattr(node, "func", None)
            called = getattr(name, "attr", None) or getattr(name, "id", None)
            if called in ("connect", "ConnectionPool", "getenv"):
                problems.append(f"{path.name}:{node.lineno} calls {called} at import")
            if isinstance(node, (ast.Attribute, ast.Name)) and (
                getattr(node, "attr", None) == "environ" or getattr(node, "id", None) == "environ"
            ):
                problems.append(f"{path.name}:{node.lineno} reads environ at import")
    assert problems == []


def test_c08_psycopg_pool_is_pinned_exactly_in_pyproject_and_locked_in_uv_lock():
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    pins = [dep for dep in project["dependencies"] if dep.lower().startswith("psycopg-pool")]
    assert len(pins) == 1, pins
    match = re.fullmatch(r"psycopg-pool==(\d+(?:\.\d+)*)", pins[0])
    assert match, pins[0]
    lock = tomllib.loads((REPO_ROOT / "uv.lock").read_text(encoding="utf-8"))
    versions = [pkg["version"] for pkg in lock["package"] if pkg["name"] == "psycopg-pool"]
    assert versions == [match.group(1)], versions
