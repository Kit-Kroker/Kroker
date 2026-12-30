"""027 T406 (stage BE-4): the shared HTTP behaviour under hostile input.

Contract: .workspace/tmp/be4/t406/contract.md. These rows go past the round-A file
(test_http_behaviour.py): hostile cursors (malformed, mistyped, oversized, overflowing the
database's key type); limits at and beyond the cap; paging that must not carry one scope's rows
into another's; If-Match variants that are not exactly the current tag; hostile values for the tag
function; idempotency keys that are not visible ASCII; races on one key with equal and with
different bodies; an action that fails after it wrote, or returns a status or reference that is
not one; and problem responses that echo a secret the caller sent.

Two child interpreters run the probe. The `core` mode needs no database: the rows that do not
touch one run in the default tier. The `db` mode runs against a real postgres:16.16 migrated by
kroker_migrate (control_db.control_database), seeded with an interleaved audit trail for two
projects and a second company; those rows are docker-marked.

Each probe section runs on its own: a missing module fails the rows that need it, with its
reason, and no other row. A hostile cursor is made by decoding a real cursor and re-encoding it
with one leaf changed; each such row has a control with the same cursor unchanged. The payload
reaches the child on stdin, because a megabyte cursor would overflow an argv entry.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from control_db import control_database

REPO = Path(__file__).resolve().parents[2]
PROBE_DSN = "postgresql://probe@127.0.0.1:5432/kroker_control"
SECRET_CURSOR = "SECRET-CURSOR-t406!"
SECRET_KEY = "SECRET-KEY-t406 x"
CAP = 200


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


HOSTILE_CURSORS: dict[str, str] = {
    "not_base64": "%%% not a cursor %%%",
    "standard_base64_chars": base64.b64encode(b"\xfb\xef\xbe").decode(),
    "newline_inside": "abc\ndef",
    "nul_byte": "abc\x00def",
    "empty": "",
    "whitespace": "   ",
    "padding_only": "====",
    "fullwidth_lookalike": "ａｂｃ",
    "megabyte": "A" * (1 << 20),
    "json_array": _b64(b"[1,2,3]"),
    "json_number": _b64(b"42"),
    "json_null": _b64(b"null"),
    "json_string": _b64(b'"x"'),
    "json_deep_nesting": _b64(b"[" * 200 + b"]" * 200),
    "invalid_utf8": _b64(b"\xff\xfe"),
    "not_json": _b64(b"{not json"),
    "json_nan": _b64(b'{"id": NaN}'),
    "json_infinite_number": _b64(b'{"id": 1e400}'),
    "json_extra_members": _b64(b'{"id": 1, "x": {"y": [1, 2]}}'),
    "bool_for_integer": _b64(b'{"id": true}'),
    "secret_malformed": SECRET_CURSOR,
}
LIMITS: dict[str, Any] = {
    "zero": 0,
    "negative": -1,
    "huge_negative": -(10**30),
    "fraction": 5.5,
}
IF_MATCH: dict[str, str] = {
    "star": "*",
    "current_twice": "{current}, {current}",
    "other_then_current": '"zz", {current}',
    "trailing_comma": "{current},",
    "truncated": "{current_minus_last}",
    "extended": "{current}x",
    "inner_space": "{current_first} {current_rest}",
    "uppercase": "{current_upper}",
    "empty_tag": '""',
    "empty": "",
    "spaces": "   ",
    "tag_then_garbage": "{current} garbage",
    "tag_then_nul": "{current}\x00",
}
HOSTILE_KEYS: dict[str, str] = {
    "empty": "",
    "nul": "k\x00",
    "del": "k\x7f",
    "tab": "k\tx",
    "newline": "k\nx",
    "space_inside": "k x",
    "leading_space": " k",
    "fullwidth_lookalike": "ｋ1",
    "emoji": "k\U0001f600",
    "too_long": "k" * 256,
    "secret": SECRET_KEY,
}

# Interleaved audit trail: ids run in insertion order, every tenth row (g % 10 = 5) is other's and
# the rest are acme's, alternating p1 and p2. acme: 261 rows, 116 of them in p1. other: 29 rows.
# So a cursor from either company points into rows the other company owns.
SEED = [
    "INSERT INTO project (company_id, id, name) VALUES "
    "('acme', 'p1', 'P1'), ('acme', 'p2', 'P2'), ('other', 'p1', 'OP1')",
    "INSERT INTO audit_entry "
    "(company_id, principal, principal_kind, channel, action, object, at, project) "
    "SELECT CASE WHEN g % 10 = 5 THEN 'other' ELSE 'acme' END, "
    "CASE WHEN g % 10 = 5 THEN 'ux' ELSE 'u1' END, 'person', 'web', "
    "CASE WHEN g % 10 = 5 THEN 'o' ELSE 'a' END || lpad(g::text, 4, '0'), 'x', now(), "
    "CASE WHEN g % 10 = 5 THEN 'p1' WHEN g % 2 = 1 THEN 'p1' ELSE 'p2' END "
    "FROM generate_series(1, 290) AS g ORDER BY g",
]


PROBE = r"""
import base64
import json
import re
import sys
import threading
import time
from datetime import datetime, timezone

import django

django.setup()

from django.db import connection, transaction
from django.test import RequestFactory

from kroker_server.apps.audit.models import AuditEntry
from kroker_server.db.scoping import Scope

MODE = sys.argv[1]
PAYLOAD = json.loads(sys.stdin.read())
RESULTS = {"errors": []}
TAG = re.compile(r'"[\x21\x23-\x7e]*"')
CAP = 200
ID = ["id"]
TEXT = ["action", "id"]


class Rollback(Exception):
    pass


def mod(name):
    return __import__(name, fromlist=["_"])


def scope(company, projects):
    return Scope(company, frozenset(projects))


def view(response):
    return {
        "status": response.status_code,
        "type": response.get("Content-Type", ""),
        "text": response.content.decode("utf-8", "replace"),
    }


def attempt(run, shape=None):
    try:
        value = run()
        return {"returned": shape(value) if shape else True}
    except Exception as error:
        if type(error).__name__ == "ApiProblem":
            try:
                rendered = mod("kroker_server.http.problems").problem_response(error)
            except Exception as rendering:
                return {"raised": "RenderError", "message": str(rendering)[:300]}
            return {"problem": True, **view(rendered)}
        return {"raised": type(error).__name__, "message": str(error)[:300]}


def record(name, run, shape=None):
    RESULTS[name] = attempt(run, shape)


def rows_shape(result):
    items, cursor = result
    return {
        "rows": [[row.company_id, row.id, row.project] for row in items],
        "more": cursor is not None,
    }


def tag_shape(value):
    text = value if isinstance(value, str) else None
    return {"valid": text is not None and bool(TAG.fullmatch(text)), "length": len(value)}


def json_shape(value):
    return {"json": True, "type": type(value).__name__}


def page(queryset, order, cursor=None, **options):
    return mod("kroker_server.http.paging").page(queryset, order, cursor=cursor, **options)


def leaves(node, fn):
    if isinstance(node, dict):
        return {key: leaves(value, fn) for key, value in node.items()}
    if isinstance(node, list):
        return [leaves(value, fn) for value in node]
    return fn(node)


def decode(cursor):
    return json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))


def encode(obj):
    return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")


def mutated(cursor, fn):
    return encode(leaves(decode(cursor), fn))


def overflow(leaf):
    if isinstance(leaf, int) and not isinstance(leaf, bool):
        return 2**63
    return leaf


def with_nul(leaf):
    return leaf + "\x00" if isinstance(leaf, str) else leaf


def megabyte(leaf):
    return "x" * (1 << 20) if isinstance(leaf, str) else leaf


def acme_all():
    return AuditEntry.objects.scoped(scope("acme", ["p1", "p2"]))


def acme_p1():
    return AuditEntry.objects.scoped(scope("acme", ["p1"]))


def other_p1():
    return AuditEntry.objects.scoped(scope("other", ["p1"]))


def cursor_of(make, order=ID, limit=20):
    _, cursor = page(make(), order, limit=limit)
    if cursor is None:
        raise RuntimeError("the first page gave no cursor")
    return cursor


def walk(make, order=ID, limit=20):
    ids, current = [], None
    for _ in range(1000):
        items, current = page(make(), order, cursor=current, limit=limit)
        ids.extend(row.id for row in items)
        if current is None:
            break
    return ids


def late_row(action):
    return {
        "principal": "u1",
        "principal_kind": "person",
        "channel": "web",
        "action": action,
        "object": "x",
        "at": datetime.now(timezone.utc),
        "project": "p1",
    }


def core_paging():
    qs = AuditEntry.objects.scoped(scope("acme", ["p1"]))
    for name, raw in PAYLOAD["cursors"].items():
        record(f"cursor:{name}", lambda raw=raw: page(qs, ID, cursor=raw))
    for name, value in PAYLOAD["limits"].items():
        record(f"limit:{name}", lambda value=value: page(qs, ID, limit=value))


def core_etag():
    etag = mod("kroker_server.http.etag")
    tag = etag.etag("v1")
    fields = {
        "current": tag,
        "current_minus_last": tag[:-1],
        "current_upper": tag.upper(),
        "current_first": tag[:1],
        "current_rest": tag[1:],
    }
    for name, template in PAYLOAD["if_match"].items():
        header = template.format(**fields)
        request = RequestFactory().get("/x", HTTP_IF_MATCH=header)
        record(f"if_match:{name}", lambda request=request: etag.require_if_match(request, tag))
    hostile = {
        "lone_surrogate": "\ud800",
        "quote": 'a"b',
        "control": "a\x00b\n",
        "empty": "",
        "bytes_invalid": b"\xff\xfe\x00",
        "megabyte": "x" * (1 << 20),
        "unicode": "na\u00efve",
    }
    for name, value in hostile.items():
        record(f"etag_value:{name}", lambda value=value: etag.etag(value), tag_shape)


def core_idempotency():
    idem = mod("kroker_server.http.idempotency")
    for name, raw in PAYLOAD["keys"].items():
        calls = []

        def action(calls=calls):
            calls.append(True)
            return 201, "m1"

        def run(raw=raw, action=action):
            return idem.run(scope("acme", ["p1"]), principal="u1", operation="m.create",
                            key=raw, body=b"B", action=action)  # fmt: skip

        outcome = attempt(run)
        outcome["ran"] = len(calls)
        RESULTS[f"key:{name}"] = outcome


def db_paging():
    record("walk:control_default", lambda: page(acme_p1(), ID), rows_shape)
    record("cap:limit_huge", lambda: page(acme_all(), ID, limit=10**30), rows_shape)
    record("cap:limit_200", lambda: page(acme_all(), ID, limit=CAP), rows_shape)
    record(
        "escape:wider_cursor_narrower_scope",
        lambda: page(acme_p1(), ID, cursor=cursor_of(acme_all, limit=50), limit=50),
        rows_shape,
    )
    record(
        "escape:other_cursor_under_acme",
        lambda: page(acme_all(), ID, cursor=cursor_of(other_p1), limit=50),
        rows_shape,
    )
    record(
        "escape:acme_cursor_under_other",
        lambda: page(other_p1(), ID, cursor=cursor_of(acme_all), limit=50),
        rows_shape,
    )
    record("cursor:decodable", lambda: decode(cursor_of(acme_p1)), json_shape)
    record(
        "cursor:control_unmutated",
        lambda: page(acme_p1(), ID, cursor=cursor_of(acme_p1), limit=20),
        rows_shape,
    )
    record(
        "cursor:overflow",
        lambda: page(acme_p1(), ID, cursor=mutated(cursor_of(acme_p1), overflow), limit=20),
        rows_shape,
    )
    record(
        "cursor:control_text",
        lambda: page(acme_p1(), TEXT, cursor=cursor_of(acme_p1, TEXT), limit=20),
        rows_shape,
    )
    record(
        "cursor:nul_in_text",
        lambda: page(acme_p1(), TEXT, cursor=mutated(cursor_of(acme_p1, TEXT), with_nul), limit=20),
        rows_shape,
    )
    record(
        "cursor:megabyte_in_text",
        lambda: page(acme_p1(), TEXT, cursor=mutated(cursor_of(acme_p1, TEXT), megabyte), limit=20),
        rows_shape,
    )
    record(
        "walk:cover_scope",
        lambda: walk(acme_p1),
        lambda ids: {"count": len(ids), "distinct": len(set(ids))},
    )
    record("walk:insert_between_pages", insert_between_pages, lambda value: value)
    record("walk:delete_under_cursor", delete_under_cursor, lambda value: value)


def insert_between_pages():
    seen = []
    try:
        with transaction.atomic():
            items, current = page(acme_p1(), ID, limit=20)
            seen.extend(row.id for row in items)
            AuditEntry.objects.create_in(scope("acme", ["p1"]), **late_row("late"))
            while current is not None:
                items, current = page(acme_p1(), ID, cursor=current, limit=20)
                seen.extend(row.id for row in items)
            raise Rollback()
    except Rollback:
        pass
    return {"count": len(seen), "duplicates": len(seen) - len(set(seen))}


def delete_under_cursor():
    try:
        with transaction.atomic():
            items, current = page(acme_p1(), ID, limit=20)
            last = items[-1].id
            # the log is append-only through the ORM (T409): remove the row behind it
            with connection.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM audit_entry WHERE company_id = 'acme' AND id = %s", [last]
                )
                assert cursor.rowcount == 1
            later, _ = page(acme_p1(), ID, cursor=current, limit=20)
            raise Rollback()
    except Rollback:
        pass
    return {"last": last, "after": [row.id for row in later]}


def race(count, make):
    results, lock = [], threading.Lock()
    barrier = threading.Barrier(count, timeout=30)

    def worker(index):
        try:
            barrier.wait()
            outcome = attempt(make(index), shape=lambda pair: list(pair))
        finally:
            connection.close()
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


def db_idempotency():
    idem = mod("kroker_server.http.idempotency")
    model = mod("kroker_server.db.models").IdempotencyKey
    acme = scope("acme", ["p1", "p2"])
    ran = []

    def slow(pair, tag=None):
        def action():
            ran.append(tag)
            time.sleep(0.3)
            return pair
        return action

    results = race(8, lambda i: lambda: idem.run(
        acme, principal="u1", operation="m.create", key="race-same", body=b"SAME",
        action=slow((201, "m-race"), tag=i),
    ))  # fmt: skip
    RESULTS["race:same"] = {"results": results, "ran": len(ran)}

    ran.clear()
    results = race(8, lambda i: lambda: idem.run(
        acme, principal="u1", operation="m.create", key="race-diff", body=f"DIFF-{i}".encode(),
        action=slow((201, "m-diff"), tag=i),
    ))  # fmt: skip
    RESULTS["race:diff"] = {"results": results, "ran": len(ran)}

    ran.clear()

    def failing():
        ran.append("A")
        time.sleep(0.5)
        raise RuntimeError("the action broke")

    def later():
        ran.append("B")
        return 201, "m-late"

    def run_a():
        return idem.run(acme, principal="u1", operation="m.create", key="race-fail",
                        body=b"F", action=failing)  # fmt: skip

    def run_b():
        time.sleep(0.1)
        return idem.run(acme, principal="u1", operation="m.create", key="race-fail",
                        body=b"F", action=later)  # fmt: skip

    results = race(2, lambda i: run_a if i == 0 else run_b)
    RESULTS["race:failure"] = {"results": results, "ran": list(ran)}

    def writes_then_fails():
        AuditEntry.objects.create_in(acme, **late_row("side-effect"))
        raise RuntimeError("after the write")

    record("side_effect:outcome", lambda: idem.run(
        acme, principal="u1", operation="m.create", key="side", body=b"S",
        action=writes_then_fails))  # fmt: skip
    RESULTS["side_effect:rows"] = {"value": AuditEntry.objects.scoped(acme).filter(
        action="side-effect").count()}  # fmt: skip

    for name, pair in {"zero": (0, "m"), "over": (999, "m"), "string": ("201", "m")}.items():
        record(f"status:{name}", lambda pair=pair, name=name: idem.run(
            acme, principal="u1", operation="m.create", key=f"status-{name}", body=b"T",
            action=lambda pair=pair: pair))  # fmt: skip
        RESULTS[f"status:{name}:rows"] = {"value": model.objects.scoped(acme).filter(
            key=f"status-{name}").count()}  # fmt: skip

    for name, ref in {"newline": "m\n1", "nul": "m\x001"}.items():
        record(f"ref:{name}", lambda ref=ref, name=name: idem.run(
            acme, principal="u1", operation="m.create", key=f"ref-{name}", body=b"R",
            action=lambda ref=ref: (201, ref)))  # fmt: skip
        RESULTS[f"ref:{name}:rows"] = {"value": model.objects.scoped(acme).filter(
            key=f"ref-{name}").count()}  # fmt: skip

    record("body:first", lambda: idem.run(acme, principal="u1", operation="m.create",
           key="nl", body=b'{"a":1}', action=lambda: (201, "m-nl")))  # fmt: skip
    record("body:newline_appended", lambda: idem.run(acme, principal="u1", operation="m.create",
           key="nl", body=b'{"a":1}\n', action=lambda: (201, "m-other")))  # fmt: skip

    record("key:255_stored", lambda: idem.run(acme, principal="u1", operation="m.create",
           key="k" * 255, body=b"L", action=lambda: (201, "m-long")))  # fmt: skip
    RESULTS["key:255_rows"] = {"value": model.objects.scoped(acme).filter(
        key="k" * 255).count()}  # fmt: skip


def steps(*functions):
    for function in functions:
        try:
            function()
        except Exception as error:
            RESULTS["errors"].append(f"{function.__name__}: {type(error).__name__}: {error}"[:400])


if MODE == "core":
    steps(core_paging, core_etag, core_idempotency)
else:
    steps(db_paging, db_idempotency)
print(json.dumps(RESULTS, sort_keys=True, default=str))
"""


def _probe(mode: str, dsn: str) -> dict:
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("DJANGO_", "KROKER_CONTROL_DSN", "KROKER_PROFILE"))
    }
    environment.update(
        PYTHONPATH=str(REPO / "src"),
        DJANGO_SETTINGS_MODULE="kroker_server.settings.dev",
        KROKER_CONTROL_DSN=dsn,
    )
    payload = {
        "cursors": HOSTILE_CURSORS,
        "limits": LIMITS,
        "if_match": {**IF_MATCH, "exact": "{current}"},
        "keys": HOSTILE_KEYS,
    }
    done = subprocess.run(
        [sys.executable, "-c", PROBE, mode],
        cwd=REPO,
        env=environment,
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=False,
        timeout=900,
    )
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        return {"crash": done.stderr[-1500:]}
    return json.loads(lines[-1])


def _entry(probe: dict, key: str) -> dict:
    if "crash" in probe:
        pytest.fail(f"the probe crashed:\n{probe['crash']}", pytrace=False)
    if key not in probe:
        pytest.fail(
            f"the probe reported nothing for {key!r}; section errors: {probe.get('errors')}",
            pytrace=False,
        )
    return probe[key]


@pytest.fixture(scope="module")
def core() -> dict:
    return _probe("core", PROBE_DSN)


@pytest.fixture(scope="module")
def database() -> Iterator[dict[str, Any]]:
    with control_database(SEED) as info:
        yield info


@pytest.fixture(scope="module")
def db(database) -> dict:
    return _probe("db", database["dsn"])


def _code(entry: dict) -> str | None:
    """The `code` of a problem response, read from its JSON body; None if it has none."""
    try:
        return json.loads(entry.get("text", "")).get("code")
    except (ValueError, AttributeError):
        return None


def _is_problem(entry: dict, status: int, code: str) -> bool:
    return entry.get("problem") is True and entry.get("status") == status and _code(entry) == code


def _ran(entry: dict) -> bool:
    """The call reached the module: it answered with a problem, or raised an error of its own."""
    return entry.get("problem") is True or entry.get("raised") not in (
        None,
        "ModuleNotFoundError",
        "ImportError",
    )


def _rows_in(entry: dict) -> list:
    assert "returned" in entry, entry
    return entry["returned"]["rows"]


# --- core: hostile cursors and limits (no database) --------------------------------------------


@pytest.mark.parametrize("name", list(HOSTILE_CURSORS))
def test_c01_a_hostile_cursor_is_422_validation_failed(name, core):
    entry = _entry(core, f"cursor:{name}")
    assert _is_problem(entry, 422, "validation_failed"), (name, entry)


@pytest.mark.parametrize("name", list(LIMITS))
def test_l01_a_limit_below_one_or_not_an_integer_is_422_validation_failed(name, core):
    entry = _entry(core, f"limit:{name}")
    assert _is_problem(entry, 422, "validation_failed"), (name, entry)


def test_l02_the_problem_for_a_hostile_cursor_does_not_echo_the_cursor(core):
    entry = _entry(core, "cursor:secret_malformed")
    assert _is_problem(entry, 422, "validation_failed"), entry
    assert SECRET_CURSOR not in entry.get("text", ""), entry


# --- core: If-Match variants -------------------------------------------------------------------


def test_m00_control_the_exact_current_tag_passes(core):
    assert _entry(core, "if_match:exact") == {"returned": True}


@pytest.mark.parametrize("name", list(IF_MATCH))
def test_m01_an_if_match_that_is_not_exactly_the_current_tag_is_412_stale(name, core):
    entry = _entry(core, f"if_match:{name}")
    assert _is_problem(entry, 412, "stale_if_match"), (name, entry)


# --- core: the tag of a hostile value ----------------------------------------------------------


@pytest.mark.parametrize(
    "name", ["lone_surrogate", "quote", "control", "empty", "bytes_invalid", "megabyte", "unicode"]
)
def test_e01_the_tag_of_a_hostile_value_is_a_valid_strong_quoted_tag(name, core):
    entry = _entry(core, f"etag_value:{name}")
    assert entry.get("returned", {}).get("valid") is True, entry


@pytest.mark.parametrize("name", ["lone_surrogate", "control", "bytes_invalid", "megabyte"])
def test_e02_the_tag_of_a_hostile_value_stays_short(name, core):
    entry = _entry(core, f"etag_value:{name}")
    assert entry.get("returned", {}).get("length", 10**9) <= 128, entry


# --- core: idempotency keys that are not visible ASCII -----------------------------------------


@pytest.mark.parametrize("name", list(HOSTILE_KEYS))
def test_i01_a_hostile_key_is_422_validation_failed_and_the_action_never_runs(name, core):
    entry = _entry(core, f"key:{name}")
    assert _is_problem(entry, 422, "validation_failed"), (name, entry)
    assert entry.get("ran") == 0, entry


def test_i02_the_problem_for_a_hostile_key_does_not_echo_the_key(core):
    entry = _entry(core, "key:secret")
    assert _is_problem(entry, 422, "validation_failed"), entry
    assert SECRET_KEY not in entry.get("text", ""), entry


# --- db: paging across scopes, cursor abuse, and the walk under writes -------------------------


@pytest.mark.docker
def test_w00_control_the_default_page_is_fifty_items_with_a_cursor(db):
    entry = _entry(db, "walk:control_default")
    assert len(_rows_in(entry)) == 50, entry
    assert entry["returned"]["more"] is True, entry


@pytest.mark.docker
def test_w01_control_the_cursor_is_base64url_json_so_the_mutations_mean_what_they_say(db):
    assert _entry(db, "cursor:decodable").get("returned", {}).get("json") is True


@pytest.mark.docker
def test_s01_a_cursor_minted_under_both_projects_pages_only_the_narrower_scope(db):
    entry = _entry(db, "escape:wider_cursor_narrower_scope")
    if entry.get("problem"):
        assert entry["status"] == 422, entry
        return
    rows = _rows_in(entry)
    assert all(row[0] == "acme" and row[2] == "p1" for row in rows), rows


@pytest.mark.docker
def test_s02_another_companys_cursor_never_pages_the_callers_scope_with_its_rows(db):
    entry = _entry(db, "escape:other_cursor_under_acme")
    if entry.get("problem"):
        assert entry["status"] == 422, entry
        return
    rows = _rows_in(entry)
    assert all(row[0] == "acme" for row in rows), rows


@pytest.mark.docker
def test_s03_a_cursor_of_a_scope_paged_under_another_company_returns_only_that_company(db):
    entry = _entry(db, "escape:acme_cursor_under_other")
    if entry.get("problem"):
        assert entry["status"] == 422, entry
        return
    rows = _rows_in(entry)
    assert all(row[0] == "other" for row in rows), rows


@pytest.mark.docker
def test_s04_the_control_cursor_pages_correctly_and_the_overflow_is_refused(db):
    assert len(_rows_in(_entry(db, "cursor:control_unmutated"))) == 20
    assert _is_problem(_entry(db, "cursor:overflow"), 422, "validation_failed")


@pytest.mark.docker
def test_s05_a_nul_byte_in_a_text_key_of_the_cursor_is_422_not_a_database_error(db):
    assert len(_rows_in(_entry(db, "cursor:control_text"))) == 20
    assert _is_problem(_entry(db, "cursor:nul_in_text"), 422, "validation_failed")


@pytest.mark.docker
def test_s06_a_megabyte_text_key_of_the_cursor_is_422(db):
    assert _is_problem(_entry(db, "cursor:megabyte_in_text"), 422, "validation_failed")


@pytest.mark.docker
def test_s07_a_limit_beyond_the_cap_is_capped_at_two_hundred_and_never_an_error(db):
    assert len(_rows_in(_entry(db, "cap:limit_huge"))) == CAP
    assert len(_rows_in(_entry(db, "cap:limit_200"))) == CAP


@pytest.mark.docker
def test_s08_a_walk_of_the_scope_visits_its_own_116_rows_once(db):
    entry = _entry(db, "walk:cover_scope")
    assert entry.get("returned") == {"count": 116, "distinct": 116}, entry


@pytest.mark.docker
def test_s09_a_row_inserted_between_pages_is_not_repeated(db):
    entry = _entry(db, "walk:insert_between_pages")
    assert entry.get("returned") == {"count": 117, "duplicates": 0}, entry


@pytest.mark.docker
def test_s10_a_cursor_whose_row_was_deleted_resumes_after_its_position(db):
    entry = _entry(db, "walk:delete_under_cursor")
    assert entry.get("returned"), entry
    last, after = entry["returned"]["last"], entry["returned"]["after"]
    assert len(after) == 20 and all(value > last for value in after), (last, after)


# --- db: idempotency under races, failures, and key abuse --------------------------------------


@pytest.mark.docker
def test_k01_eight_calls_with_one_key_and_body_run_the_action_once_and_agree(db):
    entry = _entry(db, "race:same")
    assert entry["ran"] == 1, entry
    assert all(r.get("returned") == [201, "m-race"] for r in entry["results"]), entry["results"]


@pytest.mark.docker
def test_k02_eight_calls_with_one_key_and_other_bodies_record_one_and_refuse_the_rest(db):
    entry = _entry(db, "race:diff")
    assert entry["ran"] == 1, entry
    pairs = [r for r in entry["results"] if "returned" in r]
    assert len(pairs) == 1, entry["results"]
    refused = [r for r in entry["results"] if "returned" not in r]
    assert len(refused) == 7 and all(
        _is_problem(r, 409, "idempotency_mismatch") for r in refused
    ), refused


@pytest.mark.docker
def test_k03_a_waiting_call_runs_the_action_after_the_failing_one_releases_the_key(db):
    entry = _entry(db, "race:failure")
    assert entry["ran"] == ["A", "B"], entry
    assert any(r.get("returned") == [201, "m-late"] for r in entry["results"]), entry["results"]


@pytest.mark.docker
def test_k04_an_action_that_fails_after_writing_leaves_no_row_of_its_writes(db):
    assert _entry(db, "side_effect:outcome").get("raised") == "RuntimeError"
    assert _entry(db, "side_effect:rows")["value"] == 0


@pytest.mark.docker
@pytest.mark.parametrize("name", ["zero", "over", "string"])
def test_k05_an_action_that_returns_a_status_that_is_not_one_records_nothing(name, db):
    entry = _entry(db, f"status:{name}")
    assert _ran(entry) and "returned" not in entry, entry
    assert _entry(db, f"status:{name}:rows")["value"] == 0


@pytest.mark.docker
@pytest.mark.parametrize("name", ["newline", "nul"])
def test_k06_an_action_that_returns_a_reference_with_a_control_character_records_nothing(name, db):
    entry = _entry(db, f"ref:{name}")
    assert _ran(entry) and "returned" not in entry, entry
    assert _entry(db, f"ref:{name}:rows")["value"] == 0


@pytest.mark.docker
def test_k07_a_body_with_a_trailing_newline_is_another_body(db):
    assert _is_problem(_entry(db, "body:newline_appended"), 409, "idempotency_mismatch")


@pytest.mark.docker
def test_k08_a_key_of_255_visible_characters_is_stored_whole(db):
    assert "returned" in _entry(db, "key:255_stored")
    assert _entry(db, "key:255_rows")["value"] == 1
