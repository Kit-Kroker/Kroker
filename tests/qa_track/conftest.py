"""The QA track's target gate (Q101; tasks-qa.md §Rules that hold in every task).

`KROKER_QA_TARGET` names what the stack-tier tests run against: `stub` (the
default) serves contract examples and cannot host them, `stack` is the
compose stack `python -m tests.qa_track.stack.driver up` starts as project
`kroker-qa`. A run that selects `qa_stack` tests while the target is the stub
stops here at collection with exit code 4 and the reason, instead of failing
later — or worse, passing against the wrong target. The gate refuses
sessions; it never starts one.
"""

from __future__ import annotations

import os

import pytest

STACK_MARKER = "qa_stack"
TARGET_ENV = "KROKER_QA_TARGET"
DEFAULT_TARGET = "stub"
USAGE_EXIT_CODE = 4


def _target() -> str:
    return os.environ.get(TARGET_ENV, DEFAULT_TARGET).strip().lower() or DEFAULT_TARGET


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item], session: pytest.Session
) -> None:
    """Stop a `qa_stack` run whose target cannot host it (exit code 4).

    trylast: pytest's own -m deselection runs first, so a qa_stack test the default fast tier
    deselects never reaches this gate — the stub target refuses only what the run would really
    execute."""
    target = _target()
    if target == "stack":
        return
    selected = [item for item in items if item.get_closest_marker(STACK_MARKER) is not None]
    if not selected:
        return
    pytest.exit(
        f"KROKER_QA_TARGET={target}: {len(selected)} qa_stack test(s) need the compose stack "
        "(`python -m tests.qa_track.stack.driver up`); set KROKER_QA_TARGET=stack "
        "(or drop -m qa_stack for the fast tier).",
        returncode=USAGE_EXIT_CODE,
    )
