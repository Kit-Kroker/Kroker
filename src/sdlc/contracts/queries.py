"""The queries: what a surface READS of a run -- a pending decision's card, and a swarm's state.

Spec 027, CR-01 and CR-02 (``contracts/data-plane-ingest-gateway.md``; research R-15), as
hand-written pydantic v2 models: the target shapes, which the engine migrates to. A query is
a READ, not a write: who reads is the operation's permission, so no model here carries a
principal of its own, and the models DECIDE NOTHING. They name what the run holds: whether
usage is within its bounds, whether a claimant is entitled, which column has which optional
fact and whether a verdict's writer was allowed to write it are the run's.

A decision is read from the run that owns it and never copied into a second store
(FR-DEC-005): :class:`PendingDecisions` is ONE pending decision's card, rendered from the
run's state (FR-DEC-020, FR-DEC-021), and a run's cards are a list of it.
:class:`SwarmState` is the swarm run view's facts (FR-SWM-030 to FR-SWM-037).

Where a source gives a word in UI words alone, the wire spelling is this module's.
``PendingDecisions.role`` is an open token; the four the sources name are ``product_owner``,
``tech_lead``, ``designer`` and ``owner``. ``SwarmState.state`` is an open token too, for the
requirements imply a terminal state no source names; FR-SWM-030's seven are ``running``,
``waiting_on_you``, ``paused_on_a_brain_edit``, ``at_the_merge_gate``,
``waiting_on_the_tech_lead``, ``completed`` and ``merged``. The words a count or a board is
defined over are closed: the criterion's five verdicts, the task board's five columns, a
session's two statuses and its five roles.
"""

from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field, field_validator

from sdlc.contracts import ids
from sdlc.contracts.principals import Principal
from sdlc.contracts.starts import SwarmBounds

__all__ = [
    "CriterionState",
    "OfferedAnswer",
    "PendingDecisions",
    "RosterSession",
    "SwarmState",
    "SwarmUsage",
    "TaskState",
]

_MODEL = ConfigDict(frozen=True, extra="forbid")
# Every string is a string, exactly: pydantic's lax `str` takes bytes, and text read out of
# bytes is text that was transformed on the way in.
_STR = Annotated[str, Field(strict=True)]
_ID = Annotated[str, Field(strict=True, pattern=r"^\S+$")]
_TOKEN = Annotated[str, Field(strict=True, pattern=r"^[a-z][a-z0-9_]*$")]
# A kind of decision: the catalogue is open (FR-X-016), so any dotted token is one.
_DOTTED = Annotated[str, Field(strict=True, pattern=r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$")]
_TEXT = Annotated[str, Field(strict=True, pattern=r"(?s).*\S.*")]
# The card's three texts, each at most 4,000 characters (FR-DEC-021, FR-CHT-012).
_BOUNDED_TEXT = Annotated[str, Field(strict=True, pattern=r"(?s).*\S.*", max_length=4000)]
_BOOL = Annotated[bool, Field(strict=True)]
# A time that names its zone: an age read from a time without one is not a number.
_TIME = Annotated[AwareDatetime, Field(strict=True)]
_COMMIT = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")]
# A used amount, finite: a strict `float` alone keeps infinity and NaN and writes each back
# as null, at both doors.
_COST = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]
# Every list is a list, exactly: never a tuple, a set or a bare string.
_LIST = Field(strict=True)
_AT_LEAST_ONE = Field(strict=True, min_length=1)
# The two solid cells that count towards "n of m criteria verified" (FR-SWM-031).
_VERIFIED = ("verified_by_kroker", "verified_by_person")


def _whole(value: object) -> object:
    """An integer, exactly: never a bool, a float or a string, on either door.

    Pydantic's own ``int`` takes ``True`` and ``"3"`` in Python, and a strict one still takes
    the JSON string ``"3"``; a count or a version that could be spelled three ways is none.
    """
    if type(value) is not int:
        raise ValueError("a whole number: an integer, never a bool, a float or a string")
    return value


_FromOne = Annotated[int, BeforeValidator(_whole), Field(ge=1)]
_FromZero = Annotated[int, BeforeValidator(_whole), Field(ge=0)]


class OfferedAnswer(BaseModel):
    """One answer a card offers, a button: its outcome line, and whether it requires text.

    ``outcome`` is the line the card shows (FR-DEC-020) and the text ``Decide.outcome``
    carries when the answer is chosen (FR-DEC-008). ``requires_text`` is FR-DEC-010: "Revise
    with guidance" and "Send answer" MUST require text.
    """

    model_config = _MODEL

    outcome: _TEXT
    requires_text: _BOOL


class PendingDecisions(BaseModel):
    """One pending decision's card, as the run that owns it gives it to a surface to show.

    The name is the task's, plural; the data is one card's (FR-DEC-020: one lead, facts, one
    outcome line per answer). ``decision_id`` is FR-DEC-005's reference, the run and the
    pending key as one address; :attr:`address` reads it back and is derived, never a second
    field that could disagree. ``version`` is the version the card was rendered from: an
    answer names the version it was shown (FR-DEC-007). ``opened_at`` is the run's own fact;
    the card's age is a surface's arithmetic over it, for an age is stale the moment after it
    is read. ``title``, ``lead`` and ``facts`` are each at most 4,000 characters; customer
    content is linked, never embedded (FR-DEC-021). ``answers`` may be empty: no source says
    a card offers at least one.
    """

    model_config = _MODEL

    decision_id: _STR
    version: _FromOne
    kind: _DOTTED
    project_id: _ID
    role: _TOKEN
    opened_at: _TIME
    title: _BOUNDED_TEXT
    lead: _BOUNDED_TEXT
    facts: _BOUNDED_TEXT
    answers: Annotated[list[OfferedAnswer], _LIST]

    @field_validator("decision_id")
    @classmethod
    def _an_address_the_codec_accepts(cls, value: str) -> str:
        """A ``dec_`` address, accepted exactly when the codec (T032) accepts it."""
        ids.decode_decision_id(value)
        return value

    @property
    def address(self) -> ids.DecisionAddress:
        """The address the id carries: the run, and the pending key inside it (FR-DEC-005)."""
        return ids.decode_decision_id(self.decision_id)


class SwarmUsage(BaseModel):
    """What the swarm has used of its three bounds: dollars, claims and hours (FR-SWM-030).

    ``claims_used`` counts from zero: a swarm at its start has used none. Whether usage is
    within :class:`SwarmState`'s bounds is the run's, not a type's.
    """

    model_config = _MODEL

    budget_usd: _COST
    claims_used: _FromZero
    wall_clock_hours: _COST


class CriterionState(BaseModel):
    """One criterion of the start and its two cells (FR-SWM-031).

    ``agent_says`` is the agent-zone cell, dashed, empty when no agent has said.
    ``kroker`` is the system-zone cell, solid, and a criterion always has exactly one of its
    five words. ``verifier`` is who gave the system-zone verdict, where a principal is named.
    """

    model_config = _MODEL

    text: _TEXT
    agent_says: Literal["done", "working"] | None = None
    kroker: Literal[
        "not_verified_yet",
        "verified_by_kroker",
        "check_failed",
        "undecided",
        "verified_by_person",
    ]
    verifier: Principal | None = None


class RosterSession(BaseModel):
    """One session of the swarm's roster (FR-SWM-032): the roster is per session.

    This is not the start's ``RosterEntry``, a template with no session and no status: a
    session is active or revoked, and "agents active" (FR-SWM-037) counts the active ones.
    """

    model_config = _MODEL

    session_id: _ID
    role: Literal["researcher", "builder", "reviewer", "auditor", "coordinator"]
    model_family: _TOKEN
    status: Literal["active", "revoked"]


class TaskState(BaseModel):
    """One task on the board (FR-SWM-034), in one of the board's five columns.

    ``reopened`` says a rejected task was opened again after the revert. The four optional
    facts are ``None`` where the run holds no such fact for the task; which column has which
    is NOT validated here.
    """

    model_config = _MODEL

    task_id: _ID
    title: _TEXT
    column: Literal[
        "open", "claimed", "evidence_posted", "verified_by_kroker", "rejected_by_kroker"
    ]
    reopened: _BOOL
    claimant: Principal | None = None
    lease_expires_at: _TIME | None = None
    commit: _COMMIT | None = None
    note: _TEXT | None = None


class SwarmState(BaseModel):
    """The swarm run view's facts: its header, its bounds and usage, and its three lists.

    ``criteria`` and ``roster`` have at least one item, as the start's have (FR-SWM-001);
    ``tasks`` may be empty, for a swarm before its first task has a board with none.
    :attr:`criteria_verified` and :attr:`agents_active` are derived, never fields: a figure
    other fields already determine is not written twice.
    """

    model_config = _MODEL

    run_id: _ID
    mode: Literal["swarm"]
    goal: _TEXT
    state: _TOKEN
    bounds: SwarmBounds
    usage: SwarmUsage
    criteria: Annotated[list[CriterionState], _AT_LEAST_ONE]
    roster: Annotated[list[RosterSession], _AT_LEAST_ONE]
    tasks: Annotated[list[TaskState], _LIST]

    @property
    def criteria_verified(self) -> int:
        """How many criteria carry a solid cell: verified by Kroker or by a person."""
        return sum(criterion.kroker in _VERIFIED for criterion in self.criteria)

    @property
    def agents_active(self) -> int:
        """How many of the roster's sessions are active (FR-SWM-037's "agents active")."""
        return sum(session.status == "active" for session in self.roster)
