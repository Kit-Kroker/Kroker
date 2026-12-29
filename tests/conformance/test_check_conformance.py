"""027 T425: `python scripts/check_conformance.py` - the conformance check in one command.

The contract is the command's observable behaviour, so every row runs the script as a command and
reads its exit code and output; nothing here imports the script. No docker, no network: the rows
that start the services run them on loopback from a copy of the tree, and the live rows point at a
port nothing listens on. A run starts the script as a process-group leader and checks afterwards
that its group is empty: a service it started and did not stop is a failure in every outcome.

Each row is RED until `scripts/check_conformance.py` exists. The message shapes the contract does
not fix (the usage line, the variable names in errors, the exit code of a live step that cannot
connect) are the assumptions this file pins; they are marked where they appear.
"""

import json
import os
import shutil
import signal
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml
from emit_kit import PLANES, emitted

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "check_conformance.py"
PENDING = REPO / "tests" / "conformance" / "pending_operations.yaml"
TIMEOUT = 900
UNREACHABLE = "http://127.0.0.1:9"
IGNORE = shutil.ignore_patterns(
    "__pycache__", "node_modules", ".pytest_cache", ".workspace", ".git"
)
HARNESS_ENV = ("KROKER_CONTRACT_PENDING", "KROKER_CONTRACT_TOKEN", "KROKER_CONTRACT_CA")


@dataclass
class Run:
    code: int
    out: str
    err: str
    group_alive: bool


def _clean_env() -> dict[str, str]:
    """The caller's environment without conformance and harness variables; rows set their own."""
    return {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("KROKER_CONFORMANCE_", "KROKER_CONTRACT_"))
    }


def _group_alive(group: int) -> bool:
    """Whether any process of the group is left. The script leads its own group, so its services
    are in it: a left-over server keeps the group alive after the script has exited."""
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return False
    return True


def run(*args: str, tree: Path = REPO, cwd: Path | None = None, env: dict | None = None) -> Run:
    """The script of `tree` run with `args`, as the leader of its own process group."""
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
        out, err = process.communicate(timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        pytest.fail(f"check_conformance ran past {TIMEOUT}s and was killed")
    return Run(process.returncode, out, err, _group_alive(process.pid))


def tree(tmp_path: Path) -> Path:
    """A copy of the checkout to break or re-pin, so the worktree is never touched."""
    root = tmp_path / "tree"
    root.mkdir()
    for name in ("scripts", "api", "src", "tests"):
        shutil.copytree(REPO / name, root / name, ignore=IGNORE)
    shutil.copy2(REPO / "pyproject.toml", root / "pyproject.toml")
    # The installed tools and the oasdiff binary cache, linked rather than copied: bundling and
    # oasdiff run from the copy with no network.
    for name in ("node_modules", ".cache"):
        if (REPO / name).exists():
            (root / name).symlink_to(REPO / name, target_is_directory=True)
    return root


def implement_one(root: Path, plane: str) -> str:
    """Take one operation off the copy's pending list: that plane now has one to implement."""
    path = root / "tests" / "conformance" / "pending_operations.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    operation = data[plane].pop(0)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return operation


def break_service(root: Path, module: str) -> None:
    """A service that cannot start: its ASGI module raises on import."""
    (root / "src" / module / "asgi.py").write_text(
        'raise RuntimeError("the service will not start")\n', encoding="utf-8"
    )


# --- usage: exit 2 before anything runs, from another working directory -------------------------

USAGE_ROWS = [
    pytest.param(["--nope"], id="unknown-option"),
    pytest.param(["--emit", "OUT", "--live", UNREACHABLE], id="emit-then-live"),
    pytest.param(["--live", UNREACHABLE, "--emit", "OUT"], id="live-then-emit"),
    pytest.param(["--emit", "OUT", "--emit", "OUT2"], id="emit-repeated"),
    pytest.param(["--live", UNREACHABLE, "--live", UNREACHABLE], id="live-repeated"),
    pytest.param(["--emit"], id="emit-without-a-value"),
    pytest.param(["--live"], id="live-without-a-value"),
    pytest.param(["extra"], id="positional-argument"),
    pytest.param(["--live", "ftp://example.invalid"], id="live-not-http"),
]


@pytest.mark.parametrize("args", USAGE_ROWS)
def test_u01_a_usage_error_is_exit_2_with_usage_and_nothing_runs(args, tmp_path):
    placeholders = {"OUT": str(tmp_path / "out"), "OUT2": str(tmp_path / "out2")}
    args = [placeholders.get(arg, arg) for arg in args]
    result = run(*args, cwd=tmp_path)
    assert result.code == 2, (result.code, result.out, result.err)
    assert result.out == ""
    assert result.err.startswith("usage: check_conformance.py"), (
        result.err
    )  # assumption: the usage line
    assert not (tmp_path / "out").exists() and not (tmp_path / "out2").exists()
    assert not result.group_alive


# --- --emit <dir>: the three documents, and nothing else ----------------------------------------


def test_e01_emit_writes_the_three_documents_into_a_new_directory_and_exits_zero(tmp_path):
    target = tmp_path / "made" / "later"
    result = run("--emit", str(target), cwd=tmp_path)
    assert result.code == 0, (result.out, result.err)
    assert sorted(path.name for path in target.iterdir()) == [f"{plane}.json" for plane in PLANES]
    for plane in PLANES:
        document = json.loads((target / f"{plane}.json").read_text(encoding="utf-8"))
        assert str(document["openapi"]).startswith("3.1"), plane
        assert isinstance(document["paths"], dict), plane
    assert "diff_emitted" not in result.out
    assert not result.group_alive


@pytest.mark.parametrize("plane", PLANES)
def test_e02_each_written_document_is_what_the_owning_service_emits(plane, tmp_path):
    target = tmp_path / "docs"
    assert run("--emit", str(target), cwd=tmp_path).code == 0
    written = json.loads((target / f"{plane}.json").read_text(encoding="utf-8"))
    assert written == emitted(plane)


def test_e03_emit_leaves_an_unrelated_file_in_the_directory_alone(tmp_path):
    target = tmp_path / "docs"
    target.mkdir()
    (target / "notes.txt").write_text("kept\n", encoding="utf-8")
    assert run("--emit", str(target), cwd=tmp_path).code == 0
    assert (target / "notes.txt").read_text(encoding="utf-8") == "kept\n"
    assert sorted(path.name for path in target.iterdir()) == sorted(
        ["notes.txt", *(f"{plane}.json" for plane in PLANES)]
    )


def test_e04_emit_into_a_path_that_is_a_file_is_exit_2(tmp_path):
    # The control: --emit into a fresh directory succeeds, so exit 2 below is the file's doing.
    assert run("--emit", str(tmp_path / "fresh"), cwd=tmp_path).code == 0
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory\n", encoding="utf-8")
    result = run("--emit", str(blocker), cwd=tmp_path)
    assert result.code == 2, (result.out, result.err)
    assert blocker.read_text(encoding="utf-8") == "not a directory\n"


def test_e05_emit_starts_no_service(tmp_path):
    # With a gateway that cannot start, --emit still succeeds: it emits and does nothing else.
    root = tree(tmp_path)
    break_service(root, "kroker_gateway")
    result = run("--emit", str(tmp_path / "docs"), tree=root, cwd=tmp_path)
    assert result.code == 0, (result.out, result.err)
    assert not result.group_alive


# --- the default run: the emission comparison, then the services and schemathesis ---------------


def test_d01_the_default_run_on_the_checkout_passes_and_says_every_plane_is_pending():
    result = run()
    assert result.code == 0, (result.out, result.err)
    assert result.out.splitlines()[-1] == "check conformance ok", result.out
    for plane in PLANES:
        assert f"conformance {plane}: every operation is pending" in result.out, plane
        assert f"equals the {plane} contract" in result.out, plane
    assert not result.group_alive


def test_d02_a_difference_is_exit_1_every_plane_is_still_reported_and_the_services_stop(tmp_path):
    root = tree(tmp_path)
    implement_one(root, "ingest")
    result = run(tree=root, cwd=tmp_path)
    assert result.code == 1, (result.out, result.err)
    assert result.out.splitlines()[-1:] != ["check conformance ok"]
    for plane in ("control-plane", "data-plane"):
        assert f"equals the {plane} contract" in result.out, plane
    assert "ingest" in result.out + result.err
    assert not result.group_alive


@pytest.mark.parametrize("module", ["kroker_server", "kroker_gateway"])
def test_d03_a_service_that_cannot_start_is_exit_2_and_leaves_no_process(module, tmp_path):
    root = tree(tmp_path)
    break_service(root, module)
    result = run(tree=root, cwd=tmp_path)
    assert result.code == 2, (result.out, result.err)
    assert module in result.out + result.err
    assert not result.group_alive


# --- --live <url>: no emission comparison, no local services, credentials per plane -------------


def test_l01_live_with_nothing_to_run_passes_without_contacting_the_url():
    result = run("--live", UNREACHABLE)
    assert result.code == 0, (result.out, result.err)
    assert result.out.splitlines()[-1] == "check conformance ok", result.out
    for plane in PLANES:
        assert f"conformance {plane}: every operation is pending" in result.out, plane
    assert "equals the" not in result.out  # no emission comparison with --live
    assert not result.group_alive


def test_l02_live_with_an_implemented_plane_and_no_credential_names_the_variable(tmp_path):
    root = tree(tmp_path)
    implement_one(root, "ingest")
    result = run("--live", UNREACHABLE, tree=root, cwd=tmp_path)
    assert result.code == 2, (result.out, result.err)
    assert "KROKER_CONFORMANCE_TOKEN_INGEST" in result.err, result.err
    assert "KROKER_CONFORMANCE_TOKEN_CONTROL_PLANE" not in result.err
    assert "KROKER_CONFORMANCE_TOKEN_DATA_PLANE" not in result.err
    assert not result.group_alive


def test_l03_a_credential_is_never_printed(tmp_path):
    secret = "s3cret-token-value-l03"
    root = tree(tmp_path)
    implement_one(root, "ingest")
    result = run(
        "--live",
        UNREACHABLE,
        tree=root,
        cwd=tmp_path,
        env={"KROKER_CONFORMANCE_TOKEN_INGEST": secret},
    )
    # The control: the credential was taken (no missing-variable error) and the ingest plane was
    # reached, so the secret's absence below is not the absence of a run.
    assert "KROKER_CONFORMANCE_TOKEN_INGEST" not in result.err, result.err
    assert "ingest" in result.out + result.err, (result.out, result.err)
    assert result.code != 0, (result.out, result.err)
    assert secret not in result.out
    assert secret not in result.err
    assert not result.group_alive


def test_l04_a_ca_bundle_that_does_not_exist_is_exit_2_and_names_it(tmp_path):
    root = tree(tmp_path)
    implement_one(root, "ingest")
    missing = tmp_path / "absent-ca.pem"
    result = run(
        "--live",
        "https://127.0.0.1:9",
        tree=root,
        cwd=tmp_path,
        env={
            "KROKER_CONFORMANCE_TOKEN_INGEST": "token-l04",
            "KROKER_CONFORMANCE_CA": str(missing),
        },
    )
    assert result.code == 2, (result.out, result.err)  # assumption: the step could not run
    assert "KROKER_CONFORMANCE_CA" in result.err, result.err
    assert not result.group_alive


# --- the schemathesis harness: the variables it honours, checked before any test runs -----------

HARNESS = [
    sys.executable,
    "-m",
    "pytest",
    "tests/schemathesis/test_schemathesis.py",
    "-k",
    "test_stateless_fixture",
    "-o",
    "addopts=",
    "-p",
    "no:cacheprovider",
    "-q",
]


def _harness(tmp_path: Path, pending: Path):
    environment = _clean_env()
    environment["KROKER_CONTRACT_PENDING"] = str(pending)
    return subprocess.run(
        [*HARNESS, f"--basetemp={tmp_path / 'basetemp'}"],
        cwd=REPO,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=TIMEOUT,
    )


def test_k01_an_absent_pending_file_stops_the_harness_with_exit_4(tmp_path):
    done = _harness(tmp_path, tmp_path / "absent.yaml")
    assert done.returncode == 4, (done.stdout[-800:], done.stderr[-800:])
    assert (
        "KROKER_CONTRACT_PENDING" in done.stdout + done.stderr
    )  # assumption: the message names it


def test_k02_a_pending_path_that_is_a_directory_stops_the_harness_with_exit_4(tmp_path):
    directory = tmp_path / "pending-dir"
    directory.mkdir()
    done = _harness(tmp_path, directory)
    assert done.returncode == 4, (done.stdout[-800:], done.stderr[-800:])


def test_k03_a_readable_pending_file_runs_the_harness_to_its_tests(tmp_path):
    # The control for k01 and k02: the same selection, with a file it can read, runs and passes.
    done = _harness(tmp_path, PENDING)
    assert done.returncode == 0, (done.stdout[-800:], done.stderr[-800:])
    assert "1 passed" in done.stdout, done.stdout[-800:]
