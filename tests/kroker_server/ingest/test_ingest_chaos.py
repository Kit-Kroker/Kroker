"""027 T418 chaos: adversarial rows for the ingest service (/ingest/v1).

The contract is .workspace/tmp/be4/t418/contract.md and api/ingest/openapi.yaml. The rows run in
child interpreters (ingest_chaos_probes) against a migrated control store, through Django's test
client. `world` has the ingest token and two signing keys configured; `bare` has neither.

Each row that compares a body or a stored row first checks its precondition: the route answered as
the row needs it to, so a missing route fails the row instead of passing a 404 or an empty set.
Times are compared as instants. Stored rows are read back by raw SQL as the oracle.

Assumptions, pinned where they are used: a body the server cannot use is a 400 or a 422, never a
500; the 422 problem is application/problem+json; a bearer that is not the ingest token (a PAT
included) is simply wrong, since the PAT's own format is not part of the contract.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
)

HERE = Path(__file__).resolve().parent  # tests/kroker_server/ingest
KIT = HERE.parent  # tests/kroker_server: control_db lives here
IDENTITY = KIT / "identity"  # sign_in_probes: the Django setup the probes share
REPO = HERE.parents[2]
SRC = REPO / "src"
sys.path.insert(0, str(KIT))

from control_db import control_database  # noqa: E402 - the path above is the kit's own

pytestmark = pytest.mark.docker  # every row seeds a migrated control store
ENV_BLOCK = ("DJANGO_", "KROKER_", "PYTHONPATH", "T418_")
INGEST = "i" * 32
PRIVATE = {"d", "p", "q", "dp", "dq", "qi", "k", "oth"}


def _child(probe: str, env: dict[str, str]) -> dict[str, Any]:
    """Run one probe in an interpreter of its own; the JSON it printed last."""
    command = (
        f"import ingest_chaos_probes as probes; probes._setup(); probes.{probe}(); probes._emit()"  # noqa: E501
    )
    environment = {k: v for k, v in os.environ.items() if not k.startswith(ENV_BLOCK)}
    environment["PYTHONPATH"] = os.pathsep.join([str(SRC), str(HERE), str(IDENTITY), str(KIT)])
    environment["DJANGO_SETTINGS_MODULE"] = "kroker_server.settings.dev"
    environment.update(env)
    done = subprocess.run(
        [sys.executable, "-c", command],
        cwd=REPO, env=environment, capture_output=True, text=True, check=False, timeout=300,
    )  # fmt: skip
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        return {"crash": done.stderr[-1500:] or f"exit {done.returncode}, no output"}
    return json.loads(lines[-1])


@pytest.fixture(scope="module")
def keys(tmp_path_factory):
    """Two signing keys, RSA first (it signs); their public numbers for the comparison."""
    folder = tmp_path_factory.mktemp("signing")
    rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ec_key = ec.generate_private_key(ec.SECP256R1())
    paths = []
    for name, key in (("rsa.pem", rsa_key), ("ec.pem", ec_key)):
        path = folder / name
        path.write_bytes(key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
        paths.append(str(path))
    return {
        "paths": paths,
        "rsa": rsa_key.public_key().public_numbers(),
        "ec": ec_key.public_key().public_numbers(),
    }


@pytest.fixture(scope="module")
def world(keys):
    with control_database() as info:
        env = {
            "KROKER_CONTROL_DSN": info["dsn"],
            "KROKER_COMPANY_ID": "company",
            "KROKER_INGEST_TOKEN": INGEST,
            "KROKER_SIGNING_KEY_FILES": ",".join(keys["paths"]),
        }
        result = _child("chaos_world", env)
    assert "crash" not in result, result["crash"]
    return result


@pytest.fixture(scope="module")
def keyless():
    with control_database() as info:
        env = {
            "KROKER_CONTROL_DSN": info["dsn"],
            "KROKER_COMPANY_ID": "company",
            "KROKER_INGEST_TOKEN": INGEST,
        }
        result = _child("keyless_world", env)
    assert "crash" not in result, result["crash"]
    return result


@pytest.fixture(scope="module")
def bare():
    with control_database() as info:
        result = _child("bare_world", {"KROKER_CONTROL_DSN": info["dsn"],
                                       "KROKER_COMPANY_ID": "company"})  # fmt: skip
    assert "crash" not in result, result["crash"]
    return result


# --- helpers -------------------------------------------------------------------------------------


def _body(view: dict) -> dict:
    try:
        parsed = json.loads(view["text"])
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _problem(view: dict, status: int, code: str | None = None) -> None:
    assert view["status"] == status, (view["status"], view["text"][:200])
    assert view["content_type"].startswith("application/problem+json"), view["content_type"]
    if code is not None:
        assert _body(view).get("code") == code, view["text"][:200]


def _refused(view: dict) -> None:
    """Refused as a client error with a problem body, never a 5xx."""
    assert view["status"] in (400, 422), (view["status"], view["text"][:200])
    assert view["content_type"].startswith("application/problem+json"), view["content_type"]


def _need(view: dict, status: int = 200) -> None:
    """A row's precondition: the route answered as the row needs it to answer."""
    assert view["status"] == status, ("precondition: the route did not answer", view["status"],
                                      view["text"][:200])  # fmt: skip


def _when(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _b64(number: int, size: int | None = None) -> str:
    raw = number.to_bytes(size or (number.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


# --- auth: before anything is parsed -------------------------------------------------------------


@pytest.mark.parametrize("step", ["auth_missing", "auth_wrong", "auth_cookie", "auth_pat"])
def test_a01_a_missing_wrong_cookie_only_or_pat_credential_is_401_before_parsing(world, step):
    _problem(world[step], 401, "unauthenticated")


@pytest.mark.parametrize("step", ["auth_anon_lookup", "auth_cookie_lookup"])
def test_a02_a_lookup_without_the_ingest_token_is_401(world, step):
    _problem(world[step], 401, "unauthenticated")


def test_a03_a_valid_token_with_a_garbage_body_is_refused_never_a_server_error(world):
    _refused(world["auth_good_garbage"])


@pytest.mark.parametrize("step", ["bare_short_token", "bare_no_token"])
def test_a04_with_no_ingest_token_configured_every_caller_is_401(bare, step):
    _problem(bare[step], 401, "unauthenticated")


# --- events --------------------------------------------------------------------------------------


def test_e01_a_valid_batch_is_202_with_server_sequence_and_the_variants_ids(world):
    view = world["events_ok"]
    _need(view, 202)
    assert _body(view) == {"accepted": 2}, view["text"][:200]
    rows = [r for r in world["events_after_ok"] if r[3] == "r1"]
    assert len(rows) == 2, world["events_after_ok"]
    seqs = [r[0] for r in rows]
    assert seqs == sorted(seqs) and len(set(seqs)) == 2, "the server's own increasing sequence"
    assert [(r[1], r[2], r[3], r[4]) for r in rows] == [
        ("prj_billing_01", "run.started", "r1", []),
        ("prj_billing_01", "decision.opened", "r1", ["dec_1"]),
    ], rows
    stamp = _when(world["seeded_at"])
    assert all(stamp <= _when(r[5]) <= datetime.now(UTC) for r in rows), rows


def test_e02_a_batch_with_an_unknown_project_is_422_and_stores_nothing(world):
    _need(world["events_partial"], 422)
    _problem(world["events_partial"], 422, "validation_failed")
    before, middle, _ = world["events_partial_counts"]
    assert before == middle, world["events_partial_counts"]


def test_e03_a_malformed_hint_in_the_batch_is_422_and_stores_nothing(world):
    _problem(world["events_malformed"], 422, "validation_failed")
    _, middle, after = world["events_partial_counts"]
    assert middle == after, world["events_partial_counts"]


@pytest.mark.parametrize("step", ["events_empty", "events_extra"])
def test_e04_an_empty_batch_or_an_extra_field_is_422(world, step):
    _problem(world[step], 422, "validation_failed")


def test_e05_hints_older_than_24_hours_are_deleted_on_a_later_write(world):
    _need(world["events_ok"], 202)
    runs = {r[3] for r in world["events_after_ok"]}
    assert "r_old25" not in runs, "a row past the 24-hour window survived a later write"
    assert "r_old23" in runs, "a row inside the 24-hour window was deleted"


# --- heartbeat -----------------------------------------------------------------------------------


def test_h01_a_heartbeat_is_stored_with_the_detail_wrapped_at_its_own_time(world):
    view = world["hb_ok"]
    _need(view)
    assert _body(view).get("status") == "healthy" and "recorded_at" in _body(view), view["text"]
    stamp = _when(world["hb_stamp"])
    rows = [r for r in world["hb_rows"] if _when(r[0]) == stamp]
    assert rows, world["hb_rows"]
    assert rows[0][1] == "9.1" and rows[0][2] == {"status": "healthy", "detail": {"load": 0.2}}


def test_h02_a_future_at_is_stored_as_the_servers_now_never_as_the_future(world):
    _need(world["hb_future"])
    newest = max(_when(r[0]) for r in world["hb_rows"])
    assert newest >= _when(world["seeded_at"]), newest
    assert newest <= datetime.now(UTC) + timedelta(minutes=1), newest


def test_h03_the_same_at_twice_is_accepted_and_stored_once(world):
    _need(world["hb_same_1"])
    _need(world["hb_same_2"])
    assert world["hb_same_rows"] == 1, world["hb_same_rows"]


@pytest.mark.parametrize("step", ["hb_nul_version", "hb_nul_status", "hb_nul_detail"])
def test_h04_a_nul_anywhere_in_a_heartbeat_is_422(world, step):
    _problem(world[step], 422, "validation_failed")


# --- audit ---------------------------------------------------------------------------------------


def test_u01_an_audit_row_is_201_and_stored_with_the_data_planes_time(world):
    view = world["audit_ok"]
    _need(view, 201)
    assert set(_body(view)) >= {"id", "at"}, view["text"][:200]
    rows = [r for r in world["audit_rows"] if _when(r[5]) == _when(world["hb_stamp"])]
    assert len(rows) == 1, world["audit_rows"]
    assert rows[0][:5] == ["usr_ann", "gateway", "agent.invoke", "tool:git.push",
                           "prj_billing_01"], rows  # fmt: skip


@pytest.mark.parametrize("step", ["audit_unknown_project", "audit_extra", "audit_session_no_block"])
def test_u02_a_bad_audit_row_is_422_and_stores_nothing(world, step):
    _problem(world[step], 422, "validation_failed")
    before, after = world["audit_counts"]
    assert before == after, world["audit_counts"]


# --- lookups -------------------------------------------------------------------------------------


def test_l01_agent_access_lists_the_grants_and_404s_an_unknown_project(world):
    view = world["access_ok"]
    _need(view)
    assert _body(view).get("project_id") == "prj_billing_01", view["text"][:200]
    assert _body(view).get("items") == [
        {"agent_role": "builder", "tool": "git.push", "level": "write"}
    ], view["text"][:300]
    _problem(world["access_unknown"], 404, "not_found")


def test_l02_run_as_is_the_person_or_404_for_a_system_run_as_and_for_unknown(world):
    view = world["run_as_ok"]
    _need(view)
    assert _body(view).get("run_as") == "usr_ann", view["text"][:200]
    _problem(world["run_as_agent"], 404, "not_found")
    _problem(world["run_as_unknown"], 404, "not_found")


@pytest.mark.parametrize("session", ["ses_revoked_01", "ses_ended_01"])
def test_l03_a_revoked_or_ended_session_fails_closed(world, session):
    view = world[session]
    _need(view)
    assert _body(view).get("current_permissions") == [], view["text"][:300]
    assert _body(view).get("tools") == [], view["text"][:300]


def test_l04_a_live_session_gets_its_permissions_and_no_permissions_on_behalf_of_a_project(world):
    live = world["ses_live_01"]
    _need(live)
    body = _body(live)
    assert body.get("on_behalf_of_active") is True, body
    assert body.get("tools"), body
    perms = body.get("current_permissions")
    assert perms and perms == sorted(perms) and "project.read" in perms, perms
    project = world["ses_project_01"]
    _need(project)
    assert _body(project).get("current_permissions") == [], project["text"][:300]


def test_l05_brain_spaces_and_quotas_list_the_project_and_404_an_unknown_one(world):
    brain, quotas = world["brain_ok"], world["quotas_ok"]
    _need(brain)
    _need(quotas)
    assert "spc_billing_notes" in brain["text"], brain["text"][:300]
    assert _body(quotas).get("items") == [
        {"scope": "tokens.month", "limit": 1000, "value": 12.5}
    ], quotas["text"][:300]
    _problem(world["brain_unknown"], 404, "not_found")
    _problem(world["quotas_unknown"], 404, "not_found")


def test_l06_projects_lookup_leaves_unknown_ids_out_and_never_a_server_error(world):
    view = world["projects_ids"]
    _need(view)
    assert "prj_billing_01" in view["text"] and "prj_nope_99" not in view["text"], view["text"]
    assert world["projects_nul"]["status"] < 500, world["projects_nul"]


# --- keys ----------------------------------------------------------------------------------------


def test_j01_jwks_carries_only_the_public_parts_of_the_configured_keys(world, keys):
    view = world["jwks"]
    _need(view)
    jwks = _body(view).get("keys")
    assert isinstance(jwks, list) and len(jwks) == 2, view["text"][:300]
    for key in jwks:
        assert not (PRIVATE & set(key)), ("a private member leaked", sorted(key))
    rsa_pub, ec_pub = keys["rsa"], keys["ec"]
    assert any(k.get("kty") == "RSA" and k.get("n") == _b64(rsa_pub.n)
               and k.get("e") == _b64(rsa_pub.e) for k in jwks), jwks  # fmt: skip
    assert any(k.get("kty") == "EC" and k.get("crv") == "P-256"
               and k.get("x") == _b64(ec_pub.x, 32) and k.get("y") == _b64(ec_pub.y, 32)
               for k in jwks), jwks  # fmt: skip


def test_j02_with_no_keys_configured_one_key_is_generated_and_no_private_part_leaks(keyless):
    view = keyless["keyless_jwks"]
    _need(view)
    jwks = _body(view).get("keys")
    assert isinstance(jwks, list) and len(jwks) == 1, view["text"][:300]
    assert not (PRIVATE & set(jwks[0])), ("a private member leaked", sorted(jwks[0]))


# --- hostile bodies ------------------------------------------------------------------------------


@pytest.mark.parametrize("step", ["hostile_null", "hostile_hints_number", "hostile_hint_null",
                                  "hb_bad_at"])  # fmt: skip
def test_z01_a_hostile_body_is_refused_as_a_problem_never_a_server_error(world, step):
    _refused(world[step])
