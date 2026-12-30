"""Pure helpers of the code stage: what a contract and a run's denials read as.

Split out of ``step.py`` for the 1000-line ceiling (027 T221), as ``freeze.py`` was:
``step.py`` re-imports them under the same names. No ``ctx`` and no I/O.
"""

from __future__ import annotations

from typing import Any

from ...harness.models import DeferredToolUse, EscalationOutcome, ToolDenial, ToolEscalation


def _contract_stack_directive(contract: Any) -> str:
    """Surface the frozen stack as a standalone, non-negotiable line —
    not just one bullet among the assertions. A coding agent on a
    greenfield (empty) worktree has no existing scaffolding to anchor
    it to the required language/runtime, so the constraint needs to be
    unmissable rather than buried in prose."""
    if not contract or not getattr(contract, "stack", None):
        return ""
    return f"MANDATORY STACK (do not deviate, even when revising): {contract.stack}\n"


def _contract_shell_cmd(commands: list[str] | None, default: str) -> str:
    """Join a contract's test commands into one shell line. Since 029 the
    commands run one by one (`QAInput.commands`); the joined line still
    rides `test_cmd` for an older worker. `default` (a Python toolchain
    command) fills in only when the contract carries none."""
    if not commands:
        return default
    return " && ".join(commands)


def _should_resume_session(qa: Any, resumes: int, max_resumes: int, near_ceiling: bool) -> bool:
    if qa is not None and getattr(qa, "stack_mismatch", False):
        return False
    if near_ceiling:
        return False
    return resumes < max_resumes


def escalations_from_denials(denials: list[ToolDenial]) -> list[ToolEscalation]:
    return [
        ToolEscalation(
            tool=d.tool,
            rule_id=d.rule_id,
            target=d.target,
            outcome=EscalationOutcome.BATCHED,
        )
        for d in denials
        if d.escalation_declined
    ]


def _escalation_summary(task_id: str, title: str, deferred: DeferredToolUse) -> str:
    return (
        f"Task {task_id} ({title}) suspended at {deferred.tool}({deferred.target}): "
        f"matched rule {deferred.rule_id}"
    )
