"""The stored clarify answer (030 G1, data-model section 2).

One memory item per clarify question a PERSON answered, tagged with the
run's repository, so the clarifier of a later run on the same repository
recalls it (G2). Pure: the builder turns the questions and the map that
`ask_and_wait` returned - which holds submitted answers only - into
`RetainItem`s; the store sends them together, in question order, behind
the `030-clarify-answers` marker (research R5).

Nothing is stored when memory is off, the clarify gate was off (the
clarifier's own guess must not come back as a decision), an answer is
empty, or the run names no repository. The marker is asked for last.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from ...core.models import IdeaBrief, PipelineConfig
from ...memory.models import MemoryKind, RetainItem
from ...memory.repo_key import repo_key
from .models import OpenQuestion

logger = logging.getLogger(__name__)

# 030 R5: a wire name recorded in histories -- never renamed after deploy.
CLARIFY_ANSWERS_PATCH = "030-clarify-answers"


def build_answer_items(
    *,
    title: str,
    questions: Sequence[OpenQuestion],
    answers: Mapping[str, str],
    repo_url: str | None,
    run_id: str,
    when: datetime,
    bank: str,
) -> list[RetainItem]:
    """One item per submitted non-empty answer, in question order.

    The time comes from the workflow's clock and also makes the text
    unique, so a repeated answer counts as new (data-model section 2).
    """
    stamp = when.astimezone(UTC).strftime("%Y-%m-%d %H:%M")
    key = repo_key(repo_url)
    if key is None:
        # No repository key, no store: a degenerate address would either
        # leak answers or carry an empty repo tag (data-model section 2).
        return []
    items: list[RetainItem] = []
    for q in questions:
        answer = answers.get(q.id)
        if not answer:
            continue
        items.append(
            RetainItem(
                kind=MemoryKind.CLARIFICATION,
                bank=bank,
                text=(
                    f"Project decision, given as an answer on {stamp} UTC, "
                    f'for "{title}". Question: {q.question} Answer: {answer}'
                ),
                metadata={
                    "stage": "clarify",
                    "repo": key or "",
                    "run_id": run_id,
                    "question_id": q.id,
                },
            )
        )
    return items


def store_enabled(cfg: PipelineConfig, idea: IdeaBrief) -> bool:
    """The cheap conditions of data-model section 2: memory on and a
    repository that actually yields a key. Whether any question was
    answered is decided by the built items, so the marker is asked for
    only when at least one valid item will be retained."""
    return cfg.memory.enabled and repo_key(idea.repo_url) is not None


async def store_answers(
    ctx: Any,
    *,
    cfg: PipelineConfig,
    idea: IdeaBrief,
    questions: Sequence[OpenQuestion],
    answers: Mapping[str, str],
    run_id: str,
    when: datetime,
    marker_taken: bool | None = None,
) -> None:
    """Store the run's answers together, in question order.

    The pure work happens before the marker is consulted, so a history
    recorded before 030 takes no new branch (research R5) and the marker
    is never asked for unless at least one valid item will be retained.
    One item failing or hanging stops neither the others nor the run: the
    sends are gathered, exceptions are logged and swallowed - memory I/O
    never blocks the pipeline (FR-008's rule).
    """
    if not store_enabled(cfg, idea):
        return
    items = build_answer_items(
        title=idea.title,
        questions=questions,
        answers=answers,
        repo_url=idea.repo_url,
        run_id=run_id,
        when=when,
        bank=cfg.memory.project_bank,
    )
    if not items:
        return
    if marker_taken is None:
        from temporalio import workflow

        marker_taken = workflow.in_workflow() and workflow.patched(CLARIFY_ANSWERS_PATCH)
    if not marker_taken:
        return
    results = await asyncio.gather(
        *(ctx.retain(cfg, it.kind, it.bank, it.text, it.metadata) for it in items),
        return_exceptions=True,
    )
    for item, result in zip(items, results, strict=True):
        if isinstance(result, BaseException):
            logger.warning(
                "clarify answer for question %s was not stored: %r",
                item.metadata.get("question_id"),
                result,
            )


__all__ = ["CLARIFY_ANSWERS_PATCH", "build_answer_items", "store_answers", "store_enabled"]
