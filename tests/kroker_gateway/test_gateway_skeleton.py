"""027 T403 (stage BE-4, data plane): the `kroker_gateway` skeleton: profiles and probes.

Contract: .workspace/tmp/be4/t403/contract.md. Mirrors tests/kroker_server/test_skeleton.py (T401).
Every row is RED until the package, the Dockerfile stage, the compose service, the issued pair and
the deploy scripts exist. The `_chaos.py` rows the contract names are not written here.

Every row that touches Django runs in a child interpreter with its own settings. Django's settings
are read once per process, so two suites in one pytest session (this one and tests/kroker_server/)
must not share a process: each child gets exactly the environment its row names.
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
import yaml

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
PACKAGE = SRC / "kroker_gateway"
PROBES = ("/healthz", "/readyz")
DATA_PREFIX = "/data/v1"
PLACEHOLDER = re.compile(r"<[^>]+>|\{[^}]+\}")
DSN_SYSTEM = "postgresql://kroker_system_login@postgres:5432/kroker_data?sslmode=verify-full"
GATEWAY_DSN = "postgresql://kroker_gateway_login@postgres:5432/kroker_data"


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


SETTINGS_CHILD = """
import json
import kroker_gateway.asgi as asgi  # the image runs the application this way
from django.conf import settings
from django.core.handlers.asgi import ASGIHandler
from dmr.settings import Settings
print(json.dumps({
    "module": settings.SETTINGS_MODULE,
    "debug": settings.DEBUG,
    "validate": settings.DMR_SETTINGS[Settings.validate_responses],
    "hosts": list(settings.ALLOWED_HOSTS),
    "secret": settings.SECRET_KEY,
    "asgi": isinstance(asgi.application, ASGIHandler),
    "apps": list(settings.INSTALLED_APPS),
    "middleware": list(settings.MIDDLEWARE),
    "dsn": getattr(settings, "DATA_DSN", None),
}))
"""


def settings_of(**env: str) -> dict[str, Any]:
    return last_json(child(SETTINGS_CHILD, **env))


def refuses(**env: str) -> subprocess.CompletedProcess[str]:
    """The child that must not start: its exit is the only evidence the row needs."""
    return child("import kroker_gateway.asgi", **env)


def in_django(body: str, **env: str) -> Any:
    """Run `body` in a child with django set up on the gateway settings; one JSON line out."""
    code = "import json\nimport django\ndjango.setup()\n" + body.strip("\n") + "\n"
    return last_json(child(code, DJANGO_SETTINGS_MODULE="kroker_gateway.settings", **env))


def normal(route: str) -> str:
    """A route as a template: a Django converter and an OpenAPI parameter are the same slot."""
    return PLACEHOLDER.sub("{}", "/" + route.lstrip("/"))


# --- packaging -----------------------------------------------------------------------------------


def test_g01_the_package_and_its_files_are_in_the_source_tree() -> None:
    for rel in (
        "__init__.py", "asgi.py", "urls.py", "settings.py", "probes.py", "http.py", "AGENTS.md",
    ):  # fmt: skip
        assert (PACKAGE / rel).is_file(), rel


# --- profiles and settings -----------------------------------------------------------------------


@pytest.mark.parametrize("profile", ["dev", "prod", "idp"])
def test_s01_each_named_profile_starts_with_debug_off_and_the_gateway_settings(
    profile: str,
) -> None:
    found = settings_of(KROKER_PROFILE=profile, KROKER_DATA_DSN_GATEWAY=GATEWAY_DSN)
    assert found["module"] == "kroker_gateway.settings", found["module"]
    assert found["debug"] is False, profile
    assert found["asgi"] is True, profile


def test_s02_an_unset_profile_is_dev_and_validates_responses() -> None:
    assert settings_of()["validate"] is True


@pytest.mark.parametrize(("profile", "validate"), [("dev", True), ("prod", False), ("idp", False)])
def test_s03_response_validation_is_on_in_dev_only(profile: str, validate: bool) -> None:
    dsn = {} if profile == "dev" else {"KROKER_DATA_DSN_GATEWAY": GATEWAY_DSN}
    assert settings_of(KROKER_PROFILE=profile, **dsn)["validate"] is validate, profile


@pytest.mark.parametrize("value", ["staging", "", "Prod", "production"])
def test_s04_an_unknown_profile_including_an_empty_one_refuses_to_start(value: str) -> None:
    done = refuses(KROKER_PROFILE=value)
    # a missing package also exits non-zero: only the profile check may make this row pass
    assert done.returncode != 0 and "No module named" not in done.stderr, done.stderr[-800:]


@pytest.mark.parametrize("profile", ["dev", "prod"])
def test_s05_allowed_hosts_default_is_the_three_names_and_never_a_wildcard(profile: str) -> None:
    dsn = {} if profile == "dev" else {"KROKER_DATA_DSN_GATEWAY": GATEWAY_DSN}
    hosts = settings_of(KROKER_PROFILE=profile, **dsn)["hosts"]
    assert set(hosts) == {"localhost", "127.0.0.1", "kroker-gateway"}, (profile, hosts)
    assert "*" not in hosts


def test_s06_allowed_hosts_come_from_the_environment_comma_separated() -> None:
    hosts = settings_of(
        KROKER_PROFILE="prod",
        KROKER_DATA_DSN_GATEWAY=GATEWAY_DSN,
        KROKER_ALLOWED_HOSTS="a.example, b.example",
    )["hosts"]
    assert set(hosts) == {"a.example", "b.example"}, hosts


def test_s07_a_wildcard_host_is_never_allowed_in() -> None:
    done = child(
        SETTINGS_CHILD,
        KROKER_PROFILE="prod",
        KROKER_DATA_DSN_GATEWAY=GATEWAY_DSN,
        KROKER_ALLOWED_HOSTS="*",
    )
    if done.returncode == 0:  # one way to honour the rule: the wildcard is dropped
        assert "*" not in last_json(done)["hosts"]
    else:  # the other: the process refuses to start, naming the variable
        assert "KROKER_ALLOWED_HOSTS" in done.stderr, done.stderr[-800:]


def test_s08_secret_key_is_the_environment_value_or_random_per_process() -> None:
    assert settings_of(KROKER_SECRET_KEY="t403-secret-key")["secret"] == "t403-secret-key"
    first = settings_of()["secret"]
    second = settings_of()["secret"]
    assert len(first) >= 32 and len(second) >= 32
    assert first != second, "each process must draw its own key"


def test_s09_the_gateway_has_no_models_apps_cookies_or_sessions() -> None:
    found = settings_of()
    assert not [app for app in found["apps"] if app.startswith("django.contrib.")], found["apps"]
    for name in found["middleware"]:
        assert "session" not in name.lower() and "auth" not in name.lower(), name


# --- the gateway's data login --------------------------------------------------------------------


@pytest.mark.parametrize("profile", ["prod", "idp"])
def test_d01_prod_and_idp_refuse_to_start_without_a_gateway_dsn_and_name_the_variable(
    profile: str,
) -> None:
    unset = refuses(KROKER_PROFILE=profile)
    assert unset.returncode != 0, profile
    assert "KROKER_DATA_DSN_GATEWAY" in unset.stderr, unset.stderr[-800:]
    empty = refuses(KROKER_PROFILE=profile, KROKER_DATA_DSN_GATEWAY="")
    assert empty.returncode != 0, profile
    assert "KROKER_DATA_DSN_GATEWAY" in empty.stderr, empty.stderr[-800:]


def test_d02_dev_may_run_without_a_gateway_dsn() -> None:
    assert settings_of()["dsn"] in ("", None)


def test_d03_prod_reads_the_gateway_dsn_and_never_the_system_one() -> None:
    found = settings_of(
        KROKER_PROFILE="prod",
        KROKER_DATA_DSN_GATEWAY=GATEWAY_DSN,
        KROKER_DATA_DSN_SYSTEM=DSN_SYSTEM,
    )
    assert found["dsn"] == GATEWAY_DSN
    assert "kroker_system_login" not in json.dumps(found)


def test_d04_dev_given_only_the_system_dsn_still_has_no_gateway_dsn() -> None:
    found = settings_of(KROKER_DATA_DSN_SYSTEM=DSN_SYSTEM)
    assert found["dsn"] in ("", None), found["dsn"]
    assert "kroker_system_login" not in json.dumps(found)


# --- probes, through Django's test client in a child ---------------------------------------------


def test_p01_the_two_probes_answer_200_with_an_empty_body_and_need_no_credential() -> None:
    got = in_django(
        """
from django.test import Client
client = Client()
out = {}
for probe in ["/healthz", "/readyz"]:
    reply = client.get(probe, HTTP_HOST="localhost")
    out[probe] = [reply.status_code, reply.content.decode()]
print(json.dumps(out))
"""
    )
    for probe in PROBES:
        assert got[probe] == [200, ""], probe


def test_p02_every_other_method_on_a_probe_is_405_with_an_empty_body() -> None:
    got = in_django(
        """
from django.test import Client
client = Client()
out = {}
for probe in ["/healthz", "/readyz"]:
    for method in ["post", "put", "patch", "delete"]:
        reply = getattr(client, method)(probe, HTTP_HOST="localhost")
        out[f"{method} {probe}"] = [reply.status_code, reply.content.decode()]
print(json.dumps(out))
"""
    )
    for probe in PROBES:
        for method in ("post", "put", "patch", "delete"):
            assert got[f"{method} {probe}"] == [405, ""], (method, probe)


def test_p03_an_unknown_path_is_404_with_no_detail() -> None:
    status, body = in_django(
        """
from django.test import Client
reply = Client().get("/t403-no-such-route", HTTP_HOST="localhost")
print(json.dumps([reply.status_code, reply.content.decode()]))
"""
    )
    assert status == 404
    assert "t403" not in body and "Traceback" not in body


# --- routes: the allowlist and the data-plane operations ------------------------------------------


def documented_routes() -> set[str]:
    document = yaml.safe_load((ROOT / "api" / "data-plane" / "openapi.yaml").read_text("utf-8"))
    return {normal(DATA_PREFIX + route) for route in document.get("paths", {})}


def test_r01_the_urlconf_names_the_two_probes_in_its_outside_the_contract_constant() -> None:
    names = in_django(
        """
import importlib
urls = importlib.import_module("kroker_gateway.urls")
print(json.dumps(sorted(getattr(urls, "OUTSIDE_THE_CONTRACT", None) or [])))
"""
    )
    assert names == sorted(PROBES), names


def test_r02_the_urlconf_serves_only_the_probes_or_data_plane_operations() -> None:
    routes = in_django(
        """
from django.urls import get_resolver

def walk(patterns, prefix=""):
    for pattern in patterns:
        piece = str(pattern.pattern).lstrip("^").rstrip("$")  # a re_path carries anchors
        if hasattr(pattern, "url_patterns"):
            yield from walk(pattern.url_patterns, prefix + piece)
        else:
            yield prefix + piece

print(json.dumps(list(walk(get_resolver().url_patterns))))
"""
    )
    served = {normal(route) for route in routes}
    allowed = {normal(probe) for probe in PROBES} | documented_routes()
    assert {normal(probe) for probe in PROBES} <= served, sorted(served)
    assert served <= allowed, sorted(served - allowed)


# --- problems and entity tags (http.py) ---------------------------------------------------------


def test_h01_problem_is_application_problem_json_that_the_core_problem_dto_accepts() -> None:
    from kroker_api.data_plane.core import Problem

    got = in_django(
        """
from kroker_gateway import http
reply = http.problem(
    412, "stale_if_match", "the If-Match names no current tag",
    title="Precondition Failed", instance="/data/v1/artifacts/a1",
)
print(json.dumps({
    "status": reply.status_code,
    "ctype": reply["Content-Type"],
    "body": json.loads(reply.content),
}))
"""
    )
    assert got["status"] == 412
    assert got["ctype"].startswith("application/problem+json"), got["ctype"]
    body = got["body"]
    assert set(body) == {"type", "title", "status", "detail", "code", "instance"}, body
    assert body["type"] == "about:blank" and body["status"] == 412
    assert body["code"] == "stale_if_match" and body["title"] == "Precondition Failed"
    Problem.model_validate(body)


def test_h02_without_a_title_or_an_instance_the_body_has_neither_key() -> None:
    body = in_django(
        """
from kroker_gateway import http
print(json.dumps(json.loads(http.problem(412, "stale_if_match", "no tag").content)))
"""
    )
    assert set(body) == {"type", "title", "status", "detail", "code"}, body
    assert isinstance(body["title"], str) and body["title"]


def test_h03_an_entity_tag_is_a_strong_quoted_tag_stable_for_equal_bytes() -> None:
    got = in_django(
        """
from kroker_gateway import http
print(json.dumps({
    "tag": http.etag(b"artifact v1"),
    "again": http.etag(b"artifact v1"),
    "other": http.etag(b"artifact v2"),
}))
"""
    )
    tag = got["tag"]
    assert re.fullmatch(r'"[^"\s]+"', tag), tag  # quoted, not weak
    assert not tag.startswith("W/")
    assert got["again"] == tag
    assert got["other"] != tag


PRECONDITION_CHILD = """
from django.test import RequestFactory
from kroker_gateway import http

current = http.etag(b"artifact v1")
rf = RequestFactory()

def failure(reply):
    if reply is None:
        return None
    return [reply.status_code, json.loads(reply.content)["code"]]

out = {
    "match": failure(http.if_match_failed(
        rf.get("/data/v1/artifacts/a1", HTTP_IF_MATCH=current), b"artifact v1")),
    "absent": failure(http.if_match_failed(rf.get("/data/v1/artifacts/a1"), b"artifact v1")),
    "weak": failure(http.if_match_failed(
        rf.get("/data/v1/artifacts/a1", HTTP_IF_MATCH="W/" + current), b"artifact v1")),
    "star": failure(http.if_match_failed(
        rf.get("/data/v1/artifacts/a1", HTTP_IF_MATCH="*"), b"artifact v1")),
    "other": failure(http.if_match_failed(
        rf.get("/data/v1/artifacts/a1", HTTP_IF_MATCH=http.etag(b"artifact v0")), b"artifact v1")),
}
print(json.dumps(out))
"""


def test_h04_a_matching_if_match_passes_and_every_other_If_Match_fails_with_412() -> None:
    got = in_django(PRECONDITION_CHILD)
    assert got["match"] is None, got
    for row in ("absent", "weak", "star", "other"):
        assert got[row] == [412, "stale_if_match"], (row, got[row])


NOT_MODIFIED_CHILD = """
from django.test import RequestFactory
from kroker_gateway import http

current = http.etag(b"artifact v1")
rf = RequestFactory()
hit = http.not_modified(rf.get("/data/v1/artifacts/a1", HTTP_IF_NONE_MATCH=current), b"artifact v1")
absent = http.not_modified(rf.get("/data/v1/artifacts/a1"), b"artifact v1")
other = http.not_modified(
    rf.get("/data/v1/artifacts/a1", HTTP_IF_NONE_MATCH=http.etag(b"artifact v0")), b"artifact v1")
print(json.dumps({
    "current": current,
    "hit": None if hit is None else [hit.status_code, hit.get("ETag")],
    "absent": absent,
    "other": other,
}))
"""


def test_h05_if_none_match_naming_the_current_tag_answers_304_with_the_tag() -> None:
    got = in_django(NOT_MODIFIED_CHILD)
    assert got["hit"] == [304, got["current"]], got
    assert got["absent"] is None and got["other"] is None, got


# --- image, compose, the issued pair, the deploy scripts ----------------------------------------


def test_k01_the_dockerfile_gateway_stage_syncs_the_server_extra_as_uid_10002_on_8001() -> None:
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    match = re.search(r"^FROM \S+ AS gateway$", text, re.M)
    assert match, "no `FROM ... AS gateway` stage"
    stage = re.split(r"^FROM ", text[match.end() :], maxsplit=1, flags=re.M)[0]
    sync = re.search(r"^RUN .*uv sync.*$", stage, re.M)
    assert sync, "the stage does not sync the dependencies"
    assert "--frozen" in sync.group(0) and "--extra server" in sync.group(0), sync.group(0)
    assert "logfire" in stage, "the stage lacks logfire"
    assert re.search(r"^USER 10002(?::\S+)?$", stage, re.M), "the stage does not run as uid 10002"
    cmd = re.search(r"^CMD \[(.*)\]$", stage, re.M)
    assert cmd, "the gateway stage has no CMD"
    words = re.findall(r'"([^"]*)"', cmd.group(1))
    assert words == [
        "uvicorn",
        "kroker_gateway.asgi:application",
        "--host",
        "0.0.0.0",
        "--port",
        "8001",
    ], words


def test_k02_the_compose_service_is_the_prod_gateway_on_the_internal_network() -> None:
    service = yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text())["services"]
    gateway = service["kroker-gateway"]
    assert gateway["image"] == "ghcr.io/kit-kroker/kroker-gateway:${KROKER_IMAGE_TAG:-latest}"
    assert gateway["build"]["context"] in (".", "./")
    assert gateway["build"]["target"] == "gateway"
    env = gateway.get("environment", {})
    if isinstance(env, list):  # the list form of the same mapping
        env = dict(item.split("=", 1) for item in env)
    assert env.get("KROKER_PROFILE") == "prod", env
    dsn = str(env.get("KROKER_DATA_DSN_GATEWAY", ""))
    assert dsn.startswith("postgresql://kroker_gateway_login@postgres:5432/"), dsn
    for part in (
        "sslmode=verify-full",
        "sslrootcert=/pki/ca.crt",
        "sslcert=/pki/gateway/gateway.crt",
        "sslkey=/pki/gateway/gateway.key",
    ):
        assert part in dsn, part
    assert "KROKER_DATA_DSN_SYSTEM" not in env, "the gateway is given the system DSN"
    assert "pki:/pki:ro" in gateway["volumes"], gateway.get("volumes")
    assert gateway["depends_on"] == {
        "postgres": {"condition": "service_healthy"},
        "postgres-init": {"condition": "service_completed_successfully"},
        "migrate": {"condition": "service_completed_successfully"},
        # the object-store credential (card 2026-12-31): the buckets and the gateway's read-only
        # login must exist before the gateway starts
        "rustfs-init": {"condition": "service_completed_successfully"},
    }, gateway.get("depends_on")
    assert gateway["networks"] == ["kroker-internal"]
    assert "ports" not in gateway
    assert gateway["restart"] == "unless-stopped"
    check = " ".join(map(str, gateway["healthcheck"]["test"]))
    assert "8001/healthz" in check, check


def test_k03_install_and_upgrade_build_the_gateway_wherever_they_build_the_server() -> None:
    for script in ("install.sh", "upgrade.sh"):
        lines = (ROOT / "deploy" / "scripts" / script).read_text(encoding="utf-8").splitlines()
        builds = [line for line in lines if re.search(r"compose build\b", line)]
        server = [line for line in builds if "kroker-server" in line]
        assert server, (script, "no build line names kroker-server")
        for line in server:
            assert "kroker-gateway" in line, (script, line)


def test_k04_install_sh_lists_the_gateway_among_the_long_running_services() -> None:
    text = (ROOT / "deploy" / "scripts" / "install.sh").read_text(encoding="utf-8")
    long_line = re.search(r'^LONG="([^"]*)"', text, re.M)
    assert long_line, "install.sh has no LONG list"
    assert "kroker-gateway" in long_line.group(1).split(), long_line.group(1)


def test_k05_the_authority_writes_the_gateway_pair_and_maps_it_to_its_login() -> None:
    text = (ROOT / "deploy" / "pki" / "issue.sh").read_text(encoding="utf-8")
    assert "gateway" in text, "issue.sh writes no gateway pair"
    assert "kroker_gateway_login" in text, "pg_ident does not map gateway to its login"
    assert "10002" in text, "the gateway key is not owned by uid 10002"
