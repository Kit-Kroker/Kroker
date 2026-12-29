"""027 T401 (stage BE-4): the `kroker_server` skeleton under hostile input.

Contract: .workspace/tmp/be4/t401/contract.md. These rows are adversarial: a probe answers only
GET and leaks nothing in any body; an unknown or traversal path is 404 with no detail; the extra
routes an attacker guesses do not exist; a hostile KROKER_PROFILE refuses to start; a hostile
KROKER_ALLOWED_HOSTS never yields a wildcard or a blank host; a Host the profile does not allow
is refused with no detail.

Every row needs the package (and Django and django-modern-rest, which are not installed in the
project venv yet). A refusal row therefore runs a baseline first: a valid profile must start, so
a missing package fails the row instead of passing it as a refusal.

The probe matrix runs in one child interpreter per profile, because the settings module is chosen
once per process at import. The child issues every request through Django's test client and prints
the replies as JSON.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
PROBES = ("/healthz", "/readyz")
OTHER_METHODS = ("POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "PROPFIND", "BOGUS")
UNKNOWN = (
    "/nope",
    "/healthz/",
    "/HEALTHZ",
    "/healthz%00",
    "/healthz;x",
    "/readyz.json",
    "/healthz/../readyz",
    "//healthz",
    "/./healthz",
    "/%2e%2e/healthz",
    "/api/v1/../../healthz",
)
EXTRA = (
    "/admin/",
    "/admin/login/",
    "/api/v1/",
    "/api/v1/widgets",
    "/ingest/v1/",
    "/openapi.json",
    "/openapi.yaml",
    "/docs",
    "/redoc",
    "/metrics",
    "/debug/",
    "/__debug__/",
    "/static/admin.css",
    "/favicon.ico",
    "/robots.txt",
)
HOSTILE_HOSTS = (
    "evil.example",
    "*",
    "localhost.evil.example",
    "kroker-server.attacker.example",
    "127.0.0.1.evil.example",
    "",
)
ALLOWED_HOST_RULES = ("localhost:8000", "kroker-server")  # the defaults: still served in prod
HOSTILE_PROFILES = ("PROD", " prod", "prod ", "dev,prod", "../dev", "settings.prod", "")
HOSTILE_ALLOWED = ("*", "a.example,,b.example", ",", " ", "")
SECRET_BODY = "T401-SECRET-BODY"
CREDENTIAL = {"HTTP_AUTHORIZATION": "Bearer t401-junk", "HTTP_COOKIE": "sessionid=t401-junk"}

MATRIX_CHILD = """
import json
import kroker_server.asgi  # noqa: F401 -- picks the profile's settings, as the image runs it
from django.test import Client

client = Client(raise_request_exception=False)
rows = []
for item in json.loads(__PLAN__):
    headers = {"HTTP_HOST": item["host"], **item.get("headers", {})}
    reply = client.generic(
        item["method"], item["path"], data=item.get("data", ""), content_type="text/plain",
        **headers,
    )  # fmt: skip
    rows.append({
        "label": item["label"],
        "status": reply.status_code,
        "body": reply.content.decode("utf-8", "replace"),
        "cookies": sorted(reply.cookies),
    })  # fmt: skip
print(json.dumps(rows))
"""

HOSTS_CHILD = """
import json
import kroker_server.asgi  # noqa: F401 -- picks the profile's settings
from django.conf import settings
print(json.dumps(list(settings.ALLOWED_HOSTS)))
"""


def child(code: str, **env: str) -> subprocess.CompletedProcess[str]:
    """A fresh interpreter on the source tree, with no ambient KROKER_* or DJANGO_* variable."""
    base = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(SRC)}
    return subprocess.run(
        [sys.executable, "-c", code],
        env={**base, **env},
        capture_output=True,
        text=True,
        check=False,
        cwd=str(ROOT),
    )


def plan(hosts: bool) -> list[dict[str, Any]]:
    """Every request of the matrix. `hosts` adds the Host rows, which only prod checks."""
    rows: list[dict[str, Any]] = []
    for probe in PROBES:
        rows.append({"label": f"GET {probe}", "method": "GET", "path": probe, "host": "localhost"})
        for method in OTHER_METHODS:
            rows.append({"label": f"{method} {probe}", "method": method, "path": probe,
                         "host": "localhost"})  # fmt: skip
    rows.append({"label": "POST /healthz with a body", "method": "POST", "path": "/healthz",
                 "host": "localhost", "data": SECRET_BODY})  # fmt: skip
    rows.append({"label": "GET /healthz with a credential", "method": "GET",
                 "path": "/healthz", "host": "localhost", "headers": CREDENTIAL})  # fmt: skip
    for path in UNKNOWN:
        rows.append({"label": f"GET {path}", "method": "GET", "path": path, "host": "localhost"})
    rows.append({"label": "DELETE /nope", "method": "DELETE", "path": "/nope", "host": "localhost"})
    for path in EXTRA:
        rows.append({"label": f"GET {path}", "method": "GET", "path": path, "host": "localhost"})
    if hosts:
        for host in HOSTILE_HOSTS:
            rows.append({"label": f"GET /healthz host {host!r}", "method": "GET",
                         "path": "/healthz", "host": host})  # fmt: skip
        for host in ALLOWED_HOST_RULES:
            rows.append({"label": f"GET /healthz host {host}", "method": "GET",
                         "path": "/healthz", "host": host})  # fmt: skip
    return rows


@pytest.fixture(scope="module")
def matrix() -> dict[str, tuple[int, str, dict[str, dict[str, Any]]]]:
    """Per profile: the child's return code, its stderr, and its replies keyed by label."""
    found: dict[str, tuple[int, str, dict[str, dict[str, Any]]]] = {}
    for profile in ("dev", "prod"):
        code = MATRIX_CHILD.replace("__PLAN__", repr(json.dumps(plan(profile == "prod"))))
        done = child(code, KROKER_PROFILE=profile)
        replies: dict[str, dict[str, Any]] = {}
        if done.returncode == 0 and done.stdout.strip():
            replies = {r["label"]: r for r in json.loads(done.stdout.strip().splitlines()[-1])}
        found[profile] = (done.returncode, done.stderr, replies)
    return found


def replies_of(matrix: dict[str, Any], profile: str) -> dict[str, dict[str, Any]]:
    code, stderr, replies = matrix[profile]
    assert code == 0, f"the {profile} matrix child failed: {stderr[-800:]}"
    return replies


def mismatches(replies: dict[str, dict[str, Any]], labels: list[str], status: int) -> list[str]:
    """The labels whose reply is not the given status with an empty body and no cookie."""
    wrong = []
    for label in labels:
        reply = replies.get(label)
        if reply is None:
            wrong.append(f"{label}: no reply")
        elif reply["status"] != status or reply["body"] != "" or reply["cookies"]:
            wrong.append(f"{label}: {reply['status']} body={reply['body'][:80]!r} "
                         f"cookies={reply['cookies']}")  # fmt: skip
    return wrong


# --- m: the probes, the paths, the routes, the Host header ------------------------------------


def test_m01_a_probe_answers_get_200_and_every_other_method_405_with_an_empty_body(
    matrix: dict[str, Any],
) -> None:
    """The probes answer GET only. Every other method is 405 with no body, and none of them
    echoes the request (TRACE and a body are the hostile cases)."""
    wrong: list[str] = []
    for profile in ("dev", "prod"):
        replies = replies_of(matrix, profile)
        for probe in PROBES:
            wrong += [f"{profile} {m}" for m in mismatches(replies, [f"GET {probe}"], 200)]
            others = [f"{method} {probe}" for method in OTHER_METHODS]
            wrong += [f"{profile} {m}" for m in mismatches(replies, others, 405)]
    assert not wrong, wrong


def test_m02_no_reply_of_the_matrix_carries_a_body(matrix: dict[str, Any]) -> None:
    """No detail in any body: probes, 405s, 404s and 400s are all empty. The request's secret body
    is never echoed back."""
    for profile in ("dev", "prod"):
        for label, reply in replies_of(matrix, profile).items():
            assert reply["body"] == "", f"{profile} {label}: {reply['body'][:120]!r}"
            assert SECRET_BODY not in reply["body"], f"{profile} {label}"


def test_m03_unknown_and_traversal_paths_are_404_with_no_detail_and_no_cookie(
    matrix: dict[str, Any],
) -> None:
    wrong: list[str] = []
    for profile in ("dev", "prod"):
        replies = replies_of(matrix, profile)
        labels = [f"GET {path}" for path in UNKNOWN] + ["DELETE /nope"]
        wrong += [f"{profile} {m}" for m in mismatches(replies, labels, 404)]
    assert not wrong, wrong


def test_m04_the_routes_an_attacker_guesses_do_not_exist(matrix: dict[str, Any]) -> None:
    """Only the two probes are served. Django admin, the API and ingest prefixes (no operation
    yet), the schema and docs paths, metrics and debug routes are all 404."""
    wrong: list[str] = []
    for profile in ("dev", "prod"):
        replies = replies_of(matrix, profile)
        wrong += [f"{profile} {m}" for m in mismatches(replies, [f"GET {p}" for p in EXTRA], 404)]
    assert not wrong, wrong


def test_m05_a_host_the_profile_does_not_allow_is_400_with_no_detail(
    matrix: dict[str, Any],
) -> None:
    """Under prod the hostile Host values, including the wildcard and a blank one, are refused.
    The default names and a port on localhost are still served."""
    replies = replies_of(matrix, "prod")
    labels = [f"GET /healthz host {host!r}" for host in HOSTILE_HOSTS]
    assert not mismatches(replies, labels, 400)
    assert not mismatches(replies, [f"GET /healthz host {h}" for h in ALLOWED_HOST_RULES], 200)


def test_m06_a_probe_ignores_a_credential_and_sets_no_cookie(matrix: dict[str, Any]) -> None:
    for profile in ("dev", "prod"):
        replies = replies_of(matrix, profile)
        assert not mismatches(replies, ["GET /healthz with a credential"], 200), profile


def test_m07_no_reply_at_all_sets_a_cookie(matrix: dict[str, Any]) -> None:
    for profile in ("dev", "prod"):
        for label, reply in replies_of(matrix, profile).items():
            assert reply["cookies"] == [], f"{profile} {label}: {reply['cookies']}"


# --- p: a hostile KROKER_PROFILE and KROKER_ALLOWED_HOSTS --------------------------------------


def test_p01_a_valid_profile_starts_so_the_refusals_below_mean_something() -> None:
    """Baseline: without it, a missing package would look like every refusal below."""
    done = child("import kroker_server.asgi", KROKER_PROFILE="prod")
    assert done.returncode == 0, done.stderr[-800:]


@pytest.mark.parametrize("value", HOSTILE_PROFILES, ids=[repr(v) for v in HOSTILE_PROFILES])
def test_p02_a_hostile_profile_refuses_to_start(value: str) -> None:
    """Any value other than dev, prod or idp refuses to start. The profile is not guessed, so an
    unset profile (dev) is the only default, and a blank value is a value."""
    assert child("import kroker_server.asgi", KROKER_PROFILE="prod").returncode == 0
    done = child("import kroker_server.asgi", KROKER_PROFILE=value)
    assert done.returncode != 0, f"{value!r} started"


@pytest.mark.parametrize(
    ("profile", "value"),
    [(profile, value) for profile in ("prod", "idp") for value in HOSTILE_ALLOWED],
    ids=[f"{profile}-{value!r}" for profile in ("prod", "idp") for value in HOSTILE_ALLOWED],
)
def test_p03_a_hostile_allowed_hosts_never_yields_a_wildcard_or_a_blank_host(
    profile: str, value: str
) -> None:
    """The contract: ALLOWED_HOSTS is never "*". A value that is refused is a refusal; one that
    starts must hold no wildcard and no blank entry."""
    baseline = child(HOSTS_CHILD, KROKER_PROFILE=profile, KROKER_ALLOWED_HOSTS="a.example")
    assert baseline.returncode == 0, baseline.stderr[-800:]
    done = child(HOSTS_CHILD, KROKER_PROFILE=profile, KROKER_ALLOWED_HOSTS=value)
    if done.returncode != 0:
        return  # refused at start: acceptable
    hosts = json.loads(done.stdout.strip().splitlines()[-1])
    assert "*" not in hosts, hosts
    assert all(host.strip() for host in hosts), hosts
