"""Q509: the split-plane leg. FR-HYB-002, FR-HYB-006; AS-HYB-05, AS-HYB-06 (exact names).

The hybrid topology: the control plane in network C, the data plane in network D, outbound only. The
split is deploy/split/control-plane.yml and deploy/split/data-plane.yml (T801), run as
docs/operations/hybrid.md says (T807).

- test_as_hyb_05: the two planes share no network; every declared service of each plane runs, on
  its own plane's networks only; from EVERY control-plane container nothing reaches a port the data
  plane exposes (no connection opens from C into D), and a positive control shows the probe can
  open a connection at all; the data plane's workers reach the control plane outward; and the
  browser's content origin (the data-plane gateway's own origin) is not the control plane's. The
  browser half is qa/e2e/specs/stack/hybrid.pw.ts.
- test_as_hyb_06: the data plane's store and the control plane's ingest are isolated per company.
  A data-store session for company A reads no row of company B in any table under row-level security
  (FR-HYB-002), its own rows are visible (positive control), and each company has its own workflow
  namespace. Ingest without a client certificate is refused at the TLS layer (FR-HYB-006: a
  request that reaches the application without a certificate is a failure, not a refusal), another
  company's certificate is refused, and the company's own certificate is accepted (positive
  control). The titles render decoded and the title sort and search are not offered: the browser
  half is hybrid.pw.ts.

Mapping note: AS-HYB-06 in the spec is about titles in the browser. This module's test_as_hyb_06
binds FR-HYB-002 and FR-HYB-006 under that name, as the brief asks, and says so in the report.

Run-time bindings (skip-named when absent):
- deploy/split/control-plane.yml and deploy/split/data-plane.yml (T801).
- docs/operations/hybrid.md (T807), and `hybrid.json` in the state directory, which holds the argv
  the doc runs: `{"up": {"argv": [...]}, "control_origin": "...", "data_plane_origin": "...",
  "store": {"service": "...", "database": "...", "company_a": {"role", "password", "company_id"},
  "company_b": {"company_id"}}, "namespaces": {"a": "...", "b": "..."}, "ingest": {"url": "...",
  "health_path": "...", "cert_a": {"cert", "key"}, "cert_b": {"cert", "key"}, "ca": "..."}}`.
- Nothing here writes these: the drill that runs the split does.

Network names: compose names a declared network `<project>_<name>` unless the network sets its own
`name:`. The running containers are compared with those docker names, never with the bare names in
the file.
"""

from __future__ import annotations

import json
import shutil
import ssl
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pytest
import yaml

from tests.qa_track.stack import driver, seed

pytestmark = pytest.mark.qa_stack

REPO = driver.REPO_ROOT
SPLIT = REPO / "deploy" / "split"
CONTROL_FILE = SPLIT / "control-plane.yml"
DATA_FILE = SPLIT / "data-plane.yml"
HYBRID_DOC = REPO / "docs" / "operations" / "hybrid.md"
HYBRID_FILE = driver.STATE_DIR / "hybrid.json"
COMMAND_TIMEOUT_SECONDS = 1800
PROBE_TIMEOUT_SECONDS = 5
INGEST_TIMEOUT_SECONDS = 15
COMPOSE_SERVICE_LABEL = "com.docker.compose.service"
ACCEPTED_BELOW = 400
APPLICATION_REFUSALS = frozenset({401, 403})


# ---------------------------------------------------------------- artifacts and the topology


def _hybrid() -> dict[str, Any]:
    try:
        return seed.read_json(HYBRID_FILE, unblock="T807 (the hybrid drill)", what=HYBRID_FILE.name)
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))


def _split_files() -> tuple[dict[str, Any], dict[str, Any]]:
    for path in (CONTROL_FILE, DATA_FILE):
        if not path.is_file():
            pytest.skip(f"T801: {path.relative_to(REPO)} is absent; the split is not written")
    if not HYBRID_DOC.is_file():
        pytest.skip("T807: docs/operations/hybrid.md is absent; the split is not documented")
    control = yaml.safe_load(CONTROL_FILE.read_text(encoding="utf-8")) or {}
    data = yaml.safe_load(DATA_FILE.read_text(encoding="utf-8")) or {}
    return control, data


def _docker_network(document: dict[str, Any], name: str) -> str:
    """The name docker gives a declared network: its explicit `name:`, else `<project>_<name>`."""
    spec = (document.get("networks") or {}).get(name) or {}
    explicit = spec.get("name") if isinstance(spec, dict) else None
    return str(explicit) if explicit else f"{driver.PROJECT_NAME}_{name}"


def _service_networks(document: dict[str, Any]) -> dict[str, set[str]]:
    """Each declared service's docker network names. A service that names none is on `default`."""
    result: dict[str, set[str]] = {}
    for service, spec in (document.get("services") or {}).items():
        networks = (spec or {}).get("networks")
        if isinstance(networks, dict):
            names = list(networks.keys())
        else:
            names = list(networks or ["default"])
        result[service] = {_docker_network(document, name) for name in names}
    return result


def _plane_networks(document: dict[str, Any]) -> set[str]:
    return set().union(*_service_networks(document).values()) if document.get("services") else set()


def _declared_ports(document: dict[str, Any]) -> set[int]:
    """The container-side ports the file declares: `expose:` and the container end of `ports:`."""
    ports: set[int] = set()
    for spec in (document.get("services") or {}).values():
        for item in (spec or {}).get("expose") or []:
            ports.add(int(str(item).split("/")[0]))
        for item in (spec or {}).get("ports") or []:
            if isinstance(item, dict):
                target = item.get("target")
            else:
                target = str(item).split("/")[0].split(":")[-1]
            if target is not None:
                ports.add(int(target))
    return ports


@pytest.fixture(scope="module")
def split_up() -> None:
    """Brings the split up once for both tests; the argv is the hybrid drill's, from hybrid.json."""
    hybrid = _hybrid()
    argv = (hybrid.get("up") or {}).get("argv")
    if not argv:
        pytest.skip("T807: hybrid.json names no argv for the split's up")
    started = subprocess.run(  # noqa: S603 - argv comes from the hybrid drill's artifact
        list(argv),
        cwd=REPO,
        env=driver.compose_environment(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=COMMAND_TIMEOUT_SECONDS,
        check=False,
    )
    assert started.returncode == 0, f"the split did not come up: {started.stderr[-600:]}"


def _running(compose_file: Path, document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Container name -> {id, service, networks, ips}, for the file's running containers. Fails when
    a declared service has no running container: a plane with a dead service is not a plane."""
    listed = subprocess.run(  # noqa: S603 - constant argv
        ["docker", "compose", "-p", driver.PROJECT_NAME, "-f", str(compose_file), "ps", "-q"],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=COMMAND_TIMEOUT_SECONDS,
        check=False,
    )
    assert listed.returncode == 0, f"docker compose ps failed: {listed.stderr[-300:]}"
    found: dict[str, dict[str, Any]] = {}
    for container in listed.stdout.split():
        inspected = subprocess.run(  # noqa: S603 - constant argv
            [
                "docker",
                "inspect",
                "-f",
                '{{.Name}}|{{index .Config.Labels "' + COMPOSE_SERVICE_LABEL + '"}}|'
                "{{json .NetworkSettings.Networks}}",
                container,
            ],
            capture_output=True,
            text=True,
            timeout=PROBE_TIMEOUT_SECONDS * 2,
            check=False,
        )
        assert inspected.returncode == 0, f"docker inspect failed: {inspected.stderr[-300:]}"
        name, service, networks = inspected.stdout.strip().split("|", 2)
        attached = json.loads(networks) or {}
        found[name] = {
            "id": container,
            "service": service,
            "networks": set(attached),
            "ips": [net["IPAddress"] for net in attached.values() if net.get("IPAddress")],
        }
    running = {container["service"] for container in found.values()}
    dead = sorted(set(document.get("services") or {}) - running)
    assert not dead, f"declared services with no running container: {dead}"
    return found


def _reaches(container_id: str, host: str, port: int) -> bool:
    """Whether a TCP connection from inside `container_id` to host:port opens. The probe needs
    python3 in the image. An image without it is a skip, never a refusal."""
    probe = (
        "import socket\n"
        f"s = socket.socket(); s.settimeout({PROBE_TIMEOUT_SECONDS})\n"
        f"try:\n    s.connect(({host!r}, {port})); print('OPEN')\n"
        "except OSError:\n    print('CLOSED')\n"
    )
    result = subprocess.run(  # noqa: S603 - constant argv
        ["docker", "exec", "-i", container_id, "python3", "-"],
        input=probe,
        capture_output=True,
        text=True,
        timeout=PROBE_TIMEOUT_SECONDS * 4,
        check=False,
    )
    if result.returncode == 0 and result.stdout.strip() in {"OPEN", "CLOSED"}:
        return result.stdout.strip() == "OPEN"
    if shutil.which("docker") and "executable file not found" in result.stderr:
        pytest.skip(f"the container {container_id[:12]} has no python3: the probe cannot run")
    raise AssertionError(f"the probe from {container_id[:12]} did not run: {result.stderr[-300:]}")


def _exposed_ports(containers: dict[str, dict[str, Any]]) -> set[int]:
    """The ports the images expose (EXPOSE), for the data plane's containers."""
    ports: set[int] = set()
    for container in containers.values():
        inspected = subprocess.run(  # noqa: S603 - constant argv
            ["docker", "inspect", "-f", "{{json .Config.ExposedPorts}}", container["id"]],
            capture_output=True,
            text=True,
            timeout=PROBE_TIMEOUT_SECONDS * 2,
            check=False,
        )
        for key in json.loads(inspected.stdout or "null") or {}:
            ports.add(int(key.split("/")[0]))
    return ports


def _host_port(origin: str) -> tuple[str, int]:
    parsed = urlparse(origin)
    assert parsed.hostname, f"the origin {origin!r} names no host"
    return parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80)


# ---------------------------------------------------------------- AS-HYB-05


def test_as_hyb_05(split_up: None) -> None:  # clause: AS-HYB-05
    """AS-HYB-05: the planes share no network; every declared service runs on its own plane's
    networks; no connection opens from any control-plane container into the data plane (with a
    positive control); the data plane's workers reach the control plane outward; and the browser's
    content origin is the data plane's own."""
    control, data = _split_files()
    control_nets, data_nets = _plane_networks(control), _plane_networks(data)
    assert control_nets and data_nets, "a split file declares no network for its plane"
    shared = control_nets & data_nets
    assert not shared, f"the planes share network(s) {sorted(shared)}: no outbound-only split"

    hybrid = _hybrid()
    control_running = _running(CONTROL_FILE, control)
    data_running = _running(DATA_FILE, data)
    for name, container in control_running.items():
        assert container["networks"] <= control_nets, (
            f"control-plane container {name} is on a data-plane network: {container['networks']}"
        )
    for name, container in data_running.items():
        assert container["networks"] <= data_nets, (
            f"data-plane container {name} is on a control-plane network: {container['networks']}"
        )

    # No connection from C into D: every control-plane container, against every data-plane
    # address and every port the data plane declares or exposes.
    data_ips = [ip for container in data_running.values() for ip in container["ips"]]
    assert data_ips, "the data plane has no address to probe from the control plane"
    ports = sorted(_exposed_ports(data_running) | _declared_ports(data))
    assert ports, "no data-plane port is declared or exposed, so there is nothing to refuse from C"
    for control_container in control_running.values():
        for ip in data_ips:
            for port in ports:
                assert not _reaches(control_container["id"], ip, port), (
                    f"control-plane container {control_container['service']} opened a connection "
                    f"into the data plane at {ip}:{port}"
                )

    # Positive control: the probe can open a connection at all. A data-plane container reaching its
    # own address on one of its ports must open, or every CLOSED above proves nothing.
    opened = any(
        _reaches(container["id"], ip, port)
        for container in data_running.values()
        for ip in container["ips"]
        for port in ports
    )
    assert opened, (
        "positive control failed: no data-plane port accepts a connection, "
        "so the probe proves nothing"
    )

    # Outward: a data-plane worker reaches the control plane's origin. The browser reads content
    # from the data plane, on its own origin, so the two origins must differ.
    control_origin = hybrid.get("control_origin")
    data_origin = hybrid.get("data_plane_origin")
    assert control_origin and data_origin, "hybrid.json names no control or data-plane origin"
    assert control_origin.rstrip("/") != data_origin.rstrip("/"), (
        "the browser's content origin is the control plane's, not the data plane's own"
    )
    worker = next(
        (c for c in data_running.values() if "worker" in c["service"]),
        None,
    )
    if worker is None:
        pytest.skip("T801: the data plane runs no worker container to poll from")
    assert _reaches(worker["id"], *_host_port(control_origin)), (
        "a data-plane worker cannot reach the control plane outward"
    )


# ------------------------------------------------- AS-HYB-06 (FR-HYB-002, FR-HYB-006)


def _psql(store: dict[str, Any], role: dict[str, Any], sql: str) -> list[str]:
    result = subprocess.run(  # noqa: S603 - constant argv; the password travels in the environment
        [
            "docker",
            "compose",
            "-p",
            driver.PROJECT_NAME,
            "exec",
            "-T",
            "-e",
            "PGPASSWORD",
            store["service"],
            "psql",
            "-U",
            role["role"],
            "-d",
            store["database"],
            "-At",
            "-c",
            sql,
        ],
        cwd=REPO,
        env={**driver.compose_environment(), "PGPASSWORD": role["password"]},
        capture_output=True,
        text=True,
        timeout=COMMAND_TIMEOUT_SECONDS,
        check=False,
    )
    assert result.returncode == 0, f"psql failed: {result.stderr[-300:]}"
    return [line for line in result.stdout.splitlines() if line.strip()]


def _rls_tables(store: dict[str, Any]) -> list[str]:
    return _psql(
        store,
        store["company_a"],
        "select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace "
        "where c.relrowsecurity and n.nspname = 'public' order by 1",
    )


def _has_company_column(store: dict[str, Any], table: str) -> bool:
    found = _psql(
        store,
        store["company_a"],
        "select count(*) from information_schema.columns where table_schema = 'public' "
        f"and table_name = '{table}' and column_name = 'company_id'",
    )
    return found == ["1"]


def _isolated_by_rls(hybrid: dict[str, Any]) -> None:
    store = hybrid["store"]
    company_a, company_b = store["company_a"], store["company_b"]
    tables = _rls_tables(store)
    assert tables, "no table in the store has row-level security: nothing isolates the companies"
    unscoped = [table for table in tables if not _has_company_column(store, table)]
    assert not unscoped, (
        f"RLS tables with no company_id column, so the company check cannot bind them: {unscoped}"
    )
    own_rows = 0
    for table in tables:
        other = _psql(
            store,
            company_a,
            f"select count(*) from {table} where company_id = '{company_b['company_id']}'",
        )
        assert other == ["0"], (
            f"company A's session reads {other[0]} row(s) of company B in {table} under RLS"
        )
        own = _psql(
            store,
            company_a,
            f"select count(*) from {table} where company_id = '{company_a['company_id']}'",
        )
        own_rows += int(own[0]) if own else 0
    # Positive control: company A's session must see its own rows somewhere, or the zero above
    # proves only that A sees nothing (a role without grants, or a policy that denies everything).
    assert own_rows > 0, "company A's session sees none of its own rows: the zero proves nothing"


def _own_namespaces(hybrid: dict[str, Any]) -> None:
    namespaces = hybrid["namespaces"]
    assert namespaces["a"] != namespaces["b"], "the two companies share one workflow namespace"
    for name in (namespaces["a"], namespaces["b"]):
        described = subprocess.run(  # noqa: S603 - constant argv
            [
                "docker",
                "compose",
                "-p",
                driver.PROJECT_NAME,
                "exec",
                "-T",
                "temporal",
                "temporal",
                "operator",
                "namespace",
                "describe",
                "--namespace",
                name,
            ],
            cwd=REPO,
            env=driver.compose_environment(),
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT_SECONDS,
            check=False,
        )
        assert described.returncode == 0, f"the workflow namespace {name} does not exist"


def _ingest_status(url: str, cert: dict[str, str] | None, ca: str) -> int | None:
    """The HTTP status an ingest request gets, or None when the TLS handshake or the connection
    fails. None is a TLS-layer refusal; a number is an answer from the application."""
    context = ssl.create_default_context(cafile=ca)
    if cert is not None:
        context.load_cert_chain(certfile=cert["cert"], keyfile=cert["key"])
    try:
        with urllib.request.urlopen(url, context=context, timeout=INGEST_TIMEOUT_SECONDS) as r:
            return int(r.status)
    except urllib.error.HTTPError as refused:
        return int(refused.code)
    except (urllib.error.URLError, ssl.SSLError, ConnectionError, OSError):
        return None


def _ingest_refuses_bad_certificates(hybrid: dict[str, Any]) -> None:
    ingest = hybrid["ingest"]
    url = ingest["url"].rstrip("/") + ingest["health_path"]
    ca = ingest["ca"]
    own = _ingest_status(url, ingest["cert_a"], ca)
    assert own is not None and own < ACCEPTED_BELOW, (
        f"the positive control failed: company A's own certificate got {own}"
    )
    # FR-HYB-006: the certificate is checked at the TLS layer. A request with no certificate must
    # fail the handshake; an HTTP 401 or 403 would mean the application let it through to refuse.
    without = _ingest_status(url, None, ca)
    assert without is None, (
        "ingest let a request without a client certificate reach the application "
        f"(status {without}): the refusal is not at the TLS layer"
    )
    assert ingest["cert_b"] != ingest["cert_a"], "the company B certificate is company A's"
    other = _ingest_status(url, ingest["cert_b"], ca)
    assert other is None or other in APPLICATION_REFUSALS, (
        f"ingest did not refuse another company's certificate (status {other})"
    )


def test_as_hyb_06(split_up: None) -> None:  # clause: FR-HYB-002, FR-HYB-006
    """FR-HYB-002 and FR-HYB-006 under the AS-HYB-06 name.

    Company A's store session reads no row of company B under RLS and sees its own. Each company
    has its own workflow namespace. Ingest refuses a request without a client certificate at the
    TLS layer, refuses another company's certificate, and accepts the company's own.
    """
    hybrid = _hybrid()
    _isolated_by_rls(hybrid)
    _own_namespaces(hybrid)
    _ingest_refuses_bad_certificates(hybrid)
