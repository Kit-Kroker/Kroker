"""Fixtures of the sandbox tier tests (027 T205): the built image and the cleanup of what a row
made."""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
from collections.abc import Iterator

import pytest

from sdlc.sandbox.container import KATA_SHIM_BINARY, SYSBOX_RUNTIME
from sdlc.sandbox.microvm import kata_runtime
from sdlc.sandbox.policy import Egress
from tests.sandbox.egress_stack import compose, free_subnet, proxy_image
from tests.sandbox.engine import (
    ROOT,
    SANDBOX_IMAGE,
    WORKER_IMAGE,
    _daemon_answers,
    _runsc_registered,
)


@pytest.fixture
def needs_engine() -> None:
    """Skips, at setup, where no engine answers: nothing asks the engine at collection."""
    if not _daemon_answers():
        pytest.skip("needs docker on PATH and a running daemon")


@pytest.fixture
def needs_gvisor() -> None:
    if not _runsc_registered():
        pytest.skip("the engine does not offer runsc (gVisor)")


@pytest.fixture(scope="module")
def sandbox_image() -> Iterator[str]:
    """The Dockerfile's ``sandbox`` target, built once per module; its tag."""
    built = subprocess.run(
        ["docker", "build", "--target", "sandbox", "-t", SANDBOX_IMAGE, str(ROOT)],
        capture_output=True,
        text=True,
        check=False,
    )
    if built.returncode != 0:
        pytest.fail(f"the sandbox target did not build:\n{built.stderr[-3000:]}")
    yield SANDBOX_IMAGE


def _engine_runtimes() -> list[str]:
    """The names the engine lists, read once; nothing where no daemon answers."""
    asked = subprocess.run(
        ["docker", "info", "--format", "{{json .Runtimes}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    return sorted(json.loads(asked.stdout)) if asked.returncode == 0 else []


@pytest.fixture
def needs_kata() -> None:
    """Skip where the engine neither lists a Kata runtime nor has the containerd shim on PATH."""
    if not (kata_runtime(_engine_runtimes()) or shutil.which(KATA_SHIM_BINARY)):
        pytest.skip("the engine offers no Kata runtime")


@pytest.fixture
def needs_sysbox() -> None:
    if SYSBOX_RUNTIME not in _engine_runtimes():
        pytest.skip(f"the engine does not offer {SYSBOX_RUNTIME}")


@pytest.fixture
def unique_id() -> str:
    """A sandbox id of this row's own, so two runs never share a sandbox."""
    return f"row_{secrets.token_hex(5)}"


@pytest.fixture
def no_leftover_sandboxes() -> Iterator[list[str]]:
    """Container names the test created; each is removed at the end, however the test ended."""
    names: list[str] = []
    yield names
    for name in names:
        # volumes too: an image that declares a VOLUME leaves one otherwise (027 T207 measured)
        subprocess.run(
            ["docker", "rm", "--force", "--volumes", name], capture_output=True, check=False
        )


@pytest.fixture(scope="module")
def worker_image() -> Iterator[str]:
    """The Dockerfile's ``runtime`` target, built once per module; its tag."""
    built = subprocess.run(
        ["docker", "build", "--target", "runtime", "-t", WORKER_IMAGE, str(ROOT)],
        capture_output=True,
        text=True,
        check=False,
    )
    if built.returncode != 0:
        pytest.fail(f"the worker image did not build:\n{built.stderr[-3000:]}")
    yield WORKER_IMAGE


@pytest.fixture(scope="module")
def egress_stack() -> Iterator[Egress]:
    if subprocess.run(["docker", "info"], capture_output=True).returncode != 0:
        pytest.skip("needs docker on PATH and a running daemon")
    if subprocess.run(["docker", "compose", "version"], capture_output=True).returncode != 0:
        pytest.skip("needs the engine's compose")
    # Not a name that starts with "kroker": the engine names a network after its project unless the
    # project's first label is the network's, and a stack's own door is called kroker-egress.
    project = f"egress-test-{os.getpid()}"
    subnet = free_subnet()
    # The engine names the network after the project (`<project>_kroker-sandbox`); a stack whose
    # project is kroker-prod gets `kroker-prod_kroker-sandbox`, the worker's default.
    rules = Egress(network=f"{project}_kroker-sandbox", address=str(subnet.network_address + 2))
    image = proxy_image(f"t208-{os.getpid()}")
    env = {
        **os.environ,
        "KROKER_IMAGE_TAG": f"t208-{os.getpid()}",
        "KROKER_SANDBOX_SUBNET": str(subnet),
        "KROKER_SANDBOX_EGRESS_ADDRESS": rules.address,
    }
    argv = compose(project)
    down = [*argv, "down", "--remove-orphans"]
    try:
        # the image is this tree's: built through the compose file's own stanza
        built = subprocess.run(
            [*argv, "build", "--quiet", "sandbox-egress"],
            capture_output=True,
            text=True,
            env=env,
            timeout=1200,
        )
        if built.returncode != 0:
            pytest.fail(
                "the egress proxy's image did not build from the tree:\n"
                f"{(built.stderr + built.stdout)[-3000:]}"
            )
        brought = subprocess.run(
            [
                *argv,
                "up",
                "-d",
                "--no-build",
                "--pull",
                "never",
                "--no-deps",
                "sandbox-egress",
            ],
            capture_output=True,
            text=True,
            env=env,
            timeout=600,
        )
        if brought.returncode != 0:
            pytest.fail(
                "the egress proxy did not come up through the compose file:\n"
                f"{brought.stderr[-3000:]}"
            )
        yield rules
    finally:  # also on the way out of a failed start (the review of round 1)
        subprocess.run(down, capture_output=True, text=True, env=env, timeout=180)
        subprocess.run(["docker", "image", "rm", "-f", image], capture_output=True, text=True)
