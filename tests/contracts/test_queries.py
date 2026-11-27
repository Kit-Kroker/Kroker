"""The queries: what a surface READS of a run -- a pending decision's card, and a swarm's state
(FR-DEC-005, FR-DEC-007, FR-DEC-020, FR-DEC-021, FR-SWM-006 to FR-SWM-008, FR-SWM-030 to
FR-SWM-037; T035; `.workspace/tmp/2026-11-27-p7-T035-contract.md`).

This file pins `sdlc.contracts.queries` against the contract's Part C: the seven classes under
test (I14), `PendingDecisions`, `OfferedAnswer`, `SwarmUsage`, `SwarmState`, `CriterionState`,
`RosterSession` and `TaskState`. H01-H15 are written by qa-happy (T035); the refusals (C01-C22)
are written by qa-chaos in `tests/contracts/test_queries_chaos.py`, which takes its good
instances from this file's table through `good()`. The module is imported inside `_queries()`,
never at the top of the file, so that red is one failure per test, each with its type. Every
good instance comes from one table, `BUILDERS`, through `good(cls)`. A decision id is built by
the codec (`sdlc.contracts.ids`), `Principal` and `SwarmBounds` come from the package's own
modules; none of them is typed out.
"""

import inspect
import json
from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import BaseModel, ValidationError


def _queries():
    """The queries, imported inside each test: red is one failure per test, each with its type."""
    import sdlc.contracts.queries as queries

    return queries


# --- T035: H01–H15, written by qa-happy ---


# The good instances: one builder per class, each a function that imports its modules and returns
# the instance. Every builder takes overrides; an override of OMIT leaves that field out of it.
OMIT = object()


def _fields(defaults: dict, overrides: dict) -> dict:
    """The keyword arguments: the defaults, overridden; an override of OMIT leaves its key out."""
    merged = {**defaults, **overrides}
    return {name: value for name, value in merged.items() if value is not OMIT}


def _build(name: str, defaults: dict, overrides: dict):
    """One class of queries.py, built from its defaults with the overrides applied."""
    queries = _queries()
    return getattr(queries, name)(**_fields(defaults, overrides))


def _utc_time() -> datetime:
    """An aware time in UTC, built with tzinfo (I4)."""
    return datetime(2026, 11, 27, 17, 5, 30, tzinfo=UTC)


def _offset_time() -> datetime:
    """An aware time with an offset of two hours, built with tzinfo (I4)."""
    return datetime(2026, 11, 27, 19, 5, 30, tzinfo=timezone(timedelta(hours=2)))


def _commit() -> str:
    """A commit of 40 lowercase hex characters, built by multiplication (signals.py's rule)."""
    return "a1" * 20


def _decision_id() -> str:
    """A decision id, BUILT by the codec from a workflow id and a pending key (T032)."""
    from sdlc.contracts.ids import encode_decision_id

    return encode_decision_id("wf-1", "gate_plan_2")


def _principal():
    """The principal who claims a task: a Principal of kind person, from principals.py (T033)."""
    import sdlc.contracts.principals as principals

    return principals.Principal(id="usr_1", kind="person", display_name="Ana")


def _bounds():
    """The swarm's bounds: the first FR-SWM-001 preset, a SwarmBounds from starts.py (T034)."""
    import sdlc.contracts.starts as starts

    return starts.SwarmBounds(budget_usd=20, max_claims=20, max_wall_clock_hours=2)


def _answer(**overrides):
    """An OfferedAnswer: a button that names its outcome; no text is required (I7)."""
    defaults = {"outcome": "Approve", "requires_text": False}
    return _build("OfferedAnswer", defaults, overrides)


def _usage(**overrides):
    """A SwarmUsage: part of the budget, three claims and an hour and a quarter used (I9)."""
    defaults = {"budget_usd": 4.5, "claims_used": 3, "wall_clock_hours": 1.25}
    return _build("SwarmUsage", defaults, overrides)


def _criterion(**overrides):
    """A CriterionState: a criterion verified by Kroker, with no agent cell (I11)."""
    defaults = {"text": "Login works", "kroker": "verified_by_kroker"}
    return _build("CriterionState", defaults, overrides)


def _session(**overrides):
    """A RosterSession: an active builder session of the anthropic family (I12)."""
    defaults = {
        "session_id": "ses_1",
        "role": "builder",
        "model_family": "anthropic",
        "status": "active",
    }
    return _build("RosterSession", defaults, overrides)


def _task(**overrides):
    """A TaskState with every optional fact given: a claimed task, with its lease (I13)."""
    defaults = {
        "task_id": "task_1",
        "title": "Write login",
        "column": "claimed",
        "reopened": False,
        "claimant": _principal(),
        "lease_expires_at": _utc_time(),
        "commit": _commit(),
        "note": "looks fine",
    }
    return _build("TaskState", defaults, overrides)


def _decision_defaults() -> dict:
    """The fields of one pending decision's card, as the good instance is built from them (I4)."""
    return {
        "decision_id": _decision_id(),
        "version": 1,
        "kind": "gate.plan",
        "project_id": "prj_1",
        "role": "tech_lead",
        "opened_at": _utc_time(),
        "title": "Approve the plan",
        "lead": "The plan is ready.",
        "facts": "Three tasks, one review.",
        "answers": [_answer(), _answer(outcome="Revise", requires_text=True)],
    }


def _decision(**overrides):
    """A PendingDecisions: one pending decision's card, with two offered answers (I4)."""
    return _build("PendingDecisions", _decision_defaults(), overrides)


def _swarm(**overrides):
    """A SwarmState: a running swarm with two criteria, one session and one task (I10)."""
    defaults = {
        "run_id": "wf-run-1",
        "mode": "swarm",
        "goal": "Ship the login",
        "state": "running",
        "bounds": _bounds(),
        "usage": _usage(),
        "criteria": [_criterion(), _criterion(text="Tests pass", kroker="not_verified_yet")],
        "roster": [_session()],
        "tasks": [_task()],
    }
    return _build("SwarmState", defaults, overrides)


# The one table of good instances: every test takes its instances from here, through good(cls).
BUILDERS = {
    "PendingDecisions": _decision,
    "OfferedAnswer": _answer,
    "SwarmUsage": _usage,
    "SwarmState": _swarm,
    "CriterionState": _criterion,
    "RosterSession": _session,
    "TaskState": _task,
}


def good(cls, **overrides):
    """The good instance of a class of queries.py, from its builder in BUILDERS (one table)."""
    return BUILDERS[cls.__name__](**overrides)


# The seven classes under test (I14); the four that hold no list (I2), so that they are hashable;
# the three that hold a time, as a field or one level down (I2, Amendment 2: PendingDecisions,
# TaskState, and SwarmState through its tasks); the four that hold no time at all, so that their
# JSON is their dump; and the field names of each class in Part B's order (I2, I14).
SEVEN = (
    "PendingDecisions",
    "OfferedAnswer",
    "SwarmUsage",
    "SwarmState",
    "CriterionState",
    "RosterSession",
    "TaskState",
)
HASHABLE = ("OfferedAnswer", "SwarmUsage", "CriterionState", "RosterSession")
TIMED = ("PendingDecisions", "SwarmState", "TaskState")
NO_TIME = ("OfferedAnswer", "SwarmUsage", "CriterionState", "RosterSession")
NO_PRINCIPAL = ("PendingDecisions", "SwarmState", "SwarmUsage", "CriterionState", "RosterSession")
FIELDS = {
    "PendingDecisions": (
        "decision_id",
        "version",
        "kind",
        "project_id",
        "role",
        "opened_at",
        "title",
        "lead",
        "facts",
        "answers",
    ),
    "OfferedAnswer": ("outcome", "requires_text"),
    "SwarmUsage": ("budget_usd", "claims_used", "wall_clock_hours"),
    "SwarmState": (
        "run_id",
        "mode",
        "goal",
        "state",
        "bounds",
        "usage",
        "criteria",
        "roster",
        "tasks",
    ),
    "CriterionState": ("text", "agent_says", "kroker", "verifier"),
    "RosterSession": ("session_id", "role", "model_family", "status"),
    "TaskState": (
        "task_id",
        "title",
        "column",
        "reopened",
        "claimant",
        "lease_expires_at",
        "commit",
        "note",
    ),
}
# `__all__` (I14), exactly.
EXPORTED = [
    "CriterionState",
    "OfferedAnswer",
    "PendingDecisions",
    "RosterSession",
    "SwarmState",
    "SwarmUsage",
    "TaskState",
]
# The catalogue's fifteen kinds (core.yaml's DecisionKind, I4), and the bounded texts (I6).
KINDS = (
    "clarify",
    "triage.hold",
    "gate.architecture",
    "gate.plan",
    "gate.task",
    "tool.escalation",
    "design.review",
    "gate.merge",
    "gate.deploy",
    "budget",
    "factory.measured",
    "lab.finalists",
    "swarm.checks_undecided",
    "agent.risky_action",
    "brain.revert_protected",
)
BOUNDED = ("title", "lead", "facts")
ROLES = ("researcher", "builder", "reviewer", "auditor", "coordinator")
VERDICTS = (
    "not_verified_yet",
    "verified_by_kroker",
    "check_failed",
    "undecided",
    "verified_by_person",
)
COLUMNS = ("open", "claimed", "evidence_posted", "verified_by_kroker", "rejected_by_kroker")


# H01 — I2: each of the seven is a frozen pydantic model: setting an attribute raises; two good
# instances are ==; for the four that hold no list and no time (I2) they hash equal too.
def test_h01_each_of_the_seven_is_a_frozen_model_with_value_equality():
    queries = _queries()
    for name in SEVEN:
        cls = getattr(queries, name)
        instance = good(cls)
        assert issubclass(cls, BaseModel), name
        field = next(iter(cls.model_fields))
        with pytest.raises(ValidationError):
            setattr(instance, field, getattr(instance, field))
        twin = good(cls)
        assert instance == twin, name
        if name in HASHABLE:
            assert hash(instance) == hash(twin), name


# H02 — I2: THE ROUND TRIP, every model: through model_dump and through model_dump_json, each
# reads back == and as exactly its class.
def test_h02_every_one_of_the_seven_round_trips_through_python_and_through_json():
    queries = _queries()
    for name in SEVEN:
        cls = getattr(queries, name)
        instance = good(cls)
        again = cls.model_validate(instance.model_dump())
        assert again == instance and type(again) is cls, name
        from_json = cls.model_validate_json(instance.model_dump_json())
        assert from_json == instance and type(from_json) is cls, name


# H03 — I2: the dump's keys are the field names in Part B's order; the JSON has its two forms:
# for a model that holds no time it is the dump; for one that holds a time, at any depth (a
# datetime in the dump: PendingDecisions, SwarmState through its tasks, TaskState), it is the dump
# in JSON mode, and not the Python dump.
def test_h03_the_dump_has_the_fields_in_order_and_the_json_has_its_two_forms():
    queries = _queries()
    for name in SEVEN:
        instance = good(getattr(queries, name))
        dumped = instance.model_dump()
        assert list(dumped) == list(FIELDS[name]), name
        from_json = json.loads(instance.model_dump_json())
        if name in TIMED:
            assert from_json == instance.model_dump(mode="json"), name
            assert from_json != dumped, name
        if name in NO_TIME:
            assert from_json == dumped, name


# H04 — I3: a read has no principal of its own: the five models that are reads of the run name
# no principal in their fields (who reads is the operation's permission, not a field).
def test_h04_a_read_has_no_principal_field_of_its_own():
    queries = _queries()
    for name in NO_PRINCIPAL:
        cls = getattr(queries, name)
        assert "principal" not in cls.model_fields, name


# H05 — I4: PendingDecisions, whole: every field given builds; each field reads back as given;
# decision_id is the string the codec built, untouched.
def test_h05_a_whole_pending_decision_builds_and_each_field_reads_back_as_given():
    queries = _queries()
    whole = good(queries.PendingDecisions)
    assert type(whole) is queries.PendingDecisions
    for name, value in _decision_defaults().items():
        assert getattr(whole, name) == value, name
    assert whole.decision_id == _decision_id()


# H06 — I4, I5: address is DERIVED: a DecisionAddress read from the id, and no field of its own.
def test_h06_address_is_derived_from_the_decision_id_and_is_no_field():
    queries = _queries()
    import sdlc.contracts.ids as ids

    card = good(queries.PendingDecisions)
    assert type(card.address) is ids.DecisionAddress
    assert card.address == ids.decode_decision_id(card.decision_id)
    assert card.address.workflow_id == "wf-1" and card.address.pending_key == "gate_plan_2"
    assert "address" not in card.model_dump()
    assert "address" not in inspect.signature(queries.PendingDecisions).parameters


# H07 — I4: the kind is a dotted token and an open list: each of the fifteen catalogue kinds is
# accepted, and so is an unknown dotted kind.
def test_h07_each_catalogue_kind_and_an_unknown_dotted_kind_are_accepted():
    queries = _queries()
    for kind in (*KINDS, "gate.some_new_kind"):
        assert good(queries.PendingDecisions, kind=kind).kind == kind, kind


# H08 — I4, I6: exactly 4,000 characters is accepted on each of title, lead and facts, of an ASCII
# letter and of é; each reads back as given, and still so after the round trip of H02.
def test_h08_exactly_4000_characters_is_accepted_on_each_bounded_text():
    queries = _queries()
    for field in BOUNDED:
        for text in ("x" * 4000, "é" * 4000):
            card = good(queries.PendingDecisions, **{field: text})
            assert getattr(card, field) == text, field
            again = queries.PendingDecisions.model_validate_json(card.model_dump_json())
            assert getattr(again, field) == text, field


# H09 — I4, I6, I7, I10, I11, I13: the texts are used verbatim: inner spaces, a tab, a line break
# and é, and text that begins or ends with a space or a line break, are read back as given, before
# and after the round trip of H02. Nothing is trimmed: the bounded texts, and the unbounded ones
# (an outcome, a goal, a criterion, a task's title, a given note) alike.
def test_h09_bounded_text_is_used_verbatim_and_nothing_is_trimmed():
    queries = _queries()
    texts = (
        "two  spaces\tand a tab\nand a line break, é",
        "  padded  ",
        "\nfirst line is empty\n",
    )
    for field in BOUNDED:
        for text in texts:
            card = good(queries.PendingDecisions, **{field: text})
            assert getattr(card, field) == text, (field, text)
            again = queries.PendingDecisions.model_validate_json(card.model_dump_json())
            assert getattr(again, field) == text, (field, text)
    unbounded = (
        ("OfferedAnswer", "outcome"),
        ("SwarmState", "goal"),
        ("CriterionState", "text"),
        ("TaskState", "title"),
        ("TaskState", "note"),
    )
    for name, field in unbounded:
        cls = getattr(queries, name)
        for text in texts:
            built = good(cls, **{field: text})
            assert getattr(built, field) == text, (name, field, text)
            from_python = cls.model_validate(built.model_dump())
            assert getattr(from_python, field) == text, (name, field, text)
            from_json = cls.model_validate_json(built.model_dump_json())
            assert getattr(from_json, field) == text, (name, field, text)


# H10 — I4, I7: the answers are a list in the order given, each an OfferedAnswer exactly; two
# given as dicts and one as a model; an empty list builds.
def test_h10_the_answers_are_a_list_in_the_order_given_each_an_offered_answer():
    queries = _queries()
    given = [
        _answer().model_dump(),
        _answer(outcome="Revise", requires_text=True).model_dump(),
        _answer(outcome="Ok"),
    ]
    card = good(queries.PendingDecisions, answers=given)
    assert [answer.outcome for answer in card.answers] == ["Approve", "Revise", "Ok"]
    assert all(type(answer) is queries.OfferedAnswer for answer in card.answers)
    assert good(queries.PendingDecisions, answers=[]).answers == []


# H11 — I4: opened_at is an aware time: given as an aware datetime, and on the wire with Z and
# with +02:00, it reads back with the offset it was given, and the round trip holds.
def test_h11_opened_at_is_aware_and_keeps_its_offset_in_python_and_on_the_wire():
    queries = _queries()
    utc, offset = _utc_time(), _offset_time()
    assert good(queries.PendingDecisions, opened_at=utc).opened_at == utc
    assert good(queries.PendingDecisions, opened_at=offset).opened_at.utcoffset() == timedelta(
        hours=2
    )
    for when in (utc, offset):
        wire = json.loads(good(queries.PendingDecisions).model_dump_json())
        wire["opened_at"] = when.isoformat().replace("+00:00", "Z")
        card = queries.PendingDecisions.model_validate_json(json.dumps(wire))
        assert card.opened_at == when and card.opened_at.utcoffset() == when.utcoffset(), when
        again = queries.PendingDecisions.model_validate_json(card.model_dump_json())
        assert again == card, when


# H12 — I8–I10: a whole SwarmState builds; mode reads "swarm"; bounds holds a SwarmBounds exactly,
# given as a dict and as a model; usage holds a SwarmUsage; tasks=[] builds.
def test_h12_a_whole_swarm_state_builds_with_its_bounds_as_a_swarm_bounds():
    queries = _queries()
    import sdlc.contracts.starts as starts

    whole = good(queries.SwarmState)
    assert type(whole) is queries.SwarmState and whole.mode == "swarm"
    assert type(whole.usage) is queries.SwarmUsage
    for bounds in (_bounds(), _bounds().model_dump()):
        state = good(queries.SwarmState, bounds=bounds)
        assert type(state.bounds) is starts.SwarmBounds, type(bounds)
    assert good(queries.SwarmState, tasks=[]).tasks == []


# H13 — I10: the derived figures: criteria_verified counts the two solid verdicts (an agent's
# "done" on the unverified one counts nothing), of three criteria and of five, one per verdict;
# agents_active counts the active sessions, of two sessions and of three; neither name is a field.
def test_h13_criteria_verified_and_agents_active_are_derived_from_the_facts():
    queries = _queries()
    criteria = [
        good(queries.CriterionState, kroker="verified_by_kroker"),
        good(queries.CriterionState, kroker="not_verified_yet", agent_says="done"),
        good(queries.CriterionState, kroker="verified_by_person"),
    ]
    sessions = [
        good(queries.RosterSession),
        good(queries.RosterSession, session_id="ses_2", status="revoked"),
    ]
    state = good(queries.SwarmState, criteria=criteria, roster=sessions)
    assert state.criteria_verified == 2
    assert state.agents_active == 1
    one_of_each = [good(queries.CriterionState, kroker=kroker) for kroker in VERDICTS]
    assert good(queries.SwarmState, criteria=one_of_each).criteria_verified == 2
    three = [*sessions, good(queries.RosterSession, session_id="ses_3")]
    assert good(queries.SwarmState, roster=three).agents_active == 2
    for name in ("criteria_verified", "agents_active"):
        assert name not in state.model_dump(), name
        assert name not in inspect.signature(queries.SwarmState).parameters, name


# H14 — I11–I13: the three board models build alone with every field; each optional one omitted
# reads None; the verifier given as a dict holds a Principal; the five verdicts, the five roles,
# the five columns and the two statuses are each accepted.
def test_h14_the_three_board_models_build_alone_and_take_each_closed_word():
    queries = _queries()
    import sdlc.contracts.principals as principals

    for kroker in VERDICTS:
        assert good(queries.CriterionState, kroker=kroker).kroker == kroker, kroker
    bare = good(queries.CriterionState, agent_says=OMIT, verifier=OMIT)
    assert bare.agent_says is None and bare.verifier is None
    held = good(queries.CriterionState, verifier=_principal().model_dump())
    assert type(held.verifier) is principals.Principal
    for role in ROLES:
        assert good(queries.RosterSession, role=role).role == role, role
    for status in ("active", "revoked"):
        assert good(queries.RosterSession, status=status).status == status, status
    for column in COLUMNS:
        assert good(queries.TaskState, column=column).column == column, column
    task = good(queries.TaskState, claimant=OMIT, lease_expires_at=OMIT, commit=OMIT, note=OMIT)
    assert task.claimant is None and task.lease_expires_at is None
    assert task.commit is None and task.note is None


# H15 — I14: __all__ is exactly the seven names of the contract; each is an attribute of the
# module; for the seven, the signature's parameters are the fields in Part B's order.
def test_h15_the_public_names_are_exact_and_each_signature_is_the_field_order():
    queries = _queries()
    assert list(queries.__all__) == EXPORTED
    for name in EXPORTED:
        assert hasattr(queries, name), name
    for name in SEVEN:
        parameters = list(inspect.signature(getattr(queries, name)).parameters)
        assert parameters == list(FIELDS[name]), name
