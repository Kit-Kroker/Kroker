"""The principal a write is signed by: spec 027, CR-03 and CR-21.

`core.yaml`'s ``Principal`` (`api/control-plane/components/schemas/core/core.yaml`), in
Python, field for field: a decision, a claim, an evidence, an answer or an audit row records
one. Three kinds exist today -- a person, the system, an agent session -- and the kind is an
open enum, so an unknown kind is accepted, as the schema's ``x-open-enum: true`` says. A
JSON-Schema drift test of this model against ``core.yaml`` is approved as a T079 candidate.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

__all__ = ["AgentSessionRef", "OnBehalfOf", "Principal"]

_MODEL = ConfigDict(frozen=True, extra="forbid")
# Every string is a string, exactly: pydantic's lax `str` takes bytes, and text read out of
# bytes is text that was transformed on the way in.
_ID = Annotated[str, Field(strict=True, pattern=r"^\S+$")]
_TOKEN = Annotated[str, Field(strict=True, pattern=r"^[a-z][a-z0-9_]*$")]
_TEXT = Annotated[str, Field(strict=True, pattern=r"(?s).*\S.*")]


class OnBehalfOf(BaseModel):
    """Whose rights an agent session acts with: a person's, or a project's."""

    model_config = _MODEL

    type: Literal["person", "project"]
    id: _ID


class AgentSessionRef(BaseModel):
    """The session part of a principal: its role, and on whose behalf it acts."""

    model_config = _MODEL

    role: Literal["researcher", "builder", "reviewer", "auditor", "coordinator"]
    on_behalf_of: OnBehalfOf


class Principal(BaseModel):
    """Who a write is signed by.

    ``id`` is an opaque prefixed string: ``usr_`` for a person, ``kroker`` for the system,
    ``ses_`` for an agent session. ``agent_session`` is present exactly when the kind is
    ``agent_session``.
    """

    model_config = _MODEL

    id: _ID
    kind: _TOKEN
    display_name: _TEXT | None = None
    agent_session: AgentSessionRef | None = None

    @model_validator(mode="after")
    def _session_exactly_for_an_agent_session(self) -> "Principal":
        """The schema's rule: the session part is present only when the kind says so."""
        if (self.kind == "agent_session") != (self.agent_session is not None):
            raise ValueError("agent_session is present exactly when kind is 'agent_session'")
        return self
