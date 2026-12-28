"""In-memory Memory implementation — unit-test/CI double, no Hindsight
container required."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .models import (
    MemoryKind,
    RecallSnapshot,
    RetainItem,
    recall_rule,
)
from .protocol import Memory
from .query_hash import recall_query_hash


@dataclass
class _Entry:
    kind: MemoryKind
    text: str
    metadata: dict[str, str]
    version: int


@dataclass
class FakeMemory(Memory):
    """The per-bank entry count IS the watermark: recalling against an
    earlier watermark reproduces an earlier recall even after later
    retains land — the freeze semantics ADR-5 relies on."""

    _entries: dict[str, list[_Entry]] = field(default_factory=lambda: defaultdict(list))

    async def current_watermark(self, bank: str) -> str:
        return str(len(self._entries[bank]))

    async def retain(self, item: RetainItem) -> None:
        bank_entries = self._entries[item.bank]
        bank_entries.append(
            _Entry(
                kind=item.kind,
                text=item.text,
                metadata=item.metadata,
                version=len(bank_entries) + 1,
            )
        )

    async def recall(
        self, bank: str, query: str, filters: dict[str, str], watermark: str | None
    ) -> RecallSnapshot:
        cutoff = int(watermark) if watermark is not None else len(self._entries[bank])
        matches = [
            e.text
            for e in self._entries[bank]
            if e.version <= cutoff
            and all(e.metadata.get(k) == v for k, v in filters.items() if k != "kind")
            and ("kind" not in filters or e.kind.value == filters["kind"])
        ]
        # 030 data-model §3: the kind's rule decides the cut and the order;
        # the default keeps the last ten in insertion order, as always.
        rule = recall_rule(filters.get("kind"))
        if rule.newest_first:
            items = list(reversed(matches))[: rule.keep]
        else:
            items = matches[-rule.keep :]
        query_hash = recall_query_hash(bank, query, filters, str(cutoff))
        return RecallSnapshot(query_hash=query_hash, bank=bank, watermark=str(cutoff), items=items)

    async def reflect(self, bank: str) -> None:
        return None
