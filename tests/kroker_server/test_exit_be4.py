"""027 T423: the stage exit of the be4 seat, as the rows of contract T423 name it.

Three groups. The sweep: every implemented operation (the contract's operations minus
tests/conformance/pending_operations.yaml, derived here, never listed by hand) that is not public
answers an anonymous request 401 application/problem+json with the unauthenticated code; the public
ones do not. Control and ingest run in kroker_server.settings.dev over a migrated control store
(docker); the data plane runs in kroker_gateway.settings with no store. The two people: Ann
(tech_lead of Billing) and Bob (developer of Search) with real sessions, who see and carry only
their own project. The guard: an agent session is refused, and the decisions_* operations stay
pending until an endpoint-level assertion exists for them.

The probes run in child interpreters (exit_be4_probes.py). Rows that read the control store are
docker-marked; the rest run without docker.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

import pytest
import yaml

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
PENDING = REPO / "tests" / "conformance" / "pending_operations.yaml"
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(HERE / "projects"))  # projects_kit: the child runner and the OIDC stub

from projects_kit import Stub, child, control_database, oidc_env  # noqa: E402

from scripts.contracts.bundle import bundle  # noqa: E402 - the repo root is on the path above

PROBE = "exit_be4_probes"
CLIENT = "kroker-test-console"
PROBLEM = "application/problem+json"
METHODS = ("get", "put", "post", "delete", "patch", "head", "options", "trace")
PREFIX = {"control-plane": "/api/v1", "ingest": "/ingest/v1", "data-plane": "/data/v1"}
BILLING, SEARCH = "prj_billing_01", "prj_search_01"
ANN_NAME = "Ann Martin"
SERVER_PLANES = ("control-plane", "ingest")
GATEWAY_PLANE = "data-plane"


# --- the contract: the operations, derived from the bundled planes and the pending list ----------


def _pending() -> dict[str, list[str]]:
    return yaml.safe_load(PENDING.read_text(encoding="utf-8"))


def _resolve(document: dict, node: dict) -> dict:
    while isinstance(node, dict) and "$ref" in node:
        target: Any = document
        for part in node["$ref"].removeprefix("#/").split("/"):
            target = target[part]
        node = target
    return node


def _sample(document: dict, schema: dict) -> Any:
    """A value of the schema's shape: its first enum member, the required members of an object, one
    item of an array, a minimum, or a string that matches its pattern (checked)."""
    schema = _resolve(document, schema)
    if "enum" in schema:
        return schema["enum"][0]
    if schema.get("type") == "object" or "properties" in schema:
        required = schema.get("required", [])
        return {name: _sample(document, schema["properties"][name]) for name in required}
    kind = schema.get("type")
    if kind == "array":
        return [
            _sample(document, schema["items"]) for _ in range(max(1, schema.get("minItems", 1)))
        ]
    if kind in ("integer", "number"):
        return max(1, schema.get("minimum", 1))
    if kind == "boolean":
        return True
    if schema.get("format") == "date-time":
        return "2026-12-30T00:00:00Z"
    pattern = schema.get("pattern")
    if pattern:
        literal = re.match(r"\^([a-z]+_)", pattern)
        stem = literal.group(1) if literal else ""
        words = re.findall(r"[A-Za-z]+_?", pattern)  # the literal words of an alternation too
        candidates = [
            stem + "t423sample01",
            stem + "t423sample01.t423sample01",
            "/t423",
            "sha256:" + "a" * 64,
            "company/t423sample01",
            "project/t423sample01/t423sample01",
            "t423",
            *(word + "t423sample01" for word in words),
            *words,
        ]
        matching = [value for value in candidates if re.search(pattern, value)]
        assert matching, f"no sample matches {pattern!r}"
        return matching[0]
    return "t423-sample"


def _operations(plane: str) -> list[dict[str, Any]]:
    """Every operation of the plane's bundled contract, as the request an anonymous client sends:
    method, URL (path parameters and required query members filled), required headers and a body
    of the request schema's shape, and whether the plane's pending list names it."""
    with tempfile.TemporaryDirectory(prefix="t423-", dir="/var/tmp") as held:
        bundled = bundle(REPO / "api" / plane / "openapi.yaml", Path(held) / f"{plane}.yaml")
        document = yaml.safe_load(bundled.read_text(encoding="utf-8"))
    pending = set(_pending()[plane])
    described = []
    for path, item in document["paths"].items():
        for method, op in item.items():
            if method not in METHODS or not isinstance(op, dict):
                continue
            if op["operationId"] in pending:  # no server answers it: nothing to send
                described.append(_listed(plane, method, op, pending=True))
                continue
            params = [
                _resolve(document, p) for p in item.get("parameters", []) + op.get("parameters", [])
            ]
            url_path, query, headers = path, [], {}
            for param in params:
                if param["in"] == "path":
                    value = _sample(document, param["schema"])
                    url_path = url_path.replace(
                        "{" + param["name"] + "}", quote(str(value), safe="")
                    )
                elif param.get("required") and param["in"] == "header":
                    key = "HTTP_" + param["name"].upper().replace("-", "_")
                    headers[key] = str(_sample(document, param["schema"]))
                elif param.get("required") and param["in"] == "query":
                    value = _sample(document, param["schema"])
                    values = value if isinstance(value, list) else [value]
                    query += [(param["name"], str(v)) for v in values]
            media = op.get("requestBody", {}).get("content", {}).get("application/json")
            body = _sample(document, media["schema"]) if media else None
            url = PREFIX[plane] + url_path + ("?" + urlencode(query) if query else "")
            described.append(
                {
                    **_listed(plane, method, op, pending=False),
                    "url": url,
                    "headers": headers,
                    "body": body,
                }
            )
    return described


def _listed(plane: str, method: str, op: dict, *, pending: bool) -> dict[str, Any]:
    return {
        "id": f"{plane}:{op['operationId']}",
        "op": op["operationId"],
        "plane": plane,
        "method": method.upper(),
        "url": None,
        "headers": {},
        "body": None,
        "public": op.get("x-kroker-permission") == "public",
        "implemented": not pending,
    }


def _plan(planes: tuple[str, ...]) -> list[dict[str, Any]]:
    return [item for plane in planes for item in _operations(plane) if item["implemented"]]


SERVER_PLAN = _plan(SERVER_PLANES)
GATEWAY_PLAN = _plan((GATEWAY_PLANE,))
SERVER_OPEN = [item for item in SERVER_PLAN if not item["public"]]
GATEWAY_OPEN = [item for item in GATEWAY_PLAN if not item["public"]]
SERVER_PUBLIC = [item for item in SERVER_PLAN if item["public"]]


def _ids(items: list[dict[str, Any]]) -> list[str]:
    return [item["id"] for item in items]


# --- helpers over the probes' answers -----------------------------------------------------------


def _answer(result: dict, key: str) -> dict:
    if "crash" in result:
        pytest.fail(f"the probe crashed:\n{result['crash']}", pytrace=False)
    if key not in result:
        pytest.fail(f"the probe reported nothing for {key!r}", pytrace=False)
    answer = result[key]
    if "raised" in answer:
        pytest.fail(f"{key}: the request raised {answer['raised']}", pytrace=False)
    return answer


def _json(answer: dict) -> Any:
    return json.loads(answer["text"]) if answer["text"] else {}


def _items(answer: dict) -> list[dict]:
    assert answer["status"] == 200, (answer["status"], answer["text"][:200])
    return _json(answer)["items"]


# --- fixtures -----------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def stub():
    with Stub(client_id=CLIENT) as running:
        yield running


@pytest.fixture(scope="module")
def server_answers(stub) -> dict:
    """Anonymous answers of every implemented control-plane and ingest operation."""
    with control_database() as info:
        env = {**oidc_env(stub, dsn=info["dsn"]), "T423_PLAN": json.dumps(SERVER_PLAN)}
        result = child("sweep", env, module=PROBE)
    assert "crash" not in result, result
    return result


@pytest.fixture(scope="module")
def gateway_answers() -> dict:
    """Anonymous answers of every implemented data-plane operation (no store)."""
    result = child(
        "sweep",
        {"T423_PLAN": json.dumps(GATEWAY_PLAN)},
        settings="kroker_gateway.settings",
        module=PROBE,
    )
    assert "crash" not in result, result
    return result


@pytest.fixture(scope="module")
def people(stub) -> dict:
    """Ann and Bob in one store, each with a session, every read and write recorded."""
    with control_database() as info:
        result = child("world", oidc_env(stub, dsn=info["dsn"]), module=PROBE)
    assert "crash" not in result, result
    return result


@pytest.fixture(scope="module")
def guard_answers() -> dict:
    result = child("guard", module=PROBE)
    assert "crash" not in result, result
    return result


# --- a: the sweep -------------------------------------------------------------------------------


@pytest.mark.docker
@pytest.mark.parametrize("item", SERVER_OPEN, ids=_ids(SERVER_OPEN))
def test_a01_an_anonymous_server_operation_answers_401_problem_json(item, server_answers):
    answer = _answer(server_answers, item["id"])
    assert answer["status"] == 401, (item["id"], answer["status"])
    assert answer["content_type"].startswith(PROBLEM), (item["id"], answer["content_type"])
    body = _json(answer)
    assert body.get("status") == 401 and body.get("code") == "unauthenticated", (item["id"], body)


@pytest.mark.parametrize("item", GATEWAY_OPEN, ids=_ids(GATEWAY_OPEN))
def test_a02_an_anonymous_data_plane_operation_answers_401_problem_json(item, gateway_answers):
    answer = _answer(gateway_answers, item["id"])
    assert answer["status"] == 401, (item["id"], answer["status"])
    assert answer["content_type"].startswith(PROBLEM), (item["id"], answer["content_type"])
    body = _json(answer)
    assert body.get("status") == 401 and body.get("code") == "unauthenticated", (item["id"], body)


@pytest.mark.docker
@pytest.mark.parametrize("item", SERVER_PUBLIC, ids=_ids(SERVER_PUBLIC))
def test_a03_a_public_server_operation_does_not_answer_401(item, server_answers):
    answer = _answer(server_answers, item["id"])
    assert answer["status"] != 401, (item["id"], answer["status"])


# --- b: two people with real sessions -----------------------------------------------------------


@pytest.mark.docker
def test_b01_each_person_lists_only_their_own_project(people):
    assert {row["id"] for row in _items(_answer(people, "ann:projects"))} == {BILLING}
    assert {row["id"] for row in _items(_answer(people, "bob:projects"))} == {SEARCH}


@pytest.mark.docker
@pytest.mark.parametrize(
    ("who", "own"), [("ann", BILLING), ("bob", SEARCH)], ids=["ann-billing", "bob-search"]
)
def test_b02_a_person_reads_their_own_project_and_its_members_and_deciders(who, own, people):
    for name, key in (("project", "id"), ("members", None), ("deciders", "project_id")):
        answer = _answer(people, f"{who}:{name}:own")
        assert answer["status"] == 200, (who, name, answer["status"])
        if key:
            assert _json(answer)[key] == own, (who, name)
    assert _items(_answer(people, f"{who}:members:own")), (who, "no member listed")


@pytest.mark.docker
@pytest.mark.parametrize("who", ["ann", "bob"])
def test_b03_another_projects_id_answers_404_on_project_members_and_deciders(who, people):
    for name in ("project:other", "members:other", "deciders:other"):
        assert _answer(people, f"{who}:{name}")["status"] == 404, (who, name)


@pytest.mark.docker
@pytest.mark.parametrize("who", ["ann", "bob"])
def test_b04_the_people_list_does_not_carry_the_other_projects_id(who, people):
    answer = _answer(people, f"{who}:people")
    assert answer["status"] == 200, answer["status"]
    other, own = (SEARCH, BILLING) if who == "ann" else (BILLING, SEARCH)
    assert own in answer["text"], (who, "the caller's own project is not in /people")
    assert other not in answer["text"], (who, "the other project's id is in /people")


@pytest.mark.docker
def test_b05_ann_audit_holds_her_projects_entries_and_no_other(people):
    rows = _items(_answer(people, "ann:audit"))
    projects = {(row.get("project") or {}).get("id") for row in rows}
    assert projects == {BILLING}, sorted(str(p) for p in projects)


@pytest.mark.docker
def test_b06_the_audit_filter_on_another_project_is_403_for_ann(people):
    assert _answer(people, "ann:audit:other")["status"] == 403


@pytest.mark.docker
def test_b07_bob_audit_is_403_for_a_developer(people):
    answer = _answer(people, "bob:audit")
    assert answer["status"] == 403, answer["status"]
    assert _json(answer).get("code") == "scope_missing", _json(answer)


@pytest.mark.docker
@pytest.mark.parametrize("who", ["ann", "bob"])
def test_b08_me_is_the_caller_and_carries_no_other_projects_id(who, people):
    answer = _answer(people, f"{who}:me")
    assert answer["status"] == 200, answer["status"]
    other, own = (SEARCH, BILLING) if who == "ann" else (BILLING, SEARCH)
    assert own in answer["text"], (who, "the caller's own project is not in /me")
    assert other not in answer["text"], (who, "the other project's id is in /me")
    if who == "bob":
        assert ANN_NAME not in answer["text"], "Bob's /me names Ann"


@pytest.mark.docker
@pytest.mark.parametrize(
    ("who", "own"), [("ann", BILLING), ("bob", SEARCH)], ids=["ann-billing", "bob-search"]
)
def test_b09_a_minted_gateway_token_carries_only_the_callers_own_project(who, own, people):
    answer = _answer(people, f"{who}:mint")
    assert answer["status"] == 200, (answer["status"], answer["text"][:200])
    assert answer["token_projects"] == [own], answer["token_projects"]
    assert [row["project_id"] for row in _json(answer)["claims"]["projects"]] == [own]


@pytest.mark.docker
@pytest.mark.parametrize("who", ["ann", "bob"])
def test_b10_a_mint_for_another_project_is_refused_403(who, people):
    answer = _answer(people, f"{who}:mint:other")
    assert answer["status"] == 403, (who, answer["status"])
    assert _json(answer).get("code") == "scope_missing", _json(answer)


# --- x: adversarial rows of my own ---------------------------------------------------------------


@pytest.mark.docker
def test_x01_a_forged_session_cookie_answers_401_not_the_data(people):
    answer = _answer(people, "ann:garbage")
    assert answer["status"] == 401, answer["status"]
    assert _json(answer).get("code") == "unauthenticated", _json(answer)


@pytest.mark.docker
def test_x02_bob_gets_no_trace_of_billing_from_a_refused_read(people):
    for name in ("project:other", "members:other", "deciders:other", "audit:other"):
        answer = _answer(people, f"bob:{name}")
        assert BILLING not in answer["text"], (name, "Billing's id is in a refused answer")
        assert ANN_NAME not in answer["text"], (name, "Ann's name is in a refused answer")


@pytest.mark.docker
def test_x03_a_refused_mint_carries_no_token(people):
    for who in ("ann", "bob"):
        answer = _answer(people, f"{who}:mint:other")
        assert "access_token" not in answer["text"], who
        assert "token_projects" not in answer, who


# --- g: the guard and the decisions still pending -----------------------------------------------


def test_g01_an_agent_session_is_refused_at_the_guard_as_not_a_person(guard_answers):
    answer = _answer(guard_answers, "guard:agent")
    assert answer.get("status") == 403 and answer.get("code") == "not_a_person", answer


def test_g02_no_principal_is_401_unauthenticated_at_the_guard(guard_answers):
    answer = _answer(guard_answers, "guard:anonymous")
    assert answer.get("status") == 401 and answer.get("code") == "unauthenticated", answer


def test_g03_every_decisions_operation_stays_pending_until_its_endpoint_is_asserted():
    """Fails loudly: a decisions_* operation that leaves the pending list has an endpoint, and
    needs its own endpoint-level assertion for the agent principal (T423 row 3)."""
    decisions = sorted(
        op["op"] for op in _operations("control-plane") if op["op"].startswith("decisions_")
    )
    assert decisions, "the contract names no decisions_* operation: the row checks nothing"
    pending = set(_pending()["control-plane"])
    leaving = [op for op in decisions if op not in pending]
    assert not leaving, (
        f"{leaving} left the pending list: add the endpoint-level assertion that an agent "
        "session is refused 403 not_a_person on it (T423 row 3)"
    )
