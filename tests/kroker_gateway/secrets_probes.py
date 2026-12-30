"""027 T421: the child-interpreter probes behind test_secrets.py.

Each probe is one scenario of one fixture world. The parent sends the world's cases on stdin (the
planted values are too long for the environment) and reads one JSON line back. Every request goes
through Django's test client against kroker_gateway's own URLconf. A write also records the secrets
zone as the secrets login reads it, just before and just after the request, by hash and length, so
a row can say whether anything was stored. The emitted `final` zone carries the whole envelopes, so
the parent can open them with the install key. Logging is at DEBUG on stderr, so a row can check
that no log record holds a value.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
from typing import Any
from urllib.parse import quote

RESULTS: dict[str, Any] = {}
CASES: dict[str, Any] = {}
BASE = "/data/v1"


def setup() -> None:
    import django

    logging.basicConfig(level=logging.DEBUG, stream=sys.stderr)
    CASES.update(json.load(sys.stdin))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "kroker_gateway.settings")
    django.setup()


def snapshot(full: bool = False) -> list[list[Any]]:
    """The secrets zone as the secrets login reads it: name, set_by, the envelope's hash and
    length, and the envelope itself when `full`."""
    import psycopg

    with psycopg.connect(os.environ["KROKER_DATA_DSN_SECRETS"]) as conn:
        found = conn.execute(
            "SELECT name, set_by, value FROM secrets.secret ORDER BY name"
        ).fetchall()
    rows: list[list[Any]] = []
    for name, set_by, value in found:
        blob = bytes(value)
        row: list[Any] = [name, set_by, hashlib.sha256(blob).hexdigest(), len(blob)]
        if full:
            row.append(blob.hex())
        rows.append(row)
    return rows


def emit() -> None:
    RESULTS["final"] = snapshot(full=True)
    print(json.dumps(RESULTS, default=str))


def _path(name: str) -> str:
    """The route of a name as a client sends it: its slash percent-encoded."""
    return f"{BASE}/secrets/{quote(name, safe='')}"


def call(
    name: str,
    method: str,
    path: str,
    *,
    token: str | None = None,
    body: dict[str, Any] | None = None,
    raw: str | None = None,
    record: bool = False,
) -> dict[str, Any]:
    """One request as a client sends it; the answer under `name`, with the zone before and after
    when `record` is set. Only PUT is used here."""
    from django.test import Client

    options = {"HTTP_HOST": "localhost"}
    if token is not None:
        options["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    payload = raw if raw is not None else json.dumps({} if body is None else body)
    before = snapshot() if record else None
    response = Client(raise_request_exception=False).generic(  # a 500 is an answer too
        method, path, data=payload, content_type="application/json", **options
    )
    text = response.content.decode("utf-8", "replace")
    try:
        parsed: Any = json.loads(text)
    except ValueError:
        parsed = None
    view: dict[str, Any] = {
        "status": response.status_code,
        "content_type": response.get("Content-Type", ""),
        "body": parsed,
        "text": text,
    }
    if record:
        view["before"], view["after"] = before, snapshot()
    RESULTS[name] = view
    return view


def refusals() -> None:
    value = {"value": CASES["values"]["a"]}
    member = CASES["member"]
    call("anon", "PUT", _path("company/anon-key"), body=value, record=True)
    call("plane", "PUT", _path("company/plane-key"), token=CASES["plane"], body=value,
         record=True)  # fmt: skip
    call("expired", "PUT", _path("company/expired-key"), token=CASES["expired"], body=value,
         record=True)  # fmt: skip
    call("member", "PUT", _path("company/member-key"), token=member, body=value, record=True)
    call("member_project", "PUT", _path("project/prj_billing_01/member-key"), token=member,
         body=value, record=True)  # fmt: skip
    call("agent", "PUT", _path("company/agent-key"), token=CASES["agent"], body=value,
         record=True)  # fmt: skip
    call("agent_owner", "PUT", _path("company/agent-owner-key"), token=CASES["agent_owner"],
         body=value, record=True)  # fmt: skip


def writes() -> None:
    owner, values = CASES["owner"], CASES["values"]
    call("w_company", "PUT", _path("company/anthropic-key"), token=owner,
         body={"value": values["a"]}, record=True)  # fmt: skip
    call("w_rotate", "PUT", _path("company/anthropic-key"), token=owner,
         body={"value": values["b"]}, record=True)  # fmt: skip
    call("w_project", "PUT", _path("project/prj_billing_01/deploy-key"), token=owner,
         body={"value": values["eleven"]}, record=True)  # fmt: skip
    call("w_twelve", "PUT", _path("company/twelve-key"), token=owner,
         body={"value": values["twelve"]}, record=True)  # fmt: skip
    RESULTS["imports"] = sorted(m for m in sys.modules if m.startswith("kroker_server"))


def limits() -> None:
    owner, values = CASES["owner"], CASES["values"]

    def put(name: str, path: str, body: dict[str, Any]) -> None:
        call(name, "PUT", _path(path), token=owner, body=body, record=True)

    put("l_max", "company/max-key", {"value": values["max"]})
    put("l_over", "company/over-key", {"value": values["over"]})
    put("l_euro_max", "company/euro-max-key", {"value": values["euro_max"]})
    put("l_euro_over", "company/euro-over-key", {"value": values["euro_over"]})
    put("l_empty", "company/empty-key", {"value": ""})
    put("l_missing", "company/missing-key", {})
    put("l_int", "company/int-key", {"value": 12345})
    put("l_extra", "company/extra-key", {"value": values["twelve"], "note": "extra"})
    put("l_surrogate", "company/surrogate-key", {"value": "\ud800"})


def names() -> None:
    owner, values = CASES["owner"], CASES["values"]
    for index, name in enumerate(CASES["invalid_names"]):
        call(f"bad_name_{index}", "PUT", _path(name), token=owner,
             body={"value": values["twelve"]}, record=True)  # fmt: skip
    call("malformed", "PUT", _path("company/malformed-key"), token=owner,
         raw='{"value": ', record=True)  # fmt: skip


def audit_failure() -> None:
    """One owner write whose audit post cannot be answered: the parent picks how it fails."""
    call("down_put", "PUT", _path("company/audited-down-key"), token=CASES["owner"],
         body={"value": CASES["values"]["down"]}, record=True)  # fmt: skip
