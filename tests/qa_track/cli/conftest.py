"""Q312 fixtures: the CLI as a subprocess, pointed at the examples stub through a relay.

The CLI (`python -m sdlc.cli`) is a subprocess. Nothing here imports `sdlc`: the QA track reads the
frozen contract, and the CLI is a user interface whose surface is read from `--help` and exercised
through its exit codes and output.

Three pieces:

- `cli_surface` runs `--help` on the top level and on each command the flows use, and records the
  text. Every discovery in this file reads that text; nothing hard-codes the server setting.
- `server_setting` parses the help for the setting that names the API origin: a value-taking flag
  or an environment variable whose name says server, API, URL or origin. Today's CLI has none, so
  it is `None`, and the flows fail on that named reason (T517 adds the setting).
- `api` is a relay on a module-scoped pair (`api_relay`): a `ThreadingHTTPServer` the CLI points at,
  which forwards every request to the examples stub (`tests/schemathesis/stub_server.py`) and
  injects `x-kroker-example` per route. The test sets the route plan (method and path template ->
  the cases served in order, the last one repeating) and reads back what was served, with its
  status. The CLI cannot send that header itself, so the relay is the only way to choose a case.

Every listener is closed at the end of its fixture: the relay's `shutdown` and `server_close`, then
the stub's `close`, which joins its thread.
"""

from __future__ import annotations

import http.client
import os
import re
import socket
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast

import pytest
import yaml

from scripts.contracts.bundle import bundle, root_for
from tests.schemathesis.stub_server import build_table, start_stub

REPO = Path(__file__).resolve().parents[3]
EXAMPLES = REPO / "api" / "examples" / "control-plane"
EXAMPLE_HEADER = "x-kroker-example"
API_PREFIX = "/api/v1"

# The placeholders tests/conftest.py sets for the in-process suite, so an import chain that reads a
# provider key at construction time does not fail the CLI at startup. PYTHON_DOTENV_DISABLED keeps
# an operator's repo-root .env out of the child (the 026 T026 rider).
CHILD_PLACEHOLDERS = {
    "PYTHON_DOTENV_DISABLED": "1",
    "ANTHROPIC_API_KEY": "test-dummy",
    "OPENAI_API_KEY": "test-dummy",
    "EXA_API_KEY": "test-dummy",
    "ZAI_API_KEY": "test-dummy",
}

# Commands whose --help the discovery reads. The top level names the commands; the rest name the
# flags a flow would pass. `doctor` diagnoses the environment, so it may name the setting too.
HELP_COMMANDS: tuple[tuple[str, ...], ...] = (
    (),
    ("doctor",),
    ("start",),
    ("inbox",),
    ("answer",),
    ("status",),
    ("benchmark",),
    ("benchmark", "run"),
    ("benchmark", "score"),
)

_FLAG = re.compile(r"(?<![\w-])(--[a-z][a-z0-9-]*)(?:[ =]([A-Z][A-Z0-9_]*)\b)?")
_ENV = re.compile(r"\b([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)\b")
# A whole hyphen-separated word of a flag names the server: `--database PATH` and `--rapid N` do not
# match on a substring of their words, and `--base-url` does match on `base` and `url`.
_SERVER_WORDS = frozenset({"server", "api", "url", "origin", "endpoint", "host", "base"})
_SERVER_ENV = re.compile(r"(URL|ORIGIN|SERVER|ENDPOINT|HOST)$")
# Provider and tool variables that happen to end in URL or HOST are not the CLI's API origin.
_PROVIDER_ENV = re.compile(r"^(ANTHROPIC|OPENAI|ZAI|EXA|GITHUB|GH|OTEL|LOGFIRE|AWS|GOOGLE)_")
# Variables an operator may export that would steer the child elsewhere, or hold a real credential.
# They are dropped from the child env; the placeholders and the discovered setting are added back.
_AMBIENT = re.compile(
    r"(URL|ORIGIN|SERVER|ENDPOINT|HOST|ADDRESS|API_KEY|TOKEN)$|^(TEMPORAL_|SDLC_|KROKER_)"
)
_CHOICES = re.compile(r"\{([^{}]+)\}")

_HOP = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailers",
        "transfer-encoding",
        "upgrade",
        "host",
        "content-length",
    }
)


def build_env(
    graph_store: Path, overrides: Mapping[str, str | None] | None = None
) -> dict[str, str]:
    """The child env: this process's environment minus anything that would steer the CLI to a server
    or carry a credential, the placeholders, the graph store contained under `graph_store` (so a run
    the CLI starts lands in the test's directory), then the overrides. A `None` override removes the
    variable, so a flow can prove a variable changes nothing by running with and without it."""
    env = {name: value for name, value in os.environ.items() if not _AMBIENT.search(name)}
    env.update(CHILD_PLACEHOLDERS)
    env["SDLC_GRAPH_STORE"] = str(graph_store)
    for name, value in (overrides or {}).items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return env


def _choices(text: str) -> tuple[str, ...]:
    """The command names inside the first `{a,b,c}` of a usage line, or `()` when there is none."""
    match = _CHOICES.search(text)
    if match is None:
        return ()
    return tuple(part for part in re.sub(r"\s+", "", match.group(1)).split(",") if part)


def _template_regex(template: str) -> re.Pattern[str]:
    """A contract path template (`/runs/{run_id}/steer`) as a regex over the request path, with the
    `/api/v1` base the stub's routes carry optional."""
    pieces = re.split(r"\{[^}]+\}", template)
    body = "[^/]+".join(re.escape(piece) for piece in pieces)
    return re.compile(rf"^(?:{re.escape(API_PREFIX)})?{body}$")


@dataclass(frozen=True)
class Served:
    """One request the relay answered: what the CLI sent, what case the relay injected (`None`
    means no header, so the stub answers `ok`), and the status the stub returned."""

    method: str
    path: str
    case: str | None
    status: int

    def is_(self, method: str, template: str) -> bool:
        return self.method == method and _template_regex(template).match(self.path) is not None


@dataclass
class _Rule:
    method: str
    pattern: re.Pattern[str]
    cases: tuple[str, ...]
    hits: int = 0


class Relay(ThreadingHTTPServer):
    """Forwards to the stub on `stub_port`, injecting `x-kroker-example` from the route plan."""

    daemon_threads = True

    def __init__(self, stub_port: int) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.stub_port = stub_port
        self._lock = threading.Lock()
        self._rules: list[_Rule] = []
        self._served: list[Served] = []

    @property
    def origin(self) -> str:
        """The origin the CLI is pointed at: scheme, loopback host and the relay's port."""
        return f"http://127.0.0.1:{self.server_address[1]}"

    def set_routes(self, *routes: tuple[str, str, tuple[str, ...]]) -> None:
        """Replace the route plan: each `(method, path template, cases)` answers its cases in order,
        the last one repeating. A request no route matches is answered by the stub's `ok`."""
        for _, _, cases in routes:
            assert cases, "a route needs at least one case"
        with self._lock:
            self._rules = [
                _Rule(method, _template_regex(template), tuple(cases))
                for method, template, cases in routes
            ]

    def reset(self) -> None:
        with self._lock:
            self._rules = []
            self._served = []

    def served(self) -> tuple[Served, ...]:
        with self._lock:
            return tuple(self._served)

    def _pick(self, method: str, path: str) -> str | None:
        with self._lock:
            for rule in self._rules:
                if rule.method == method and rule.pattern.match(path) is not None:
                    case = rule.cases[min(rule.hits, len(rule.cases) - 1)]
                    rule.hits += 1
                    return case
        return None

    def _record(self, entry: Served) -> None:
        with self._lock:
            self._served.append(entry)


class _Handler(BaseHTTPRequestHandler):
    def _relay(self) -> None:
        relay = cast(Relay, self.server)
        path = self.path.split("?", 1)[0]
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        case = relay._pick(self.command, path)
        headers = {
            name: value
            for name, value in self.headers.items()
            if name.lower() not in _HOP and name.lower() != EXAMPLE_HEADER
        }
        if case is not None:
            headers[EXAMPLE_HEADER] = case
        if body:
            headers["Content-Length"] = str(len(body))
        try:
            conn = http.client.HTTPConnection("127.0.0.1", relay.stub_port, timeout=10)
            conn.request(self.command, self.path, body=body or None, headers=headers)
            upstream = conn.getresponse()
            data = upstream.read()
            status = upstream.status
            reply_headers = [
                (name, value) for name, value in upstream.getheaders() if name.lower() not in _HOP
            ]
            conn.close()
        except OSError as error:
            data = f"relay: the examples stub did not answer: {error}".encode()
            status = 502
            reply_headers = [("Content-Type", "text/plain")]
        relay._record(Served(self.command, path, case, status))
        self.send_response(status)
        for name, value in reply_headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = _relay
    do_POST = _relay
    do_PUT = _relay
    do_PATCH = _relay
    do_DELETE = _relay

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - base signature
        return


@pytest.fixture(scope="module")
def api_relay(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Relay]:
    """The stub on the control-plane bundle, behind one relay. One pair per module: a test that
    needs a route plan sets it through `api`, which resets the plan around every test."""
    directory = tmp_path_factory.mktemp("cli-flows-contract")
    output = directory / "control-plane.yaml"
    bundle(root_for("control-plane"), output)
    document = yaml.safe_load(output.read_text(encoding="utf-8"))
    stub = start_stub(build_table(document, EXAMPLES))
    try:
        relay = Relay(stub.port)
    except BaseException:
        stub.close()
        raise
    thread = threading.Thread(
        target=relay.serve_forever,
        kwargs={"poll_interval": 0.05},
        name="cli-flows-relay",
        daemon=True,
    )
    thread.start()
    try:
        yield relay
    finally:
        relay.shutdown()
        relay.server_close()
        thread.join()
        stub.close()


def _accepting(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            return True
    except OSError:
        return False


@pytest.fixture
def api(api_relay: Relay) -> Iterator[Relay]:
    """The relay with a clean route plan. A relay or stub that is down fails here by name, so a
    flow never reports it as the CLI's own timeout or refusal."""
    if not _accepting(api_relay.server_address[1]):
        pytest.fail(
            f"the relay at {api_relay.origin} is not accepting connections; the CLI cannot reach "
            "the examples stub through it"
        )
    if not _accepting(api_relay.stub_port):
        pytest.fail(
            f"the examples stub on port {api_relay.stub_port} is not accepting connections; the "
            "relay would answer 502 for every request"
        )
    api_relay.reset()
    yield api_relay
    api_relay.reset()


@dataclass(frozen=True)
class CliSurface:
    """The text of each `--help` the discovery read, keyed by command path (`()` = top level)."""

    helps: Mapping[tuple[str, ...], str]

    @property
    def commands(self) -> tuple[str, ...]:
        return _choices(self.helps[()])

    def sub_commands(self, command: str) -> tuple[str, ...]:
        text = self.helps.get((command,), "")
        return _choices(text)

    def has_verb(self, verb: tuple[str, ...]) -> bool:
        """Whether the CLI names this command, or this command under a group (`benchmark score`)."""
        if verb[0] not in self.commands:
            return False
        if len(verb) == 1:
            return True
        return verb[1] in self.sub_commands(verb[0])

    def checked(self) -> str:
        return ", ".join("top level" if not key else " ".join(key) for key in self.helps)

    def no_server_reason(self) -> str:
        return (
            "the CLI's --help names no server setting: no value-taking flag or environment "
            f"variable naming the API origin appears in the help of: {self.checked()}. "
            "The CLI predates P7 and has no API client, so the flows have no origin to point "
            "at the stub. T517 adds the setting; Q904 records this as waiting-on-T517."
        )


@dataclass(frozen=True)
class ServerSetting:
    """The setting the help names for the API origin: a flag (value-taking) or an env variable,
    and where the help that named it was read (`top` or a command path)."""

    kind: str
    name: str
    where: str

    def apply(self, argv: Sequence[str], origin: str) -> tuple[list[str], dict[str, str]]:
        """The argv and the env overrides that point the CLI at `origin`. A top-level flag goes
        before the command; a command's flag goes after it."""
        if self.kind == "env":
            return list(argv), {self.name: origin}
        if self.where == "top":
            return [self.name, origin, *argv], {}
        return [*argv, self.name, origin], {}


def _names_server(flag: str) -> bool:
    return not _SERVER_WORDS.isdisjoint(flag.lstrip("-").lower().split("-"))


def discover_server_setting(helps: Mapping[tuple[str, ...], str]) -> ServerSetting | None:
    """The one setting the help names for the API origin. The same setting printed by several
    helps is one setting; the first help that names it (the top level, then the commands in
    `HELP_COMMANDS` order) gives where it is applied. Two different names are a failure, loudly."""
    found: dict[tuple[str, str], str] = {}
    for key, text in helps.items():
        where = "top" if not key else " ".join(key)
        for flag, metavar in _FLAG.findall(text):
            if metavar and flag != "--help" and _names_server(flag):
                found.setdefault(("flag", flag), where)
        for name in _ENV.findall(text):
            if (
                _SERVER_ENV.search(name)
                and not name.startswith("TEMPORAL_")
                and not _PROVIDER_ENV.match(name)
            ):
                found.setdefault(("env", name), where)
    if not found:
        return None
    if len(found) > 1:
        raise AssertionError(
            f"more than one server setting in the CLI's help, so the flows cannot tell which "
            f"points at the API origin: {sorted(found)}"
        )
    (kind, name), where = next(iter(found.items()))
    return ServerSetting(kind, name, where)


@pytest.fixture(scope="session")
def cli_surface(tmp_path_factory: pytest.TempPathFactory) -> CliSurface:
    graph_store = tmp_path_factory.mktemp("cli-help-graphs")
    helps: dict[tuple[str, ...], str] = {}
    for command in HELP_COMMANDS:
        completed = subprocess.run(
            [sys.executable, "-m", "sdlc.cli", *command, "--help"],
            cwd=REPO,
            env=build_env(graph_store),
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=180,
            check=False,
        )
        text = completed.stdout + completed.stderr
        if completed.returncode != 0 and "usage:" not in text:
            pytest.fail(
                f"`python -m sdlc.cli {' '.join(command)} --help` did not print help "
                f"(exit {completed.returncode}): {text[-400:]}"
            )
        helps[command] = completed.stdout
    surface = CliSurface(helps)
    if "usage:" not in helps[()]:
        pytest.fail(f"the top-level --help printed no usage line: {helps[()][:400]}")
    return surface


@pytest.fixture(scope="session")
def server_setting(cli_surface: CliSurface) -> ServerSetting | None:
    return discover_server_setting(cli_surface.helps)


@pytest.fixture
def cli_env(tmp_path: Path) -> Callable[[Mapping[str, str | None] | None], dict[str, str]]:
    def make(overrides: Mapping[str, str | None] | None = None) -> dict[str, str]:
        return build_env(tmp_path / "graphs", overrides)

    return make


@pytest.fixture
def run_cli() -> Callable[[Sequence[str], Mapping[str, str]], subprocess.CompletedProcess[str]]:
    def run(argv: Sequence[str], env: Mapping[str, str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "sdlc.cli", *argv],
            cwd=REPO,
            env=dict(env),
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=180,
            check=False,
        )

    return run


@pytest.fixture
def dead_origin() -> str:
    """An origin with nothing listening: a port bound and released, so connecting is refused."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    return f"http://127.0.0.1:{port}"
