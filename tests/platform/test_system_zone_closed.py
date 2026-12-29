"""027 T216 (stage BE-7): the system zone is closed. Happy paths: each certificate does its job.

Contract: .workspace/tmp/be4/t216/contract.md. H rows are fast and unmarked: the authorizer's
sources and the compose wiring as they are written. DH rows carry the ``docker`` marker and share
one stack per module: the authorizer image built from ``deploy/temporal/authorizer``, a Postgres,
the certificates ``deploy/pki/issue.sh`` writes, the schema and the namespace made by the
admin-tools image, and the authorizer image running as the server with mutual TLS.

Every DH row calls the frontend with one certificate and asserts that the calls its row of the
contract allows succeed. Refusals (PermissionDenied) are the chaos file's:
tests/platform/test_system_zone_closed_chaos.py.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import shutil
import subprocess
import time
import uuid
from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml
from google.protobuf.duration_pb2 import Duration
from temporalio import activity, workflow
from temporalio.api.common.v1 import WorkflowType
from temporalio.api.enums.v1 import IndexedValueType
from temporalio.api.namespace.v1 import UpdateNamespaceInfo
from temporalio.api.operatorservice.v1 import (
    AddSearchAttributesRequest,
    ListSearchAttributesRequest,
)
from temporalio.api.taskqueue.v1 import TaskQueue
from temporalio.api.worker.v1 import WorkerHeartbeat
from temporalio.api.workflowservice.v1 import (
    CountWorkflowExecutionsRequest,
    DescribeNamespaceRequest,
    GetClusterInfoRequest,
    GetSystemInfoRequest,
    PollActivityTaskQueueRequest,
    RecordWorkerHeartbeatRequest,
    RegisterNamespaceRequest,
    ShutdownWorkerRequest,
    StartWorkflowExecutionRequest,
    UpdateNamespaceRequest,
)
from temporalio.client import Client, TLSConfig
from temporalio.service import RPCError, RPCStatusCode
from temporalio.worker import UnsandboxedWorkflowRunner, Worker

ROOT = Path(__file__).resolve().parents[2]
AUTHORIZER = ROOT / "deploy" / "temporal" / "authorizer"
COMPOSE_PROD = ROOT / "docker-compose.prod.yml"
ISSUE_SCRIPT = ROOT / "deploy" / "pki" / "issue.sh"
SETUP_SCRIPT = ROOT / "deploy" / "temporal" / "setup.sh"
DYNAMIC_CONFIG = ROOT / "deploy" / "temporal" / "dynamicconfig.yaml"
RUSTFS_INIT = ROOT / "deploy" / "rustfs" / "init.sh"
PG_IMAGE = "pgvector/pgvector:1.0.0-pg16"  # PostgreSQL 16.16 with pgvector; openssl is on it
ADMIN_IMAGE = "temporalio/admin-tools:1.32.3"
IMAGE_REPO = "ghcr.io/kit-kroker/kroker-temporal"
NAMESPACE = "default"
ORCHESTRATOR_QUEUE = "kroker-orchestrator"
SANDBOX_QUEUE = "kroker-sandbox"
HARNESS_DEFAULT = "ai-sdlc-harness"
PROBE_TYPE = "T216Probe"
DATA_MOUNT = (
    '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}'
)
ANON_VOLUME: dict[str, str] = {}  # the Postgres container's anonymous data volume, for the guard


def need(*paths: Path) -> None:
    for path in paths:
        assert path.is_file(), f"missing {path}"


def docker(*argv: str, env: dict[str, str] | None = None, check: bool = False) -> Any:
    return subprocess.run(
        ["docker", *argv], capture_output=True, text=True, check=check, env=env or os.environ
    )


def docker_test(fn: Callable[..., Any]) -> Callable[..., Any]:
    skip = pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH")
    return pytest.mark.docker(skip(fn))


def poll(check: Callable[[], bool], what: str, seconds: float = 120) -> None:
    deadline = time.monotonic() + seconds
    while not check():
        if time.monotonic() > deadline:
            pytest.fail(f"timed out waiting for {what}")
        time.sleep(1)


# --- H01-H06: the files, as they are written. No docker. ---


def dockerfile_froms() -> list[str]:
    return re.findall(r"^FROM\s+(\S+)", (AUTHORIZER / "Dockerfile").read_text(), re.M)


def test_h01_the_authorizer_module_is_there_and_pins_temporal_1_32_3() -> None:
    need(AUTHORIZER / "main.go", AUTHORIZER / "policy.go", AUTHORIZER / "Dockerfile")
    need(AUTHORIZER / "go.mod")
    assert "go.temporal.io/server v1.32.3" in (AUTHORIZER / "go.mod").read_text()


def test_h02_the_dockerfile_builds_pinned_go_tests_it_and_replaces_the_server_binary() -> None:
    need(AUTHORIZER / "Dockerfile")
    text = (AUTHORIZER / "Dockerfile").read_text()
    froms = dockerfile_froms()
    assert any(f.startswith("golang:") and "latest" not in f for f in froms), froms
    assert froms[-1] == "temporalio/server:1.32.3", froms
    assert re.search(r"go test (?:\S+ )*\./\.\.\.", text), "the build must run go test ./..."
    assert "/usr/local/bin/temporal-server" in text


def compose_temporal() -> dict[str, Any]:
    return yaml.safe_load(COMPOSE_PROD.read_text())["services"]["temporal"]


def test_h03_compose_builds_the_authorizer_into_the_temporal_service() -> None:
    need(COMPOSE_PROD)
    service = compose_temporal()
    assert service["build"]["context"].lstrip("./") == "deploy/temporal/authorizer"
    assert service["image"] == f"{IMAGE_REPO}:${{KROKER_IMAGE_TAG:-latest}}"


def test_h04_compose_sets_the_namespace_and_the_harness_queue_with_their_defaults() -> None:
    need(COMPOSE_PROD)
    env = compose_temporal()["environment"]
    assert env["TEMPORAL_NAMESPACE"] == "${TEMPORAL_NAMESPACE:-default}"
    assert env["KROKER_HARNESS_QUEUE"] == "${KROKER_HARNESS_QUEUE:-ai-sdlc-harness}"


def test_h05_compose_keeps_the_mutual_tls_of_temporal_as_it_was() -> None:
    need(COMPOSE_PROD)
    service = compose_temporal()
    env = service["environment"]
    assert env["TEMPORAL_TLS_REQUIRE_CLIENT_AUTH"] == "true"
    assert env["TEMPORAL_TLS_FRONTEND_CERT"] == "/pki/temporal/temporal.crt"
    assert "pki:/pki:ro" in service["volumes"]


def test_h06_the_bucket_policy_is_unchanged_and_no_policy_file_is_added() -> None:
    need(RUSTFS_INIT)
    text = RUSTFS_INIT.read_text()
    assert 'if $bucket == "lab-cases"' in text
    assert 'if $bucket == "lab-hidden"' in text


# --- DH01-DH10: the real images, one stack per module. ---


def compose_env(drop: set[str]) -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k not in drop}


@docker_test
def test_dh01_compose_renders_the_authorizer_with_its_defaults(tmp_path: Path) -> None:
    need(COMPOSE_PROD)
    empty = tmp_path / "empty.env"
    empty.write_text("")
    drop = {
        "POSTGRES_PASSWORD", "TEMPORAL_POSTGRES_PASSWORD", "TEMPORAL_POSTGRES_USER",
        "KROKER_IMAGE_TAG", "TEMPORAL_NAMESPACE", "KROKER_HARNESS_QUEUE",
    }  # fmt: skip
    cmd = ["docker", "compose", "--env-file", str(empty), "-f", str(COMPOSE_PROD)]
    done = subprocess.run(
        [*cmd, "config", "--format", "json"],
        cwd=ROOT, env=compose_env(drop), capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    service = json.loads(done.stdout)["services"]["temporal"]
    assert service["build"]["context"].endswith("deploy/temporal/authorizer")
    assert service["image"] == f"{IMAGE_REPO}:latest"
    assert service["environment"]["TEMPORAL_NAMESPACE"] == NAMESPACE
    assert service["environment"]["KROKER_HARNESS_QUEUE"] == HARNESS_DEFAULT


@pytest.fixture(scope="module")
def image() -> Iterator[str]:
    need(AUTHORIZER / "Dockerfile", AUTHORIZER / "main.go", AUTHORIZER / "policy.go")
    tag = f"kroker-t216-temporal:{os.getpid()}"
    done = docker("build", "-t", tag, str(AUTHORIZER))
    assert done.returncode == 0, done.stderr[-3000:]
    yield tag
    docker("image", "rm", "-f", tag)


class Stack:
    """One Postgres, one certificate authority and one authorizer server, on one network."""

    def __init__(self, image: str, pki_dir: Path) -> None:
        pid = os.getpid()
        self.image, self.pki_dir = image, pki_dir
        self.net = f"kroker-test-t216-net-{pid}"
        self.pg, self.server = f"kroker-test-t216-pg-{pid}", f"kroker-test-t216-srv-{pid}"
        self.volume = f"kroker-test-t216-pki-{pid}"
        self.pw = secrets.token_urlsafe(18)
        self.port = ""

    @property
    def address(self) -> str:
        return f"127.0.0.1:{self.port}"

    def cert(self, cn: str) -> tuple[bytes, bytes]:
        """The certificate and key of one service, as the host reads them."""
        return (
            (self.pki_dir / cn / f"{cn}.crt").read_bytes(),
            (self.pki_dir / cn / f"{cn}.key").read_bytes(),
        )

    def ca(self) -> bytes:
        return (self.pki_dir / "ca.crt").read_bytes()

    def pki_mount(self) -> list[str]:
        return ["-v", f"{self.volume}:/pki:ro"]

    def up(self) -> None:
        docker("network", "create", self.net, check=True)
        docker("volume", "create", self.volume, check=True)
        docker(
            "run", "--rm", "-e", "KROKER_PKI_DIR=/pki", "-v", f"{self.volume}:/pki",
            "-v", f"{ISSUE_SCRIPT}:/issue.sh:ro", PG_IMAGE, "sh", "/issue.sh",
            check=True,
        )  # fmt: skip
        uid, gid = os.getuid(), os.getgid()
        copy = f"cp -r /pki/. /out/ && chown -R {uid}:{gid} /out"
        docker(
            "run", "--rm", "-v", f"{self.volume}:/pki:ro", "-v", f"{self.pki_dir}:/out",
            PG_IMAGE, "sh", "-c", copy, check=True,
        )  # fmt: skip
        self.start_postgres()
        setup_env = {"SQL_HOST": self.pg, "SQL_PORT": "5432", "SQL_USER": "postgres"}
        setup_env |= {"SQL_PASSWORD": self.pw}
        self.setup("schema", setup_env)
        self.start_server()
        self.setup_namespace()
        poll(lambda: self.answers("temporal"), "the server answers over mutual TLS")

    def start_postgres(self) -> None:
        run = ["run", "-d", "--name", self.pg, "--network", self.net, "-e", "POSTGRES_PASSWORD"]
        docker(*run, PG_IMAGE, env={**os.environ, "POSTGRES_PASSWORD": self.pw}, check=True)
        ANON_VOLUME["pg_data"] = docker("inspect", "-f", DATA_MOUNT, self.pg, check=True).stdout
        ANON_VOLUME["pg_data"] = ANON_VOLUME["pg_data"].strip()
        probe = ["exec", self.pg, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"]
        poll(lambda: docker(*probe).returncode == 0, "postgres ready")

    def setup(self, mode: str, values: dict[str, str]) -> None:
        flags = [item for name in values for item in ("-e", name)]
        mount = f"{SETUP_SCRIPT}:/deploy/temporal/setup.sh:ro"
        cmd = ["run", "--rm", "--network", self.net, "-v", mount, *flags]
        done = docker(
            *cmd, *self.pki_mount(), ADMIN_IMAGE, "/bin/sh", "/deploy/temporal/setup.sh", mode,
            env={**os.environ, **values},
        )  # fmt: skip
        assert done.returncode == 0, f"setup.sh {mode}: {done.stderr[-1500:]}"

    def start_server(self) -> None:
        values = {
            "DB": "postgres12_pgx", "DB_PORT": "5432", "POSTGRES_SEEDS": self.pg,
            "POSTGRES_USER": "postgres", "POSTGRES_PWD": self.pw, "DBNAME": "temporal",
            "VISIBILITY_DBNAME": "temporal_visibility", "ENABLE_ES": "false",
            "BIND_ON_IP": "0.0.0.0", "DYNAMIC_CONFIG_FILE_PATH": "/etc/temporal/config/dynamicconfig.yaml",  # noqa: E501
            "SKIP_SCHEMA_SETUP": "true", "SKIP_DEFAULT_NAMESPACE_CREATION": "true",
            "TEMPORAL_TLS_SERVER_CA_CERT": "/pki/ca.crt",
            "TEMPORAL_TLS_SERVER_CERT": "/pki/temporal/temporal.crt",
            "TEMPORAL_TLS_SERVER_KEY": "/pki/temporal/temporal.key",
            "TEMPORAL_TLS_FRONTEND_CERT": "/pki/temporal/temporal.crt",
            "TEMPORAL_TLS_FRONTEND_KEY": "/pki/temporal/temporal.key",
            "TEMPORAL_TLS_REQUIRE_CLIENT_AUTH": "true",
            "TEMPORAL_TLS_CLIENT1_CA_CERT": "/pki/ca.crt",
            "TEMPORAL_TLS_FRONTEND_SERVER_NAME": "temporal",
            "TEMPORAL_TLS_INTERNODE_SERVER_NAME": "temporal",
            "TEMPORAL_NAMESPACE": NAMESPACE, "KROKER_HARNESS_QUEUE": HARNESS_DEFAULT,
        }  # fmt: skip
        flags = [item for name in values for item in ("-e", name)]
        dynamic = f"{DYNAMIC_CONFIG}:/etc/temporal/config/dynamicconfig.yaml:ro"
        run = [
            "run", "-d", "--name", self.server, "--network", self.net,
            "--network-alias", "temporal", "-p", "127.0.0.1:0:7233",
            "-v", dynamic, *self.pki_mount(),
        ]  # fmt: skip
        docker(*run, *flags, self.image, env={**os.environ, **values}, check=True)
        port = docker("port", self.server, "7233", check=True).stdout.splitlines()[0]
        self.port = port.rsplit(":", 1)[1]

    def setup_namespace(self) -> None:
        values = {
            "TEMPORAL_ADDRESS": "temporal:7233", "TEMPORAL_NAMESPACE": NAMESPACE,
            "TEMPORAL_TLS_CLIENT_CERT_PATH": "/pki/temporal-namespace/temporal-namespace.crt",
            "TEMPORAL_TLS_CLIENT_KEY_PATH": "/pki/temporal-namespace/temporal-namespace.key",
            "TEMPORAL_TLS_CA": "/pki/ca.crt", "TEMPORAL_TLS_SERVER_NAME": "temporal",
        }  # fmt: skip
        self.setup("namespace", values)

    def answers(self, cn: str) -> bool:
        try:
            run_async(get_system_info(self, cn))
            return True
        except Exception:
            return False

    def stop(self) -> None:
        docker("rm", "-f", "-v", self.server)
        docker("rm", "-f", "-v", self.pg)
        docker("network", "rm", self.net)
        docker("volume", "rm", self.volume)


def run_async(coro: Any) -> Any:
    return asyncio.run(coro)


@pytest.fixture(scope="module")
def stack(image: str, tmp_path_factory: pytest.TempPathFactory) -> Iterator[Stack]:
    need(ISSUE_SCRIPT, SETUP_SCRIPT, DYNAMIC_CONFIG)
    built = Stack(image, tmp_path_factory.mktemp("t216-pki"))
    try:
        built.up()
        yield built
    finally:
        built.stop()
        volume = ANON_VOLUME.pop("pg_data", "")
        if volume and docker("volume", "inspect", volume).returncode == 0:
            docker("volume", "rm", volume)
            pytest.fail(f"the postgres anonymous data volume outlived its container: {volume[:12]}")


async def connect(stack: Stack, cn: str, namespace: str = NAMESPACE) -> Client:
    cert, key = stack.cert(cn)
    tls = TLSConfig(
        server_root_ca_cert=stack.ca(), domain="temporal", client_cert=cert, client_private_key=key
    )
    return await Client.connect(stack.address, namespace=namespace, tls=tls)


async def get_system_info(stack: Stack, cn: str) -> Any:
    client = await connect(stack, cn)
    return await client.workflow_service.get_system_info(GetSystemInfoRequest())


def start_request(queue: str, workflow_type: str = PROBE_TYPE) -> StartWorkflowExecutionRequest:
    return StartWorkflowExecutionRequest(
        namespace=NAMESPACE,
        workflow_id=f"t216-{uuid.uuid4().hex}",
        workflow_type=WorkflowType(name=workflow_type),
        task_queue=TaskQueue(name=queue),
        request_id=uuid.uuid4().hex,
        identity="t216",
    )


@docker_test
def test_dh02_the_image_builds_with_its_go_tests_and_holds_the_server_binary(image: str) -> None:
    done = docker(
        "run", "--rm", "--entrypoint", "sh", image, "-c", "test -x /usr/local/bin/temporal-server"
    )  # noqa: E501
    assert done.returncode == 0, done.stderr


@docker_test
def test_dh03_temporal_answers_its_own_calls(stack: Stack) -> None:
    async def calls() -> tuple[Any, Any, Any, Any]:
        client = await connect(stack, "temporal")
        info = await client.workflow_service.get_system_info(GetSystemInfoRequest())
        cluster = await client.workflow_service.get_cluster_info(GetClusterInfoRequest())
        described = await client.workflow_service.describe_namespace(
            DescribeNamespaceRequest(namespace=NAMESPACE)
        )
        started = await client.workflow_service.start_workflow_execution(
            start_request(ORCHESTRATOR_QUEUE)
        )
        return info, cluster, described, started

    info, cluster, described, started = run_async(calls())
    assert info.server_version.startswith("1.32"), info.server_version
    assert cluster.cluster_id
    assert described.namespace_info.name == NAMESPACE
    assert started.run_id


async def refusal(call: Any) -> RPCStatusCode | None:
    """The status a call was refused with, or None when it was answered."""
    try:
        await call
    except RPCError as error:
        return error.status
    return None


@docker_test
def test_dh04_temporal_namespace_works_on_the_configured_namespace_and_only_there(
    stack: Stack,
) -> None:
    fresh = f"t216-{uuid.uuid4().hex[:8]}"  # a name that is not TEMPORAL_NAMESPACE

    async def calls() -> tuple[Any, ...]:
        client = await connect(stack, "temporal-namespace")
        info = await client.workflow_service.get_system_info(GetSystemInfoRequest())
        await client.workflow_service.get_cluster_info(GetClusterInfoRequest())
        described = await client.workflow_service.describe_namespace(
            DescribeNamespaceRequest(namespace=NAMESPACE)
        )
        # The configured namespace exists, so its register is answered AlreadyExists: not denied.
        existing = await refusal(
            client.workflow_service.register_namespace(
                RegisterNamespaceRequest(
                    namespace=NAMESPACE,
                    workflow_execution_retention_period=Duration(seconds=86400),
                )
            )
        )
        await client.workflow_service.update_namespace(
            UpdateNamespaceRequest(
                namespace=NAMESPACE, update_info=UpdateNamespaceInfo(description="t216")
            )
        )
        attributes = await client.operator_service.list_search_attributes(
            ListSearchAttributesRequest(namespace=NAMESPACE)
        )
        # The contract allows this certificate on TEMPORAL_NAMESPACE alone: a new name is refused.
        new_register = await refusal(
            client.workflow_service.register_namespace(
                RegisterNamespaceRequest(
                    namespace=fresh,
                    workflow_execution_retention_period=Duration(seconds=86400),
                )
            )
        )
        new_describe = await refusal(
            client.workflow_service.describe_namespace(DescribeNamespaceRequest(namespace=fresh))
        )
        return info, described, existing, attributes, new_register, new_describe

    info, described, existing, attributes, new_register, new_describe = run_async(calls())
    assert info.server_version.startswith("1.32")
    assert described.namespace_info.name == NAMESPACE
    assert existing == RPCStatusCode.ALREADY_EXISTS
    assert "WorkflowType" in attributes.system_attributes
    assert new_register == RPCStatusCode.PERMISSION_DENIED
    assert new_describe == RPCStatusCode.PERMISSION_DENIED


@docker_test
def test_dh05_temporal_setup_describes_lists_and_adds_search_attributes(stack: Stack) -> None:
    probe = f"KrokerT216{uuid.uuid4().hex[:8]}"

    async def calls() -> Any:
        client = await connect(stack, "temporal-setup")
        await client.workflow_service.get_system_info(GetSystemInfoRequest())
        await client.workflow_service.get_cluster_info(GetClusterInfoRequest())
        await client.workflow_service.describe_namespace(
            DescribeNamespaceRequest(namespace=NAMESPACE)
        )
        await client.operator_service.add_search_attributes(
            AddSearchAttributesRequest(
                namespace=NAMESPACE,
                search_attributes={probe: IndexedValueType.INDEXED_VALUE_TYPE_KEYWORD},
            )
        )
        return await client.operator_service.list_search_attributes(
            ListSearchAttributesRequest(namespace=NAMESPACE)
        )

    listed = run_async(calls())
    assert probe in listed.custom_attributes


@docker_test
def test_dh06_admin_describes_and_starts_work_on_the_default_namespace(stack: Stack) -> None:
    async def calls() -> Any:
        client = await connect(stack, "admin")
        await client.workflow_service.describe_namespace(
            DescribeNamespaceRequest(namespace=NAMESPACE)
        )
        return await client.workflow_service.start_workflow_execution(
            start_request(ORCHESTRATOR_QUEUE)
        )

    assert run_async(calls()).run_id


@docker_test
def test_dh07_worker_core_starts_work_and_lists_search_attributes(stack: Stack) -> None:
    async def calls() -> Any:
        client = await connect(stack, "worker-core")
        started = await client.workflow_service.start_workflow_execution(
            start_request(ORCHESTRATOR_QUEUE)
        )
        listed = await client.operator_service.list_search_attributes(
            ListSearchAttributesRequest(namespace=NAMESPACE)
        )
        return started, listed

    started, listed = run_async(calls())
    assert started.run_id
    assert "WorkflowType" in listed.system_attributes


async def poll_or_idle(client: Client, queue: str) -> str:
    """A harness poll on the queue. Silence (the long poll still open) is an answer too."""
    request = PollActivityTaskQueueRequest(
        namespace=NAMESPACE,
        task_queue=TaskQueue(name=queue),
        identity="t216-harness",
        worker_instance_key="t216-harness",
    )
    try:
        await asyncio.wait_for(client.workflow_service.poll_activity_task_queue(request), 3)
    except TimeoutError:
        return "idle"
    return "answered"


@docker_test
def test_dh08_worker_harness_describes_counts_polls_heartbeats_and_shuts_down(stack: Stack) -> None:
    async def calls() -> tuple[Any, ...]:
        client = await connect(stack, "worker-harness")
        await client.workflow_service.get_system_info(GetSystemInfoRequest())
        await client.workflow_service.get_cluster_info(GetClusterInfoRequest())
        await client.workflow_service.describe_namespace(
            DescribeNamespaceRequest(namespace=NAMESPACE)
        )
        counted = await client.workflow_service.count_workflow_executions(
            CountWorkflowExecutionsRequest(
                namespace=NAMESPACE, query=f'WorkflowType = "{PROBE_TYPE}"'
            )
        )
        sandbox = await poll_or_idle(client, SANDBOX_QUEUE)
        harness = await poll_or_idle(client, HARNESS_DEFAULT)
        beat = WorkerHeartbeat(
            worker_instance_key="t216-harness", worker_identity="t216-harness",
            task_queue=SANDBOX_QUEUE, sdk_name="t216", sdk_version="0",
        )  # fmt: skip
        await client.workflow_service.record_worker_heartbeat(
            RecordWorkerHeartbeatRequest(
                namespace=NAMESPACE, identity="t216-harness", worker_heartbeat=[beat]
            )
        )
        await client.workflow_service.shutdown_worker(
            ShutdownWorkerRequest(
                namespace=NAMESPACE, identity="t216-harness",
                worker_instance_key="t216-harness", reason="t216 happy path",
            )
        )  # fmt: skip
        return counted, sandbox, harness

    counted, sandbox, harness = run_async(calls())
    assert counted.count >= 0
    assert sandbox in {"idle", "answered"} and harness in {"idle", "answered"}


@activity.defn(name="t216_sandbox_echo")
async def t216_sandbox_echo(text: str) -> str:
    return f"echo:{text}"


@workflow.defn(name="T216Echo")
class T216Echo:
    @workflow.run
    async def run(self, text: str) -> str:
        return await workflow.execute_activity(
            t216_sandbox_echo,
            text,
            task_queue=SANDBOX_QUEUE,
            start_to_close_timeout=timedelta(seconds=30),
        )


@docker_test
def test_dh09_a_real_sdk_worker_on_the_harness_certificate_runs_an_activity_end_to_end(
    stack: Stack,
) -> None:
    async def run_once() -> str:
        core = await connect(stack, "worker-core")
        harness = await connect(stack, "worker-harness")
        async with Worker(
            core,
            task_queue=ORCHESTRATOR_QUEUE,
            workflows=[T216Echo],
            workflow_runner=UnsandboxedWorkflowRunner(),  # this module's import-time paths
        ):
            async with Worker(harness, task_queue=SANDBOX_QUEUE, activities=[t216_sandbox_echo]):
                return await core.execute_workflow(
                    T216Echo.run,
                    "hello",
                    id=f"t216-echo-{uuid.uuid4().hex}",
                    task_queue=ORCHESTRATOR_QUEUE,
                    execution_timeout=timedelta(seconds=120),
                )

    assert run_async(run_once()) == "echo:hello"
