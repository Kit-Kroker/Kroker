"""The starts: the inputs a run, a session, a turn, a measurement, a lab run, a revert request
or an automation is started by (spec 027; ``contracts/data-plane-ingest-gateway.md``, Engine
contracts; research R-15), as hand-written pydantic v2 models: the target shapes, which the
engine migrates to.

A start is the first write of what it starts, and a write is made by someone. So every start
carries its project -- a start without one is refused (FR-ID-016) -- and its
:class:`~sdlc.contracts.principals.Principal`, the starting principal (FR-WRK-002). The models
NAME things -- a run, a definition by value with its sha, a roster -- and decide nothing:
whether a document verifies against its sha, whether a roster has a reviewer of another model
family (FR-SWM-003) and what a run does with a start are the engine's.
"""

import math
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, JsonValue

from sdlc.contracts.principals import Principal

__all__ = [
    "AgentSessionStart",
    "AssistantTurnStart",
    "AutomationStart",
    "BrainRevertRequestStart",
    "GraphStart",
    "LabStart",
    "MeasurementStart",
    "PinnedDocument",
    "RepositoryRef",
    "RosterEntry",
    "Start",
    "SwarmBounds",
    "SwarmStart",
]

_MODEL = ConfigDict(frozen=True, extra="forbid")
# Every string is a string, exactly: pydantic's lax `str` takes bytes, and text read out of
# bytes is text that was transformed on the way in.
_ID = Annotated[str, Field(strict=True, pattern=r"^\S+$")]
_TOKEN = Annotated[str, Field(strict=True, pattern=r"^[a-z][a-z0-9_]*$")]
_TEXT = Annotated[str, Field(strict=True, pattern=r"(?s).*\S.*")]
_SHA = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]
_BOOL = Annotated[bool, Field(strict=True)]
# Numbers that are finite: a strict `float` alone keeps infinity and NaN and writes each back
# as null, at both doors.
_COST = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]
_HOURS = Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]
_AT_LEAST_ONE = Field(strict=True, min_length=1)


def _whole(value: object) -> object:
    """An integer, exactly: never a bool, a float or a string, on either door.

    Pydantic's own ``int`` takes ``True`` and ``"3"`` in Python, and a strict one still takes
    the JSON string ``"3"``; a bound that could be spelled three ways is no bound.
    """
    if type(value) is not int:
        raise ValueError("a whole number: an integer, never a bool, a float or a string")
    return value


_Count = Annotated[int, BeforeValidator(_whole), Field(ge=1)]


def _finite_everywhere(value: dict) -> dict:
    """No number that is not finite, anywhere inside: such a number is not JSON.

    Pydantic keeps one -- ``float("inf")`` in Python, ``1e400`` and the ``NaN`` it reads on the
    wire -- and writes it back as ``null``, so a document that held one would come back
    changed. Everything else has been checked as JSON before this runs.
    """
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, float) and not math.isfinite(item):
            raise ValueError(f"a JSON value is a finite number: {item!r} is not")
        if isinstance(item, dict):
            pending.extend(item.keys())
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
    return value


_OBJECT = Annotated[dict[str, JsonValue], AfterValidator(_finite_everywhere)]
# A gate's override, keyed by the gate's name -- an opaque identifier: each override is an open
# object, since no source names the keys inside one yet.
_OVERRIDES = dict[_ID, _OBJECT]


class Start(BaseModel):
    """What every start carries: the project it is started in, and who starts it.

    ``project_id`` is an opaque identifier. The ``prj_`` prefix the control plane's
    ``ProjectRef`` gives it is not checked, as no prefix is checked on a principal's id.
    """

    model_config = _MODEL

    project_id: _ID
    principal: Principal


class PinnedDocument(BaseModel):
    """A definition by value with its content address (FR-FAC-002).

    ``value`` is a JSON object. ``sha`` is the SHA-256 the store names the document by; it is
    NOT recomputed here: the canonical form the address is taken over is the store's, and the
    store refuses a document whose address does not verify.
    """

    model_config = _MODEL

    value: _OBJECT
    sha: _SHA


def _branch_name(value: str) -> str:
    """A git ref name, never something git would read as an option (git check-ref-format)."""
    bad = (
        value.startswith(("-", "/", "."))
        or value.endswith(("/", "."))
        or any(part.endswith(".lock") for part in value.split("/"))
        or any(part in value for part in ("..", "//", "@{", "/."))
        or any(c <= " " or c == "\x7f" or c in "~^:?*[\\" for c in value)
        or value == "@"
    )
    if bad:
        raise ValueError(f"not a branch name: {value!r}")
    return value


_BRANCH = Annotated[str, Field(strict=True, min_length=1), AfterValidator(_branch_name)]


class RepositoryRef(BaseModel):
    """Where a brownfield run's code is: the repository's url and the branch it starts from
    (CR-P3-05). Which urls a run accepts is the engine's to refuse."""

    model_config = _MODEL

    url: _TEXT
    base_branch: _BRANCH


class _RunStart(Start):
    """What a run start carries in either mode: a run is a chain or a swarm, and no more."""

    company_id: _ID
    mode: str
    source: _TOKEN
    external_ref: _TEXT | None = None
    title: _TEXT
    channel: _TOKEN
    rerun_of: _ID | None = None
    repository: RepositoryRef | None = None  # None: greenfield


class GraphStart(_RunStart):
    """A chain run: the resolved definition, the pinned agent config and this run's overrides.

    ``rerun_of`` names the run a re-run re-runs (FR-WRK-001), and is absent for a first run.
    ``budget_usd`` absent means no limit (FR-WRK-011). ``gate_overrides`` empty means no tile
    was changed; a change applies to this run only (FR-WRK-014).
    """

    mode: Literal["chain"]
    description: _TEXT
    graph: PinnedDocument
    agent_config: PinnedDocument
    agent_overrides: PinnedDocument
    budget_usd: _COST | None = None
    gate_overrides: _OVERRIDES = Field(default_factory=dict)


class RosterEntry(BaseModel):
    """One member of a swarm's roster: its role, its agent definition and its model family.

    ``role`` is one of the gateway's five permission roles. ``agent`` is the definition by
    value with its sha (FR-SWM-002). ``model_family`` names a row of the model-to-family table
    (FR-SWM-003); which families a roster mixes is the start's to refuse, not a type's.
    """

    model_config = _MODEL

    role: Literal["researcher", "builder", "reviewer", "auditor", "coordinator"]
    agent: PinnedDocument
    model_family: _TOKEN


class SwarmBounds(BaseModel):
    """What a swarm may spend: dollars, claims and hours (FR-SWM-001's presets are values)."""

    model_config = _MODEL

    budget_usd: _COST
    max_claims: _Count
    max_wall_clock_hours: _HOURS


class SwarmStart(_RunStart):
    """A swarm run: what it is for, how it is told it is done, and who is in it.

    ``criteria`` has at least one item: a swarm start without criteria is invalid
    (FR-SWM-001). ``shadow`` says the swarm starts in shadow (FR-SWM-004). ``join_policy`` is
    an open token; ``internal_roles_only`` and ``also_connected_agents`` are its two values.
    """

    mode: Literal["swarm"]
    goal: _TEXT
    criteria: Annotated[list[_TEXT], _AT_LEAST_ONE]
    roster: Annotated[list[RosterEntry], _AT_LEAST_ONE]
    bounds: SwarmBounds
    join_policy: _TOKEN
    shadow: _BOOL


class AgentSessionStart(Start):
    """An agent session is started in a project, by a principal; no other input is named."""


class AssistantTurnStart(Start):
    """A person's turn in a chat thread: the thread, and the message (FR-CHT-001)."""

    thread_id: _ID
    text: _TEXT


class AutomationStart(Start):
    """A run an automation starts: the automation, and whether it starts in shadow.

    The principal is the run-as identity (FR-AUT-002).
    """

    automation_id: _ID
    shadow: _BOOL


class BrainRevertRequestStart(Start):
    """A request to revert a Brain version: the protected space, and the version (FR-BRN-004)."""

    space_id: _ID
    version_id: _ID


class LabStart(Start):
    """A lab run of an experiment, on one case set (FR-LAB-005); ``case_set`` is an open token."""

    experiment_id: _ID
    case_set: _TOKEN


class MeasurementStart(Start):
    """A benchmark of a draft against the live version, on named cases (FR-FAC-004)."""

    pipeline_id: _ID
    draft_version: _ID
    live_version: _ID
    cases: Annotated[list[_ID], _AT_LEAST_ONE]
