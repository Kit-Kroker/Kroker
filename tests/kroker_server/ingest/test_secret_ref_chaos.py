"""027 T418 part 2 chaos: adversarial rows for lookups_resolveSecretRef (CR-P3-11).

The contract is .workspace/tmp/be4/t418b/contract.md and api/ingest/openapi.yaml (GET
/secret-refs/{ref}: 200 SecretRefMetadata, 401, 403, 404). The lookups go through the real
sdlc.ingest.client.IngestClient, whose transport is the only substitution: the probe answers its
requests through Django's test client (see secret_ref_chaos_probes).

Pinned where they are used: a ref the client refuses never crosses the wire; a ref the server
receives that does not match the contract's pattern is never a 200 and never a 5xx (a 400, 404 or
422 is the refusal); a token that is not the ingest token (empty, wrong, a live PAT, a live session)
is a 401; the 200 body has exactly the contract's fields and never a secret value, and no request
or answer carries a planted value in any form. Rows that read a seeded ref first check that the
seeds went in (a missing secret_ref table fails them with that reason).
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import psycopg
import pytest

HERE = Path(__file__).resolve().parent  # tests/kroker_server/ingest
KIT = HERE.parent  # tests/kroker_server: control_db lives here
IDENTITY = KIT / "identity"  # sign_in_probes: the Django setup the probes share
REPO = Path(__file__).resolve().parents[3]
SRC = REPO / "src"
sys.path.insert(0, str(KIT))

from control_db import control_database  # noqa: E402 - the path above is the kit's own

pytestmark = pytest.mark.docker  # every row seeds a migrated control store and a secrets store

PROBES = "secret_ref_chaos_probes"
INGEST = "i" * 32
SECRETS_KEY = base64.b64encode(os.urandom(32)).decode()
ENV_BLOCK = ("DJANGO_", "KROKER_", "PYTHONPATH", "T418_")
BILLING, SEARCH, THIRD = "prj_billing_01", "prj_search_01", "prj_third_01"
SIX = {"ref", "kind", "masked_credential", "set_by", "set_at", "bound_projects"}
PLANTED = {
    "company/anthropic-key": "sk-live-SENTINEL-company-9d2e71",
    "project/prj_billing_01/anthropic-key": "sk-live-SENTINEL-project-4b08c3",
}


def _child(probe: str, env: dict[str, str]) -> dict[str, Any]:
    """Run one probe in an interpreter of its own; the JSON it printed last."""
    command = f"import {PROBES} as probes; probes._setup(); probes.{probe}(); probes._emit()"  # noqa: E501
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


def _login_roles(superuser: str) -> None:
    with psycopg.connect(superuser, autocommit=True) as conn:
        conn.execute(
            "CREATE ROLE kroker_secrets_login LOGIN PASSWORD 'sec-ingest' IN ROLE kroker_secrets"
        )


def _ddl(dsn: str) -> dict[str, Any]:
    """What the control store holds for secret_ref: its columns, key, and the control role."""
    with psycopg.connect(dsn, autocommit=True) as conn:
        exists = conn.execute("SELECT to_regclass('secret_ref') IS NOT NULL").fetchone()[0]
        if not exists:
            return {"exists": False}
        columns = conn.execute(
            "SELECT column_name, data_type, is_nullable FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'secret_ref' ORDER BY ordinal_position"
        ).fetchall()
        key = conn.execute(
            "SELECT a.attname FROM pg_index i JOIN pg_attribute a "
            "ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey) "
            "WHERE i.indrelid = 'secret_ref'::regclass AND i.indisprimary "
            "ORDER BY array_position(i.indkey, a.attnum)"
        ).fetchall()
        role = conn.execute("SELECT count(*) FROM pg_roles WHERE rolname = 'kroker_control'")
        has_role = role.fetchone()[0] == 1
        rights = None
        if has_role:
            rights = conn.execute(
                "SELECT has_table_privilege('kroker_control', 'secret_ref', 'SELECT'), "
                "has_table_privilege('kroker_control', 'secret_ref', 'INSERT')"
            ).fetchone()
        return {
            "exists": True,
            "columns": [list(row) for row in columns],
            "key": [row[0] for row in key],
            "role": has_role,
            "rights": list(rights) if rights else None,
        }


def _stored(superuser: str) -> dict[str, tuple[bytes, str]]:
    """Every row of secrets.secret: name -> (the stored bytes, who set it)."""
    with psycopg.connect(superuser, autocommit=True) as conn:
        found = conn.execute("SELECT name, value, set_by FROM secrets.secret").fetchall()
    return {name: (bytes(value), set_by) for name, value, set_by in found}


@pytest.fixture(scope="module")
def world():
    with control_database() as info:
        base = f"127.0.0.1:{info['port']}/data"
        superuser = f"postgresql://postgres:{info['password']}@{base}"
        _login_roles(superuser)
        result = _child(
            "ref_world",
            {
                "KROKER_CONTROL_DSN": info["dsn"],
                "KROKER_COMPANY_ID": "company",
                "KROKER_INGEST_TOKEN": INGEST,
                "KROKER_SECRETS_KEY": SECRETS_KEY,
                "KROKER_DATA_DSN_SECRETS": f"postgresql://kroker_secrets_login:sec-ingest@{base}",
            },
        )
        ddl = _ddl(info["dsn"])
        stored = _stored(superuser)
    assert "crash" not in result, result["crash"]
    return {**result, "ddl": ddl, "stored": stored}


@pytest.fixture(scope="module")
def bare():
    with control_database() as info:
        result = _child(
            "bare_ref_world",
            {"KROKER_CONTROL_DSN": info["dsn"], "KROKER_COMPANY_ID": "company"},
        )
    assert "crash" not in result, result["crash"]
    return result


# --- helpers -------------------------------------------------------------------------------------


def _describe(outcome: dict) -> str:
    if "ok" in outcome:
        return "200"
    if "error" in outcome:
        return f"{outcome['error']} {outcome['status']} {outcome['code']}"
    return outcome.get("raised", "no outcome")[:200]


def _seeded(world: dict) -> None:
    """A row that reads a seeded ref: the seeds went in (a missing table fails here, with why)."""
    for step in ("seed_companies", "seed_secret_refs"):
        value = world[step]
        assert not (isinstance(value, dict) and "raised" in value), (
            f"precondition: {step} did not write: {value.get('raised')}"
        )


def _answer(world: dict, name: str) -> dict:
    """The 200 body of a lookup; the row fails with the answer it did get otherwise."""
    _seeded(world)
    outcome = world[name]
    assert "ok" in outcome, f"precondition: {name} did not answer 200: {_describe(outcome)}"
    return outcome["ok"]


def _refusal(world: dict, name: str, status: int, code: str | None) -> None:
    _seeded(world)
    outcome = world[name]
    assert outcome.get("status") == status and (code is None or outcome.get("code") == code), (
        f"{name}: expected {status} {code}, got {_describe(outcome)}"
    )


def _calls(world: dict) -> list[dict]:
    """Every request the client made, in every step."""
    found = []
    for value in world.values():
        if isinstance(value, dict) and "wire" in value:
            found.extend(value["wire"])
    return found


def _when(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


# --- the table and its grants --------------------------------------------------------------------


def test_g01_secret_ref_is_the_contract_table(world):
    ddl = world["ddl"]
    assert ddl["exists"], "precondition: the secret_ref table does not exist (migration 0004)"
    columns = {name: (kind, nullable) for name, kind, nullable in ddl["columns"]}
    assert columns == {
        "company_id": ("text", "NO"),
        "ref": ("text", "NO"),
        "kind": ("text", "NO"),
        "masked_credential": ("text", "YES"),
        "set_by": ("text", "NO"),
        "set_at": ("timestamp with time zone", "NO"),
    }, columns
    assert ddl["key"] == ["company_id", "ref"], ddl["key"]


def test_g02_the_control_role_may_read_and_write_it(world):
    ddl = world["ddl"]
    assert ddl["exists"], "precondition: the secret_ref table does not exist (migration 0004)"
    assert ddl["role"], "precondition: no kroker_control role"
    assert ddl["rights"] == [True, True], ddl["rights"]


def test_g03_the_migration_and_roles_sql_grant_it(world):
    migration = REPO / "src" / "kroker_migrate" / "versions" / "control" / "0004_secret_ref.sql"
    assert migration.exists(), "precondition: migration 0004_secret_ref.sql is not written"
    text = migration.read_text(encoding="utf-8")
    assert "CREATE TABLE secret_ref" in text, text[:200]
    assert "GRANT ALL PRIVILEGES ON TABLE secret_ref TO kroker_control;" in text
    for line in text.splitlines():  # no trailing comment after a statement's ';'
        assert not (";" in line and "--" in line.split(";", 1)[1]), line
    roles = (REPO / "docs" / "data-model" / "roles.sql").read_text(encoding="utf-8")
    assert "GRANT ALL PRIVILEGES ON TABLE secret_ref TO kroker_control;" in roles


# --- the lookups, through the client -------------------------------------------------------------


def test_b01_a_company_ref_answers_its_metadata_and_nothing_else(world):
    body = _answer(world, "lookup_company_ok")
    assert set(body) == SIX, sorted(body)
    assert body["ref"] == "company/anthropic-key"
    assert body["kind"] == "api_key"
    assert body["masked_credential"] == "...9f4a", body["masked_credential"]


def test_b02_a_project_ref_lists_its_bound_projects_and_its_own_project(world):
    body = _answer(world, "lookup_project_billing")
    assert body["bound_projects"] == [BILLING, SEARCH, THIRD], body["bound_projects"]


def test_b03_a_project_bound_twice_is_listed_once_and_the_list_is_sorted(world):
    body = _answer(world, "lookup_company_ok")
    bound = body["bound_projects"]
    assert bound == sorted(set(bound)), bound
    assert bound == [BILLING, SEARCH], bound  # Search holds two bindings of one connection


def test_b04_a_project_with_no_binding_is_listed_for_its_own_ref(world):
    body = _answer(world, "lookup_project_search")
    assert body["bound_projects"] == [SEARCH], body["bound_projects"]
    assert body["masked_credential"] == "...c0de"


def test_b05_a_project_that_does_not_exist_is_not_listed(world):
    body = _answer(world, "lookup_project_gone")
    assert body["bound_projects"] == [], body["bound_projects"]


def test_b06_a_ref_with_no_binding_lists_nothing_even_when_another_company_binds_it(world):
    """Another company's connection with the same ref binds Search; ours must not list it."""
    body = _answer(world, "lookup_no_binding")
    assert body["bound_projects"] == [], body["bound_projects"]


def test_b07_another_refs_binding_and_another_companys_binding_are_not_listed(world):
    """Third is bound through our connection of another ref, and through another company's
    connection of our ref: neither makes it bound to our company-wide ref."""
    body = _answer(world, "lookup_company_ok")
    assert THIRD not in body["bound_projects"], body["bound_projects"]
    other = _answer(world, "lookup_other_key")
    assert other["bound_projects"] == [BILLING], other["bound_projects"]


def test_b08_our_company_answers_the_ref_it_shares_with_another_company(world):
    body = _answer(world, "lookup_company_ok")
    assert body["masked_credential"] == "...9f4a", body["masked_credential"]
    assert body["set_by"] == "usr_ann", body["set_by"]


def test_b09_another_companys_only_ref_is_404_not_found(world):
    _refusal(world, "lookup_other_company_only", 404, "not_found")


def test_b10_a_ref_nobody_wrote_is_404_not_found(world):
    _refusal(world, "lookup_unknown", 404, "not_found")


def test_b11_the_metadata_has_the_contract_shapes(world):
    import re

    body = _answer(world, "lookup_project_billing")
    assert re.fullmatch(
        r"company/[a-z0-9][a-z0-9_-]*|project/[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_-]*", body["ref"]
    ), body["ref"]
    assert re.fullmatch(r"usr_[A-Za-z0-9_-]+", body["set_by"]), body["set_by"]
    assert _when(body["set_at"]).utcoffset().total_seconds() == 0, body["set_at"]
    assert body["masked_credential"] is None, body["masked_credential"]  # nullable, and null here
    assert all(re.fullmatch(r"prj_[A-Za-z0-9_-]+", p) for p in body["bound_projects"])


def test_b12_a_lower_case_percent_encoded_slash_is_the_same_ref(world):
    _seeded(world)
    outcome = world["lookup_lower_pct"]
    assert "ok" in outcome, f"precondition: the lower-case encoding did not answer: {outcome}"
    assert outcome["ok"] == _answer(world, "lookup_company_ok")


def test_b13_the_slash_crosses_the_wire_as_one_encoded_segment(world):
    _answer(world, "lookup_company_ok")
    path = world["lookup_company_ok"]["wire"][0]["path"]
    assert path == "/ingest/v1/secret-refs/company%2Fanthropic-key", path


# --- refs the client refuses before any request --------------------------------------------------


def test_c01_the_client_refuses_each_hostile_ref_before_any_request(world):
    failures = []
    names = sorted(name for name in world if name.startswith("bad_ref_"))
    assert len(names) == 16, names
    for name in names:
        outcome = world[name]
        if not str(outcome.get("raised", "")).startswith("ValueError"):
            failures.append((name, _describe(outcome)))
        elif outcome.get("wire"):
            failures.append((name, "sent a request", outcome["wire"][0]["path"]))
    assert failures == [], failures


# --- refs the server receives as they are -------------------------------------------------


def _refused_by_server(world: dict, names: list[str]) -> None:
    _seeded(world)
    failures = []
    for name in names:
        outcome = world[name]
        if "ok" in outcome:
            failures.append((name, "answered 200", outcome["ok"]))
        elif outcome.get("status") not in (400, 404, 422):
            failures.append((name, _describe(outcome)))
    assert failures == [], failures


def test_d01_a_double_encoded_or_traversing_ref_is_refused(world):
    _refused_by_server(world, [
        "raw_double_encoded", "raw_traversal_events", "raw_traversal_deep",
        "raw_traversal_project", "raw_dot_dot",
    ])  # fmt: skip


def test_d02_a_nul_upper_case_or_trailing_ref_is_refused(world):
    _refused_by_server(world, [
        "raw_nul", "raw_nul_alone", "raw_upper", "raw_trailing_slash", "raw_trailing_space",
        "raw_cyrillic_o",
    ])  # fmt: skip


def test_d03_a_plus_encoded_question_extended_long_or_empty_ref_is_refused(world):
    _refused_by_server(world, [
        "raw_plus", "raw_encoded_question", "raw_extra_segment", "raw_long", "raw_empty",
    ])  # fmt: skip


# --- auth ----------------------------------------------------------------------------------------


def test_e01_a_client_with_no_token_configured_fails_before_any_request(world):
    outcome = world["auth_from_env_no_token"]
    assert str(outcome.get("raised", "")).startswith("IngestConfigError"), outcome


@pytest.mark.parametrize(
    "name", ["auth_empty_token", "auth_wrong_token", "auth_pat", "auth_session"]
)
def test_e02_a_token_that_is_not_the_ingest_token_is_401(world, name):
    for step in ("mint_pat", "open_session"):
        value = world[step]
        assert not (isinstance(value, dict) and "raised" in value), (
            f"precondition: {step} did not run: {value.get('raised')}"
        )
    outcome = world[name]
    assert outcome.get("status") == 401 and outcome.get("code") == "unauthenticated", (
        f"{name}: expected 401 unauthenticated, got {_describe(outcome)}"
    )
    assert outcome.get("error") == "IngestRefused", outcome


def test_e03_a_refused_lookup_carries_no_metadata_or_value(world):
    for name in ("auth_empty_token", "auth_wrong_token", "auth_pat", "auth_session"):
        assert "ok" not in world[name], (name, world[name].get("ok"))
        for call in world[name].get("wire", []):
            for marker in ("anthropic-key", "...9f4a", "usr_ann", PLANTED["company/anthropic-key"]):
                assert marker not in call["text"], (name, marker)


def test_e04_with_no_ingest_token_configured_every_caller_is_401(bare):
    for name in ("bare_token", "bare_empty"):
        outcome = bare[name]
        assert outcome.get("status") == 401 and outcome.get("code") == "unauthenticated", (
            f"{name}: expected 401 unauthenticated, got {_describe(outcome)}"
        )


# --- no value, anywhere --------------------------------------------------------------------------


def test_f01_no_request_or_answer_carries_a_planted_value_in_any_form(world):
    plant = world["plant_secrets"]
    assert not (isinstance(plant, dict) and "raised" in plant), f"precondition: {plant}"
    assert set(PLANTED) <= set(world["stored"]), (
        f"precondition: the values are not in the secrets store: {sorted(world['stored'])}"
    )
    texts = [call["text"] for call in _calls(world)]
    leaks = []
    for name, value in PLANTED.items():
        raw = value.encode("utf-8")
        stored_bytes, _ = world["stored"][name]
        markers = {
            value,
            base64.b64encode(raw).decode(),
            raw.hex(),
            base64.b64encode(stored_bytes).decode(),
            stored_bytes.hex(),
        }
        for text in texts:
            leaks.extend((name, marker) for marker in markers if marker in text)
    assert leaks == [], leaks


def test_f02_every_200_body_has_exactly_the_metadata_fields(world):
    _seeded(world)
    bodies = [
        (name, world[name]["ok"])
        for name in world
        if isinstance(world[name], dict) and "ok" in world[name]
    ]
    assert bodies, "precondition: no lookup answered 200"
    wrong = [(name, sorted(body)) for name, body in bodies if set(body) != SIX]
    assert wrong == [], wrong


# --- no server error -----------------------------------------------------------------------------


def test_z01_no_request_was_answered_with_a_server_error(world):
    bad = [(call["path"], call["status"]) for call in _calls(world) if call["status"] >= 500]
    assert bad == [], bad
