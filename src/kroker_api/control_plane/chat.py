# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, Field, RootModel

from . import core, work


class Participant(ContractModel):
    thread_id: core.Id3
    person: core.Principal


class Visibility(StrEnum):
    participants_only = 'participants_only'
    project = 'project'


class Thread(ContractModel):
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


class ThreadPage(ContractModel):
    items: list[Thread]
    page_info: core.PageInfo


class CreateThreadRequest(ContractModel):
    project_id: core.Id5
    title: Annotated[
        str | None,
        Field(
            json_schema_extra={'x-kroker-nonnull': True},
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ] = None
    text: Annotated[str, Field(max_length=4000, min_length=1, pattern='\\S')]


class ChatKind(StrEnum):
    queue_work = 'queue_work'
    create_graph = 'create_graph'
    save_version = 'save_version'
    approve_deny_tool = 'approve_deny_tool'
    apply_proposal = 'apply_proposal'
    navigate = 'navigate'


class CardAction(ContractModel):
    kind: ChatKind
    arguments: dict[str, str]


class ChatRow(RootModel[str]):
    root: Annotated[str, Field(max_length=4000)]


class ChatState(StrEnum):
    cancelled = 'cancelled'
    confirmed = 'confirmed'
    proposed = 'proposed'


class Card(ContractModel):
    id: core.Id3
    thread_id: core.Id3
    kind: ChatKind
    title: Annotated[
        str | None,
        Field(
            description="Optional - a person's words; null where the card has none.",
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ] = None
    rows: list[ChatRow]
    action: CardAction
    state: ChatState
    confirmed_by: core.Principal | None
    confirmed_at: AwareDatetime | None


class ChatKindModel(StrEnum):
    person = 'person'
    kroker = 'kroker'
    agent = 'agent'
    system = 'system'
    card = 'card'


class ChatAgent(ContractModel):
    agent: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    harness: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    task: Annotated[str | None, Field(json_schema_extra={'x-kroker-nonnull': True})] = (
        None
    )


class Message(ContractModel):
    id: core.Id3
    thread_id: core.Id3
    kind: ChatKindModel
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
    card: Annotated[
        Card | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    agent: Annotated[
        ChatAgent | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None


class ThreadCreated(ContractModel):
    thread: Thread
    message: Message
    card: Card


class UpdateThreadRequest(ContractModel):
    title: Annotated[
        str | None,
        Field(
            json_schema_extra={'x-kroker-nonnull': True},
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ] = None
    visibility: Annotated[
        Visibility | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None


class MessagePage(ContractModel):
    items: list[Message]
    page_info: core.PageInfo


class PostMessageRequest(ContractModel):
    text: Annotated[str, Field(max_length=4000, min_length=1, pattern='\\S')]


class CardConfirmed(ContractModel):
    card: Card
    run: work.Run
