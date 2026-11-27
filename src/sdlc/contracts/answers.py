"""The answer reply: spec 027, CR-03.

What a run answers a :class:`~sdlc.contracts.signals.Decide` with, synchronously. The first
answer wins and every later one is recorded as late; the caller learns at once which
happened and who won -- no optimistic success (FR-DEC-006). The run decides; this is the
shape of what it says.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from sdlc.contracts.principals import Principal

__all__ = ["AnswerResult"]


class AnswerResult(BaseModel):
    """``won`` or ``late``, and the winning principal: the caller, or whoever was first."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    result: Literal["won", "late"]
    winner: Principal
