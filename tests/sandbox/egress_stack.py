"""027 T208: the egress proxy as the engine rows bring it up.

Built from the tree through the compose file's own stanza, under a tag of this run's own, on a
project and a subnet of their own, so that a stack on the same host (the owner's, or another
row's) is never touched. The fixture that starts it is in ``conftest.py``; the rows that ask a
real sandbox import ``proxy_container`` from here.
"""

from __future__ import annotations

import contextlib
import ipaddress
import random
import subprocess
from pathlib import Path

import pytest
import yaml

from sdlc.sandbox.policy import Egress

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker-compose.prod.yml"
PROXY_REPOSITORY = "ghcr.io/kit-kroker/kroker-sandbox-egress"


def compose(project: str) -> list[str]:
    return ["docker", "compose", "-p", project, "-f", str(COMPOSE)]


def _taken() -> set[ipaddress.IPv4Network]:
    """The IPv4 subnets the engine's networks already use."""
    asked = subprocess.run(["docker", "network", "ls", "-q"], capture_output=True, text=True)
    ids = asked.stdout.split()
    if not ids:
        return set()
    shown = subprocess.run(
        [
            "docker",
            "network",
            "inspect",
            *ids,
            "--format",
            "{{range .IPAM.Config}}{{.Subnet}} {{end}}",
        ],
        capture_output=True,
        text=True,
    )
    found = set()
    for subnet in shown.stdout.split():
        with contextlib.suppress(ValueError):
            found.add(ipaddress.ip_network(subnet))
    return found


def free_subnet() -> ipaddress.IPv4Network:
    """A /24 under 10.x that no network of the engine uses (the review of round 1: a subnet drawn
    at random could clash, and the rows would fail for a reason that is not the tier's)."""
    taken = _taken()
    for _ in range(200):
        subnet = ipaddress.ip_network(
            f"10.{random.randint(200, 250)}.{random.randint(0, 255)}.0/24"
        )
        if not any(subnet.subnet_of(net) or net.subnet_of(subnet) for net in taken):
            return subnet
    pytest.skip("no free subnet under 10.200–250.0.0/16 for the rows' network")


def proxy_image(tag: str) -> str:
    """The proxy's image as the compose names it at this tag: built from the tree, under a tag
    of this run's own, because a stack on this host may run the one `latest` names. The name
    is checked before anything is built or removed under it: a compose that names another image
    is not this row's to touch."""
    named = yaml.safe_load(COMPOSE.read_text())["services"]["sandbox-egress"]["image"]
    image = named.replace("${KROKER_IMAGE_TAG:-latest}", tag)
    assert image.startswith(f"{PROXY_REPOSITORY}:{tag}"), image
    return image


def proxy_container(rules: Egress) -> str:
    asked = subprocess.run(
        [
            "docker",
            "ps",
            "-q",
            "--filter",
            f"label=com.docker.compose.project={rules.network.removesuffix('_kroker-sandbox')}",
        ],
        capture_output=True,
        text=True,
    )
    return asked.stdout.strip()
