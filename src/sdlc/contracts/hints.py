"""The event hints: spec 027, FR-RT-001 and the control plane's ``EventHint``.

The eight-member union the control plane's schema writes (``EventHint`` in
``api/control-plane/components/schemas/core/core.yaml``), which the ingest ``POST /events`` body
and the SSE stream carry (research R-15): ids and a sequence number only, never content -- the
client refetches what the ids point to. A field holding free text has no place here.

Every member is frozen and closed, and refuses by ``ValidationError``. The union is tagged on
``type`` and is a door, not a reader: an event of a type these eight do not name is refused
here, while a client that reads the stream ignores a type it does not know. An id the schema
gives a pattern carries that pattern and nothing stricter.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, RootModel

__all__ = [
    "EventHint",
    "EventHintRunStarted",
    "EventHintRunOutcomeChanged",
    "EventHintDecisionOpened",
    "EventHintDecisionClosed",
    "EventHintCardProposed",
    "EventHintMessagePosted",
    "EventHintSwarmCountersChanged",
    "EventHintSessionStateChanged",
]

_MODEL = ConfigDict(frozen=True, extra="forbid")
# Every id is a string, exactly: pydantic's lax `str` takes bytes, and text read out of bytes
# is text that was transformed on the way in.
_SEQUENCE = Annotated[int, Field(strict=True, ge=1)]
# The schema writes `type: string` for the run's stable workflow id, and no pattern.
_RUN_ID = Annotated[str, Field(strict=True)]
_PROJECT_ID = Annotated[str, Field(strict=True, pattern=r"^prj_")]
_DECISION_ID = Annotated[str, Field(strict=True, pattern=r"^dec_")]
_THREAD_ID = Annotated[str, Field(strict=True, pattern=r"^cht_")]
_CARD_ID = Annotated[str, Field(strict=True, pattern=r"^crd_")]
_MESSAGE_ID = Annotated[str, Field(strict=True, pattern=r"^msg_")]
_SESSION_ID = Annotated[str, Field(strict=True, pattern=r"^ses_")]


class EventHintRunStarted(BaseModel):
    """A run started."""

    model_config = _MODEL

    type: Literal["run.started"]
    sequence: _SEQUENCE
    project_id: _PROJECT_ID
    run_id: _RUN_ID


class EventHintRunOutcomeChanged(BaseModel):
    """A run's outcome changed."""

    model_config = _MODEL

    type: Literal["run.outcome_changed"]
    sequence: _SEQUENCE
    project_id: _PROJECT_ID
    run_id: _RUN_ID


class EventHintDecisionOpened(BaseModel):
    """A decision opened."""

    model_config = _MODEL

    type: Literal["decision.opened"]
    sequence: _SEQUENCE
    project_id: _PROJECT_ID
    run_id: _RUN_ID
    decision_id: _DECISION_ID


class EventHintDecisionClosed(BaseModel):
    """A decision closed."""

    model_config = _MODEL

    type: Literal["decision.closed"]
    sequence: _SEQUENCE
    project_id: _PROJECT_ID
    run_id: _RUN_ID
    decision_id: _DECISION_ID


class EventHintCardProposed(BaseModel):
    """A card was proposed on a thread."""

    model_config = _MODEL

    type: Literal["card.proposed"]
    sequence: _SEQUENCE
    project_id: _PROJECT_ID
    run_id: _RUN_ID
    thread_id: _THREAD_ID
    card_id: _CARD_ID


class EventHintMessagePosted(BaseModel):
    """A message was posted on a thread."""

    model_config = _MODEL

    type: Literal["message.posted"]
    sequence: _SEQUENCE
    project_id: _PROJECT_ID
    thread_id: _THREAD_ID
    message_id: _MESSAGE_ID
    run_id: _RUN_ID | None = None


class EventHintSwarmCountersChanged(BaseModel):
    """A swarm's counters changed."""

    model_config = _MODEL

    type: Literal["swarm.counters_changed"]
    sequence: _SEQUENCE
    project_id: _PROJECT_ID
    run_id: _RUN_ID


class EventHintSessionStateChanged(BaseModel):
    """A session's state changed."""

    model_config = _MODEL

    type: Literal["session.state_changed"]
    sequence: _SEQUENCE
    project_id: _PROJECT_ID
    session_id: _SESSION_ID
    run_id: _RUN_ID | None = None


class EventHint(
    RootModel[
        Annotated[
            EventHintRunStarted
            | EventHintRunOutcomeChanged
            | EventHintDecisionOpened
            | EventHintDecisionClosed
            | EventHintCardProposed
            | EventHintMessagePosted
            | EventHintSwarmCountersChanged
            | EventHintSessionStateChanged,
            Field(discriminator="type"),
        ]
    ],
):
    """An event hint: the bare object in, the bare object out, its member in ``root``."""

    # Frozen as its members are: what the door returns hashes, and cannot be reassigned.
    model_config = ConfigDict(frozen=True)
