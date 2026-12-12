# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, Field, RootModel

from . import core, work


class Participant(BaseModel):
    thread_id: core.Id3
    person: core.Principal


class Visibility(StrEnum):
    participants_only = 'participants_only'
    project = 'project'


class Thread(BaseModel):
    id: Annotated[core.Id3, Field(description="The thread's id.")]
    project_id: core.Id5
    title: Annotated[
        str | None,
        Field(
            description="Optional - a person's words; null where the thread has none.",
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ] = None
    visibility: Visibility
    pinned: bool
    participants: list[Participant]
    run_id: Annotated[
        core.Id3 | None,
        Field(
            description='The run a confirmed card started; null while nothing has started (FR-HOME-004).'
        ),
    ]
    created_at: AwareDatetime
    last_message_at: AwareDatetime | None


class ThreadPage(BaseModel):
    items: list[Thread]
    page_info: core.PageInfo


class CreateThreadRequest(BaseModel):
    project_id: core.Id5
    title: Annotated[
        str | None, Field(max_length=4000, min_length=1, pattern='\\S')
    ] = None
    text: Annotated[str, Field(max_length=4000, min_length=1, pattern='\\S')]


class Kind(StrEnum):
    queue_work = 'queue_work'
    create_graph = 'create_graph'
    save_version = 'save_version'
    approve_deny_tool = 'approve_deny_tool'
    apply_proposal = 'apply_proposal'
    navigate = 'navigate'


class CardAction(BaseModel):
    kind: Kind
    arguments: dict[str, str]


class Row(RootModel[str]):
    root: Annotated[str, Field(max_length=4000)]


class State(StrEnum):
    cancelled = 'cancelled'
    confirmed = 'confirmed'
    proposed = 'proposed'


class Card(BaseModel):
    id: core.Id3
    thread_id: core.Id3
    kind: Kind
    title: Annotated[
        str | None,
        Field(
            description="Optional - a person's words; null where the card has none.",
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ] = None
    rows: list[Row]
    action: CardAction
    state: State
    confirmed_by: core.Principal | None
    confirmed_at: AwareDatetime | None


class KindModel(StrEnum):
    person = 'person'
    kroker = 'kroker'
    agent = 'agent'
    system = 'system'
    card = 'card'


class Agent(BaseModel):
    agent: str | None = None
    harness: str | None = None
    task: str | None = None


class Message(BaseModel):
    id: core.Id3
    thread_id: core.Id3
    kind: KindModel
    principal: Annotated[
        core.Principal | None,
        Field(description='Who wrote it; null for a system line.'),
    ]
    text: Annotated[
        str,
        Field(
            description="The message's text (FR-CHT-012).",
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ]
    created_at: AwareDatetime
    card: Card | None = None
    agent: Agent | None = None


class ThreadCreated(BaseModel):
    thread: Thread
    message: Message
    card: Card


class UpdateThreadRequest(BaseModel):
    title: Annotated[
        str | None, Field(max_length=4000, min_length=1, pattern='\\S')
    ] = None
    visibility: Visibility | None = None


class MessagePage(BaseModel):
    items: list[Message]
    page_info: core.PageInfo


class PostMessageRequest(BaseModel):
    text: Annotated[str, Field(max_length=4000, min_length=1, pattern='\\S')]


class CardConfirmed(BaseModel):
    card: Card
    run: work.Run
