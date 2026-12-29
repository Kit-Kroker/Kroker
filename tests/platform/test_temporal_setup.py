"""027 T111 (stage BE-1): Temporal on Postgres with advanced visibility, and its setup.

Contract: /tmp/opencode/be1-executor/t111/contract.txt (S1-S5). H01-H11 are fast and unmarked.
DH01-DH08 carry the ``docker`` marker and skip without Docker. Every container is removed with
``docker rm -f -v``: ``pgvector/pgvector:1.0.0-pg16`` declares an anonymous data volume.
"""

import asyncio
import importlib
import os
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest
import yaml
from temporalio.api.enums.v1 import IndexedValueType as IVT
from temporalio.api.operatorservice.v1 import (
    ListSearchAttributesRequest,
    ListSearchAttributesResponse,
)
from temporalio.api.workflowservice.v1 import DescribeNamespaceRequest
from temporalio.client import Client
from temporalio.common import SearchAttributeKey, SearchAttributePair, TypedSearchAttributes
from temporalio.service import RPCError, RPCStatusCode

from sdlc.contracts.search_attributes import SEARCH_ATTRIBUTES

ROOT = Path(__file__).resolve().parents[2]
COMPOSE_PROD = ROOT / "docker-compose.prod.yml"
DEPLOY = ROOT / "deploy" / "temporal"
DYNAMIC_CONFIG, SETUP_SCRIPT = DEPLOY / "dynamicconfig.yaml", DEPLOY / "setup.sh"
REGISTER_SCRIPT = DEPLOY / "register_search_attributes.py"
PG_IMAGE = "pgvector/pgvector:1.0.0-pg16"  # PostgreSQL 16.16 with pgvector: 027 T113's pin
SERVER_IMAGE = "temporalio/server:1.32.3"
ADMIN_IMAGE = "temporalio/admin-tools:1.32.3"
SERVICES = ("postgres", "temporal-schema", "temporal", "temporal-namespace", "temporal-setup")
DATA_MOUNT = (
    '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}'
)
VOLUME_OF: dict[str, str] = {}  # the Postgres container's anonymous data volume, for the guard
WIRE = {
    "Keyword": IVT.INDEXED_VALUE_TYPE_KEYWORD,
    "KeywordList": IVT.INDEXED_VALUE_TYPE_KEYWORD_LIST,
    "Text": IVT.INDEXED_VALUE_TYPE_TEXT,
    "Int": IVT.INDEXED_VALUE_TYPE_INT,
}
EXPECTED = {name: WIRE[attr.type] for name, attr in SEARCH_ATTRIBUTES.items()}
QUERY = (
    'KrokerProjectId = "{project}" AND KrokerPendingKinds = "decision" '
    'AND KrokerTitle = "Round trip" AND KrokerCriteriaVerified = 2 AND KrokerClaimsUsed = 2'
)
DAY = 90 * 86400


def need(*paths: Path) -> None:
    for path in paths:
        assert path.is_file(), f"missing {path}"


def register() -> Any:
    return importlib.import_module("deploy.temporal.register_search_attributes")


def docker(*argv: str, env: Mapping[str, str] | None = None, check: bool = False) -> Any:
    run_env = env or os.environ
    return subprocess.run(
        ["docker", *argv], capture_output=True, text=True, check=check, env=run_env
    )


def admin_run(values: Mapping[str, str], *argv: str, net: str = "none") -> Any:
    """A throwaway admin-tools container. Values go by name (``-e NAME``), never in argv."""
    flags = [item for name in values for item in ("-e", name)]
    mount = f"{SETUP_SCRIPT}:/deploy/temporal/setup.sh:ro"
    cmd = ["run", "--rm", "--network", net, "-v", mount, *flags, ADMIN_IMAGE, *argv]
    return docker(*cmd, env={**os.environ, **values})


def poll(check: Callable[[], bool], what: str, seconds: float = 60) -> None:
    deadline = time.monotonic() + seconds
    while not check():
        if time.monotonic() > deadline:
            pytest.fail(f"timed out waiting for {what}")
        time.sleep(1)


def http_ok(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as reply:
            return reply.status == 200
    except OSError:
        return False


class TemporalStack:
    """One throwaway Postgres and one Temporal server on one network, with the setup done."""

    def __init__(self, net: str) -> None:
        pid = os.getpid()
        self.net, self.pg = net, f"kroker-test-t111-pg-{pid}"
        self.server = f"kroker-test-t111-srv-{pid}"
        self.pw = secrets.token_urlsafe(18)
        self.grpc_address = self.http_url = ""
        self.sql_env = {"SQL_HOST": self.pg, "SQL_PORT": "5432", "SQL_USER": "postgres"}
        self.temporal_env = {"TEMPORAL_ADDRESS": f"{self.server}:7233"}
        self.temporal_env |= {"TEMPORAL_NAMESPACE": "default", "TEMPORAL_RETENTION": "90d"}

    def start_postgres(self) -> None:
        run = ["run", "-d", "--name", self.pg, "--network", self.net, "-e", "POSTGRES_PASSWORD"]
        docker(*run, PG_IMAGE, env={**os.environ, "POSTGRES_PASSWORD": self.pw}, check=True)
        VOLUME_OF["pg_data"] = docker(
            "inspect", "-f", DATA_MOUNT, self.pg, check=True
        ).stdout.strip()
        probe = ["exec", self.pg, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"]
        poll(lambda: docker(*probe).returncode == 0, "postgres ready")

    def setup(self, mode: str) -> Any:
        values = {**self.sql_env, **self.temporal_env, "SQL_PASSWORD": self.pw}
        return admin_run(values, "/bin/sh", "/deploy/temporal/setup.sh", mode, net=self.net)

    def start_server(self) -> None:
        values = {
            "DB": "postgres12_pgx", "DB_PORT": "5432", "POSTGRES_SEEDS": self.pg,
            "POSTGRES_USER": "postgres", "POSTGRES_PWD": self.pw, "DBNAME": "temporal",
            "VISIBILITY_DBNAME": "temporal_visibility", "ENABLE_ES": "false",
            "BIND_ON_IP": "0.0.0.0",
            "DYNAMIC_CONFIG_FILE_PATH": "/etc/temporal/config/dynamicconfig.yaml",
        }  # fmt: skip
        flags = [item for name in values for item in ("-e", name)]
        mount = f"{DYNAMIC_CONFIG}:/etc/temporal/config/dynamicconfig.yaml:ro"
        ports = ["-p", "127.0.0.1:0:7233", "-p", "127.0.0.1:0:7243"]
        run = ["run", "-d", "--name", self.server, "--network", self.net, *ports, "-v", mount]
        docker(*run, *flags, SERVER_IMAGE, env={**os.environ, **values}, check=True)
        self.grpc_address = f"127.0.0.1:{self.port(self.server, '7233')}"
        self.http_url = f"http://127.0.0.1:{self.port(self.server, '7243')}"
        poll(lambda: http_ok(f"{self.http_url}/api/v1/cluster-info"), "temporal server")

    @staticmethod
    def port(container: str, port: str) -> str:
        return docker("port", container, port, check=True).stdout.splitlines()[0].rsplit(":", 1)[1]

    def restart_server(self) -> None:
        docker("rm", "-f", "-v", self.server, check=True)
        self.start_server()

    def run_register(self) -> Any:
        env = {"PATH": os.environ.get("PATH", "")}  # no ambient TEMPORAL_* reaches the script
        cmd = [sys.executable, str(REGISTER_SCRIPT), "--address", self.grpc_address]
        return subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, check=False)

    def psql(self, db: str, sql: str) -> str:
        cmd = ["exec", "-e", "PGPASSWORD", self.pg, "psql", "-h", "127.0.0.1", "-U", "postgres"]
        done = docker(*cmd, "-d", db, "-At", "-c", sql, env={**os.environ, "PGPASSWORD": self.pw})
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()

    def stop(self) -> None:
        docker("rm", "-f", "-v", self.server)
        docker("rm", "-f", "-v", self.pg)
        docker("network", "rm", self.net)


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
def temporal_stack() -> Iterator[TemporalStack]:
    need(DYNAMIC_CONFIG, SETUP_SCRIPT, REGISTER_SCRIPT)
    stack = TemporalStack(f"kroker-test-t111-net-{os.getpid()}")
    docker("network", "create", stack.net, check=True)
    try:
        stack.start_postgres()
        done = stack.setup("schema")
        assert done.returncode == 0, f"setup schema: {done.stderr}"
        stack.start_server()
        done = stack.setup("namespace")
        assert done.returncode == 0, f"setup namespace: {done.stderr}"
        done = stack.run_register()
        assert done.returncode == 0, done.stderr
        yield stack
    finally:
        stack.stop()


class FakeOperator:
    """An OperatorService holding custom attributes in a dict; every add is recorded."""

    def __init__(self, registered: Mapping[str, int] | None = None) -> None:
        self.custom: dict[str, int] = dict(registered or {})
        self.adds: list[dict[str, int]] = []
        self.lists = 0

    async def list_search_attributes(self, req: Any) -> Any:
        self.lists += 1
        return ListSearchAttributesResponse(custom_attributes=self.custom)

    async def add_search_attributes(self, req: Any) -> None:
        self.adds.append(dict(req.search_attributes))
        self.custom.update(req.search_attributes)


def flaky_connect(op: FakeOperator, errors: list[Exception], seen: list[Any] | None = None) -> Any:
    """A connect function: raises the given errors first, then returns a client on ``op``."""

    async def connect(*args: Any, **kwargs: Any) -> Any:
        if seen is not None:
            seen.append((args, kwargs))
        if errors:
            raise errors.pop(0)
        return type("FakeClient", (), {"operator_service": op})()

    return connect


# H01-H03: the files, as written.


def test_h01_dynamicconfig_sets_the_id_limit_and_no_forbidden_key() -> None:
    cfg = yaml.safe_load(DYNAMIC_CONFIG.read_text())
    assert cfg["limit.maxIDLength"] == [{"value": 255}]
    assert "system.forceSearchAttributesCacheRefreshOnRead" not in cfg
    # 027 T204 (FR-PLT-032): the three flags are ON - fairness and priority are live in prod.
    fairness = ("matching.useNewMatcher", "matching.enableFairness", "matching.enableMigration")
    values = {
        key: entry[0]["value"] for key, entry in cfg.items() if isinstance(entry, list) and entry
    }
    for flag in fairness:
        assert values.get(flag) is True, {flag: values.get(flag)}


def test_h02_compose_pins_wires_and_exposes_nothing_of_postgres_or_temporal() -> None:
    data = yaml.safe_load(COMPOSE_PROD.read_text())
    svc = data["services"]
    assert set(SERVICES) <= set(svc)
    pinned = {
        "postgres": PG_IMAGE,
        "temporal-schema": ADMIN_IMAGE,
        "temporal": "ghcr.io/kit-kroker/kroker-temporal:${KROKER_IMAGE_TAG:-latest}",
        "temporal-namespace": ADMIN_IMAGE,
    }
    assert {s: svc[s]["image"] for s in pinned} == pinned
    assert svc["temporal-setup"]["image"].startswith("ghcr.io/kit-kroker/kroker-worker:")
    assert "ports" not in svc["postgres"] and "ports" not in svc["temporal"]
    pg_env, temporal = svc["postgres"]["environment"], svc["temporal"]
    assert pg_env["POSTGRES_PASSWORD"] == "${POSTGRES_PASSWORD}"
    assert pg_env.get("POSTGRES_HOST_AUTH_METHOD") != "trust"
    assert "postgres-data:/var/lib/postgresql/data" in svc["postgres"]["volumes"]
    assert temporal["environment"]["DB"] == "postgres12_pgx"
    assert temporal["environment"]["ENABLE_ES"] == "false"
    assert temporal["environment"]["POSTGRES_PWD"] == "${TEMPORAL_POSTGRES_PASSWORD}"
    dyn = "./deploy/temporal/dynamicconfig.yaml:/etc/temporal/config/dynamicconfig.yaml:ro"
    assert dyn in temporal["volumes"]
    assert temporal["depends_on"] == {
        "postgres": {"condition": "service_healthy"},
        "temporal-schema": {"condition": "service_completed_successfully"},
    }
    assert svc["temporal-setup"]["depends_on"] == {
        "temporal": {"condition": "service_healthy"},
        "temporal-namespace": {"condition": "service_completed_successfully"},
    }
    assert "postgres-data" in data["volumes"] and "kroker-internal" in data["networks"]
    assert all("kroker-internal" in svc[s]["networks"] for s in SERVICES)


def test_h03_setup_sh_is_executable_strict_posix_and_holds_no_credential() -> None:
    text = SETUP_SCRIPT.read_text()
    assert os.access(SETUP_SCRIPT, os.X_OK)
    assert text.startswith("#!/bin/sh\n") and "set -eu" in text
    assert subprocess.run(["sh", "-n", str(SETUP_SCRIPT)], check=False).returncode == 0
    assert "--pw" not in text and "--password" not in text
    for default in ("SQL_PASSWORD:-", "SQL_USER:-", "postgres:postgres", "changeme"):
        assert default not in text, default


# H04-H11: the register module, on a fake OperatorService and a fake connection.


def test_h04_desired_attributes_match_the_registry_name_and_type_in_order() -> None:
    mod = register()
    assert list(mod.desired_attributes()) == list(SEARCH_ATTRIBUTES)
    assert mod.desired_attributes() == EXPECTED
    types = Counter(attr.type for attr in SEARCH_ATTRIBUTES.values())
    assert types == {"Keyword": 8, "KeywordList": 2, "Text": 1, "Int": 2}
    one = {"KrokerTitle": SEARCH_ATTRIBUTES["KrokerTitle"]}
    assert mod.desired_attributes(one) == {"KrokerTitle": IVT.INDEXED_VALUE_TYPE_TEXT}


@pytest.mark.asyncio
async def test_h05_an_empty_namespace_gets_all_thirteen_and_is_relisted() -> None:
    mod, op = register(), FakeOperator()
    result = await mod.register_search_attributes(op, "default")
    assert result == mod.RegistrationResult("default", tuple(SEARCH_ATTRIBUTES), ())
    assert op.adds == [EXPECTED] and op.custom == EXPECTED and op.lists == 2


@pytest.mark.asyncio
async def test_h06_all_thirteen_registered_with_matching_types_add_nothing() -> None:
    mod, op = register(), FakeOperator(EXPECTED)
    result = await mod.register_search_attributes(op, "default")
    assert op.adds == []
    assert result == mod.RegistrationResult("default", (), tuple(SEARCH_ATTRIBUTES))


@pytest.mark.asyncio
async def test_h07_five_registered_means_eight_are_sent_and_reported() -> None:
    mod, names = register(), tuple(SEARCH_ATTRIBUTES)
    op = FakeOperator({n: EXPECTED[n] for n in names[:5]})
    result = await mod.register_search_attributes(op, "default")
    assert [set(added) for added in op.adds] == [set(names[5:])]
    assert result == mod.RegistrationResult("default", names[5:], names[:5])


@pytest.mark.asyncio
async def test_h08_connect_and_register_retries_unavailable_then_succeeds() -> None:
    mod, op = register(), FakeOperator()
    down = RPCError("starting", RPCStatusCode.UNAVAILABLE, b"")
    result = await mod.connect_and_register(
        "temporal:7233", "default", timeout=30, connect_fn=flaky_connect(op, [down])
    )
    assert result.added == tuple(SEARCH_ATTRIBUTES) and len(op.adds) == 1


def test_h09_load_tls_config_is_none_without_paths_and_reads_the_pem_files(tmp_path: Path) -> None:
    mod = register()
    assert mod.load_tls_config() is None
    ca, cert, key = (tmp_path / n for n in ("ca.pem", "cert.pem", "key.pem"))
    for path, body in ((ca, b"CA-PEM"), (cert, b"CERT-PEM"), (key, b"KEY-PEM")):
        path.write_bytes(body)
    tls = mod.load_tls_config(str(ca), str(cert), str(key), "temporal.internal")
    got = (tls.server_root_ca_cert, tls.client_cert, tls.client_private_key, tls.domain)
    assert got == (b"CA-PEM", b"CERT-PEM", b"KEY-PEM", "temporal.internal")


@pytest.mark.parametrize(
    ("argv", "env"),
    [
        (["--address", "temporal:7233", "--namespace", "ns-a", "--timeout", "5"], {}),
        ([], {"TEMPORAL_ADDRESS": "temporal:7233", "TEMPORAL_NAMESPACE": "ns-a"}),
        ([], {"TEMPORAL_HOST": "temporal:7233", "TEMPORAL_NAMESPACE": "ns-a"}),
    ],
    ids=["flags", "env", "host-fallback"],
)
def test_h10_main_prints_the_counts_and_returns_zero(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], argv: list, env: dict
) -> None:
    mod, op, seen = register(), FakeOperator(), []
    real, connect = mod.connect_and_register, flaky_connect(op, [], seen)
    monkeypatch.setattr(
        mod, "connect_and_register", lambda *a, **k: real(*a, connect_fn=connect, **k)
    )
    assert mod.main(argv, env) == 0
    assert capsys.readouterr().out == "namespace=ns-a added=13 existing=0\n"
    assert any("temporal:7233" in (*a, *k.values()) for a, k in seen)
    assert len(op.adds) == 1


def test_h11_validators_accept_the_valid_forms() -> None:
    mod = register()
    assert mod.validate_address("[::1]:7233") == "[::1]:7233"
    assert mod.validate_address("temporal:7233") == "temporal:7233"
    assert mod.validate_namespace("kroker.prod-1") == "kroker.prod-1"
    assert (mod.validate_timeout("1"), mod.validate_timeout("3600")) == (1, 3600)


# DH01-DH08: the real images, one stack per module.


def docker_test(fn: Callable[..., Any]) -> Callable[..., Any]:
    skip = pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH")
    return pytest.mark.docker(skip(fn))


@docker_test
def test_dh01_compose_config_is_valid_with_no_env_file_and_no_passwords(tmp_path: Path) -> None:
    need(COMPOSE_PROD)
    empty = tmp_path / "empty.env"
    empty.write_text("")
    drop = {"POSTGRES_PASSWORD", "TEMPORAL_POSTGRES_PASSWORD", "TEMPORAL_POSTGRES_USER"}
    env = {k: v for k, v in os.environ.items() if k not in drop}
    cmd = ["docker", "compose", "--env-file", str(empty), "-f", str(COMPOSE_PROD), "config", "-q"]
    done = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr


@docker_test
def test_dh02_dynamic_config_validates_and_setup_sh_parses() -> None:
    need(DYNAMIC_CONFIG, SETUP_SCRIPT)
    mount = f"{DYNAMIC_CONFIG}:/etc/temporal/config/dynamicconfig.yaml:ro"
    run = ["run", "--rm", "--network", "none", "--entrypoint", "temporal-server", "-v", mount]
    cfg_path = "/etc/temporal/config/dynamicconfig.yaml"
    check = docker(*run, SERVER_IMAGE, "validate-dynamic-config", cfg_path)
    assert check.returncode == 0, check.stderr
    parse = admin_run({}, "/bin/sh", "-n", "/deploy/temporal/setup.sh")
    assert parse.returncode == 0, parse.stderr


def schema_version(stack: TemporalStack, db: str) -> str:
    return stack.psql(db, "SELECT curr_version FROM schema_version")


@docker_test
def test_dh03_both_databases_hold_the_pinned_schema_and_btree_gin(
    temporal_stack: TemporalStack,
) -> None:
    dbs = temporal_stack.psql("postgres", "SELECT datname FROM pg_database").split()
    assert {"temporal", "temporal_visibility"} <= set(dbs)
    assert schema_version(temporal_stack, "temporal") == "1.19"
    assert schema_version(temporal_stack, "temporal_visibility") == "1.14"
    exists = "SELECT to_regclass('executions_visibility') IS NOT NULL"
    assert temporal_stack.psql("temporal_visibility", exists) == "t"
    gin = "SELECT extname FROM pg_extension WHERE extname = 'btree_gin'"
    assert temporal_stack.psql("temporal_visibility", gin) == "btree_gin"


def ask(stack: TemporalStack, fn: Callable[..., Any], *args: Any) -> Any:
    """One async call on a fresh client to the stack's gRPC address."""

    async def run() -> Any:
        return await fn(await Client.connect(stack.grpc_address), *args)

    return asyncio.run(run())


async def _retention(client: Client) -> int:
    req = DescribeNamespaceRequest(namespace="default")
    reply = await client.workflow_service.describe_namespace(req)
    return reply.config.workflow_execution_retention_ttl.seconds


async def _registered(client: Client) -> dict[str, int]:
    req = ListSearchAttributesRequest(namespace="default")
    reply = await client.operator_service.list_search_attributes(req)
    return dict(reply.custom_attributes)


@docker_test
def test_dh04_default_namespace_keeps_ninety_days(temporal_stack: TemporalStack) -> None:
    assert ask(temporal_stack, _retention) == DAY


@docker_test
def test_dh05_all_thirteen_attributes_are_registered_with_their_wire_types(
    temporal_stack: TemporalStack,
) -> None:
    got = ask(temporal_stack, _registered)
    assert {name: got.get(name) for name in EXPECTED} == EXPECTED


def snapshot(stack: TemporalStack) -> tuple[Any, ...]:
    versions = (schema_version(stack, "temporal"), schema_version(stack, "temporal_visibility"))
    return versions, ask(stack, _retention), ask(stack, _registered)


@docker_test
def test_dh06_rerunning_setup_all_and_register_changes_nothing(
    temporal_stack: TemporalStack,
) -> None:
    before = snapshot(temporal_stack)
    values = {
        **temporal_stack.sql_env,
        **temporal_stack.temporal_env,
        "SQL_PASSWORD": temporal_stack.pw,
    }
    done = admin_run(values, "/bin/sh", "/deploy/temporal/setup.sh", "all", net=temporal_stack.net)
    assert done.returncode == 0, done.stderr
    again = temporal_stack.run_register()
    assert again.returncode == 0, again.stderr
    assert again.stdout.strip() == "namespace=default added=0 existing=13"
    assert snapshot(temporal_stack) == before


def sample(project: str) -> TypedSearchAttributes:
    """All thirteen attributes, one value each by type; the project is unique per test."""
    keys = {
        "Keyword": SearchAttributeKey.for_keyword,
        "KeywordList": SearchAttributeKey.for_keyword_list,
        "Text": SearchAttributeKey.for_text,
        "Int": SearchAttributeKey.for_int,
    }
    value = {"Keyword": "kw", "KeywordList": ["decision"], "Text": "Round trip", "Int": 2}
    pairs = []
    for name, attr in SEARCH_ATTRIBUTES.items():
        val = project if name == "KrokerProjectId" else value[attr.type]
        pairs.append(SearchAttributePair(keys[attr.type](name), val))
    return TypedSearchAttributes(pairs)


async def _start(client: Client, wid: str, project: str) -> None:
    attrs = sample(project)
    await client.start_workflow(
        "KrokerRoundTrip", id=wid, task_queue="t111-qa", search_attributes=attrs
    )


async def _visible(client: Client, project: str) -> tuple[list[str], int]:
    query = QUERY.format(project=project)
    ids = [wf.id async for wf in client.list_workflows(query)]
    return ids, (await client.count_workflows(query)).count


def start(stack: TemporalStack, wid: str, project: str) -> None:
    """Starts the workflow; retries while Temporal's search attribute cache catches up."""
    deadline = time.monotonic() + 20
    while True:
        try:
            ask(stack, _start, wid, project)
            return
        except RPCError:
            if time.monotonic() > deadline:
                raise
            time.sleep(1)


def wait_visible(stack: TemporalStack, wid: str, project: str) -> tuple[list[str], int]:
    deadline = time.monotonic() + 30
    while True:
        ids, count = ask(stack, _visible, project)
        if wid in ids or time.monotonic() > deadline:
            return ids, count
        time.sleep(1)


@docker_test
def test_dh07_a_workflow_with_thirteen_attributes_is_listed_counted_and_stored(
    temporal_stack: TemporalStack,
) -> None:
    project, wid = f"proj-{secrets.token_hex(4)}", f"wf-dh07-{secrets.token_hex(4)}"
    start(temporal_stack, wid, project)
    ids, count = wait_visible(temporal_stack, wid, project)
    assert wid in ids and count == 1
    rows = f"SELECT count(*) FROM executions_visibility WHERE workflow_id = '{wid}'"
    assert temporal_stack.psql("temporal_visibility", rows) == "1"


@docker_test
def test_dh08_after_a_server_restart_namespace_attributes_and_visibility_survive(
    temporal_stack: TemporalStack,
) -> None:
    project, wid = f"proj-{secrets.token_hex(4)}", f"wf-dh08-{secrets.token_hex(4)}"
    start(temporal_stack, wid, project)
    wait_visible(temporal_stack, wid, project)
    temporal_stack.restart_server()
    assert ask(temporal_stack, _retention) == DAY
    assert {n: ask(temporal_stack, _registered).get(n) for n in EXPECTED} == EXPECTED
    ids, count = wait_visible(temporal_stack, wid, project)
    assert wid in ids and count == 1


# Round B (qa-chaos): refusals and adversarial cases. C01-C12 are fast, DC01-DC06 need Docker.
# Hand-packed for the line budget, hence:
# fmt: off

from temporalio.api.operatorservice.v1 import AddSearchAttributesRequest  # noqa: E402

TITLE, KEYWORD = "KrokerTitle", IVT.INDEXED_VALUE_TYPE_KEYWORD
CANARY = "KROKER_SECRET_CANARY_42"

def rpc(status: RPCStatusCode) -> RPCError:
    return RPCError(status.name, status, b"")

class Scripted(FakeOperator):
    """An add stores only ``lands`` (a rival's work, or a dropped add); ``on_*`` errors raise."""

    def __init__(self, lands: Any = None, *, on_add: Any = None, on_list: Any = None) -> None:
        super().__init__()
        self.lands, self.on_add, self.on_list = lands, on_add, on_list

    async def list_search_attributes(self, req: Any) -> Any:
        reply = await super().list_search_attributes(req)
        if self.on_list:
            raise self.on_list
        return reply

    async def add_search_attributes(self, req: Any) -> None:
        self.adds.append(dict(req.search_attributes))
        self.custom.update(req.search_attributes if self.lands is None else self.lands)
        if self.on_add:
            raise self.on_add

@pytest.mark.asyncio
async def test_c01_a_type_mismatch_is_named_and_nothing_is_written() -> None:
    mod, op, seen = register(), FakeOperator({TITLE: KEYWORD}), []
    with pytest.raises(mod.SearchAttributeConflictError) as err:  # C09 too: never retried
        connect = flaky_connect(op, [], seen)
        await mod.connect_and_register("temporal:7233", "default", connect_fn=connect)
    assert len(seen) == 1 and op.lists == 1
    assert err.value.conflicts == {TITLE: (IVT.Name(KEYWORD), IVT.Name(EXPECTED[TITLE]))}
    for word in (TITLE, IVT.Name(KEYWORD), IVT.Name(EXPECTED[TITLE])):
        assert word in str(err.value)
    assert op.adds == []

@pytest.mark.asyncio
async def test_c02_a_system_attribute_of_the_same_name_is_a_conflict() -> None:
    class SystemOwns(FakeOperator):
        async def list_search_attributes(self, req: Any) -> Any:
            return ListSearchAttributesResponse(system_attributes={"KrokerProjectId": KEYWORD})

    mod, op = register(), SystemOwns()
    with pytest.raises(mod.SearchAttributeConflictError) as err:
        await mod.register_search_attributes(op, "default")
    assert IVT.Name(KEYWORD) in err.value.conflicts["KrokerProjectId"][0] and op.adds == []

@pytest.mark.asyncio
async def test_c03_losing_the_add_race_to_a_matching_writer_succeeds() -> None:
    mod = register()
    op = Scripted(EXPECTED, on_add=rpc(RPCStatusCode.ALREADY_EXISTS))
    result = await mod.register_search_attributes(op, "default")
    assert result == mod.RegistrationResult("default", (), tuple(SEARCH_ATTRIBUTES))

@pytest.mark.asyncio
@pytest.mark.parametrize("raced", [True, False], ids=["already-exists", "silent"])
@pytest.mark.parametrize("fault", ["wrong-type", "missing"])
async def test_c03_c04_a_bad_state_after_the_add_is_refused(raced: bool, fault: str) -> None:
    mod = register()
    drop = TITLE if fault == "missing" else None
    lands = {k: v for k, v in {**EXPECTED, TITLE: KEYWORD}.items() if k != drop}
    op = Scripted(lands, on_add=rpc(RPCStatusCode.ALREADY_EXISTS) if raced else None)
    wanted = mod.SearchAttributeConflictError if fault == "wrong-type" else RuntimeError
    with pytest.raises(wanted) as err:
        await mod.register_search_attributes(op, "default")
    assert TITLE in str(err.value) and len(op.adds) == 1
    if fault == "missing":
        assert not isinstance(err.value, mod.SearchAttributeConflictError)

NO_SUCH_TYPE = type("Attr", (), {"name": "KrokerX", "type": "Double"})()
MAPPINGS = [{}, {"Wrong": SEARCH_ATTRIBUTES[TITLE]}, {"KrokerX": NO_SUCH_TYPE}]

@pytest.mark.parametrize("bad", MAPPINGS, ids=["empty", "key-mismatch", "unknown-type"])
def test_c05_desired_attributes_refuses(bad: Mapping[str, Any]) -> None:
    mod = register()
    with pytest.raises(ValueError):
        mod.desired_attributes(bad)

BAD = {
    "validate_address": ["", "   ", "localhost", "http://temporal:7233", "user@temporal:7233",
        "temporal:7233/ns", "temporal:0", "temporal:65536", "temporal:abc", "temporal:7233\n",
        "[::1]", "temporal:7233?x=1", "temporal:7233#f", "temp oral:7233", ":7233"],
    "validate_namespace": ["", " ", ".lead", "-lead", "ns/bad", "ns bad", "a" * 256, "ns\x00",
        "ns\n"],
    "validate_timeout": [0, -1, 3601, True, False, 1.5, "0", "3601", "1.5", "abc", "", " 5 ",
        "5\n"],
}

@pytest.mark.parametrize(("validator", "value"), [(k, v) for k, vs in BAD.items() for v in vs])
def test_c06_c07_the_validators_refuse(validator: str, value: Any) -> None:
    check = getattr(register(), validator)
    with pytest.raises(ValueError):
        check(value)

@pytest.mark.parametrize("param", ["ca", "cert", "key"])
@pytest.mark.parametrize("fault", ["missing", "directory", "empty", "unreadable"])
def test_c08_a_bad_pem_file_is_refused(tmp_path: Path, param: str, fault: str) -> None:
    if fault == "unreadable" and os.geteuid() == 0:
        pytest.skip("root reads every file")
    mod = register()
    paths = {name: tmp_path / f"{name}.pem" for name in ("ca", "cert", "key")}
    for path in paths.values():
        path.write_text("PRIVATE-KEY-CANARY-999")
    bad = paths[param]
    if fault in ("missing", "directory"):
        bad.unlink()
        if fault == "directory":
            bad.mkdir()
    elif fault == "empty":
        bad.write_bytes(b"")
    else:
        bad.chmod(0)
    with pytest.raises(ValueError) as err:
        mod.load_tls_config(*(str(p) for p in paths.values()))
    assert param in str(err.value).lower()
    assert "PRIVATE-KEY-CANARY-999" not in str(err.value)

HALF = [{"cert_path": "ok"}, {"key_path": "ok"}]
HALF += [{"server_name": name} for name in ("", "   ", "srv\n", "a\x00b")]

@pytest.mark.parametrize("kwargs", HALF)
def test_c08_half_a_pair_or_a_bad_server_name_is_refused(tmp_path: Path, kwargs: dict) -> None:
    mod, pem = register(), tmp_path / "ok.pem"
    pem.write_text("PEM")
    given = {k: str(pem) if v == "ok" else v for k, v in kwargs.items()}
    with pytest.raises(ValueError):
        mod.load_tls_config(**given)

FATAL = ["NOT_FOUND", "PERMISSION_DENIED", "UNAUTHENTICATED", "INVALID_ARGUMENT"]

@pytest.mark.asyncio
@pytest.mark.parametrize("where", ["connect", "list"])
@pytest.mark.parametrize("error", [*(rpc(RPCStatusCode[n]) for n in FATAL), ValueError("bad")])
async def test_c09_a_fatal_error_is_not_retried(where: str, error: Exception) -> None:
    mod, seen = register(), []
    op = Scripted(on_list=error if where == "list" else None)
    connect = flaky_connect(op, [error] if where == "connect" else [], seen)
    with pytest.raises(type(error)):
        await mod.connect_and_register("temporal:7233", "default", timeout=30, connect_fn=connect)
    assert len(seen) == 1 and op.lists <= 1 and op.adds == []

@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error",
    [
        OSError("refused"),
        TimeoutError(),
        rpc(RPCStatusCode.DEADLINE_EXCEEDED),
        RuntimeError("Failed client connect: connection refused"),
    ],
)
async def test_c09_a_transient_error_is_retried(error: Exception) -> None:
    mod, op, seen = register(), FakeOperator(), []
    connect = flaky_connect(op, [error], seen)
    result = await mod.connect_and_register("temporal:7233", "default", connect_fn=connect)
    assert len(seen) == 2 and result.added == tuple(SEARCH_ATTRIBUTES)

@pytest.mark.asyncio
async def test_c09_a_server_that_stays_down_ends_at_the_timeout_without_spinning() -> None:
    mod, calls = register(), []
    async def down(*args: Any, **kwargs: Any) -> Any:
        calls.append(1)
        assert len(calls) < 200, "retrying with no pause"
        raise rpc(RPCStatusCode.UNAVAILABLE)
    started = time.monotonic()
    with pytest.raises((RPCError, TimeoutError)):
        run = mod.connect_and_register("temporal:7233", "default", timeout=1, connect_fn=down)
        await asyncio.wait_for(run, 10)
    assert calls and time.monotonic() - started < 5

MAIN_FAILS = {  # id: argv, connect errors, what the namespace already holds
    "address": (["--address", "http://temporal:7233"], [], {}),
    "timeout": (["--timeout", "0"], [], {}),
    "namespace": (["--namespace", "ns/bad"], [], {}),
    "half-tls": (["--tls-cert", "KEY"], [], {}),
    "no-ca": (["--tls-ca", "/no/ca.pem", "--tls-cert", "KEY", "--tls-key", "KEY"], [], {}),
    "rpc": ([], [rpc(RPCStatusCode.PERMISSION_DENIED)], {}),
    "conflict": ([], [], {TITLE: KEYWORD}),
}

@pytest.mark.parametrize("case", MAIN_FAILS)
def test_c10_main_returns_one_with_stderr_only(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture, tmp_path: Path, case: str
) -> None:
    argv, errors, registered = MAIN_FAILS[case]
    mod, key = register(), tmp_path / "key.pem"
    key.write_text(CANARY)
    real = mod.connect_and_register
    connect = flaky_connect(FakeOperator(registered), list(errors))
    patched = lambda *a, **k: real(*a, connect_fn=connect, **k)  # noqa: E731
    monkeypatch.setattr(mod, "connect_and_register", patched)
    assert mod.main([str(key) if a == "KEY" else a for a in argv], {}) == 1
    out = capsys.readouterr()
    assert out.out == "" and out.err.strip() and CANARY not in out.err

def test_c10_an_unknown_flag_is_a_usage_error() -> None:
    mod = register()
    with pytest.raises(SystemExit) as err:
        mod.main(["--bogus"], {})
    assert err.value.code == 2

def spy(path: Path, log: Path, mode: int = 0o755) -> str:
    path.write_text(f'#!/bin/sh\necho "{path.name} $*" >> "{log}"\nexit 0\n')
    path.chmod(mode)
    return str(path)

@pytest.fixture
def shell(tmp_path: Path) -> Callable[..., tuple[Any, str]]:
    """Runs setup.sh with spies for nc and both CLIs; returns the process and what they saw."""
    need(SETUP_SCRIPT)
    log, bins, scratch = tmp_path / "calls.log", tmp_path / "bin", tmp_path / "scratch"
    tree = ("schema/temporal/versioned", "schema/visibility/versioned", "bin", "scratch", "hollow")
    for made in tree:
        (tmp_path / made).mkdir(parents=True)
    spy(bins / "nc", log)
    spy(tmp_path / "plain", log, 0o644)
    valid = {
        "PATH": f"{bins}:{os.environ['PATH']}", "TMPDIR": str(scratch),
        "SQL_HOST": "pg.invalid", "SQL_USER": "temporal", "SQL_PASSWORD": CANARY,
        "TEMPORAL_SCHEMA_DIR": str(tmp_path / "schema"), "TEMPORAL_SETUP_TIMEOUT": "3",
        "SQL_TOOL_BIN": spy(bins / "sql-tool", log), "TEMPORAL_ADDRESS": "temporal.invalid:7233",
        "TEMPORAL_CLI_BIN": spy(bins / "temporal-cli", log),
    }

    def run(argv: list[str], over: Mapping[str, str | None]) -> tuple[Any, str]:
        env = {**valid, **over}
        env = {k: v.replace("{tmp}", str(tmp_path)) for k, v in env.items() if v is not None}
        cmd = ["/bin/sh", str(SETUP_SCRIPT), *argv]
        done = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=30)
        assert not list(scratch.iterdir()), "the scratch directory was not removed"
        return done, log.read_text() if log.exists() else ""

    return run

@pytest.mark.parametrize("mode", ["schema", "namespace", "all"])
def test_c11_control_the_valid_base_env_reaches_the_tools(shell: Any, mode: str) -> None:
    done, calls = shell([mode], {})
    assert done.returncode == 0, done.stderr
    assert ("sql-tool " in calls) == (mode != "namespace")
    assert ("temporal-cli " in calls) == (mode != "schema")
    assert CANARY not in done.stdout + done.stderr + calls

def test_c11_ipv6_temporal_address_is_accepted_by_setup_sh(shell: Any) -> None:
    done, calls = shell(["namespace"], {"TEMPORAL_ADDRESS": "[::1]:7233"})
    assert done.returncode == 0, done.stderr
    assert "--address [::1]:7233" in calls

REFUSED_VALUES = {  # mode and variable: every value here is refused (None unsets it)
    "schema SQL_HOST": [None, "", "pg:5432", "pg host", "a/b", "u@pg", "pg?x", "pg\n"],
    "schema SQL_USER": [None, "", "a b"],
    "schema SQL_PASSWORD": [None, "", "   ", "pw\nx"],
    "schema SQL_PORT": ["0", "65536", "54a", "-1"],
    "schema SQL_PLUGIN": ["mysql8", "postgres12_pgx2"],
    "schema TEMPORAL_DB": ["bad;sql", "1db", "a" * 64, "temporal_visibility"],
    "schema TEMPORAL_VISIBILITY_DB": ["bad db"],
    "schema TEMPORAL_SKIP_CREATE_DB": ["yes"],
    "schema TEMPORAL_SETUP_TIMEOUT": ["0", "3601"],
    "schema TEMPORAL_SCHEMA_DIR": ["{tmp}/nowhere", "{tmp}/hollow"],
    "schema SQL_TOOL_BIN": ["{tmp}/plain", "{tmp}/hollow"],
    "namespace TEMPORAL_ADDRESS": [None, "http://temporal:7233", "temporal:0", "temporal",
        "[::1]:junk:7233", "::1:7233", "[]:7233"],
    "namespace TEMPORAL_NAMESPACE": [".bad", "--evil", "ns bad", "a" * 256],
    "namespace TEMPORAL_RETENTION": ["0d", "--evil", "90", "1d\n2d"],
    "namespace TEMPORAL_SETUP_TIMEOUT": ["abc"],
    "namespace TEMPORAL_CLI_BIN": ["{tmp}/plain", "{tmp}/hollow"],
    "all TEMPORAL_RETENTION": ["0d"],
    "all TEMPORAL_ADDRESS": [None],
    "all SQL_PASSWORD": [None],
}
REFUSED = [([], {}), (["bogus"], {}), (["schema", "extra"], {})]
REFUSED += [([k.split()[0]], {k.split()[1]: v}) for k, vs in REFUSED_VALUES.items() for v in vs]

@pytest.mark.parametrize(("argv", "over"), REFUSED, ids=[repr(c) for c in REFUSED])
def test_c11_c12_setup_sh_refuses_untouched_and_mute(shell: Any, argv: list, over: dict) -> None:
    done, calls = shell(argv, over)
    assert done.returncode == 1 and done.stderr.strip(), (done.returncode, done.stderr)
    assert calls == "" and CANARY not in done.stdout + done.stderr

def run_script(address: str, *argv: str) -> tuple[Any, float]:
    env = {"PATH": os.environ.get("PATH", "")}
    cmd = [sys.executable, str(REGISTER_SCRIPT), "--address", address, *argv]
    started = time.monotonic()
    done = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    return done, time.monotonic() - started

def setup_sh(stack: TemporalStack, mode: str, over: Mapping[str, str]) -> Any:
    values = {**stack.sql_env, **stack.temporal_env, "SQL_PASSWORD": stack.pw, **over}
    return admin_run(values, "/bin/sh", "/deploy/temporal/setup.sh", mode, net=stack.net)

async def _attributes(client: Client, namespace: str) -> dict[str, int]:
    req = ListSearchAttributesRequest(namespace=namespace)
    reply = await client.operator_service.list_search_attributes(req)
    return dict(reply.custom_attributes)

DATABASES = "SELECT datname FROM pg_database"

@docker_test
def test_dc01_a_least_privilege_role_sets_up(temporal_stack: TemporalStack) -> None:
    pw, main, vis = secrets.token_hex(12), "t111_lp_main", "t111_lp_vis"
    role = f"CREATE ROLE t111_lp LOGIN PASSWORD '{pw}' NOSUPERUSER NOCREATEDB NOCREATEROLE"
    temporal_stack.psql("postgres", role)
    for db in (main, vis):
        temporal_stack.psql("postgres", f"CREATE DATABASE {db} OWNER t111_lp")
    own = {"SQL_USER": "t111_lp", "SQL_PASSWORD": pw, "TEMPORAL_DB": main}
    own["TEMPORAL_VISIBILITY_DB"] = vis
    for skip in ("0", "1"):
        done = setup_sh(temporal_stack, "schema", {**own, "TEMPORAL_SKIP_CREATE_DB": skip})
        assert done.returncode == 0, done.stderr
        assert pw not in done.stdout + done.stderr
        assert schema_version(temporal_stack, main) == "1.19"
        assert schema_version(temporal_stack, vis) == "1.14"
    over = {**own, "TEMPORAL_DB": "t111_no_such_db", "TEMPORAL_SKIP_CREATE_DB": "1"}
    done = setup_sh(temporal_stack, "schema", over)
    assert done.returncode == 1 and done.stderr.strip()
    assert "t111_no_such_db" not in temporal_stack.psql("postgres", DATABASES)

@docker_test
def test_dc02_a_wrong_password_fails_at_once(temporal_stack: TemporalStack) -> None:
    over = {"SQL_PASSWORD": "BAD_PW_CANARY_8841", "TEMPORAL_DB": "t111_badpw"}
    started = time.monotonic()
    done = setup_sh(temporal_stack, "schema", over)
    assert done.returncode == 1 and done.stderr.strip()
    assert time.monotonic() - started < 30
    assert "BAD_PW_CANARY_8841" not in done.stdout + done.stderr
    assert "t111_badpw" not in temporal_stack.psql("postgres", DATABASES)

@docker_test
def test_dc03_a_missing_namespace_fails_fast(temporal_stack: TemporalStack) -> None:
    argv = ("--namespace", "no-such-ns", "--timeout", "30")
    done, took = run_script(temporal_stack.grpc_address, *argv)
    assert done.returncode == 1 and done.stdout == "" and done.stderr.strip()
    assert took < 5

@docker_test
def test_dc04_a_live_type_mismatch_writes_nothing(temporal_stack: TemporalStack) -> None:
    space = "t111-mismatch"
    done = setup_sh(temporal_stack, "namespace", {"TEMPORAL_NAMESPACE": space})
    assert done.returncode == 0, done.stderr
    async def pre_register(client: Client) -> None:
        req = AddSearchAttributesRequest(namespace=space, search_attributes={TITLE: KEYWORD})
        await client.operator_service.add_search_attributes(req)
    def accepted() -> bool:  # the server's namespace cache may lag the registration
        try:
            ask(temporal_stack, pre_register)
        except RPCError:
            return False
        return True

    poll(accepted, "the namespace to accept the attribute", 30)
    done, _ = run_script(temporal_stack.grpc_address, "--namespace", space)
    assert done.returncode == 1 and done.stdout == "" and TITLE in done.stderr
    assert ask(temporal_stack, _attributes, space) == {TITLE: KEYWORD}

@docker_test
def test_dc05_unreachable_endpoints_end_within_their_timeout() -> None:
    need(SETUP_SCRIPT, REGISTER_SCRIPT)  # before -v, or docker makes a directory of the path
    cmd = ("/bin/sh", "/deploy/temporal/setup.sh")
    sql = {"SQL_HOST": "127.0.0.1", "SQL_PORT": "1", "SQL_USER": "u", "SQL_PASSWORD": CANARY}
    for mode, values in (("schema", sql), ("namespace", {"TEMPORAL_ADDRESS": "127.0.0.1:1"})):
        started = time.monotonic()
        done = admin_run({**values, "TEMPORAL_SETUP_TIMEOUT": "2"}, *cmd, mode)
        assert done.returncode == 1 and done.stderr.strip(), (mode, done.stderr)
        assert time.monotonic() - started < 10, mode
        assert CANARY not in done.stdout + done.stderr
    done, took = run_script("127.0.0.1:1", "--timeout", "1")
    assert done.returncode == 1 and done.stdout == "" and done.stderr.strip()
    assert took < 10

@docker_test
def test_dc06_a_custom_namespace_and_retention(temporal_stack: TemporalStack) -> None:
    space = "kroker-alt"
    over = {"TEMPORAL_NAMESPACE": space, "TEMPORAL_RETENTION": "24h"}
    done = setup_sh(temporal_stack, "namespace", over)
    assert done.returncode == 0, done.stderr
    done, _ = run_script(temporal_stack.grpc_address, "--namespace", space)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == f"namespace={space} added=13 existing=0"
    async def retention(client: Client) -> int:
        req = DescribeNamespaceRequest(namespace=space)
        reply = await client.workflow_service.describe_namespace(req)
        return reply.config.workflow_execution_retention_ttl.seconds
    assert ask(temporal_stack, retention) == 86400
    assert ask(temporal_stack, _attributes, space) == EXPECTED
# fmt: on
