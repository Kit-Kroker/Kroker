"""027 T421 chaos: the gateway's secret write, run in a child interpreter on the gateway's settings.

`run` (after `_setup` has set Django up on kroker_gateway.settings) sends each request through the
gateway's own URLconf. It records every answer, the log records of the run (with tracebacks), and
the names of the writes that answered 200. The ingest stub lives in the parent; its audit answer is
switched with `GET <stub>/ctl/audit?status=N` (the stub answers the audit post with N until it is
switched back). `_emit` prints the record as the last line of stdout; the parent reads only that.

The values below are the sentinels the rows look for: no response, log record, audit body or
stderr may hold any of them, nor the install key.
"""

from __future__ import annotations

import json
import logging
import os
import urllib.request
from typing import Any
from urllib.parse import unquote

# values written, each with a sentinel the rows search for
VALUE_LONG = "sk-live-TOPSECRET-7f3a9c2e41bd"  # 30 characters: masked "••••41bd"
VALUE_12 = "abcdefgh1234"  # 12 characters: masked "••••1234"
VALUE_11 = "abcdefgh123"  # 11 characters: masked "••••"
VALUE_3 = "xyz"  # masked "••••"
VALUE_MULTIBYTE = "ключ-секрет-9876"  # 16 characters, 26 bytes: masked "••••9876"
VALUE_ROTATE_1 = "rotate-first-TOPSECRET-1111"
VALUE_ROTATE_2 = "rotate-second-TOPSECRET-2222"
VALUE_AUDIT_KEPT = "audit-kept-TOPSECRET-3333"
VALUE_AUDIT_LOST = "audit-lost-TOPSECRET-4444"
VALUE_SPOOF = "spoof-TOPSECRET-5555"
VALUE_PLAIN = "plain-project-TOPSECRET-7777"
VALUE_BAD_JSON = "{TOPSECRET-8888"
VALUE_BIG = ("big-sentinel-TOPSECRET-" * 3000)[:65536]  # exactly the limit in bytes
VALUE_OVER = VALUE_BIG + "x"  # one byte over the limit
VALUE_SURROGATE = "lone-TOPSECRET-6666\ud800"  # not encodable as UTF-8
VALUES = (
    VALUE_LONG,
    VALUE_12,
    VALUE_11,
    VALUE_3,
    VALUE_MULTIBYTE,
    VALUE_ROTATE_1,
    VALUE_ROTATE_2,
    VALUE_AUDIT_KEPT,
    VALUE_AUDIT_LOST,
    VALUE_SPOOF,
    VALUE_PLAIN,
    VALUE_BAD_JSON,
    VALUE_BIG,
    VALUE_SURROGATE,
)
SENTINELS = ("TOPSECRET", "big-sentinel", "abcdefgh", "ключ", "секрет")

# names a caller may send, percent-encoded in the path segment (the contract's form)
COMPANY = "company%2Fanthropic-key"
PROJECT = "project%2Fprj_billing_01%2Fbilling-key"
PROJECT_OTHER_SHAPE = "project%2Fops-team%2Fdeploy-key"
PLAIN_PROJECT = "project%2Fprj_plain_01%2Fplain-key"
HOSTILE = [
    "company%2F",
    "company%2F..%2F..%2Fetc%2Fpasswd",
    "company%2Fa%00b",
    "company%2FUpper",
    "company%2F-lead",
    "company%2F_under",
    "project%2Fprj_billing_01",
    "project%2Fprj_billing_01%2Fk%2Fx",
    "project%2F%2Fkey",
    "company%2Fx%27%3B%20DROP%20TABLE%20secrets.secret%3B--",
    "company%2F%C3%BCml",
    "company%2Fx%0Aset",
    "%2E%2E%2Fcompany%2Fx",
    "company%2F%252e%252e",
    "secrets%2Fcompany%2Fx",
    "company%2Fx%20y",
    "project%2Fprj%5Cbilling%2Fk",
    "",
]

TOKENS: dict[str, str] = {}
RESULTS: dict[str, dict[str, Any]] = {}
SUCCESS: list[str] = []  # the decoded names of the writes that answered 200
LOG: list[str] = []


class _Keep(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        LOG.append(self.format(record))


def _setup() -> None:
    import django

    django.setup()
    TOKENS.update(json.loads(os.environ.get("T421_TOKENS", "{}")))
    handler = _Keep()
    handler.setFormatter(logging.Formatter("%(name)s %(levelname)s %(message)s"))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)


def _request(method: str, path: str, token: str | None, body: Any = None) -> dict[str, Any]:
    from django.test import Client

    extra: dict[str, str] = {}
    if token is not None:
        extra["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    client = Client(raise_request_exception=False, HTTP_HOST="localhost")
    data = body if isinstance(body, str) else json.dumps(body)
    try:
        response = client.generic(
            method, path, data=data.encode("utf-8", "surrogatepass"),
            content_type="application/json", **extra,
        )  # fmt: skip
    except Exception as error:  # recorded for this request alone
        return {"raised": type(error).__name__, "status": None, "text": str(error), "type": ""}
    return {
        "status": response.status_code,
        "type": response.get("Content-Type", ""),
        "text": response.content.decode("utf-8", "replace"),
    }


def _put(name: str, path_name: str, token: str | None, body: Any = None) -> dict[str, Any]:
    """PUT the secret `path_name` (percent-encoded) with `body`; recorded under `name`."""
    view = _request("PUT", f"/data/v1/secrets/{path_name}", token, body)
    RESULTS[name] = view
    if view.get("status") == 200:
        SUCCESS.append(unquote(path_name))
    return view


def _ctl(status: int) -> None:
    """Make the stub answer the audit post with `status` (201 restores it)."""
    origin = os.environ["KROKER_INGEST_URL"].removesuffix("/ingest/v1")
    with urllib.request.urlopen(f"{origin}/ctl/audit?status={status}", timeout=5) as answer:
        answer.read()


def _write(name: str, value: str, path_name: str = COMPANY, who: str = "owen") -> None:
    _put(name, path_name, TOKENS[who], {"value": value})


def run() -> None:
    owen, ann, bob = TOKENS["owen"], TOKENS["ann"], TOKENS["bob"]
    # who may write: the company owner, and no one else
    _put("anon_put", "company%2Fanon-key", None, {"value": VALUE_LONG})
    _put("agent_put", "company%2Fagent-key", TOKENS["agent"], {"value": VALUE_LONG})
    _put("ann_put_company", "company%2Fann-key", ann, {"value": VALUE_LONG})
    _put("ann_put_project", "project%2Fprj_billing_01%2Fann-key", ann, {"value": VALUE_LONG})
    _put("bob_put_project", "project%2Fprj_billing_01%2Fbob-key", bob, {"value": VALUE_LONG})
    _put("cara_put_company", "company%2Fcara-key", TOKENS["cara"], {"value": VALUE_LONG})
    _put("plainer_put_company", "company%2Fplain-key", TOKENS["plainer"], {"value": VALUE_LONG})
    # the owner's writes
    _write("owen_put_company", VALUE_LONG, COMPANY)
    _write("owen_put_project", VALUE_LONG, PROJECT)
    _write("owen_put_project_other_shape", VALUE_LONG, PROJECT_OTHER_SHAPE)
    _write("owen_put_plain_project", VALUE_PLAIN, PLAIN_PROJECT)
    # masks
    _write("mask_12", VALUE_12, "company%2Fmask-12")
    _write("mask_11", VALUE_11, "company%2Fmask-11")
    _write("mask_3", VALUE_3, "company%2Fmask-3")
    _write("mask_multibyte", VALUE_MULTIBYTE, "company%2Fmask-multibyte")
    _put("mask_big", "company%2Fmask-big", TOKENS["owen"], {"value": VALUE_BIG})
    _put("over_big", "company%2Fover-big", TOKENS["owen"], {"value": VALUE_OVER})
    # the body's bad values: refused, and never echoed
    _put("empty_value", "company%2Fempty", owen, {"value": ""})
    _put("missing_value", "company%2Fmissing", owen, {})
    _put("number_value", "company%2Fnumber", owen, {"value": 12345678901234})
    _put("null_value", "company%2Fnull", owen, {"value": None})
    _put("list_value", "company%2Flist", owen, {"value": [VALUE_LONG]})
    _put("surrogate_value", "company%2Fsurrogate", owen, {"value": VALUE_SURROGATE})
    _put("not_json", "company%2Fnot-json", owen, VALUE_BAD_JSON)
    # a body that names another principal: the schema refuses it, or the write is the owner's
    _put("spoof", "company%2Fspoof-set", owen, {"value": VALUE_SPOOF, "set_by": "usr_ann_01"})
    # hostile names
    for index, path_name in enumerate(HOSTILE):
        _put(f"hostile_{index}", path_name, owen, {"value": VALUE_LONG})
    # rotation, and a write whose audit fails
    _write("rotate_1", VALUE_ROTATE_1, "company%2Frotate")
    _write("rotate_2", VALUE_ROTATE_2, "company%2Frotate")
    _write("audit_kept", VALUE_AUDIT_KEPT, "company%2Faudit-kept")
    _ctl(500)
    try:
        _write("audit_lost", VALUE_AUDIT_LOST, "company%2Faudit-kept")
        _write("audit_down_new", VALUE_AUDIT_LOST, "company%2Faudit-down")
    finally:
        _ctl(201)


def _emit() -> None:
    print(json.dumps({"results": RESULTS, "success": SUCCESS, "log": LOG}))
