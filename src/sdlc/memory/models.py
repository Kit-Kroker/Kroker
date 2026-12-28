"""Memory models and contracts (spec A §2.2).

Owned by the horizontal memory package.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from pydantic import (
    BaseModel,
    Field,
    model_validator,
)

from ..core.models import ArtifactRef
from .query_hash import recall_snapshot_hash


class MemoryKind(StrEnum):
    STAGE_SUMMARY = "stage_summary"
    GOTCHA = "gotcha"
    GATE_FEEDBACK = "gate_feedback"
    RESEARCH_FINDING = "research_finding"  # verified grounded findings only
    RUN_SUMMARY = "run_summary"  # retro-stage per-run summary (E-32)
    # 023b R13: the DAPER maintenance loop's terminal-incident records. A
    # lesson is claimed only for `closed` (provenance provable); every other
    # terminal incident is retained as an experience.
    INCIDENT_LESSON = "incident_lesson"
    INCIDENT_EXPERIENCE = "incident_experience"
    # 030 G1: one item per clarify question a person answered, tagged with
    # the run's repository so a later run on the same repository recalls it.
    CLARIFICATION = "clarification"


class RecallSnapshot(BaseModel):
    """A stage-level recall answer, content-addressed (021 FR-402).

    `query_hash` is the identity of the *question* (memory.query_hash);
    `snapshot_hash` is the sha256 of the canonical *answer* bytes — bank,
    watermark, query_hash, ordered items, degraded flag — derived by the
    validator whenever it is empty and `query_hash or degraded`, so every
    backend path, test stub and replayed pre-021 history yields the same
    hash from one definition. `ref` points at the persisted artifact when
    the recall activity stored one; `persist_failed=True` marks a snapshot
    degraded to empty items by a persistence failure (FR-008: memory I/O
    never blocks the pipeline). The disabled shape (`query_hash=""`,
    not degraded) keeps `snapshot_hash=""` — memory-off runs stay
    byte-identical to pre-021 (FR-007)."""

    query_hash: str
    bank: str
    watermark: str
    items: list[str] = Field(default_factory=list)
    degraded: bool = False
    snapshot_hash: str = ""
    ref: ArtifactRef | None = None
    persist_failed: bool = False

    @model_validator(mode="after")
    def _fill_snapshot_hash(self) -> RecallSnapshot:
        if not self.snapshot_hash and (self.query_hash or self.degraded):
            self.snapshot_hash = recall_snapshot_hash(
                self.bank, self.watermark, self.query_hash, self.items, self.degraded
            )
        return self


class RetainItem(BaseModel):
    kind: MemoryKind
    bank: str
    text: str
    metadata: dict[str, str] = Field(default_factory=dict)


# ------------------------------------------------ 030 per-kind recall
#
# 030 data-model section 3: "The limit, order and types depend on the
# filter's kind and are defined once in memory/models.py. Every other
# recall is unchanged." Both backends read their behavior from here, so
# the fake and Hindsight cannot drift apart.


@dataclass(frozen=True)
class RecallRule:
    """How one kind's recall is cut, ordered and (for Hindsight) filtered
    by fact type. The defaults are today's rule for every kind the
    storage fix does not touch."""

    keep: int = 10
    newest_first: bool = False
    types: tuple[str, ...] = ()


_RECALL_RULES: dict[str, RecallRule] = {
    # G2/R4: 40 keeps about eight runs of answers inside the 4096-token
    # request; newest first so the latest answers survive the cut; Hindsight
    # is asked for facts and experiences only - observations repeat the
    # facts they derive from.
    MemoryKind.CLARIFICATION: RecallRule(keep=40, newest_first=True, types=("world", "experience")),
}


def recall_rule(kind: str | None) -> RecallRule:
    """The rule for the filter's kind, or today's default for any other."""
    return _RECALL_RULES.get(kind or "", RecallRule())
