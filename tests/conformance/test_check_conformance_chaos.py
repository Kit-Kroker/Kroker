"""027 T425: `python scripts/check_conformance.py` under chaos - what the one command must survive.

The contract is the command's observable behaviour, so the rows run the script as a process and
read its exit code, its streams, the requests a loopback stub served, and the process group it
leaves behind. Nothing here imports the script. No network: every server is on 127.0.0.1, and the
live rows never reach an address that is not ours. The rows that run the checkout's default run
start the control plane, which needs a control store, so they are docker-marked.

Every row runs a control first that must pass, so a row cannot be green for the wrong reason: while
`scripts/check_conformance.py` is missing, each control fails and the row is RED. Message shapes
the contract does not fix are assumptions; each is marked where it appears.
"""

import http.server
import json
import os
import shutil
import signal
import ssl
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml
from emit_kit import PLANES, all_pending, emitted

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "check_conformance.py"
PENDING = REPO / "tests" / "conformance" / "pending_operations.yaml"
UNREACHABLE = "http://127.0.0.1:9"
# A DSN nothing answers: no row of x01 is about the database, so none is provisioned for it.
INJECTED = "postgresql://conformance@127.0.0.1:9/kroker_control"
TOKEN = "t425-bearer-token-value"
CREDENTIAL = {"KROKER_CONFORMANCE_TOKEN_INGEST": TOKEN}
IGNORE = shutil.ignore_patterns(
    "__pycache__", "node_modules", ".pytest_cache", ".workspace", ".git"
)
PROBES = '''"""Probes, replaced for a chaos row."""

import asyncio

from django.http import HttpRequest, HttpResponse


async def healthz(request: HttpRequest) -> HttpResponse:
    {body}


async def readyz(request: HttpRequest) -> HttpResponse:
    return HttpResponse(status=200)
'''
HEALTHY_BODY = "return HttpResponse(status=200)"
BROKEN_EMITTER = 'def emit(plane: str):\n    raise RuntimeError("the emitter is broken")\n'


@dataclass
class Run:
    code: int
    out: str
    err: str
    group_alive: bool


# --- helpers -----------------------------------------------------------------------------------


def _clean_env() -> dict[str, str]:
    """The caller's environment without conformance and harness variables; rows set their own."""
    return {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("KROKER_CONFORMANCE_", "KROKER_CONTRACT_"))
    }


def _members(group: int) -> list[int]:
    """The live processes of a process group (Linux /proc); a left-over service is a member."""
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            fields = (entry / "stat").read_text(encoding="utf-8").rsplit(")", 1)[1].split()
        except OSError:
            continue
        if int(fields[2]) == group:  # fields: state, ppid, pgrp, ...
            found.append(int(entry.name))
    return found


def _kill_group(group: int) -> None:
    """Kill whatever the group still holds, so a failing row leaves no process behind."""
    try:
        os.killpg(group, signal.SIGKILL)
    except ProcessLookupError:
        pass


def script(*args: str, tree: Path = REPO, cwd: Path | None = None, env=None, timeout=900) -> Run:
    """`scripts/check_conformance.py` of `tree` run with `args`, as the leader of its own group."""
    environment = _clean_env()
    environment.update(env or {})
    process = subprocess.Popen(
        [sys.executable, str(tree / "scripts" / "check_conformance.py"), *args],
        cwd=cwd or tree,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        out, err = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_group(process.pid)
        process.communicate()
        pytest.fail(f"check_conformance ran past {timeout}s and was killed")
    alive = bool(_members(process.pid))
    _kill_group(process.pid)  # a row never leaves a service running past its own end
    return Run(process.returncode, out, err, alive)


def tree(tmp_path: Path) -> Path:
    """A copy of the checkout to break or re-pin, so the worktree is never touched."""
    root = tmp_path / "tree"
    root.mkdir(parents=True)
    for name in ("scripts", "api", "src", "tests"):
        shutil.copytree(REPO / name, root / name, ignore=IGNORE)
    shutil.copy2(REPO / "pyproject.toml", root / "pyproject.toml")
    # The control store's DDL: a copy that provisions a database reads it from the copy.
    shutil.copytree(REPO / "docs" / "data-model", root / "docs" / "data-model", ignore=IGNORE)
    # The installed tools and the oasdiff binary cache, linked rather than copied: bundling and
    # oasdiff run from the copy with no network.
    for name in ("node_modules", ".cache"):
        if (REPO / name).exists():
            (root / name).symlink_to(REPO / name, target_is_directory=True)
    return root


def ingest_tree(tmp_path: Path) -> Path:
    """A copy with one ingest operation implemented: that plane is the one that gets exercised.

    The control plane is all pending in the copy (its own operations are implemented on the
    checkout), so the plane under test is the only one with something to run."""
    root = tree(tmp_path)
    path = root / "tests" / "conformance" / "pending_operations.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["ingest"].pop(0)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    all_pending(root, "control-plane")
    return root


def _emit_control(tmp_path: Path) -> None:
    """A valid `--emit` into a new directory: the option works, so the rows below mean something."""
    control = script("--emit", str(tmp_path / "control-out"), cwd=tmp_path)
    assert control.code == 0, (control.out, control.err)
    for plane in PLANES:
        assert (tmp_path / "control-out" / f"{plane}.json").is_file(), plane


class Stub:
    """A loopback server that answers every request with 500 and counts the requests it served.

    With a certificate it serves TLS; the handshake is done on the first read, so a client that
    refuses the certificate gets no request counted."""

    def __init__(self, cert: Path | None = None, key: Path | None = None):
        self.served = 0
        self._lock = threading.Lock()
        stub = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def _answer(self):
                with stub._lock:
                    stub.served += 1
                length = int(self.headers.get("Content-Length") or 0)
                if length:
                    self.rfile.read(length)
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

            do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _answer

            def log_message(self, format, *args):  # noqa: A002 - the base class's signature
                pass

        self._httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._httpd.daemon_threads = True
        self._scheme = "http"
        if cert is not None:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert, key)
            self._httpd.socket = context.wrap_socket(
                self._httpd.socket, server_side=True, do_handshake_on_connect=False
            )
            self._scheme = "https"
        self._port = self._httpd.server_address[1]
        threading.Thread(target=self._httpd.serve_forever, daemon=True).start()

    @property
    def origin(self) -> str:
        return f"{self._scheme}://127.0.0.1:{self._port}"

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._httpd.shutdown()
        self._httpd.server_close()


@pytest.fixture(scope="session")
def pki(tmp_path_factory) -> dict[str, Path]:
    """Two self-signed certificates for 127.0.0.1: the stub's, and one vouching for nothing."""
    base = tmp_path_factory.mktemp("pki")
    found = {}
    for name in ("stub", "other"):
        cert, key = base / f"{name}.pem", base / f"{name}.key"
        subprocess.run(
            [
                "openssl", "req", "-x509", "-newkey", "ec",
                "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
                "-keyout", str(key), "-out", str(cert), "-days", "1",
                "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1",
            ],
            check=True,
            capture_output=True,
        )  # fmt: skip
        found[name], found[f"{name}-key"] = cert, key
    return found


@pytest.fixture(scope="module")
def healthy_default() -> Run:
    """The default run on the checkout, unbroken: the control for the rows that break a service."""
    return script()


# --- o: bad options are exit 2 before anything runs --------------------------------------------

BAD_OPTIONS = [
    pytest.param(["--emit", ""], id="emit-empty-value"),
    pytest.param(["--live", ""], id="live-empty-value"),
    pytest.param(["--emit", "--live", UNREACHABLE], id="emit-takes-an-option-as-its-value"),
    pytest.param([f"--live={UNREACHABLE}"], id="equals-spelling-is-unknown"),
    pytest.param(["--live", UNREACHABLE, "--live"], id="live-without-a-value-last"),
    pytest.param(["--emit", "OUT", "stray"], id="stray-word-after-emit"),
    pytest.param(["-x"], id="short-unknown-option"),
]


@pytest.mark.parametrize("args", BAD_OPTIONS)
def test_o01_a_bad_option_is_exit_2_with_no_traceback_and_writes_nothing(args, tmp_path):
    _emit_control(tmp_path)
    target = tmp_path / "OUT"
    result = script(*[str(target) if arg == "OUT" else arg for arg in args], cwd=tmp_path)
    assert (result.code, result.out) == (2, ""), (result.code, result.out, result.err)
    assert "Traceback" not in result.err, result.err
    assert not target.exists()
    assert not result.group_alive


def test_o02_a_url_with_userinfo_is_refused_before_any_request_and_its_password_is_not_printed(
    tmp_path,
):
    secret = "pw-t425-userinfo"
    root = ingest_tree(tmp_path)
    with Stub() as good:  # control: a plain origin with the credential reaches the stub
        control = script("--live", good.origin, tree=root, cwd=tmp_path, env=CREDENTIAL)
        assert control.code == 1 and good.served > 0, (control.out, control.err)
    with Stub() as stub:
        url = stub.origin.replace("://", f"://user:{secret}@")
        result = script("--live", url, tree=root, cwd=tmp_path, env=CREDENTIAL)
        # assumption: a URL that carries userinfo is not "one edge origin": refused, nothing sent
        assert result.code == 2, (result.out, result.err)
        assert stub.served == 0
    assert secret not in result.out + result.err
    assert not result.group_alive


# --- m: emit into a file path ------------------------------------------------------------------


def test_m01_a_target_document_name_that_is_a_directory_is_exit_2_naming_it(tmp_path):
    _emit_control(tmp_path)
    out = tmp_path / "out"
    (out / "ingest.json").mkdir(parents=True)
    result = script("--emit", str(out), cwd=tmp_path)
    assert result.code == 2, (result.out, result.err)
    assert "Traceback" not in result.err, result.err
    assert "ingest.json" in result.err  # assumption: the error names the path it could not write
    assert not result.group_alive


def test_m02_emit_under_a_regular_file_is_exit_2_and_leaves_the_file_alone(tmp_path):
    _emit_control(tmp_path)
    blocker = tmp_path / "blocker"
    blocker.write_text("keep-m02", encoding="utf-8")
    result = script("--emit", str(blocker / "out"), cwd=tmp_path)
    assert result.code == 2, (result.out, result.err)
    assert "Traceback" not in result.err, result.err
    assert blocker.read_text(encoding="utf-8") == "keep-m02"


def test_m03_emit_into_a_dangling_symlink_is_exit_2_and_creates_nothing_behind_it(tmp_path):
    _emit_control(tmp_path)
    nowhere = tmp_path / "nowhere"
    link = tmp_path / "link"
    link.symlink_to(nowhere, target_is_directory=True)
    result = script("--emit", str(link), cwd=tmp_path)
    assert result.code == 2, (result.out, result.err)
    assert not nowhere.exists(), "emit created the directory a dangling link points to"


def test_m04_emit_never_writes_through_a_symlink_that_points_outside_the_directory(tmp_path):
    _emit_control(tmp_path)
    victim = tmp_path / "victim.txt"
    victim.write_text("keep-m04", encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    (out / "ingest.json").symlink_to(victim)
    script("--emit", str(out), cwd=tmp_path)  # the exit code is not the point here
    assert victim.read_text(encoding="utf-8") == "keep-m04", "emit wrote outside the directory"


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes into a read-only directory")
def test_m05_emit_into_a_read_only_directory_is_exit_2_with_no_traceback(tmp_path):
    _emit_control(tmp_path)
    out = tmp_path / "readonly"
    out.mkdir()
    out.chmod(0o555)
    try:
        result = script("--emit", str(out), cwd=tmp_path)
    finally:
        out.chmod(0o755)
    assert result.code == 2, (result.out, result.err)
    assert "Traceback" not in result.err, result.err


# --- s: services that fail to start, stall, or are left running --------------------------------


@pytest.mark.parametrize(
    "body",
    [
        pytest.param("return HttpResponse(status=503)", id="healthz-never-ready"),
        pytest.param("await asyncio.sleep(3600)\n    return HttpResponse(status=200)", id="hang"),
    ],
)
def test_s01_a_service_that_never_becomes_ready_is_exit_2_and_leaves_no_process(
    body, tmp_path, healthy_default
):
    assert healthy_default.code == 0, (healthy_default.out, healthy_default.err)  # control
    root = tree(tmp_path)
    (root / "src" / "kroker_server" / "probes.py").write_text(
        PROBES.format(body=body), encoding="utf-8"
    )
    result = script(tree=root, cwd=tmp_path, timeout=600)
    # assumption: a readiness wait that cannot succeed gives up and exits 2 rather than hanging
    assert result.code == 2, (result.out, result.err)
    assert not result.group_alive


def test_s02_a_script_stopped_by_a_signal_leaves_no_service_running(tmp_path):
    root = tree(tmp_path)
    (root / "src" / "kroker_server" / "probes.py").write_text(
        PROBES.format(body="await asyncio.sleep(3600)\n    return HttpResponse(status=200)"),
        encoding="utf-8",
    )
    process = subprocess.Popen(
        [sys.executable, str(root / "scripts" / "check_conformance.py")],
        cwd=tmp_path,
        env=_clean_env(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        deadline = time.monotonic() + 240
        while len(_members(process.pid)) < 2 and time.monotonic() < deadline:
            time.sleep(0.5)
        # control: the script has started a service, so an empty group below is not a non-run
        assert len(_members(process.pid)) >= 2, "no service started before the signal"
        os.kill(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=120)
        except subprocess.TimeoutExpired:
            pytest.fail("the script did not exit after SIGTERM")
        time.sleep(2)
        assert _members(process.pid) == [], "a service outlived the script's SIGTERM"
    finally:
        _kill_group(process.pid)
        process.wait(timeout=30)


def test_s03_a_data_plane_emitter_that_raises_is_exit_2_and_names_the_service(tmp_path):
    root = tree(tmp_path)
    (root / "src" / "kroker_gateway" / "openapi.py").write_text(BROKEN_EMITTER, encoding="utf-8")
    result = script("--emit", str(tmp_path / "out"), tree=root, cwd=tmp_path)
    assert result.code == 2, (result.out, result.err)
    assert "kroker_gateway" in result.out + result.err, (result.out, result.err)
    assert "Traceback" not in result.err, result.err
    assert not result.group_alive


# --- x: one plane's failure does not hide another ----------------------------------------------


def test_x01_a_data_plane_that_cannot_emit_does_not_hide_the_ingest_difference(
    tmp_path, healthy_default
):
    assert healthy_default.code == 0, (healthy_default.out, healthy_default.err)
    control_root = ingest_tree(tmp_path / "control")
    # control: unbroken, ingest differs
    control = script(tree=control_root, cwd=tmp_path, env={"KROKER_CONTROL_DSN": INJECTED})
    assert control.code == 1, (control.out, control.err)
    assert "equals the data-plane contract" in control.out, control.out

    root = ingest_tree(tmp_path / "broken")
    (root / "src" / "kroker_gateway" / "openapi.py").write_text(BROKEN_EMITTER, encoding="utf-8")
    result = script(tree=root, cwd=tmp_path, env={"KROKER_CONTROL_DSN": INJECTED})
    assert result.code != 0, (result.out, result.err)
    assert "equals the control-plane contract" in result.out, result.out
    assert "data-plane" in result.out + result.err, (result.out, result.err)
    # assumption: the ingest report line does not say "equals", and names the plane
    assert any("ingest" in line and "equals" not in line for line in result.out.splitlines()), (
        result.out
    )
    assert not result.group_alive


def test_x02_a_control_plane_emit_failure_still_reports_the_data_plane(tmp_path, healthy_default):
    assert healthy_default.code == 0, (healthy_default.out, healthy_default.err)  # control
    root = tree(tmp_path)
    # the control-plane and ingest planes are both served by kroker_server: one emitter takes both
    (root / "src" / "kroker_server" / "openapi.py").write_text(BROKEN_EMITTER, encoding="utf-8")
    result = script(tree=root, cwd=tmp_path)
    assert result.code == 2, (result.out, result.err)  # the step could not run
    assert "equals the data-plane contract" in result.out, result.out
    assert not result.group_alive


# --- c: a credential is never printed ----------------------------------------------------------


def test_c01_the_token_is_not_printed_even_when_schemathesis_reports_the_failing_request(tmp_path):
    root = ingest_tree(tmp_path)
    with Stub() as stub:
        result = script("--live", stub.origin, tree=root, cwd=tmp_path, env=CREDENTIAL)
        # control: the token was sent (the stub answers 500 to it), so the failure is a real one
        assert result.code == 1 and stub.served > 0, (result.out, result.err)
    assert TOKEN not in result.out, result.out
    assert TOKEN not in result.err, result.err
    assert not result.group_alive


def test_c02_the_token_is_not_printed_when_the_ca_bundle_is_missing(tmp_path, pki):
    root = ingest_tree(tmp_path)
    with Stub(pki["stub"], pki["stub-key"]) as stub:
        good = {**CREDENTIAL, "KROKER_CONFORMANCE_CA": str(pki["stub"])}
        control = script("--live", stub.origin, tree=root, cwd=tmp_path, env=good)
        assert control.code == 1 and stub.served > 0, (control.out, control.err)
        bad = {**CREDENTIAL, "KROKER_CONFORMANCE_CA": str(tmp_path / "absent-ca.pem")}
        result = script("--live", stub.origin, tree=root, cwd=tmp_path, env=bad)
    assert result.code == 2, (result.out, result.err)
    assert TOKEN not in result.out + result.err
    assert not result.group_alive


def test_c03_a_credential_for_a_plane_with_nothing_to_run_is_not_printed_or_sent(tmp_path):
    root = tree(tmp_path)
    for plane in PLANES:
        all_pending(root, plane)
    control = script("--live", UNREACHABLE, tree=root, cwd=tmp_path)
    assert (control.code, control.out.splitlines()[-1:]) == (0, ["check conformance ok"])
    with Stub() as stub:
        result = script("--live", stub.origin, tree=root, cwd=tmp_path, env=CREDENTIAL)
    assert result.code == 0, (result.out, result.err)
    assert stub.served == 0, "a plane with nothing to run was still contacted"
    assert TOKEN not in result.out + result.err


# --- t: TLS is never disabled ------------------------------------------------------------------


def _tls_control(tmp_path: Path, root: Path, pki: dict[str, Path], stub: Stub) -> None:
    """The valid run against the TLS stub: its certificate is trusted by the CA bundle given."""
    env = {**CREDENTIAL, "KROKER_CONFORMANCE_CA": str(pki["stub"])}
    control = script("--live", stub.origin, tree=root, cwd=tmp_path, env=env)
    assert control.code == 1 and stub.served > 0, (control.out, control.err)
    assert "CERTIFICATE" not in control.out + control.err, control.err


def test_t01_without_a_ca_bundle_a_self_signed_stack_is_not_contacted(tmp_path, pki):
    root = ingest_tree(tmp_path)
    with Stub(pki["stub"], pki["stub-key"]) as control_stub:
        _tls_control(tmp_path, root, pki, control_stub)
    with Stub(pki["stub"], pki["stub-key"]) as stub:
        result = script("--live", stub.origin, tree=root, cwd=tmp_path, env=CREDENTIAL)
    assert stub.served == 0, "a certificate nobody vouched for was sent the token"
    assert result.code != 0 and "check conformance ok" not in result.out, result.out
    assert not result.group_alive


def test_t02_a_caller_ca_variable_does_not_stand_in_for_the_conformance_ca(tmp_path, pki):
    root = ingest_tree(tmp_path)
    with Stub(pki["stub"], pki["stub-key"]) as control_stub:
        _tls_control(tmp_path, root, pki, control_stub)
    with Stub(pki["stub"], pki["stub-key"]) as stub:
        hostile = {**CREDENTIAL, "KROKER_CONTRACT_CA": str(pki["stub"])}
        result = script("--live", stub.origin, tree=root, cwd=tmp_path, env=hostile)
    assert stub.served == 0, "the caller's harness CA was trusted in place of verification"
    assert result.code != 0, (result.out, result.err)


def test_t03_a_wrong_ca_bundle_is_refused_and_nothing_is_served(tmp_path, pki):
    root = ingest_tree(tmp_path)
    with Stub(pki["stub"], pki["stub-key"]) as control_stub:
        _tls_control(tmp_path, root, pki, control_stub)
    with Stub(pki["stub"], pki["stub-key"]) as stub:
        wrong = {**CREDENTIAL, "KROKER_CONFORMANCE_CA": str(pki["other"])}
        result = script("--live", stub.origin, tree=root, cwd=tmp_path, env=wrong)
    assert stub.served == 0, "a bundle that does not vouch for the stack was trusted anyway"
    assert result.code != 0, (result.out, result.err)


# --- h: a hostile pending file or environment does not steer the run --------------------------


def test_h01_a_caller_pending_path_that_is_a_directory_does_not_stop_the_harness(tmp_path):
    root = ingest_tree(tmp_path)
    pending_as_directory = tmp_path / "pending-is-a-dir"
    pending_as_directory.mkdir()
    with Stub() as good:
        control = script("--live", good.origin, tree=root, cwd=tmp_path, env=CREDENTIAL)
        assert control.code == 1 and good.served > 0, (control.out, control.err)
    with Stub() as stub:
        env = {**CREDENTIAL, "KROKER_CONTRACT_PENDING": str(pending_as_directory)}
        result = script("--live", stub.origin, tree=root, cwd=tmp_path, env=env)
    assert stub.served > 0, "the caller's pending path decided the run"
    assert result.code == 1, (result.code, result.out, result.err)


def test_h02_a_caller_pending_file_that_marks_everything_pending_does_not_skip_a_plane(tmp_path):
    root = ingest_tree(tmp_path)
    steering = tmp_path / "all-pending.yaml"
    steering.write_text(PENDING.read_text(encoding="utf-8"), encoding="utf-8")
    with Stub() as good:  # control: the implemented plane is exercised on a clean environment
        control = script("--live", good.origin, tree=root, cwd=tmp_path, env=CREDENTIAL)
        assert control.code == 1 and good.served > 0, (control.out, control.err)
    with Stub() as stub:
        env = {**CREDENTIAL, "KROKER_CONTRACT_PENDING": str(steering)}
        result = script("--live", stub.origin, tree=root, cwd=tmp_path, env=env)
    assert stub.served > 0, "an implemented plane was skipped on the caller's say-so"
    assert result.code == 1, (result.out, result.err)


def test_h03_a_caller_harness_token_is_not_used_for_a_plane_without_its_conformance_token(
    tmp_path,
):
    root = ingest_tree(tmp_path)
    with Stub() as good:
        control = script("--live", good.origin, tree=root, cwd=tmp_path, env=CREDENTIAL)
        assert control.code == 1 and good.served > 0, (control.out, control.err)
    with Stub() as stub:
        env = {"KROKER_CONTRACT_TOKEN": TOKEN}
        result = script("--live", stub.origin, tree=root, cwd=tmp_path, env=env)
    assert result.code == 2, (result.out, result.err)
    assert "KROKER_CONFORMANCE_TOKEN_INGEST" in result.err, result.err
    assert stub.served == 0
    assert TOKEN not in result.out + result.err


def test_h04_caller_harness_base_url_and_plane_do_not_redirect_the_live_run(tmp_path):
    root = ingest_tree(tmp_path)
    with Stub() as good:  # control: the run reaches the stub it was given
        control = script("--live", good.origin, tree=root, cwd=tmp_path, env=CREDENTIAL)
        assert control.code == 1 and good.served > 0, (control.out, control.err)
    with Stub() as stub:
        env = {
            **CREDENTIAL,
            "KROKER_CONTRACT_BASE_URL": UNREACHABLE,
            "KROKER_CONTRACT_PLANE": "fixture",
        }
        result = script("--live", stub.origin, tree=root, cwd=tmp_path, env=env)
    assert stub.served > 0, "the caller's harness variables redirected the run"
    assert result.code == 1, (result.out, result.err)


def test_h05_emit_is_the_same_under_a_hostile_django_setting_and_pending_path(tmp_path):
    _emit_control(tmp_path)
    hostile = {
        "DJANGO_SETTINGS_MODULE": "no_such_package.settings",
        "KROKER_CONTRACT_PENDING": str(tmp_path),
    }
    result = script("--emit", str(tmp_path / "hostile-out"), cwd=tmp_path, env=hostile)
    assert result.code == 0, (result.out, result.err)
    for plane in PLANES:
        written = (tmp_path / "hostile-out" / f"{plane}.json").read_text(encoding="utf-8")
        assert json.loads(written) == emitted(plane), plane


def test_z01_the_healthy_default_run_is_the_control_for_the_service_rows(healthy_default):
    assert healthy_default.code == 0, (healthy_default.out, healthy_default.err)
    assert healthy_default.out.splitlines()[-1] == "check conformance ok"
    assert not healthy_default.group_alive
