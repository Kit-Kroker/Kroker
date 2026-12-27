"""A code task's sandbox: what the harness activity needs of the tiers (027 T209; FR-PLT-020).

Every code task runs in a sandbox addressed by a deterministic id, made from the run's id and the
task's (:func:`sdlc.sandbox.runtime.sandbox_id_for`). The harness activity owns the sandbox's life,
for one attempt at a time under :func:`sandbox_lock`:

1. :func:`open_task_sandbox` ensures the sandbox, in-process through the activities themselves
   (``sandbox_create`` on a first attempt, ``sandbox_attach`` on a later one; both are one
   ensure) — created, attached to, or made again: the runtime decides, by comparing what the
   engine says with what the spec asks for;
2. :meth:`TaskSandbox.send_tree` sends the task's tree in, as a tar, and makes it a git
   repository of its own inside;
3. the harness CLI runs inside (:meth:`TaskSandbox.spawn`), its settings, grants and policy
   staged beside the tree (:meth:`TaskSandbox.stage`);
4. :meth:`TaskSandbox.receive_tree` takes the tree back out, over the worker's worktree;
5. :meth:`TaskSandbox.end` ends the sandbox when the attempt succeeded. A failed attempt leaves
   it for the next one, which attaches to it; the run's cleanup and the janitor end the rest.

The worker's worktree stays what everything else reads — git, lint, the diff, merge, the crew. The
``process`` tier (development and tests) runs the task in its worktree itself and copies nothing.
Where the install has not wired the tier a worker is configured with — no image named, or the
``process`` tier for root — a coding task outside ``prod`` runs on the worker, with a warning and
no sandbox on its result (:func:`open_task_sandbox_for_run`); under ``prod`` it is refused by name.
In a tier through an engine the session a harness CLI keeps in its HOME lives only as long as the
container: an attempt resumes the session of the one before it only while the same sandbox lives
(FR-802 is the ``process`` tier's alone under T209)."""

from __future__ import annotations

import asyncio
import io
import logging
import os
import sys
import tarfile
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from sdlc.harness.models import SandboxRecord
from sdlc.profile import PROD, profile
from sdlc.sandbox.engine import HOME, PYTHON_INSIDE, STAGED, WORKSPACE
from sdlc.sandbox.policy import (
    NOT_A_CODE_TASK_TIER,
    SANDBOX_IMAGE_ENV,
    SANDBOX_TIER_ENV,
    SandboxPolicyError,
    sandbox_image,
    worker_runtime,
    worker_runtime_if_any,
)
from sdlc.sandbox.runtime import (
    ENGINE_TIERS,
    Sandbox,
    SandboxBusy,
    SandboxError,
    SandboxNotWired,
    SandboxSpec,
    SandboxTier,
    TaskSandboxRuntime,
    process_user_not_wired,
    sandbox_id_for,
)

PROCESS_IMAGE = "process"
"""What a code task's sandbox of the ``process`` tier names as its image: that tier is made from
none, and a spec still names one."""

LOCKS_ROOT_ENV = "SDLC_SANDBOX_LOCKS"
"""Where the per-sandbox lock files live; under the temp directory unless a test says else."""


@dataclass(frozen=True)
class SandboxTaskInput:
    """What addresses a code task's sandbox: the run's id and the task's, and the environment
    its commands get (what the harness needs today; 027 T215 narrows it to the task's grants)."""

    run_id: str
    task_id: str
    env: Mapping[str, str] = field(default_factory=dict)


_log = logging.getLogger(__name__)


def image_not_wired(tier: SandboxTier) -> SandboxNotWired:
    """The refusal of a code task's sandbox of a tier through an engine while no image is named."""
    return SandboxNotWired(
        "image",
        f"{SANDBOX_IMAGE_ENV} is unset: a sandbox of the {tier.value} tier is made from an "
        "image, and none is named. Name the image the Dockerfile's sandbox target builds, "
        "or, on a developer's machine or in a test, set KROKER_SANDBOX_TIER=process",
    )


def wiring_wanted(tier: SandboxTier) -> SandboxNotWired | None:
    """The wiring a code task's sandbox of ``tier`` wants and this install lacks (027 T209), or
    None where it is there: no image named for a tier through an engine, or the ``process`` tier
    for the user this worker runs as. The two a coding task may fall back from, outside ``prod``;
    the doctor's row asks this too."""
    if tier in ENGINE_TIERS:
        return None if sandbox_image() else image_not_wired(tier)
    if tier is SandboxTier.PROCESS and hasattr(os, "geteuid") and os.geteuid() == 0:
        return process_user_not_wired()
    return None


def task_spec(run_id: str, task_id: str, env: Mapping[str, str], tier: SandboxTier) -> SandboxSpec:
    """What a code task asks of a tier. The ``script`` tier is refused (it is no tier for a code
    task); a tier through an engine is refused by name while no image is named, and the
    ``process`` tier needs none."""
    why = NOT_A_CODE_TASK_TIER.get(tier)
    if why is not None:
        raise SandboxPolicyError(f"{SANDBOX_TIER_ENV}={tier.value}: {why}")
    if tier not in ENGINE_TIERS:  # the process tier is made from no image, whatever is named
        return SandboxSpec(
            sandbox_id=sandbox_id_for(run_id, task_id), image=PROCESS_IMAGE, env=dict(env)
        )
    image = sandbox_image()
    if not image:
        raise image_not_wired(tier)
    return SandboxSpec(sandbox_id=sandbox_id_for(run_id, task_id), image=image, env=dict(env))


def ensure_task_sandbox(
    inp: SandboxTaskInput, runtime: TaskSandboxRuntime
) -> tuple[Sandbox, SandboxRecord]:
    """Make the sandbox if it is absent, attach to it if it is the one this spec asks for, and
    make it again if it is not (the runtime's rule). ``sandbox_create`` and ``sandbox_attach``
    are this."""
    sandbox = runtime.ensure(task_spec(inp.run_id, inp.task_id, inp.env, runtime.tier))
    record = SandboxRecord(
        sandbox_id=sandbox.sandbox_id,
        tier=sandbox.tier.value,
        isolation=sandbox.isolation,
        made=runtime.how_made(sandbox.sandbox_id),
    )
    return sandbox, record


def _locks_root() -> Path:
    default = Path(tempfile.gettempdir()) / "sdlc" / "sandbox-locks"
    return Path(os.environ.get(LOCKS_ROOT_ENV, default))


def _take(fd: int) -> None:
    """An exclusive lock on the open file, without waiting; held until the file is closed."""
    if sys.platform == "win32":
        import msvcrt

        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        return
    import fcntl

    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextmanager
def sandbox_lock(sandbox_id: str) -> Iterator[None]:
    """One attempt of a sandbox at a time, among the workers that share the lock directory
    (``SDLC_SANDBOX_LOCKS``; a worker container's own ``/tmp`` is not shared with its siblings, so
    containers of one host do not arbitrate each other -- review 1, finding 1; the wiring card
    names a shared mount for a prod install): the file is locked for the length of the ``with``,
    and a second taker is refused with :class:`SandboxBusy` instead of waiting. The lock outlives
    neither: closing the file releases it, with a worker that died as with one that finished."""
    root = _locks_root()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(root / f"{sandbox_id}.lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            _take(fd)
        except OSError:
            raise SandboxBusy(
                f"sandbox {sandbox_id!r} has an attempt running, in this worker or in another "
                "on this host: the attempt that holds it ends it, and the run's cleanup stops "
                "what is left"
            ) from None
        yield
    finally:
        os.close(fd)


def _one_file_tar(name: str, content: bytes) -> bytes:
    """A tar of one file, by the name it will have inside."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        info = tarfile.TarInfo(name)
        info.size = len(content)
        info.mode = 0o600
        tar.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


class TaskSandbox:
    """One attempt of a code task in its sandbox: where the CLI runs, how its tree travels, and
    how the attempt ends it."""

    def __init__(
        self,
        runtime: TaskSandboxRuntime,
        sandbox: Sandbox,
        record: SandboxRecord,
        worktree: str | Path,
    ) -> None:
        self._runtime = runtime
        self._sandbox = sandbox
        self.record = record
        self._worktree = Path(worktree)
        self._staged = False
        self._ended = False

    @property
    def sandbox_id(self) -> str:
        return self.record.sandbox_id

    @property
    def tier(self) -> SandboxTier:
        return SandboxTier(self.record.tier)

    @property
    def isolation(self) -> str:
        return self.record.isolation

    @property
    def made(self) -> str:
        return self.record.made

    @property
    def in_engine(self) -> bool:
        """Whether the sandbox is made through an engine (its tree travels); the ``process``
        tier runs the task where the tree already is."""
        return self.tier in ENGINE_TIERS

    @property
    def workspace(self) -> str:
        """Where the harness CLI runs: the tree's place inside a sandbox through an engine, the
        worktree itself in the ``process`` tier."""
        return WORKSPACE if self.in_engine else str(self._worktree)

    @property
    def worktree(self) -> Path:
        """The task's tree as the worker has it: what everything but the harness reads."""
        return self._worktree

    @property
    def home(self) -> str | None:
        """The sandbox user's HOME inside; None where the CLI has the worker's own."""
        return HOME if self.in_engine else None

    @property
    def python(self) -> str:
        """The interpreter the hook module is on, where the hook runs."""
        return PYTHON_INSIDE if self.in_engine else sys.executable

    def stage(self, source: str | Path, name: str) -> str:
        """A file the CLI needs beside its tree (its settings, its grants, the policy), put where
        the agent may not rewrite it, and named by its path there. In the ``process`` tier the
        file stays where it is."""
        if not self.in_engine:
            return str(source)
        if not self._staged:
            self._runtime.exec(self._sandbox, ["mkdir", "-p", "-m", "700", STAGED], workdir=HOME)
            self._staged = True
        content = Path(source).read_bytes()
        self._runtime.put_tree(self._sandbox, _one_file_tar(name, content), STAGED)
        return f"{STAGED}/{name}"

    def send_tree(self) -> None:
        """The task's tree as the worker has it, into the sandbox: the workspace is cleared first
        (an attached sandbox carries nothing of the attempt before), the tree goes in as a tar,
        and is made a git repository with one commit, so the CLIs' git context and the hook's
        rules behave. Nothing to do in the ``process`` tier."""
        if not self.in_engine:
            return
        from sdlc.vcs.worktree import pack_worktree  # it imports the harness; this is later

        self._runtime.exec(
            self._sandbox, ["find", WORKSPACE, "-mindepth", "1", "-delete"], workdir=WORKSPACE
        )
        self._runtime.put_tree(self._sandbox, pack_worktree(self._worktree), WORKSPACE)
        self._runtime.exec(
            self._sandbox,
            [
                "sh",
                "-c",
                "git init -q && git add -A && git -c user.name=sdlc -c "
                "user.email=sdlc@localhost commit -q -m base --allow-empty",
            ],
            workdir=WORKSPACE,
        )

    def receive_tree(self) -> None:
        """What the harness left in the sandbox, over the worker's worktree: every file the
        sandbox has, and nothing it has not (a file deleted inside is gone here too). The
        worktree's own ``.git`` file stays, and the repository the sandbox made of the tree does
        not come out. Nothing to do in the ``process`` tier."""
        if not self.in_engine:
            return
        from sdlc.vcs.worktree import unpack_worktree  # it imports the harness; this is later

        unpack_worktree(self._worktree, self._runtime.get_tree(self._sandbox, WORKSPACE))

    async def spawn(
        self, command: Sequence[str], *, timeout_s: float | None = None
    ) -> asyncio.subprocess.Process:
        """The command started inside the sandbox, in its workspace: an asyncio process whose
        streams are read while it runs. The ``process`` tier spawns on the host, and this is not
        its way."""
        if not self.in_engine:
            raise SandboxError(
                "the process tier runs a code task in its worktree itself and spawns on the "
                f"host; sandbox {self.sandbox_id!r} is of that tier"
            )
        return await self._runtime.spawn(
            self._sandbox, command, timeout_s=timeout_s, workdir=WORKSPACE
        )

    def end(self) -> None:
        """End the sandbox: once, whatever it was made by."""
        if self._ended:
            return
        self._ended = True
        self._runtime.stop(self._sandbox)


def open_task_sandbox(
    run_id: str,
    task_id: str,
    *,
    worktree: str | Path,
    env: Mapping[str, str],
    attempt: int = 1,
) -> TaskSandbox:
    """The task's sandbox for one attempt, ensured in-process through the sandbox activities
    themselves: ``sandbox_create`` on a first attempt and ``sandbox_attach`` on a later one (both
    are one ensure; the record says which it was). The worker's worktree is the one the attempt
    runs against. The caller holds :func:`sandbox_lock` around the attempt."""
    from sdlc.sandbox.activities import sandbox_attach, sandbox_create  # they import this module

    ensure = sandbox_attach if attempt > 1 else sandbox_create
    record = ensure(SandboxTaskInput(run_id=run_id, task_id=task_id, env=env))
    return TaskSandbox(
        worker_runtime(),
        Sandbox(record.sandbox_id, SandboxTier(record.tier), record.isolation),
        record,
        worktree,
    )


def open_task_sandbox_for_run(
    run_id: str,
    task_id: str,
    *,
    worktree: str | Path,
    env: Mapping[str, str],
    attempt: int = 1,
) -> TaskSandbox | None:
    """The task's sandbox for one attempt, or None where this worker has no sandbox tier it can
    use for want of the install's wiring (027 T209, ruled 2026-12-26). Outside the ``prod``
    profile that is exactly two refusals, :class:`SandboxNotWired` by name: no image named for a
    tier through an engine, and the ``process`` tier refusing the user the worker runs as. The
    task then runs on the worker as before the sandbox per task, one WARNING says which wiring
    is missing, and the result carries no sandbox. Under ``prod``, and for every other refusal —
    an engine that does not answer, a sandbox that cannot be made — the task fails with it."""
    try:
        return open_task_sandbox(run_id, task_id, worktree=worktree, env=env, attempt=attempt)
    except SandboxNotWired as wanted:
        if profile() == PROD:
            raise
        _log.warning(
            "code task %r of run %r runs on the worker: this worker has no sandbox tier it can "
            "use (%s); the result carries no sandbox",
            task_id,
            run_id,
            wanted,
        )
        return None


def stop_task_sandbox(run_id: str, task_id: str) -> str | None:
    """End a task's sandbox from outside its activity (the run's cleanup, the janitor). Nothing
    is reached where this process built no runtime; a failure is returned as words, never
    raised: a cleanup that cannot stop a sandbox goes on with its work."""
    runtime = worker_runtime_if_any()
    if runtime is None:
        return None
    try:
        runtime.stop(Sandbox(sandbox_id_for(run_id, task_id), runtime.tier, ""))
    except Exception as error:  # noqa: BLE001 -- a cleanup reports, it does not raise
        return f"sandbox of task {task_id!r}: {error}"
    return None
