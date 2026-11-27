"""The search attributes, the refusals: what `sdlc.contracts.search_attributes` must not accept.

Complements `test_search_attributes.py` (the happy path). This file pins the refusals of T037's
Part C, `.workspace/tmp/2026-11-27-p7-T037-contract.md` (concept §13.1's thirteen attributes,
ADR-31, FR-HYB-004; S1, S2, S4, S5), and the one acceptance that completes them (C11: a member
without the flag); C01-C13 are written by qa-chaos. The good member is
`KrokerTitle`'s row of this file's own table, `ROWS`; a variant is a copy of its dict, changed in
the field under test. Where a lenient model would take what a row refuses, the row first proves
that with a model of its own. The module is imported inside `_module()`, never at the top of the
file, so that red is one failure per test, each with its type.
"""

import pytest
from pydantic import ConfigDict, RootModel, ValidationError, create_model


def _module():
    """Imported inside each test: red is one failure per test, each with its type."""
    import sdlc.contracts.search_attributes as search_attributes

    return search_attributes


# Part C's table, one row per attribute, in its order: name, type, set-when (verbatim), flag.
ROWS = (
    ("KrokerCompanyId", "Keyword", "start", False),
    ("KrokerProjectId", "Keyword", "start", False),
    ("KrokerSource", "Keyword", "start", False),
    ("KrokerExternalRef", "Keyword", "start", False),
    ("KrokerGraphSha", "Keyword", "start", False),
    ("KrokerArm", "Keyword", "start", False),
    ("KrokerOutcome", "Keyword", "each outcome change", False),
    ("KrokerPendingKinds", "KeywordList", "a decision opens or closes", False),
    ("KrokerStage", "KeywordList", "stage marks change", False),
    ("KrokerTitle", "Text", "start (class B)", True),
    ("KrokerMode", "Keyword", "start: `chain` or `swarm`", False),
    ("KrokerCriteriaVerified", "Int", "swarm: on each verdict and claim", False),
    ("KrokerClaimsUsed", "Int", "swarm: on each verdict and claim", False),
)

# Row 10, KrokerTitle: the good member.
GOOD_ROW = ROWS[9]
TITLE = GOOD_ROW[0]
GOOD = dict(zip(("name", "type", "set_when", "self_hosted_only"), GOOD_ROW, strict=True))

# --- T037: C01–C13, written by qa-chaos ---


def _good_member(search_attributes):
    """The control: the good dict is accepted, so a refusal is its variant's own."""
    return search_attributes.SearchAttribute.model_validate(dict(GOOD))


def _refused(act, *args) -> list:
    """The act raises exactly ValidationError; its errors."""
    with pytest.raises(ValidationError) as raised:
        act(*args)
    assert type(raised.value) is ValidationError, args
    return raised.value.errors()


def _types(act, *args) -> list:
    return [error["type"] for error in _refused(act, *args)]


# C01 — S1, S2: a type that is none of the four names.
def test_c01_a_type_that_is_none_of_the_four_names_is_refused():
    search_attributes = _module()
    # The oracle: a plain str takes it.
    Lax = create_model("Lax", value=(str, ...))
    assert Lax.model_validate({"value": "keyword"}).value == "keyword"
    _good_member(search_attributes)
    for bad in ("keyword", "Integer", "KEYWORD", "Int ", ""):
        found = _types(search_attributes.SearchAttribute.model_validate, {**GOOD, "type": bad})
        assert found and set(found) == {"literal_error"}, (bad, found)


# C02 — S2: a member takes no fifth key.
def test_c02_one_more_key_is_refused_as_extra():
    search_attributes = _module()
    extra = {"description": "the title"}
    # The oracle: an open model takes the key.
    Open = create_model("Open", __config__=ConfigDict(extra="allow"))
    assert Open.model_validate(extra).model_dump() == extra
    _good_member(search_attributes)
    found = _types(search_attributes.SearchAttribute.model_validate, {**GOOD, **extra})
    assert found == ["extra_forbidden"]


# C03 — S2: name, type and set_when have no default.
def test_c03_a_member_without_name_type_or_set_when_is_refused_as_missing():
    search_attributes = _module()
    # The oracle: a defaulted field takes its absence.
    Defaulted = create_model("Defaulted", value=(str, "given"))
    assert Defaulted.model_validate({}).value == "given"
    _good_member(search_attributes)
    for field in ("name", "type", "set_when"):
        data = {key: value for key, value in GOOD.items() if key != field}
        errors = _refused(search_attributes.SearchAttribute.model_validate, data)
        assert [(e["type"], e["loc"]) for e in errors] == [("missing", (field,))], field


# C04 — S1, S2: a value of the wrong kind, which a lax model refuses too.
def test_c04_a_number_or_a_list_where_a_string_belongs_is_refused():
    search_attributes = _module()
    _good_member(search_attributes)
    for field, bad, kind in (
        ("name", 13, "string_type"),
        ("set_when", ["start"], "string_type"),
        ("type", 1, "literal_error"),
    ):
        found = _types(search_attributes.SearchAttribute.model_validate, {**GOOD, field: bad})
        assert found == [kind], (field, found)


# C05 — S2: the flag is strict.
def test_c05_a_string_or_a_number_is_no_flag():
    search_attributes = _module()
    Lax = create_model("Lax", value=(bool, ...))
    _good_member(search_attributes)
    for bad in ("yes", "true", 1, "1"):
        # The oracle: a lax bool takes it.
        assert Lax.model_validate({"value": bad}).value is True, bad
        data = {**GOOD, "self_hosted_only": bad}
        found = _types(search_attributes.SearchAttribute.model_validate, data)
        assert found == ["bool_type"], (bad, found)


# C06 — S2: name and set_when hold at least one character.
def test_c06_an_empty_name_or_set_when_is_refused():
    search_attributes = _module()
    # The oracle: an unbounded str takes the empty string.
    Unbounded = create_model("Unbounded", value=(str, ...))
    assert Unbounded.model_validate({"value": ""}).value == ""
    _good_member(search_attributes)
    for field in ("name", "set_when"):
        found = _types(search_attributes.SearchAttribute.model_validate, {**GOOD, field: ""})
        assert found == ["string_too_short"], (field, found)


# C07 — S4: a key of the registry is its member's name.
def test_c07_a_key_that_is_not_its_members_name_is_refused():
    search_attributes = _module()
    # The oracle: a registry with no validator takes the wrong key.
    Named = create_model("Named", name=(str, ...))
    Unchecked = RootModel[dict[str, Named]]
    assert Unchecked.model_validate({"KrokerProjectId": GOOD}).root["KrokerProjectId"].name == TITLE
    member = _good_member(search_attributes)
    # The control: the member under its own name is accepted.
    search_attributes.SearchAttributes.model_validate({TITLE: member})
    wrong = {"KrokerProjectId": member}
    assert _types(search_attributes.SearchAttributes.model_validate, wrong) == ["value_error"]


# C08 — S2, S5: a member of the registry is frozen.
def test_c08_assigning_a_members_type_is_refused_and_changes_nothing():
    search_attributes = _module()
    # The oracle: a model that is not frozen takes the assignment.
    thawed = create_model("Thawed", value=(str, ...))(value="Text")
    thawed.value = "Keyword"
    assert thawed.value == "Keyword"
    member = search_attributes.SEARCH_ATTRIBUTES["KrokerTitle"]
    before = member.model_dump()
    assert _types(setattr, member, "type", "Keyword") == ["frozen_instance"]
    assert member.model_dump() == before
    assert search_attributes.SEARCH_ATTRIBUTES["KrokerTitle"].model_dump() == before


# C09 — S5: the registry is a read-only mapping.
def test_c09_a_write_to_or_a_deletion_from_the_registry_raises_type_error():
    search_attributes = _module()

    # The oracle: a plain dict takes the write and the deletion.
    plain = {"KrokerTitle": 1}
    plain["KrokerFake"] = 1
    del plain["KrokerTitle"]
    assert plain == {"KrokerFake": 1}
    registry = search_attributes.SEARCH_ATTRIBUTES
    member = _good_member(search_attributes)
    before = list(registry.items())
    with pytest.raises(TypeError):
        registry["KrokerFake"] = member
    assert list(registry.items()) == before
    with pytest.raises(TypeError):
        del registry["KrokerTitle"]
    assert list(registry.items()) == before


# C10 — S2: a sequence is no member, though it holds the four values in order.
def test_c10_a_sequence_where_a_mapping_is_needed_is_refused():
    search_attributes = _module()
    _good_member(search_attributes)
    found = _types(search_attributes.SearchAttribute.model_validate, list(GOOD_ROW))
    assert found == ["model_type"]


# C11 — S2: the flag's absence is allowed, and means False.
def test_c11_a_member_without_the_flag_is_accepted_and_not_self_hosted_only():
    search_attributes = _module()
    for row in (GOOD_ROW, ROWS[0]):
        data = dict(zip(("name", "type", "set_when"), row[:3], strict=True))
        member = search_attributes.SearchAttribute.model_validate(data)
        assert member.self_hosted_only is False, row[0]


# C12 — S2: name and set_when are strict: bytes are no string.
def test_c12_bytes_on_name_or_set_when_are_refused():
    search_attributes = _module()
    # The oracle: a lax str takes bytes.
    Lax = create_model("Lax", value=(str, ...))
    _good_member(search_attributes)
    for field in ("name", "set_when"):
        bad = GOOD[field].encode()
        assert Lax.model_validate({"value": bad}).value == GOOD[field], field
        found = _types(search_attributes.SearchAttribute.model_validate, {**GOOD, field: bad})
        assert found == ["string_type"], (field, found)


# C13 — S4: the registry's model is frozen.
def test_c13_assigning_the_registry_models_root_is_refused_and_changes_nothing():
    search_attributes = _module()
    # The oracle: a registry model that is not frozen takes the assignment.
    Named = create_model("Named", name=(str, ...))
    thawed = RootModel[dict[str, Named]].model_validate({TITLE: GOOD})
    thawed.root = {}
    assert thawed.root == {}
    members = dict(search_attributes.SEARCH_ATTRIBUTES)
    validated = search_attributes.SearchAttributes.model_validate(members)
    before = list(validated.root.items())
    assert [name for name, _ in before] == [row[0] for row in ROWS]
    assert _types(setattr, validated, "root", {}) == ["frozen_instance"]
    assert list(validated.root.items()) == before
