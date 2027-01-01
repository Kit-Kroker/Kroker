"""027 T426: the child-interpreter probes behind test_artifacts.py.

One child interpreter runs every probe, on kroker_gateway's settings and URLconf, through Django's
test client. The parent seeds the store and the blob root before the child starts; a probe only
reads. Tokens and artifact ids arrive in T426_CASES. Every request is recorded under its name with
its status, its content type, its parsed JSON body (None when it is not JSON) and the text as sent.
"""

from __future__ import annotations

import json
import os
from typing import Any

RESULTS: dict[str, Any] = {}
BASE = "/data/v1/artifacts"
SESSION_COOKIE = "kroker_session=a-browser-holds-this"


def setup() -> None:
    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "kroker_gateway.settings")
    django.setup()


def emit() -> None:
    print(json.dumps(RESULTS, default=str))


def _cases() -> dict[str, Any]:
    return json.loads(os.environ["T426_CASES"])


def call(
    name: str,
    path: str,
    *,
    token: str | None = None,
    query: dict[str, str] | None = None,
    cookie: str | None = None,
) -> dict[str, Any]:
    """One GET as a client sends it, the answer kept under `name`."""
    from django.test import Client

    options: dict[str, str] = {"HTTP_HOST": "localhost"}
    if token is not None:
        options["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    if cookie is not None:
        options["HTTP_COOKIE"] = cookie
    # an unhandled exception is recorded as the 500 it is, not raised into the probe
    response = Client(raise_request_exception=False).get(path, query or {}, **options)
    text = response.content.decode("utf-8", "replace")
    try:
        parsed: Any = json.loads(text)
    except ValueError:
        parsed = None
    view = {
        "status": response.status_code,
        "content_type": response.get("Content-Type", ""),
        "body": parsed,
        "text": text,
    }
    RESULTS[name] = view
    return view


def listing() -> None:
    cases = _cases()
    ann, billing, plain = cases["ann"], cases["billing"], cases["plain"]
    everything = {"project": billing, "kind": "All"}
    call("list_all", BASE, token=ann, query=everything)
    call("list_plan", BASE, token=ann, query={"project": billing, "kind": "Plan"})
    call("list_codebase", BASE, token=ann, query={"project": billing, "kind": "Codebase map"})
    call("list_report", BASE, token=ann, query={"project": billing, "kind": "Report"})
    call("list_lowercase", BASE, token=ann, query={"project": billing, "kind": "plan"})
    call("list_three_space", BASE, token=ann, query={"project": billing, "kind": "Codebase   map"})
    call("list_no_kind", BASE, token=ann, query={"project": billing})
    call("list_no_project", BASE, token=ann, query={"kind": "All"})
    call("list_plain", BASE, token=ann, query={"project": plain, "kind": "All"})
    call("list_unknown", BASE, token=ann, query={"project": cases["unknown"], "kind": "All"})
    call("list_anon", BASE, query=everything)
    call("list_cookie", BASE, cookie=SESSION_COOKIE, query=everything)
    call("list_expired", BASE, token=cases["expired"], query=everything)
    call("list_plane", BASE, token=cases["plane"], query=everything)


def reads() -> None:
    cases = _cases()
    ann, ids = cases["ann"], cases["ids"]
    for alias in ("req", "spec", "plan", "pr", "cmap", "report", "research"):
        call(f"get_{alias}", f"{BASE}/{ids[alias]}", token=ann)
    call("content_req", f"{BASE}/{ids['req']}/content", token=ann)
    call("content_pr", f"{BASE}/{ids['pr']}/content", token=ann)
    call("content_broken", f"{BASE}/{ids['broken']}/content", token=ann)
    call("content_corrupt", f"{BASE}/{ids['corrupt']}/content", token=ann)
    call("get_broken", f"{BASE}/{ids['broken']}", token=ann)
    call("get_corrupt", f"{BASE}/{ids['corrupt']}", token=ann)
    call("get_anon", f"{BASE}/{ids['req']}")
    call("get_cookie", f"{BASE}/{ids['req']}", cookie=SESSION_COOKIE)
    call("get_expired", f"{BASE}/{ids['req']}", token=cases["expired"])
    call("content_anon", f"{BASE}/{ids['req']}/content")
    for alias in ("plan_rej", "undecided", "plan_b1", "plan_b3", "plain_req"):
        call(f"get_{alias}", f"{BASE}/{ids[alias]}", token=ann)
    call("content_missing", f"{BASE}/art_999999/content", token=ann)
    call("content_plan_rej", f"{BASE}/{ids['plan_rej']}/content", token=ann)
    call("content_plain_req", f"{BASE}/{ids['plain_req']}/content", token=ann)
    for name, raw in (
        ("missing", "art_999999"),
        ("zero", "art_0"),
        ("text", "art_abc"),
        ("bare", "42"),
        ("empty", "art_"),
        ("nul", "art_%00"),
        ("negative", "art_-1"),
    ):
        call(f"get_{name}", f"{BASE}/{raw}", token=ann)


def everything() -> None:
    listing()
    reads()
