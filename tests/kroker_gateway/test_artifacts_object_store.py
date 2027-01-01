"""027 BE-4, the gateway's object-store credential (card 2026-12-31, option A): body serving in the
prod configuration. The static half is tests/platform/test_gateway_object_store.py.

The prod configuration, built the way compose builds it: RustFS 1.0.7 serving TLS, init.sh and
then logins.sh run in its box as the compose's rustfs-init runs them, with the gateway's password
(KROKER_S3_PASSWORD_GATEWAY) among the four. A blob is put by the worker's login
(kroker_worker_core, the artifacts-rw zone) through S3Store, the store the engine uses, so the
seeded row's uri and sha256 are the ones put() answers. The gateway child then gets the SDLC_*
and AWS_* variables of the kroker-gateway service in docker-compose.prod.yml, read from the file,
with only the addresses changed for a host-run child (the published port, the copied CA, the
test's password). A service that names none of them gives the child none, so the gateway looks
for local files: that is the card's bug, and the body rows fail on it.

The store's get() takes the uri's key as written and ignores the ref's sha256 (s3.py, _key and
get), so the sha256 here is the put's own, for the row to be true.

Rows:
  o01 get of a stored version answers 200 with its Markdown
  o02 content of the same version answers the same text
  o03 the gateway login reads the blob and may not put one (guard: the login is read-only)
  o04 a version whose blob was never stored answers 500 internal_error that names no endpoint,
      bucket, key, login or secret (guard)
  o05 that 500 is the S3 store's miss, logged by the gateway (the wiring's own proof, not a mask)

Written RED first (the compose service named no S3 settings, so o01, o02 and o05 failed on the
child's local-store refusal); the wiring landed in the same change and every row passes now.

Containers and volumes are named kroker-test-* by their fixtures and removed by them.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from board_kit import HERE, PLANE, ROOT, SRC, IngestStub, make_keys, mint, store

from sdlc.artifacts.s3 import S3Store
from tests.fakes.canned import CLARIFIED
from tests.platform.test_compose_prod_logins import (
    RS_FOUR,
    RS_INIT,
    RS_LOGINS,
    ca_of,
    may,
    rs_script,
    rustfs,  # noqa: F401 - bound by name below
    s3,
)

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH"),
]

COMPOSE = ROOT / "docker-compose.prod.yml"
BILLING = "prj_billing_01"
CREATED = datetime(2026, 12, 30, 8, 0, tzinfo=UTC)
GATEWAY_PASSWORD = "gateway-object-pass-1"
RS_FIVE = {**RS_FOUR, "KROKER_S3_PASSWORD_GATEWAY": GATEWAY_PASSWORD}
GOOD_RUN, GONE_RUN = "run_o1", "run_o2"
GOOD_BLOB, GONE_BLOB = "requirements-v1.json", "never-stored.json"
REQ_JSON = CLARIFIED.model_dump_json().encode("utf-8")
# the rows' endpoint, bucket, logins and keys: none of them may reach a client
FORBIDDEN_IN_ERRORS = ("127.0.0.1", "rustfs", "artifacts", "s3://", "kroker_gateway", GONE_BLOB)

CHILD = """
import json, os
import artifacts_probes as probes
probes.setup()
cases = json.loads(os.environ["OBJ_CASES"])
ann, ids = cases["ann"], cases["ids"]
probes.call("get_good", f"{probes.BASE}/{ids['good']}", token=ann)
probes.call("content_good", f"{probes.BASE}/{ids['good']}/content", token=ann)
probes.call("get_gone", f"{probes.BASE}/{ids['gone']}", token=ann)
probes.emit()
"""


def _gateway_env_from_compose(port: int, ca: Path) -> dict[str, str]:
    """The SDLC_* and AWS_* variables of the kroker-gateway service, as the file declares them."""
    services = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]
    declared = services["kroker-gateway"].get("environment") or {}
    env: dict[str, str] = {}
    for name, raw in declared.items():
        if not name.startswith(("SDLC_", "AWS_")):
            continue
        value = str(raw)
        value = value.replace("${KROKER_S3_PASSWORD_GATEWAY}", GATEWAY_PASSWORD)
        value = value.replace("https://rustfs:9000", f"https://127.0.0.1:{port}")
        value = value.replace("/pki/ca.crt", str(ca))
        env[name] = value
    return env


@pytest.fixture(scope="module")
def keys():
    return make_keys()


@pytest.fixture(scope="module")
def stub(keys):
    with IngestStub(keys.jwks()) as running:
        yield running


@pytest.fixture(scope="module")
def db():
    with store("t426o") as running:
        yield running


@pytest.fixture(scope="module")
def prod_rustfs(request, tmp_path_factory):
    """The compose's rustfs-init, run as the compose runs it: init.sh, then logins.sh with the
    gateway's password among the four. Yields (port, the copied CA)."""
    port, volume, box, root = request.getfixturevalue("rustfs")
    assert RS_INIT.is_file() and RS_LOGINS.is_file()
    init = rs_script(box, root, "/deploy/rustfs/init.sh", {})
    assert init.returncode == 0, init.stderr + init.stdout
    made = rs_script(box, root, "/deploy/rustfs/logins.sh", RS_FIVE)
    assert made.returncode == 0, made.stderr + made.stdout
    assert "created kroker_gateway" in made.stdout, made.stdout
    return port, ca_of(volume, tmp_path_factory.mktemp("ca"))


def _seed(db, prod: tuple[int, Path]) -> dict[str, int]:
    """The worker puts the good blob through S3Store; the gone version's uri is one nothing put."""
    port, ca = prod
    worker = S3Store(
        s3(port, ca, "kroker_worker_core", RS_FIVE["KROKER_S3_PASSWORD_WORKER_CORE"]), "artifacts"
    )
    good = worker.put("board_artifact", GOOD_RUN, GOOD_BLOB, REQ_JSON)
    gone = worker.ref_for("board_artifact", GONE_RUN, GONE_BLOB)
    ids: dict[str, int] = {}
    with db.admin() as conn:
        conn.execute("TRUNCATE system.board_artifact_version RESTART IDENTITY")
        for alias, run, n, ref, sha in (
            ("good", GOOD_RUN, 1, good.uri, good.sha256),
            ("gone", GONE_RUN, 2, gone.uri, "0" * 64),
        ):
            row = conn.execute(
                "INSERT INTO system.board_artifact_version (project, key, n, run_id, sha256, uri,"
                " supersedes, created_at, title, kind, approved_by, soft_score, decided_at)"
                " VALUES (%s, 'requirements', %s, %s, %s, %s, NULL, %s, 'Billing export',"
                " 'Requirements', 'Ann Martin', NULL, %s) RETURNING id",
                (BILLING, n, run, sha, ref, CREATED, CREATED),
            ).fetchone()  # fmt: skip
            assert row is not None
            ids[alias] = row[0]
    return ids


@pytest.fixture(scope="module")
def world(db, stub, keys, prod_rustfs):
    """One child interpreter on kroker_gateway's settings, with the gateway's S3 settings as
    the compose file declares them (the wiring under test, parsed, not re-typed)."""
    port, ca = prod_rustfs
    ids = _seed(db, prod_rustfs)
    gateway_env = _gateway_env_from_compose(port, ca)
    cases = {
        "ann": mint(keys),
        "ids": {alias: f"art_{value}" for alias, value in ids.items()},
    }
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": os.pathsep.join([str(SRC), str(HERE)]),
        "DJANGO_SETTINGS_MODULE": "kroker_gateway.settings",
        "KROKER_DATA_DSN_GATEWAY": db.gateway_dsn(),
        "KROKER_INGEST_URL": stub.url,
        "KROKER_INGEST_TOKEN": PLANE,
        "OBJ_CASES": json.dumps(cases),
        **gateway_env,
    }
    done = subprocess.run(
        [sys.executable, "-c", CHILD], env=env, capture_output=True, text=True, check=False,
        cwd=str(ROOT), timeout=300,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr[-1200:]
    return {
        "results": json.loads(done.stdout.strip().splitlines()[-1]),
        "stderr": done.stderr,
        "s3_settings_given": sorted(gateway_env),
    }


def _why(world: dict[str, Any], view: dict[str, Any]) -> str:
    """What a failing row shows: the answer, what the child was given, and the log's last lines."""
    return (
        f"status {view['status']}: {view['text'][:300]}\n"
        f"the child was given these S3 settings: {world['s3_settings_given']}\n"
        f"child stderr tail:\n{world['stderr'][-900:]}"
    )


# --- the body, in the prod configuration -------------------------------------------------------


def test_o01_get_serves_the_stored_blob_as_markdown(world):
    view = world["results"]["get_good"]
    assert view["status"] == 200, _why(world, view)
    body = view["body"]
    assert body["status"] == "approved by Ann Martin · 2026-12-30T08:00:00Z", body["status"]
    assert isinstance(body["body"], str) and body["body"].startswith("# "), body["body"][:120]
    assert "| artifact | requirements |" in body["body"]


def test_o02_content_serves_the_same_text_as_the_get(world):
    content = world["results"]["content_good"]
    assert content["status"] == 200, _why(world, content)
    assert content["content_type"].startswith("text/markdown"), content["content_type"]
    assert content["text"] == world["results"]["get_good"]["body"]["body"]


def test_o03_the_gateway_login_reads_the_zone_and_may_not_put(world, prod_rustfs):
    port, ca = prod_rustfs
    gateway = s3(port, ca, "kroker_gateway", GATEWAY_PASSWORD)
    key = f"{GOOD_RUN}/artifacts/{GOOD_BLOB}"
    assert may(gateway, "get_object", Bucket="artifacts", Key=key) == "yes"
    assert (
        may(gateway, "put_object", Bucket="artifacts", Key="probe/refused.json", Body=b"x")
        == "AccessDenied"
    )


def test_o04_a_blob_never_stored_answers_500_that_names_no_store(world):
    view = world["results"]["get_gone"]
    assert view["status"] == 500, _why(world, view)
    assert "The artifact could not be read." in view["text"], view["text"][:300]
    for word in FORBIDDEN_IN_ERRORS:
        assert word not in view["text"], f"the 500 names {word!r}: {view['text'][:300]}"


def test_o05_that_500_is_the_s3_store_miss_logged_by_the_gateway(world):
    assert "no object at" in world["stderr"], (
        "the gateway did not log a miss from the S3 store; the child was given "
        f"{world['s3_settings_given']}; stderr tail:\n{world['stderr'][-900:]}"
    )
