"""027 T407 part 3 (CR-P3-04): the Owner bootstrap under races, replays, bad tokens and spent links.

Contract: .workspace/tmp/be4/t407c/contract.md (items 1, 3, 5). Rows:
- s: the service (`identity/services.bootstrap_owner`, `create_bootstrap_link`) on one company:
  hostile tokens, a refused attempt that spends nothing, a replay across persons, a company that
  has an Owner, a link minted after one, the audit and the storage of the token (its hash only);
- r: races for one link, eight persons or one person eight times, two links and two persons,
  through the service and through the route;
- t: the route `POST /api/v1/bootstrap/owner`: a bearer or a PAT is 401, a session without CSRF is
  403 csrf_rejected, the Idempotency-Key replay and mismatch, a spent link, an unknown token, an
  owned company, a revoked session, an unreadable or extra-property body (422), and no 5xx;
- x: a link of one company refused by another;
- k: `python -m kroker_server.bootstrap_link` (item 3): one line on stdout for an unowned company,
  nothing on stdout for an owned one, no traceback without a database, the token kept as a hash;
- p: the pending list no longer names the operation (item 5).

Every row that reads the route is RED until the route exists (a missing route answers 404). The k
rows are RED until the module exists: the module's absence is a precondition failure, never a bare
non-zero exit that would pass for "no database". The probes run in child interpreters
(bootstrap_chaos_probes.py), against the control store (docker-marked).
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import psycopg
import pytest
import yaml
from sign_in_kit import child, control_database

pytestmark = pytest.mark.docker

REPO = Path(__file__).resolve().parents[3]
SRC = REPO / "src"
PROBE = "bootstrap_chaos_probes"
PENDING = REPO / "tests" / "conformance" / "pending_operations.yaml"
MODULE_FILES = (
    SRC / "kroker_server" / "bootstrap_link.py",
    SRC / "kroker_server" / "bootstrap_link",
)
HOST = "console.example.test"
PUBLIC = "https://console.example.test"
OP = "identity_bootstrapOwner"
REFUSED = {"status": 403, "code": "bootstrap_link_invalid"}
LINK = re.compile(r"^https://console\.example\.test/bootstrap#token=([A-Za-z0-9_-]+)$")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _env(store: dict, company: str, **extra: str) -> dict[str, str]:
    return {
        "KROKER_CONTROL_DSN": store["dsn"],
        "KROKER_COMPANY_ID": company,
        "KROKER_PUBLIC_URL": PUBLIC,
        "KROKER_ALLOWED_HOSTS": HOST,
        **extra,
    }


def _world(store: dict, probe: str, company: str, **extra: str) -> dict[str, Any]:
    result = child(probe, _env(store, company, **extra), module=PROBE)
    assert "crash" not in result, f"{probe} crashed:\n{result['crash']}"
    return result


def _row(world: dict[str, Any], key: str) -> Any:
    """A recorded value; a check that raised fails with what it raised."""
    if key not in world:
        pytest.fail(f"the probe reported nothing for {key!r}", pytrace=False)
    value = world[key]
    if isinstance(value, dict) and "error" in value:
        pytest.fail(f"{key}: {value['error']}", pytrace=False)
    return value


def _refused(attempt: dict[str, Any]) -> bool:
    return {k: attempt.get(k) for k in ("status", "code")} == REFUSED and "accepted" not in attempt


def _status(summary: dict[str, Any]) -> str:
    return f"{summary['status']} {(summary.get('json') or {}).get('code')}"


def _is_problem(summary: dict[str, Any], status: int, code: str) -> bool:
    body = summary.get("json") or {}
    return summary["status"] == status and body.get("code") == code


@pytest.fixture(scope="module")
def store():
    with control_database() as info:
        yield info


@pytest.fixture(scope="module")
def svc(store) -> dict:
    return _world(store, "svc_sequence", "co-svc")


@pytest.fixture(scope="module")
def race_link(store) -> dict:
    return _world(store, "race_one_link", "co-race1")


@pytest.fixture(scope="module")
def race_person(store) -> dict:
    return _world(store, "race_one_person", "co-race2")


@pytest.fixture(scope="module")
def race_links(store) -> dict:
    return _world(store, "race_two_links", "co-race3")


@pytest.fixture(scope="module")
def route(store) -> dict:
    return _world(store, "route_sequence", "co-route")


@pytest.fixture(scope="module")
def route_owned(store) -> dict:
    return _world(store, "route_owned_company", "co-owned")


@pytest.fixture(scope="module")
def route_race(store) -> dict:
    return _world(store, "route_race", "co-rroute")


@pytest.fixture(scope="module")
def cross(store) -> dict:
    minted = _world(store, "cross_company_mint", "co-x-a")
    spent = _world(store, "cross_company_spend", "co-x-b", LINK_TOKEN=minted["token"])
    return {"minted": minted, "spent": spent}


# --- the service: one sequence in one company ----------------------------------------------------


def test_s01_every_hostile_token_is_refused_and_none_spends_the_link(svc):
    hostile = _row(svc, "hostile")
    failures = {name: attempt for name, attempt in hostile.items() if not _refused(attempt)}
    assert failures == {}, f"not refused as bootstrap_link_invalid: {failures}"
    state = _row(svc, "state_after_hostile")
    assert state["owners"] == [] and state["links_spent"] == 0, state


def test_s02_an_unknown_person_is_refused_and_spends_nothing(svc):
    assert _refused(_row(svc, "unknown_person")), _row(svc, "unknown_person")
    state = _row(svc, "state_after_unknown")
    assert state["owners"] == [] and state["links_spent"] == 0, state


def test_s03_the_first_spend_makes_the_person_the_one_owner(svc):
    accepted = _row(svc, "ann_spends")
    assert "accepted" in accepted, accepted
    assert accepted["accepted"]["id"] == "usr_ann", accepted
    assert accepted["accepted"]["kind"] == "person", accepted
    assert _row(svc, "state")["owners"] == ["usr_ann"]


def test_s04_a_spent_link_is_refused_to_another_person_and_to_the_same_one(svc):
    assert _refused(_row(svc, "ben_replays")), _row(svc, "ben_replays")
    assert _refused(_row(svc, "ann_replays")), _row(svc, "ann_replays")


def test_s05_an_owned_company_refuses_an_unspent_link(svc):
    assert _refused(_row(svc, "ben_other_link")), _row(svc, "ben_other_link")
    state = _row(svc, "state")
    assert state["links_total"] == 2 and state["links_spent"] == 1, state


def test_s06_no_link_can_be_minted_once_the_company_has_an_owner(svc):
    attempt = _row(svc, "mint_after_owner")
    assert _refused(attempt), attempt
    assert _row(svc, "state")["links_total"] == 2


def test_s07_the_audit_has_one_bootstrap_row_and_the_refusals_none(svc):
    state = _row(svc, "state")
    assert state["audit"] == [["usr_ann", "browser", "company.bootstrap_owner", "co-svc"]], state[
        "audit"
    ]


def test_s08_the_token_is_kept_as_its_hash_and_appears_in_no_audit_row(svc):
    stored = _row(svc, "stored")
    assert stored["hash_rows"] == 1, stored
    assert stored["plain_rows"] == 0, "the token itself is stored"
    assert stored["audit_rows_with_token"] == 0, "the token is in the audit log"


# --- races --------------------------------------------------------------------------------------


def test_r01_eight_persons_race_one_link_and_exactly_one_wins(race_link):
    outcomes = _row(race_link, "outcomes")
    winners = [o for o in outcomes if "accepted" in o]
    losers = [o for o in outcomes if "accepted" not in o]
    assert len(winners) == 1, f"winners: {len(winners)}"
    assert all(_refused(o) for o in losers), [o for o in losers if not _refused(o)]
    state = _row(race_link, "state")
    assert len(state["owners"]) == 1 and state["links_spent"] == 1, state
    assert len(state["audit"]) == 1, state["audit"]


def test_r02_one_person_eight_times_spends_the_link_once(race_person):
    outcomes = _row(race_person, "outcomes")
    accepted = sum(1 for o in outcomes if "accepted" in o)
    assert accepted == 1, f"accepted {accepted} of 8 attempts by one person"
    assert all(_refused(o) for o in outcomes if "accepted" not in o)
    state = _row(race_person, "state")
    assert state["owners"] == ["usr_ann"] and len(state["audit"]) == 1, state


def test_r03_two_links_and_two_persons_leave_one_owner_and_one_link_unspent(race_links):
    outcomes = _row(race_links, "outcomes")
    winners = [o for o in outcomes if "accepted" in o]
    assert len(winners) == 1, outcomes
    state = _row(race_links, "state")
    assert len(state["owners"]) == 1, state
    assert state["links_total"] == 2 and state["links_spent"] == 1, state


# --- another company's link -----------------------------------------------------------------------


def test_x01_a_link_of_one_company_is_refused_by_another(cross):
    minted = _row(cross["minted"], "token")
    assert isinstance(minted, str) and minted, "precondition: no link was minted"
    attempt = _row(cross["spent"], "attempt")
    assert _refused(attempt), attempt
    assert _row(cross["spent"], "state")["owners"] == []


# --- the route ------------------------------------------------------------------------------------


def test_t01_anonymous_is_401_unauthenticated(route):
    assert _is_problem(_row(route, "anonymous"), 401, "unauthenticated"), _row(route, "anonymous")


def test_t02_a_personal_access_token_is_401_not_a_session(route):
    assert _is_problem(_row(route, "pat_bearer"), 401, "unauthenticated"), _row(route, "pat_bearer")


def test_t03_a_session_without_the_csrf_token_is_403_csrf_rejected(route):
    assert _is_problem(_row(route, "no_csrf"), 403, "csrf_rejected"), _row(route, "no_csrf")


def test_t04_a_missing_idempotency_key_is_refused_and_spends_nothing(route):
    status = _row(route, "no_key")["status"]
    assert status in (400, 422), f"no Idempotency-Key answered {status}"


def test_t05_a_malformed_body_is_422(route):
    assert _row(route, "malformed")["status"] == 422, _row(route, "malformed")


def test_t06_an_extra_property_is_422(route):
    assert _row(route, "extra_property")["status"] == 422, _row(route, "extra_property")


def test_t07_a_get_is_refused_and_is_never_a_server_error(route):
    status = _row(route, "get")["status"]
    assert status not in (200, 201) and status < 500, f"GET answered {status}"


def test_t08_a_revoked_session_is_401(route):
    assert _is_problem(_row(route, "revoked_session"), 401, "unauthenticated")


def test_t09_no_refused_attempt_spent_the_link(route):
    state = _row(route, "state_after_refusals")
    assert state["owners"] == [] and state["links_spent"] == 0, state


def test_t10_the_first_attempt_by_a_session_is_201_the_person(route):
    happy = _row(route, "happy")
    assert happy["status"] == 201, _status(happy)
    assert happy["json"]["id"] == "usr_ann" and happy["json"]["kind"] == "person", happy["json"]


def test_t11_the_response_never_echoes_the_token_or_its_hash(route):
    echoed = _row(route, "happy_echoes_token")
    assert echoed == {"token": False, "hash": False}, echoed


def test_t12_the_same_key_and_body_replays_the_same_201(route):
    first, again = _row(route, "happy"), _row(route, "replay_same")
    assert again["status"] == 201 and again["json"] == first["json"], _status(again)


def test_t13_the_same_key_with_another_body_is_409_idempotency_mismatch(route):
    attempt = _row(route, "same_key_other_body")
    assert _is_problem(attempt, 409, "idempotency_mismatch"), _status(attempt)


def test_t14_a_person_who_spends_a_spent_link_is_403_and_is_no_owner(route):
    attempt = _row(route, "other_person_spent")
    assert _is_problem(attempt, 403, "bootstrap_link_invalid"), _status(attempt)
    assert _row(route, "state")["owners"] == ["usr_ann"]


def test_t15_an_unknown_token_is_403_bootstrap_link_invalid(route):
    attempt = _row(route, "unknown_token")
    assert _is_problem(attempt, 403, "bootstrap_link_invalid"), _status(attempt)


def test_t16_the_route_never_answers_a_server_error(route):
    answered = {
        name: summary["status"]
        for name, summary in route.items()
        if isinstance(summary, dict) and "status" in summary
    }
    assert answered and all(status < 500 for status in answered.values()), answered


def test_t17_the_owned_company_refuses_a_link_minted_before_the_owner(route_owned):
    attempt = _row(route_owned, "owned_company")
    assert _is_problem(attempt, 403, "bootstrap_link_invalid"), _status(attempt)
    state = _row(route_owned, "state")
    assert state["owners"] == ["usr_ann"], state
    assert state["links_total"] == 2 and state["links_spent"] == 1, state


def test_t18_the_route_race_lets_exactly_one_session_through(route_race):
    outcomes = _row(route_race, "outcomes")
    created = [o for o in outcomes if o["status"] == 201]
    assert len(created) == 1, [_status(o) for o in outcomes]
    others = [o for o in outcomes if o["status"] != 201]
    assert all(_is_problem(o, 403, "bootstrap_link_invalid") for o in others), [
        _status(o) for o in others
    ]
    assert len(_row(route_race, "state")["owners"]) == 1


# --- the CLI: `python -m kroker_server.bootstrap_link` ---------------------------------------


def _cli_present() -> None:
    present = [str(path) for path in MODULE_FILES if path.exists()]
    assert present, "precondition: kroker_server.bootstrap_link does not exist yet"


def _cli(
    store: dict, company: str, *, unset: tuple[str, ...] = (), **extra: str
) -> subprocess.CompletedProcess[str]:
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("DJANGO_", "KROKER_", "PYTHONPATH"))
    }
    environment["PYTHONPATH"] = str(SRC)
    environment["DJANGO_SETTINGS_MODULE"] = "kroker_server.settings.dev"
    environment.update(_env(store, company, **extra))
    for key in unset:
        environment.pop(key, None)
    return subprocess.run(
        [sys.executable, "-m", "kroker_server.bootstrap_link"],
        cwd=REPO, env=environment, capture_output=True, text=True, check=False, timeout=180,
    )  # fmt: skip


@pytest.fixture(scope="module")
def cli_unowned(store) -> subprocess.CompletedProcess[str]:
    _cli_present()
    return _cli(store, "co-cli")


def test_k01_an_unowned_company_prints_one_link_line_and_exits_0(cli_unowned):
    assert cli_unowned.returncode == 0, cli_unowned.stderr[-500:]
    lines = cli_unowned.stdout.splitlines()
    assert len(lines) == 1 and LINK.match(lines[0]), lines


def test_k02_a_trailing_slash_in_the_public_url_gives_no_double_slash(store):
    _cli_present()
    done = _cli(store, "co-cli-slash", KROKER_PUBLIC_URL=PUBLIC + "/")
    assert done.returncode == 0, done.stderr[-500:]
    line = done.stdout.strip()
    parts = urlsplit(line)
    assert parts.path == "/bootstrap" and "//" not in parts.path, line
    assert parts.fragment.startswith("token=") and LINK.match(line), line


def test_k03_the_printed_token_is_the_one_the_service_redeems(store, cli_unowned):
    _cli_present()
    token = LINK.match(cli_unowned.stdout.strip()).group(1)
    redeemed = _world(store, "cross_company_spend", "co-cli", LINK_TOKEN=token)
    attempt = _row(redeemed, "attempt")
    assert "accepted" in attempt, attempt


def test_k04_an_owned_company_prints_nothing_on_stdout_and_a_note_on_stderr(store):
    _cli_present()
    _world(store, "owned_seed", "co-cli-owned")
    done = _cli(store, "co-cli-owned")
    assert done.returncode == 0, done.stderr[-500:]
    assert done.stdout == "", done.stdout
    notes = [line for line in done.stderr.splitlines() if line.strip()]
    assert len(notes) == 1, notes


def test_k05_without_a_database_it_exits_non_zero_with_no_traceback(store):
    _cli_present()
    done = _cli(store, "co-cli-nodb", KROKER_CONTROL_DSN="postgresql://u:p@127.0.0.1:1/none")
    assert done.returncode != 0, "a link was printed with no database"
    assert "Traceback" not in done.stderr, done.stderr[-500:]
    assert done.stdout == ""


def test_k07_with_no_database_setting_it_exits_non_zero_with_no_traceback(store):
    _cli_present()
    done = _cli(store, "co-cli-unset", unset=("KROKER_CONTROL_DSN",))
    assert done.returncode != 0, f"a link was printed with no database setting: {done.stdout!r}"
    assert "Traceback" not in done.stderr, done.stderr[-500:]
    assert done.stdout == "", done.stdout


def test_k08_with_an_empty_database_setting_it_exits_non_zero_with_no_traceback(store):
    _cli_present()
    done = _cli(store, "co-cli-empty", KROKER_CONTROL_DSN="")
    assert done.returncode != 0, (
        f"a link was printed with an empty database setting: {done.stdout!r}"
    )
    assert "Traceback" not in done.stderr, done.stderr[-500:]
    assert done.stdout == "", done.stdout


def test_k06_the_token_is_kept_as_a_hash_and_logged_nowhere_else(store, cli_unowned):
    _cli_present()
    token = LINK.match(cli_unowned.stdout.strip()).group(1)
    assert token not in cli_unowned.stderr, "the token is written to stderr"
    with psycopg.connect(store["dsn"]) as conn:
        as_hash = conn.execute(
            "SELECT count(*) FROM bootstrap_link WHERE company_id = %s AND token_hash = %s",
            ["co-cli", _sha(token)],
        ).fetchone()[0]
        as_token = conn.execute(
            "SELECT count(*) FROM bootstrap_link WHERE token_hash = %s", [token]
        ).fetchone()[0]
        in_audit = conn.execute(
            "SELECT count(*) FROM audit_entry WHERE row_to_json(audit_entry)::text LIKE %s",
            [f"%{token}%"],
        ).fetchone()[0]
    assert (as_hash, as_token, in_audit) == (1, 0, 0), (as_hash, as_token, in_audit)


# --- the pending list -----------------------------------------------------------------------------


def _strings(node: Any) -> list[str]:
    if isinstance(node, dict):
        return [s for value in node.values() for s in _strings(value)]
    if isinstance(node, list):
        return [s for value in node for s in _strings(value)]
    return [node] if isinstance(node, str) else []


def test_p01_the_pending_list_no_longer_names_the_operation():
    listed = _strings(yaml.safe_load(PENDING.read_text(encoding="utf-8")))
    assert OP not in listed, f"{OP} is still pending"
