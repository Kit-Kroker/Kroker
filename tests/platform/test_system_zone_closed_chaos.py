"""027 T216 (stage BE-4): the system zone is closed (FR-PLT-012, FR-PLT-034; AS-PLT-07, AS-PLT-09).

The contract is .workspace/tmp/be4/t216/contract.md. These are the adversarial rows: a principal is
its client certificate's common name and nothing else; an unknown name or no certificate gets
nothing; the harness reaches only its own queues and task tokens, in its own namespace; a system
queue named as the harness queue stops the server; a refusal is logged.

The rows that the TLS layer alone enforces (no certificate, a certificate from another
authority) are guards: they pass on the stock server too.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import shutil
import socket
import subprocess
import time
import uuid
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml
from temporalio.api.common.v1 import WorkflowExecution, WorkflowType
from temporalio.api.enums.v1 import IndexedValueType
from temporalio.api.operatorservice.v1 import (
    AddSearchAttributesRequest,
    ListSearchAttributesRequest,
)
from temporalio.api.query.v1 import WorkflowQuery
from temporalio.api.taskqueue.v1 import TaskQueue
from temporalio.api.workflowservice.v1 import (
    CountWorkflowExecutionsRequest,
    CreateScheduleRequest,
    DescribeNamespaceRequest,
    GetSystemInfoRequest,
    PollActivityTaskQueueRequest,
    PollWorkflowTaskQueueRequest,
    QueryWorkflowRequest,
    RecordActivityTaskHeartbeatByIdRequest,
    RecordWorkerHeartbeatRequest,
    RespondActivityTaskCompletedByIdRequest,
    RespondActivityTaskCompletedRequest,
    RespondWorkflowTaskCompletedRequest,
    ShutdownWorkerRequest,
    SignalWorkflowExecutionRequest,
    StartBatchOperationRequest,
    StartWorkflowExecutionRequest,
    TerminateWorkflowExecutionRequest,
)
from temporalio.service import (
    ConnectConfig,
    OperatorService,
    RPCError,
    RPCStatusCode,
    ServiceClient,
    TLSConfig,
    WorkflowService,
)

ROOT = Path(__file__).resolve().parents[2]
COMPOSE_PROD = ROOT / "docker-compose.prod.yml"
AUTHORIZER = ROOT / "deploy" / "temporal" / "authorizer"
ISSUE_SH = ROOT / "deploy" / "pki" / "issue.sh"
SETUP_SCRIPT = ROOT / "deploy" / "temporal" / "setup.sh"
DYNAMIC_CONFIG = ROOT / "deploy" / "temporal" / "dynamicconfig.yaml"
PG_IMAGE = "pgvector/pgvector:1.0.0-pg16"  # the pin of test_temporal_setup.py (027 T113)
SERVER_IMAGE = "temporalio/server:1.32.3"
ADMIN_IMAGE = "temporalio/admin-tools:1.32.3"
NAMESPACE = "default"
HARNESS_QUEUE = "ai-sdlc-harness"
SYSTEM_QUEUES = (
    "kroker-orchestrator",
    "kroker-light",
    "kroker-llm",
    "kroker-memory",
    "kroker-eval",
    "kroker-hidden",
    "ai-sdlc",
)
ID = "t216"  # the identity every call names
PAIR_FILES = {  # a label -> its certificate and key under the output directory
    "admin": "admin/admin",
    "temporal-namespace": "temporal-namespace/temporal-namespace",
    "temporal-setup": "temporal-setup/temporal-setup",
    "worker-core": "worker-core/worker-core",
    "worker-harness": "worker-harness/worker-harness",
    "worker-eval": "extra/worker-eval",
    "intruder": "extra/intruder",
    "case-harness": "extra/case-harness",  # CN "Worker-Harness": the name in another case
    "suffix-harness": "extra/suffix-harness",  # CN "worker-harness-evil"
    "rogue-harness": "rogue/worker-harness",  # CN "worker-harness", signed by another authority
}
# Signs the extra pairs with the test authority, and a second authority for the rogue pair.
EXTRA_SCRIPT = """
set -eu
ext() {
  openssl ecparam -name prime256v1 -genkey -noout -out "$1/$3.key"
  openssl req -new -key "$1/$3.key" -subj "/CN=$4" -out "$1/$3.csr"
  printf 'basicConstraints=CA:FALSE\\nkeyUsage=critical,digitalSignature\\n' >"$1/$3.ext"
  printf 'extendedKeyUsage=clientAuth\\n' >>"$1/$3.ext"
  openssl x509 -req -in "$1/$3.csr" -CA "$2/ca.crt" -CAkey "$2/ca.key" -CAcreateserial \
    -days 30 -sha256 -extfile "$1/$3.ext" -out "$1/$3.crt" 2>/dev/null
  rm -f "$1/$3.csr" "$1/$3.ext"
}
mkdir -p /pki/extra /rogue /out/rogue
ext /pki/extra /pki worker-eval worker-eval
ext /pki/extra /pki intruder intruder
ext /pki/extra /pki case-harness Worker-Harness
ext /pki/extra /pki suffix-harness worker-harness-evil
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
  -keyout /rogue/ca.key -out /rogue/ca.crt -days 30 -subj /CN=rogue-ca 2>/dev/null
ext /rogue /rogue worker-harness worker-harness
cp /pki/ca.crt /out/
cp -r /pki/extra /pki/admin /pki/temporal-namespace /out/
cp -r /pki/temporal-setup /pki/worker-core /pki/worker-harness /out/
cp /rogue/worker-harness.crt /rogue/worker-harness.key /out/rogue/
chown -R UID:GID /out
chmod -R a+rX /out
"""
SERVER_TLS = {
    "TEMPORAL_TLS_REQUIRE_CLIENT_AUTH": "true",
    "TEMPORAL_TLS_SERVER_CA_CERT": "/pki/ca.crt",
    "TEMPORAL_TLS_SERVER_CERT": "/pki/temporal/temporal.crt",
    "TEMPORAL_TLS_SERVER_KEY": "/pki/temporal/temporal.key",
    "TEMPORAL_TLS_FRONTEND_CERT": "/pki/temporal/temporal.crt",
    "TEMPORAL_TLS_FRONTEND_KEY": "/pki/temporal/temporal.key",
    "TEMPORAL_TLS_CLIENT1_CA_CERT": "/pki/ca.crt",
    "TEMPORAL_TLS_FRONTEND_SERVER_NAME": "temporal",
    "TEMPORAL_TLS_INTERNODE_SERVER_NAME": "temporal",
}


# --- helpers -----------------------------------------------------------------------------------


def docker(*argv: str, env: Mapping[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    run_env = {**os.environ, **(env or {})}
    return subprocess.run(
        ["docker", *argv], capture_output=True, text=True, check=False, env=run_env
    )


def must(done: subprocess.CompletedProcess[str]) -> None:
    assert done.returncode == 0, f"docker exited {done.returncode}: {done.stderr[-2000:]}"


def need(*paths: Path) -> None:
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        pytest.fail(f"missing: {missing}")


def poll(check: Callable[[], bool], what: str, seconds: float = 90) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(1)
    pytest.fail(f"timed out waiting for {what}")


def port_open(port: str) -> bool:
    try:
        socket.create_connection(("127.0.0.1", int(port)), timeout=1).close()
    except OSError:
        return False
    return True


def docker_test(fn: Callable[..., Any]) -> Callable[..., Any]:
    skip = pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH")
    return pytest.mark.docker(skip(fn))


def zone_image() -> tuple[str, bool]:
    """The authorizer's image when its source is in the tree, else the stock server's."""
    if not AUTHORIZER.is_dir():
        return SERVER_IMAGE, False
    tag = f"kroker-temporal-t216-{os.getpid()}"
    done = docker("build", "-q", "-t", tag, str(AUTHORIZER))
    must(done)
    return tag, True


@dataclass
class Zone:
    """One Postgres, one Temporal server and the namespace, on one network, with a test PKI."""

    image: str
    authorized: bool
    net: str
    pki: str
    pg: str
    server: str
    pw: str
    out: Path
    port: str = ""

    @property
    def ca(self) -> bytes:
        return (self.out / "ca.crt").read_bytes()

    def pair(self, label: str) -> tuple[bytes, bytes]:
        base = self.out / PAIR_FILES[label]
        return base.with_suffix(".crt").read_bytes(), base.with_suffix(".key").read_bytes()


def make_pki(z: Zone) -> None:
    issue = ["-v", f"{ISSUE_SH}:/deploy/pki/issue.sh:ro", "-v", f"{z.pki}:/pki"]
    run = ["run", "--rm", *issue, "-e", "KROKER_PKI_DIR=/pki", "--entrypoint", "sh"]
    must(docker(*run, PG_IMAGE, "/deploy/pki/issue.sh"))
    script = EXTRA_SCRIPT.replace("UID:GID", f"{os.getuid()}:{os.getgid()}")
    extra = ["-v", f"{z.pki}:/pki", "-v", f"{z.out}:/out", "--entrypoint", "sh"]
    must(docker("run", "--rm", *extra, PG_IMAGE, "-c", script))


def start_postgres(z: Zone) -> None:
    run = ["run", "-d", "--name", z.pg, "--network", z.net, "-e", "POSTGRES_PASSWORD"]
    must(docker(*run, PG_IMAGE, env={"POSTGRES_PASSWORD": z.pw}))
    probe = ["exec", z.pg, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"]
    poll(lambda: docker(*probe).returncode == 0, "postgres ready")


def admin(
    z: Zone, values: Mapping[str, str], *argv: str, pki: bool = False
) -> subprocess.CompletedProcess[str]:
    """A throwaway admin-tools container. Values go by name (``-e NAME``), never in argv."""
    mounts = ["-v", f"{SETUP_SCRIPT}:/deploy/temporal/setup.sh:ro"]
    if pki:
        mounts += ["-v", f"{z.pki}:/pki:ro"]
    flags = [item for name in values for item in ("-e", name)]
    cmd = ["run", "--rm", "--network", z.net, *mounts, *flags, ADMIN_IMAGE, *argv]
    return docker(*cmd, env=values)


def start_server(z: Zone, name: str, *, queue: str = HARNESS_QUEUE, publish: bool = False) -> None:
    values = {
        "DB": "postgres12_pgx",
        "DB_PORT": "5432",
        "POSTGRES_SEEDS": z.pg,
        "POSTGRES_USER": "postgres",
        "POSTGRES_PWD": z.pw,
        "DBNAME": "temporal",
        "VISIBILITY_DBNAME": "temporal_visibility",
        "ENABLE_ES": "false",
        "BIND_ON_IP": "0.0.0.0",
        "DYNAMIC_CONFIG_FILE_PATH": "/etc/temporal/config/dynamicconfig.yaml",
        "TEMPORAL_NAMESPACE": NAMESPACE,
        "KROKER_HARNESS_QUEUE": queue,
        **SERVER_TLS,
    }
    flags = [item for key in values for item in ("-e", key)]
    mounts = [
        "-v",
        f"{DYNAMIC_CONFIG}:/etc/temporal/config/dynamicconfig.yaml:ro",
        "-v",
        f"{z.pki}:/pki:ro",
    ]
    ports = ["-p", "127.0.0.1:0:7233"] if publish else []
    run = ["run", "-d", "--name", name, "--network", z.net, *ports, *mounts, *flags, z.image]
    must(docker(*run, env=values))


def published_port(container: str) -> str:
    return docker("port", container, "7233").stdout.splitlines()[0].rsplit(":", 1)[1]


def state(container: str) -> tuple[bool, int]:
    done = docker("inspect", "-f", "{{.State.Running}} {{.State.ExitCode}}", container)
    running, code = done.stdout.split()
    return running == "true", int(code)


@pytest.fixture(scope="module")
def zone(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Zone]:
    need(ISSUE_SH, SETUP_SCRIPT, DYNAMIC_CONFIG)
    pid = os.getpid()
    image, authorized = zone_image()
    z = Zone(
        image=image,
        authorized=authorized,
        net=f"kroker-test-t216-net-{pid}",
        pki=f"kroker-test-t216-pki-{pid}",
        pg=f"kroker-test-t216-pg-{pid}",
        server=f"kroker-test-t216-srv-{pid}",
        pw=secrets.token_urlsafe(18),
        out=tmp_path_factory.mktemp("t216-pki"),
    )
    must(docker("network", "create", z.net))
    try:
        make_pki(z)
        start_postgres(z)
        schema = {
            "SQL_HOST": z.pg,
            "SQL_PORT": "5432",
            "SQL_USER": "postgres",
            "SQL_PASSWORD": z.pw,
        }
        must(admin(z, schema, "/bin/sh", "/deploy/temporal/setup.sh", "schema"))
        start_server(z, z.server, publish=True)
        z.port = published_port(z.server)
        poll(lambda: port_open(z.port), "the temporal frontend")
        namespace = {
            "TEMPORAL_ADDRESS": f"{z.server}:7233",
            "TEMPORAL_NAMESPACE": NAMESPACE,
            "TEMPORAL_RETENTION": "90d",
            "TEMPORAL_TLS_CLIENT_CERT_PATH": "/pki/temporal-namespace/temporal-namespace.crt",
            "TEMPORAL_TLS_CLIENT_KEY_PATH": "/pki/temporal-namespace/temporal-namespace.key",
            "TEMPORAL_TLS_CA": "/pki/ca.crt",
            "TEMPORAL_TLS_SERVER_NAME": "temporal",
        }
        must(admin(z, namespace, "/bin/sh", "/deploy/temporal/setup.sh", "namespace", pki=True))
        yield z
    finally:
        docker("rm", "-f", "-v", z.server)
        docker("rm", "-f", "-v", z.pg)
        docker("network", "rm", z.net)
        docker("volume", "rm", z.pki)


# --- the calls ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Outcome:
    status: RPCStatusCode | str  # "ok", an RPCError's status, or "transport"
    detail: str = ""

    @property
    def denied(self) -> bool:
        return self.status == RPCStatusCode.PERMISSION_DENIED


Request = tuple[str, str, Any]  # (service, method, request)
BUILDERS: dict[str, Callable[[str, str], Request]] = {
    "get_system_info": lambda ns, q: ("workflow", "get_system_info", GetSystemInfoRequest()),
    "describe_namespace": lambda ns, q: (
        "workflow",
        "describe_namespace",
        DescribeNamespaceRequest(namespace=ns),
    ),
    "count": lambda ns, q: (
        "workflow",
        "count_workflow_executions",
        CountWorkflowExecutionsRequest(namespace=ns, query=""),
    ),
    "poll_activity": lambda ns, q: (
        "workflow",
        "poll_activity_task_queue",
        PollActivityTaskQueueRequest(namespace=ns, task_queue=TaskQueue(name=q), identity=ID),
    ),
    "poll_workflow": lambda ns, q: (
        "workflow",
        "poll_workflow_task_queue",
        PollWorkflowTaskQueueRequest(namespace=ns, task_queue=TaskQueue(name=q), identity=ID),
    ),
    "start": lambda ns, q: (
        "workflow",
        "start_workflow_execution",
        StartWorkflowExecutionRequest(
            namespace=ns,
            workflow_id=str(uuid.uuid4()),
            workflow_type=WorkflowType(name="T216"),
            task_queue=TaskQueue(name=q),
            request_id=str(uuid.uuid4()),
            identity=ID,
        ),
    ),
    "signal": lambda ns, q: (
        "workflow",
        "signal_workflow_execution",
        SignalWorkflowExecutionRequest(
            namespace=ns,
            workflow_execution=WorkflowExecution(workflow_id=ID),
            signal_name=ID,
            identity=ID,
            request_id=str(uuid.uuid4()),
        ),
    ),
    "terminate": lambda ns, q: (
        "workflow",
        "terminate_workflow_execution",
        TerminateWorkflowExecutionRequest(
            namespace=ns,
            workflow_execution=WorkflowExecution(workflow_id=ID),
            reason=ID,
            identity=ID,
        ),
    ),
    "query": lambda ns, q: (
        "workflow",
        "query_workflow",
        QueryWorkflowRequest(
            namespace=ns,
            execution=WorkflowExecution(workflow_id=ID),
            query=WorkflowQuery(query_type=ID),
        ),
    ),
    "respond_workflow_task": lambda ns, q: (
        "workflow",
        "respond_workflow_task_completed",
        RespondWorkflowTaskCompletedRequest(namespace=ns, task_token=b"t216", identity=ID),
    ),
    "respond_activity": lambda ns, q: (
        "workflow",
        "respond_activity_task_completed",
        RespondActivityTaskCompletedRequest(namespace=ns, task_token=b"t216", identity=ID),
    ),
    "respond_activity_by_id": lambda ns, q: (
        "workflow",
        "respond_activity_task_completed_by_id",
        RespondActivityTaskCompletedByIdRequest(
            namespace=ns, workflow_id=ID, run_id="", activity_id=ID, identity=ID
        ),
    ),
    "heartbeat_by_id": lambda ns, q: (
        "workflow",
        "record_activity_task_heartbeat_by_id",
        RecordActivityTaskHeartbeatByIdRequest(
            namespace=ns, workflow_id=ID, run_id="", activity_id=ID, identity=ID
        ),
    ),
    "start_batch": lambda ns, q: (
        "workflow",
        "start_batch_operation",
        StartBatchOperationRequest(
            namespace=ns, visibility_query="", job_id=str(uuid.uuid4()), reason=ID
        ),
    ),
    "create_schedule": lambda ns, q: (
        "workflow",
        "create_schedule",
        CreateScheduleRequest(
            namespace=ns, schedule_id=str(uuid.uuid4()), identity=ID, request_id=ID
        ),
    ),
    "shutdown_worker": lambda ns, q: (
        "workflow",
        "shutdown_worker",
        ShutdownWorkerRequest(namespace=ns, identity=ID),
    ),
    "record_worker_heartbeat": lambda ns, q: (
        "workflow",
        "record_worker_heartbeat",
        RecordWorkerHeartbeatRequest(namespace=ns, identity=ID),
    ),
    "list_search_attributes": lambda ns, q: (
        "operator",
        "list_search_attributes",
        ListSearchAttributesRequest(namespace=ns),
    ),
    "add_search_attributes": lambda ns, q: (
        "operator",
        "add_search_attributes",
        AddSearchAttributesRequest(
            namespace=ns,
            search_attributes={ID: IndexedValueType.INDEXED_VALUE_TYPE_KEYWORD},
        ),
    ),
}


async def rpc(zone: Zone, who: str | None, request: Request, timeout: float) -> Outcome:
    """One call over a fresh connection. ``who`` is a label of PAIR_FILES, or None for no pair."""
    tls = TLSConfig(server_root_ca_cert=zone.ca, verification_server_name="temporal")
    if who is not None:
        cert, key = zone.pair(who)
        tls = TLSConfig(
            server_root_ca_cert=zone.ca,
            client_cert=cert,
            client_private_key=key,
            verification_server_name="temporal",
        )
    config = ConnectConfig(target_host=f"127.0.0.1:{zone.port}", tls=tls, lazy=True)
    service, method, message = request
    try:
        client = await ServiceClient.connect(config)
        stub = OperatorService(client) if service == "operator" else WorkflowService(client)
        await asyncio.wait_for(getattr(stub, method)(message), timeout)
        return Outcome("ok")
    except RPCError as error:
        return Outcome(error.status, error.message)
    except RuntimeError as error:
        # The SDK raises a refusal at connect time as a RuntimeError whose text names the status
        # ("Failed client connect ... code: PermissionDenied"). That is the authorizer's refusal;
        # any other connect failure stays a transport outcome.
        text = str(error)
        if "Failed client connect" in text and "code: PermissionDenied" in text:
            return Outcome(RPCStatusCode.PERMISSION_DENIED, text)
        return Outcome("transport", f"{type(error).__name__}: {error}")
    except Exception as error:  # noqa: BLE001 -- a handshake or transport failure is an outcome
        return Outcome("transport", f"{type(error).__name__}: {error}")


def ask(
    zone: Zone,
    who: str | None,
    call: str,
    *,
    ns: str = NAMESPACE,
    queue: str = "",
    timeout: float = 5,
) -> Outcome:
    """A call by name. A long poll that finds nothing is cut at ``timeout``: a transport outcome."""
    return asyncio.run(rpc(zone, who, BUILDERS[call](ns, queue), timeout))


def assert_denied(out: Outcome, what: str) -> None:
    assert out.status == RPCStatusCode.PERMISSION_DENIED, f"{what}: {out.status} {out.detail}"


def assert_not_denied(out: Outcome, what: str) -> None:
    assert out.status != RPCStatusCode.PERMISSION_DENIED, f"{what}: {out.detail}"


# --- s: the zone's shape, before any engine ----------------------------------------------------


def test_s00_the_authorizer_source_is_in_the_tree() -> None:
    """The Go authorizer and its Dockerfile are what the zone runs. Without them every docker row
    below runs against the stock server, which admits any certificate its authority signed."""
    missing = [n for n in ("main.go", "policy.go", "Dockerfile") if not (AUTHORIZER / n).is_file()]
    assert not missing, f"{AUTHORIZER} lacks {missing}"


def test_s01_compose_builds_the_authorizer_with_a_non_system_harness_queue_default() -> None:
    service = yaml.safe_load(COMPOSE_PROD.read_text(encoding="utf-8"))["services"]["temporal"]
    assert service["build"]["context"].rstrip("/").endswith("deploy/temporal/authorizer")
    assert service["image"].startswith("ghcr.io/kit-kroker/kroker-temporal:")
    env = service["environment"]
    assert env["TEMPORAL_NAMESPACE"] == "${TEMPORAL_NAMESPACE:-default}"
    default = env["KROKER_HARNESS_QUEUE"].removeprefix("${KROKER_HARNESS_QUEUE:-").rstrip("}")
    assert default == HARNESS_QUEUE, env["KROKER_HARNESS_QUEUE"]
    assert default not in SYSTEM_QUEUES


# --- d: default deny ---------------------------------------------------------------------------


@docker_test
@pytest.mark.parametrize("who", [None, "rogue-harness"], ids=["no-certificate", "rogue-authority"])
@pytest.mark.parametrize("call", ["get_system_info", "count"])
def test_d01_no_certificate_and_a_certificate_from_another_authority_get_no_answer(
    zone: Zone, who: str | None, call: str
) -> None:
    """Guard: the TLS layer alone refuses a client with no certificate, or one that another
    authority signed, because the server trusts one authority. The health check is the exception."""
    out = ask(zone, who, call)
    assert out.status != "ok", f"{who} got an answer to {call}"


@docker_test
@pytest.mark.parametrize("who", ["intruder", "case-harness", "suffix-harness"])
@pytest.mark.parametrize(
    "call", ["get_system_info", "describe_namespace", "count", "poll_activity"]
)
def test_d02_an_unknown_common_name_is_denied_every_call(zone: Zone, who: str, call: str) -> None:
    """Default deny: a name that is not exactly one of the listed principals gets nothing, not
    even GetSystemInfo. A near miss ("Worker-Harness", "worker-harness-evil") is unknown."""
    assert_denied(ask(zone, who, call, queue="kroker-sandbox"), f"{who} {call}")


@docker_test
@pytest.mark.parametrize(
    ("who", "call", "queue"),
    [
        ("temporal-setup", "start", "kroker-sandbox"),
        ("temporal-setup", "poll_activity", "kroker-sandbox"),
        ("temporal-namespace", "poll_workflow", "kroker-orchestrator"),
        ("temporal-namespace", "start", "kroker-sandbox"),
        ("temporal-namespace", "add_search_attributes", ""),
    ],
)
def test_d03_the_setup_and_namespace_pairs_start_and_poll_nothing(
    zone: Zone, who: str, call: str, queue: str
) -> None:
    """The one-shot pairs start no work and poll no queue. temporal-namespace may not add search
    attributes; temporal-setup may, and d04 checks that."""
    assert_denied(ask(zone, who, call, queue=queue), f"{who} {call} on {queue or '-'}")


@docker_test
@pytest.mark.parametrize(
    ("who", "call"),
    [
        ("temporal-setup", "get_system_info"),
        ("temporal-setup", "add_search_attributes"),
        ("temporal-namespace", "describe_namespace"),
        ("temporal-namespace", "list_search_attributes"),
    ],
)
def test_d04_the_setup_and_namespace_pairs_keep_their_own_calls(
    zone: Zone, who: str, call: str
) -> None:
    """Guard: the narrow pairs still do their own job (contract table)."""
    assert_not_denied(ask(zone, who, call), f"{who} {call}")


# --- h: the sandbox harness --------------------------------------------------------------------


@docker_test
@pytest.mark.parametrize(
    "call",
    [
        "get_system_info",
        "describe_namespace",
        "count",
        "poll_activity",
        "shutdown_worker",
        "record_worker_heartbeat",
        "respond_activity",
    ],
)
def test_h01_the_harness_keeps_the_calls_its_role_needs(zone: Zone, call: str) -> None:
    """Guard: the harness keeps what the contract gives it, including polling its own
    activity queue and answering by task token."""
    assert_not_denied(ask(zone, "worker-harness", call, queue="kroker-sandbox"), call)


HARNESS_DENIED = [
    ("poll_workflow", "kroker-sandbox"),
    ("poll_workflow", HARNESS_QUEUE),
    ("poll_workflow", "kroker-orchestrator"),
    ("poll_activity", "kroker-orchestrator"),
    ("poll_activity", "kroker-light"),
    ("poll_activity", "kroker-llm"),
    ("poll_activity", "kroker-eval"),  # eval scheduling
    ("poll_activity", "kroker-hidden"),  # hidden scheduling
    ("respond_workflow_task", ""),  # how work is scheduled anywhere
    ("start", "kroker-sandbox"),
    ("start", "kroker-eval"),
    ("start", "kroker-hidden"),
    ("signal", ""),
    ("terminate", ""),
    ("query", ""),
    ("start_batch", ""),
    ("create_schedule", ""),
    ("respond_activity_by_id", ""),  # the ById calls are not the harness's: token only
    ("heartbeat_by_id", ""),
]


@docker_test
@pytest.mark.parametrize(("call", "queue"), HARNESS_DENIED)
def test_h02_the_harness_can_neither_schedule_nor_poll_beyond_its_own_queue(
    zone: Zone, call: str, queue: str
) -> None:
    """The harness schedules nothing, polls no workflow queue, polls no activity queue but
    kroker-sandbox, and answers by task token only."""
    assert_denied(ask(zone, "worker-harness", call, queue=queue), f"{call} on {queue or '-'}")


@docker_test
@pytest.mark.parametrize(
    ("who", "call"),
    [
        ("worker-harness", "describe_namespace"),
        ("worker-harness", "count"),
        ("worker-harness", "poll_activity"),
        ("worker-core", "count"),
        ("worker-core", "start"),
    ],
)
def test_h03_a_namespace_other_than_ours_is_denied_before_it_is_looked_up(
    zone: Zone, who: str, call: str
) -> None:
    """The namespace is not ours, so it does not exist. The refusal must be PERMISSION_DENIED,
    not NOT_FOUND, which would show the authorizer ran after the lookup."""
    out = ask(zone, who, call, ns="t216-other", queue="kroker-sandbox")
    assert_denied(out, f"{who} {call} on another namespace")


# --- the other principals: eval, admin, core ---------------------------------------------------


@docker_test
@pytest.mark.parametrize(
    ("call", "queue", "allowed"),
    [
        ("poll_activity", "kroker-eval", True),
        ("poll_activity", "kroker-hidden", False),
        ("poll_activity", "kroker-sandbox", False),
        ("count", "", False),
        ("start", "kroker-eval", False),
    ],
)
def test_e01_worker_eval_polls_only_eval(zone: Zone, call: str, queue: str, allowed: bool) -> None:
    """worker-eval (no pair until BE-7, signed here from the test authority) polls kroker-eval
    and nothing else, and cannot count or start work."""
    out = ask(zone, "worker-eval", call, queue=queue)
    if allowed:
        assert_not_denied(out, f"worker-eval {call} on {queue}")
    else:
        assert_denied(out, f"worker-eval {call} on {queue or '-'}")


@docker_test
@pytest.mark.parametrize(
    ("call", "queue", "allowed"),
    [
        ("start", "kroker-eval", False),
        ("start", "kroker-hidden", False),
        ("start", "kroker-sandbox", True),
    ],
)
def test_a01_admin_may_start_work_but_not_name_eval_or_hidden(
    zone: Zone, call: str, queue: str, allowed: bool
) -> None:
    """admin is everything except starting work that names kroker-eval or kroker-hidden."""
    out = ask(zone, "admin", call, queue=queue)
    if allowed:
        assert_not_denied(out, f"admin {call} on {queue}")
    else:
        assert_denied(out, f"admin {call} on {queue}")


@docker_test
@pytest.mark.parametrize(
    ("call", "queue"),
    [("start", "kroker-orchestrator"), ("count", ""), ("list_search_attributes", "")],
)
def test_c01_worker_core_keeps_every_call_on_our_namespace(
    zone: Zone, call: str, queue: str
) -> None:
    """Guard: worker-core, the orchestrator, may make every WorkflowService call on the namespace
    and list the search attributes."""
    assert_not_denied(ask(zone, "worker-core", call, queue=queue), f"worker-core {call}")


@docker_test
def test_c02_worker_core_may_not_add_search_attributes(zone: Zone) -> None:
    """Only temporal-setup adds search attributes; worker-core lists them and nothing more."""
    assert_denied(ask(zone, "worker-core", "add_search_attributes"), "worker-core add")


# --- q: a hostile KROKER_HARNESS_QUEUE ---------------------------------------------------------


@docker_test
def test_q01_a_system_queue_as_the_harness_queue_stops_the_server_at_start(zone: Zone) -> None:
    """The server refuses to start when KROKER_HARNESS_QUEUE names a system queue. Each attempt
    runs in its own container; all of them are watched together so the wait is one window."""
    names = {queue: f"{zone.server}-q{index}" for index, queue in enumerate(SYSTEM_QUEUES)}
    try:
        for queue, name in names.items():
            start_server(zone, name, queue=queue)
        poll(
            lambda: all(not state(name)[0] for name in names.values()),
            "the servers to stop or stay up",
            seconds=60,
        )
        running = [queue for queue, name in names.items() if state(name)[0]]
        assert not running, f"still running with KROKER_HARNESS_QUEUE set to: {running}"
        exits = {queue: state(name)[1] for queue, name in names.items()}
        clean = [queue for queue, code in exits.items() if code == 0]
        assert not clean, f"exited 0 (not refused) for: {clean}"
    finally:
        for name in names.values():
            docker("rm", "-f", "-v", name)


# --- l: a refusal is logged --------------------------------------------------------------------


@docker_test
def test_l01_a_refused_call_is_logged_with_its_certificate_call_and_queue(zone: Zone) -> None:
    """A refusal is logged with the common name, the call and the queue, so an operator can see
    what the harness tried."""
    out = ask(zone, "worker-harness", "poll_workflow", queue="kroker-orchestrator")
    assert_denied(out, "worker-harness poll on kroker-orchestrator")
    logs = ""
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        done = docker("logs", zone.server)
        logs = done.stdout + done.stderr
        if "worker-harness" in logs and "kroker-orchestrator" in logs:
            break
        time.sleep(1)
    for needle in ("worker-harness", "PollWorkflowTaskQueue", "kroker-orchestrator"):
        assert needle in logs, f"the refusal log lacks {needle!r}"
