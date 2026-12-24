"""Fixtures of the sandbox tier tests (027 T205): the built image and the cleanup of what a row
made."""

from __future__ import annotations

import subprocess
from collections.abc import Iterator

import pytest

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
