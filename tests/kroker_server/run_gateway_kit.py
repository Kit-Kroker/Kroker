"""027 T417: a fake Temporal client for the run gateway rows (no server, no docker).

It answers the calls the gateway makes, in the shapes temporalio gives them: describe() with typed
search attributes and a status; query and execute_update by name (a method reference's name is
taken too); cancel; start_workflow, which raises WorkflowAlreadyStartedError for an id in use;
list_workflows, a synchronous call that returns an async iterator with next_page_token; and
count_workflows, an async call that returns .count. Every call is recorded, so a row can check what
was NOT asked as well as what was.

The visibility query is evaluated for the three clauses the contract names:
KrokerProjectId IN (...), KrokerOutcome = "..." and KrokerSource = "...", joined by AND. Any
other clause is refused with a ValueError, so a query the gateway builds that the contract does
not name fails its row loudly.

A helper, not a test module: nothing here is collected. The probes (run_gateway_probes.py) import it
inside a child interpreter that has Django set up.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

from temporalio.client import WorkflowExecutionStatus, WorkflowUpdateFailedError
from temporalio.common import SearchAttributeKey, SearchAttributePair, TypedSearchAttributes
from temporalio.exceptions import ApplicationError, WorkflowAlreadyStartedError
from temporalio.service import RPCError, RPCStatusCode

RUNNING = WorkflowExecutionStatus.RUNNING
COMPLETED = WorkflowExecutionStatus.COMPLETED

_IN_CLAUSE = re.compile(r"KrokerProjectId IN \(([^()]*)\)")
_EQ_CLAUSE = re.compile(r'(KrokerOutcome|KrokerSource) = "([^"]*)"')
_ITEM = re.compile(r'"([^"]*)"')


def _name(handler: Any) -> str:
    """A handler given by name, or by its method reference: the name either way."""
    return handler if isinstance(handler, str) else getattr(handler, "__name__", repr(handler))


def not_found(message: str = "workflow execution not found") -> RPCError:
    """What temporalio raises for an id the server does not hold, or a run already closed."""
    return RPCError(message, RPCStatusCode.NOT_FOUND, b"")


def attributes(
    project: str | None, outcome: str | None = None, source: str | None = None
) -> TypedSearchAttributes:
    pairs = []
    for name, value in (
        ("KrokerProjectId", project),
        ("KrokerOutcome", outcome),
        ("KrokerSource", source),
    ):
        if value is not None:
            pairs.append(SearchAttributePair(SearchAttributeKey.for_keyword(name), value))
    return TypedSearchAttributes(pairs)


@dataclass
class FakeRun:
    """One run the fake server holds: its project and filter attributes, its status, the cards its
    decision query returns, and how its decide update answers."""

    run_id: str
    status: WorkflowExecutionStatus = RUNNING
    project: str | None = None
    outcome: str | None = None
    source: str | None = None
    cards: list = field(default_factory=list)
    decide_refusal: str | None = None  # the ApplicationError type a decide is refused with
    decide_result: Any = None  # what a decide returns when not refused
    cancelled: bool = False

    @property
    def closed(self) -> bool:
        return self.status != RUNNING

    def search_attributes(self) -> TypedSearchAttributes:
        return attributes(self.project, self.outcome, self.source)


def _execution(run: FakeRun) -> SimpleNamespace:
    return SimpleNamespace(
        id=run.run_id,
        run_id=run.run_id,
        status=run.status,
        typed_search_attributes=run.search_attributes(),
    )


class _Page:
    """temporalio's WorkflowExecutionAsyncIterator, as far as the gateway meets it.

    Creating it makes no call. fetch_next_page(page_size=) makes one: it sets current_page to that
    page and next_page_token to the token the following fetch starts from (None when no page is
    left). Before a fetch, current_page is None and next_page_token is the token it was given.
    Iterating walks every page, as the real iterator does, so a caller that wants one page must
    call fetch_next_page; every fetch is recorded as a call of its own ("fetch:<size>:<query>").
    """

    def __init__(
        self,
        client: FakeClient,
        query: str | None,
        page_size: int,
        next_page_token: bytes | None,
        limit: int | None,
    ) -> None:
        self._client = client
        self._query = query
        self._page_size = page_size
        self._limit = limit
        self._next_page_token = next_page_token
        self._current_page: list[SimpleNamespace] | None = None
        self._yielded = 0

    @property
    def current_page(self) -> list[SimpleNamespace] | None:
        return self._current_page

    @property
    def next_page_token(self) -> bytes | None:
        return self._next_page_token

    async def fetch_next_page(self, *, page_size: int | None = None) -> None:
        size = page_size or self._page_size
        self._client.note(f"fetch:{size}:{self._query}")
        matching = self._client.matching(self._query)
        start = _page_start(self._next_page_token)
        self._current_page = [_execution(run) for run in matching[start : start + size]]
        after = start + size
        self._next_page_token = str(after).encode() if after < len(matching) else None

    def __aiter__(self):
        return self._walk()

    async def _walk(self):
        if self._current_page is None:
            await self.fetch_next_page()
        while True:
            for item in self._current_page or []:
                if self._limit is not None and self._yielded >= self._limit:
                    return
                self._yielded += 1
                yield item
            if self._next_page_token is None:
                return
            await self.fetch_next_page()


class FakeHandle:
    def __init__(self, client: FakeClient, workflow_id: str) -> None:
        self._client = client
        self.id = workflow_id

    def _run(self) -> FakeRun:
        run = self._client.runs.get(self.id)
        if run is None:
            raise not_found()
        return run

    async def describe(self, **_: Any) -> SimpleNamespace:
        self._client.note(f"describe:{self.id}")
        run = self._run()
        return SimpleNamespace(
            id=run.run_id,
            run_id=run.run_id,
            status=run.status,
            typed_search_attributes=run.search_attributes(),
        )

    async def query(self, query: Any, *args: Any, **_: Any) -> Any:
        name = _name(query)
        self._client.note(f"query:{name}:{self.id}")
        run = self._run()
        if name == "decision_cards":
            return run.cards
        raise RuntimeError(f"the fake run answers no query {name!r}")

    async def execute_update(self, update: Any, arg: Any = None, **_: Any) -> Any:
        name = _name(update)
        self._client.note(f"update:{name}:{self.id}")
        run = self._run()
        if run.closed:
            raise not_found("workflow execution already completed")
        if name != "decide":
            raise RuntimeError(f"the fake run has no update {name!r}")
        self._client.updates.append(getattr(arg, "decision_id", repr(arg)))
        if run.decide_refusal is not None:
            raise WorkflowUpdateFailedError(
                ApplicationError(f"refused: {run.decide_refusal}", type=run.decide_refusal)
            )
        return run.decide_result

    async def cancel(self, **_: Any) -> None:
        self._client.note(f"cancel:{self.id}")
        run = self._run()
        if run.closed:
            raise not_found("workflow execution already completed")
        run.cancelled = True
        self._client.cancelled.append(self.id)


def _matches(query: str | None, run: FakeRun) -> bool:
    """Whether the run answers a visibility query: every clause must hold (AND)."""
    if not query:
        return True
    for clause in (part.strip() for part in query.split(" AND ")):
        if in_match := _IN_CLAUSE.fullmatch(clause):
            projects = set(_ITEM.findall(in_match.group(1)))
            if run.project not in projects:
                return False
            continue
        if eq_match := _EQ_CLAUSE.fullmatch(clause):
            field_name, wanted = eq_match.group(1), eq_match.group(2)
            actual = run.outcome if field_name == "KrokerOutcome" else run.source
            if actual != wanted:
                return False
            continue
        raise ValueError(f"the fake understands no clause {clause!r}")
    return True


def _page_start(token: bytes | str | None) -> int:
    """The offset a page token names. The real token is opaque; this fake's is the offset as digits,
    and any other token is refused by the server with INVALID_ARGUMENT, as temporalio sees it."""
    if token is None or token in (b"", ""):
        return 0
    text = token.decode("utf-8", "replace") if isinstance(token, bytes) else token
    if re.fullmatch(r"[0-9]+", text) is None:
        raise RPCError(
            "the page token is not one this server gave", RPCStatusCode.INVALID_ARGUMENT, b""
        )
    return int(text)


class FakeClient:
    """The Temporal client the gateway is handed in a row. Each row builds its own."""

    def __init__(self, runs: Iterable[FakeRun] = ()) -> None:
        self.runs: dict[str, FakeRun] = {run.run_id: run for run in runs}
        self.calls: list[str] = []
        self.updates: list[str] = []
        self.started: list[dict[str, Any]] = []
        self.cancelled: list[str] = []

    def note(self, call: str) -> None:
        self.calls.append(call)

    def summary(self) -> dict[str, Any]:
        """What the fake was asked, in JSON shapes: the probes emit it with each row's outcome."""
        return {
            "calls": list(self.calls),
            "updates": list(self.updates),
            "started": list(self.started),
            "cancelled": list(self.cancelled),
        }

    def get_workflow_handle(self, workflow_id: str, **_: Any) -> FakeHandle:
        return FakeHandle(self, workflow_id)

    async def start_workflow(
        self,
        workflow: Any,
        arg: Any = None,
        *,
        id: str,  # noqa: A002 - temporalio's own name
        task_queue: str,
        execution_timeout: timedelta | None = None,
        search_attributes: Any = None,
        **_: Any,
    ) -> FakeHandle:
        self.note(f"start:{id}")
        if id in self.runs:
            raise WorkflowAlreadyStartedError(id, _name(workflow), run_id=self.runs[id].run_id)
        pairs = {pair.key.name: pair.value for pair in (search_attributes or [])}
        hours = None if execution_timeout is None else execution_timeout.total_seconds() / 3600
        self.started.append(
            {
                "workflow": _name(workflow),
                "id": id,
                "task_queue": task_queue,
                "arg_type": type(arg).__name__,
                "project": getattr(arg, "project_id", None),
                "execution_timeout_hours": hours,
                "search_attributes": pairs,
            }
        )
        self.runs[id] = FakeRun(run_id=id, project=getattr(arg, "project_id", None))
        return FakeHandle(self, id)

    def matching(self, query: str | None) -> list[FakeRun]:
        """The runs a visibility query answers, in run-id order (the order every page walks)."""
        return sorted(
            (run for run in self.runs.values() if _matches(query, run)), key=lambda r: r.run_id
        )

    def list_workflows(
        self,
        query: str | None = None,
        *,
        limit: int | None = None,
        page_size: int = 1000,
        next_page_token: bytes | None = None,
        **_: Any,
    ) -> _Page:
        """Synchronous, as temporalio's is: it returns the iterator; the RPCs are its fetches."""
        self.note(f"list:{query}")
        return _Page(self, query, page_size, next_page_token, limit)

    async def count_workflows(self, query: str | None = None, **_: Any) -> SimpleNamespace:
        self.note(f"count:{query}")
        return SimpleNamespace(count=len(self.matching(query)))
