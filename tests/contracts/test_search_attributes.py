"""The search attributes: concept §13.1's thirteen run-read-model attributes, ADR-31, FR-HYB-004.

This file pins `sdlc.contracts.search_attributes` against the T037 contract
(`.workspace/tmp/2026-11-27-p7-T037-contract.md`), Part C's happy rows H01-H13: each of the thirteen
attributes by its name, its type, its set-when text verbatim and its self-hosted-only flag (only
`KrokerTitle` carries it), and the module's own type alias, model, registry and `__all__` (S1-S9).
H01-H13 are written by qa-happy (T037); the refusals (C01-C13) are written by qa-chaos in
`tests/contracts/test_search_attributes_chaos.py`. The module is imported inside `_module()`, never
at the top of the file, so that red is one failure per test, each with its type. Every expected
value comes from the one table, `ROWS`, below the helper.
"""

import typing
from collections.abc import Mapping, MutableMapping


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

# The table indexed by name, for the one row a test reads alone.
BY_NAME = {row[0]: row for row in ROWS}

# The concept's four type names, in the order of their first appearance (S1).
TYPES = ("Keyword", "KeywordList", "Text", "Int")

# The module's four public names, in order (S9).
ALL_NAMES = ["SearchAttribute", "SearchAttributeType", "SearchAttributes", "SEARCH_ATTRIBUTES"]

# --- T037: H01–H13, written by qa-happy ---


# H01 — S5: the registry's keys are exactly the thirteen names of the table, in the table's order.
def test_h01_the_registry_holds_exactly_the_thirteen_names_in_the_tables_order():
    search_attributes = _module()
    names = [name for name, _, _, _ in ROWS]
    assert len(names) == 13
    assert list(search_attributes.SEARCH_ATTRIBUTES) == names


# H02 — S2, S5: each of the thirteen, looked up by its name, is a SearchAttribute of that name.
def test_h02_each_of_the_thirteen_by_name_is_a_search_attribute_of_that_name():
    search_attributes = _module()
    for name, _, _, _ in ROWS:
        member = search_attributes.SEARCH_ATTRIBUTES[name]
        assert isinstance(member, search_attributes.SearchAttribute), name
        assert member.name == name, name


# H03 — S1, S2, S5: each of the thirteen has the type its row gives.
def test_h03_each_of_the_thirteen_has_its_rows_type():
    search_attributes = _module()
    for name, type_, _, _ in ROWS:
        assert search_attributes.SEARCH_ATTRIBUTES[name].type == type_, name


# H04 — S3, S5: each of the thirteen's set-when is its row's text, character for character.
def test_h04_each_of_the_thirteen_has_its_rows_set_when_verbatim():
    search_attributes = _module()
    for name, _, set_when, _ in ROWS:
        assert search_attributes.SEARCH_ATTRIBUTES[name].set_when == set_when, name


# H05 — S6: each of the thirteen's self_hosted_only is its row's flag: True for KrokerTitle, False
# for each of the other twelve.
def test_h05_each_of_the_thirteen_has_its_rows_self_hosted_only_flag():
    search_attributes = _module()
    for name, _, _, flag in ROWS:
        member = search_attributes.SEARCH_ATTRIBUTES[name]
        assert member.self_hosted_only is flag, name


# H06 — S6, FR-HYB-004: the names whose flag is True are exactly the one the table flags.
def test_h06_the_only_self_hosted_only_names_are_the_ones_the_table_flags():
    search_attributes = _module()
    registry = search_attributes.SEARCH_ATTRIBUTES
    flagged = [name for name in registry if registry[name].self_hosted_only]
    assert flagged == [name for name, _, _, flag in ROWS if flag]


# H07 — S1: the type alias gives exactly the four names, in order, and each member's type is one of
# them.
def test_h07_the_type_alias_is_exactly_the_four_names_and_each_type_is_among_them():
    search_attributes = _module()
    allowed = typing.get_args(search_attributes.SearchAttributeType)
    assert allowed == TYPES
    for name, _, _, _ in ROWS:
        assert search_attributes.SEARCH_ATTRIBUTES[name].type in allowed, name


# H08 — S6, FR-HYB-004: KrokerTitle on its own is the Text of class B, flagged self-hosted only.
def test_h08_krokertitle_on_its_own_is_text_of_class_b_and_self_hosted_only():
    search_attributes = _module()
    _, type_, set_when, flag = BY_NAME["KrokerTitle"]
    member = search_attributes.SEARCH_ATTRIBUTES["KrokerTitle"]
    assert (member.type, member.set_when, member.self_hosted_only) == (type_, set_when, flag)
    assert flag is True


# H09 — S2, S5: a member built from the table's KrokerTitle row equals the registry's; the
# registry's thirteen members, put in a set, make a set of thirteen (the model is hashable).
def test_h09_a_member_built_from_its_row_equals_the_registrys_and_thirteen_hash_apart():
    search_attributes = _module()
    name, type_, set_when, flag = BY_NAME["KrokerTitle"]
    built = search_attributes.SearchAttribute(
        name=name, type=type_, set_when=set_when, self_hosted_only=flag
    )
    assert built == search_attributes.SEARCH_ATTRIBUTES["KrokerTitle"]
    members = {search_attributes.SEARCH_ATTRIBUTES[name] for name, _, _, _ in ROWS}
    assert len(members) == 13


# H10 — S4: the registry model validates over a dict of the thirteen members; its root holds the
# same keys in the same order, each mapped to an equal member.
def test_h10_the_registry_validates_over_its_thirteen_members_in_the_same_order():
    search_attributes = _module()
    registry = search_attributes.SEARCH_ATTRIBUTES
    given = {name: registry[name] for name, _, _, _ in ROWS}
    validated = search_attributes.SearchAttributes.model_validate(given)
    assert list(validated.root) == [name for name, _, _, _ in ROWS]
    for name, _, _, _ in ROWS:
        assert validated.root[name] == registry[name], name


# H11 — S2, S6: each member dumps exactly four keys (name, type, set_when, self_hosted_only), each
# its row's value; the flag is written for every member, never left to its default.
def test_h11_each_member_dumps_exactly_its_four_keys_with_its_rows_values():
    search_attributes = _module()
    for name, type_, set_when, flag in ROWS:
        dumped = search_attributes.SEARCH_ATTRIBUTES[name].model_dump()
        expected = {"name": name, "type": type_, "set_when": set_when, "self_hosted_only": flag}
        assert dumped == expected, name


# H12 — S9, S1, S4, S5: __all__ is exactly the four names in order, each bound to its kind: a class,
# a Literal alias, a class, and a read-only mapping (a Mapping that is not a MutableMapping).
def test_h12_all_holds_the_four_names_each_bound_to_its_kind():
    search_attributes = _module()
    assert list(search_attributes.__all__) == ALL_NAMES
    assert isinstance(search_attributes.SearchAttribute, type)
    assert typing.get_origin(search_attributes.SearchAttributeType) is typing.Literal
    assert isinstance(search_attributes.SearchAttributes, type)
    registry = search_attributes.SEARCH_ATTRIBUTES
    assert isinstance(registry, Mapping)
    assert not isinstance(registry, MutableMapping)


# H13 — S2: a member whose name and set-when are each ONE character is accepted: the bound is one
# character, not two (the judge's first run, Amendment 6).
def test_h13_a_member_with_one_character_name_and_set_when_is_accepted():
    search_attributes = _module()
    _, type_, _, flag = BY_NAME["KrokerTitle"]
    member = search_attributes.SearchAttribute(
        name="K", type=type_, set_when="s", self_hosted_only=flag
    )
    assert member.name == "K"
    assert member.set_when == "s"
