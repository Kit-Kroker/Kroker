"""The search attributes of the run read model: concept §13.1's thirteen.

Every Kroker workflow upserts these custom search attributes on Temporal advanced visibility
(ADR-31); this module is where their names, types and set-when live, and nothing else. It maps
no type to a Python value type, validates no attribute value and builds no query: those belong
where a value is first written. ``KrokerTitle`` alone is self-hosted only -- a search attribute
is not encrypted by a payload codec, so in hybrid the title lives in the encrypted memo
(FR-HYB-004, P7-OQ-H1). The ``set_when`` texts are the concept's cells, verbatim: they pin the
document, and no code reads them yet.

Pinned by the T037 contract, ``.workspace/tmp/2026-11-27-p7-T037-contract.md``, Parts B and C.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, RootModel, model_validator

__all__ = ["SearchAttribute", "SearchAttributeType", "SearchAttributes", "SEARCH_ATTRIBUTES"]

# The four types the concept writes, in the order of their first appearance.
SearchAttributeType = Literal["Keyword", "KeywordList", "Text", "Int"]

_MODEL = ConfigDict(frozen=True, extra="forbid")
# A string, exactly: pydantic's lax ``str`` takes bytes.
# A flag, exactly: a lax ``bool`` takes "yes".
# The type is a Literal, exact by nature: pydantic refuses a strict flag on one.
_TEXT = Annotated[str, Field(strict=True, min_length=1)]
_FLAG = Annotated[bool, Field(strict=True)]


class SearchAttribute(BaseModel):
    """One attribute: its name, its type, when it is set, and whether it is self-hosted only."""

    model_config = _MODEL

    name: _TEXT
    type: SearchAttributeType
    set_when: _TEXT
    self_hosted_only: _FLAG = False


class SearchAttributes(RootModel[dict[str, SearchAttribute]]):
    """The registry as a model: keyed by name, and held so."""

    model_config = ConfigDict(frozen=True)

    @model_validator(mode="after")
    def _key_is_its_members_name(self) -> "SearchAttributes":
        """Refuse a key that is not its member's name: the registry is keyed by name."""
        for key, member in self.root.items():
            if key != member.name:
                raise ValueError(f"the key {key!r} is not the name of its member, {member.name!r}")
        return self


# The contract's table, one row per attribute, in its order: name, type, set-when (verbatim), flag.
_ROWS: tuple[tuple[str, SearchAttributeType, str, bool], ...] = (
    ("KrokerCompanyId", "Keyword", "start", False),
    ("KrokerProjectId", "Keyword", "start", False),
    ("KrokerSource", "Keyword", "start", False),
    ("KrokerExternalRef", "Keyword", "start", False),
    ("KrokerGraphSha", "Keyword", "start", False),
    ("KrokerArm", "Keyword", "start", False),
    ("KrokerOutcome", "Keyword", "each outcome change", False),
    ("KrokerPendingKinds", "KeywordList", "a decision opens or closes", False),
    ("KrokerStage", "KeywordList", "stage marks change", False),
    ("KrokerTitle", "Text", "start (class B)", True),
    ("KrokerMode", "Keyword", "start: `chain` or `swarm`", False),
    ("KrokerCriteriaVerified", "Int", "swarm: on each verdict and claim", False),
    ("KrokerClaimsUsed", "Int", "swarm: on each verdict and claim", False),
)


def _member(row: tuple[str, SearchAttributeType, str, bool]) -> SearchAttribute:
    """Build one attribute from its row."""
    name, type_, set_when, flag = row
    return SearchAttribute(name=name, type=type_, set_when=set_when, self_hosted_only=flag)


# Read-only, in the table's order: the validated root behind a mapping proxy.
SEARCH_ATTRIBUTES: Mapping[str, SearchAttribute] = MappingProxyType(
    SearchAttributes.model_validate({member.name: member for member in map(_member, _ROWS)}).root
)
