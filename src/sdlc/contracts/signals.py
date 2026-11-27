"""The engine's signals: spec 027, CR-03 and CR-21.

The eleven signals a run is told from outside (``contracts/data-plane-ingest-gateway.md``,
Engine contracts), as hand-written pydantic v2 models (research R-15): the target shapes,
which the engine migrates to. A signal is a write, and a write has an author, so every model
here carries its :class:`~sdlc.contracts.principals.Principal`.

The models NAME things -- a task, a decision, a session, a version, a claim's fencing value
-- and decide nothing. Who won a decision, whether a fence is stale and what a run does with
a steer are the run's.
"""

from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator

from sdlc.contracts import ids
from sdlc.contracts.principals import Principal

__all__ = [
    "BrainVersionReverted",
    "Cancel",
    "Claim",
    "Decide",
    "Evidence",
    "FencingValue",
    "PullTask",
    "PushTask",
    "Release",
    "ReleaseTask",
    "Revoke",
    "Steer",
]

_MODEL = ConfigDict(frozen=True, extra="forbid")
# Every string is a string, exactly: pydantic's lax `str` takes bytes, and text read out of
# bytes is text that was transformed on the way in.
_STR = Annotated[str, Field(strict=True)]
_ID = Annotated[str, Field(strict=True, pattern=r"^\S+$")]
_TOKEN = Annotated[str, Field(strict=True, pattern=r"^[a-z][a-z0-9_]*$")]
_TEXT = Annotated[str, Field(strict=True, pattern=r"(?s).*\S.*")]
_COMMIT = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")]


def _whole(value: object) -> object:
    """An integer, exactly: never a bool, a float or a string, on either door.

    Pydantic's own ``int`` takes ``True`` and ``"3"`` in Python, and a strict one still takes
    the JSON string ``"3"``; a count that could be spelled three ways is no fence.
    """
    if type(value) is not int:
        raise ValueError("a whole number: an integer, never a bool, a float or a string")
    return value


_Count = Annotated[int, BeforeValidator(_whole), Field(ge=1)]

FencingValue = _Count
"""A claim's fencing value: a whole number from one up, on either door.

Each claim of a task gets a higher one from the board, the one authority that owns claim
state (FR-SWM-006), so that a write naming an old claim is recognised as stale
(FR-GW-007, CR-21). The board mints it; :class:`Claim` carries none.
"""


class Decide(BaseModel):
    """An answer to a pending decision, as the decisions API sends it (CR-03).

    It names the decision and the version it answers (FR-DEC-007); the run stamps the time
    when it accepts the answer, so no time is carried.
    """

    model_config = _MODEL

    decision_id: _STR
    decision_version: _Count
    outcome: _TEXT
    guidance: _TEXT | None = None
    principal: Principal
    channel: _TOKEN

    @field_validator("decision_id")
    @classmethod
    def _an_address_the_codec_accepts(cls, value: str) -> str:
        """A ``dec_`` address, accepted exactly when the codec (T032) accepts it."""
        ids.decode_decision_id(value)
        return value


class Steer(BaseModel):
    """Steer text for a session: a user turn at the next tool boundary (FR-RUN-011)."""

    model_config = _MODEL

    text: _TEXT
    principal: Principal


class Cancel(BaseModel):
    """Cancel the run the signal reaches."""

    model_config = _MODEL

    principal: Principal


class Claim(BaseModel):
    """Ask to claim a task (``board.claim``); the board mints the fencing value."""

    model_config = _MODEL

    task_id: _ID
    principal: Principal


class Release(BaseModel):
    """Release a claim, naming its fencing value (``board.release``)."""

    model_config = _MODEL

    task_id: _ID
    fencing_value: FencingValue
    principal: Principal


class Evidence(BaseModel):
    """Evidence for a claim: the exact commit, and a summary (FR-SWM-008, ``board.evidence``)."""

    model_config = _MODEL

    task_id: _ID
    fencing_value: FencingValue
    commit: _COMMIT
    summary: _TEXT
    principal: Principal


class PullTask(BaseModel):
    """Pull a task to the person's machine: the run locks it and waits (FR-RUN-020)."""

    model_config = _MODEL

    task_id: _ID
    principal: Principal


class PushTask(BaseModel):
    """Push a pulled task back, naming the pull's fencing value (FR-RUN-021, FR-GW-007)."""

    model_config = _MODEL

    task_id: _ID
    fencing_value: FencingValue
    principal: Principal


class ReleaseTask(BaseModel):
    """Release a pulled task, naming the pull's fencing value (FR-RUN-020, FR-GW-007)."""

    model_config = _MODEL

    task_id: _ID
    fencing_value: FencingValue
    principal: Principal


class Revoke(BaseModel):
    """Revoke an agent session: its claims and its push credentials die (FR-GW-008)."""

    model_config = _MODEL

    session_id: _ID
    principal: Principal


class BrainVersionReverted(BaseModel):
    """A Brain version was reverted; the run forgets what it had read of it (FR-BRN-004)."""

    model_config = _MODEL

    version_id: _ID
    principal: Principal
