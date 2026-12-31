"""027 T407c (CR-P3-04 §4(i)): the happy rows of POST /bootstrap/owner and of the install's link
command, `python -m kroker_server.bootstrap_link`. The contract is
.workspace/tmp/be4/t407c/contract.md (items 1 and 3); the operation is
api/control-plane/paths/identity.yaml (identity_bootstrapOwner).

The route rows run in a child interpreter (bootstrap_probes.bootstrap_route) against a migrated
control store, through Django's test client: the session cookie, the X-CSRF-Token, the
Idempotency-Key and the JSON body. The link rows run the command itself, in its own interpreter, on
a second control store. The token is printed by the command and read by the test only to check that
the store keeps its hash; no answer in this file carries the token.

Every row is docker-marked and RED until the route, the command module and its service wiring exist.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys

import pytest
from sign_in_kit import REPO, SRC, child, control_database

PROBE = "bootstrap_probes"
LINK = re.compile(r"https://localhost/bootstrap#token=[A-Za-z0-9_-]+\n?")
PROBLEM = "application/problem+json"
JSON = "application/json"

pytestmark = pytest.mark.docker


def _run(probe: str, info: dict, **extra: str) -> dict:
    result = child(probe, {"KROKER_CONTROL_DSN": info["dsn"], **extra}, module=PROBE)
    assert "crash" not in result, result["crash"]
    return result


@pytest.fixture(scope="module")
def route():
    with control_database() as info:
        yield _run("bootstrap_route", info)


def _answer(route: dict, name: str) -> dict:
    assert name in route, (name, sorted(route))
    return route[name]


def _problem(route: dict, name: str, status: int, code: str) -> None:
    answer = _answer(route, name)
    assert answer["status"] == status, (name, answer["status"], answer["text"][:200])
    assert answer["content_type"].startswith(PROBLEM), (name, answer["content_type"])
    body = json.loads(answer["text"])
    assert body.get("status") == status and body.get("code") == code, (name, body)


# --- the refusals before the link is spent -------------------------------------------------------


def test_b01_a_bearer_token_alone_is_401_unauthenticated(route):
    _problem(route, "bearer_only", 401, "unauthenticated")


def test_b02_a_cookie_write_without_the_csrf_token_is_403_csrf_rejected(route):
    _problem(route, "no_csrf", 403, "csrf_rejected")


def test_b03_an_unknown_token_is_403_and_grants_no_owner(route):
    _problem(route, "unknown_token", 403, "bootstrap_link_invalid")
    assert route["owners_before_happy"] == [], route["owners_before_happy"]


def test_b04_an_unreadable_body_is_422(route):
    _problem(route, "unreadable", 422, "validation_failed")


# --- the happy path ------------------------------------------------------------------------------


def test_b05_the_signed_in_person_gets_201_as_a_principal(route):
    answer = _answer(route, "owner")
    assert answer["status"] == 201, (answer["status"], answer["text"][:200])
    assert answer["content_type"].startswith(JSON), answer["content_type"]
    principal = json.loads(answer["text"])
    assert principal.get("id") == "usr_ann" and principal.get("kind") == "person", principal


def test_b06_the_person_is_the_company_owner_and_nobody_else(route):
    assert route["owners_before_happy"] == []
    assert route["owners_after"] == ["usr_ann"], route["owners_after"]


def test_b07_the_link_is_spent(route):
    assert route["link_used"] == [True], route["link_used"]


def test_b08_a_replay_with_the_same_key_and_body_is_the_same_201(route):
    first, again = _answer(route, "owner"), _answer(route, "replay")
    assert again["status"] == 201, (again["status"], again["text"][:200])
    assert json.loads(again["text"]) == json.loads(first["text"])


def test_b09_the_same_key_with_another_body_is_409_idempotency_mismatch(route):
    _problem(route, "mismatch", 409, "idempotency_mismatch")


def test_b10_a_spent_link_asked_for_by_another_person_is_403(route):
    _problem(route, "spent_other_person", 403, "bootstrap_link_invalid")
    assert route["owners_after"] == ["usr_ann"], route["owners_after"]


def test_b11_the_token_is_stored_only_as_its_hash_and_never_echoed(route):
    assert route["token_echoed"] is False, "a response carries the one-time token"
    assert route["token_stored_raw"] is False, "the one-time token is stored in clear"
    assert route["token_hash_stored"] is True, "the link's hash is not stored"


# --- the link command: python -m kroker_server.bootstrap_link ------------------------------------


def _command(env: dict[str, str]) -> subprocess.CompletedProcess:
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("DJANGO_", "KROKER_", "PYTHONPATH"))
    }
    environment.update(
        {"PYTHONPATH": str(SRC), "DJANGO_SETTINGS_MODULE": "kroker_server.settings.dev"}
    )
    environment.update(env)
    return subprocess.run(
        [sys.executable, "-m", "kroker_server.bootstrap_link"],
        cwd=REPO,
        env=environment,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


@pytest.fixture(scope="module")
def link():
    with control_database() as info:
        dsn = {"KROKER_CONTROL_DSN": info["dsn"]}
        seeded = _run("cli_seed", info)
        assert seeded.get("crash") is None
        unset = _command(dsn)  # KROKER_PUBLIC_URL unset: the default origin
        slashed = _command({**dsn, "KROKER_PUBLIC_URL": "https://console.example.test/"})
        match = re.search(r"#token=([A-Za-z0-9_-]+)", unset.stdout)
        token = match.group(1) if match else ""
        stored = _run("cli_stored", info, T407C_TOKEN=token)
        _run("cli_owned", info)
        owned = _command(dsn)
        broken = _command(
            {"KROKER_CONTROL_DSN": "postgresql://postgres:x@127.0.0.1:1/none?connect_timeout=2"}
        )
        yield {
            "unset": unset,
            "slashed": slashed,
            "owned": owned,
            "broken": broken,
            "stored": stored,
            "token": token,
        }


def test_l01_no_owner_prints_one_link_line_and_exits_0(link):
    run = link["unset"]
    assert run.returncode == 0, (run.returncode, run.stderr[-300:])
    assert len(run.stdout.strip().splitlines()) == 1, run.stdout[:200]
    assert LINK.fullmatch(run.stdout), "stdout is not the link line"


def test_l02_the_public_url_is_the_origin_with_no_double_slash(link):
    run = link["slashed"]
    assert run.returncode == 0, (run.returncode, run.stderr[-300:])
    assert run.stdout.startswith("https://console.example.test/bootstrap#token="), run.stdout[:80]
    assert "//bootstrap" not in run.stdout, run.stdout[:80]


def test_l03_the_token_is_logged_nowhere_but_the_line_and_stored_as_a_hash(link):
    assert link["token"], "the command printed no token to check"
    assert link["token"] not in link["unset"].stderr, "the token is on stderr"
    assert link["stored"].get("token_stored_raw") is False, "the token is stored in clear"
    assert link["stored"].get("token_hash_stored") is True, "the link's hash is not stored"


def test_l04_an_owned_company_prints_nothing_and_notes_on_stderr_exit_0(link):
    run = link["owned"]
    assert run.returncode == 0, (run.returncode, run.stderr[-300:])
    assert run.stdout == "", run.stdout[:200]
    notes = [line for line in run.stderr.splitlines() if line.strip()]
    assert len(notes) == 1, notes


def test_l05_no_database_exits_non_zero_without_a_traceback(link):
    run = link["broken"]
    assert run.returncode != 0, run.returncode
    assert "No module named" not in run.stderr, "the command does not exist yet"
    assert "Traceback" not in run.stderr, run.stderr[-300:]
    assert run.stdout == "", run.stdout[:200]
