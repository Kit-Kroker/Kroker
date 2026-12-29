"""027 T406: the child-interpreter probes behind test_http_behaviour.py.

Each function sets Django up from the environment, runs its checks, and prints one JSON object as
its last line (control_probes' contract; models_kit.child(..., module="http_probes") runs them).
Every check imports what it needs inside itself, so a missing module fails the rows that need it,
with its reason, and no others.

The handler checks go through http_routes' dmr controllers, served by Django's test client under
the settings module's own DMR_SETTINGS. The validation, tag and key-format checks open no
connection. The paging and idempotency checks run against the database in KROKER_CONTROL_DSN,
through the managers.
"""

from __future__ import annotations

import base64
import importlib
import json
import threading
import time
from typing import Any

from control_probes import _emit, _model, _record, _setup

SECRET_QUERY = "SECRET-QUERY-7731"
SECRET_BODY = "SECRET-BODY-4419"
PAYLOAD = "SECRET-PAYLOAD-0042"
INVALID_KEYS = {
    "empty": "",
    "over_255": "k" * 256,
    "space": "has space",
    "tab": "tab\tkey",
    "newline": "line\nkey",
    "non_ascii": "caf\u00e9",
    "delete": "k\x7f",
}


def _module(name: str):
    return importlib.import_module(name)


def _scope(company: str = "acme"):
    return _module("kroker_server.db.scoping").Scope(company, frozenset({"p1", "p2"}))


def _view(response) -> dict[str, Any]:
    text = response.content.decode("utf-8", errors="replace")
    try:
        body: Any = json.loads(text)
    except ValueError:
        body = None
    return {
        "status": response.status_code,
        "content_type": response.get("Content-Type", ""),
        "body": body,
        "text": text,
    }


def _view_of(run) -> dict[str, Any]:
    """The response a call returns, as status, content type, body and text; or what it raised."""
    try:
        return _view(run())
    except Exception as error:
        return {"raised": type(error).__name__, "message": str(error)[:300]}


def _as_problem(error: BaseException) -> dict[str, Any]:
    """An ApiProblem as its status and code, read from its problem response; else the type."""
    if type(error).__name__ == "ApiProblem":
        response = _module("kroker_server.http.problems").problem_response(error)
        return {"status": response.status_code, "code": json.loads(response.content)["code"]}
    return {"raised": type(error).__name__, "message": str(error)[:300]}


def _attempt(run, shape=None) -> dict[str, Any]:
    """The call's problem as its status and code; or {"returned": <shape of its value>}."""
    try:
        value = run()
    except Exception as error:
        return _as_problem(error)
    return {"returned": shape(value) if shape else True}


# --- problems -----------------------------------------------------------------------------------


def _response_for(*args: Any, **kwargs: Any):
    problems = _module("kroker_server.http.problems")
    return problems.problem_response(problems.ApiProblem(*args, **kwargs))


def _dto(run) -> dict[str, Any]:
    """The body of a problem response, validated against the core Problem DTO."""
    view = _view_of(run)
    if "raised" in view:
        return view
    problem = _module("kroker_api.control_plane.core").Problem
    try:
        problem.model_validate(view["body"])
    except Exception as error:
        return {"error": f"{type(error).__name__}: {str(error)[:300]}"}
    return {"valid": True}


def problems() -> None:
    _setup()
    _record(
        "problem:unregistered_code",
        lambda: _attempt(lambda: _module("kroker_server.http.problems").ApiProblem(
            422, "not_a_code", "x"
        )),
    )  # fmt: skip
    _record(
        "problem:registered_code",
        lambda: _attempt(lambda: _module("kroker_server.http.problems").ApiProblem(
            422, "validation_failed", "x"
        )),
    )  # fmt: skip
    _record(
        "problem:response",
        lambda: _view_of(lambda: _response_for(
            422, "validation_failed", "limit is not a number", instance="/api/v1/x"
        )),
    )  # fmt: skip
    _record(
        "problem:response_412",
        lambda: _view_of(lambda: _response_for(412, "stale_if_match", "the tag moved")),
    )
    _record(
        "problem:explicit_title",
        lambda: _view_of(lambda: _response_for(
            422, "validation_failed", "x", title="Bad input"
        )),
    )  # fmt: skip
    _record(
        "problem:no_instance",
        lambda: _view_of(lambda: _response_for(409, "idempotency_mismatch", "y")),
    )
    _record(
        "problem:dto:422",
        lambda: _dto(lambda: _response_for(422, "validation_failed", "limit is not a number")),
    )
    _record("problem:dto:412", lambda: _dto(lambda: _response_for(412, "stale_if_match", "moved")))
    _record(
        "problem:dto:409",
        lambda: _dto(lambda: _response_for(409, "idempotency_mismatch", "other body")),
    )
    _emit()


# --- the handler, through dmr's own dispatch ----------------------------------------------------


def _direct_unknown() -> dict[str, Any]:
    """An exception the handler does not own: the handler must re-raise that same exception."""
    handle_error = _module("kroker_server.http.problems").handle_error
    try:
        raise RuntimeError("the endpoint broke")
    except RuntimeError as error:
        try:
            handle_error(None, None, error)
        except RuntimeError as raised:
            return {"raised": "RuntimeError", "same_object": raised is error}
    return {"returned": True}


def handler() -> None:
    _setup()
    from django.conf import settings as config
    from django.test import Client
    from django.test.utils import override_settings
    from dmr.settings import Settings

    _record(
        "handler:setting",
        lambda: str(config.DMR_SETTINGS.get(Settings.global_error_handler)),
    )
    hosts = ["testserver", *config.ALLOWED_HOSTS]
    with override_settings(ROOT_URLCONF="http_routes", ALLOWED_HOSTS=hosts):
        client = Client(raise_request_exception=False)
        _record("handler:ok", lambda: _view_of(lambda: client.get("/http/ok")))
        _record(
            "handler:query_ok",
            lambda: _view_of(lambda: client.get("/http/query", {"limit": "12"})),
        )
        _record(
            "handler:query_invalid",
            lambda: _view_of(lambda: client.get("/http/query", {"limit": SECRET_QUERY})),
        )
        _record(
            "handler:body_invalid",
            lambda: _view_of(lambda: client.post(
                "/http/body", json.dumps({"count": SECRET_BODY}), content_type="application/json"
            )),
        )  # fmt: skip
        _record(
            "handler:unauthenticated",
            lambda: _view_of(lambda: client.get("/http/unauthenticated")),
        )
        _record("handler:problem", lambda: _view_of(lambda: client.get("/http/problem")))
        _record("handler:crash", lambda: _view_of(lambda: client.get("/http/crash")))
    _record("handler:direct_unknown", _direct_unknown)
    _emit()


# --- paging: the checks that need no rows -------------------------------------------------------


def _queryset():
    """An unevaluated company queryset of the idempotency keys; building it opens no connection."""
    return _module("kroker_server.db.models").IdempotencyKey.objects.scoped(_scope())


def _page(queryset, order: list[str], **kwargs: Any):
    return _module("kroker_server.http.paging").page(queryset, order, **kwargs)


def paging_validation() -> None:
    _setup()
    garbage = base64.urlsafe_b64encode(b"\x00\x01not json").decode().rstrip("=")
    cases = {
        "limit_zero": {"cursor": None, "limit": 0},
        "limit_negative": {"cursor": None, "limit": -1},
        "cursor_malformed": {"cursor": "%%% not a cursor %%%", "limit": None},
        "cursor_garbage": {"cursor": garbage, "limit": None},
    }
    for name, kwargs in cases.items():
        _record(
            f"paging:{name}",
            lambda kwargs=kwargs: _attempt(lambda: _page(_queryset(), ["key"], **kwargs)),
        )
    _emit()


# --- ETag and If-Match --------------------------------------------------------------------------


def _etag():
    return _module("kroker_server.http.etag")


def _request(if_match: str | None):
    from django.test import RequestFactory

    headers = {} if if_match is None else {"HTTP_IF_MATCH": if_match}
    return RequestFactory().get("/api/v1/x", **headers)


def etag_checks() -> None:
    _setup()
    _record("etag:tag", lambda: _etag().etag("v1"))
    _record("etag:deterministic", lambda: _etag().etag("v1") == _etag().etag("v1"))
    _record("etag:bytes_match_text", lambda: _etag().etag(b"v1") == _etag().etag("v1"))
    _record("etag:differs", lambda: _etag().etag("v1") != _etag().etag("v2"))
    _record(
        "etag:if_match_current",
        lambda: _attempt(lambda: _etag().require_if_match(
            _request(_etag().etag("v1")), _etag().etag("v1")
        )),
    )  # fmt: skip
    _record(
        "etag:if_match_stale",
        lambda: _attempt(lambda: _etag().require_if_match(
            _request(_etag().etag("v0")), _etag().etag("v1")
        )),
    )  # fmt: skip
    _record(
        "etag:if_match_missing",
        lambda: _attempt(lambda: _etag().require_if_match(_request(None), _etag().etag("v1"))),
    )
    _record(
        "etag:if_match_weak",
        lambda: _attempt(lambda: _etag().require_if_match(
            _request("W/" + _etag().etag("v1")), _etag().etag("v1")
        )),
    )  # fmt: skip
    _record(
        "etag:if_match_unquoted",
        lambda: _attempt(lambda: _etag().require_if_match(
            _request(_etag().etag("v1").strip('"')), _etag().etag("v1")
        )),
    )  # fmt: skip
    _emit()


# --- Idempotency-Key: the checks that need no rows ----------------------------------------------


def _idempotency():
    return _module("kroker_server.http.idempotency")


def _refused(key: str) -> dict[str, Any]:
    """Run with that key: the problem it refuses with, and how many times the action ran."""
    calls: list[bool] = []

    def action() -> tuple[int, str]:
        calls.append(True)
        return 201, "m1"

    outcome = _attempt(lambda: _idempotency().run(
        _scope(), principal="u1", operation="m.create", key=key, body=b"B", action=action
    ))  # fmt: skip
    outcome["action_calls"] = len(calls)
    return outcome


def idempotency_keys() -> None:
    _setup()
    for name, key in INVALID_KEYS.items():
        _record(f"idem:invalid:{name}", lambda key=key: _refused(key))
    _emit()


# --- paging against the control store -----------------------------------------------------------


def _keys():
    """The idempotency keys of the rows the paging seed writes: company acme, operation op1."""
    return _module("kroker_server.db.models").IdempotencyKey.objects.scoped(_scope()).filter(
        operation="op1"
    )  # fmt: skip


def _summary(result) -> dict[str, Any]:
    items, cursor = result
    return {"count": len(items), "first": items[0].key if items else None, "cursor": cursor}


def _walk(order: list[str]) -> dict[str, Any]:
    keys: list[str] = []
    cursor = None
    pages = 0
    while pages < 50:  # a walk that never ends is a failure, not a hang
        items, cursor = _page(_keys(), order, cursor=cursor, limit=None)
        pages += 1
        keys.extend(row.key for row in items)
        if cursor is None:
            break
    return {"keys": keys, "pages": pages, "last_cursor": cursor}


def _foreign_order() -> dict[str, Any]:
    _, cursor = _page(_keys(), ["key"], cursor=None, limit=None)
    return _attempt(lambda: _page(_keys(), ["-key"], cursor=cursor, limit=None))


def _wrong_typed() -> dict[str, Any]:
    """A cursor of audit_entry's integer id, offered to person's text id: the same order name."""
    audit = _model("audit_entry").objects.scoped(_scope())
    person = _model("person").objects.scoped(_scope())
    _, cursor = _page(audit, ["id"], cursor=None, limit=1)
    outcome = _attempt(lambda: _page(person, ["id"], cursor=cursor, limit=None))
    return {"cursor_issued": cursor is not None, **outcome}


def paging_db() -> None:
    _setup()
    _record(
        "paging:default_page", lambda: _summary(_page(_keys(), ["key"], cursor=None, limit=None))
    )
    _record("paging:walk", lambda: _walk(["key"]))
    _record("paging:limit_500", lambda: _summary(_page(_keys(), ["key"], cursor=None, limit=500)))
    _record("paging:limit_200", lambda: _summary(_page(_keys(), ["key"], cursor=None, limit=200)))
    _record(
        "paging:descending", lambda: _summary(_page(_keys(), ["-key"], cursor=None, limit=None))
    )
    _record("paging:foreign_order", _foreign_order)
    _record("paging:wrong_typed", _wrong_typed)
    _emit()


# --- Idempotency-Key against the control store --------------------------------------------------


def _step(
    scope,
    *,
    ran: list[bool] | None = None,
    principal: str = "u1",
    operation: str = "m.create",
    key: str = "k1",
    body: bytes = PAYLOAD.encode(),
    status: int = 201,
    ref: str = "m1",
    delay: float = 0.0,
    fail: bool = False,
) -> dict[str, Any]:
    """One call of run(): the pair it returns (or the problem), and how often its action ran."""
    calls: list[bool] = [] if ran is None else ran
    before = len(calls)

    def action() -> tuple[int, str]:
        calls.append(True)
        if delay:
            time.sleep(delay)
        if fail:
            raise RuntimeError("the action broke")
        return status, ref

    outcome = _attempt(
        lambda: _idempotency().run(
            scope, principal=principal, operation=operation, key=key, body=body, action=action
        ),
        shape=lambda pair: [pair[0], pair[1]],
    )
    outcome["ran"] = len(calls) - before
    return outcome


def _stored() -> dict[str, Any]:
    """The row the first call recorded (principal u1, operation m.create, key k1), and whether the
    payload text is in any stored row."""
    model = _module("kroker_server.db.models").IdempotencyKey
    acme, other = _scope("acme"), _scope("other")
    rows = [*model.objects.scoped(acme).values(), *model.objects.scoped(other).values()]
    first = model.objects.scoped(acme).filter(
        key="k1", principal="u1", operation="m.create"
    ).values(
        "principal", "operation", "body_hash", "response_ref"
    )  # fmt: skip
    return {"first": list(first), "payload_stored": any(PAYLOAD in str(row) for row in rows)}


def _concurrent(acme) -> dict[str, Any]:
    """Two calls with one key at once: the action must run once, and both must answer alike."""
    from django.db import connection

    shared: list[bool] = []
    results: list[dict[str, Any]] = []
    lock = threading.Lock()

    def worker() -> None:
        try:
            outcome = _step(acme, ran=shared, key="kc", body=b"C", status=201, ref="m10", delay=0.5)
        finally:
            connection.close()
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return {"results": results, "ran": len(shared)}


def idempotency_db() -> None:
    _setup()
    acme, other = _scope("acme"), _scope("other")
    ran: list[bool] = []
    _record("idem:first", lambda: _step(acme, ran=ran, key="k1", status=201, ref="m1"))
    _record("idem:replay", lambda: _step(acme, ran=ran, key="k1", status=202, ref="m9"))
    _record("idem:mismatch", lambda: _step(acme, ran=ran, key="k1", body=b"OTHER", status=201))
    _record(
        "idem:other_operation",
        lambda: _step(acme, ran=ran, operation="m.delete", key="k1", status=202, ref="m2"),
    )
    _record(
        "idem:other_principal",
        lambda: _step(acme, ran=ran, principal="u2", key="k1", status=203, ref="m3"),
    )
    _record("idem:other_company", lambda: _step(other, ran=ran, key="k1", status=204, ref="m4"))
    failure = _step(acme, ran=ran, key="kf", fail=True)
    _record("idem:action_raises", lambda: failure)
    _record(
        "idem:no_row_after_failure",
        lambda: {
            "rows": _module("kroker_server.db.models")
            .IdempotencyKey.objects.scoped(acme)
            .filter(key="kf")
            .count(),
            "raised": failure.get("raised"),
            "ran": failure.get("ran"),
        },
    )
    _record("idem:key_free_after_failure", lambda: _step(acme, ran=ran, key="kf", ref="m5"))
    _record("idem:boundary_key", lambda: _step(acme, ran=ran, key="k" * 255, ref="m6"))
    _record("idem:visible_key", lambda: _step(acme, ran=ran, key="~!#", ref="m7"))
    _record("idem:stored", _stored)
    _record("idem:concurrent", lambda: _concurrent(acme))
    _emit()
