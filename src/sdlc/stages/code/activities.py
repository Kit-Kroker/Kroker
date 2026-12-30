"""Code stage activities (spec A §5)."""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field
from temporalio import activity
from temporalio.exceptions import ApplicationError

from ...artifacts.capture import capture_session
from ...core.models import HarnessKind
from ...harness.base import HarnessRequest, heartbeat_while, provider_env
from ...harness.containment import (
    ContainmentError,
    has_repair_rule,
    load_policy,
    repair_patterns,
)
from ...harness.models import HarnessRunResult, ToolGrant
from ...harness.registry import HARNESSES
from ...observability.logfire_setup import span
from ...sandbox.activities import sandbox_checkpoint, sandbox_restore
from ...sandbox.checkpoint import SandboxCheckpointInput, SandboxRestoreInput
from ...sandbox.runtime import sandbox_id_for
from ...sandbox.task import TaskSandbox, open_task_sandbox_for_run, sandbox_lock
from ...toolchain.adapters import detect
from ...toolchain.lint_scope import LintAutofix, autofix_files, changed_python_files
from ...vcs.checkout import ensure_checkout, push_branch
from ...vcs.git import _git
from ...vcs.models import CheckoutSource

if TYPE_CHECKING:
    from ...crew.activities import CrewTurnInput

_log = logging.getLogger(__name__)


@dataclass
class CodingTaskInput:
    harness: HarnessKind
    prompt: str
    worktree: str
    model: str | None = None
    session_id: str | None = None
    timeout_s: int = 3600
    task_id: str = "task"  # E-38: session artifact naming
    attempt: int = 1
    # E-15/E-16 (FR-703). Flags travel; the YAML is loaded activity-side,
    # because the workflow sandbox cannot read files — same split as the
    # agent registry.
    containment_enabled: bool = False
    containment_policy_path: str | None = None
    containment_strict: bool = False
    # E-17: human decisions about suspended tool calls. Written to a grants
    # file activity-side and read by the hook; empty on a first attempt.
    grants: list[ToolGrant] = field(default_factory=list)
    # C2: this is a REPAIR attempt, which activates `phase: repair` policy
    # rules (the contract's test files). Set by the fix loop, NEVER derived
    # from `attempt` here -- CrewTurnInput hardcodes attempt=1 at both of its
    # construction sites, so an activity-side inference would leave every
    # crew repair attempt silently unfrozen.
    repair: bool = False
    # 027 T209 (FR-PLT-020): the CLI runs in the task's sandbox. The code step
    # sets it for every coding task; a caller that leaves it out runs the CLI on
    # the worker, as before the sandbox per task.
    in_sandbox: bool = False
    # 027 T221: the task branch, for a host that never saw it, and where the commit is pushed
    source: CheckoutSource | None = None


def _resolve_containment(
    harness, inp: CodingTaskInput | CrewTurnInput, req: HarnessRequest | None = None
):
    """Load the policy and compile it into `req`, or fail closed.

    Returns (policy, report) — both None when containment is disabled.
    Every failure path raises: an unpoliced run that BELIEVES it is policed
    is the one outcome worse than no containment at all (ADR-17).
    """
    if not inp.containment_enabled:
        return None, None

    policy = load_policy(inp.containment_policy_path)  # raises: fail closed

    if not harness.containment:
        raise ContainmentError(
            f"containment is enabled but the {harness.kind.value} harness "
            f"cannot enforce any layer; refusing to start an unpoliced run "
            f"(ADR-17). Disable containment or choose another harness."
        )

    if req is None:  # unit-test path: compile a probe
        req = HarnessRequest(prompt=inp.prompt, cwd=inp.worktree)
    report = harness.apply_containment(policy, req, inp.grants)

    if inp.containment_strict and report.rules_unenforceable:
        raise ContainmentError(
            f"containment_strict is set and the {harness.kind.value} harness "
            f"leaves these rules unenforceable: "
            f"{', '.join(report.rules_unenforceable)}"
        )

    if getattr(inp, "repair", False):
        if not has_repair_rule(policy):
            if inp.containment_strict:
                raise ContainmentError(
                    "containment_strict is set and this is a repair attempt, but the "
                    "policy carries no `phase: repair` rule -- the contract's tests "
                    "would be unfrozen while the report claims containment is active."
                )
        else:
            # Vacuity probe: repo-side I/O, so it lives here rather than in
            # apply_containment (adapters are per-CLI compilers; the policy
            # module is pure). A WARNING even under strict -- a vacuous glob
            # set is a layout mismatch, not the asset lying.
            probe = _git(["ls-files", "--", *repair_patterns(policy)], inp.worktree)
            matched = len([x for x in probe.stdout.splitlines() if x.strip()])
            report.freeze_files_matched = matched
            report.freeze_vacuous = matched == 0
    return policy, report


@dataclass
class DriftGlobsInput:
    policy_path: str | None = None


class DriftGlobs(BaseModel):
    fence: list[str] = Field(default_factory=list)
    report: list[str] = Field(default_factory=list)


@activity.defn
async def load_drift_globs(inp: DriftGlobsInput) -> DriftGlobs:
    """Resolve the drift set activity-side.

    The workflow sandbox cannot read files, so the loop cannot load the
    policy itself -- the same split the containment flags already follow.
    Returned split rather than merged because the two halves carry different
    accusations: a fenced path that changed went AROUND a deny rule; a
    report-only path may have been edited legitimately."""
    policy = load_policy(inp.policy_path)
    return DriftGlobs(fence=repair_patterns(policy), report=list(policy.drift_paths))


def _workflow_id() -> str:
    """The id the run is addressed by across its restarts (FR-PLT-026): the workflow's. Outside
    an activity — a row that calls one directly — there is none."""
    try:
        return activity.info().workflow_id or "local"
    except RuntimeError:
        return "local"


def _sandbox_held(run_id: str, inp: CodingTaskInput) -> AbstractContextManager[None]:
    """What a coding task holds for the length of its attempt (027 T209): the lock of its
    sandbox where it has one — one attempt of a sandbox at a time — and nothing where it has
    none."""
    if not inp.in_sandbox:
        return nullcontext()
    return sandbox_lock(sandbox_id_for(run_id, inp.task_id))


@activity.defn
async def run_coding_task(inp: CodingTaskInput) -> HarnessRunResult:
    """Execute claude -p / opencode run inside the task worktree -- in the
    task's sandbox where it has one (027 T209).

    Long-running: heartbeats while the harness streams output so Temporal
    can detect a hung/dead worker and retry elsewhere.
    """
    run_id = _workflow_id()
    with _sandbox_held(run_id, inp):
        return await _coding_task(inp, run_id)


async def _coding_task(inp: CodingTaskInput, run_id: str) -> HarnessRunResult:
    """One attempt of a coding task, from the sandbox (made, attached to, or made again) to the
    checkpoint commit."""
    harness = HARNESSES[inp.harness]
    task_sandbox: TaskSandbox | None = None
    if inp.source is not None:
        try:
            async with heartbeat_while(activity.heartbeat):
                made = await asyncio.to_thread(ensure_checkout, inp.source, inp.worktree)
            inp = replace(inp, worktree=made)
        except ApplicationError as error:
            if error.type != "BranchMissing":
                raise  # a branch origin never got is the checkpoint's to restore (T210)
    restore = SandboxRestoreInput(run_id=run_id, task_id=inp.task_id, worktree=inp.worktree)
    if not os.path.isdir(inp.worktree):
        # A lost host's worktree is re-made from the task's checkpoint (FR-PLT-021).
        async with heartbeat_while(activity.heartbeat):
            await asyncio.to_thread(sandbox_restore, restore)
    if inp.in_sandbox:
        task_sandbox = await asyncio.to_thread(
            open_task_sandbox_for_run,
            run_id,
            inp.task_id,
            worktree=inp.worktree,
            env=provider_env(),
            attempt=inp.attempt,
        )
    req = HarnessRequest(
        prompt=inp.prompt,
        cwd=task_sandbox.workspace if task_sandbox is not None else inp.worktree,
        model=inp.model,
        session_id=inp.session_id,
        timeout_s=inp.timeout_s,
        repair=inp.repair,
        env=provider_env(),
        sandbox=task_sandbox,
    )
    policy, report = _resolve_containment(harness, inp, req)
    if task_sandbox is not None:
        # The tree as the worker has it — with opencode's config, written into it just now —
        # goes in before the CLI starts.
        async with heartbeat_while(activity.heartbeat):
            await asyncio.to_thread(task_sandbox.send_tree)
            # A sandbox that was made now has no session to resume: put the checkpoint's back.
            resumes = inp.attempt > 1 or inp.session_id is not None
            if resumes and task_sandbox.made != "attached":
                await asyncio.to_thread(sandbox_restore, restore)
    with span("harness.run", harness=inp.harness.value, task_id=inp.task_id, attempt=inp.attempt):
        result = await harness.run(req, heartbeat=activity.heartbeat)
    if task_sandbox is not None:
        # and what the CLI left inside comes back over the worktree, before anything reads it
        async with heartbeat_while(activity.heartbeat):
            await asyncio.to_thread(task_sandbox.receive_tree)
    # O2: the beat that covers the post-harness work (transcript capture, lint
    # autofix, the checkpoint commit) — the harness run beats itself, nothing
    # else in the body did, and a lost completion report must be detectable at
    # the 30 s bound, not the 4 h start_to_close.
    async with heartbeat_while(activity.heartbeat):
        result.containment = report
        try:
            result.denials = harness.normalise_denials(result._raw_stdout)
            result.deferred = harness.normalise_deferral(result._raw_stdout)
        except Exception:  # noqa: BLE001
            # Best-effort, exactly like capture_session: losing the RECORD of a
            # denial must never fail a task whose denial was already enforced.
            # A lost deferral simply means no escalation is raised — the call
            # was already suspended by the hook, not allowed.
            _log.warning("denial normalisation failed", exc_info=True)
        # E-38: capture the transcript. Raw stdout rides a PrivateAttr — it
        # exists only inside this activity and is never written unscrubbed.
        # Best-effort: a failure here (incl. running outside an activity context
        # in tests) must never break the coding task itself.
        try:
            session_run = activity.info().workflow_run_id
        except RuntimeError:
            session_run = "local"
        session_run = session_run or "local"  # temporalio types the field as Optional
        with span("session.capture", task_id=inp.task_id, stdout_bytes=len(result._raw_stdout)):
            ref, digest = capture_session(
                harness,
                result._raw_stdout,
                run_id=session_run,
                task_id=inp.task_id,
                attempt=inp.attempt,
            )
            result.session_ref = ref
            result.session_digest = digest
        # 026 FR-011: safe lint autofix rides inside the checkpoint commit, so
        # the fix reaches the task branch and the C2 anchor with no workflow
        # logic. Only this attempt's changed *.py files; on a repair attempt the
        # policy's fenced paths are never touched. A failure is a WARNING: the
        # checkpoint commits unfixed (a checkpoint failure never raises).
        result.lint_autofix = await _autofix_before_checkpoint(inp, policy)
        # Checkpoint commit — the resume point if anything downstream fails.
        add = await asyncio.to_thread(_git, ["add", "-A"], inp.worktree)
        if add.returncode != 0:
            # Surface git's actual diagnostic (e.g. "dubious ownership", a
            # locked index, a corrupt repo) instead of a bare CalledProcessError
            # that loses stderr when Temporal serializes the exception.
            detail = add.stderr.strip() or add.stdout.strip()
            hint = ""
            if "not a git repository" in detail:
                # create_worktree only returns after `git worktree add` succeeds,
                # so `.git` existed when this activity started. The coding agent
                # itself must have deleted/overwritten it (e.g. ran `git init`
                # on a "greenfield" task) — this is agent misbehavior, not a
                # worktree-setup bug.
                hint = (
                    " (the worktree's .git was intact when this task started; "
                    "the coding agent likely deleted or reinitialized it)"
                )
            raise RuntimeError(f"git add failed in {inp.worktree}: {detail}{hint}")
        commit = await asyncio.to_thread(
            _git,
            ["commit", "-m", f"sdlc checkpoint (exit={result.exit_code})", "--allow-empty"],
            inp.worktree,
        )
        if commit.returncode == 0:
            result.commit_sha = (
                await asyncio.to_thread(_git, ["rev-parse", "HEAD"], inp.worktree)
            ).stdout.strip()
        else:
            _log.warning(
                "checkpoint commit failed in %s (exit %s); the C2 test-freeze "
                "anchor will not advance: %s",
                inp.worktree,
                commit.returncode,
                commit.stderr.strip() or commit.stdout.strip(),
            )
        if inp.source is not None:
            await asyncio.to_thread(push_branch, inp.worktree, inp.source.branch)
        result.checkpoint = await asyncio.to_thread(
            sandbox_checkpoint,
            SandboxCheckpointInput(
                run_id=run_id,
                task_id=inp.task_id,
                worktree=inp.worktree,
                harness=inp.harness.value,
                session_id=result.session_id,
                session_ref=result.session_ref,
                attempt=inp.attempt,
                in_sandbox=task_sandbox is not None,
            ),
        )
        if task_sandbox is not None:
            result.sandbox = task_sandbox.record
            if result.exit_code == 0:
                # A failed attempt leaves its sandbox for the next one, which attaches to it
                # and resumes the session in; this one succeeded, and its sandbox ends here.
                await asyncio.to_thread(task_sandbox.end)
    return result


ACTIVITIES = [run_coding_task, load_drift_globs]


async def _autofix_before_checkpoint(inp: CodingTaskInput, policy) -> LintAutofix | None:
    """Run the adapter's safe lint fixes over the attempt's changed *.py
    files (fenced paths dropped on repair attempts). Best-effort by
    construction: every failure path logs WARNING and returns None so the
    checkpoint proceeds — an unfixed attempt meets the per-task lint
    check (T014) and the merge gate, never a raised activity."""
    try:
        fences = repair_patterns(policy) if (inp.repair and policy is not None) else None
        files = changed_python_files(inp.worktree, exclude_globs=fences)
        if not files:
            return None
        adapter = detect(inp.worktree)
        if adapter is None:
            return None
        applied = await autofix_files(adapter, inp.worktree, files, timeout_s=120)
        if applied is None:
            _log.warning(
                "lint autofix command failed in %s; the checkpoint commits unfixed",
                inp.worktree,
            )
        return applied
    except Exception:  # noqa: BLE001
        _log.warning(
            "lint autofix error in %s; the checkpoint commits unfixed",
            inp.worktree,
            exc_info=True,
        )
        return None


__all__ = [
    "ACTIVITIES",
    "CodingTaskInput",
    "DriftGlobs",
    "DriftGlobsInput",
    "_resolve_containment",
    "load_drift_globs",
    "run_coding_task",
]
