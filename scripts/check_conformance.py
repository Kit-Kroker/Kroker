"""Conformance in one command (027 T425): do the services answer the contract?

Usage: ``python scripts/check_conformance.py [--emit <dir> | --live <url>]``

With no option: each service's emitted document is compared with its contract (T404, without the
pending operations), then both services are started on loopback and the schemathesis harness runs
against them, plane by plane. ``--emit`` writes the three emitted documents and does nothing else.
``--live`` runs schemathesis alone against a stack at one edge origin, with a bearer credential per
plane (``KROKER_CONFORMANCE_TOKEN_<PLANE>``) and the stack's own CA (``KROKER_CONFORMANCE_CA``).

A plane whose every operation is pending has nothing to exercise, and says so.

Once a plane has an implemented operation, the API server needs the control store: the run takes
``KROKER_CONTROL_DSN`` (a migrated database, used as given), else it starts a throwaway Postgres in
Docker, applies ``docs/data-model/control.sql`` and removes it on the way out. The data-plane
gateway is never given that credential.

Exit status: 0, all held; 1, a difference or a schemathesis failure; 2, a step could not run.
Every plane is checked even after one fails.
"""

from __future__ import annotations

import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Iterator, Sequence
from contextlib import contextmanager, nullcontext
from pathlib import Path
from urllib.parse import urlsplit

import psycopg
import yaml

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.contracts.bundle import PLANES, REDOCLY_CLI, BundleError, bundle

REPO = Path(__file__).resolve().parents[1]
USAGE = "usage: check_conformance.py [--emit <dir> | --live <url>]"
PENDING = REPO / "tests" / "conformance" / "pending_operations.yaml"
HARNESS = "tests/schemathesis/test_schemathesis.py"
SERVICE = {
    "control-plane": "kroker_server",
    "data-plane": "kroker_gateway",
    "ingest": "kroker_server",
}
SETTINGS = {
    "kroker_server": "kroker_server.settings.dev",
    "kroker_gateway": "kroker_gateway.settings",
}
METHODS = ("get", "put", "post", "delete", "patch", "head", "options", "trace")
READY_SECONDS = 60
STEP_SECONDS = 600
PG_IMAGE = "postgres:16.16"
NO_DATABASE = (
    "an operation is implemented, so the run needs the control store: make docker usable, or set "
    "KROKER_CONTROL_DSN to a migrated control database"
)


class StepError(RuntimeError):
    """A step could not run; the message is what is printed."""


def _environment(module: str | None = None) -> dict[str, str]:
    """The caller's environment without anything that would steer a service or the harness."""
    held = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("KROKER_CONTRACT_", "KROKER_CONFORMANCE_", "DJANGO_"))
        and key not in ("KROKER_ALLOWED_HOSTS", "KROKER_CONTROL_DSN")
    }
    held["PYTHONPATH"] = str(REPO / "src")
    held["KROKER_PROFILE"] = "dev"
    if module is not None:
        held["DJANGO_SETTINGS_MODULE"] = SETTINGS[module]
    return held


def _last_line(text: str) -> str:
    lines = text.strip().splitlines()
    return lines[-1] if lines else "no output"


def emit(plane: str) -> str:
    """The plane's emitted document, as the owning service writes it."""
    module = SERVICE[plane]
    code = (
        "import django, json, sys\n"
        "django.setup()\n"
        f"from {module}.openapi import emit\n"
        f"json.dump(emit({plane!r}), sys.stdout)\n"
    )
    try:
        done = subprocess.run(
            [sys.executable, "-c", code],
            cwd=REPO,
            env=_environment(module),
            capture_output=True,
            text=True,
            check=False,
            timeout=STEP_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise StepError(f"{module} could not emit {plane}: {error}") from error
    if done.returncode != 0:
        raise StepError(f"{module} could not emit {plane}: {_last_line(done.stderr)}")
    return done.stdout


def _write(directory: Path, name: str, text: str) -> None:
    """Write through a temporary file: a link standing at `name` is replaced, never followed."""
    descriptor, temporary = tempfile.mkstemp(dir=directory, prefix=f".{name}.")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as held:
            held.write(text)
        os.chmod(temporary, 0o644)
        os.replace(temporary, directory / name)
    finally:
        Path(temporary).unlink(missing_ok=True)


def emit_into(directory: Path) -> int:
    try:
        documents = {plane: emit(plane) for plane in PLANES}
        directory.mkdir(parents=True, exist_ok=True)
        for plane, document in documents.items():
            _write(directory, f"{plane}.json", document)
    except (StepError, OSError) as error:
        print(f"check conformance: error: {error}", file=sys.stderr)
        return 2
    print(f"conformance: the emitted documents are in {directory}")
    return 0


def compare(plane: str, held: Path) -> int:
    """The emitted document of `plane` against its contract (T404)."""
    document = held / f"{plane}.json"
    document.write_text(emit(plane), encoding="utf-8")
    command = [sys.executable, str(REPO / "scripts" / "contracts" / "diff_emitted.py")]
    done = subprocess.run(
        [*command, str(document), plane, "--pending", str(PENDING)],
        cwd=REPO,
        env=_environment(),
        capture_output=True,
        text=True,
        check=False,
        timeout=STEP_SECONDS,
    )
    if done.returncode == 0:
        print(done.stdout.rstrip())
        return 0
    print(f"conformance {plane}: the emitted document was not shown to match the contract")
    print(done.stderr.rstrip(), file=sys.stderr)
    return 1 if done.returncode == 1 else 2


def install() -> None:
    """The pinned Node tools (the bundler), where a checkout does not have them yet. A tree that
    has them is left alone: ``npm ci`` removes ``node_modules`` before it installs."""
    if REDOCLY_CLI.is_file():
        return
    try:
        done = subprocess.run(["npm", "ci"], cwd=REPO, check=False, capture_output=True, text=True)
    except OSError as error:
        raise StepError(f"could not run npm ci: {error}") from error
    if done.returncode != 0:
        raise StepError(f"npm ci failed: {_last_line(done.stderr)}")


def has_implemented(plane: str, held: Path) -> bool:
    """Whether the contract has an operation of `plane` that the pending list does not name."""
    try:
        bundled = bundle(REPO / "api" / plane / "openapi.yaml", held / f"{plane}.yaml")
        contract = yaml.safe_load(bundled.read_text(encoding="utf-8"))
        pending = set(yaml.safe_load(PENDING.read_text(encoding="utf-8"))[plane])
    except (BundleError, OSError, yaml.YAMLError, KeyError, TypeError) as error:
        said = f"could not read the {plane} contract and its pending list: {error}"
        raise StepError(said) from error
    return any(
        operation.get("operationId") not in pending
        for item in contract.get("paths", {}).values()
        for method, operation in item.items()
        if method in METHODS
    )


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _wait_ready(module: str, origin: str, process: subprocess.Popen, log: Path) -> None:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + READY_SECONDS
    while time.monotonic() < deadline:
        if process.poll() is not None:
            said = _last_line(log.read_text(encoding="utf-8", errors="replace"))
            raise StepError(f"{module} did not start: {said}")
        try:
            with opener.open(f"{origin}/healthz", timeout=2) as answer:
                if answer.status == 200:
                    return
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(0.2)
    raise StepError(f"{module} was not ready within {READY_SECONDS}s")


def _stop(process: subprocess.Popen) -> None:
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def _docker(
    *args: str, env: dict[str, str] | None = None, detached: bool = False
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=STEP_SECONDS,
        start_new_session=detached,  # a second Ctrl-C does not reach a clean-up in progress
    )


def _migrate(name: str, dsn: str) -> None:
    """Wait for the server over TCP (its first start listens on the socket alone), then apply the
    control store's DDL."""
    deadline = time.monotonic() + READY_SECONDS
    while _docker("exec", name, "pg_isready", "-h", "127.0.0.1", "-U", "postgres").returncode:
        if time.monotonic() > deadline:
            raise StepError(f"the throwaway Postgres was not ready within {READY_SECONDS}s")
        time.sleep(0.5)
    ddl = (REPO / "docs" / "data-model" / "control.sql").read_text(encoding="utf-8")
    try:
        with psycopg.connect(dsn, autocommit=True, connect_timeout=10) as connection:
            connection.execute(ddl)
    except psycopg.Error as error:
        raise StepError(f"could not apply control.sql: {_last_line(str(error))}") from error


@contextmanager
def database() -> Iterator[str]:
    """The control store for the length of the block: the caller's, or a throwaway Postgres."""
    given = os.environ.get("KROKER_CONTROL_DSN", "").strip()
    if given:
        print("conformance database: KROKER_CONTROL_DSN")
        yield given
        return
    if shutil.which("docker") is None:
        raise StepError(f"docker is not on PATH; {NO_DATABASE}")
    name = f"kroker-conformance-pg-{os.getpid()}-{secrets.token_hex(4)}"
    password = secrets.token_urlsafe(24)
    try:
        started = _docker(
            "run", "-d", "--name", name, "-e", "POSTGRES_PASSWORD", "-p", "127.0.0.1:0:5432",
            PG_IMAGE,
            env={**os.environ, "POSTGRES_PASSWORD": password},  # by name, never on the line
        )  # fmt: skip
        if started.returncode != 0:
            raise StepError(f"docker run failed: {_last_line(started.stderr)}; {NO_DATABASE}")
        published = _docker("port", name, "5432").stdout.split()
        if not published:
            raise StepError("the throwaway Postgres published no port")
        port = published[0].rsplit(":", 1)[1]
        dsn = f"postgresql://postgres:{password}@127.0.0.1:{port}/postgres"
        _migrate(name, dsn)
        print(f"conformance database: throwaway {PG_IMAGE}")
        yield dsn
    finally:
        removed = _docker("rm", "-f", "-v", name, detached=True)
        if removed.returncode != 0 and "No such container" not in removed.stderr:
            said = f"could not remove the container {name}: {_last_line(removed.stderr)}"
            print(f"check conformance: warning: {said}", file=sys.stderr)


@contextmanager
def service(module: str, held: Path, dsn: str = "") -> Iterator[str]:
    """`module` served by uvicorn on a loopback port for the length of the block: its origin."""
    port = _free_port()
    log = held / f"{module}.log"
    command = [sys.executable, "-m", "uvicorn", f"{module}.asgi:application"]
    with log.open("w", encoding="utf-8") as sink:
        process = subprocess.Popen(
            [*command, "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
            cwd=REPO,
            env={**_environment(module), **({"KROKER_CONTROL_DSN": dsn} if dsn else {})},
            stdout=sink,
            stderr=subprocess.STDOUT,
        )
        try:
            origin = f"http://127.0.0.1:{port}"
            _wait_ready(module, origin, process, log)
            yield origin
        finally:
            _stop(process)


def exercise(plane: str, origin: str, held: Path, *, token: str = "", ca: str = "") -> int:
    """The schemathesis harness against `origin`, the pending operations left out."""
    environment = _environment()
    environment["KROKER_CONTRACT_BASE_URL"] = origin
    environment["KROKER_CONTRACT_PLANE"] = plane
    environment["KROKER_CONTRACT_PENDING"] = str(PENDING)
    if token:
        environment["KROKER_CONTRACT_TOKEN"] = token
    if ca:
        environment["KROKER_CONTRACT_CA"] = ca
    # --noconftest: the harness needs no fixture of this repository, and its run must not depend
    # on what a conftest imports.
    command = [sys.executable, "-m", "pytest", HARNESS, "--noconftest", "-o", "addopts=", "-q"]
    done = subprocess.run(
        [*command, "-p", "no:cacheprovider", f"--basetemp={held / ('harness-' + plane)}"],
        cwd=REPO,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=STEP_SECONDS,
    )
    if done.returncode == 0:
        print(f"conformance {plane}: schemathesis passed")
        return 0
    report = done.stdout + done.stderr
    if token:
        report = report.replace(token, "<credential>")
    print(f"conformance {plane}: schemathesis failed")
    print(report[-6000:], file=sys.stderr)
    return 1 if done.returncode == 1 else 2


def _nothing_to_run(plane: str) -> None:
    print(f"conformance {plane}: every operation is pending")


def local(held: Path) -> int:
    statuses = [0]
    for plane in PLANES:
        try:
            statuses.append(compare(plane, held))
        except (StepError, OSError, subprocess.TimeoutExpired) as error:
            print(f"conformance {plane}: could not compare")
            print(f"check conformance: error: {error}", file=sys.stderr)
            statuses.append(2)
    implemented: set[str] = set()
    for plane in PLANES:
        try:
            if has_implemented(plane, held):
                implemented.add(plane)
        except StepError as error:
            print(f"check conformance: error: {error}", file=sys.stderr)
            statuses.append(2)
    try:
        with database() if implemented else nullcontext("") as dsn:
            for module in SETTINGS:
                statuses.append(serve(module, implemented, held, dsn))
    except (StepError, OSError, subprocess.TimeoutExpired) as error:
        print(f"check conformance: error: {error}", file=sys.stderr)
        statuses.append(2)
    return max(statuses)


def serve(module: str, implemented: set[str], held: Path, dsn: str) -> int:
    """Start `module` and run the harness over its planes that have something to run."""
    statuses = [0]
    planes = [plane for plane in PLANES if SERVICE[plane] == module]
    try:
        # the control store's credential is the API server's alone, never the data plane's
        with service(module, held, dsn if module == "kroker_server" else "") as origin:
            for plane in planes:
                if plane in implemented:
                    statuses.append(exercise(plane, origin, held))
                else:
                    _nothing_to_run(plane)
    except (StepError, OSError, subprocess.TimeoutExpired) as error:
        print(f"check conformance: error: {error}", file=sys.stderr)
        statuses.append(2)
    return max(statuses)


def live(origin: str, held: Path) -> int:
    statuses = [0]
    ca = os.environ.get("KROKER_CONFORMANCE_CA", "")
    for plane in PLANES:
        variable = "KROKER_CONFORMANCE_TOKEN_" + plane.upper().replace("-", "_")
        try:
            if not has_implemented(plane, held):
                _nothing_to_run(plane)
                continue
            token = os.environ.get(variable, "").strip()
            if not token:
                raise StepError(f"{variable} is not set: the {plane} plane needs a credential")
            if ca and not Path(ca).is_file():
                raise StepError(f"KROKER_CONFORMANCE_CA names no file: {ca}")
            statuses.append(exercise(plane, origin, held, token=token, ca=ca))
        except (StepError, OSError, subprocess.TimeoutExpired) as error:
            print(f"check conformance: error: {error}", file=sys.stderr)
            statuses.append(2)
    return max(statuses)


def _arguments(argv: Sequence[str]) -> tuple[str, str] | None:
    """``("", "")``, ``("--emit", dir)`` or ``("--live", url)``; None for anything else."""
    if not argv:
        return "", ""
    if len(argv) != 2 or argv[0] not in ("--emit", "--live"):
        return None
    option, value = argv
    if not value or value.startswith("-"):
        return None
    if option == "--live":
        url = urlsplit(value)
        if url.scheme not in ("http", "https") or not url.hostname or "@" in url.netloc:
            return None
    return option, value


def _interrupted(signum: int, frame: object) -> None:
    # once: a second signal would cut the clean-up that the first one started
    for each in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(each, signal.SIG_IGN)
    raise SystemExit(2)  # unwinds, so every service is stopped and the database removed


def main(argv: Sequence[str] | None = None) -> int:
    given = _arguments(sys.argv[1:] if argv is None else argv)
    if given is None:
        print(USAGE, file=sys.stderr)  # the arguments are not echoed: a URL can carry a password
        return 2
    option, value = given
    if option == "--emit":
        return emit_into(Path(value))
    for each in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(each, _interrupted)
    with tempfile.TemporaryDirectory(prefix="kroker-conformance-") as scratch:
        held = Path(scratch)
        try:
            install()
        except StepError as error:
            print(f"check conformance: error: {error}", file=sys.stderr)
            return 2
        status = local(held) if not option else live(value.rstrip("/"), held)
    if status == 0:
        print("check conformance ok")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
