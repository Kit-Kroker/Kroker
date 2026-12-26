"""A runtime that remembers, for the rows of a code task's sandbox (027 T209).

It answers the protocol a task's sandbox needs and does nothing else: every call is a tuple on
``calls``, a tree put in is a tree got out, and ``spawn`` refuses, because a row that needs a
process inside patches the spawn where it happens (``sdlc.sandbox.container``).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import IO, Any

from sdlc.sandbox.runtime import ExecResult, Sandbox, SandboxSpec, SandboxTier


class FakeRuntime:
    """The task-sandbox protocol, with a memory."""

    def __init__(
        self,
        *,
        tier: SandboxTier = SandboxTier.CONTAINER,
        isolation: str = "fake (a row)",
        made: str = "created",
    ) -> None:
        self.tier = tier
        self.isolation = isolation
        self.made = made
        self.calls: list[tuple[Any, ...]] = []
        self.spec: SandboxSpec | None = None
        self.tree: bytes = b""

    def verbs(self) -> list[Any]:
        return [call[0] for call in self.calls]

    def available(self) -> None:
        self.calls.append(("available",))

    def ensure(self, spec: SandboxSpec) -> Sandbox:
        self.spec = spec
        self.calls.append(("ensure", spec))
        return Sandbox(spec.sandbox_id, self.tier, self.isolation)

    def exec(
        self,
        sandbox: Sandbox,
        command: Sequence[str],
        *,
        timeout_s: float | None = None,
        workdir: str | None = None,
    ) -> ExecResult:
        self.calls.append(("exec", tuple(command), workdir))
        return ExecResult(0, "", "", 0)

    def stop(self, sandbox: Sandbox) -> None:
        self.calls.append(("stop", sandbox.sandbox_id))

    def put_tree(self, sandbox: Sandbox, tree: IO[bytes] | bytes, path: str) -> None:
        del sandbox
        data = tree if isinstance(tree, bytes) else tree.read()
        assert isinstance(data, bytes)
        self.calls.append(("put_tree", data, path))
        self.tree = data

    def get_tree(self, sandbox: Sandbox, path: str) -> bytes:
        del sandbox
        self.calls.append(("get_tree", path))
        return self.tree

    async def spawn(
        self,
        sandbox: Sandbox,
        command: Sequence[str],
        *,
        timeout_s: float | None = None,
        workdir: str | None = None,
    ) -> Any:
        self.calls.append(("spawn", tuple(command), timeout_s, workdir))
        raise AssertionError("the fake runtime spawns nothing; patch the spawn where it happens")

    def how_made(self, sandbox_id: str) -> str:
        self.calls.append(("how_made", sandbox_id))
        return self.made
