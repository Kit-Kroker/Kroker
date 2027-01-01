"""027 BE-4, the gateway's object-store credential (card 2026-12-31, option A): the chaos rows.

The happy rows are tests/platform/test_gateway_object_store.py (fast, static) and
tests/kroker_gateway/test_artifacts_object_store.py (docker, the body in the prod configuration).
This file tries to break the wiring they pin (qa-chaos).

  m  mutation rows, fast. Each copies the file its happy row reads under tmp_path, runs that happy
     row on the unedited copy (the premise), applies ONE mutation to the copy and requires the
     happy row to fail. m01 drops SDLC_ARTIFACT_BACKEND from the gateway; m02 points
     SDLC_S3_ACCESS_KEY at kroker_worker_core (the card's rejected option B, a writer's login);
     m03 drops AWS_CA_BUNDLE; m04 re-adds install.sh's skip of KROKER_S3_PASSWORD_GATEWAY.
  e  install.sh run on a copy of .env.prod, fast, with a stub `docker` on PATH that records any
     call. e00 is the premise: every name set, the names check passes and Docker is reached. e01
     and e02 empty the gateway password, then remove its line: the script must die with exit 2,
     naming the variable, before any Docker call.
  d  docker, with the gateway's login made from the same RustFS run as the happy file. A child
     interpreter gets the gateway's S3 settings from the compose file, with a WRONG password. d01
     is a guard on RustFS itself. d02 and d03 need the wiring: the route answers 500 internal_error
     that names no store, and the log shows the S3 layer refusing the credential.

The sha256 row the card asked for is dropped: S3Store.get (src/sdlc/artifacts/s3.py) and the
gateway's _render read the bytes and never compare ref.sha256, so no row can show a mismatch
being caught. Nothing in src/ is edited here.

Before the wiring, the premises of m01 to m04, e01, e02, d02 and d03 were expected to fail (the
gateway named none of the object-store settings, and install.sh still exempted the password); e00
and d01 are guards. The wiring landed in the working tree (docker-compose.prod.yml and
deploy/scripts/install.sh, uncommitted) before this file's first run, so the first run saw every
row pass. The pre-wiring RED was not observed.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

from sdlc.artifacts.s3 import S3Store
from tests.fakes.canned import CLARIFIED
from tests.kroker_gateway.board_kit import (
    HERE,
    PLANE,
    ROOT,
    SRC,
    IngestStub,
    make_keys,
    mint,
    store,
)
from tests.platform import test_gateway_object_store as happy
from tests.platform.test_compose_prod_logins import (
    RS_FOUR,
    RS_INIT,
    RS_LOGINS,
    ca_of,
    may,
    rs_script,
    rustfs,  # noqa: F401 (the fixture, by name, for prod_rustfs)
    s3,
)

COMPOSE = ROOT / "docker-compose.prod.yml"
INSTALL = ROOT / "deploy" / "scripts" / "install.sh"
EXAMPLE = ROOT / ".env.prod.example"
DOCKER_MARK = pytest.mark.docker
NEEDS_DOCKER = pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH")

# the happy compose row for each gateway setting: its row name and the value it pins
HAPPY_ENV = {name: (row, value) for row, name, value in happy.GATEWAY_ENV}
SKIP_LINE = '  [ "$name" != KROKER_S3_PASSWORD_GATEWAY ] || continue\n'
LOOP_START = "for name in $(grep -E '^[A-Z][A-Z0-9_]*=$'"


# --- helpers ------------------------------------------------------------------------------------


def _premise(check: Callable[[], None], row: str, claim: str) -> None:
    """The happy row passes on the unedited copy -- the mutation is what must break it."""
    try:
        check()
    except AssertionError as error:
        pytest.fail(f"premise {row} fails on the unedited copy ({claim}): {error}")


def _refused(check: Callable[[], None], row: str, mutation: str) -> None:
    """After the mutation the happy row must fail; a pass means the row does not catch it."""
    try:
        check()
    except AssertionError:
        return
    pytest.fail(f"{row} still passes after the mutation ({mutation}): the row does not catch it")


def _gateway_row(name: str) -> Callable[[], None]:
    """The happy compose row for one gateway setting, as a zero-argument check."""
    row, value = HAPPY_ENV[name]
    return lambda: happy.test_c0x_the_gateway_service_declares_its_object_store_setting(
        row, name, value
    )


def _compose_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The happy module reads its compose file through its COMPOSE global: point it at a copy."""
    copy = tmp_path / "docker-compose.prod.yml"
    shutil.copy(happy.COMPOSE, copy)
    monkeypatch.setattr(happy, "COMPOSE", copy)
    return copy


def _edit_gateway_env(copy: Path, edit: Callable[[dict[str, Any]], None]) -> None:
    """One mutation of the copy's kroker-gateway environment. Only the copy is written."""
    document = yaml.safe_load(copy.read_text(encoding="utf-8"))
    environment = document["services"]["kroker-gateway"].setdefault("environment", {})
    edit(environment)
    copy.write_text(yaml.safe_dump(document, sort_keys=False, allow_unicode=True), encoding="utf-8")


# --- m: the mutation rows over the happy compose and install.sh rows ---------------------------


def test_m01_a_gateway_without_its_artifact_backend_fails_c01(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = _compose_copy(tmp_path, monkeypatch)
    check = _gateway_row("SDLC_ARTIFACT_BACKEND")
    _premise(check, "c01", "the gateway declares SDLC_ARTIFACT_BACKEND=s3")
    _edit_gateway_env(copy, lambda env: env.pop("SDLC_ARTIFACT_BACKEND", None))
    _refused(check, "c01", "SDLC_ARTIFACT_BACKEND removed from the gateway")


def test_m02_a_gateway_on_the_writers_login_fails_c04(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = _compose_copy(tmp_path, monkeypatch)
    check = _gateway_row("SDLC_S3_ACCESS_KEY")
    _premise(check, "c04", "the gateway declares SDLC_S3_ACCESS_KEY=kroker_gateway")
    _edit_gateway_env(copy, lambda env: env.__setitem__("SDLC_S3_ACCESS_KEY", "kroker_worker_core"))
    _refused(check, "c04", "SDLC_S3_ACCESS_KEY pointed at kroker_worker_core")


def test_m03_a_gateway_without_the_ca_bundle_fails_c06(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = _compose_copy(tmp_path, monkeypatch)
    check = _gateway_row("AWS_CA_BUNDLE")
    _premise(check, "c06", "the gateway declares AWS_CA_BUNDLE=/pki/ca.crt")
    _edit_gateway_env(copy, lambda env: env.pop("AWS_CA_BUNDLE", None))
    _refused(check, "c06", "AWS_CA_BUNDLE removed from the gateway")


def test_m04_the_skip_line_re_added_to_install_sh_fails_i01(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = tmp_path / "install.sh"
    shutil.copy(happy.INSTALL, copy)
    monkeypatch.setattr(happy, "INSTALL", copy)

    def check() -> None:
        happy.test_i01_install_sh_exempts_nothing_that_mentions_the_gateway_password()

    _premise(check, "i01", "install.sh exempts no line naming the gateway password")
    lines = copy.read_text(encoding="utf-8").splitlines(keepends=True)
    loops = [index for index, line in enumerate(lines) if line.startswith(LOOP_START)]
    if len(loops) != 1:
        pytest.fail(f"the loop over the example's names moved: {len(loops)} matches")
    lines.insert(loops[0] + 1, SKIP_LINE)
    copy.write_text("".join(lines), encoding="utf-8")
    _refused(check, "i01", "the skip line re-added after the loop header")


# --- e: install.sh refuses an empty gateway password, before any Docker call -------------------


def _filled_example() -> str:
    """The example with each empty name given a placeholder: the names check then passes."""
    return re.sub(
        r"^([A-Z][A-Z0-9_]*)=$",
        r"\1=placeholder-value",
        EXAMPLE.read_text(encoding="utf-8"),
        flags=re.M,
    )


def _run_install(tmp_path: Path, env_text: str) -> tuple[subprocess.CompletedProcess[str], bool]:
    """install.sh on a copy of the environment file, with a stub docker that records each call
    and fails. Returns the run and whether Docker was reached."""
    work = tmp_path / "install"
    work.mkdir()
    env_file = work / ".env.prod"
    env_file.write_text(env_text, encoding="utf-8")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    marker = tmp_path / "docker-called"
    stub = bin_dir / "docker"
    stub.write_text(f"#!/bin/sh\necho \"$*\" >> '{marker}'\nexit 9\n", encoding="utf-8")
    stub.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}",
        "KROKER_ENV_FILE": str(env_file),
        "KROKER_COMPOSE_FILE": str(COMPOSE),
    }
    env.pop("KROKER_COMPOSE_PROJECT", None)
    done = subprocess.run(
        ["sh", str(INSTALL)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        cwd=str(work),
        timeout=60,
    )
    return done, marker.exists()


def test_e00_with_every_name_set_the_check_passes_and_docker_is_reached(tmp_path: Path) -> None:
    """Premise of e01 and e02 (a guard): with every name set, install.sh gets past the names
    check and calls Docker, which the stub records."""
    done, reached = _run_install(tmp_path, _filled_example())
    assert reached, f"install.sh never reached Docker: exit {done.returncode}, {done.stderr!r}"


def test_e01_an_emptied_gateway_password_dies_before_docker_and_names_it(tmp_path: Path) -> None:
    text = re.sub(
        r"^KROKER_S3_PASSWORD_GATEWAY=.*$",
        "KROKER_S3_PASSWORD_GATEWAY=",
        _filled_example(),
        flags=re.M,
    )
    done, reached = _run_install(tmp_path, text)
    assert not reached, "Docker was reached with KROKER_S3_PASSWORD_GATEWAY empty"
    assert done.returncode == 2, (done.returncode, done.stderr)
    assert "KROKER_S3_PASSWORD_GATEWAY" in done.stderr, done.stderr


def test_e02_a_removed_gateway_password_line_dies_before_docker_and_names_it(
    tmp_path: Path,
) -> None:
    text = re.sub(r"^KROKER_S3_PASSWORD_GATEWAY=.*\n", "", _filled_example(), flags=re.M)
    assert "KROKER_S3_PASSWORD_GATEWAY" not in text, "the row did not remove the line"
    done, reached = _run_install(tmp_path, text)
    assert not reached, "Docker was reached with KROKER_S3_PASSWORD_GATEWAY removed"
    assert done.returncode == 2, (done.returncode, done.stderr)
    assert "KROKER_S3_PASSWORD_GATEWAY" in done.stderr, done.stderr


# --- d: docker, a wrong gateway password --------------------------------------------------------

GATEWAY_PASSWORD = "gateway-chaos-pass-1"
WRONG_PASSWORD = "gateway-wrong-pass-9"
RS_FIVE = {**RS_FOUR, "KROKER_S3_PASSWORD_GATEWAY": GATEWAY_PASSWORD}
BILLING = "prj_billing_01"
CREATED = datetime(2026, 12, 30, 8, 0, tzinfo=UTC)
RUN, BLOB = "run_dc1", "requirements-v1.json"
REQ_JSON = CLARIFIED.model_dump_json().encode("utf-8")
# the words a client must never see in the body of a failed read
FORBIDDEN = (
    "127.0.0.1",
    "rustfs",
    "artifacts",
    "s3://",
    "kroker_gateway",
    "/pki",
    WRONG_PASSWORD,
    "InvalidAccessKeyId",
    "SignatureDoesNotMatch",
    "AccessDenied",
    "no object at",
    BLOB,
)
CHILD = """
import json, os
import artifacts_probes as probes
probes.setup()
cases = json.loads(os.environ["OBJ_CASES"])
probes.call("get_good", f"{probes.BASE}/{cases['id']}", token=cases["ann"])
probes.emit()
"""


@pytest.fixture(scope="module")
def keys():
    return make_keys()


@pytest.fixture(scope="module")
def stub(keys):
    with IngestStub(keys.jwks()) as running:
        yield running


@pytest.fixture(scope="module")
def db():
    with store("t426pq") as running:
        yield running


@pytest.fixture(scope="module")
def prod_rustfs(rustfs, tmp_path_factory):  # noqa: F811
    """The compose's rustfs-init, run as the compose runs it, with the gateway's password among
    the four logins (as in the happy file). Yields (port, the copied CA)."""
    port, volume, box, root = rustfs
    assert RS_INIT.is_file() and RS_LOGINS.is_file()
    init = rs_script(box, root, "/deploy/rustfs/init.sh", {})
    assert init.returncode == 0, init.stderr + init.stdout
    made = rs_script(box, root, "/deploy/rustfs/logins.sh", RS_FIVE)
    assert made.returncode == 0, made.stderr + made.stdout
    assert "created kroker_gateway" in made.stdout, made.stdout
    return port, ca_of(volume, tmp_path_factory.mktemp("ca"))


def _seed(db, prod: tuple[int, Path]) -> int:
    """The worker puts the blob through S3Store: the row's uri and sha256 are put()'s own."""
    port, ca = prod
    worker = S3Store(
        s3(port, ca, "kroker_worker_core", RS_FIVE["KROKER_S3_PASSWORD_WORKER_CORE"]), "artifacts"
    )
    good = worker.put("board_artifact", RUN, BLOB, REQ_JSON)
    with db.admin() as conn:
        conn.execute("TRUNCATE system.board_artifact_version RESTART IDENTITY")
        row = conn.execute(
            "INSERT INTO system.board_artifact_version (project, key, n, run_id, sha256, uri,"
            " supersedes, created_at, title, kind, approved_by, soft_score, decided_at)"
            " VALUES (%s, 'requirements', 1, %s, %s, %s, NULL, %s, 'Billing export',"
            " 'Requirements', 'Ann Martin', NULL, %s) RETURNING id",
            (BILLING, RUN, good.sha256, good.uri, CREATED, CREATED),
        ).fetchone()  # fmt: skip
    assert row is not None
    return row[0]


def _gateway_s3_env(port: int, ca: Path, password: str) -> dict[str, str]:
    """The SDLC_* and AWS_* variables of the kroker-gateway service as the compose file declares
    them, with the addresses changed for a host child and the given password in place of the
    compose's."""
    services = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]
    declared = services["kroker-gateway"].get("environment") or {}
    env: dict[str, str] = {}
    for name, raw in declared.items():
        if name.startswith(("SDLC_", "AWS_")):
            value = str(raw).replace("${KROKER_S3_PASSWORD_GATEWAY}", password)
            value = value.replace("https://rustfs:9000", f"https://127.0.0.1:{port}")
            env[name] = value.replace("/pki/ca.crt", str(ca))
    return env


@pytest.fixture(scope="module")
def wrong_world(db, stub, keys, prod_rustfs):
    """One child on kroker_gateway's settings, given the gateway's S3 settings with the WRONG
    password. Yields what the child answered, what it was given, and its stderr."""
    port, ca = prod_rustfs
    artifact_id = _seed(db, prod_rustfs)
    s3_env = _gateway_s3_env(port, ca, WRONG_PASSWORD)
    cases = {"ann": mint(keys), "id": f"art_{artifact_id}"}
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": os.pathsep.join([str(SRC), str(HERE)]),
        "DJANGO_SETTINGS_MODULE": "kroker_gateway.settings",
        "KROKER_DATA_DSN_GATEWAY": db.gateway_dsn(),
        "KROKER_INGEST_URL": stub.url,
        "KROKER_INGEST_TOKEN": PLANE,
        "OBJ_CASES": json.dumps(cases),
        **s3_env,
    }
    done = subprocess.run(
        [sys.executable, "-c", CHILD],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        cwd=str(ROOT),
        timeout=300,
    )
    assert done.returncode == 0, done.stderr[-1200:]
    return {
        "results": json.loads(done.stdout.strip().splitlines()[-1]),
        "stderr": done.stderr,
        "s3_settings_given": sorted(s3_env),
    }


def _why(world: dict[str, Any], view: dict[str, Any]) -> str:
    return (
        f"status {view['status']}: {view['text'][:300]}\n"
        f"the child was given these S3 settings: {world['s3_settings_given']}\n"
        f"child stderr tail:\n{world['stderr'][-900:]}"
    )


@DOCKER_MARK
@NEEDS_DOCKER
def test_d01_rustfs_refuses_the_gateway_login_with_a_wrong_password(prod_rustfs) -> None:
    """A guard on RustFS: the gateway login exists (the fixture made it) and a wrong secret for it
    is refused with SignatureDoesNotMatch. The card said InvalidAccessKeyId; RustFS 1.0.7 answers
    that code for an access key it does not know (the happy file's d08 row), and a wrong secret
    for a known key gets SignatureDoesNotMatch (measured 2027-01-01)."""
    port, ca = prod_rustfs
    refused = may(
        s3(port, ca, "kroker_gateway", WRONG_PASSWORD),
        "get_object",
        Bucket="artifacts",
        Key=f"{RUN}/artifacts/{BLOB}",
    )
    assert refused == "SignatureDoesNotMatch", refused


@DOCKER_MARK
@NEEDS_DOCKER
def test_d02_a_wrong_password_answers_500_that_names_no_store(wrong_world) -> None:
    given = wrong_world["s3_settings_given"]
    assert "SDLC_ARTIFACT_BACKEND" in given and "SDLC_S3_SECRET_KEY" in given, (
        f"premise: the gateway child was given no S3 settings ({given}), so it reads local files"
    )
    view = wrong_world["results"]["get_good"]
    assert view["status"] == 500, _why(wrong_world, view)
    assert "The artifact could not be read." in view["text"], view["text"][:300]
    for word in FORBIDDEN:
        assert word not in view["text"], f"the 500 names {word!r}: {view['text'][:300]}"


@DOCKER_MARK
@NEEDS_DOCKER
def test_d03_the_gateway_logs_the_s3_layer_refusing_the_wrong_password(wrong_world) -> None:
    given = wrong_world["s3_settings_given"]
    assert "SDLC_ARTIFACT_BACKEND" in given, (
        f"premise: the gateway child was given no S3 settings ({given})"
    )
    assert re.search(r"InvalidAccessKeyId|SignatureDoesNotMatch", wrong_world["stderr"]), (
        "the gateway did not log a refusal from the S3 layer; stderr tail:\n"
        f"{wrong_world['stderr'][-900:]}"
    )
