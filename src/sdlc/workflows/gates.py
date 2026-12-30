"""GateHost -- durable human-in-the-loop gate mechanics (FR-301/302/303).

Extracted from the original monolithic workflow (E-42 D2) so a second workflow can host a gate
without restating "first decision for (gate, round) wins". Duplicating that
rule is the failure shape 2026-07-16-registry-drives-every-role was written
about: an invariant that holds only while two copies happen to agree.

What this owns: policy resolution, (gate, round) identity, the notification
schedule, the timeout decision, and the four HITL handlers. What it does NOT
own: what a workflow *does* with a decided gate. That is three no-op hooks --
the full pipeline workflow emits a RunEvent and retains a memory; TriageWorkflow does
neither, and a base that did either would force this module to import
RunEventKind and the memory activities.

Signals and queries defined here register on every subclass: temporalio
collects them with inspect.getmembers, which walks the MRO
(temporalio/workflow/_definition.py:288). Only @workflow.run must be defined
on the concrete class (_definition.py:128).
"""

from __future__ import annotations

import re
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ApplicationError

with workflow.unsafe.imports_passed_through():
    from .. import pools
    from ..contracts import ids
    from ..contracts.answers import AnswerResult
    from ..contracts.principals import Principal
    from ..contracts.queries import PendingDecisions
    from ..contracts.signals import Decide
    from ..core.models import (
        GateConfig,
        GateDecision,
        GateOutcome,
        GatePolicy,
        GateSettings,
        TimeoutAction,
        gate_key,
    )
    from ..graph.run_view import ACTIVATION, PendingFact, pending_kind
    from ..notify.activities import notify
    from ..notify.contract import NotifyInput, NotifyReason, Results
    from ..notify.schedule import build_schedule
    from ..pending import (
        GateContext,
        PendingDecision,
        address_key,
        decision_card,
        decision_kind,
        gate_pending,
        offered_answers,
    )

# E-9: delivery is best-effort and must never delay a gate. A single attempt:
# the notify activity already attempts every configured route internally, and
# the short schedule_to_start fails fast when no worker registered notify
# rather than hanging the gate forever.
NOTIFY_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(seconds=30),
    schedule_to_start_timeout=timedelta(seconds=5),
    retry_policy=RetryPolicy(maximum_attempts=1),
)


class GateWithdrawnError(Exception):
    """Raised inside _wait_for_decision when the host withdrew its gates.

    023a R15: a host that shuts down (MaintenanceWorkflow.disable) withdraws
    open gates WITHOUT synthesising any decision. The gate coroutine must
    unwind between awaits — cancelling it mid-_notify would cancel an
    activity command that may not be server-acknowledged yet (observed as
    the unsatisfiable `ACTIVITY_UNKNOWN` activation error), so the wait
    itself offers this cooperative exit instead."""


_WHOLE_ID = re.compile(r"\S+")
_SYSTEM = Principal(id="kroker", kind="kroker")


def _winner_of(decision: GateDecision) -> Principal:
    """Who a `GateDecision` says decided."""
    if decision.decided_by != "human":
        return _SYSTEM
    named = decision.reviewer or ""
    return Principal(id=named if _WHOLE_ID.fullmatch(named) else "unknown", kind="person")


def _refused(code: str, message: str) -> ApplicationError:
    return ApplicationError(message, type=code, non_retryable=True)


class GateHost:
    """Mixin. Subclasses must call super().__init__() and define their own
    @workflow.run."""

    def __init__(self) -> None:
        super().__init__()
        self._gate_decisions: dict[str, GateDecision] = {}
        # E-6: structured pending-decision registry, keyed by resolution key
        # (question id, or gate_key(gate, round)). Rendered by sdlc.channels.
        self._pending: dict[str, PendingDecision] = {}
        # E-88 §6: set by a gate host that is a CHILD workflow, so its
        # pending items render under the run they belong to. None on a
        # top-level host, which is every host but the crew.
        self._parent_run_id: str | None = None
        # E-75 §4.3: pending key -> the graph activation that opened it (None
        # outside one). Joined onto _pending, never iterated on its own.
        self._pending_activation: dict[str, str | None] = {}
        # 027 T416: by pending key, who decided it (the first answer wins), the kind of card it
        # was, and the channel of a Decide.
        self._winners: dict[str, Principal] = {}
        self._card_kinds: dict[str, str] = {}
        self._channels: dict[str, str] = {}

    # ------------------------- hooks (no-op) ---------------------------

    def _gates_withdrawn(self) -> bool:
        """True once the host has withdrawn its gates (shutdown). Default
        False everywhere: only a host with a disable path overrides this."""
        return False

    async def _on_gate_awaited(self, name: str, round: int) -> None:
        """A gate has opened and is now waiting on a human."""

    async def _on_gate_decided(
        self,
        name: str,
        round: int,
        policy: GatePolicy,
        decision: GateDecision,
        confidence: float | None = None,
        author_model: str | None = None,
    ) -> None:
        """A gate has been decided, by a human, a policy, or a timeout.

        `confidence` is a PARAMETER, never instance state: gates interleave.
        Wave mode runs _dev_task concurrently (feature.py's asyncio.gather), so
        a second gate opening while this one awaits a human would overwrite a
        stashed value and silently drop RunSummary.gates[].confidence, which
        SC-6's calibration compare reads.

        `author_model` (C7) travels the same way and for the same reason: it
        is half of the calibration bucket key, so a clobbered value would file
        one model's sample under another's evidence.
        """

    async def _on_notified(
        self, gate: str, reason: NotifyReason, notifier: str, delivered: bool, error: str = ""
    ) -> None:
        """One notification route reported its delivery outcome."""

    # -------------------- signals / queries (HITL) ----------------------

    @workflow.signal
    def submit_gate_decision(self, decision: GateDecision) -> None:
        # Idempotent per (gate, round): first decision for a round wins.
        key = gate_key(decision.gate, decision.round)
        if key not in self._gate_decisions:
            decision.decided_at = workflow.now()
            self._gate_decisions[key] = decision
            self._winners.setdefault(key, _winner_of(decision))
        # _pending means "not yet decided" for every variant (E-7).
        self._pending.pop(key, None)
        self._pending_activation.pop(key, None)

    def _decided_key(self, d: Decide) -> str:
        """The pending key `d` addresses in this run, open or decided."""
        address = ids.decode_decision_id(d.decision_id)
        if address.workflow_id == workflow.info().workflow_id:
            for held in (self._pending, self._winners):
                for key in held:
                    if address_key(key) == address.pending_key:
                        return key
        raise _refused("decision_unknown", "this run has no such decision")

    @workflow.update
    def decide(self, d: Decide) -> AnswerResult:
        """Answer a decision and learn at once whether it won (CR-03; FR-DEC-006)."""
        key = self._decided_key(d)
        winner = self._winners.get(key)
        if winner is not None:
            return AnswerResult(result="late", winner=winner)
        pending = self._pending[key]
        self._winners[key] = d.principal
        self._channels[key] = d.channel
        if pending.kind == "clarify":
            self._question_answers.setdefault(key, d.guidance)  # type: ignore[attr-defined]
            self._pending.pop(key, None)
            self._pending_activation.pop(key, None)
        else:
            self.submit_gate_decision(
                GateDecision(
                    gate=pending.gate,
                    round=pending.round,
                    outcome=GateOutcome(d.outcome),
                    decided_by="human",
                    reviewer=d.principal.id,
                    comments=d.guidance,
                    guidance=d.guidance,
                )
            )
        return AnswerResult(result="won", winner=d.principal)

    @decide.validator
    def _validate_decide(self, d: Decide) -> None:
        """A refused answer is no history event. Who may answer is the API's to say; that it is a
        person is checked here too (FR-DEC)."""
        if d.principal.kind != "person":
            raise _refused("not_a_person", "only a person answers a decision")
        key = self._decided_key(d)
        if d.decision_version != 1:
            raise _refused("decision_stale", "the card shown is not the decision's version")
        kind = self._card_kinds.get(key)
        if kind is None:  # decided without ever opening a card: the answer is late anyway
            return
        offered = {a.outcome: a.requires_text for a in offered_answers(kind)}
        if d.outcome not in offered or (offered[d.outcome] and not d.guidance):
            raise _refused("decision_invalid", "the card offers no such answer")

    @workflow.query
    def decision_cards(self) -> list[PendingDecisions]:
        """One card per open decision (contracts.queries)."""
        start = getattr(self, "_start", None)
        cfg = getattr(self, "_cfg", None)
        project = start.project_id if start else getattr(cfg, "project_key", None)
        if not project or not _WHOLE_ID.fullmatch(project):
            project = "default"
        cards = [
            decision_card(p, workflow_id=workflow.info().workflow_id, project_id=project)
            for p in self._pending.values()
        ]
        return sorted(cards, key=lambda card: card.decision_id)

    @workflow.query
    def status(self) -> str:
        return getattr(self, "_status", "starting")

    @workflow.query
    def pending_gate(self) -> str | None:
        s = getattr(self, "_status", "starting")
        return s if s.startswith("awaiting:") else None

    @workflow.query
    def pending_decisions(self) -> list[PendingDecision]:
        """Structured items a human currently owes a decision on (E-6).
        Empty when nothing is awaiting. Rendered by sdlc.channels."""
        return list(self._pending.values())

    # ---------------------------- mechanics -----------------------------

    async def _notify(self, pending, reason, opened_at, deadline) -> None:
        """Fire-and-forget delivery. A transport failure can never block,
        fail, or delay a gate -- but it is reported through _on_notified, not
        swallowed, because a notification that failed to deliver must be
        visible (spec 6, ROADMAP 9.6)."""
        gate = getattr(pending, "gate", None) or pending.key
        # GateHost is also the base of CrewTaskWorkflow, TriageWorkflow,
        # TidyUpWorkflow and AssessmentWorkflow (crew.py:112, triage.py:150,
        # tidyup.py:183, assessment.py:334), none of which has _cfg. getattr
        # is the documented pattern for exactly this -- see the `_status` row
        # in workflows/AGENTS.md, which reads via getattr for the same
        # reason. A host without a config simply sends no link.
        cfg = getattr(self, "_cfg", None)
        project = getattr(cfg, "project_key", None) if cfg else None
        try:
            out: Results = await workflow.execute_activity(
                notify,
                NotifyInput(
                    run_id=workflow.info().workflow_id,
                    pending=pending,
                    reason=reason,
                    opened_at=opened_at,
                    now=workflow.now(),
                    deadline=deadline,
                    project=project,
                ),
                **pools.on_class(NOTIFY_ACT, notify),
            )
        except Exception as e:  # noqa: BLE001
            await self._on_notified(gate, reason, "unresolved", False, str(e)[:200])
            return
        for r in out.results:
            await self._on_notified(gate, reason, r.notifier, r.delivered, (r.error or "")[:200])

    async def _wait_for_decision(self, key, pending, schedule, expires):
        """Wait for the gate's signal, firing each notification as its
        deadline passes. Returns the decision, or None when the gate expired
        undecided. Exits the instant the signal lands, so there is nothing to
        cancel -- the reason this is a loop rather than a detached
        coroutine. A withdrawn gate raises GateWithdrawnError instead: the
        host is shutting down and no decision will ever exist."""
        opened_at = schedule[0][0]

        def settled() -> bool:
            return key in self._gate_decisions or self._gates_withdrawn()

        for at, reason in schedule:
            try:
                await workflow.wait_condition(settled, timeout=at - workflow.now())
            except TimeoutError:
                if reason is NotifyReason.EXPIRE:
                    # 027 T416: the timeout has won before anyone is told, so a Decide that lands
                    # while the notification runs is late. The pending entry stays until the gate
                    # closes: removing it here would move the stall watchdog's timer.
                    self._winners.setdefault(key, _SYSTEM)
                await self._notify(pending, reason, opened_at, expires)
                continue
            if key in self._gate_decisions:
                return self._gate_decisions[key]
            raise GateWithdrawnError(key)
        if expires is None:  # HOLD: wait without a deadline
            await workflow.wait_condition(settled)
            if key in self._gate_decisions:
                return self._gate_decisions[key]
            raise GateWithdrawnError(key)
        return None

    async def _gate(
        self,
        name: str,
        settings: GateSettings,
        auto_decision: GateDecision | None = None,
        round: int = 1,
        context: GateContext | None = None,
        confidence: float | None = None,
        author_model: str | None = None,
        default_policy: GatePolicy | None = None,
    ) -> GateDecision:
        """Durable HITL gate with policy-based auto-approval."""
        gate_cfg = settings.gates.get(
            name, GateConfig(policy=default_policy or settings.default_gate_policy)
        )
        policy = gate_cfg.policy
        key = gate_key(name, round)

        if policy == GatePolicy.OFF:
            decision = GateDecision(
                gate=name, round=round, outcome=GateOutcome.APPROVE, decided_by="policy"
            )
        elif policy == GatePolicy.SOFT and auto_decision and auto_decision.approved:
            decision = auto_decision
        else:
            pending = gate_pending(
                name, round, context, opened_at=workflow.now(), parent_run_id=self._parent_run_id
            )
            self._pending[key] = pending
            self._pending_activation[key] = ACTIVATION.get()
            self._card_kinds[key] = decision_kind(pending)
            self._status = f"awaiting:{name}"
            await self._on_gate_awaited(name, round)
            schedule, expires = build_schedule(
                gate_cfg, settings.gate_timeout_hours, workflow.now()
            )
            try:
                decided = await self._wait_for_decision(key, pending, schedule, expires)
                if decided is not None:
                    decision = decided
                else:
                    # Expired undecided. HOLD never reaches here -- its
                    # schedule has no final deadline, so _wait_for_decision
                    # waits without one.
                    decision = GateDecision(
                        gate=name,
                        round=round,
                        decided_by="timeout",
                        outcome=(
                            GateOutcome.APPROVE
                            if gate_cfg.on_timeout is TimeoutAction.APPROVE
                            else GateOutcome.REJECT
                        ),
                        comments=f"no decision within {settings.gate_timeout_hours}h",
                    )
            finally:
                self._status = "running"
                self._pending.pop(key, None)
                self._pending_activation.pop(key, None)

        # FR-304: every decide path leaves with a timestamp. The human path
        # was already stamped at signal time (submit_gate_decision) — the
        # guard keeps that, more accurate, stamp.
        decision.decided_at = decision.decided_at or workflow.now()
        self._winners.setdefault(key, _winner_of(decision))
        await self._on_gate_decided(name, round, policy, decision, confidence, author_model)
        return decision

    def _pending_facts(self) -> tuple[PendingFact, ...]:
        """E-75 §4.3: every open pending with its attributed activation.
        Iterates _pending (the source of truth), so a stale attribution entry
        can never surface a decision that is no longer owed."""
        return tuple(
            sorted(
                (
                    PendingFact(
                        key=key,
                        activation_id=self._pending_activation.get(key),
                        kind=pending_kind(p.kind),
                    )
                    for key, p in self._pending.items()
                ),
                key=lambda f: f.key,
            )
        )
