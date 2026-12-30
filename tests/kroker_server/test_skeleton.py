"""027 T401 (stage BE-4): the `kroker_server` skeleton. Packaging, profiles, probes, allowlist.

Contract: .workspace/tmp/be4/t401/contract.md. Every row is RED until the `server` extra, the
package, the Dockerfile stage, the compose service and the deploy scripts exist. Django and dmr
are imported inside the rows, so a missing package fails the row that needs it, not the file.

The probes are checked in-process through Django's test client. Profile rules are checked in a
child interpreter per profile: the settings module is chosen once per process, at import.
"""

from __future__ import annotations

import importlib
import importlib.metadata
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
PACKAGE = SRC / "kroker_server"
DMR_PIN = "django-modern-rest==0.17.0"
PROBES = ("/healthz", "/readyz")
CONTROL_PREFIX, INGEST_PREFIX = "/api/v1", "/ingest/v1"
PLACEHOLDER = re.compile(r"<[^>]+>|\{[^}]+\}")


def read_toml(path: Path) -> dict[str, Any]:
    return tomllib.loads(path.read_text(encoding="utf-8"))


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


SETTINGS_CHILD = """
import json
import kroker_server.asgi as asgi  # picks the profile's settings module, as the image runs it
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
    "dmr_keys": sorted(str(key) for key in settings.DMR_SETTINGS),
}))
"""


def settings_of(**env: str) -> dict[str, Any]:
    done = child(SETTINGS_CHILD, **env)
    assert done.returncode == 0, done.stderr[-800:]
    return json.loads(done.stdout.strip().splitlines()[-1])


# --- packaging -----------------------------------------------------------------------------------


def test_p01_the_server_extra_pins_django_modern_rest_exactly_and_dev_includes_it() -> None:
    project = read_toml(ROOT / "pyproject.toml")["project"]
    extras = project["optional-dependencies"]
    server = extras.get("server", [])
    assert DMR_PIN in server, server
    names = {re.split(r"[<>=!~\[; ]", req, maxsplit=1)[0].lower() for req in server}
    assert {"django", "uvicorn"} <= names, names
    included = (
        any(
            re.match(rf"{re.escape(project['name'])}\[[^\]]*\bserver\b", req)
            for req in extras["dev"]
        )
        or DMR_PIN in extras["dev"]
    )
    assert included, "the dev extra must include the server extra"


def test_p02_uv_lock_pins_django_modern_rest_at_0_17_0() -> None:
    lock = read_toml(ROOT / "uv.lock")
    pins = {
        (package["name"], package["version"])
        for package in lock.get("package", [])
        if package["name"] == "django-modern-rest"
    }
    assert pins == {("django-modern-rest", "0.17.0")}, pins


def test_p03_the_installed_django_modern_rest_is_0_17_0() -> None:
    assert importlib.metadata.version("django-modern-rest") == "0.17.0"


def test_p04_the_library_names_the_contract_uses_are_importable() -> None:
    routing = importlib.import_module("dmr.routing")
    controller = importlib.import_module("dmr.controller")
    pydantic = importlib.import_module("dmr.plugins.pydantic")
    settings = importlib.import_module("dmr.settings")
    assert hasattr(routing, "Router")
    assert hasattr(controller, "Controller")
    assert hasattr(pydantic, "PydanticSerializer")
    assert hasattr(settings.Settings, "validate_responses")


def test_p05_the_package_and_its_files_are_in_the_source_tree() -> None:
    for rel in (
        "__init__.py", "asgi.py", "urls.py", "probes.py", "AGENTS.md",
        "settings/__init__.py", "settings/base.py", "settings/dev.py",
        "settings/prod.py", "settings/idp.py",
    ):  # fmt: skip
        assert (PACKAGE / rel).is_file(), rel


# --- profiles and settings, each profile in its own interpreter ----------------------------------


@pytest.mark.parametrize(
    ("env", "module"),
    [
        ({}, "kroker_server.settings.dev"),
        ({"KROKER_PROFILE": "dev"}, "kroker_server.settings.dev"),
        ({"KROKER_PROFILE": "prod"}, "kroker_server.settings.prod"),
        ({"KROKER_PROFILE": "idp"}, "kroker_server.settings.idp"),
    ],
    ids=["unset", "dev", "prod", "idp"],
)
def test_k01_asgi_picks_the_settings_module_of_the_profile(
    env: dict[str, str], module: str
) -> None:
    assert settings_of(**env)["module"] == module


def test_k02_an_unknown_profile_refuses_to_start() -> None:
    done = child("import kroker_server.asgi", KROKER_PROFILE="staging")
    assert done.returncode != 0
    assert "staging" in done.stderr, done.stderr[-800:]


def test_k03_an_explicit_django_settings_module_wins_over_the_profile() -> None:
    done = settings_of(KROKER_PROFILE="prod", DJANGO_SETTINGS_MODULE="kroker_server.settings.idp")
    assert done["module"] == "kroker_server.settings.idp"


@pytest.mark.parametrize(
    ("profile", "validate"),
    [("dev", True), ("prod", False), ("idp", False)],
)
def test_k04_debug_is_off_and_response_validation_follows_the_profile(
    profile: str, validate: bool
) -> None:
    found = settings_of(KROKER_PROFILE=profile)
    assert found["debug"] is False, profile
    assert found["validate"] is validate, profile


def test_k05_prod_allowed_hosts_default_is_the_three_names_and_never_a_wildcard() -> None:
    hosts = settings_of(KROKER_PROFILE="prod")["hosts"]
    assert set(hosts) == {"localhost", "127.0.0.1", "kroker-server"}, hosts
    assert "*" not in hosts


def test_k06_prod_allowed_hosts_come_from_the_environment_comma_separated() -> None:
    hosts = settings_of(KROKER_PROFILE="prod", KROKER_ALLOWED_HOSTS="a.example, b.example")["hosts"]
    assert set(hosts) == {"a.example", "b.example"}, hosts


def test_k07_secret_key_is_the_environment_value_or_random_per_process() -> None:
    assert settings_of(KROKER_SECRET_KEY="t401-secret-key")["secret"] == "t401-secret-key"
    first = settings_of()["secret"]
    second = settings_of()["secret"]
    assert len(first) >= 32 and len(second) >= 32
    assert first != second, "each process must draw its own key"


def test_k08_asgi_application_is_the_django_asgi_handler() -> None:
    assert settings_of()["asgi"] is True


def test_k09_the_dmr_settings_dict_carries_the_validate_responses_key() -> None:
    assert "validate_responses" in settings_of()["dmr_keys"]


# --- probes, in-process through the test client -------------------------------------------------


@pytest.fixture(scope="module")
def client() -> Any:
    import django
    from django.test import Client

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "kroker_server.settings.dev")
    django.setup()
    return Client()


def test_k10_the_two_probes_answer_200_with_an_empty_body_and_need_no_credential(
    client: Any,
) -> None:
    for probe in PROBES:
        reply = client.get(probe, HTTP_HOST="localhost")
        assert reply.status_code == 200, probe
        assert reply.content == b"", probe


def test_k11_every_other_method_on_a_probe_is_405_with_an_empty_body(client: Any) -> None:
    for probe in PROBES:
        for method in ("post", "put", "patch", "delete"):
            reply = getattr(client, method)(probe, HTTP_HOST="localhost")
            assert reply.status_code == 405, (method, probe)
            assert reply.content == b"", (method, probe)


def test_k12_an_unknown_path_is_404_with_no_detail(client: Any) -> None:
    reply = client.get("/t401-no-such-route", HTTP_HOST="localhost")
    assert reply.status_code == 404
    assert b"t401" not in reply.content and b"Traceback" not in reply.content


def test_k13_the_allowlist_constant_in_urls_names_exactly_the_two_probes() -> None:
    urls = importlib.import_module("kroker_server.urls")
    found = [
        name
        for name, value in vars(urls).items()
        if not name.startswith("_")
        and isinstance(value, (tuple, list, set, frozenset))
        and set(value) == set(PROBES)
    ]
    assert found, "urls.py holds no allowlist constant of exactly the two probes"


def normal(route: str) -> str:
    """A route as a template: a Django converter and an OpenAPI parameter are the same slot."""
    return PLACEHOLDER.sub("{}", "/" + route.lstrip("/"))


def served_routes(patterns: Any, prefix: str = "") -> set[str]:
    found: set[str] = set()
    for pattern in patterns:
        # a `re_path` carries its anchors in the pattern's text; a `path` carries none
        route = prefix + str(pattern.pattern).lstrip("^").rstrip("$")
        if hasattr(pattern, "url_patterns"):
            found |= served_routes(pattern.url_patterns, route)
        else:
            found.add(normal(route))
    return found


def documented_routes() -> set[str]:
    routes: set[str] = set()
    for plane, prefix in (("control-plane", CONTROL_PREFIX), ("ingest", INGEST_PREFIX)):
        document = yaml.safe_load((ROOT / "api" / plane / "openapi.yaml").read_text("utf-8"))
        routes |= {normal(prefix + route) for route in document.get("paths", {})}
    return routes


def test_k14_the_urlconf_serves_only_the_probes_or_documented_operations(
    client: Any,
) -> None:
    from django.urls import get_resolver

    served = served_routes(get_resolver().url_patterns)
    allowed = {normal(probe) for probe in PROBES} | documented_routes()
    assert {normal(probe) for probe in PROBES} <= served, sorted(served)
    assert served <= allowed, sorted(served - allowed)


# --- the image, the import contract, the compose service, the deploy scripts --------------------


def test_k15_the_dockerfile_has_a_server_stage_that_runs_uvicorn_on_8000() -> None:
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    match = re.search(r"^FROM \S+ AS server$", text, re.M)
    assert match, "no `FROM ... AS server` stage"
    stage = text[match.end() :]
    stage = re.split(r"^FROM ", stage, maxsplit=1, flags=re.M)[0]
    assert re.search(r"\[server\]|--extra[ =]server", stage), "the stage installs the server extra"
    cmd = re.search(r"^CMD \[(.*)\]$", stage, re.M)
    assert cmd, "the server stage has no CMD"
    words = re.findall(r'"([^"]*)"', cmd.group(1))
    assert words[:2] == ["uvicorn", "kroker_server.asgi:application"], words
    assert words[2:] == ["--host", "0.0.0.0", "--port", "8000"], words


def test_k16_the_import_contract_names_kroker_server_and_its_block_is_live() -> None:
    text = (ROOT / ".importlinter").read_text(encoding="ascii")
    roots = re.search(r"^root_packages =\n((?:    \S+\n)+)", text, re.M)
    assert roots and "    kroker_server" in roots.group(1).splitlines(), (
        "root_packages lacks kroker_server"
    )
    assert re.search(
        r"^\[importlinter:contract:control-plane-does-not-import-content-modules\]$",
        text,
        re.M,
    ), "the control-plane contract is still staged"


def test_k17_the_compose_service_is_the_prod_server_on_the_internal_network() -> None:
    service = yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text())["services"]
    server = service["kroker-server"]
    assert server["image"] == "ghcr.io/kit-kroker/kroker-server:${KROKER_IMAGE_TAG:-latest}"
    assert server["build"]["context"] in (".", "./")
    assert server["build"]["target"] == "server"
    env = server.get("environment", {})
    if isinstance(env, list):  # the list form of the same mapping
        env = dict(item.split("=", 1) for item in env)
    assert env.get("KROKER_PROFILE") == "prod", env
    assert server["networks"] == ["kroker-internal"]
    assert "ports" not in server
    assert server["restart"] == "unless-stopped"
    check = " ".join(map(str, server["healthcheck"]["test"]))
    assert "8000/healthz" in check, check  # a GET on the probe, on the server's own port
    # its credentials are its certificate and the operator's variables: none is written here
    for key in ("KROKER_SECRET_KEY", "KROKER_INGEST_TOKEN", "KROKER_OIDC_CLIENT_SECRET"):
        assert env[key] == f"${{{key}}}", key
    dsn = env["KROKER_CONTROL_DSN"]
    assert "password" not in dsn and "@postgres:5432" in dsn and "sslkey=/pki/server/" in dsn


def test_k18_install_and_upgrade_build_kroker_server_wherever_they_build_temporal() -> None:
    for script in ("install.sh", "upgrade.sh"):
        lines = (ROOT / "deploy" / "scripts" / script).read_text(encoding="utf-8").splitlines()
        builds = [line for line in lines if re.search(r"compose build\b", line)]
        temporal = [line for line in builds if re.search(r"\btemporal\b", line)]
        server = [line for line in builds if "kroker-server" in line]
        assert len(temporal) >= 2, (script, temporal)
        assert len(server) >= len(temporal), (script, server)
