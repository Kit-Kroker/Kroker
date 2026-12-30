"""Structured pending-decision types (E-6).

Workflow-side source of truth for what a human owes a decision on. Pure
pydantic so it imports inside the Temporal workflow sandbox
(``workflow.unsafe.imports_passed_through``): no agents, no I/O, no
``temporalio``. The interface/adapter layer (``sdlc.channels``) renders these;
it never reaches into workflow internals.

All four variants collapse to just two FR-302 signals on reply:
``clarify`` -> ``answer_question``; every gate variant -> ``submit_gate_decision``.
"""

from __future__ import annotations

import base64
import re
from datetime import datetime
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, Field

from .contracts import ids
from .contracts.queries import OfferedAnswer, PendingDecisions
from .core.models import (
    gate_key,
)
from .gate import CheckResult

if TYPE_CHECKING:
    from .stages.clarify.models import OpenQuestion


class ClarifyPending(BaseModel):
    """An open clarify question awaiting a human answer -> answer_question."""

    kind: Literal["clarify"] = "clarify"
    key: str  # the question id
    question: str
    why_it_matters: str
    suggested_answer: str | None = None
    opened_at: datetime | None = None
    # The run this item BELONGS to, when the hosting workflow is a child
    # (E-88 §6). The renderer groups by it and falls back to the handle id.
    # A field rather than a parse of the workflow-id prefix: the prefix is a
    # fact about ids, not a contract for display.
    parent_run_id: str | None = None


class StageGatePending(BaseModel):
    """An architecture/planning gate awaiting a decision -> submit_gate_decision."""

    kind: Literal["stage_gate"] = "stage_gate"
    key: str  # gate_key(gate, round)
    gate: str
    round: int
    spec_summary: str
    opened_at: datetime | None = None
    parent_run_id: str | None = None


class TaskEscalationPending(BaseModel):
    """A task the fix loop could not close, escalated to a human."""

    kind: Literal["task_escalation"] = "task_escalation"
    key: str
    gate: str
    round: int
    task_id: str
    analysis: str
    attempts: int
    opened_at: datetime | None = None
    parent_run_id: str | None = None


class MergeGatePending(BaseModel):
    """The merge gate awaiting a decision, carrying the quality-check table."""

    kind: Literal["merge_gate"] = "merge_gate"
    key: str
    gate: str
    round: int
    checks: list[CheckResult] = Field(default_factory=list)
    verdict: str | None = None
    opened_at: datetime | None = None
    parent_run_id: str | None = None


PendingDecision = Annotated[
    ClarifyPending | StageGatePending | TaskEscalationPending | MergeGatePending,
    Field(discriminator="kind"),
]


class GateContext(BaseModel):
    """Optional render context a caller hands to ``_gate``; the gate name
    selects which variant is built from it."""

    spec_summary: str | None = None  # stage gates
    checks: list[CheckResult] = Field(default_factory=list)  # merge gate
    verdict: str | None = None  # merge gate
    analysis: str | None = None  # task escalation
    attempts: int | None = None  # task escalation
    task_id: str | None = None  # task escalation


def clarify_pending(
    open_questions: list[OpenQuestion],
    answered_ids: set[str],
    *,
    opened_at: datetime | None = None,
) -> list[ClarifyPending]:
    """One ClarifyPending per still-unanswered open question."""
    return [
        ClarifyPending(
            key=q.id,
            question=q.question,
            why_it_matters=q.why_it_matters,
            suggested_answer=q.suggested_answer,
            opened_at=opened_at,
        )
        for q in open_questions
        if q.id not in answered_ids
    ]


def gate_pending(
    name: str,
    round: int,
    context: GateContext | None,
    *,
    opened_at: datetime | None = None,
    parent_run_id: str | None = None,
) -> PendingDecision:
    """Build the render variant a gate wait should surface. The gate name is
    the discriminator: 'merge' -> MergeGatePending, 'task:<id>' ->
    TaskEscalationPending, anything else -> StageGatePending."""
    key = gate_key(name, round)
    ctx = context or GateContext()
    if name == "merge":
        return MergeGatePending(
            key=key,
            gate=name,
            round=round,
            checks=ctx.checks,
            verdict=ctx.verdict,
            opened_at=opened_at,
            parent_run_id=parent_run_id,
        )
    if name.startswith("task:"):
        return TaskEscalationPending(
            key=key,
            gate=name,
            round=round,
            task_id=ctx.task_id or name.removeprefix("task:"),
            analysis=ctx.analysis or "",
            attempts=ctx.attempts or 0,
            opened_at=opened_at,
            parent_run_id=parent_run_id,
        )
    return StageGatePending(
        key=key,
        gate=name,
        round=round,
        spec_summary=ctx.spec_summary or "",
        opened_at=opened_at,
        parent_run_id=parent_run_id,
    )


# --- the P7 decision contract (027 T416) -------------------------------------------------------

# gate name to decision kind (core.yaml DecisionKind); any other gate is "gate.<name>"
_GATE_KINDS = {
    "merge": "gate.merge",
    "deploy": "gate.deploy",
    "deploy_failed": "gate.deploy",
    "tool_approval": "tool.escalation",
    "budget": "budget",
    "design.review": "design.review",
}
# the catalogue's default role (spec-decisions.md, P7-OQ-4); "Who decides" is the API's to read
_ROLES = {"clarify": "product_owner", "budget": "owner", "design.review": "designer"}
_LABELS = {
    "clarify": "Question",
    "gate.task": "Tests still failing",
    "tool.escalation": "Needs permission",
    "design.review": "Design review",
    "gate.merge": "Merge",
    "gate.deploy": "Deploy",
    "budget": "Over budget",
}
_TEXT_BOUND = 4000
_KIND = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*")  # contracts.queries
APPROVE, REVISE, REJECT, ANSWER = "approve", "revise", "reject", "answer"
_YES_NO = ("gate.merge", "gate.deploy", "budget", "tool.escalation")


def address_key(pending_key: str) -> str:
    """The pending key as a ``dec_`` id may carry it: engine keys such as ``plan#1`` or
    ``task:T1#1`` are not legal there."""
    return base64.urlsafe_b64encode(pending_key.encode("utf-8")).decode("ascii").rstrip("=")


def decision_kind(pending: PendingDecision) -> str:
    """The catalogue kind of an open decision."""
    if pending.kind == "clarify":
        return "clarify"
    # "task:T1", "repair:2", "detect_escalation:secrets:1": what follows the colon is the instance
    name = pending.gate.partition(":")[0]
    kind = _GATE_KINDS.get(name, f"gate.{name}")
    return kind if _KIND.fullmatch(kind) else "gate.other"


def offered_answers(kind: str) -> list[OfferedAnswer]:
    if kind == "clarify":
        outcomes = [(ANSWER, True)]
    elif kind in _YES_NO:
        outcomes = [(APPROVE, False), (REJECT, False)]
    else:
        outcomes = [(APPROVE, False), (REVISE, True), (REJECT, False)]
    return [OfferedAnswer(outcome=outcome, requires_text=text) for outcome, text in outcomes]


def _bounded(text: str, fallback: str) -> str:
    return (text.strip() or fallback)[:_TEXT_BOUND]


def decision_card(
    pending: PendingDecision, *, workflow_id: str, project_id: str
) -> PendingDecisions:
    """The card of an open decision, as a surface shows it (FR-DEC-020). It never changes while
    it is open, so its version is 1."""
    if pending.opened_at is None:
        raise ValueError(f"the decision {pending.key} was never opened")
    kind = decision_kind(pending)
    label = _LABELS.get(kind, "Review")
    if pending.kind == "clarify":
        lead, facts = pending.question, pending.why_it_matters
    elif pending.kind == "merge_gate":
        lead = pending.verdict or ""
        facts = "\n".join(
            f"{check.name}: {'passed' if check.passed else 'failed'}" for check in pending.checks
        )
    elif pending.kind == "task_escalation":
        lead = pending.analysis
        facts = f"Task {pending.task_id}, {pending.attempts} attempts."
    else:
        lead, facts = pending.spec_summary, f"Gate {pending.gate}, round {pending.round}."
    return PendingDecisions(
        decision_id=ids.encode_decision_id(workflow_id, address_key(pending.key)),
        version=1,
        kind=kind,
        project_id=project_id,
        role=_ROLES.get(kind, "tech_lead"),
        opened_at=pending.opened_at,
        title=label,
        lead=_bounded(lead, label),
        facts=_bounded(facts, "No facts recorded."),
        answers=offered_answers(kind),
    )
