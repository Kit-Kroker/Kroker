"""The starts: the inputs a run, a session, a turn, a measurement, a lab run, a revert request or an
automation is started by (R-15, FR-WRK-002, FR-SWM-001, FR-ID-016, FR-FAC-002; T034).

This file pins `sdlc.contracts.starts` against `.workspace/tmp/2026-11-27-p7-T034-contract.md`,
Part C: the twelve classes under test (I13), the eight starts, `Start`, `PinnedDocument`,
`RosterEntry` and `SwarmBounds`. H01-H16 are written by qa-happy (T034); the refusals (C01-C23)
are written by qa-chaos in `tests/contracts/test_starts_chaos.py`, which takes its good instances
from this file's table. The module is imported inside `_starts()`, never at the top of the file,
so that red is one failure per test, each with its type. Every good instance comes from one
table, `BUILDERS`, through `good()`. `Principal` is the package's own (`principals.py`, T033).
"""

import hashlib
import inspect
import json

import pytest
from pydantic import BaseModel, ValidationError


def _starts():
    """The starts, imported inside each test: red is one failure per test, each with its type."""
    import sdlc.contracts.starts as starts

    return starts


# --- T034: H01–H16, written by qa-happy ---


# The good instances: one builder per class, each a function that imports its module and returns
# the instance. Every builder takes overrides; an override of OMIT leaves that field out of it.
OMIT = object()

# A JSON document by value: nested lists and objects, non-ASCII text, a line break, ints, floats,
# booleans and null.
DOCUMENT = {
    "name": "café\nline two",
    "count": 3,
    "ratio": 0.5,
    "enabled": True,
    "nothing": None,
    "steps": [{"id": "a", "after": []}, {"id": "b", "after": ["a"]}],
    "meta": {"tags": ["x", 1, 2.5, False, None]},
}


def _sha(label: str) -> str:
    """A sha of 64 lowercase hex characters, built by hashlib from a label, never typed out."""
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _fields(defaults: dict, overrides: dict) -> dict:
    """The keyword arguments: the defaults, overridden; an override of OMIT leaves its key out."""
    merged = {**defaults, **overrides}
    return {name: value for name, value in merged.items() if value is not OMIT}


def _build(name: str, defaults: dict, overrides: dict):
    """One class of starts.py, built from its defaults with the overrides applied."""
    starts = _starts()
    return getattr(starts, name)(**_fields(defaults, overrides))


def _principal():
    """The starting principal: a Principal of kind person, from the package's principals (I3)."""
    import sdlc.contracts.principals as principals

    return principals.Principal(id="usr_1", kind="person", display_name="Ana")


def _base() -> dict:
    """The two fields every start carries (I3): a project and the starting principal."""
    return {"project_id": "prj_1", "principal": _principal()}


def _document(label: str = "graph", **overrides):
    """A PinnedDocument: the object DOCUMENT by value, with the sha of its label (I6)."""
    return _build("PinnedDocument", {"value": DOCUMENT, "sha": _sha(label)}, overrides)


def _roster_entry(**overrides):
    """A RosterEntry: a builder of the anthropic family, its agent pinned by value (I10)."""
    defaults = {"role": "builder", "agent": _document("agent"), "model_family": "anthropic"}
    return _build("RosterEntry", defaults, overrides)


def _bounds(**overrides):
    """SwarmBounds: the first FR-SWM-001 preset, $20, 20 claims, 2 hours (I10)."""
    defaults = {"budget_usd": 20, "max_claims": 20, "max_wall_clock_hours": 2}
    return _build("SwarmBounds", defaults, overrides)


def _run_fields() -> dict:
    """The fields the two run starts share (I8, I10)."""
    return {
        "source": "console",
        "external_ref": "KRK-12",
        "title": "Build the thing",
        "channel": "browser",
        "rerun_of": "wf-run-0",
        "repository": None,
    }


def _start(**overrides):
    return _build("Start", _base(), overrides)


def _agent_session_start(**overrides):
    return _build("AgentSessionStart", _base(), overrides)


def _graph_start(**overrides):
    defaults = {
        **_base(),
        "company_id": "company_1",
        "mode": "chain",
        **_run_fields(),
        "description": "Make a login page",
        "graph": _document("graph"),
        "agent_config": _document("agent_config", value={"model": "x"}),
        "agent_overrides": _document("agent_overrides", value={}),
        "budget_usd": 10,
        "gate_overrides": {"clarify": {"when": 3}, "review": {"policy": ["x"]}},
    }
    return _build("GraphStart", defaults, overrides)


def _swarm_start(**overrides):
    defaults = {
        **_base(),
        "company_id": "company_1",
        "mode": "swarm",
        **_run_fields(),
        "goal": "Ship the login flow",
        "criteria": ["one", "two", "three"],
        "roster": [
            _roster_entry().model_dump(),
            _roster_entry(role="reviewer", model_family="openai"),
        ],
        "bounds": _bounds(),
        "join_policy": "internal_roles_only",
        "shadow": True,
    }
    return _build("SwarmStart", defaults, overrides)


def _assistant_turn_start(**overrides):
    defaults = {**_base(), "thread_id": "cht_1", "text": "Hello there"}
    return _build("AssistantTurnStart", defaults, overrides)


def _measurement_start(**overrides):
    defaults = {
        **_base(),
        "pipeline_id": "def_1",
        "draft_version": "ver_2",
        "live_version": "ver_1",
        "cases": ["case_1", "case_2"],
    }
    return _build("MeasurementStart", defaults, overrides)


def _lab_start(**overrides):
    defaults = {**_base(), "experiment_id": "exp_1", "case_set": "dev"}
    return _build("LabStart", defaults, overrides)


def _brain_revert_request_start(**overrides):
    defaults = {**_base(), "space_id": "spc_1", "version_id": "ver_9"}
    return _build("BrainRevertRequestStart", defaults, overrides)


def _automation_start(**overrides):
    defaults = {**_base(), "automation_id": "aut_1", "shadow": True}
    return _build("AutomationStart", defaults, overrides)


# The one table of good instances: every test takes its instances from here, through good().
BUILDERS = {
    "Start": _start,
    "GraphStart": _graph_start,
    "SwarmStart": _swarm_start,
    "AgentSessionStart": _agent_session_start,
    "AssistantTurnStart": _assistant_turn_start,
    "MeasurementStart": _measurement_start,
    "LabStart": _lab_start,
    "BrainRevertRequestStart": _brain_revert_request_start,
    "AutomationStart": _automation_start,
    "PinnedDocument": _document,
    "RosterEntry": _roster_entry,
    "SwarmBounds": _bounds,
}


def good(name: str, **overrides):
    """The good instance of the class called name, built by its builder in BUILDERS."""
    return BUILDERS[name](**overrides)


def _wire(name: str, field: str, raw: str, **overrides) -> str:
    """The JSON of a good instance with one top-level field's value replaced by raw JSON text."""
    doc = json.loads(good(name, **overrides).model_dump_json())
    del doc[field]
    return json.dumps(doc)[:-1] + f', "{field}": {raw}}}'


# The twelve classes under test (I13), the eight starts (I11, I8, I10), and the seven of them
# that hold no list or dict at any depth, so that they are hashable (I2, I13).
TWELVE = (
    "Start",
    "GraphStart",
    "SwarmStart",
    "AgentSessionStart",
    "AssistantTurnStart",
    "MeasurementStart",
    "LabStart",
    "BrainRevertRequestStart",
    "AutomationStart",
    "PinnedDocument",
    "RosterEntry",
    "SwarmBounds",
)
EIGHT = TWELVE[1:9]
SIX = (
    "MeasurementStart",
    "LabStart",
    "AssistantTurnStart",
    "BrainRevertRequestStart",
    "AutomationStart",
    "AgentSessionStart",
)
HASHABLE = (
    "Start",
    "AgentSessionStart",
    "AssistantTurnStart",
    "LabStart",
    "BrainRevertRequestStart",
    "AutomationStart",
    "SwarmBounds",
)
# The known token values (I7): FR-WRK-002's sources, lowercased; core.yaml's Channel.
SOURCES = (
    "console",
    "chat",
    "cli",
    "linear",
    "github",
    "slack",
    "sentry",
    "agent",
    "benchmark",
    "automation",
)
CHANNELS = ("browser", "token", "chat_confirm", "notification", "automation", "gateway")
# The five gateway permission roles (I10), and the three FR-SWM-001 presets (I10 as values).
ROLES = ("researcher", "builder", "reviewer", "auditor", "coordinator")
PRESETS = ((20, 20, 2), (40, 30, 4), (80, 60, 8))
# starts.__all__ (I13), exactly.
EXPORTED = [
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
# The field names of each class, in Part B's order (I2, I13).
RUN = ("source", "external_ref", "title", "channel", "rerun_of", "repository")
FIELDS = {
    "Start": ("project_id", "principal"),
    "GraphStart": (
        "project_id",
        "principal",
        "company_id",
        "mode",
        *RUN,
        "description",
        "graph",
        "agent_config",
        "agent_overrides",
        "budget_usd",
        "gate_overrides",
    ),
    "SwarmStart": (
        "project_id",
        "principal",
        "company_id",
        "mode",
        *RUN,
        "goal",
        "criteria",
        "roster",
        "bounds",
        "join_policy",
        "shadow",
    ),
    "AgentSessionStart": ("project_id", "principal"),
    "AssistantTurnStart": ("project_id", "principal", "thread_id", "text"),
    "MeasurementStart": (
        "project_id",
        "principal",
        "pipeline_id",
        "draft_version",
        "live_version",
        "cases",
    ),
    "LabStart": ("project_id", "principal", "experiment_id", "case_set"),
    "BrainRevertRequestStart": ("project_id", "principal", "space_id", "version_id"),
    "AutomationStart": ("project_id", "principal", "automation_id", "shadow"),
    "PinnedDocument": ("value", "sha"),
    "RosterEntry": ("role", "agent", "model_family"),
    "SwarmBounds": ("budget_usd", "max_claims", "max_wall_clock_hours"),
}
# The free-text fields (I9) that a test reads back: (the class, the field).
TEXT_CASES = (
    ("GraphStart", "title"),
    ("GraphStart", "description"),
    ("GraphStart", "external_ref"),
    ("SwarmStart", "goal"),
    ("SwarmStart", "criteria"),
    ("AssistantTurnStart", "text"),
)


# H01 — I2: each of the twelve is a frozen pydantic model: setting an attribute raises; two good
# instances are ==; for the seven hashable ones (I13) they hash equal too.
def test_h01_each_of_the_twelve_is_a_frozen_model_with_value_equality():
    starts = _starts()
    for name in TWELVE:
        instance = good(name)
        assert issubclass(getattr(starts, name), BaseModel), name
        field = next(iter(type(instance).model_fields))
        with pytest.raises(ValidationError):
            setattr(instance, field, getattr(instance, field))
        twin = good(name)
        assert instance == twin, name
        if name in HASHABLE:
            assert hash(instance) == hash(twin), name


# H02 — I2: THE ROUND TRIP, every model: through model_dump and through model_dump_json, each
# reads back == and as exactly its class.
def test_h02_every_one_of_the_twelve_round_trips_through_python_and_through_json():
    starts = _starts()
    for name in TWELVE:
        cls = getattr(starts, name)
        instance = good(name)
        again = cls.model_validate(instance.model_dump())
        assert again == instance and type(again) is cls, name
        from_json = cls.model_validate_json(instance.model_dump_json())
        assert from_json == instance and type(from_json) is cls, name


# H03 — I2: the dump's keys are the field names in Part B's order, and the JSON is the dump.
def test_h03_the_dump_has_the_fields_in_part_b_order_and_the_json_is_the_dump():
    starts = _starts()
    for name in TWELVE:
        instance = good(name)
        assert type(instance) is getattr(starts, name), name
        dumped = instance.model_dump()
        assert list(dumped) == list(FIELDS[name]), name
        assert json.loads(instance.model_dump_json()) == dumped, name


# H04 — I3, I12: the eight are starts, each a subclass of Start; SwarmStart and GraphStart are not
# subclasses of each other; Start's own fields are exactly project_id and principal.
def test_h04_the_eight_are_starts_and_the_two_run_starts_are_apart():
    starts = _starts()
    for name in EIGHT:
        assert issubclass(getattr(starts, name), starts.Start), name
        assert isinstance(good(name), starts.Start), name
    assert not issubclass(starts.SwarmStart, starts.GraphStart)
    assert not issubclass(starts.GraphStart, starts.SwarmStart)
    assert list(starts.Start.model_fields) == ["project_id", "principal"]


# H05 — I8: a whole GraphStart (a run id, a budget, two gate overrides) builds; mode reads
# "chain"; the optional fields read None (or {}) when omitted.
def test_h05_a_whole_graph_start_builds_and_its_optionals_read_none_when_omitted():
    starts = _starts()
    whole = good("GraphStart")
    assert type(whole) is starts.GraphStart
    assert whole.mode == "chain"
    assert whole.external_ref == "KRK-12" and whole.rerun_of == "wf-run-0"
    assert whole.budget_usd == 10 and len(whole.gate_overrides) == 2
    bare = good(
        "GraphStart", external_ref=OMIT, rerun_of=OMIT, budget_usd=OMIT, gate_overrides=OMIT
    )
    assert bare.external_ref is None and bare.rerun_of is None and bare.budget_usd is None
    assert bare.gate_overrides == {}


# H06 — I6: a document of nested lists and objects, non-ASCII text, a line break, ints, floats,
# booleans and null builds and reads back as given; an int stays an int; an empty object builds.
def test_h06_a_pinned_document_holds_a_json_object_by_value():
    starts = _starts()
    doc = good("PinnedDocument")
    assert type(doc) is starts.PinnedDocument
    assert doc.value == DOCUMENT
    assert type(doc.value["count"]) is int
    assert starts.PinnedDocument.model_validate_json(doc.model_dump_json()) == doc
    assert good("PinnedDocument", value={}).value == {}


# H07 — I6, I8: a chain's three documents (graph, agent_config, agent_overrides) each hold a
# PinnedDocument exactly, given as a model and given as a dict.
def test_h07_a_chain_holds_its_three_documents_as_pinned_documents_as_models_or_dicts():
    starts = _starts()
    fields = ("graph", "agent_config", "agent_overrides")
    as_models = {field: _document(field) for field in fields}
    as_dicts = {field: _document(field).model_dump() for field in fields}
    for given in (as_models, as_dicts):
        built = good("GraphStart", **given)
        for field in fields:
            held = getattr(built, field)
            assert type(held) is starts.PinnedDocument, field
            assert held.sha == _sha(field), field


# H08 — I8: the budget: 10, 10.5 and 0 read back as given; omitted reads None; on the wire 10, 0,
# 1e1 and null are accepted and "10" is refused, and a str is refused in Python too.
def test_h08_the_budget_accepts_10_10_5_and_0_and_refuses_a_string_on_both_doors():
    starts = _starts()
    for value in (10, 10.5, 0):
        assert good("GraphStart", budget_usd=value).budget_usd == value
    assert good("GraphStart", budget_usd=OMIT).budget_usd is None
    for raw in ("10", "0", "1e1", "null"):
        built = starts.GraphStart.model_validate_json(_wire("GraphStart", "budget_usd", raw))
        assert type(built) is starts.GraphStart, raw
    with pytest.raises(ValidationError):
        starts.GraphStart.model_validate_json(_wire("GraphStart", "budget_usd", '"10"'))
    with pytest.raises(ValidationError):
        good("GraphStart", budget_usd="10")


# H09 — I7: each of the ten source tokens and each of the six channel tokens is accepted on
# GraphStart and on SwarmStart.
def test_h09_each_source_and_channel_token_is_accepted_on_both_run_starts():
    starts = _starts()
    for name in ("GraphStart", "SwarmStart"):
        assert type(good(name)) is getattr(starts, name), name
        for source in SOURCES:
            assert good(name, source=source).source == source, (name, source)
        for channel in CHANNELS:
            assert good(name, channel=channel).channel == channel, (name, channel)


# H10 — I10: a whole SwarmStart (three criteria in an order, two roster entries, one as a dict and
# one as a model, bounds, a join policy, shadow True and False) builds; mode reads "swarm".
def test_h10_a_whole_swarm_start_builds_with_its_criteria_in_order_and_its_roster_as_models():
    starts = _starts()
    whole = good("SwarmStart")
    assert type(whole) is starts.SwarmStart
    assert whole.mode == "swarm"
    assert whole.criteria == ["one", "two", "three"]
    assert len(whole.roster) == 2
    assert all(type(entry) is starts.RosterEntry for entry in whole.roster)
    assert type(whole.bounds) is starts.SwarmBounds
    assert whole.join_policy == "internal_roles_only"
    assert whole.shadow is True and good("SwarmStart", shadow=False).shadow is False


# H11 — I10: RosterEntry and SwarmBounds build alone; each of the five roles is accepted on
# RosterEntry.role; the three FR-SWM-001 presets build as values.
def test_h11_roster_entry_and_swarm_bounds_build_alone_with_each_role_and_each_preset():
    starts = _starts()
    assert type(good("RosterEntry")) is starts.RosterEntry
    for role in ROLES:
        assert good("RosterEntry", role=role).role == role, role
    for budget, claims, hours in PRESETS:
        preset = {"budget_usd": budget, "max_claims": claims, "max_wall_clock_hours": hours}
        bounds = good("SwarmBounds", **preset)
        assert type(bounds) is starts.SwarmBounds and bounds.model_dump() == preset, budget


# H12 — I11: each of the six is a start built with the base and its own fields; AgentSessionStart
# is the base alone; issubclass(cls, Start) for each.
def test_h12_each_of_the_six_is_a_start_built_with_the_base_and_its_own_fields():
    starts = _starts()
    for name in SIX:
        cls = getattr(starts, name)
        assert issubclass(cls, starts.Start), name
        instance = good(name)
        assert type(instance) is cls, name
        assert list(cls.model_fields) == list(FIELDS[name]), name
    assert list(starts.AgentSessionStart.model_fields) == ["project_id", "principal"]


# H13 — I13: __all__ is exactly the twelve names of the contract; each is an attribute of the
# module; for the twelve classes, the signature's parameters are the fields in Part B's order.
def test_h13_the_public_names_are_exact_and_each_signature_is_the_field_order():
    starts = _starts()
    assert list(starts.__all__) == EXPORTED
    for name in EXPORTED:
        assert hasattr(starts, name), name
    for name in TWELVE:
        parameters = list(inspect.signature(getattr(starts, name)).parameters)
        assert parameters == list(FIELDS[name]), name


# H14 — I9: free text is used verbatim: inner spaces, a tab, a line break and é, and text that
# begins or ends with a space or a line break, are read back as given, before and after the round
# trip of H02.
def test_h14_free_text_is_used_and_read_back_verbatim():
    starts = _starts()
    texts = (
        "two  spaces\tand a tab\nand a line break, é",
        "  padded  ",
        "\nfirst line is empty\n",
    )
    for text in texts:
        for name, field in TEXT_CASES:
            value = [text] if field == "criteria" else text
            instance = good(name, **{field: value})
            assert getattr(instance, field) == value, (name, field, text)
            again = getattr(starts, name).model_validate_json(instance.model_dump_json())
            assert getattr(again, field) == value, (name, field, text)


# H15 — I8, I10: rerun_of reads None when omitted on both run starts; given, it reads back as
# given; on the wire null is accepted and a string is read back as given.
def test_h15_rerun_of_reads_none_when_omitted_and_back_as_given_on_both_run_starts():
    starts = _starts()
    for name in ("GraphStart", "SwarmStart"):
        cls = getattr(starts, name)
        assert good(name, rerun_of=OMIT).rerun_of is None, name
        assert good(name, rerun_of="wf-run-7").rerun_of == "wf-run-7", name
        assert cls.model_validate_json(_wire(name, "rerun_of", "null")).rerun_of is None, name
        wired = cls.model_validate_json(_wire(name, "rerun_of", '"wf-run-7"'))
        assert wired.rerun_of == "wf-run-7", name


# H16 — I8: gate overrides given as a mapping read back equal; omitted reads {}; a gate's name
# written beside gate_overrides at the top level is not a field and is refused (extra_forbidden).
def test_h16_gate_overrides_read_back_as_given_and_default_to_empty():
    starts = _starts()
    given = {"clarify": {"policy": ["x"], "when": 3}, "review": {}}
    assert good("GraphStart", gate_overrides=given).gate_overrides == given
    assert good("GraphStart", gate_overrides=OMIT).gate_overrides == {}
    with pytest.raises(ValidationError) as refused:
        starts.GraphStart.model_validate({**good("GraphStart").model_dump(), "clarify": {}})
    assert {error["type"] for error in refused.value.errors()} == {"extra_forbidden"}


# --- CR-P3-05 (signed §1): a run start names its company and, when brownfield, its repository ---


def _repository(**overrides):
    """A RepositoryRef: an https origin and its base branch, the way a starter names them."""
    defaults = {"url": "https://git.example.test/acme/widgets.git", "base_branch": "main"}
    return _build("RepositoryRef", defaults, overrides)


# H17 - CR-P3-05 §1: a RepositoryRef holds its url and base branch as given, and is frozen.
def test_h17_a_repository_ref_holds_its_url_and_base_branch_as_given_and_is_frozen():
    starts = _starts()
    ref = _repository()
    assert type(ref) is starts.RepositoryRef
    assert ref.url == "https://git.example.test/acme/widgets.git" and ref.base_branch == "main"
    assert ref.model_dump() == {"url": ref.url, "base_branch": "main"}
    with pytest.raises(ValidationError):
        ref.base_branch = "release"


# H18 - CR-P3-05 §1: the base branch is a git ref name: slashes, dots, dashes and digits are read
# back as given.
def test_h18_each_ordinary_ref_name_is_a_base_branch_and_reads_back_as_given():
    for branch in ("main", "release/2026.1", "feature-x", "v1.2.3", "hotfix_9"):
        assert _repository(base_branch=branch).base_branch == branch, branch


# H19 - CR-P3-05 §1: a GraphStart with a repository reads it back as a RepositoryRef, survives a
# JSON round trip, and reads None when none is given (greenfield).
def test_h19_a_graph_start_reads_its_repository_back_and_none_when_greenfield():
    starts = _starts()
    brownfield = good("GraphStart", repository=_repository())
    assert type(brownfield.repository) is starts.RepositoryRef
    again = starts.GraphStart.model_validate_json(brownfield.model_dump_json())
    assert again == brownfield and again.repository == _repository()
    assert good("GraphStart").repository is None
    assert good("GraphStart", repository=None).repository is None


# H20 - CR-P3-05 §1: both run starts carry their company as a plain id, read back as given.
def test_h20_both_run_starts_read_their_company_id_back_as_given():
    for name in ("GraphStart", "SwarmStart"):
        assert good(name, company_id="company_2").company_id == "company_2", name
        assert good(name).company_id == "company_1", name
