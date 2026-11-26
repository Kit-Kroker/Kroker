"""P7 emitted-document gate (T025): happy path of `scripts/contracts/diff_emitted.py`.

Every test reaches the module through `mod()`, so each fails on its own until
it exists. The contract is one file (`contract.yaml`) or split (`split/`); the
emitted documents are fixtures under `fixtures/emitted/`.
"""

import errno
import importlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from scripts.contracts.bundle import PLANES, REPO_ROOT, bundle
from tests.conftest import child_env

FIXTURES = Path(__file__).parent / "fixtures" / "emitted"
USAGE = "usage: diff_emitted.py <emitted> <plane> — planes: control-plane, data-plane, ingest"


def mod():
    return importlib.import_module("scripts.contracts.diff_emitted")


def one_plane(tmp_path: Path, plane: str = "ingest", name: str = "root") -> Path:
    """A checkout whose `api/<plane>/openapi.yaml` is the one-file contract."""
    root = tmp_path / name
    target = root / "api" / plane / "openapi.yaml"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FIXTURES / "contract.yaml", target)
    return root


def split_plane(tmp_path: Path, plane: str = "ingest", name: str = "root") -> Path:
    """A checkout whose `api/<plane>/` is the split contract (sub-directories kept)."""
    root = tmp_path / name
    shutil.copytree(FIXTURES / "split" / "api" / "ingest", root / "api" / plane)
    return root


def given(tmp_path: Path, fixture: str = "emitted.yaml", at: str = "out/emitted.yaml") -> Path:
    target = tmp_path / at
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FIXTURES / fixture, target)
    return target


def passed(emitted, plane: str) -> str:
    return (
        f"diff_emitted {plane}: api/{plane}/openapi.yaml -> {emitted}\n"
        f"check diff_emitted ok: {emitted} equals the {plane} contract\n"
    )


@pytest.fixture(scope="session")
def real_oasdiff():
    return importlib.import_module("scripts.contracts.oasdiff").binary()


def test_h01_constants():
    m = mod()
    assert m.STEP == "diff_emitted"
    assert m.USAGE == USAGE
    assert m.TIMEOUT_SECONDS == 120
    assert PLANES == ("control-plane", "data-plane", "ingest")


@pytest.mark.parametrize(
    ("argv", "reason"),
    [
        ([], "an emitted document and a plane are needed"),
        (["x"], "a plane is needed after x"),
        (["-x", "ingest"], "unknown option: -x"),
        (["x", "y"], "no such plane: y"),
        (["x", "ingest", "y"], "unexpected argument: y"),
    ],
)
def test_h02_usage_errors_return_2(argv, reason, tmp_path, capsys):
    code = mod().main(argv, root=tmp_path, tool=tmp_path / "never-run")
    assert (code, capsys.readouterr()) == (2, ("", f"{USAGE}; {reason}\n"))


@pytest.mark.parametrize(
    ("argv", "reason"),
    [
        (["out/nope.yaml", "ingest"], f"out/nope.yaml: {os.strerror(errno.ENOENT)}"),
        (["out/broken.yaml", "ingest"], f"out/broken.yaml: {os.strerror(errno.ENOENT)}"),
        (["out", "ingest"], "out: not a regular file"),
        (["out/emitted.yaml/x", "ingest"], f"out/emitted.yaml/x: {os.strerror(errno.ENOTDIR)}"),
    ],
)
def test_h03_an_unreadable_document_returns_2_without_running_the_tool(
    argv, reason, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    root = one_plane(tmp_path)
    given(tmp_path)
    (tmp_path / "out" / "broken.yaml").symlink_to(tmp_path / "out" / "never.yaml")
    code = mod().main(argv, root=root, tool=tmp_path / "never-run")
    assert (code, capsys.readouterr()) == (
        2,
        ("", f"check diff_emitted: error: could not read {reason}\n"),
    )


def test_h04_a_symlink_to_a_file_is_followed(real_oasdiff, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    root = one_plane(tmp_path)
    given(tmp_path)
    (tmp_path / "out" / "link.yaml").symlink_to(tmp_path / "out" / "emitted.yaml")
    code = mod().main(["out/link.yaml", "ingest"], root=root, tool=real_oasdiff)
    assert (code, capsys.readouterr()) == (0, (passed("out/link.yaml", "ingest"), ""))


@pytest.mark.parametrize("state", ["absent", "directory", "symlink"])
def test_h05_a_missing_contract_returns_2(state, real_oasdiff, tmp_path, capsys):
    root = tmp_path / "root"
    (root / "api" / "ingest").mkdir(parents=True)
    target = root / "api" / "ingest" / "openapi.yaml"
    if state == "directory":
        target.mkdir()
    elif state == "symlink":
        target.symlink_to(tmp_path / "never.yaml")
    emitted = given(tmp_path)
    code = mod().main([str(emitted), "ingest"], root=root, tool=real_oasdiff)
    message = f"api/ingest/openapi.yaml is missing in {root}"
    assert (code, capsys.readouterr()) == (2, ("", f"check diff_emitted: error: {message}\n"))


def test_h06_the_identical_pair_passes(real_oasdiff, tmp_path, capsys):
    assert (FIXTURES / "emitted.yaml").read_bytes() == (FIXTURES / "contract.yaml").read_bytes()
    root = one_plane(tmp_path)
    emitted = given(tmp_path)
    code = mod().main([str(emitted), "ingest"], root=root, tool=real_oasdiff)
    assert (code, capsys.readouterr()) == (0, (passed(emitted, "ingest"), ""))


def test_h07_the_same_document_as_json_passes(real_oasdiff, tmp_path, capsys):
    root = one_plane(tmp_path)
    emitted = given(tmp_path, "emitted.json")
    code = mod().main([str(emitted), "ingest"], root=root, tool=real_oasdiff)
    assert (code, capsys.readouterr()) == (0, (passed(emitted, "ingest"), ""))


def test_h08_one_field_drift_fails(real_oasdiff, tmp_path, capsys):
    contract = (FIXTURES / "contract.yaml").read_text(encoding="utf-8").splitlines(keepends=True)
    drifted = (FIXTURES / "emitted-drifted.yaml").read_text(encoding="utf-8")
    drifted = drifted.splitlines(keepends=True)
    assert drifted[56:58] == ["        count:\n", "          type: integer\n"]
    assert drifted[:56] == contract[:56]
    assert drifted[58:] == contract[56:]
    root = one_plane(tmp_path)
    path = given(tmp_path, "emitted-drifted.yaml")
    code = mod().main([str(path), "ingest"], root=root, tool=real_oasdiff)
    assert code == 1
    out, err = capsys.readouterr()
    assert out == ""
    head, _, report = err.partition("\n")
    assert head == f"check diff_emitted: {path} differs from api/ingest/openapi.yaml"
    lines = report.splitlines()
    stripped = [line.strip() for line in lines]
    assert len(lines) == 33
    assert lines[0] == "paths:"
    assert lines[-1].strip() == "- count"
    assert stripped.count("- count") == 3
    assert stripped.count("WidgetCreate:") == 1
    assert "added" in report and "deleted" not in report
    assert "\t" not in err and "\x1b" not in err
    assert err.endswith("- count\n")


def test_h09_a_split_contract_is_compared_as_one_document(real_oasdiff, tmp_path, capsys):
    root = split_plane(tmp_path)
    assert len(list((root / "api" / "ingest").rglob("*.yaml"))) == 3
    emitted = given(tmp_path)
    code = mod().main([str(emitted), "ingest"], root=root, tool=real_oasdiff)
    assert (code, capsys.readouterr()) == (0, (passed(emitted, "ingest"), ""))


def test_h10_the_split_contract_against_the_drift_fails(real_oasdiff, tmp_path, capsys):
    root = split_plane(tmp_path)
    path = given(tmp_path, "emitted-drifted.yaml")
    code = mod().main([str(path), "ingest"], root=root, tool=real_oasdiff)
    out, err = capsys.readouterr()
    lines = err.splitlines()
    assert (code, out) == (1, "")
    assert lines[0] == f"check diff_emitted: {path} differs from api/ingest/openapi.yaml"
    assert [line.strip() for line in lines].count("- count") == 3


def test_h11_the_real_control_plane_equals_its_bundle(real_oasdiff, tmp_path, capsys):
    source = REPO_ROOT / "api" / "control-plane"
    assert len(list(source.rglob("*.yaml"))) > 1
    bundled = bundle(source / "openapi.yaml", tmp_path / "control-plane.yaml")
    code = mod().main([str(bundled), "control-plane"], tool=real_oasdiff)
    assert (code, capsys.readouterr()) == (0, (passed(bundled, "control-plane"), ""))


def test_h12_the_real_ingest_document_as_emitted_passes(real_oasdiff, tmp_path, capsys):
    served = tmp_path / "served.yaml"
    shutil.copyfile(REPO_ROOT / "api" / "ingest" / "openapi.yaml", served)
    code = mod().main([str(served), "ingest"], tool=real_oasdiff)
    assert (code, capsys.readouterr()) == (0, (passed(served, "ingest"), ""))


@pytest.mark.parametrize("plane", ["control-plane", "data-plane", "ingest"])
def test_h13_every_plane_name_works(plane, real_oasdiff, tmp_path, capsys):
    root = one_plane(tmp_path, plane)
    emitted = given(tmp_path)
    code = mod().main([str(emitted), plane], root=root, tool=real_oasdiff)
    assert (code, capsys.readouterr()) == (0, (passed(emitted, plane), ""))


@pytest.mark.parametrize("name", ["../out/emitted.yaml", "../out/./emitted.yaml"])
def test_h14_a_relative_emitted_is_read_from_the_working_directory(
    name, real_oasdiff, tmp_path, monkeypatch, capsys
):
    root = one_plane(tmp_path)
    given(tmp_path)
    (tmp_path / "elsewhere").mkdir()
    monkeypatch.chdir(tmp_path / "elsewhere")
    code = mod().main([name, "ingest"], root=root, tool=real_oasdiff)
    assert (code, capsys.readouterr()) == (0, (passed(name, "ingest"), ""))


def test_h15_paths_with_spaces_are_compared(real_oasdiff, tmp_path, capsys):
    root = one_plane(tmp_path)
    same = given(tmp_path, at="sp ace/ser ved.yaml")
    assert mod().main([str(same), "ingest"], root=root, tool=real_oasdiff) == 0
    assert capsys.readouterr() == (passed(same, "ingest"), "")
    drifted = given(tmp_path, "emitted-drifted.yaml", at="sp ace/dri fted.yaml")
    assert mod().main([str(drifted), "ingest"], root=root, tool=real_oasdiff) == 1
    out, err = capsys.readouterr()
    assert out == "" and err.rstrip("\n").endswith("- count")


def test_h16_run_as_a_script_refuses_without_arguments():
    env = child_env()
    env.pop("PYTHONPATH", None)
    result = subprocess.run(
        [sys.executable, "scripts/contracts/diff_emitted.py"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.stdout == ""
    assert result.stderr == f"{USAGE}; an emitted document and a plane are needed\n"
    assert result.returncode == 2


@pytest.mark.parametrize("name", ["out/link.yaml", "out/../out/emitted.yaml"])
def test_h17_the_tool_is_given_the_resolved_path(name, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    root, emitted = one_plane(tmp_path), given(tmp_path)
    (tmp_path / "out" / "link.yaml").symlink_to(emitted)
    tool = stand_in(tmp_path, monkeypatch)
    assert mod().main([name, "ingest"], root=root, tool=tool) == 0
    assert capsys.readouterr() == (passed(name, "ingest"), "")
    [[cwd, argv]] = calls(tmp_path)
    assert argv == ["diff", "--fail-on-diff", argv[2], str(emitted.resolve())]


def test_h18_compare_runs_in_the_checkout_by_default(tmp_path, monkeypatch):
    (tmp_path / "elsewhere").mkdir()
    monkeypatch.chdir(tmp_path / "elsewhere")
    contract, emitted = tmp_path / "contract.yaml", given(tmp_path)
    shutil.copyfile(FIXTURES / "contract.yaml", contract)
    tool = stand_in(tmp_path, monkeypatch)
    # Load the module's file afresh now, so its defaults are bound under this test's own
    # working directory, not as an earlier test left them in sys.modules.
    spec = importlib.util.spec_from_file_location("scripts.contracts.diff_emitted", mod().__file__)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    assert loaded.compare(tool, contract, emitted) == (False, "")
    [[cwd, argv]] = calls(tmp_path)
    assert cwd == str(REPO_ROOT)
    assert argv == ["diff", "--fail-on-diff", str(contract), str(emitted)]


def test_h19_an_unreadable_document_is_named_before_a_missing_contract(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    empty = tmp_path / "empty"
    code = mod().main(["nope.yaml", "ingest"], root=empty, tool=tmp_path / "never-run")
    reason = f"nope.yaml: {os.strerror(errno.ENOENT)}"
    assert (code, capsys.readouterr()) == (
        2,
        ("", f"check diff_emitted: error: could not read {reason}\n"),
    )


def test_h20_the_differs_line_names_the_document_as_typed(
    real_oasdiff, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    root = one_plane(tmp_path)
    given(tmp_path, "emitted-drifted.yaml", at="out/drifted.yaml")
    code = mod().main(["out/drifted.yaml", "ingest"], root=root, tool=real_oasdiff)
    out, err = capsys.readouterr()
    assert (code, out) == (1, "")
    assert err.splitlines()[0] == (
        "check diff_emitted: out/drifted.yaml differs from api/ingest/openapi.yaml"
    )


def test_own1_the_emitted_name_is_kept_as_typed():
    assert mod()._arguments(["../out/emitted.yaml", "data-plane"]) == (
        "../out/emitted.yaml",
        "data-plane",
    )


def test_own2_compare_of_an_identical_pair_returns_an_empty_report(real_oasdiff, tmp_path):
    contract = tmp_path / "contract.yaml"
    shutil.copyfile(FIXTURES / "contract.yaml", contract)
    emitted = given(tmp_path)
    assert mod().compare(real_oasdiff, contract, emitted, root=tmp_path) == (False, "")


# ---- failure paths (qa-chaos) ----
ERROR = "check diff_emitted: error: "
DIFFERS = "check diff_emitted: {} differs from api/ingest/openapi.yaml\n"
STAND_IN = r"""#!{python}
import json, os, shutil, sys, time
time.sleep(float(os.environ.get("FAKE_OASDIFF_SLEEP", "0")))
if os.environ.get("FAKE_OASDIFF_SWAP"):
    held = os.path.dirname(sys.argv[-2])
    shutil.move(held, held + "-moved")
    open(held, "w").close()
with open(os.environ["FAKE_OASDIFF_LOG"], "a") as log:
    log.write(json.dumps([os.getcwd(), sys.argv[1:]]) + "\n")
if os.environ.get("FAKE_OASDIFF_COPY"):
    shutil.copy(sys.argv[-2], os.path.join(os.environ["FAKE_OASDIFF_COPY"], "base"))
    shutil.copy(sys.argv[-1], os.path.join(os.environ["FAKE_OASDIFF_COPY"], "revision"))
code = int(os.environ.get("FAKE_OASDIFF_EXIT", "0"))
sys.stdout.write(os.environ.get("FAKE_OASDIFF_OUT", "{}\n"))
sys.stderr.write(os.environ.get("FAKE_OASDIFF_ERR", ""))
if code < 0:
    os.kill(os.getpid(), -code)
sys.exit(code)
"""


def stand_in(tmp_path: Path, monkeypatch, **env: str) -> Path:
    tool = tmp_path / "fake-oasdiff"
    tool.write_text(STAND_IN.replace("{python}", sys.executable), encoding="utf-8")
    tool.chmod(0o755)
    (tmp_path / "calls.log").write_text("", encoding="utf-8")
    monkeypatch.setenv("FAKE_OASDIFF_LOG", str(tmp_path / "calls.log"))
    for key, value in env.items():
        monkeypatch.setenv(f"FAKE_OASDIFF_{key}", value)
    return tool


def calls(tmp_path: Path) -> list:
    return [json.loads(line) for line in (tmp_path / "calls.log").read_text().splitlines()]


def ran(capsys, emitted, plane: str = "ingest", **kwargs):
    code = mod().main([str(emitted), plane], **kwargs)
    return (code, *capsys.readouterr())


def never(message: str):
    def refuse(*args, **kwargs):
        raise AssertionError(message)

    return refuse


def outside(path: Path, root: Path) -> bool:
    return not path.is_relative_to(root) and not path.is_relative_to(REPO_ROOT)


def test_c01_the_exact_command_and_what_the_tool_is_given(tmp_path, monkeypatch, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    copy = tmp_path / "copy"
    copy.mkdir()
    tool = stand_in(tmp_path, monkeypatch)
    monkeypatch.setenv("FAKE_OASDIFF_COPY", str(copy))
    assert ran(capsys, emitted, root=root, tool=tool)[0] == 0
    [[cwd, argv]] = calls(tmp_path)
    base = Path(argv[2])
    assert cwd == str(root)
    assert argv == ["diff", "--fail-on-diff", str(base), str(emitted.resolve())]
    assert base.name == "ingest.yaml" and outside(base, root) and not base.parent.exists()
    expected = bundle(FIXTURES / "contract.yaml", tmp_path / "expected.yaml")
    assert (copy / "base").read_bytes() == expected.read_bytes()
    assert (copy / "revision").read_bytes() == emitted.read_bytes()


def test_c02_what_is_compared_is_the_bundlers_output(tmp_path, monkeypatch, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    its_own = given(tmp_path, at="its-own.yaml")
    noted: list = []

    def recording(contract, output):
        noted.append((contract, output, output.exists()))
        return its_own

    tool = stand_in(tmp_path, monkeypatch)
    assert ran(capsys, emitted, root=root, tool=tool, bundler=recording)[0] == 0
    [(contract, output, existed)] = noted
    assert contract == root / "api" / "ingest" / "openapi.yaml"
    assert output.name == "ingest.yaml" and not existed and outside(output, root)
    assert not output.parent.exists()
    argv = ["diff", "--fail-on-diff", str(its_own), str(emitted.resolve())]
    assert calls(tmp_path)[0][1] == argv


def test_c03_exit_100_the_usage_on_stdout_is_an_error(tmp_path, monkeypatch, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    usage = "Usage:\n  oasdiff diff base revision [flags]\n"
    err = "Error: unknown flag: --color\n"
    tool = stand_in(tmp_path, monkeypatch, EXIT="100", OUT=usage, ERR=err)
    message = f"oasdiff failed for {emitted} (exit 100): {err}"
    assert ran(capsys, emitted, root=root, tool=tool) == (2, "", ERROR + message)


def test_c04_exit_102_is_an_error(tmp_path, monkeypatch, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    err = f'Error: failed to load revision spec from "{emitted}": '
    err += f"open {emitted}: no such file or directory\n"
    tool = stand_in(tmp_path, monkeypatch, EXIT="102", OUT="", ERR=err)
    message = f"oasdiff failed for {emitted} (exit 102): {err}"
    assert ran(capsys, emitted, root=root, tool=tool) == (2, "", ERROR + message)


@pytest.mark.parametrize("status", ["2", "15"])
def test_c05_any_other_exit_takes_the_detail_from_stdout(status, tmp_path, monkeypatch, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    tool = stand_in(tmp_path, monkeypatch, EXIT=status, ERR="")
    message = f"oasdiff failed for {emitted} (exit {status}): {{}}\n"
    assert ran(capsys, emitted, root=root, tool=tool) == (2, "", ERROR + message)


def test_c06_killed_by_a_signal(tmp_path, monkeypatch, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    tool = stand_in(tmp_path, monkeypatch, EXIT="-15")
    code, _, err = ran(capsys, emitted, root=root, tool=tool)
    assert code == 2 and "(exit -15)" in err


def test_c07_a_timeout(tmp_path, monkeypatch, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    tool = stand_in(tmp_path, monkeypatch, SLEEP="5")
    monkeypatch.setattr(mod(), "TIMEOUT_SECONDS", 0)
    started = time.monotonic()
    result = ran(capsys, emitted, root=root, tool=tool)
    assert time.monotonic() - started < 3
    assert result == (2, "", f"{ERROR}oasdiff timed out after 0s: {emitted}\n")


@pytest.mark.parametrize("name", ["no-such-oasdiff", "not-executable"])
def test_c08_a_tool_that_cannot_run(name, tmp_path, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    tool = tmp_path / name
    if name == "not-executable":
        tool.write_text("#!/bin/sh\n", encoding="utf-8")
        tool.chmod(0o644)
    code, out, err = ran(capsys, emitted, root=root, tool=tool)
    assert (code, out) == (2, "")
    assert err.startswith(f"{ERROR}could not run {tool}: ")


def test_c09_exit_0_with_a_report_passes_and_prints_none_of_it(tmp_path, monkeypatch, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    tool = stand_in(tmp_path, monkeypatch, OUT="paths:\n    deleted:\n        - /widgets\n")
    assert ran(capsys, emitted, root=root, tool=tool) == (0, passed(emitted, "ingest"), "")


@pytest.mark.parametrize(("report", "shown"), [("", ""), ("paths:\n\n\n", "paths:\n")])
def test_c10_exit_1_with_an_empty_report_still_fails(report, shown, tmp_path, monkeypatch, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    tool = stand_in(tmp_path, monkeypatch, EXIT="1", OUT=report)
    expected = (1, "", DIFFERS.format(emitted) + shown)
    assert ran(capsys, emitted, root=root, tool=tool) == expected


def test_c11_a_bundle_error_is_reported_and_the_tool_not_run(tmp_path, monkeypatch, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    error = importlib.import_module("scripts.contracts.bundle").BundleError

    def failing(contract, output):
        raise error("boom")

    tool = stand_in(tmp_path, monkeypatch)
    result = ran(capsys, emitted, root=root, tool=tool, bundler=failing)
    assert result == (2, "", f"{ERROR}could not bundle api/ingest/openapi.yaml: boom\n")
    assert calls(tmp_path) == []


def test_c12_a_real_failing_bundle(tmp_path, monkeypatch, capsys):
    root, emitted = split_plane(tmp_path), given(tmp_path)
    doc = root / "api" / "ingest" / "openapi.yaml"
    text = doc.read_text(encoding="utf-8")
    broken = text.replace("./paths/widgets.yaml", "./paths/nope.yaml")
    assert "./paths/widgets.yaml" in text and broken != text
    doc.write_text(broken, encoding="utf-8")
    code, out, err = ran(capsys, emitted, root=root, tool=stand_in(tmp_path, monkeypatch))
    assert (code, out) == (2, "")
    head = f"{ERROR}could not bundle api/ingest/openapi.yaml: redocly bundle failed for {doc}:\n"
    assert err.startswith(head) and "Can't resolve $ref" in err
    assert calls(tmp_path) == [] and list(tmp_path.rglob("ingest.yaml")) == []


def test_c13_a_failed_download_comes_before_the_bundler(tmp_path, monkeypatch, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    message = "could not download https://example.invalid/x: boom"

    def no_download():
        raise mod().OasdiffError(message)

    monkeypatch.setattr(mod(), "binary", no_download)
    result = ran(capsys, emitted, root=root, bundler=never("the bundler was called"))
    assert result == (2, "", f"{ERROR}{message}\n")


@pytest.mark.parametrize("case", ["argument", "document", "contract"])
def test_c14_nothing_is_started_for_a_bad_input(case, tmp_path, monkeypatch, capsys):
    emitted, empty = given(tmp_path), tmp_path / "empty"
    monkeypatch.setattr(mod(), "binary", never("the program was fetched"))
    argv, extra, expected = {
        "argument": (["x", "nope"], {}, f"{USAGE}; no such plane: nope\n"),
        "document": ([str(tmp_path / "nope.yaml"), "ingest"], {}, f"{ERROR}could not read "),
        "contract": (
            [str(emitted), "ingest"],
            {"root": empty},
            f"{ERROR}api/ingest/openapi.yaml is missing in {empty}\n",
        ),
    }[case]
    assert mod().main(argv, bundler=never("the bundler was called"), **extra) == 2
    err = capsys.readouterr().err
    assert err.startswith(expected) if case == "document" else err == expected


def test_c15_a_temporary_directory_that_cannot_be_created(tmp_path, monkeypatch, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    tool = stand_in(tmp_path, monkeypatch)

    def no_directory(*args, **kwargs):
        raise OSError("No space left on device")

    monkeypatch.setattr(tempfile, "TemporaryDirectory", no_directory)
    message = "could not create a temporary directory: No space left on device\n"
    assert ran(capsys, emitted, root=root, tool=tool) == (2, "", ERROR + message)
    assert calls(tmp_path) == []


def private_tmp(tmp_path: Path, monkeypatch) -> Path:
    private = tmp_path / "system"
    private.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(private))
    return private


@pytest.mark.parametrize(("status", "expected"), [("0", 0), ("1", 1), ("100", 2)])
def test_c16_nothing_is_left_behind(status, expected, tmp_path, monkeypatch, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    tool = stand_in(tmp_path, monkeypatch, EXIT=status)
    pattern = "kroker-diff-emitted-*"
    private = private_tmp(tmp_path, monkeypatch)
    left = set(private.glob(pattern))
    before = {path: path.stat().st_mtime_ns for path in root.rglob("*")}
    assert ran(capsys, emitted, root=root, tool=tool)[0] == expected
    assert set(private.glob(pattern)) == left
    assert Path(calls(tmp_path)[0][1][2]).parent.parent == private
    assert not Path(calls(tmp_path)[0][1][2]).parent.exists()
    assert {path: path.stat().st_mtime_ns for path in root.rglob("*")} == before


def written(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "served.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_c17_a_document_that_is_not_openapi_differs(real_oasdiff, tmp_path, capsys):
    path = written(tmp_path, "foo: bar\n")
    code, out, err = ran(capsys, path, root=one_plane(tmp_path), tool=real_oasdiff)
    assert (code, out) == (1, "")
    assert err.startswith(DIFFERS.format(path)) and "deleted" in err


def test_c18_an_empty_document_differs(real_oasdiff, tmp_path, capsys):
    path = written(tmp_path, "")
    code, out, err = ran(capsys, path, root=one_plane(tmp_path), tool=real_oasdiff)
    assert (code, out) == (1, "")
    assert err.startswith(DIFFERS.format(path)) and err != DIFFERS.format(path)


def test_c19_a_file_that_is_not_yaml_is_an_error(real_oasdiff, tmp_path, capsys):
    path = written(tmp_path, "openapi: 3.1.0\ninfo:\n  title: [\n")
    code, out, err = ran(capsys, path, root=one_plane(tmp_path), tool=real_oasdiff)
    assert (code, out) == (2, "")
    failed = f"{ERROR}oasdiff failed for {path} (exit 102): "
    assert err.startswith(f'{failed}Error: failed to load revision spec from "{path}": ')


def test_c20_the_document_vanishing_after_the_check(real_oasdiff, tmp_path, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    one = bundle(FIXTURES / "contract.yaml", tmp_path / "one.yaml")

    def vanishing(contract, output):
        emitted.unlink()
        return one

    code, out, err = ran(capsys, emitted, root=root, tool=real_oasdiff, bundler=vanishing)
    assert (code, out) == (2, "")
    failed = f"{ERROR}oasdiff failed for {emitted} (exit 102): "
    assert err.startswith(f'{failed}Error: failed to load revision spec from "{emitted}": ')


def test_c21_a_bundler_that_returns_nothing_there(real_oasdiff, tmp_path, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    gone = tmp_path / "never.yaml"
    result = ran(capsys, emitted, root=root, tool=real_oasdiff, bundler=lambda c, o: gone)
    assert result[:2] == (2, "")
    failed = f"{ERROR}oasdiff failed for {emitted} (exit 102): "
    assert result[2].startswith(f'{failed}Error: failed to load base spec from "{gone}": ')


def test_c22_only_the_named_plane_is_read(tmp_path, monkeypatch, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    (root / "api" / "control-plane" / "openapi.yaml").mkdir(parents=True)
    tool = stand_in(tmp_path, monkeypatch)
    assert ran(capsys, emitted, root=root, tool=tool)[0] == 0
    result = ran(capsys, emitted, "control-plane", root=root, tool=tool)
    message = f"api/control-plane/openapi.yaml is missing in {root}\n"
    assert result == (2, "", ERROR + message)
    assert len(calls(tmp_path)) == 1


def test_c23_no_argv_reads_sys_argv(tmp_path, monkeypatch, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    monkeypatch.setattr(sys, "argv", ["diff_emitted.py", str(emitted), "ingest"])
    assert mod().main(root=root, tool=stand_in(tmp_path, monkeypatch)) == 0
    assert capsys.readouterr() == (passed(emitted, "ingest"), "")


@pytest.mark.parametrize(
    ("status", "expected"),
    [("0", 0), ("1", 1), ("2", 2), ("3", 2), ("100", 2), ("102", 2), ("-15", 2)],
)
def test_c24_the_status_is_0_1_or_2(status, expected, tmp_path, monkeypatch, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    tool = stand_in(tmp_path, monkeypatch, EXIT=status)
    code, out, _ = ran(capsys, emitted, root=root, tool=tool)
    assert (code, out) == (expected, passed(emitted, "ingest") if expected == 0 else "")


def test_c25_the_temporary_directory_carries_its_prefix(tmp_path, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    names: list[str] = []

    def noting(contract, output):
        names.append(output.parent.name)
        raise importlib.import_module("scripts.contracts.bundle").BundleError("stop")

    ran(capsys, emitted, root=root, tool=tmp_path / "never-run", bundler=noting)
    assert len(names) == 1 and names[0].startswith("kroker-diff-emitted-")


def test_c26_undecodable_tool_output_is_not_a_crash(tmp_path, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    tool = tmp_path / "bytes-oasdiff"
    tool.write_bytes(b"#!/bin/sh\nprintf '\\377\\n'\nexit 1\n")
    tool.chmod(0o755)
    expected = (1, "", DIFFERS.format(emitted) + "�\n")
    assert ran(capsys, emitted, root=root, tool=tool) == expected


def test_c27_a_failing_cleanup_does_not_change_the_verdict(tmp_path, monkeypatch, capsys):
    root, emitted = one_plane(tmp_path), given(tmp_path)
    private_tmp(tmp_path, monkeypatch)
    tool = stand_in(tmp_path, monkeypatch, SWAP="1")
    assert ran(capsys, emitted, root=root, tool=tool) == (0, passed(emitted, "ingest"), "")
