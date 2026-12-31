"""P7 breaking-change gate (T024): happy path of `scripts/contracts/oasdiff.py`."""

import hashlib
import importlib
import io
import stat
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from scripts.contracts.bundle import REPO_ROOT

FIXTURES = Path(__file__).parent / "fixtures" / "oasdiff"
BASE = (FIXTURES / "base.yaml").read_text(encoding="utf-8")
HEAD = (FIXTURES / "head.yaml").read_text(encoding="utf-8")
DOCUMENT = "api/control-plane/openapi.yaml"
TAG = "api-v1.0.0"
PROGRAM = b"#!/bin/sh\necho oasdiff\n"
USAGE = "usage: oasdiff.py [--base REF] [<plane>...] — planes: control-plane, data-plane, ingest"
IDENTITY = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
CHANGE = (
    "1 changes: 1 error, 0 warning, 0 info\n"
    "error\t[request-property-became-required] at api/control-plane/openapi.yaml\n"
    "\tin API POST /widgets\n"
    "\t\tthe request property `note` became required"
)


def mod():
    return importlib.import_module("scripts.contracts.oasdiff")


def git(root: Path, *args: str) -> str:
    cmd = ["git", "-C", str(root), *IDENTITY, *args]
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.strip()


def repo(tmp_path: Path, files: dict[str, str], tag=None, annotated=False) -> Path:
    root = tmp_path / "repo"
    root.mkdir(parents=True)
    git(root, "init", "-q")
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "base")
    if tag is not None:
        git(root, "tag", *(["-a", "-m", "release"] if annotated else []), tag)
    return root


def standard(tmp_path: Path, tag=None) -> Path:
    root = repo(tmp_path, {DOCUMENT: BASE}, tag=tag)
    (root / DOCUMENT).write_text(HEAD, encoding="utf-8")
    return root


def archive(program: bytes, name: str = "oasdiff") -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for member, data, mode in (("LICENSE", b"MIT\n", 0o644), (name, program, 0o755)):
            info = tarfile.TarInfo(member)
            info.size, info.mode = len(data), mode
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def fake_build(data: bytes, name: str = "oasdiff", executable: str = "oasdiff"):
    archive_name = f"oasdiff_{mod().VERSION}_fake_{name}.tar.gz"
    return mod().Build(archive_name, hashlib.sha256(data).hexdigest(), executable)


def recorder(data: bytes):
    calls: list[str] = []
    return (lambda url: calls.append(url) or data), calls


@pytest.fixture(scope="session")
def real_oasdiff():
    return mod().binary()


def test_h01_constants_are_the_pinned_release():
    m = mod()
    assert m.VERSION == "1.41.0"
    assert m.TAG == TAG
    assert m.RELEASES == "https://github.com/oasdiff/oasdiff/releases/download"
    assert m.CACHE_DIR == REPO_ROOT / ".cache" / "oasdiff"
    assert (m.DOWNLOAD_TIMEOUT, m.TIMEOUT_SECONDS, m.GIT) == (120, 120, "git")


# fmt: off
TABLE = {
    ("linux", "amd64"): ("oasdiff_1.41.0_linux_amd64.tar.gz", "oasdiff",
        "96365453163118e6503eb71742643d9ee67f91aedbaadd1a1ce9c6213e3b71c7"),
    ("linux", "arm64"): ("oasdiff_1.41.0_linux_arm64.tar.gz", "oasdiff",
        "8d4b8ddd467440885675db918e229ab8db330111c6428eb864e7eb766a7f4071"),
    ("darwin", "amd64"): ("oasdiff_1.41.0_darwin_all.tar.gz", "oasdiff",
        "0452671a98a290ab7c5e49b274fdc77b34c5cdb595b4305cfdb64ae011f7f1ee"),
    ("darwin", "arm64"): ("oasdiff_1.41.0_darwin_all.tar.gz", "oasdiff",
        "0452671a98a290ab7c5e49b274fdc77b34c5cdb595b4305cfdb64ae011f7f1ee"),
    ("windows", "amd64"): ("oasdiff_1.41.0_windows_amd64.tar.gz", "oasdiff.exe",
        "dcacaa482ba2e5a783c7e5c7682a96e1d0d65180a897fc66f13e66dc814a7a83"),
    ("windows", "arm64"): ("oasdiff_1.41.0_windows_arm64.tar.gz", "oasdiff.exe",
        "3f09d256bf3344b0afafef1e7955c235326f6980055d11867702d97f24559a1b"),
}
# fmt: on


def test_h02_builds_has_the_six_keys_of_the_table():
    builds = mod().BUILDS
    assert {k: (b.archive, b.executable, b.sha256) for k, b in builds.items()} == TABLE
    assert len({b.sha256 for b in builds.values()}) == 5


def test_h03_build_for_maps_the_aliases_to_the_table():
    m = mod()
    linux = m.BUILDS[("linux", "amd64")]
    assert m.build_for("Linux", "x86_64") == m.build_for("linux", "amd64") == linux
    assert m.build_for("LINUX", "AMD64") == linux
    assert m.build_for("Linux", "aarch64") == m.BUILDS[("linux", "arm64")]
    darwin = m.BUILDS[("darwin", "arm64")]
    assert m.build_for("Darwin", "arm64") == m.build_for("Darwin", "ARM64") == darwin
    assert m.build_for("Windows", "AMD64") == m.BUILDS[("windows", "amd64")]
    assert m.build_for("windows", "ARM64") == m.BUILDS[("windows", "arm64")]


def test_h04_url_for_names_the_release_archive():
    assert mod().url_for(mod().BUILDS[("linux", "amd64")]) == (
        "https://github.com/oasdiff/oasdiff/releases/download/v1.41.0/"
        "oasdiff_1.41.0_linux_amd64.tar.gz"
    )


def test_h05_install_writes_the_program_and_nothing_else(tmp_path):
    data = archive(PROGRAM)
    build = fake_build(data)
    download, calls = recorder(data)
    cache = tmp_path / "cache"
    path = mod().install(build, cache=cache, download=download)
    assert path == cache / "1.41.0" / "oasdiff"
    assert path.read_bytes() == PROGRAM
    assert stat.S_IMODE(path.stat().st_mode) == 0o755
    assert set(cache.rglob("*")) == {cache / "1.41.0", path}
    assert calls == [mod().url_for(build)]


def test_h06_binary_downloads_once_then_uses_the_cache(tmp_path):
    data = archive(PROGRAM)
    download, calls = recorder(data)
    cache = tmp_path / "cache"
    build = fake_build(data)
    paths = [mod().binary(build, cache=cache, download=download) for _ in range(2)]
    assert paths == [cache / "1.41.0" / "oasdiff"] * 2
    assert len(calls) == 1


def test_h07_mode_follows_the_tag(tmp_path):
    m = mod()
    untagged = repo(tmp_path / "untagged", {DOCUMENT: BASE})
    tagged = repo(tmp_path / "tagged", {DOCUMENT: BASE}, tag=TAG)
    assert m.mode(untagged) == "report"
    assert m.mode(tagged) == "breaking"
    assert m.mode(tagged, tag="some-other-tag") == "report"


def test_h08_compare_finds_the_breaking_change(real_oasdiff, tmp_path):
    m = mod()
    root = standard(tmp_path)
    found, report = m.compare(real_oasdiff, m.commit(root, "HEAD"), DOCUMENT, root=root)
    assert found is True
    assert report == CHANGE


def test_h09_compare_on_an_unchanged_document_finds_nothing(real_oasdiff, tmp_path):
    root = repo(tmp_path, {DOCUMENT: BASE})
    head = mod().commit(root, "HEAD")
    assert mod().compare(real_oasdiff, head, DOCUMENT, root=root) == (False, "No changes detected")


def test_h10_main_in_report_mode_passes_end_to_end(real_oasdiff, tmp_path, capsys):
    root = standard(tmp_path)
    assert mod().main([], root=root, tool=real_oasdiff) == 0
    assert capsys.readouterr() == (
        "oasdiff control-plane: HEAD -> working tree\n"
        f"{CHANGE}\n"
        "oasdiff data-plane: not in HEAD, a new document\n"
        "oasdiff ingest: not in HEAD, a new document\n"
        "check oasdiff ok: report mode, 1 plane with breaking changes against HEAD "
        "(no api-v1.0.0 tag yet)\n",
        "",
    )


def test_h11_main_in_breaking_mode_fails_end_to_end(real_oasdiff, tmp_path, capsys):
    root = standard(tmp_path, tag=TAG)
    assert mod().main([], root=root, tool=real_oasdiff) == 1
    assert capsys.readouterr() == (
        "",
        "check oasdiff: breaking changes against api-v1.0.0 in 1 plane (control-plane)\n"
        f"control-plane:\n{CHANGE}\n",
    )


def test_h12_main_in_breaking_mode_passes_on_an_unchanged_tree(real_oasdiff, tmp_path, capsys):
    root = repo(tmp_path, {DOCUMENT: BASE}, tag=TAG)
    assert mod().main([], root=root, tool=real_oasdiff) == 0
    assert capsys.readouterr() == (
        "oasdiff control-plane: api-v1.0.0 -> working tree\n"
        "No changes detected\n"
        "oasdiff data-plane: not in api-v1.0.0, a new document\n"
        "oasdiff ingest: not in api-v1.0.0, a new document\n"
        "check oasdiff ok: no breaking changes against api-v1.0.0\n",
        "",
    )


def test_h13_base_flag_names_the_base(real_oasdiff, tmp_path, capsys):
    root = repo(tmp_path, {DOCUMENT: BASE})
    (root / DOCUMENT).write_text(HEAD, encoding="utf-8")
    git(root, "commit", "-qam", "head")
    assert mod().main(["--base", "HEAD~1"], root=root, tool=real_oasdiff) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "oasdiff control-plane: HEAD~1 -> working tree"
    assert lines[-1] == (
        "check oasdiff ok: report mode, 1 plane with breaking changes against HEAD~1 "
        "(no api-v1.0.0 tag yet)"
    )


def test_h14_plane_arguments_select_and_order_the_planes(real_oasdiff, tmp_path, capsys):
    m = mod()
    root = standard(tmp_path)
    assert m.main(["ingest"], root=root, tool=real_oasdiff) == 0
    assert capsys.readouterr().out == (
        "oasdiff ingest: not in HEAD, a new document\n"
        "check oasdiff ok: report mode, 0 planes with breaking changes against HEAD "
        "(no api-v1.0.0 tag yet)\n"
    )
    assert m.main(["ingest", "control-plane", "ingest"], root=root, tool=real_oasdiff) == 0
    out = capsys.readouterr().out
    assert out.count("oasdiff ingest:") == 1
    assert out.index("oasdiff ingest:") < out.index("oasdiff control-plane:")


@pytest.mark.parametrize(
    ("argv", "reason"),
    [
        (["nope"], "no such plane: nope"),
        (["--base"], "--base needs a reference"),
        (["--wat"], "unknown option: --wat"),
    ],
)
def test_h15_usage_errors_return_2_before_anything_runs(argv, reason, tmp_path, capsys):
    # The tool path does not exist: an argument error must not reach it.
    code = mod().main(argv, root=tmp_path, tool=str(tmp_path / "no-tool"))
    assert (code, capsys.readouterr()) == (2, ("", f"{USAGE}; {reason}\n"))


def test_h16_commit_and_in_commit_read_the_base(tmp_path):
    m = mod()
    root = repo(tmp_path, {DOCUMENT: BASE})
    base = m.commit(root, "HEAD")
    assert base == git(root, "rev-parse", "HEAD")
    assert m.in_commit(root, base, DOCUMENT) is True
    assert m.in_commit(root, base, "api/ingest/openapi.yaml") is False


def test_h17_run_as_a_script_refuses_an_unknown_plane():
    command = [sys.executable, "scripts/contracts/oasdiff.py", "nope"]
    result = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True)
    assert result.stdout == ""
    assert result.stderr == f"{USAGE}; no such plane: nope\n"
    assert result.returncode == 2


def test_own2_an_annotated_tag_also_selects_breaking_mode(tmp_path):
    root = repo(tmp_path, {DOCUMENT: BASE}, tag=TAG, annotated=True)
    assert mod().mode(root=root) == "breaking"


# ---- failure paths (qa-chaos) ----
import dataclasses
import http.client
import json
import urllib.error

PLANES = ("control-plane", "data-plane", "ingest")
THREE = {f"api/{plane}/openapi.yaml": BASE for plane in PLANES}
ERROR = "check oasdiff: error: "
FIRST_FAILED = f"{ERROR}oasdiff failed for {DOCUMENT} (exit "
STAND_IN = r"""#!{python}
import json, os, sys, time
time.sleep(float(os.environ.get("FAKE_OASDIFF_SLEEP", "0")))
with open(os.environ["FAKE_OASDIFF_LOG"], "a") as log:
    log.write(json.dumps([os.getcwd(), sys.argv[1:]]) + "\n")
if sys.argv[-1] == os.environ.get("FAKE_OASDIFF_FAIL_DOCUMENT"):
    code = 102
else:
    code = int(os.environ.get("FAKE_OASDIFF_EXIT", "0"))
sys.stdout.write(os.environ.get("FAKE_OASDIFF_OUT", "No changes detected\n"))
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


def tar_of(*members: tuple[str, bytes | None]) -> bytes:
    """A tar.gz of (name, data) members; data None makes a directory."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, data in members:
            info = tarfile.TarInfo(name)
            info.type = tarfile.DIRTYPE if data is None else tarfile.REGTYPE
            info.size = len(data or b"")
            tar.addfile(info, None if data is None else io.BytesIO(data))
    return buffer.getvalue()


def refused(build, data: bytes, cache: Path) -> str:
    with pytest.raises(mod().OasdiffError) as caught:
        mod().install(build, cache=cache, download=lambda url: data)
    return str(caught.value)


def test_c01_a_checksum_mismatch_is_an_error_never_a_skip(tmp_path):
    data = archive(b"program")
    build, bad = fake_build(data), data + b"tampered"
    assert refused(build, bad, tmp_path / "cache") == (
        f"checksum mismatch for {build.archive}: expected {build.sha256}, "
        f"got {hashlib.sha256(bad).hexdigest()}"
    )
    assert not (tmp_path / "cache").exists()


@pytest.mark.parametrize(
    "error",
    [
        urllib.error.URLError("no route to host"),
        TimeoutError("timed out"),
        http.client.IncompleteRead(b"partial"),
        ValueError("unknown url type"),
    ],
    ids=["url", "timeout", "incomplete", "value"],
)
def test_c02_a_failing_download_is_reported_not_leaked(error, tmp_path):
    build = fake_build(b"x")

    def download(url):
        raise error

    with pytest.raises(mod().OasdiffError) as caught:
        mod().install(build, cache=tmp_path / "cache", download=download)
    assert str(caught.value) == f"could not download {mod().url_for(build)}: {error}"
    assert not (tmp_path / "cache").exists()


def test_c03_the_real_fetch_on_a_closed_port(tmp_path, monkeypatch):
    monkeypatch.setattr(mod(), "RELEASES", "http://127.0.0.1:1")
    with pytest.raises(mod().OasdiffError) as caught:
        mod().install(fake_build(b"x"), cache=tmp_path / "cache", download=mod().fetch)
    assert str(caught.value).startswith("could not download http://127.0.0.1:1/v1.41.0/")


def test_c04_a_machine_with_no_build_downloads_nothing(tmp_path, monkeypatch):
    m = mod()
    for system, machine in (("SunOS", "sparc"), ("Linux", "riscv64")):
        with pytest.raises(m.OasdiffError) as caught:
            m.build_for(system, machine)
        assert str(caught.value) == f"no oasdiff 1.41.0 build for {system}/{machine}"
    monkeypatch.setattr(m, "current_platform", lambda: ("SunOS", "sparc"))
    download, asked = recorder(b"x")
    with pytest.raises(m.OasdiffError) as caught:
        m.binary(cache=tmp_path / "cache", download=download)
    assert str(caught.value) == "no oasdiff 1.41.0 build for SunOS/sparc"
    assert asked == [] and not (tmp_path / "cache").exists()


@pytest.mark.parametrize(
    ("data", "why"),
    [
        (b"not an archive", ": not a tar.gz archive"),
        (tar_of(("LICENSE", b"MIT\n")), ""),
        (tar_of(("oasdiff", None), ("LICENSE", b"MIT\n")), ""),
        (archive(PROGRAM)[:16], ": not a tar.gz archive"),
    ],
    ids=["c05_not_a_tar", "c06_license_only", "c07_directory", "c05_truncated"],
)
def test_c05_c07_an_archive_without_the_program(data, why, tmp_path):
    build = fake_build(data)
    assert refused(build, data, tmp_path / "cache") == f"{build.archive} holds no oasdiff{why}"
    assert not (tmp_path / "cache").exists()


def test_c08_a_failed_install_leaves_a_good_cache_alone(tmp_path):
    data, cache = archive(PROGRAM), tmp_path / "cache"
    good = mod().install(fake_build(data), cache=cache, download=lambda url: data)
    before = (good.read_bytes(), good.stat().st_mtime_ns)
    junk = fake_build(b"junk")
    message = f"{junk.archive} holds no oasdiff: not a tar.gz archive"
    assert refused(junk, b"junk", cache) == message
    assert (good.read_bytes(), good.stat().st_mtime_ns) == before
    assert list(good.parent.iterdir()) == [good]


def test_c22_an_upper_case_digest_does_not_match(tmp_path):
    data = archive(b"program")
    build = fake_build(data)
    upper = dataclasses.replace(build, sha256=build.sha256.upper())
    assert refused(upper, data, tmp_path / "cache") == (
        f"checksum mismatch for {build.archive}: expected {upper.sha256}, got {build.sha256}"
    )


def test_c09_the_exact_command_once_per_plane_in_order(tmp_path, monkeypatch):
    root = repo(tmp_path, THREE, tag=TAG)
    (root / "later.txt").write_text("later\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "later")
    base = git(root, "rev-parse", TAG)
    tool = stand_in(tmp_path, monkeypatch)
    assert mod().main([], root=root, tool=tool) == 0
    command = [str(tool), "breaking", "--color", "never", "--fail-on", "err"]
    documents = [f"api/{plane}/openapi.yaml" for plane in PLANES]
    assert calls(tmp_path) == [[str(root), [*command[1:], f"{base}:{d}", d]] for d in documents]


@pytest.mark.parametrize("tag", [None, TAG], ids=["untagged", "tagged"])
def test_c10_exit_102_is_an_error_in_both_modes(tag, tmp_path, monkeypatch, capsys):
    root = standard(tmp_path, tag)
    err = 'Error: failed to load revision spec from "x"\n'
    tool = stand_in(tmp_path, monkeypatch, EXIT="102", ERR=err)
    assert mod().main([], root=root, tool=tool) == 2
    assert capsys.readouterr() == ("", f"{FIRST_FAILED}102): {err}")


@pytest.mark.parametrize("code", ["100", "2", "15", "-15"])
def test_c11_any_other_exit_is_an_error(code, tmp_path, monkeypatch, capsys):
    root = standard(tmp_path)
    tool = stand_in(tmp_path, monkeypatch, EXIT=code)
    assert mod().main([], root=root, tool=tool) == 2
    out, err = capsys.readouterr()
    assert out == ""
    if code == "-15":
        assert "(exit -15)" in err
    else:
        assert err == f"{FIRST_FAILED}{code}): No changes detected\n"


def test_c12_a_timeout(tmp_path, monkeypatch, capsys):
    root = standard(tmp_path)
    tool = stand_in(tmp_path, monkeypatch, SLEEP="5")
    monkeypatch.setattr(mod(), "mode", lambda *args, **kwargs: "report")
    monkeypatch.setattr(mod(), "commit", lambda *args, **kwargs: "0" * 40)
    monkeypatch.setattr(mod(), "in_commit", lambda *args, **kwargs: True)
    monkeypatch.setattr(mod(), "TIMEOUT_SECONDS", 0)
    assert mod().main([], root=root, tool=tool) == 2
    assert capsys.readouterr() == ("", f"{ERROR}oasdiff timed out after 0s: {DOCUMENT}\n")


def test_c13_a_tool_that_does_not_exist(tmp_path, capsys):
    tool = tmp_path / "no-such-oasdiff"
    assert mod().main([], root=standard(tmp_path), tool=tool) == 2
    out, err = capsys.readouterr()
    assert out == "" and err.startswith(f"{ERROR}could not run {tool}: ")


def test_c14_git_that_cannot_start(tmp_path, monkeypatch, capsys):
    root = standard(tmp_path)
    tool = stand_in(tmp_path, monkeypatch)
    monkeypatch.setattr(mod(), "GIT", "no-such-git")
    assert mod().main([], root=root, tool=tool) == 2
    out, err = capsys.readouterr()
    assert out == "" and err.startswith(f"{ERROR}could not run git in {root}: ")


def test_c18_a_base_that_does_not_exist(tmp_path, monkeypatch, capsys):
    root = standard(tmp_path)
    tool = stand_in(tmp_path, monkeypatch)
    assert mod().main(["--base", "no-such-ref"], root=root, tool=tool) == 2
    message = f"could not resolve no-such-ref in {root}: fatal: Needed a single revision"
    assert capsys.readouterr() == ("", f"{ERROR}{message}\n")


def test_c19_a_root_that_is_not_a_repository(tmp_path, monkeypatch, capsys):
    there = tmp_path / "empty"
    there.mkdir()
    assert mod().main([], root=there, tool=stand_in(tmp_path, monkeypatch)) == 2
    out, err = capsys.readouterr()
    assert out == "" and err.startswith(f"{ERROR}could not resolve HEAD in {there}: ")
    assert "not a git repository" in err


def test_c15_an_annotated_tag_is_breaking_mode(real_oasdiff, tmp_path, capsys):
    root = repo(tmp_path, {DOCUMENT: BASE}, tag=TAG, annotated=True)
    (root / DOCUMENT).write_text(HEAD, encoding="utf-8")
    assert mod().main([], root=root, tool=real_oasdiff) == 1
    first = capsys.readouterr().err.splitlines()[0]
    assert first == "check oasdiff: breaking changes against api-v1.0.0 in 1 plane (control-plane)"


def test_c24_only_that_tag_switches_the_mode(real_oasdiff, tmp_path, capsys):
    root = standard(tmp_path)
    git(root, "tag", "v1.0.0")
    assert mod().main([], root=root, tool=real_oasdiff) == 0
    assert capsys.readouterr().out.splitlines()[-1].endswith("(no api-v1.0.0 tag yet)")


@pytest.mark.parametrize("tag", [None, TAG], ids=["untagged", "tagged"])
def test_c16_a_document_removed_from_the_tree(tag, real_oasdiff, tmp_path, capsys):
    root = standard(tmp_path, tag)
    (root / DOCUMENT).unlink()
    assert mod().main([], root=root, tool=real_oasdiff) == 2
    reason = f'Error: failed to load revision spec from "{DOCUMENT}": open {DOCUMENT}: '
    assert capsys.readouterr() == ("", f"{FIRST_FAILED}102): {reason}no such file or directory\n")


def test_c17_a_document_newer_than_the_tag_is_new(tmp_path, monkeypatch, capsys):
    root = standard(tmp_path, TAG)
    (root / DOCUMENT).write_text(BASE, encoding="utf-8")
    (root / "api/data-plane").mkdir()
    (root / "api/data-plane/openapi.yaml").write_text("new\n", encoding="utf-8")
    tool = stand_in(tmp_path, monkeypatch)
    assert mod().main(["control-plane", "data-plane"], root=root, tool=tool) == 0
    assert capsys.readouterr().out == (
        "oasdiff control-plane: api-v1.0.0 -> working tree\n"
        "No changes detected\n"
        "oasdiff data-plane: not in api-v1.0.0, a new document\n"
        "check oasdiff ok: no breaking changes against api-v1.0.0\n"
    )
    assert [argv[-1] for _, argv in calls(tmp_path)] == [DOCUMENT]


def test_c21_a_compatible_change_passes_in_breaking_mode(real_oasdiff, tmp_path, capsys):
    root = repo(tmp_path, {DOCUMENT: BASE}, tag=TAG)
    old = "        note:\n          type: string\n    WidgetCreate:"
    extra = "        extra:\n          type: string\n"
    changed = BASE.replace(old, old.replace("    WidgetCreate:", extra + "    WidgetCreate:"))
    assert changed != BASE
    (root / DOCUMENT).write_text(changed, encoding="utf-8")
    assert mod().main([], root=root, tool=real_oasdiff) == 0
    assert capsys.readouterr() == (
        "oasdiff control-plane: api-v1.0.0 -> working tree\n"
        "No breaking changes to report, but the specs are different.\n"
        "Run 'oasdiff diff' to see structural differences.\n"
        "oasdiff data-plane: not in api-v1.0.0, a new document\n"
        "oasdiff ingest: not in api-v1.0.0, a new document\n"
        "check oasdiff ok: no breaking changes against api-v1.0.0\n",
        "",
    )


def test_c23_an_error_on_a_later_plane_leaves_stdout_empty(tmp_path, monkeypatch, capsys):
    root = repo(tmp_path, THREE)
    last = "api/ingest/openapi.yaml"
    tool = stand_in(tmp_path, monkeypatch, FAIL_DOCUMENT=last)
    assert mod().main([], root=root, tool=tool) == 2
    message = f"oasdiff failed for {last} (exit 102): No changes detected"
    assert capsys.readouterr() == ("", f"{ERROR}{message}\n")


@pytest.mark.parametrize(
    ("argv", "reason"),
    [
        (["--base", "a", "--base", "b"], "--base given twice"),
        (["--base="], "--base needs a reference"),
        (["--base", "--wat"], "--base needs a reference"),
        (["-x"], "unknown option: -x"),
        (["--base", "-x"], "--base needs a reference"),
    ],
)
def test_c20_argument_errors(argv, reason, tmp_path, capsys):
    assert mod().main(argv, root=tmp_path, tool=str(tmp_path / "no-tool")) == 2
    assert capsys.readouterr() == ("", f"{USAGE}; {reason}\n")


def test_c25_an_argument_error_downloads_nothing(tmp_path, monkeypatch, capsys):
    fetched: list[int] = []
    monkeypatch.setattr(mod(), "binary", lambda *args, **kwargs: fetched.append(1))
    assert mod().main(["nope"], root=tmp_path) == 2
    assert capsys.readouterr() == ("", f"{USAGE}; no such plane: nope\n")
    assert fetched == []


def test_c26_a_failed_write_leaves_no_temporary_file(tmp_path):
    data, cache = archive(PROGRAM), tmp_path / "cache"
    target = cache / "1.41.0" / "oasdiff"
    target.mkdir(parents=True)
    assert refused(fake_build(data), data, cache).startswith(f"could not write {target}: ")
    assert list(target.parent.iterdir()) == [target]


def test_c27_base_does_not_lift_the_gate(tmp_path, monkeypatch, capsys):
    tool = stand_in(tmp_path, monkeypatch, EXIT="1")
    root = standard(tmp_path / "tagged", TAG)
    assert mod().main(["--base", "HEAD"], root=root, tool=tool) == 1
    head = "check oasdiff: breaking changes against HEAD in 1 plane (control-plane)\n"
    assert capsys.readouterr() == ("", f"{head}control-plane:\nNo changes detected\n")
    root = standard(tmp_path / "untagged")
    assert mod().main(["--base", "HEAD"], root=root, tool=tool) == 0


def test_c28_a_branch_named_like_the_tag_is_not_the_tag(tmp_path):
    root = repo(tmp_path, {DOCUMENT: BASE})
    git(root, "branch", TAG)
    assert mod().mode(root=root) == "report"


def test_c29_a_cache_that_cannot_hold_the_program(tmp_path):
    data, cache = archive(PROGRAM), tmp_path / "cache"
    cache.write_text("not a directory", encoding="utf-8")
    message = refused(fake_build(data), data, cache)
    assert message.startswith(f"could not write {cache / '1.41.0' / 'oasdiff'}: ")
    assert cache.read_text(encoding="utf-8") == "not a directory"


def test_c30_the_plural_forms(tmp_path, monkeypatch, capsys):
    tool = stand_in(tmp_path, monkeypatch, EXIT="1")
    root = repo(tmp_path, THREE, tag=TAG)
    assert mod().main(["ingest", "data-plane"], root=root, tool=tool) == 1
    head = "check oasdiff: breaking changes against api-v1.0.0 in 2 planes (ingest, data-plane)\n"
    reports = "ingest:\nNo changes detected\ndata-plane:\nNo changes detected\n"
    assert capsys.readouterr() == ("", head + reports)
    root = repo(tmp_path / "untagged", THREE)
    assert mod().main([], root=root, tool=tool) == 0
    assert capsys.readouterr().out.splitlines()[-1] == (
        "check oasdiff ok: report mode, 3 planes with breaking changes against HEAD "
        "(no api-v1.0.0 tag yet)"
    )


def test_c31_the_arguments_as_read():
    read = mod()._arguments
    argv = ["--base=HEAD~1", "ingest", "control-plane", "ingest"]
    assert read(argv) == ("HEAD~1", ("ingest", "control-plane"))
    assert read([]) == (None, PLANES)
    assert read(["--base", "origin/main"]) == ("origin/main", PLANES)


REPORT_OK = "check oasdiff ok: report mode, 0 planes with breaking changes against HEAD "
REPORT_OK += "(no api-v1.0.0 tag yet)"


def test_c32_main_with_no_tool_takes_the_program_from_binary(tmp_path, monkeypatch, capsys):
    tool, root = stand_in(tmp_path, monkeypatch), repo(tmp_path, THREE)
    asked: list = []
    monkeypatch.setattr(mod(), "binary", lambda *a, **k: asked.append((a, k)) or tool)
    assert mod().main([], root=root) == 0
    assert asked == [((), {})]
    ran = [(cwd, argv[-1]) for cwd, argv in calls(tmp_path)]
    assert ran == [(str(root), f"api/{plane}/openapi.yaml") for plane in PLANES]
    lines = [f"oasdiff {plane}: HEAD -> working tree\nNo changes detected\n" for plane in PLANES]
    assert capsys.readouterr() == ("".join(lines) + REPORT_OK + "\n", "")


def test_c33_fetch_gives_urlopen_its_timeout(monkeypatch):
    asked: list = []

    def urlopen(url, timeout=None):
        asked.append((url, timeout))
        return io.BytesIO(b"payload")

    monkeypatch.setattr(mod(), "urlopen", urlopen)
    assert mod().fetch("http://example.invalid/x") == b"payload"
    assert asked == [("http://example.invalid/x", mod().DOWNLOAD_TIMEOUT)]


@pytest.mark.parametrize(
    ("case", "kind", "linkname", "held"),
    [
        ("symlink", tarfile.SYMTYPE, "LICENSE", None),
        ("hardlink", tarfile.LNKTYPE, "LICENSE", None),
        ("unknown-type", b"Z", "", PROGRAM),
    ],
    ids=["symlink", "hardlink", "unknown-type"],
)
def test_c34_a_member_that_is_not_a_regular_file(case, kind, linkname, held, tmp_path):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        license_info = tarfile.TarInfo("LICENSE")
        license_info.size = 4
        tar.addfile(license_info, io.BytesIO(b"MIT\n"))
        info = tarfile.TarInfo("oasdiff")
        info.type, info.linkname, info.size = kind, linkname, len(held or b"")
        tar.addfile(info, None if held is None else io.BytesIO(held))
    data = buffer.getvalue()
    build = fake_build(data, name=case)
    assert refused(build, data, tmp_path / "cache") == f"{build.archive} holds no oasdiff"
    assert not (tmp_path / "cache").exists()


@pytest.mark.parametrize("name", ["not-oasdiff", "bin/oasdiff", "./oasdiff"])
def test_c35_a_member_named_almost_like_the_executable(name, tmp_path):
    data = tar_of(("LICENSE", b"MIT\n"), (name, PROGRAM))
    build = fake_build(data)
    assert refused(build, data, tmp_path / "cache") == f"{build.archive} holds no oasdiff"
    assert not (tmp_path / "cache").exists()


def test_c36_the_temporary_file_is_made_beside_the_target(tmp_path, monkeypatch):
    data, cache = archive(PROGRAM), tmp_path / "cache"
    asked: list = []
    real = mod().tempfile.mkstemp

    def mkstemp(*args, **kwargs):
        asked.append((args, kwargs))
        return real(*args, **kwargs)

    monkeypatch.setattr(mod().tempfile, "mkstemp", mkstemp)
    installed = mod().install(fake_build(data), cache=cache, download=lambda url: data)
    assert installed == cache / "1.41.0" / "oasdiff"
    assert asked == [((), {"dir": installed.parent, "prefix": ".oasdiff."})]
    assert list(installed.parent.iterdir()) == [installed]


def test_c37_git_that_times_out(tmp_path, monkeypatch, capsys):
    root, tool = standard(tmp_path), stand_in(tmp_path, monkeypatch)
    expired = subprocess.TimeoutExpired(["git", "rev-parse"], 5)

    def run(*args, **kwargs):
        raise expired

    monkeypatch.setattr(subprocess, "run", run)
    assert mod().main([], root=root, tool=tool) == 2
    assert capsys.readouterr() == ("", f"{ERROR}could not run git in {root}: {expired}\n")
    assert calls(tmp_path) == []


def test_c38_an_annotated_tag_resolves_to_its_commit(tmp_path):
    root = repo(tmp_path, {DOCUMENT: BASE}, tag=TAG, annotated=True)
    head, tag_object = git(root, "rev-parse", "HEAD"), git(root, "rev-parse", TAG)
    assert tag_object != head
    assert mod().commit(root, TAG) == head
    assert mod().commit(root, f"refs/tags/{TAG}") == head


def test_c39_a_failing_ls_tree_is_an_error(tmp_path):
    root = standard(tmp_path)
    assert mod().in_commit(root, git(root, "rev-parse", "HEAD"), DOCUMENT) is True
    command = ["git", "-C", str(root), "ls-tree", "--name-only", "0" * 40, "--", DOCUMENT]
    own = subprocess.run(command, capture_output=True, text=True)
    assert own.returncode != 0 and own.stderr.startswith("fatal:")
    with pytest.raises(mod().OasdiffError) as caught:
        mod().in_commit(root, "0" * 40, DOCUMENT)
    assert str(caught.value) == f"git ls-tree failed in {root}: {own.stderr.splitlines()[0]}"


def test_c40_a_tag_that_names_no_commit_is_not_the_release(tmp_path, monkeypatch, capsys):
    root = standard(tmp_path)
    git(root, "tag", TAG, git(root, "rev-parse", f"HEAD:{DOCUMENT}"))
    assert git(root, "rev-parse", "--verify", f"refs/tags/{TAG}")
    assert mod().mode(root=root) == "report"
    assert mod().main([], root=root, tool=stand_in(tmp_path, monkeypatch)) == 0
    assert capsys.readouterr().out.splitlines()[-1] == REPORT_OK


# --- CR-P3-02 §6.2 option 1: a response-property-enum-value-added finding on a property that
# carries x-open-enum: true is not breaking; any other finding stays breaking. ---------------------


def _enum(name: str, values: list[str], open_enum: bool) -> str:
    extension = "\n          x-open-enum: true" if open_enum else ""
    return (
        f"        {name}:\n          type: string\n          enum: [{', '.join(values)}]{extension}"
    )


def _widget(*properties: str) -> str:
    body = "\n".join(properties)
    return f"""openapi: 3.0.3
info: {{title: T, version: 1.0.0}}
paths:
  /widgets/{{id}}:
    get:
      operationId: widgets_getWidget
      parameters:
        - {{name: id, in: path, required: true, schema: {{type: string}}}}
      responses:
        '200':
          description: ok
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Widget'
components:
  schemas:
    Widget:
      type: object
      properties:
{body}
"""


def _compare_head(tmp_path: Path, tool, base: str, head: str) -> tuple[bool, str]:
    root = repo(tmp_path, {DOCUMENT: base})
    (root / DOCUMENT).write_text(head, encoding="utf-8")
    return mod().compare(tool, "HEAD", DOCUMENT, root=root)


def test_s62_a_growth_of_an_open_enum_on_a_response_is_not_breaking(tmp_path, real_oasdiff):
    base = _widget(_enum("kind", ["a", "b"], open_enum=True))
    head = _widget(_enum("kind", ["a", "b", "c"], open_enum=True))
    breaking, report = _compare_head(tmp_path, real_oasdiff, base, head)
    assert breaking is False, report


def test_s62_b_growth_of_a_closed_enum_on_a_response_stays_breaking(tmp_path, real_oasdiff):
    base = _widget(_enum("kind", ["a", "b"], open_enum=False))
    head = _widget(_enum("kind", ["a", "b", "c"], open_enum=False))
    breaking, report = _compare_head(tmp_path, real_oasdiff, base, head)
    assert breaking is True
    assert "response-property-enum-value-added" in report


def test_s62_c_open_growth_beside_closed_growth_is_still_breaking(tmp_path, real_oasdiff):
    base = _widget(_enum("kind", ["a", "b"], True), _enum("size", ["s", "m"], False))
    head = _widget(_enum("kind", ["a", "b", "c"], True), _enum("size", ["s", "m", "l"], False))
    breaking, report = _compare_head(tmp_path, real_oasdiff, base, head)
    assert breaking is True
    assert "the `size` response property" in report


# --- T424 review blockers: _open_enum_at / _only_open_growth -------------------------------------


def _block(name: str, values: list[str], open_enum: bool) -> str:
    """An enum written as a block sequence: the layout whose lines revisionSource points into."""
    marker = "\n          x-open-enum: true" if open_enum else ""
    items = "".join(f"\n            - {value}" for value in values)
    return f"        {name}:\n          type: string{marker}\n          enum:{items}"


def _marked(name: str, values: list[str], marker: str) -> str:
    """A flow enum whose ``x-open-enum`` is written exactly as `marker` (its YAML spelling)."""
    return (
        f"        {name}:\n          type: string\n"
        f"          enum: [{', '.join(values)}]\n          x-open-enum: {marker}"
    )


def test_t01_a_closed_response_enum_that_the_head_marks_open_stays_breaking(tmp_path, real_oasdiff):
    """A closed enum does not turn open because the head marks it so: consumers were promised the
    closed set, and growing it is breaking whatever the head now says."""
    base = _widget(_enum("kind", ["a", "b"], open_enum=False))
    head = _widget(_enum("kind", ["a", "b", "c"], open_enum=True))
    breaking, report = _compare_head(tmp_path, real_oasdiff, base, head)
    assert breaking is True, report
    assert "response-property-enum-value-added" in report


def test_t02_an_open_enum_in_block_style_in_both_documents_stays_non_breaking(
    tmp_path, real_oasdiff
):
    """Guard: the block layout of an open enum, unchanged in both documents, still grows freely."""
    base = _widget(_block("kind", ["a", "b"], open_enum=True))
    head = _widget(_block("kind", ["a", "b", "c"], open_enum=True))
    breaking, report = _compare_head(tmp_path, real_oasdiff, base, head)
    assert breaking is False, report


def test_t03_a_block_open_marker_does_not_reach_a_closed_enum_on_the_next_line(tmp_path):
    """A block enum's range runs to the next key. The flow enum on that line is closed: it must
    not take the open marker of the block above it."""
    document = tmp_path / "openapi.yaml"
    document.write_text(
        "kind:\n  type: string\n  x-open-enum: true\n  enum:\n    - a\n    - b\n"
        "  extras: {enum: [x, y]}\n",
        encoding="utf-8",
    )
    assert mod()._open_enum_at(document, 4) is True  # the open enum itself: the guard
    assert mod()._open_enum_at(document, 7) is False


def test_t04_a_quoted_marker_in_the_head_is_not_open(tmp_path, real_oasdiff):
    """x-open-enum: "true" is a string, not the marker. The head's growth of an enum that is open
    in the base, with the head's marker quoted, is breaking."""
    base = _widget(_enum("kind", ["a", "b"], open_enum=True))
    head = _widget(_marked("kind", ["a", "b", "c"], '"true"'))
    breaking, report = _compare_head(tmp_path, real_oasdiff, base, head)
    assert breaking is True, report
    assert "response-property-enum-value-added" in report


@pytest.mark.parametrize(
    ("marker", "open_enum"),
    [("true", True), ("True", True), ('"true"', False), ("'true'", False)],
    ids=["bool", "capitalised-bool", "double-quoted", "single-quoted"],
)
def test_t05_only_the_yaml_boolean_marks_an_enum_open(tmp_path, marker, open_enum):
    """The marker is the YAML boolean (true, or True as YAML 1.1 resolves it); a quoted string is
    not. The check reads the scalar's resolved tag, not its text."""
    document = tmp_path / "openapi.yaml"
    document.write_text(f"kind:\n  x-open-enum: {marker}\n  enum: [a, b]\n", encoding="utf-8")
    assert mod()._open_enum_at(document, 3) is open_enum


# --- T407c (CR-P3-04 §4(i)): the one signed-off finding, POST /bootstrap/owner ------------------

BOOTSTRAP = """openapi: 3.1.0
info: {title: Install, version: '1'}
paths:
  /bootstrap/owner:
    post:
      operationId: identity_bootstrapOwner
      x-kroker-public: true
      security: []
      requestBody:
        content:
          application/json:
            schema:
              type: object
              properties:
                bootstrap_token: {type: string}
      responses:
        '201': {description: created}
  /widgets:
    post:
      operationId: widgets_create
      security: []
      responses:
        '201': {description: created}
components:
  securitySchemes:
    sessionCookie: {type: apiKey, in: cookie, name: kroker_session}
"""
BOOTSTRAP_SECURED = BOOTSTRAP.replace(
    "      x-kroker-public: true\n      security: []\n",
    "      security:\n        - sessionCookie: []\n",
)
WIDGETS_SECURED = BOOTSTRAP.replace(
    "      operationId: widgets_create\n      security: []\n",
    "      operationId: widgets_create\n      security:\n        - sessionCookie: []\n",
)
BOTH_SECURED = BOOTSTRAP_SECURED.replace(
    "      operationId: widgets_create\n      security: []\n",
    "      operationId: widgets_create\n      security:\n        - sessionCookie: []\n",
)
REQUIRED_TOKEN = BOOTSTRAP_SECURED.replace(
    "              type: object\n",
    "              type: object\n              required: [bootstrap_token]\n",
)
RULE = "api-security-anonymous-access-removed"


def test_o01_the_signed_off_anonymous_removal_on_the_bootstrap_is_tolerated(tmp_path, real_oasdiff):
    breaking, report = _compare_head(tmp_path, real_oasdiff, BOOTSTRAP, BOOTSTRAP_SECURED)
    assert breaking is False, report


def test_o02_the_same_rule_on_another_operation_still_fails(tmp_path, real_oasdiff):
    breaking, report = _compare_head(tmp_path, real_oasdiff, BOOTSTRAP, WIDGETS_SECURED)
    assert breaking is True and RULE in report and "/widgets" in report, report


def test_o03_the_bootstrap_finding_beside_another_rule_on_it_still_fails(tmp_path, real_oasdiff):
    breaking, report = _compare_head(tmp_path, real_oasdiff, BOOTSTRAP, REQUIRED_TOKEN)
    assert breaking is True and "request-property-became-required" in report, report


def test_o04_the_bootstrap_and_another_operation_together_still_fail(tmp_path, real_oasdiff):
    breaking, report = _compare_head(tmp_path, real_oasdiff, BOOTSTRAP, BOTH_SECURED)
    assert breaking is True and "/widgets" in report, report


@pytest.mark.parametrize(
    ("head", "code"), [(BOOTSTRAP_SECURED, 0), (WIDGETS_SECURED, 1)], ids=["tolerated", "other"]
)
def test_o05_the_gate_passes_only_the_tolerated_finding(head, code, tmp_path, real_oasdiff, capsys):
    root = repo(tmp_path, {DOCUMENT: BOOTSTRAP}, tag=TAG)
    (root / DOCUMENT).write_text(head, encoding="utf-8")
    assert mod().main(["control-plane"], root=root, tool=real_oasdiff) == code
    out = capsys.readouterr().out
    assert ("no breaking changes against api-v1.0.0" in out) is (code == 0), out
