"""The published text: spec 027, FR-CHT-012, FR-DEC-045, FR-CHT-004 and FR-PLT-003.

The bodies of the three ingest ``published_*`` writes (``contracts/data-plane-ingest-gateway.md``,
research R-15): a chat message, a proposed card and a proposal. Each is text a workflow chose
to publish -- at most 4,000 characters per field -- and none of it is customer content: source,
diffs, test output, artifact bodies, prompts and completions are linked as references, read
through the data-plane gateway. A proposal's change is a definition change by reference, applied
through the draft path (FR-DEC-045, FR-DEC-021); a card's payload hash is what a confirm binds
to (FR-CHT-004).

Every model is frozen and closed, so a key it does not declare -- ``diff`` among them -- is
refused, by ``ValidationError`` and by nothing else.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from sdlc.contracts.principals import Principal

__all__ = ["CardAction", "ProposedCard", "PublishedMessage", "PublishedProposal"]

_MODEL = ConfigDict(frozen=True, extra="forbid")
_TEXT_BOUND = 4000
# Bounded text (FR-CHT-012): a string, exactly -- pydantic's lax `str` takes bytes -- of at most
# 4,000 code points, and not blank. `max_length` counts code points, so 4,000 astral characters
# fit; a trailing line break is a character like any other.
_TEXT = Annotated[str, Field(strict=True, max_length=_TEXT_BOUND, pattern=r"(?s).*\S.*")]
_TOKEN = Annotated[str, Field(strict=True, pattern=r"^[a-z][a-z0-9_]*$")]
_ID = Annotated[str, Field(strict=True, pattern=r"^\S+$")]
# An artifact id: the `art_` the conventions give it, and no whitespace anywhere -- an id that
# ends in a line break is not an id. Written as `^art_\S*$` because the pattern engine takes no
# look-ahead; it is `^(?=art_)\S+$` term for term.
_ARTIFACT_ID = Annotated[str, Field(strict=True, pattern=r"^art_\S*$")]
_PAYLOAD_HASH = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]


class CardAction(BaseModel):
    """A proposed card's typed action: its kind, and its arguments.

    ``kind`` is a token and an open one -- the gateway row says "typed action" and names no
    list; ``arguments`` maps a token to a bounded text.
    """

    model_config = _MODEL

    kind: _TOKEN
    # Closed on the wire too: the engine writes a mapping whose key carries a pattern as
    # `patternProperties` and says nothing of the other keys, where the door refuses them.
    arguments: dict[_TOKEN, _TEXT] = Field(
        default={}, json_schema_extra={"additionalProperties": False}
    )


class PublishedMessage(BaseModel):
    """A chat message published on behalf of a run (FR-CHT-012).

    The thread is the path's, so no field carries it. An artifact id IS the reference: the
    client reads it through the data-plane gateway.
    """

    model_config = _MODEL

    kind: Literal["kroker", "agent"]
    principal: Principal
    text: _TEXT
    artifact_ids: tuple[_ARTIFACT_ID, ...] = ()


class ProposedCard(BaseModel):
    """A card proposed on a thread (FR-CHT-004).

    ``payload_hash`` is the hash of the exact proposed content the first confirm binds to.
    """

    model_config = _MODEL

    action: CardAction
    rows: tuple[_TEXT, ...]
    payload_hash: _PAYLOAD_HASH


class PublishedProposal(BaseModel):
    """A retro pass's proposal: now, proposed, why, and the change by reference (FR-DEC-045)."""

    model_config = _MODEL

    now: _TEXT
    proposed: _TEXT
    why: _TEXT
    definition_change: _ID
