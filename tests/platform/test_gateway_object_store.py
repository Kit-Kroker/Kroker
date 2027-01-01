"""027 BE-4, the gateway's object-store credential (card 2026-12-31, option A): the static half.

The gateway reads artifact bodies through artifact_store(). In prod it must therefore get the
S3 settings the workers get, on its own read-only RustFS login (kroker_gateway, the policy
kroker-artifacts-ro: s3:GetObject on the artifacts bucket and nothing else there), whose password
install.sh requires. The live half, a body served from RustFS in this configuration, is
tests/kroker_gateway/test_artifacts_object_store.py.

Read files and parse them; nothing runs. Rows, by prefix:
  c  docker-compose.prod.yml, the kroker-gateway service: the S3 environment, the CA bundle, the
     pki mount and the start after rustfs-init. Written RED first (the service named none of it);
     the wiring landed in the same change, so every row passes now, and the chaos rows re-break
     the wiring one line at a time to prove these rows catch it. c08 (the pki mount) was a
     guard from the start.
  g  the rustfs-init one-shot hands the gateway password to logins.sh (guard, passes today).
  i  deploy/scripts/install.sh no longer exempts the gateway password, and the comment above its
     check no longer calls it optional (written RED first; the exemption is gone). i03 is a
     guard: the check still runs over the example's empty names.
  e  .env.prod.example lists KROKER_S3_PASSWORD_GATEWAY= (guard, passes today).
  b  the S3 client rides the image (guards, pass today).

The card asked to verify the gateway extra. Resolution, pinned by b01 and b02: pyproject.toml
has no `gateway` extra at all. The gateway stage of the Dockerfile runs
`uv sync --frozen --no-editable --extra server --extra logfire`, and a uv sync installs the
project's main dependencies with any extra. boto3==1.44.23 is a main dependency (pyproject.toml,
[project].dependencies), in no optional group, so the gateway image carries it without an extra.
Its importers are not exclusive: payload_offload.py imports boto3 too. b03 pins the narrower
fact the artifact store depends on: under sdlc/artifacts, only s3.py imports boto3.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker-compose.prod.yml"
INSTALL = ROOT / "deploy" / "scripts" / "install.sh"
EXAMPLE = ROOT / ".env.prod.example"
PYPROJECT = ROOT / "pyproject.toml"
DOCKERFILE = ROOT / "Dockerfile"
ARTIFACTS = ROOT / "src" / "sdlc" / "artifacts"

GATEWAY_ENV = (
    ("c01", "SDLC_ARTIFACT_BACKEND", "s3"),
    ("c02", "SDLC_S3_ENDPOINT", "https://rustfs:9000"),
    ("c03", "SDLC_S3_BUCKET", "artifacts"),
    ("c04", "SDLC_S3_ACCESS_KEY", "kroker_gateway"),
    ("c05", "SDLC_S3_SECRET_KEY", "${KROKER_S3_PASSWORD_GATEWAY}"),
    ("c06", "AWS_CA_BUNDLE", "/pki/ca.crt"),
)


def _services() -> dict[str, Any]:
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]


def _gateway() -> dict[str, Any]:
    return _services()["kroker-gateway"]


# --- c: the kroker-gateway service of the prod compose ------------------------------------------


@pytest.mark.parametrize(("row", "name", "value"), GATEWAY_ENV, ids=[r[0] for r in GATEWAY_ENV])
def test_c0x_the_gateway_service_declares_its_object_store_setting(
    row: str, name: str, value: str
) -> None:
    env = _gateway().get("environment")
    assert isinstance(env, dict), f"{row}: the gateway's environment is not a mapping"
    assert name in env, f"{row}: the kroker-gateway service names no {name}"
    assert env[name] == value, f"{row}: {name} is {env[name]!r}, not {value!r}"


def test_c07_the_gateway_starts_after_rustfs_init_has_made_its_logins() -> None:
    depends = _gateway().get("depends_on")
    assert isinstance(depends, dict), "the gateway declares no depends_on mapping"
    assert depends.get("rustfs-init") == {"condition": "service_completed_successfully"}


def test_c08_the_gateway_mounts_the_pki_volume_read_only() -> None:
    assert "pki:/pki:ro" in _gateway().get("volumes", [])


# --- g: the one-shot that makes the logins -----------------------------------------------------


def test_g01_the_rustfs_init_one_shot_is_handed_the_gateway_password() -> None:
    env = _services()["rustfs-init"]["environment"]
    assert re.search(r"\$\{KROKER_S3_PASSWORD_GATEWAY", env.get("KROKER_S3_PASSWORD_GATEWAY", ""))


# --- i: install.sh requires the gateway password -----------------------------------------------


def test_i01_install_sh_exempts_nothing_that_mentions_the_gateway_password() -> None:
    offenders = [
        line
        for line in INSTALL.read_text(encoding="utf-8").splitlines()
        if "KROKER_S3_PASSWORD_GATEWAY" in line and "continue" in line
    ]
    assert offenders == [], f"install.sh still skips the gateway password: {offenders}"


def test_i02_the_comment_above_the_check_does_not_call_the_gateway_password_optional() -> None:
    lines = INSTALL.read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("REFERENCED="))
    block: list[str] = []
    for line in reversed(lines[:start]):
        if not line.startswith("#"):
            break
        block.insert(0, line)
    assert block, "no comment block above the REFERENCED= line"
    assert "optional" not in " ".join(block), "\n".join(block)


def test_i03_the_check_still_runs_over_the_empty_names_of_the_example() -> None:
    text = INSTALL.read_text(encoding="utf-8")
    assert re.search(r"for name in \$\(grep -E '\^\[A-Z\]\[A-Z0-9_\]\*=\$' \"\$EXAMPLE\"", text)


# --- e: the example file ------------------------------------------------------------------------


def test_e01_the_example_lists_the_gateway_password_empty() -> None:
    assert re.search(r"^KROKER_S3_PASSWORD_GATEWAY=$", EXAMPLE.read_text(encoding="utf-8"), re.M)


# --- b: the S3 client rides the image ----------------------------------------------------------


def test_b01_boto3_is_a_main_dependency_and_in_no_optional_group() -> None:
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]
    assert "boto3==1.44.23" in project["dependencies"]
    for group, deps in project.get("optional-dependencies", {}).items():
        assert not any(dep.startswith("boto3") for dep in deps), group


def test_b02_the_gateway_stage_syncs_the_project_with_its_server_extra() -> None:
    text = DOCKERFILE.read_text(encoding="utf-8")
    stage = text.split("FROM base AS gateway", 1)[1].split("\nFROM ", 1)[0]
    sync = next(line for line in stage.splitlines() if "uv sync" in line)
    assert "--extra server" in sync, sync
    assert "--no-install-package" not in sync, sync


def test_b03_under_sdlc_artifacts_only_s3_py_imports_boto3() -> None:
    importers = sorted(
        path.name
        for path in ARTIFACTS.rglob("*.py")
        if re.search(r"^\s*(import boto3|from boto3)\b", path.read_text(encoding="utf-8"), re.M)
    )
    assert importers == ["s3.py"], importers
