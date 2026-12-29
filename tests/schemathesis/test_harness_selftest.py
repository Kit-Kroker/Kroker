"""The schemathesis harness proven from outside (T026, contract Part D).

Pytest runs the harness's file in a child process, pointed through the
environment at a server that conforms or drifts. The harness is never
imported, and the child runs only that file, so it never runs this one.
"""

import importlib
import json
import subprocess
import sys
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml

from tests.conftest import child_env

pytestmark = pytest.mark.contract

HARNESS = Path(__file__).with_name("test_schemathesis.py")
REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / "fixtures"
BASE_URL = "KROKER_CONTRACT_BASE_URL"
PLANE = "KROKER_CONTRACT_PLANE"
ID = "tests/schemathesis/test_schemathesis.py::"
WIDGET = {"id": "wid_01h9", "name": "cog", "etag": '"1"'}


def mod():
    return importlib.import_module("tests.schemathesis.stub_server")


def run_harness(*flags, env=None, drop=()) -> tuple[int, str]:
    """Run the harness's file under pytest; return the exit code and the output."""
    environment = child_env()
    for name in (BASE_URL, PLANE, *drop):
        environment.pop(name, None)
    environment.update(env or {})
    command = [sys.executable, "-m", "pytest", str(HARNESS), "-m", "contract", "-q"]
    done = subprocess.run(
        [*command, "-p", "no:cacheprovider", *flags],
        cwd=REPO_ROOT,
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=600,
    )
    return done.returncode, done.stdout + done.stderr


def collected(env: dict[str, str]) -> list[str]:
    # The repository's addopts hold a -q of their own; with the command's -q pytest
    # would print one count per file instead of the ids, so they are emptied here.
    code, output = run_harness("--collect-only", "-o", "addopts=", env=env)
    assert code == 0, output
    return [line for line in output.splitlines() if "::" in line]


@pytest.fixture
def scripted():
    """Start servers that answer every request alike: (status, body) -> (origin, paths)."""
    started = []

    def start(status: int, body: object) -> tuple[str, list[str]]:
        data = json.dumps(body).encode()
        paths: list[str] = []

        class Handler(BaseHTTPRequestHandler):
            def __getattr__(self, name):
                if name.startswith("do_"):
                    return self.answer
                raise AttributeError(name)

            def answer(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                paths.append(self.path)
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(data)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        started.append((server, thread))
        return f"http://127.0.0.1:{server.server_port}", paths

    yield start
    for server, thread in started:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)


@contextmanager
def real_stub():
    stubs = mod()
    document = yaml.safe_load((FIXTURES / "openapi.yaml").read_text(encoding="utf-8"))
    stub = stubs.start_stub(stubs.build_table(document, FIXTURES / "examples"))
    try:
        yield stub
    finally:
        stub.close()


def passes_against_the_stub(suffix: str) -> None:
    with real_stub() as stub:
        code, output = run_harness(env={BASE_URL: stub.base_url + suffix, PLANE: "fixture"})
        asked = stub.requests()
    assert code == 0, output
    collection = {method for method, path in asked if path == "/fixture/v1/widgets"}
    item = {method for method, path in asked if path.startswith("/fixture/v1/widgets/")}
    assert collection >= {"GET", "POST"}, asked
    assert item >= {"GET", "PATCH", "DELETE"}, asked


def drifted(scripted, status: int, body: object) -> str:
    origin, _ = scripted(status, body)
    code, output = run_harness(env={BASE_URL: origin, PLANE: "fixture"})
    assert code == 1, output
    return output


def test_s01_with_no_variable_set_the_eight_ids_are_collected():
    assert collected({}) == [
        ID + "test_stateless_fixture",
        ID + "test_stateless_control_plane",
        ID + "test_stateless_data_plane",
        ID + "test_stateless_ingest",
        ID + "test_stateful[fixture]",
        ID + "test_stateful[control-plane]",
        ID + "test_stateful[data-plane]",
        ID + "test_stateful[ingest]",
    ]


def test_s02_one_named_target_leaves_its_two_tests():
    assert collected({PLANE: "fixture"}) == [
        ID + "test_stateless_fixture",
        ID + "test_stateful[fixture]",
    ]


def test_s03_two_named_targets_keep_the_order_of_the_ids():
    assert collected({PLANE: "ingest, fixture"}) == [
        ID + "test_stateless_fixture",
        ID + "test_stateless_ingest",
        ID + "test_stateful[fixture]",
        ID + "test_stateful[ingest]",
    ]


def test_s04_a_conforming_server_passes_and_is_asked_every_operation():
    passes_against_the_stub("")


def test_s05_a_trailing_slash_on_the_base_url_is_ignored():
    passes_against_the_stub("/")


def test_s06_a_prefix_on_the_base_url_is_kept_before_the_server_path(scripted):
    origin, paths = scripted(200, {"items": []})
    code, output = run_harness(env={BASE_URL: origin + "/prefix", PLANE: "fixture"})
    assert paths, f"exit {code}, and the server was asked nothing:\n{output}"
    assert paths[0].startswith("/prefix/fixture/v1/"), paths[0]


def test_s07_a_body_that_violates_its_schema_fails_the_run(scripted):
    output = drifted(scripted, 200, {"drifted": True})
    assert "failed" in output, output
    assert "Response violates schema" in output, output


def test_s08_a_status_the_document_does_not_declare_fails_the_run(scripted):
    output = drifted(scripted, 299, WIDGET)
    assert "Undocumented status code" in output, output


def test_s09_a_500_is_caught_as_an_undocumented_status_only(scripted):
    output = drifted(scripted, 500, {"type": "about:blank", "title": "Boom", "status": 500})
    assert "Undocumented status code" in output, output
    assert "Server error" not in output, output  # not_a_server_error is not a check


def test_s10_an_unknown_target_stops_the_run_before_any_request():
    with real_stub() as stub:
        code, output = run_harness(env={BASE_URL: stub.base_url, PLANE: "nope"})
        asked = stub.requests()
    assert code == 4, output
    assert (
        "KROKER_CONTRACT_PLANE: unknown target 'nope' "
        "(expected one of fixture, control-plane, data-plane, ingest)"
    ) in output, output
    assert asked == ()


def test_s11_a_value_that_names_no_target_stops_the_run():
    code, output = run_harness(env={PLANE: ","})
    assert code == 4, output
    assert "KROKER_CONTRACT_PLANE names no target" in output, output


def test_s12_a_base_url_without_a_scheme_stops_the_run():
    code, output = run_harness(env={BASE_URL: "localhost:8080"})
    assert code == 4, output
    assert (
        "KROKER_CONTRACT_BASE_URL must start with http:// or https://: got 'localhost:8080'"
    ) in output, output


def test_s13_environment_proxies_do_not_stand_between_harness_and_stub():
    dead = "http://127.0.0.1:1"
    code, output = run_harness(
        env={PLANE: "fixture", "http_proxy": dead, "https_proxy": dead},
        drop=("no_proxy", "NO_PROXY"),
    )
    assert code == 0, output


def test_s14_the_stateful_test_runs_and_asks_the_server_under_test():
    with real_stub() as stub:
        env = {BASE_URL: stub.base_url, PLANE: "fixture"}
        code, output = run_harness("-k", "test_stateful", env=env)
        assert code == 0, output
    asked = stub.requests()
    assert asked != (), output
    assert [path for _, path in asked if not path.startswith("/fixture/v1/")] == []


def test_s15_with_no_variable_set_the_run_passes_against_the_stubs():
    code, output = run_harness("-o", "addopts=")
    assert code == 0, output
    assert "6 passed, 2 skipped" in output, output
    # 196, not 192: T424 added four operations to the planes, and their subtests are counted here.
    assert "196 subtests passed" in output, output


def test_s17_a_base_url_of_only_slashes_counts_as_unset():
    names = ["stateless_fixture", "stateless_control_plane", "stateless_data_plane"]
    names += ["stateless_ingest", "stateful[fixture]", "stateful[control-plane]"]
    names += ["stateful[data-plane]", "stateful[ingest]"]
    assert collected({BASE_URL: "/"}) == [f"{ID}test_{name}" for name in names]
    # As in `collected`: with two -q pytest prints no summary line, so addopts are emptied.
    flags = ("-k", "test_stateless_fixture", "-o", "addopts=")
    code, output = run_harness(*flags, env={BASE_URL: "/"})
    assert code == 0, output
    assert "1 passed, 7 deselected" in output, output
