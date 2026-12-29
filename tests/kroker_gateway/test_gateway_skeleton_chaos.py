"""027 T403 (stage BE-4): the `kroker_gateway` skeleton under hostile input.

Contract: .workspace/tmp/be4/t403/contract.md. These rows are adversarial: the If-Match rule is an
exact match of the current entity tag (a weak, starred, blank, unquoted, upper-cased, stale or
injected value all fail with 412); a problem document never lets its detail or instance reach a
header; a hostile KROKER_PROFILE or KROKER_ALLOWED_HOSTS refuses or yields no wildcard; the
gateway's DSN is its own login, never the system one, and a refusal never echoes the DSN; the probes
answer GET only; every unknown path is 404 with no detail.

Every row needs the package, Django and django-modern-rest, none of which is installed in the venv
yet. A refusal row therefore runs a baseline first: a valid profile must start, so a missing package
fails the row instead of passing it as a refusal. The HTTP and ETag rows run in a child interpreter
on the gateway settings, because the settings module is chosen once per process.
"""

from __future__ import annotations

import json
import os
import re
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
    "/data/v1",
    "/data/v1/",
    "/data/v2/artifacts/a1",
    "/DATA/V1/artifacts/a1",
    "/data/v1/artifacts/a1/../../../healthz",
    "//healthz",
    "/api/v1/projects",
    "/ingest/v1/documents",
    "/admin/",
)
HOSTILE_PROFILES = ("PROD", " prod", "prod ", "dev,prod", "../dev", "settings.prod", "")
HOSTILE_ALLOWED = ("*", "a.example,,b.example", ",", " ", "")
GATEWAY_DSN = "postgresql://kroker_gateway_login@postgres:5432/kroker_data"
SYSTEM_DSN = "postgresql://kroker_system_login@postgres:5432/kroker_data?sslmode=verify-full"
SECRET = "T403-SECRET-PASS"
CREDENTIAL = {"HTTP_AUTHORIZATION": "Bearer t403-junk", "HTTP_COOKIE": "sessionid=t403-junk"}
ETAG_SHAPE = re.compile(r'"[!#-~]+"')  # RFC 9110 entity-tag: quoted, etagc characters only

MATRIX_CHILD = """
import json
import kroker_gateway.asgi  # noqa: F401 -- picks the profile's settings, as the image runs it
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

PRECONDITION_CHILD = """
from django.test import RequestFactory
from kroker_gateway import http

rf = RequestFactory()
current = http.etag(b"artifact v1")
tag = current


def failure(content, header):
    request = rf.get("/data/v1/artifacts/a1", HTTP_IF_MATCH=header)
    reply = http.if_match_failed(request, content)
    if reply is None:
        return None
    return [reply.status_code, json.loads(reply.content)["code"]]


cases = {
    "exact": failure(b"artifact v1", current),
    "stale-content": failure(b"artifact v2", current),
    "upper-cased": failure(b"artifact v1", tag.upper()),
    "unquoted": failure(b"artifact v1", tag.strip('"')),
    "empty-string": failure(b"artifact v1", '""'),
    "lone-quote": failure(b"artifact v1", '"'),
    "other-then-current": failure(b"artifact v1", '"stale", ' + tag),
    "garbage-after": failure(b"artifact v1", tag + ", x"),
    "crlf-injected": failure(b"artifact v1", tag + "\\r\\nSet-Cookie: t403=1"),
    "huge": failure(b"artifact v1", "x" * 1_000_000),
    "weak": failure(b"artifact v1", "W/" + tag),
    "star": failure(b"artifact v1", "*"),
}
print(json.dumps(cases))
"""

NOT_MODIFIED_CHILD = """
from django.test import RequestFactory
from kroker_gateway import http

rf = RequestFactory()
current = http.etag(b"artifact v1")
listed = http.not_modified(
    rf.get("/data/v1/artifacts/a1", HTTP_IF_NONE_MATCH='"old", ' + current), b"artifact v1")
print(json.dumps(None if listed is None else [listed.status_code, listed.get("ETag")]))
"""

PROBLEM_CHILD = """
from kroker_gateway import http

reply = http.problem(
    412,
    "stale_if_match",
    "a\\r\\nSet-Cookie: t403=1\\r\\nLocation: http://evil.example",
    title="Precondition Failed\\r\\nX-Evil: 1",
    instance="/data/v1/artifacts/a1\\r\\nX-Evil: 2",
)
print(json.dumps({
    "headers": sorted(reply.headers.keys()),
    "cookies": sorted(reply.cookies),
    "ctype": reply["Content-Type"],
    "body": json.loads(reply.content),
}))
"""

ETAG_SHAPE_CHILD = """
from kroker_gateway import http
payloads = [b"", b"\\x00", b"\\xff" * 64, b"a" * 10_000, b"artifact v1", b"artifact v1\\n"]
print(json.dumps([http.etag(p) for p in payloads]))
"""

HOSTS_CHILD = """
import json
import kroker_gateway.asgi  # noqa: F401 -- picks the profile's settings
from django.conf import settings
print(json.dumps(list(settings.ALLOWED_HOSTS)))
"""

DSN_CHILD = """
import json
import kroker_gateway.asgi  # noqa: F401 -- picks the profile's settings
from django.conf import settings
print(json.dumps(getattr(settings, "DATA_DSN", None)))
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


def last_json(done: subprocess.CompletedProcess[str]) -> Any:
    assert done.returncode == 0, done.stderr[-800:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def in_django(body: str) -> Any:
    """`body` in a child on the gateway settings, with Django set up; its last line is JSON."""
    code = "import json\nimport django\ndjango.setup()\n" + body.strip("\n") + "\n"
    return last_json(child(code, DJANGO_SETTINGS_MODULE="kroker_gateway.settings"))


def plan(hosts: bool) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for probe in PROBES:
        rows.append({"label": f"GET {probe}", "method": "GET", "path": probe, "host": "localhost"})
        for method in OTHER_METHODS:
            rows.append({"label": f"{method} {probe}", "method": method, "path": probe,
                         "host": "localhost"})  # fmt: skip
        rows.append({"label": f"GET {probe} with a credential", "method": "GET", "path": probe,
                     "host": "localhost", "headers": CREDENTIAL})  # fmt: skip
        rows.append({"label": f"GET {probe} with If-Match", "method": "GET", "path": probe,
                     "host": "localhost", "headers": {"HTTP_IF_MATCH": '"x"'}})  # fmt: skip
    rows.append({"label": "POST /healthz with a body", "method": "POST", "path": "/healthz",
                 "host": "localhost", "data": SECRET})  # fmt: skip
    for path in UNKNOWN:
        rows.append({"label": f"GET {path}", "method": "GET", "path": path, "host": "localhost"})
    rows.append({"label": "DELETE /nope", "method": "DELETE", "path": "/nope", "host": "localhost"})
    if hosts:
        for host in ("evil.example", "*", "", "kroker-gateway.attacker.example"):
            rows.append({"label": f"GET /healthz host {host!r}", "method": "GET",
                         "path": "/healthz", "host": host})  # fmt: skip
        rows.append({"label": "GET /healthz host kroker-gateway", "method": "GET",
                     "path": "/healthz", "host": "kroker-gateway"})  # fmt: skip
    return rows


@pytest.fixture(scope="module")
def matrix() -> dict[str, tuple[int, str, dict[str, dict[str, Any]]]]:
    found: dict[str, tuple[int, str, dict[str, dict[str, Any]]]] = {}
    for profile in ("dev", "prod"):
        code = MATRIX_CHILD.replace("__PLAN__", repr(json.dumps(plan(profile == "prod"))))
        env = {"KROKER_PROFILE": profile}
        if profile == "prod":  # prod refuses to start without the gateway's own DSN
            env["KROKER_DATA_DSN_GATEWAY"] = GATEWAY_DSN
        done = child(code, **env)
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
    """The labels whose reply is not the given status, an empty body and no cookie."""
    wrong = []
    for label in labels:
        reply = replies.get(label)
        if reply is None:
            wrong.append(f"{label}: no reply")
        elif reply["status"] != status or reply["body"] != "" or reply["cookies"]:
            wrong.append(f"{label}: {reply['status']} body={reply['body'][:80]!r} "
                         f"cookies={reply['cookies']}")  # fmt: skip
    return wrong


# --- f: If-Match, If-None-Match and the entity tag ---------------------------------------------


def test_f01_an_entity_tag_is_quoted_and_uses_only_etag_characters_for_any_payload() -> None:
    tags = in_django(ETAG_SHAPE_CHILD)
    for tag in tags:
        assert ETAG_SHAPE.fullmatch(tag), tag
        assert "," not in tag and "\\" not in tag, tag


def test_f02_different_bytes_by_one_trailing_byte_or_a_nul_never_share_a_tag() -> None:
    got = in_django(
        """
from kroker_gateway import http
bodies = [b"artifact v1", b"artifact v1\\n", b"artifact v1\\x00", b"artifact v1 ", b""]
print(json.dumps([http.etag(b) for b in bodies]))
"""
    )
    assert len(set(got)) == len(got), got


def test_f03_only_an_exact_current_tag_passes_if_match() -> None:
    """Guard for the exact rule: the current tag passes, and each near miss is 412 stale_if_match.
    The rule is exact, so a list that merely contains the current tag is a near miss too."""
    got = in_django(PRECONDITION_CHILD)
    assert got["exact"] is None, got
    for row in got:
        if row != "exact":
            assert got[row] == [412, "stale_if_match"], (row, got[row])


def test_f04_a_stale_tag_for_older_bytes_is_412_even_though_it_is_a_real_tag() -> None:
    got = in_django(
        """
from django.test import RequestFactory
from kroker_gateway import http
rf = RequestFactory()
reply = http.if_match_failed(
    rf.get("/data/v1/artifacts/a1", HTTP_IF_MATCH=http.etag(b"artifact v1")), b"artifact v2")
print(json.dumps([reply.status_code, json.loads(reply.content)["code"]]))
"""
    )
    assert got == [412, "stale_if_match"], got


def test_f05_if_none_match_listing_the_current_tag_among_others_answers_304() -> None:
    """The contract: 304 when If-None-Match lists the current tag (a list, not only one tag)."""
    got = in_django(NOT_MODIFIED_CHILD)
    assert got is not None and got[0] == 304, got


# --- x: header injection through the problem document -----------------------------------------


def test_x01_a_detail_or_title_or_instance_with_line_breaks_adds_no_header_or_cookie() -> None:
    got = in_django(PROBLEM_CHILD)
    assert got["ctype"].startswith("application/problem+json"), got["ctype"]
    for name in ("Set-Cookie", "Location", "X-Evil"):
        assert not any(h.lower() == name.lower() for h in got["headers"]), got["headers"]
    assert got["cookies"] == [], got["cookies"]
    body = got["body"]
    assert body["type"] == "about:blank" and body["status"] == 412, body


# --- p: a hostile profile, allowed hosts and the gateway DSN -----------------------------------


def test_p01_a_valid_profile_starts_so_the_refusals_below_mean_something() -> None:
    done = child(
        "import kroker_gateway.asgi", KROKER_PROFILE="prod", KROKER_DATA_DSN_GATEWAY=GATEWAY_DSN
    )
    assert done.returncode == 0, done.stderr[-800:]


@pytest.mark.parametrize("value", HOSTILE_PROFILES, ids=[repr(v) for v in HOSTILE_PROFILES])
def test_p02_a_hostile_profile_refuses_to_start(value: str) -> None:
    baseline = child("import kroker_gateway.asgi", KROKER_PROFILE="dev")
    assert baseline.returncode == 0, baseline.stderr[-800:]
    done = child("import kroker_gateway.asgi", KROKER_PROFILE=value)
    assert done.returncode != 0, f"{value!r} started"


@pytest.mark.parametrize("value", HOSTILE_ALLOWED, ids=[repr(v) for v in HOSTILE_ALLOWED])
def test_p03_a_hostile_allowed_hosts_never_yields_a_wildcard_or_a_blank_host(value: str) -> None:
    env = {"KROKER_PROFILE": "prod", "KROKER_DATA_DSN_GATEWAY": GATEWAY_DSN}
    baseline = child(HOSTS_CHILD, KROKER_ALLOWED_HOSTS="a.example", **env)
    assert baseline.returncode == 0, baseline.stderr[-800:]
    done = child(HOSTS_CHILD, KROKER_ALLOWED_HOSTS=value, **env)
    if done.returncode != 0:
        return  # refused at start: acceptable
    hosts = json.loads(done.stdout.strip().splitlines()[-1])
    assert "*" not in hosts, hosts
    assert all(host.strip() for host in hosts), hosts


@pytest.mark.parametrize("value", ["", "   ", "\t"], ids=["empty", "spaces", "tab"])
def test_p04_under_prod_a_blank_gateway_dsn_refuses_and_names_the_variable(value: str) -> None:
    baseline = child("import kroker_gateway.asgi", KROKER_PROFILE="prod",
                     KROKER_DATA_DSN_GATEWAY=GATEWAY_DSN)  # fmt: skip
    assert baseline.returncode == 0, baseline.stderr[-800:]
    done = child("import kroker_gateway.asgi", KROKER_PROFILE="prod",
                 KROKER_DATA_DSN_GATEWAY=value)  # fmt: skip
    assert done.returncode != 0, repr(value)
    assert "KROKER_DATA_DSN_GATEWAY" in done.stderr, done.stderr[-800:]


def test_p05_the_gateway_uses_its_own_dsn_never_the_system_one() -> None:
    """Both variables set: the service's DATA_DSN is the gateway's login, not the system's."""
    done = child(DSN_CHILD, KROKER_PROFILE="prod", KROKER_DATA_DSN_GATEWAY=GATEWAY_DSN,
                 KROKER_DATA_DSN_SYSTEM=SYSTEM_DSN)  # fmt: skip
    dsn = last_json(done)
    assert dsn == GATEWAY_DSN, dsn


def test_p06_a_system_dsn_alone_under_prod_refuses_and_is_never_used() -> None:
    """Only the system DSN is set: prod must refuse, naming the gateway variable, and the system
    login must not be read as the gateway's."""
    baseline = child("import kroker_gateway.asgi", KROKER_PROFILE="prod",
                     KROKER_DATA_DSN_GATEWAY=GATEWAY_DSN)  # fmt: skip
    assert baseline.returncode == 0, baseline.stderr[-800:]
    done = child("import kroker_gateway.asgi", KROKER_PROFILE="prod",
                 KROKER_DATA_DSN_SYSTEM=SYSTEM_DSN)  # fmt: skip
    assert done.returncode != 0
    assert "KROKER_DATA_DSN_GATEWAY" in done.stderr, done.stderr[-800:]


def test_p07_a_refusal_never_echoes_the_dsn_password() -> None:
    """A malformed gateway DSN that carries a password: whatever the refusal says, the password
    does not appear in it."""
    bad = f"postgresql://kroker_gateway_login:{SECRET}@[unclosed-host"
    baseline = child("import kroker_gateway.asgi", KROKER_PROFILE="prod",
                     KROKER_DATA_DSN_GATEWAY=GATEWAY_DSN)  # fmt: skip
    assert baseline.returncode == 0, baseline.stderr[-800:]
    done = child("import kroker_gateway.asgi", KROKER_PROFILE="prod",
                 KROKER_DATA_DSN_GATEWAY=bad)  # fmt: skip
    if done.returncode == 0:
        return  # started without reading the DSN: nothing to echo
    assert SECRET not in done.stderr and SECRET not in done.stdout, done.stderr[-800:]


# --- m: probes and unknown paths -----------------------------------------------------------------


def test_m01_a_probe_answers_get_200_and_every_other_method_405_with_an_empty_body(
    matrix: dict[str, Any],
) -> None:
    wrong: list[str] = []
    for profile in ("dev", "prod"):
        replies = replies_of(matrix, profile)
        for probe in PROBES:
            wrong += mismatches(replies, [f"GET {probe}"], 200)
            others = [f"{method} {probe}" for method in OTHER_METHODS]
            wrong += mismatches(replies, others, 405)
    assert not wrong, wrong


def test_m02_a_credential_or_a_precondition_header_on_a_probe_changes_nothing(
    matrix: dict[str, Any],
) -> None:
    for profile in ("dev", "prod"):
        labels = ["GET /healthz with a credential", "GET /healthz with If-Match"]
        assert not mismatches(replies_of(matrix, profile), labels, 200), profile


def test_m03_no_reply_of_the_matrix_carries_a_body_or_echoes_the_secret(
    matrix: dict[str, Any],
) -> None:
    for profile in ("dev", "prod"):
        for label, reply in replies_of(matrix, profile).items():
            assert reply["body"] == "", f"{profile} {label}: {reply['body'][:120]!r}"
            assert reply["cookies"] == [], f"{profile} {label}"


def test_m04_unknown_paths_and_traversal_are_404_with_no_detail(matrix: dict[str, Any]) -> None:
    wrong: list[str] = []
    for profile in ("dev", "prod"):
        replies = replies_of(matrix, profile)
        labels = [f"GET {path}" for path in UNKNOWN] + ["DELETE /nope"]
        wrong += [f"{profile} {m}" for m in mismatches(replies, labels, 404)]
    assert not wrong, wrong


def test_m05_under_prod_a_host_not_allowed_is_400_and_the_default_name_is_served(
    matrix: dict[str, Any],
) -> None:
    replies = replies_of(matrix, "prod")
    hostile = [f"GET /healthz host {h!r}" for h in ("evil.example", "*", "")]
    hostile.append("GET /healthz host 'kroker-gateway.attacker.example'")
    assert not mismatches(replies, hostile, 400)
    assert not mismatches(replies, ["GET /healthz host kroker-gateway"], 200)
