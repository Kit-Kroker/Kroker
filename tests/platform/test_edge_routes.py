"""027 T114 (stage BE-1): the edge proxy, Caddy 2.11.9 with TLS in front of one origin.

Contract: /tmp/opencode/be1-executor/t114/contract.txt (S1-S5). H01-H03 are fast and unmarked;
DH01-DH08 carry the ``docker`` marker. Containers and the network are removed in ``finally``;
the autouse guard fails on any leftover. The TLS client skips chain verification on purpose:
``tls internal`` is self-signed, and every connection goes to 127.0.0.1 of a throwaway stack.
"""

import http.client
import json
import os
import shutil
import socket
import ssl
import subprocess
import time
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE_PROD = ROOT / "docker-compose.prod.yml"
CADDYFILE = ROOT / "deploy" / "edge" / "Caddyfile"
CADDY_IMAGE = "caddy:2.11.9-alpine"
BACKEND_IMAGE = "ghcr.io/kit-kroker/kroker-worker:latest"  # python 3.13, already pulled here
PREFIX = "kroker-test-t114-"
CFG = ("--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile")
VOLUME_MOUNTS = '{{range .Mounts}}{{if eq .Type "volume"}}{{.Name}} {{end}}{{end}}'
HEALTH_URL = "http://127.0.0.1:2020/healthz"
HEALTH = ["CMD", "wget", "-q", "-O", "/dev/null", HEALTH_URL]
# fmt: off
ENV_DEFAULTS = {
    "KROKER_EDGE_SITE": "localhost", "KROKER_EDGE_TLS": "internal",
    "KROKER_SERVER_UPSTREAM": "kroker-server:8000", "KROKER_INGEST_UPSTREAM": "kroker-server:8000",
    "KROKER_GATEWAY_UPSTREAM": "kroker-gateway:8001",
    "KROKER_AGENT_GATEWAY_UPSTREAM": "kroker-agent-gateway:8002",
    "KROKER_SPA_UPSTREAM": "kroker-server:8000",
}
BACK_PORTS = {
    "KROKER_SPA_UPSTREAM": 9001, "KROKER_SERVER_UPSTREAM": 9002, "KROKER_INGEST_UPSTREAM": 9003,
    "KROKER_GATEWAY_UPSTREAM": 9004, "KROKER_AGENT_GATEWAY_UPSTREAM": 9005,
}
# surface -> (matcher paths, the upstream variable that routes it, streams its response)
SURFACES = {
    "api": (("/api/v1", "/api/v1/*"), "KROKER_SERVER_UPSTREAM", True),
    "ingest": (("/ingest/v1", "/ingest/v1/*"), "KROKER_INGEST_UPSTREAM", False),
    "data": (("/data/v1", "/data/v1/*"), "KROKER_GATEWAY_UPSTREAM", True),
    "agent": (("/agent-gateway", "/agent-gateway/*"), "KROKER_AGENT_GATEWAY_UPSTREAM", True),
}
HEADERS = {
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
EDGE_PORTS = {
    "${KROKER_EDGE_BIND:-127.0.0.1}:${KROKER_HTTP_PORT:-80}:80",
    "${KROKER_EDGE_BIND:-127.0.0.1}:${KROKER_HTTPS_PORT:-443}:443",
}
EDGE_VOLUMES = {
    "./deploy/edge/Caddyfile:/etc/caddy/Caddyfile:ro", "caddy-data:/data", "caddy-config:/config",
}
ROUTE_CASES = [
    ("GET", "/", "spa"), ("GET", "/projects/prj_1", "spa"),
    ("GET", "/api/v1", "api"), ("GET", "/api/v1/me?a=1", "api"), ("POST", "/api/v1/runs", "api"),
    ("GET", "/ingest/v1", "ingest"), ("POST", "/ingest/v1/events", "ingest"),
    ("GET", "/data/v1", "data"), ("GET", "/data/v1/artifacts/art_1/content", "data"),
    ("GET", "/agent-gateway", "agent"), ("POST", "/agent-gateway/mcp", "agent"),
]
# fmt: on
# The backend: one port per surface. An event stream writes a chunk, waits, writes another.
MOCK = """\
import json, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

NAMES = {9001: "spa", 9002: "api", 9003: "ingest", 9004: "data", 9005: "agent"}

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        name, path, h = NAMES[self.server.server_port], self.path, self.headers
        if self.command == "GET" and path.split("?")[0].endswith("/events"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(f"data: {name}-chunk-1\\n\\n".encode())
            self.wfile.flush()
            time.sleep(1.0)
            self.wfile.write(f"data: {name}-chunk-2\\n\\n".encode())
            self.wfile.flush()
            return
        body = {"upstream": name, "method": self.command, "path": path, "host": h.get("Host"),
                "xfp": h.get("X-Forwarded-Proto"), "xfh": h.get("X-Forwarded-Host")}
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_POST = do_GET
    def log_message(self, *args):
        pass


for port in NAMES:
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
threading.Event().wait()
"""
STARTED: list[str] = []  # every container this module started; the guard reads them
VOLUMES: list[str] = []  # their anonymous volumes


def need(*paths: Path) -> None:
    for path in paths:
        assert path.is_file(), f"missing {path}"


def docker(*argv: str, env: Mapping[str, str] | None = None, check: bool = False) -> Any:
    return subprocess.run(
        ["docker", *argv], capture_output=True, text=True, check=check, env=env or os.environ
    )


def poll(check: Callable[[], bool], what: str, seconds: float = 30) -> None:
    for _ in range(int(seconds * 2)):
        if check():
            return
        time.sleep(0.5)
    pytest.fail(f"timed out waiting for {what}")


def insecure_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # loopback, self-signed by design: see the docstring
    return ctx


class _SniConnection(http.client.HTTPSConnection):
    """Dials 127.0.0.1 and presents ``localhost`` as the server name (strict_sni_host)."""

    def connect(self) -> None:
        sock = socket.create_connection((self.host, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname="localhost")


def sni_conn(port: int, timeout: float = 5) -> _SniConnection:
    return _SniConnection("127.0.0.1", port, timeout=timeout, context=insecure_context())


def fetch(
    conn: http.client.HTTPConnection, path: str, method: str = "GET", host: str = "localhost"
) -> tuple:
    conn.request(method, path, headers={"Host": host})
    reply = conn.getresponse()
    body = reply.read()
    conn.close()
    return reply.status, {k.lower(): v for k, v in reply.getheaders()}, body


def sse_times(port: int, path: str) -> tuple[float, list[float]]:
    conn = sni_conn(port, timeout=10)
    try:
        started = time.monotonic()
        conn.request("GET", path, headers={"Host": "localhost"})
        reply = conn.getresponse()
        seen: list[float] = []
        while len(seen) < 2 and (line := reply.readline()):
            if line.startswith(b"data:"):
                seen.append(time.monotonic())
        return started, seen
    finally:
        conn.close()


class EdgeStack:
    """A mock backend and the Caddy under test on one throwaway network; Caddy's two ports
    are the only ones published, on 127.0.0.1."""

    def __init__(self, workdir: Path) -> None:
        pid = os.getpid()
        self.net, self.back = f"{PREFIX}net-{pid}", f"{PREFIX}back-{pid}"
        self.caddy, self.workdir = f"{PREFIX}caddy-{pid}", workdir

    def _start(self, name: str, *argv: str) -> None:
        STARTED.append(name)  # before the run, so a half-started container is still removed
        docker("run", "-d", "--name", name, "--network", self.net, *argv, check=True)
        VOLUMES.extend(docker("inspect", "-f", VOLUME_MOUNTS, name, check=True).stdout.split())

    def start(self) -> None:
        docker("network", "create", self.net, check=True)
        script = self.workdir / "mock_backend.py"
        script.write_text(MOCK)
        mock = ["--entrypoint", "python", "-v", f"{script}:/srv/mock.py:ro"]
        self._start(self.back, *mock, BACKEND_IMAGE, "/srv/mock.py")
        env = {"KROKER_EDGE_SITE": "localhost", "KROKER_EDGE_TLS": "internal"}
        env |= {k: f"{self.back}:{p}" for k, p in BACK_PORTS.items()}
        flags = [x for k, v in env.items() for x in ("-e", f"{k}={v}")]
        publish = ["-p", "127.0.0.1:0:80", "-p", "127.0.0.1:0:443"]
        mount = f"{CADDYFILE}:/etc/caddy/Caddyfile:ro"
        self._start(self.caddy, *publish, "-v", mount, *flags, CADDY_IMAGE)
        healthy = ["exec", self.caddy, "wget", "-q", "-O", "/dev/null", HEALTH_URL]
        poll(lambda: docker(*healthy).returncode == 0, "healthz", 20)
        poll(self.https_up, "https on /", 20)

    def https_up(self) -> bool:
        try:
            return fetch(sni_conn(self.port(443)), "/")[0] == 200
        except (OSError, ssl.SSLError, http.client.HTTPException):
            return False

    def port(self, target: int) -> int:
        out = docker("port", self.caddy, f"{target}/tcp", check=True).stdout
        return int(out.split()[0].rsplit(":", 1)[1])

    def stop(self) -> None:
        for name in STARTED:
            docker("rm", "-f", "-v", name)
        docker("network", "rm", self.net)


@pytest.fixture(scope="module")
def edge_stack(tmp_path_factory: pytest.TempPathFactory) -> Iterator[EdgeStack]:
    need(CADDYFILE)  # RED stops here, before any container or network exists
    stack = EdgeStack(tmp_path_factory.mktemp("edge"))
    try:
        stack.start()
        yield stack
    finally:
        stack.stop()


@pytest.fixture(scope="module", autouse=True)
def _no_leaked_volumes() -> Iterator[None]:
    yield
    if not STARTED:
        return
    volumes = [v for v in VOLUMES if docker("volume", "inspect", v).returncode == 0]
    containers = docker("ps", "-aq", "--filter", f"name={PREFIX}").stdout.split()
    networks = docker("network", "ls", "-q", "--filter", f"name={PREFIX}").stdout.split()
    docker("rm", "-f", "-v", *containers)  # remove what leaked, so the next run starts clean
    docker("volume", "rm", *volumes)
    docker("network", "rm", *networks)
    if volumes or containers or networks:
        pytest.fail(f"leaked: volumes {volumes}, containers {containers}, networks {networks}")


def docker_test(fn: Callable[..., Any]) -> Callable[..., Any]:
    skip = pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH")
    return pytest.mark.docker(skip(fn))


def caddy_run(*argv: str, values: Mapping[str, str] | None = None) -> Any:
    """A throwaway Caddy with no network. Values go by name (``-e NAME``), never in argv."""
    values = values or {}
    flags = [x for name in values for x in ("-e", name)]
    mount = f"{CADDYFILE}:/etc/caddy/Caddyfile:ro"
    run = ["run", "--rm", "--network", "none", "-v", mount, *flags, CADDY_IMAGE, "caddy"]
    return docker(*run, *argv, env={**os.environ, **values})


def adapt(values: Mapping[str, str] | None = None) -> dict[str, Any]:
    reply = caddy_run("adapt", *CFG, values=values)
    assert reply.returncode == 0, reply.stderr
    return json.loads(reply.stdout)


def routes_of(nodes: list[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    """Every route, the nested subroutes included."""
    for route in nodes:
        yield route
        for handler in route.get("handle", []):
            yield from routes_of(handler.get("routes", []))


def route_for(routes: list[dict[str, Any]], *paths: str) -> dict[str, Any]:
    for route in routes:
        for matcher in route.get("match", []):
            if set(paths) <= set(matcher.get("path", [])):
                return route
    raise AssertionError(f"no route matches exactly {paths}")


def handlers_of(route: dict[str, Any]) -> list[dict[str, Any]]:
    """Every leaf handler under ``route``, unwrapping Caddy ``subroute`` wrappers."""
    found: list[dict[str, Any]] = []
    for handler in route.get("handle", []):
        if handler.get("handler") == "subroute":
            for child in handler.get("routes", []):
                found.extend(handlers_of(child))
        else:
            found.append(handler)
    return found


def proxies(route: dict[str, Any]) -> list[dict[str, Any]]:
    return [h for h in handlers_of(route) if h.get("handler") == "reverse_proxy"]


def dials(route: dict[str, Any]) -> list[str]:
    return [u["dial"] for h in proxies(route) for u in h["upstreams"]]


def test_h01_caddyfile_hardening() -> None:
    need(CADDYFILE)
    norm = " ".join(CADDYFILE.read_text().split())
    for directive in ("admin off", "auto_https disable_redirects", "strict_sni_host on",
                      "protocols tls1.2 tls1.3", "bind 127.0.0.1", "-Server"):  # fmt: skip
        assert directive in norm, f"missing `{directive}`"
    for name, value in HEADERS.items():
        assert name in norm and value in norm, f"missing the {name} header"


def test_h02_route_table_and_upstreams() -> None:
    need(CADDYFILE)
    text = CADDYFILE.read_text()
    norm = " ".join(text.split())
    matchers = [set(line.split()) for line in text.splitlines() if "path" in line.split()]
    for paths, _, _ in SURFACES.values():
        assert any(set(paths) <= line for line in matchers), f"no matcher for {paths}"
    probes = {"/healthz", "/healthz/*", "/readyz", "/readyz/*"}
    assert any(probes <= line for line in matchers), "no /healthz and /readyz probe block"
    assert "respond 404" in norm, "the probes are not answered 404 at the edge"
    assert norm.count("flush_interval -1") >= 3, "a streaming surface would buffer"
    assert "handle_path" not in text, "handle_path strips the prefix; the edge keeps it"
    for name, default in ENV_DEFAULTS.items():
        assert "{$" + name + ":" + default + "}" in norm, f"no placeholder for {name}"


def test_h03_compose_edge_service_and_t111_intact() -> None:
    need(COMPOSE_PROD)
    spec = yaml.safe_load(COMPOSE_PROD.read_text())
    services = spec["services"]
    t111 = {"postgres", "temporal-schema", "temporal", "temporal-namespace", "temporal-setup"}
    assert spec["name"] == "kroker-prod" and t111 <= set(services), "a T111 service is gone"
    assert "postgres-data" in spec["volumes"]
    assert "ports" not in services["postgres"] and "ports" not in services["temporal"]
    edge = services.get("edge")
    assert edge, "docker-compose.prod.yml has no edge service"
    assert edge["image"] == CADDY_IMAGE and set(edge["ports"]) == EDGE_PORTS
    assert set(edge["volumes"]) == EDGE_VOLUMES
    assert {"caddy-data", "caddy-config"} <= set(spec["volumes"])
    assert edge["healthcheck"]["test"] == HEALTH and "kroker-internal" in edge["networks"]
    assert edge["restart"] == "unless-stopped"
    assert edge["environment"] == {k: f"${{{k}:-{v}}}" for k, v in ENV_DEFAULTS.items()}
    assert set(edge.get("depends_on", {})) <= set(services), "depends_on an undefined service"


@docker_test
def test_dh01_compose_config_without_env(tmp_path: Path) -> None:
    need(COMPOSE_PROD)
    empty = tmp_path / "empty.env"
    empty.write_text("")
    unset = {"POSTGRES_PASSWORD", "TEMPORAL_POSTGRES_PASSWORD", "TEMPORAL_POSTGRES_USER"}
    env = {k: v for k, v in os.environ.items() if k not in unset}
    argv = ["compose", "--env-file", str(empty), "-f", str(COMPOSE_PROD)]
    assert docker(*argv, "config", "-q", env=env).returncode == 0
    spec = yaml.safe_load(docker(*argv, "config", env=env, check=True).stdout)
    edge = spec["services"]["edge"]
    assert edge["image"] == CADDY_IMAGE
    assert {"caddy-data", "caddy-config"} <= set(spec["volumes"])
    assert {int(p["target"]) for p in edge["ports"]} == {80, 443}


@docker_test
def test_dh02_validate_and_adapted_route_table() -> None:
    need(CADDYFILE)
    check = caddy_run("validate", *CFG)
    assert check.returncode == 0, check.stderr
    cfg = adapt()
    assert cfg["admin"] == {"disabled": True}
    servers = cfg["apps"]["http"]["servers"]
    assert all(s.get("strict_sni_host") is True for s in servers.values())
    assert [s for s in servers.values() if s.get("listen") == ["127.0.0.1:2020"]]
    https = [s for s in servers.values() if ":443" in s.get("listen", [])]
    assert len(https) == 1, "one HTTPS server expected"
    assert any(p.get("protocol_min") == "tls1.2" and p.get("protocol_max") == "tls1.3"
               for p in https[0].get("tls_connection_policies", []))  # fmt: skip
    routes = list(routes_of(https[0]["routes"]))
    for paths, env_name, streaming in SURFACES.values():
        route = route_for(routes, *paths)
        assert dials(route) == [ENV_DEFAULTS[env_name]], paths
        if streaming:
            assert all(h.get("flush_interval") == -1 for h in proxies(route)), paths
    probe = route_for(routes, "/healthz", "/healthz/*", "/readyz", "/readyz/*")
    assert [str(h.get("status_code")) for h in handlers_of(probe)] == ["404"]
    fallback = [dials(r) for r in routes if r.get("group") and not r.get("match") and proxies(r)]
    assert fallback == [[ENV_DEFAULTS["KROKER_SPA_UPSTREAM"]]]
    acme = json.dumps(adapt({"KROKER_EDGE_TLS": "ops@example.com"}))
    assert '"email": "ops@example.com"' in acme
    pair = json.dumps(adapt({"KROKER_EDGE_TLS": "/certs/edge.crt /certs/edge.key"}))
    assert '"load_files"' in pair and "/certs/edge.crt" in pair and "/certs/edge.key" in pair


@docker_test
def test_dh03_plain_http_redirects_and_refuses_forged_host(edge_stack: EdgeStack) -> None:
    path = "/api/v1/me?project=prj_1&tab=work"
    port = edge_stack.port(80)
    status, headers, _ = fetch(http.client.HTTPConnection("127.0.0.1", port), path)
    assert status == 308
    assert headers["location"] == f"https://localhost{path}"
    assert "strict-transport-security" not in headers
    forged = fetch(http.client.HTTPConnection("127.0.0.1", port), "/", host="evil.example")
    assert forged[0] == 421 and "location" not in forged[1]


@docker_test
def test_dh04_five_surfaces_one_origin(edge_stack: EdgeStack) -> None:
    for method, path, name in ROUTE_CASES:
        status, _, body = fetch(sni_conn(edge_stack.port(443)), path, method)
        assert status == 200, (method, path, status)
        expected = {"upstream": name, "method": method, "path": path, "xfp": "https"}
        assert json.loads(body) == {**expected, "xfh": "localhost", "host": "localhost"}


@docker_test
def test_dh05_security_headers_and_no_server_header(edge_stack: EdgeStack) -> None:
    _, headers, _ = fetch(sni_conn(edge_stack.port(443)), "/")
    for name, value in HEADERS.items():
        assert headers[name.lower()] == value, name
    assert "server" not in headers


@docker_test
def test_dh06_tls12_and_tls13_handshake(edge_stack: EdgeStack) -> None:
    for version in (ssl.TLSVersion.TLSv1_2, ssl.TLSVersion.TLSv1_3):
        ctx = insecure_context()
        ctx.minimum_version = ctx.maximum_version = version
        raw = socket.create_connection(("127.0.0.1", edge_stack.port(443)), 5)
        with ctx.wrap_socket(raw, server_hostname="localhost") as tls:
            assert tls.version() == version.name.replace("_", "."), version


@docker_test
def test_dh07_event_streams_are_not_buffered(edge_stack: EdgeStack) -> None:
    for path in ("/api/v1/events", "/data/v1/sessions/ses_1/events", "/agent-gateway/events"):
        started, seen = sse_times(edge_stack.port(443), path)
        assert len(seen) == 2, path
        assert seen[0] - started < 0.6, f"{path}: the first chunk was held back"
        assert seen[1] - seen[0] >= 0.7, f"{path}: the chunks arrived together"


@docker_test
def test_dh08_loopback_health_only(edge_stack: EdgeStack) -> None:
    ok = docker("exec", edge_stack.caddy, "wget", "-S", "-O", "/dev/null", HEALTH_URL)
    assert ok.returncode == 0 and "200" in ok.stderr, ok.stderr
    other = "http://127.0.0.1:2020/other"
    miss = docker("exec", edge_stack.caddy, "wget", "-S", "-O", "/dev/null", other)
    assert "404" in miss.stderr, miss.stderr
    code = "import socket, sys; socket.create_connection((sys.argv[1], 2020), 3)"
    refused = docker("exec", edge_stack.back, "python", "-c", code, edge_stack.caddy)
    assert refused.returncode != 0 and "refused" in refused.stderr.lower(), refused.stderr


# Round B (qa-chaos): refusals and adversarial cases. C01-C02 are fast, DC01-DC08 need Docker.

import re  # noqa: E402


def test_c01_compose_edge_exposes_only_the_proxy_and_writes_no_host_path() -> None:
    need(COMPOSE_PROD)
    edge = yaml.safe_load(COMPOSE_PROD.read_text())["services"].get("edge")
    assert edge, "docker-compose.prod.yml has no edge service"
    assert edge["image"] == CADDY_IMAGE
    assert edge["ports"], "the edge publishes nothing"
    for port in edge["ports"]:
        assert "2019" not in str(port) and "2020" not in str(port), port
    for volume in edge["volumes"]:
        if isinstance(volume, dict):
            assert volume["type"] != "bind" or volume.get("read_only") is True, volume
        elif volume.startswith((".", "/", "~", "$")):
            assert volume.endswith(":ro"), f"writable host mount: {volume}"
    assert "network_mode" not in edge and "privileged" not in edge
    dev = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    assert "edge" not in dev["services"]


def test_c02_caddyfile_has_no_weakening_and_no_open_redirect() -> None:
    need(CADDYFILE)
    lines = CADDYFILE.read_text().splitlines()
    code = "\n".join(re.sub(r"(^|\s)#.*", "", line) for line in lines)
    for word in ("insecure_skip_verify", "tls1.0", "tls1.1", "handle_path"):
        assert word not in code, word
    for line in code.splitlines():
        if "redir" in line.split():
            echoed = ("{host}", "{hostport}", "{http.request.host")
            assert not any(token in line for token in echoed), line
    assert "orig_uri" in code, "traversal is not matched on the request as received"
    assert re.search(r"respond\b[^\n]*\b400\b", code), "no 400 for traversal"
    assert re.search(r"(?ms)^http://\s*\{.*?respond\b[^\n]*\b421\b", code), "no catch-all 421"


def send(
    conn: http.client.HTTPConnection, path: str, headers: Mapping[str, str] | None = None
) -> tuple:
    """Like ``fetch``, with any request headers. The path goes on the wire as written."""
    conn.request("GET", path, headers={"Host": "localhost", **(headers or {})})
    reply = conn.getresponse()
    body = reply.read()
    conn.close()
    return reply.status, {k.lower(): v for k, v in reply.getheaders()}, body


def upstream_of(stack: EdgeStack, path: str) -> tuple[int, str]:
    status, _, body = send(sni_conn(stack.port(443)), path)
    return status, json.loads(body)["upstream"] if status == 200 else ""


def refused_with(stack: EdgeStack, path: str, expected: int) -> None:
    """The edge's own refusal: the status, and the security headers on it too."""
    status, headers, body = send(sni_conn(stack.port(443)), path)
    assert status == expected, (path, status, body[:200])
    for name, value in HEADERS.items():
        assert headers.get(name.lower()) == value, (path, name)
    assert "server" not in headers


NEIGHBOURS = [
    "/api/v10/me", "/api/v1-evil", "/api/v1.json", "/ingest/v10/runs", "/ingest/v1x",
    "/data/v10/artifacts", "/data/v1x", "/agent-gateway2", "/agent-gateway-extra",
]  # fmt: skip


@docker_test
@pytest.mark.parametrize("path", NEIGHBOURS)
def test_dc01_a_neighbouring_prefix_stays_with_the_spa(edge_stack: EdgeStack, path: str) -> None:
    assert upstream_of(edge_stack, path) == (200, "spa")


TRAVERSALS = [
    "/api/v1/../../data/v1/artifacts", "/data/v1/../../api/v1/me",
    "/api/v1/..%2f..%2fdata/v1/artifacts", "/api/v1/..%2F..%2Fdata/v1/artifacts",
    "/api/v1/%2e%2e/data/v1/artifacts", "/api/v1/%2E%2E/data/v1/artifacts",
    "/api/v1/.%2e/data/v1/artifacts", "/api/v1/%2e./data/v1/artifacts",
    "/api/v1/..%5cdata/v1/artifacts", "/api/v1/..%5Cdata/v1/artifacts",
    "/api/v1/..", "/api/v1/%2e%2e",
    "/api/v1/../../healthz", "/agent-gateway/../api/v1/me", "/assets/%2e%2e/api/v1/me", "/..",
]  # fmt: skip


@docker_test
@pytest.mark.parametrize("path", TRAVERSALS)
def test_dc02_traversal_is_refused_at_the_edge(edge_stack: EdgeStack, path: str) -> None:
    refused_with(edge_stack, path, 400)


@docker_test
@pytest.mark.parametrize(
    ("path", "name"),
    [
        ("/api/v1/decisions/dec_abc.gate_plan", "api"),
        ("/assets/app.v1.2.js", "spa"),
        ("/api/v1/projects/a..b", "api"),
        ("/api/v1/projects/..a", "api"),
        ("/api/v1/projects/a..", "api"),
        ("/data/v1/artifacts/art_1.diff", "data"),
        ("/api/v1/me?next=%2Fprojects%2F..&q=..", "api"),  # the query is not the path
    ],
)
def test_dc03_dots_that_are_not_traversal_pass(edge_stack: EdgeStack, path: str, name: str) -> None:
    status, _, body = send(sni_conn(edge_stack.port(443)), path)
    assert status == 200, (path, status)
    got = json.loads(body)
    assert (got["upstream"], got["path"]) == (name, path), "routed elsewhere or rewritten"


PROBES = ["/healthz", "/healthz/", "/healthz/live", "/readyz", "/readyz/", "/readyz/db"]


@docker_test
@pytest.mark.parametrize("path", [*PROBES, "/healthz?full=1"])
def test_dc04_internal_probes_are_not_served_outside(edge_stack: EdgeStack, path: str) -> None:
    refused_with(edge_stack, path, 404)


@docker_test
@pytest.mark.parametrize(
    "path", ["/", "/api/v1/me", "/ingest/v1", "/data/v1/artifacts", "/agent-gateway/mcp"]
)
def test_dc05_forged_forwarding_headers_are_overwritten(edge_stack: EdgeStack, path: str) -> None:
    forged = {"X-Forwarded-Proto": "http", "X-Forwarded-Host": "evil.example"}
    status, _, body = send(sni_conn(edge_stack.port(443)), path, forged)
    assert status == 200, status
    got = json.loads(body)
    assert (got["xfp"], got["xfh"], got["host"]) == ("https", "localhost", "localhost")


@docker_test
@pytest.mark.parametrize("host", ["evil.example", "localhost.evil.com", "other.localhost"])
def test_dc06_a_forged_host_gets_421_on_both_listeners(edge_stack: EdgeStack, host: str) -> None:
    plain = http.client.HTTPConnection("127.0.0.1", edge_stack.port(80), timeout=5)
    for conn in (plain, sni_conn(edge_stack.port(443))):
        status, headers, _ = fetch(conn, "/api/v1/me", host=host)
        assert status == 421 and "location" not in headers, (status, headers)


@docker_test
def test_dc06_a_wrong_server_name_never_completes_a_handshake(edge_stack: EdgeStack) -> None:
    port = edge_stack.port(443)
    with socket.create_connection(("127.0.0.1", port), 5) as raw, pytest.raises(ssl.SSLError):
        insecure_context().wrap_socket(raw, server_hostname="evil.example")


@docker_test
@pytest.mark.parametrize("path", ["//evil.example/steal", "//evil.example", "/@evil.example"])
def test_dc06_the_redirect_never_leaves_the_site(edge_stack: EdgeStack, path: str) -> None:
    plain = http.client.HTTPConnection("127.0.0.1", edge_stack.port(80), timeout=5)
    status, headers, _ = fetch(plain, path)
    assert status == 308 and headers["location"].startswith("https://localhost/"), headers


@docker_test
def test_dc07_the_certificate_chain_verifies_against_the_local_ca(edge_stack: EdgeStack) -> None:
    root = "/data/caddy/pki/authorities/local/root.crt"
    pem = docker("exec", edge_stack.caddy, "cat", root, check=True).stdout
    ctx = ssl.create_default_context(cadata=pem)
    assert ctx.check_hostname and ctx.verify_mode == ssl.CERT_REQUIRED
    conn = _SniConnection("127.0.0.1", edge_stack.port(443), timeout=5, context=ctx)
    status, _, body = send(conn, "/api/v1/me")
    assert status == 200 and json.loads(body)["upstream"] == "api"


@docker_test
def test_dc07_the_admin_api_is_not_listening(edge_stack: EdgeStack) -> None:
    url = "http://127.0.0.1:2019/config/"
    reply = docker("exec", edge_stack.caddy, "wget", "-q", "-O", "-", url)
    assert reply.returncode != 0 and "refused" in reply.stderr.lower(), reply.stdout[:200]


@docker_test
@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_dc07_tls11_is_refused_by_the_server(edge_stack: EdgeStack) -> None:
    ctx = insecure_context()
    ctx.set_ciphers("DEFAULT:@SECLEVEL=0")  # so the client really offers TLS 1.1
    ctx.minimum_version = ctx.maximum_version = ssl.TLSVersion.TLSv1_1
    port = edge_stack.port(443)
    with socket.create_connection(("127.0.0.1", port), 5) as raw:
        with pytest.raises(ssl.SSLError) as err:
            ctx.wrap_socket(raw, server_hostname="localhost")
    assert "ALERT" in str(err.value), f"the client gave up by itself: {err.value}"


@docker_test
def test_dc08_a_down_upstream_is_a_prompt_bare_502(tmp_path: Path) -> None:
    need(CADDYFILE)  # before -v, or docker makes a directory of the path
    stack = EdgeStack(tmp_path)
    stack.caddy = f"{PREFIX}down-{os.getpid()}"
    STARTED.append(stack.caddy)  # the leak guard covers it too
    mount = f"{CADDYFILE}:/etc/caddy/Caddyfile:ro"
    down = ["-e", "KROKER_SERVER_UPSTREAM=127.0.0.1:1", "-p", "127.0.0.1:0:443"]
    try:
        docker("run", "-d", "--name", stack.caddy, *down, "-v", mount, CADDY_IMAGE, check=True)
        found = docker("inspect", "-f", VOLUME_MOUNTS, stack.caddy, check=True)
        VOLUMES.extend(found.stdout.split())
        healthy = ["exec", stack.caddy, "wget", "-q", "-O", "/dev/null", HEALTH_URL]
        poll(lambda: docker(*healthy).returncode == 0, "healthz", 20)

        def handshakes() -> bool:
            try:
                send(sni_conn(stack.port(443)), "/healthz")
            except (OSError, http.client.HTTPException):
                return False
            return True

        poll(handshakes, "https", 20)
        started = time.monotonic()
        status, headers, _ = send(sni_conn(stack.port(443), timeout=10), "/api/v1/me")
        assert status == 502 and time.monotonic() - started < 5, status
        assert "server" not in headers, headers
        sts = "Strict-Transport-Security"
        assert headers.get(sts.lower()) == HEADERS[sts], headers
    finally:
        docker("rm", "-f", "-v", stack.caddy)
