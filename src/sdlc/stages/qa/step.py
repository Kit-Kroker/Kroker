"""QA stage step execution (spec A §3.3).

Executes the qa stage for a dev task: runs the deterministic test suite activity
(or uses a pre-computed QAOutput if provided), generates the clean-context QA prompt
against the frozen contract assertions and diff, executes the QA proposer agent via
ctx.run_role, and returns the resulting QAReport.
"""

from __future__ import annotations

import os
from datetime import timedelta
from typing import Any, cast

from temporalio import workflow
from temporalio.common import RetryPolicy

from ... import pools
from ...agents.loader import model_id
from ...core.context import StageContext, checkout_of
from ...core.models import PipelineConfig, RoleConfig, RoleUsage
from .activities import QAInput, run_test_suite
from .models import QAReport, _how_it_ended
from .prompts import qa_prompt

DEFAULT_TEST_CMD = "pytest -q --maxfail=25"
_TEST_OUTPUT_MAX = 1500
# 029: failed probes ride behind the other feedback, within their own limit.
_DIAGNOSTICS_MAX = 600
_DIAGNOSTIC_LINE_MAX = 200


def _diagnostics_block(qa_raw: Any) -> str:
    """The failed probes of an attempt, marked as diagnostics: they did not
    decide the tests verdict and may be faulty themselves. Empty when none
    failed."""
    failed = [c for c in getattr(qa_raw, "commands", None) or [] if c.is_failed_diagnostic]
    if not failed:
        return ""
    lines = ["Diagnostic probes (they did not decide the tests verdict):"]
    for c in failed:
        lines.append(f"- diagnostic probe failed: {c.command} ({_how_it_ended(c)})")
        tail = c.output[-_DIAGNOSTIC_LINE_MAX:].strip()
        if tail:
            lines.append("  " + tail)
    return "\n".join(lines)[:_DIAGNOSTICS_MAX]


# O2: the 30 s heartbeat replaces the old 60-minute default (see stages/code/acts.py).
O2_HEARTBEAT = timedelta(seconds=30)
_LONG_ACT_HEARTBEAT_MINUTES = int(os.environ.get("SDLC_LONG_ACTIVITY_HEARTBEAT_MINUTES", "0"))
_LONG_ACT_TIMEOUT_HOURS = int(os.environ.get("SDLC_LONG_ACTIVITY_TIMEOUT_HOURS", "4"))
_LONG_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(hours=_LONG_ACT_TIMEOUT_HOURS),
    heartbeat_timeout=O2_HEARTBEAT,
    retry_policy=RetryPolicy(maximum_attempts=2),
)


def _contract_shell_cmd(commands: list[str] | None, default: str) -> str:
    if not commands:
        return default
    return " && ".join(commands)


def _long_act(role_cfg: RoleConfig | None = None) -> workflow.ActivityConfig:
    """LONG_ACT, with a role's own timeout/heartbeat overrides if it has any.

    Defaults are the env-tunable 4h/60m (SDLC_LONG_ACTIVITY_*), matching
    TaskHost's helper byte-for-byte: a fallback path here with different
    defaults would silently change the test-suite timeout budget when P3
    moves the qa_raw computation into this slice.
    """
    if role_cfg is None:
        return _LONG_ACT
    hours = role_cfg.activity_timeout_hours
    minutes = role_cfg.activity_heartbeat_minutes
    if hours is None and minutes is None:
        return _LONG_ACT
    return workflow.ActivityConfig(
        start_to_close_timeout=timedelta(
            hours=hours if hours is not None else _LONG_ACT_TIMEOUT_HOURS
        ),
        heartbeat_timeout=(timedelta(minutes=minutes) if minutes is not None else O2_HEARTBEAT),
        retry_policy=RetryPolicy(maximum_attempts=2),
    )


def _fix_loop_issues(qa: Any, qa_raw: Any, review: Any = None, adversary: Any = None) -> str:
    """Assemble the retry prompt's issue list from BOTH judges.

    The task gate anchors on `qa_raw.tests_failed` — the collector's verdict
    — because an LLM opinion must never overwrite a deterministic signal. The
    retry prompt has to carry that same evidence, or the agent is asked to fix
    something it cannot see: a clean-context QA that judges the diff
    contract-compliant while pytest is red leaves the LLM-side issue list
    empty, and the fix loop then sends `Fix them:\\n- ` with nothing after the
    dash (bench-todo-api-greenfield-1785444047: 8 of 12 attempts burned
    re-confirming the stack directive while the real ModuleNotFoundError was
    never shown). Returns "" when neither judge has anything actionable —
    callers must treat that as a harness fault, not another attempt.

    `adversary` is the optional decorrelated second opinion (spec part 2).
    Its blocking findings join the primary's, because on a split the primary
    approved and contributed nothing -- without the union the retry prompt
    would carry no instruction at all."""
    deterministic: list[str] = []
    if qa_raw.tests_failed:
        if qa_raw.issues:
            deterministic.append(
                "test command failed:\n" + "\n".join(qa_raw.issues)[-_TEST_OUTPUT_MAX:]
            )
        if qa_raw.failing_tests:
            deterministic.append("failing tests: " + ", ".join(qa_raw.failing_tests[:25]))
        if getattr(qa_raw, "stopped_early", False):
            # Without this the agent reads a truncated run as the whole
            # story and starts fixing the one test it was shown. In the P2
            # demonstration that test was unrelated to every task that
            # attacked it, and the tasks' own tests -- sorting after it --
            # never ran at all.
            deterministic.append(
                "NOTE: the test run STOPPED EARLY (-x / --maxfail), so tests "
                "ordered after the failure above did not run. This is a "
                "partial result, not a verdict on your work: the failure "
                "shown may be unrelated to your task, and your own tests may "
                "not have executed. Check whether it is yours before "
                "changing it."
            )
    # 026 T016 (FR-010): the task's own scoped-lint delta, AFTER the test
    # evidence so the deterministic ground truth leads. Findings only, and
    # capped: a wall of 74 findings taught the agent nothing (deveal-lice,
    # 025); 25 lines plus a count is what a fix prompt can act on.
    lint = getattr(qa_raw, "lint", None)
    if lint is not None and getattr(lint, "introduced", None):
        shown = lint.introduced[:25]
        lines = [f"{f.rule} {f.path}: {f.line}" for f in shown]
        hidden = len(lint.introduced) - len(shown)
        if hidden:
            lines.append(f"(+{hidden} more)")
        deterministic.append(
            "lint findings introduced by this task (the merge gate's own check):\n"
            + "\n".join(lines)
        )
    review_issues = [
        f"{f.severity}: {f.assertion} — {f.detail}"
        for r in (review, adversary)
        if r is not None and getattr(r, "blocking_findings", None)
        for f in r.blocking_findings
    ]
    feedback = list(qa.issues or qa.failing_tests) + deterministic + review_issues
    if not feedback:
        # A failed probe alone is no instruction: "" is the fix loop's
        # "no actionable feedback", exactly as before 029.
        return ""
    block = _diagnostics_block(qa_raw)
    return "\n- ".join(feedback) + ("\n" + block if block else "")


async def step(
    ctx: StageContext,
    *,
    cfg: PipelineConfig,
    task: Any,
    contract: Any,
    worktree: str,
    qa_agent: Any,
    qa_raw: QAReport | None = None,
    qa_model: str = "",
    qa_spend: RoleUsage | None = None,
    stat: str = "",
    patch: str = "",
) -> QAReport:
    """Execute clean-context QA analysis against the task diff and test outputs.

    Never calls a gate: QA is a clean-context validator without direct gates.
    """
    if qa_raw is None:
        test_commands = list(getattr(contract, "test_commands", None) or []) if contract else []
        test_cmd = _contract_shell_cmd(test_commands, DEFAULT_TEST_CMD)
        role_cfg = cfg.roles.get(getattr(task, "role", "dev"), cfg.roles.get("dev"))
        # cast: the **pools.on_class splat hides the typed overload from mypy
        # (the activity itself is run_test_suite -> QAReport).
        qa_raw = cast(
            QAReport,
            await workflow.execute_activity(
                run_test_suite,
                # 029: the commands go one by one; the joined line stays for
                # an older worker.
                QAInput(
                    worktree=worktree,
                    test_cmd=test_cmd,
                    commands=test_commands,
                    source=checkout_of(ctx, worktree),
                ),
                **pools.on_class(_long_act(cfg.roles.get("test", role_cfg)), run_test_suite),
            ),
        )

    assertions: list[str] = (
        list(contract.assertions)
        if contract and getattr(contract, "assertions", None)
        else list(getattr(task, "acceptance_criteria", []))
    )

    if not qa_model or not isinstance(qa_model, str):
        rc = cfg.roles.get("qa")
        if rc is not None and isinstance(rc.model, str) and rc.model:
            qa_model = rc.model
        elif hasattr(qa_agent, "model"):
            m = qa_agent.model
            m_name = getattr(m, "model_name", None) or getattr(m, "name", None)
            if isinstance(m_name, str):
                qa_model = m_name
            elif isinstance(m, str):
                # 003/FR-014: strip the provider prefix so the label matches
                # the pre-migration wrapper's concrete-model name (T046).
                qa_model = model_id(m)
            else:
                qa_model = "unknown"
        else:
            qa_model = "unknown"

    if qa_spend is None:
        qa_spend = RoleUsage(role="qa", model=qa_model)

    prompt = qa_prompt(
        assertions,
        # 026 T016 (FR-040): lint is deterministic feedback for the dev's
        # fix loop, carried by the retry prompt — never evidence for a
        # clean-context judge, which would then parrot it as its own
        # finding. The report itself (records, rollup) keeps the field.
        # 029: the judges' evidence; today's JSON unless a probe failed or no
        # contract test ran (plan G4).
        qa_raw.judge_evidence(),
        stat,
        patch,
    )

    role_res = await ctx.run_role(
        cfg,
        "qa",
        qa_model,
        qa_agent,
        prompt,
        into=qa_spend,
    )
    output: QAReport = getattr(role_res, "output", role_res)
    return output
