"""P7 permission oracle (T017, R-11): oracle, spec matrix, operations and tools agree.

`api/permissions.yaml` defines the permissions and their cells; the spec's
"Permission matrix" table in `spec-identity.md` is the human source of the
same roles and cells; every `x-kroker-permission` in the bundled documents and
in the agent-gateway tools must name a permission the oracle defines, and
every defined permission must be declared by at least one of them.

The fixtures under `fixtures/permissions/` are a stand-in oracle, spec,
bundles and tools. Every test that changes them works on a copy (`case`) in
`tmp_path`, never on the fixtures themselves.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml

import scripts.contracts.permissions as pm
from scripts.contracts.bundle import bundle, root_for
from scripts.contracts.permissions import (
    Finding,
    check_permissions,
    load_oracle,
    load_tools,
    parse_matrix,
)

FIXTURES = Path(__file__).parent / "fixtures" / "permissions"
ORACLE, SPEC, TOOLS, DOCUMENTS = "oracle.yaml", "spec/spec-identity.md", "tools", "documents"
ROLES = ("Owner", "Tech lead", "Product owner", "Developer", "Designer", "QA", "Viewer")
NAMES = (
    "project.read",
    "company.update",
    "work.cancel",
    "work.pull",
    "member.manage",
    "audit.read",
    "brain.write",
    "brain.revert",
    "agent.edit",
    "agent.measure",
    "agent.publish",
    "agentsession.create",
)
PSEUDO = ("self", "public", "dataplane.ingest")
UNUSED = "in the oracle but declared by no operation or tool"
UNKNOWN = 'x-kroker-permission "{}" is not a permission in the oracle'
MALFORMED = "x-kroker-permission must be one permission (a non-empty string), not {}"
PROJECTS = "control-plane GET /projects (projects_listProjects)"
COMPANY = "control-plane GET /company"
UNUSABLE = "expected a mapping with the keys roles, permissions and pseudo_permissions"
ROLES_LINE = "roles differ from the spec table: oracle [{oracle}] vs spec [{spec}]"


@pytest.fixture
def case(tmp_path: Path) -> Path:
    """A writable copy of the fixtures: <tmp_path>/case."""
    shutil.copytree(FIXTURES, tmp_path / "case")
    return tmp_path / "case"


def read(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def write(path: Path, data: Any) -> Path:
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def documents(case: Path) -> dict[str, Any]:
    return {plane: read(case / DOCUMENTS / f"{plane}.yaml") for plane in pm.PLANES}


def run(case: Path, given: dict | None = None) -> list[Finding]:
    # The parameter is not named `documents`: that would shadow the helper of the same name.
    return check_permissions(
        case / ORACLE,
        case / SPEC,
        case / TOOLS,
        documents(case) if given is None else given,
    )


def edit_oracle(case: Path, change) -> Path:
    oracle = read(case / ORACLE)
    change(oracle)
    return write(case / ORACLE, oracle)


def replace_spec(case: Path, old: str, new: str) -> Path:
    path = case / SPEC
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"{old!r} must occur exactly once in the spec fixture"
    path.write_text(text.replace(old, new), encoding="utf-8")
    return path


def test_clean_set_passes(case: Path):
    # Oracle, spec table, bundles and tools agree: 15 operations and 2 tools cover every name.
    assert run(case) == []


def test_an_operation_whose_permission_is_not_in_the_oracle_fails(case: Path):
    # A typo in one operation's permission is reported on that operation, by its label.
    docs = documents(case)
    docs["control-plane"]["paths"]["/projects"]["get"]["x-kroker-permission"] = "project.rad"
    write(case / DOCUMENTS / "control-plane.yaml", docs["control-plane"])
    assert run(case, docs) == [Finding(None, f"{PROJECTS}: {UNKNOWN.format('project.rad')}")]


def test_an_unused_oracle_permission_fails(case: Path):
    # Removing the only operation that declares work.cancel leaves it unused.
    docs = documents(case)
    del docs["data-plane"]["paths"]["/runs/{run_id}/cancel"]
    assert run(case, docs) == [Finding(None, f"work.cancel: {UNUSED}")]


def test_a_tool_counts_as_a_use(case: Path):
    # work.pull has no operation; only the board.claim tool declares it, so
    # deleting the tool leaves it unused.
    (case / TOOLS / "board.claim.yaml").unlink()
    assert run(case) == [Finding(None, f"work.pull: {UNUSED}")]


def test_the_role_order_differing_from_the_spec_fails(case: Path):
    # Swapping two roles' ids and names together is a role-order difference only: no cell changes.
    edit_oracle(case, lambda o: o["roles"].__setitem__(slice(1, 3), o["roles"][1:3][::-1]))
    assert run(case) == [
        Finding(
            None,
            ROLES_LINE.format(
                oracle="Owner, Product owner, Tech lead, Developer, Designer, QA, Viewer",
                spec=", ".join(ROLES),
            ),
        ),
    ]


def test_one_cell_differing_from_the_spec_table_fails(case: Path):
    # One cell changed in the oracle is reported against the spec table, by role name.
    edit_oracle(
        case, lambda o: o["permissions"]["work.cancel"]["roles"].__setitem__("tech_lead", "deny")
    )
    assert run(case) == [
        Finding(None, 'work.cancel: Tech lead is "deny" in the oracle, "allow" in the spec table'),
    ]


def test_parse_matrix(case: Path):
    # The table under "Permission matrix" parses to ROLES and NAMES, with every marker form read.
    matrix, findings = parse_matrix((case / SPEC).read_text(encoding="utf-8"))
    assert findings == []
    assert matrix is not None
    assert matrix.roles == ROLES
    assert tuple(matrix.cells) == NAMES
    assert matrix.cells["agent.edit"]["Developer"] == "allow"
    assert matrix.cells["agent.measure"]["Developer"] == "allow"
    assert matrix.cells["agent.publish"]["Developer"] == "deny"
    for name in ("agent.edit", "agent.measure", "agent.publish"):
        assert matrix.cells[name]["Product owner"] == "deny"
    assert matrix.cells["agentsession.create"] == {
        "Owner": "allow",
        "Tech lead": "allow",
        "Product owner": "self",
        "Developer": "self",
        "Designer": "self",
        "QA": "self",
        "Viewer": "deny",
    }
    assert matrix.cells["audit.read"]["Tech lead"] == "own"
    assert matrix.cells["member.manage"]["Tech lead"] == "not_owner"
    assert matrix.cells["company.update"]["Owner"] == "company_owner"
    assert matrix.cells["brain.revert"]["QA"] == "unprotected"
    assert parse_matrix("# nothing here\n") == (
        None,
        [Finding(None, 'no "Permission matrix" heading in the spec file')],
    )


def test_load_oracle(case: Path, tmp_path: Path):
    # The oracle loads with its three top-level keys; a missing file is one finding on its path.
    oracle, findings = load_oracle(case / ORACLE)
    assert findings == []
    assert list(oracle) == ["roles", "permissions", "pseudo_permissions"]
    missing = tmp_path / "nowhere.yaml"
    assert load_oracle(missing) == (None, [Finding(missing, "permission oracle not found")])


def test_load_tools(case: Path, tmp_path: Path):
    # Only YAML files are tools: README.md and decoy.txt are not read;
    # a missing directory is empty.
    tools, findings = load_tools(case / TOOLS)
    assert findings == []
    assert [(t.path.name, t.permission) for t in tools] == [
        ("board.claim.yaml", "work.pull"),
        ("brain.write.yaml", "brain.write"),
    ]
    assert load_tools(tmp_path / "nowhere") == ([], [])


def test_main(case: Path, tmp_path: Path, monkeypatch, capsys):
    # main bundles each plane (faked here from the fixture documents) and checks the whole set.
    def fake_bundle(root, output: Path) -> Path:
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(FIXTURES / DOCUMENTS / f"{Path(root).parent.name}.yaml", output)
        return output

    monkeypatch.setattr(pm, "ORACLE_FILE", case / ORACLE)
    monkeypatch.setattr(pm, "SPEC_FILE", case / SPEC)
    monkeypatch.setattr(pm, "TOOLS_DIR", case / TOOLS)
    monkeypatch.setattr(pm, "output_for", lambda plane: tmp_path / "bundles" / f"{plane}.yaml")
    monkeypatch.setattr(pm, "bundle", fake_bundle)

    assert pm.main() == 0
    assert capsys.readouterr().out == (
        "permissions ok: 12 permissions, 3 pseudo-permissions, 7 roles; "
        "declared by 15 operations and 2 tools\n"
    )

    (case / TOOLS / "board.claim.yaml").unlink()
    assert pm.main() == 1
    assert capsys.readouterr().out == f"work.pull: {UNUSED}\n"


def test_the_real_oracle_agrees_with_the_real_spec_table(tmp_path: Path):
    # Against the real files with no bundles and no tools: every defined name is unused, and
    # nothing else is reported. The real spec table matches the oracle's roles and cells.
    oracle = read(pm.ORACLE_FILE)
    defined = len(oracle["permissions"]) + len(oracle["pseudo_permissions"])
    findings = check_permissions(pm.ORACLE_FILE, pm.SPEC_FILE, tmp_path / "no-tools", {})
    assert len(findings) == defined, [str(f) for f in findings]
    assert all(f.path is None and f.message.endswith(UNUSED) for f in findings)

    matrix, parse_findings = parse_matrix(pm.SPEC_FILE.read_text(encoding="utf-8"))
    assert parse_findings == []
    assert matrix is not None
    assert matrix.roles == ROLES
    assert set(matrix.cells) == set(oracle["permissions"])
    assert all(len(cells) == 7 for cells in matrix.cells.values())


def test_the_real_contract_declares_no_unknown_permission(tmp_path: Path):
    # Bundle the real planes and check them against the real oracle, spec table and tools:
    # every defined permission is declared and no unknown permission is declared.
    for plane in pm.PLANES:
        bundle(root_for(plane), tmp_path / f"{plane}.yaml")
    documents_ = {plane: read(tmp_path / f"{plane}.yaml") for plane in pm.PLANES}
    findings = check_permissions(pm.ORACLE_FILE, pm.SPEC_FILE, pm.TOOLS_DIR, documents_)
    assert findings == [], [str(f) for f in findings]


# --- qa-chaos (T017): where the permission check could go wrong ---------------------------

KEY = "x-kroker-permission"
_DELETE = object()  # stands for "the key is absent"
# fmt: off
BAD_KINDS = [
    (["project.read"], "a list"), ({"name": "project.read"}, "a mapping"), (None, "null"),
    (True, "a boolean"), (1, "a number"), (1.5, "a number"), ("", "a blank string"),
    ("   ", "a blank string"), (_DELETE, "missing"),
]
# fmt: on
THREE_AGENT = ("agent.edit", "agent.measure", "agent.publish")
UNUSED_SIX = (*THREE_AGENT, "brain.revert", "dataplane.ingest", "work.cancel")
CANCEL_ROW = "| ○ own | ○ own | ○ own | ○ own | — |"
AGENT_ROW = "| ● / ● / ● | ● / ● / ● | — | ● / ● / — |"
READ_ROW = "| `project.read` | see the project | ● |"
CANNOT_READ_YAML = "cannot be read as YAML"


def _put(op: dict, value: Any) -> None:
    if value is _DELETE:
        del op[KEY]
    else:
        op[KEY] = value


def _unused(*names: str) -> list[Finding]:
    return [Finding(None, f"{n}: {UNUSED}") for n in names]


def _roles_line(*oracle: str) -> Finding:
    return Finding(None, ROLES_LINE.format(oracle=", ".join(oracle), spec=", ".join(ROLES)))


def _mutate_oracle(case: Path, change) -> None:
    path = case / ORACLE
    data = read(path)
    result = change(data)
    write(path, data if result is None else result)


def _set(*keys_and_value):
    *keys, value = keys_and_value

    def change(o):
        target = o
        for key in keys[:-1]:
            target = target[key]
        if value is _DELETE:
            del target[keys[-1]]
        else:
            target[keys[-1]] = value

    return change


def _drop(*keys):
    return _set(*keys, _DELETE)


def _append(key, value):
    return lambda o: o[key].append(value)


def _rename_viewer(o):
    cells = o["permissions"]["work.cancel"]["roles"]
    o["permissions"]["work.cancel"]["roles"] = {
        ("resarcher" if k == "viewer" else k): v for k, v in cells.items()
    }


def _drop_designer(o):
    del o["roles"][4]
    for entry in o["permissions"].values():
        entry["roles"].pop("designer", None)


@pytest.mark.parametrize(("value", "kind"), BAD_KINDS)
def test_a_permission_that_is_not_a_non_empty_string_is_malformed(case: Path, value, kind: str):
    docs = documents(case)
    _put(docs["control-plane"]["paths"]["/projects"]["get"], value)
    assert run(case, docs) == [Finding(None, f"{PROJECTS}: {MALFORMED.format(kind)}")]


@pytest.mark.parametrize(
    "value",
    [
        "project.rad",
        "Project.read",
        "project.read ",
        " dataplane.ingest",
        "project",
        "dataplane.ingests",
    ],
)
def test_a_string_that_is_not_a_permission_is_unknown_compared_exactly(case: Path, value: str):
    docs = documents(case)
    docs["control-plane"]["paths"]["/company"]["get"][KEY] = value
    assert run(case, docs) == [Finding(None, f"{COMPANY}: {UNKNOWN.format(value)}")]


@pytest.mark.parametrize("where", ["path-item", "schema"])
def test_only_an_operations_own_key_counts(case: Path, where: str):
    docs = documents(case)
    doc = docs["control-plane"]
    del doc["paths"]["/me/preferences"]["get"]
    if where == "path-item":
        doc["paths"]["/me/preferences"][KEY] = "self"
    else:
        doc["components"]["schemas"]["Holder"][KEY] = "self"
    assert run(case, docs) == _unused("self")


@pytest.mark.parametrize("method", ["put", "post", "delete", "patch", "head", "options", "trace"])
def test_every_method_is_an_operation_and_the_label_names_it(case: Path, method: str):
    docs = documents(case)
    docs["control-plane"]["paths"]["/x/{id}"] = {method: {KEY: "nowhere.read"}}
    label = f"control-plane {method.upper()} /x/{{id}}"
    assert run(case, docs) == [Finding(None, f"{label}: {UNKNOWN.format('nowhere.read')}")]


_WITH_ID = {KEY: "nowhere.read"}


@pytest.mark.parametrize(
    ("operation", "message"),
    [
        ({"operationId": 5, **_WITH_ID}, UNKNOWN.format("nowhere.read")),
        ({"operationId": "   ", **_WITH_ID}, UNKNOWN.format("nowhere.read")),
        ({"operationId": None, **_WITH_ID}, UNKNOWN.format("nowhere.read")),
        (None, MALFORMED.format("missing")),
    ],
    ids=["id-number", "id-blank", "id-null", "operation-not-a-mapping"],
)
def test_a_bad_operation_id_is_left_out_of_the_label(case: Path, operation, message: str):
    docs = documents(case)
    docs["control-plane"]["paths"]["/x/{id}"] = {"get": operation}
    assert run(case, docs) == [Finding(None, f"control-plane GET /x/{{id}}: {message}")]


def test_paths_that_is_not_a_mapping_holds_no_operation(case: Path):
    docs = documents(case)
    docs["control-plane"]["paths"] = "none"
    expected = _unused(
        "agentsession.create", "audit.read", "company.update", "member.manage",
        "project.read", "public", "self",
    )  # fmt: skip
    assert run(case, docs) == expected


@pytest.mark.parametrize("item", [None, {}, {"summary": "no method here"}])
def test_a_path_item_without_a_method_is_no_operation(case: Path, item):
    docs = documents(case)
    docs["control-plane"]["paths"]["/x"] = item
    assert run(case, docs) == []


def test_a_document_key_that_is_not_a_plane_is_reported(case: Path):
    docs = {**documents(case), "other": {"paths": {}}}
    assert run(case, docs) == [Finding(None, 'not a plane: "other"')]


def _tool(case: Path, name: str = "brain.write.yaml") -> Path:
    return case / TOOLS / name


def test_a_tool_without_a_permission_is_malformed(case: Path):
    tool = _tool(case)
    data = read(tool)
    del data[KEY]
    write(tool, data)
    assert run(case) == [Finding(tool, MALFORMED.format("missing"))]


def test_a_tool_naming_an_unknown_permission_is_reported_on_its_file(case: Path):
    tool = _tool(case, "x.yml")
    tool.write_text("name: x\nx-kroker-permission: work.pul\n", encoding="utf-8")
    assert run(case) == [Finding(tool, UNKNOWN.format("work.pul"))]


@pytest.mark.parametrize(("value", "kind"), BAD_KINDS)
def test_a_malformed_tool_permission_is_no_use(case: Path, value, kind: str):
    tool = _tool(case, "board.claim.yaml")
    data = read(tool)
    _put(data, value)
    write(tool, data)
    assert run(case) == [Finding(tool, MALFORMED.format(kind)), *_unused("work.pull")]


@pytest.mark.parametrize("content", ["- a\n- b\n", "just a string\n", ""])
def test_a_tool_file_that_is_not_a_mapping_is_reported(case: Path, content: str):
    tool = _tool(case)
    tool.write_text(content, encoding="utf-8")
    assert run(case) == [Finding(tool, "expected a mapping (the tool is a JSON Schema document)")]


def test_an_unreadable_tool_file_is_one_finding(case: Path):
    tool = _tool(case)
    tool.write_text("name: [unclosed\n", encoding="utf-8")
    findings = run(case)
    assert [f.path for f in findings] == [tool]
    assert findings[0].message.startswith(CANNOT_READ_YAML)


def test_tools_are_found_at_any_depth_and_only_as_yaml(case: Path):
    deep = _tool(case, "nested/deep/a.yaml")
    deep.parent.mkdir(parents=True)
    deep.write_text("name: a\nx-kroker-permission: nowhere.read\n", encoding="utf-8")
    assert run(case) == [Finding(deep, UNKNOWN.format("nowhere.read"))]
    deep.unlink()
    for name in ("x.json", "x.txt"):
        _tool(case, name).write_text("x-kroker-permission: nowhere.read\n", encoding="utf-8")
    assert run(case) == []


def test_a_missing_tools_directory_leaves_only_what_no_tool_declared(case: Path):
    shutil.rmtree(case / TOOLS)
    assert run(case) == _unused("work.pull")


def test_a_second_tool_declaring_the_same_permission_is_fine(case: Path):
    _tool(case, "other.yaml").write_text(
        "name: o\nx-kroker-permission: work.pull\n", encoding="utf-8"
    )
    assert run(case) == []


ON_ORACLE = "O"  # marks a finding on the oracle file
_BAD_ROLE = "role 1: expected a mapping with the keys id and name"
_NOT_DECLARED = "work.cancel: expected a mapping with the keys what and roles"
_CELL_LIST = "allow, deny, own, not_owner, unprotected, company_owner, self"


def _case(id_: str, change, message: str, *more: tuple[str | None, str]):
    return pytest.param(change, [(ON_ORACLE, message), *more], id=id_)


def _on_cancel(*keys_and_value):
    return _set("permissions", "work.cancel", *keys_and_value)


_dup_owner = _append("roles", {"id": "owner", "name": "Owner again"})
_deny_tech_lead = _set("permissions", "work.cancel", "roles", "tech_lead", "deny")


def _role0(value):
    return _set("roles", 0, value)


def _pseudo(*keys_and_value):
    return _set("pseudo_permissions", *keys_and_value)  # a bare value replaces the whole section


_ID = "role 1: id must be a non-empty string, not {}"
_NAME = "role 1 (owner): name must be a non-empty string, not {}"
_WHAT = "work.cancel: what must be a non-empty string, not {}"
_SELF = "self: expected a mapping with the key what"
_PERM_NAME_5 = "permission name 5 is not a non-empty string"
_CANCEL_ROLES = "work.cancel: roles must be a mapping"
_NO_TECH_LEAD = "work.cancel: Tech lead has no cell in the oracle; the spec table says allow"
_NO_VIEWER = "work.cancel: Viewer has no cell in the oracle; the spec table says deny"
_BOTH = "project.read: is both a permission and a pseudo-permission"

# fmt: off
SHAPES = [
    _case("list", lambda o: ["roles"], UNUSABLE),
    _case("no-pseudo", _drop("pseudo_permissions"), UNUSABLE),
    _case("extra-key", _set("notes", "free"), UNUSABLE),
    _case("roles-not-list", _set("roles", "none"), "roles must be a list"),
    _case("perms-not-map", _set("permissions", "none"), "permissions must be a mapping"),
    _case("pseudo-not-map", _pseudo("none"), "pseudo_permissions must be a mapping"),
    _case("role-string", _role0("owner"), _BAD_ROLE),
    _case("role-no-name", _role0({"id": "owner"}), _BAD_ROLE),
    _case("role-extra", _role0({"id": "owner", "name": "Owner", "note": "x"}), _BAD_ROLE),
    _case("id-number", _role0({"id": 5, "name": "Owner"}), _ID.format("a number")),
    _case("id-blank", _role0({"id": "  ", "name": "Owner"}), _ID.format("a blank string")),
    _case("id-null", _role0({"id": None, "name": "Owner"}), _ID.format("null")),
    _case("name-number", _role0({"id": "owner", "name": 5}), _NAME.format("a number")),
    _case("name-null", _role0({"id": "owner", "name": None}), _NAME.format("null")),
    _case("dup-id", _dup_owner, "role 8: id 'owner' is declared more than once"),
    _case("dup-name", _append("roles", {"id": "boss", "name": "Owner"}),
          "role 8: name 'Owner' is declared more than once"),
    _case("name-whitespace-dup", _set("roles", 6, "name", "Tech   lead"),
          "role 7: name 'Tech   lead' is declared more than once"),
    _case("cell-not-compared", lambda o: [_dup_owner(o), _deny_tech_lead(o)] and None,
          "role 8: id 'owner' is declared more than once"),
    _case("only-bad-role", _set("roles", [{"id": 5, "name": None}]), _ID.format("a number")),
    _case("perm-name-5", _set("permissions", 5, {"what": "x", "roles": {}}), _PERM_NAME_5),
    _case("perm-none", _on_cancel(None), _NOT_DECLARED),
    _case("perm-no-what", _on_cancel({"roles": {}}), _NOT_DECLARED),
    _case("perm-extra", _on_cancel({"what": "x", "roles": {}, "note": 1}), _NOT_DECLARED),
    _case("what-number", _on_cancel("what", 5), _WHAT.format("a number")),
    _case("roles-null", _on_cancel("roles", None), _CANCEL_ROLES),
    _case("roles-list", _on_cancel("roles", ["allow"]), _CANCEL_ROLES),
    _case("undeclared-role", _rename_viewer, "work.cancel: role 'resarcher' is not a declared role",
          (None, _NO_VIEWER)),
    pytest.param(_drop("permissions", "work.cancel", "roles", "tech_lead"),
                 [(None, _NO_TECH_LEAD)], id="cell-missing"),
    _case("pseudo-none", _pseudo("self", None), _SELF),
    _case("pseudo-why", _pseudo("self", {"why": "x"}), _SELF),
    _case("pseudo-what-null", _pseudo("self", {"what": None}),
          "self: what must be a non-empty string, not null"),
    _case("both-kinds", _pseudo("project.read", {"what": "x"}), _BOTH),
    _case("pseudo-name-5", _pseudo(5, {"what": "x"}), _PERM_NAME_5),
]
# fmt: on


@pytest.mark.parametrize(("change", "items"), SHAPES)
def test_a_malformed_oracle_is_reported_where_it_is(case: Path, change, items):
    _mutate_oracle(case, change)
    where = {"O": case / ORACLE, "S": case / SPEC, None: None}
    assert run(case) == [Finding(where[w], message) for w, message in items]


# fmt: off
@pytest.mark.parametrize(
    ("bad", "printed"),
    [("maybe", "'maybe'"), ("Allow", "'Allow'"), (True, "True"), (None, "None"), (5, "5"),
     (["allow"], "['allow']")],
)
# fmt: on
def test_a_cell_that_is_not_one_of_the_cells_is_reported_once_and_not_compared(case, bad, printed):
    _mutate_oracle(case, _on_cancel("roles", "tech_lead", bad))
    message = f"work.cancel: cell for tech_lead must be one of {_CELL_LIST}, not {printed}"
    assert run(case) == [Finding(case / ORACLE, message)]


@pytest.mark.parametrize("content", ["roles: [unclosed\n", b"\xff\xfe roles"])
def test_an_unreadable_oracle_is_one_finding(case: Path, content):
    path = case / ORACLE
    path.write_bytes(content if isinstance(content, bytes) else content.encode())
    findings = run(case)
    assert [f.path for f in findings] == [path]
    assert findings[0].message.startswith(CANNOT_READ_YAML)


def test_a_missing_oracle_is_one_finding(case: Path):
    path = case / "nowhere.yaml"
    findings = check_permissions(path, case / SPEC, case / TOOLS, documents(case))
    assert findings == [Finding(path, "permission oracle not found")]


# fmt: off
@pytest.mark.parametrize(
    ("change", "oracle_names"),
    [
        (_set("roles", 1, "name", "Tech Lead"), ("Owner", "Tech Lead", *ROLES[2:])),
        (_append("roles", {"id": "guest", "name": "Guest"}), (*ROLES, "Guest")),
        (_drop_designer, (*ROLES[:4], *ROLES[5:])),
        (_set("roles", 1, "name", "Tech   lead"), None),  # whitespace is collapsed: no difference
    ],
    ids=["renamed-by-case", "extra-role", "missing-role-and-its-cells", "whitespace-collapsed"],
)
# fmt: on
def test_a_role_list_that_differs_is_one_finding_and_no_cell_one(case: Path, change, oracle_names):
    _mutate_oracle(case, change)
    assert run(case) == ([] if oracle_names is None else [_roles_line(*oracle_names)])


@pytest.mark.parametrize(
    ("name", "role_id", "role", "cell"),
    [
        ("company.update", "owner", "Owner", "company_owner"),
        ("member.manage", "tech_lead", "Tech lead", "not_owner"),
        ("audit.read", "tech_lead", "Tech lead", "own"),
        ("work.cancel", "product_owner", "Product owner", "own"),
        ("brain.revert", "qa", "QA", "unprotected"),
        ("agentsession.create", "developer", "Developer", "self"),
        ("agent.publish", "developer", "Developer", "deny"),
        ("agent.publish", "owner", "Owner", "allow"),
    ],
)
def test_every_cell_kind_is_compared_with_the_table(case: Path, name, role_id, role, cell):
    other = "allow" if cell == "deny" else "deny"
    _mutate_oracle(case, _set("permissions", name, "roles", role_id, other))
    expected = f'{name}: {role} is "{other}" in the oracle, "{cell}" in the spec table'
    assert run(case) == [Finding(None, expected)]


def test_a_permission_only_the_oracle_defines_is_reported_with_its_use(case: Path):
    cells = {role["id"]: "allow" for role in read(case / ORACLE)["roles"]}
    _mutate_oracle(case, _set("permissions", "extra.read", {"what": "x", "roles": cells}))
    assert run(case) == [
        Finding(None, "extra.read: in the oracle but not in the spec table"),
        *_unused("extra.read"),
    ]


def test_a_permission_only_the_spec_table_holds_is_reported_after_the_oracle_ones(case: Path):
    replace_spec(case, "| `work.pull` |", "| `lab.rules.edit` |")
    assert run(case) == [
        Finding(None, "work.pull: in the oracle but not in the spec table"),
        Finding(None, "lab.rules.edit: in the spec table but not in the oracle"),
    ]


_NO_HEADING = 'no "Permission matrix" heading in the spec file'
_NO_TABLE = 'no table under the "Permission matrix" heading'
_HEADER = "| Permission | What it allows | Owner | Tech lead |"
_SEPARATOR = "|---|---|---|---|---|---|---|---|---|"


_FULL_HEADER = (
    "| Permission | What it allows | Owner | Tech lead | Product owner "
    "| Developer | Designer | QA | Viewer |"
)
_HEADER_MSG = (
    'the table\'s header must start with the columns "Permission" and "What it allows", '
    "then one per role"
)


# fmt: off
@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("### Permission matrix", "### Permissions", _NO_HEADING),
        (_HEADER, "| Permission | Meaning | Owner | Tech lead |", _HEADER_MSG),
        (_FULL_HEADER, "| Permission | What it allows |", _HEADER_MSG),
        ("| Owner | Tech lead | Product owner |", "| Owner | Owner | Product owner |",
         "a role is a column of the table more than once"),
        (_SEPARATOR, "|---|---|---|---|---|---|---|—|—|",
         "the table's second row must separate its header from its rows"),
        (_SEPARATOR, "|---|---|---|---|---|---|---|",
         "the table's second row must separate its header from its rows"),
    ],
)
# fmt: on
def test_an_unusable_table_is_one_finding_and_usage_is_still_judged(case: Path, old, new, message):
    replace_spec(case, old, new)
    assert run(case) == [Finding(case / SPEC, message)]


def test_a_table_without_rows_is_no_table(case: Path):
    path = case / SPEC
    lines = path.read_text(encoding="utf-8").splitlines()
    kept = [ln for ln in lines if not ln.startswith("| `") or "not.in.matrix" in ln]
    path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    assert run(case) == [Finding(path, _NO_TABLE)]


@pytest.mark.parametrize(
    ("new", "found"), [(CANCEL_ROW.removesuffix(" — |"), 8), (CANCEL_ROW + " ● |", 10)]
)
def test_a_row_with_the_wrong_number_of_cells_is_one_finding(case: Path, new: str, found: int):
    replace_spec(case, CANCEL_ROW, new)
    assert run(case) == [Finding(case / SPEC, f"row 3: expected 9 cells, found {found}")]


# fmt: off
@pytest.mark.parametrize(
    ("old", "new", "row_message", "name"),
    [
        ("| `project.read` | see the project |", "| project.read | see the project |",
         "row 1: no permission name in its first cell", "project.read"),
        ("| `work.pull` | pull a task", "| `work.cancel` | pull a task",
         "row 4: work.cancel is in the table more than once", "work.pull"),
    ],
    ids=["no-backticked-name", "name-repeated"],
)
# fmt: on
def test_a_bad_row_hides_its_name(case: Path, old: str, new: str, row_message: str, name: str):
    replace_spec(case, old, new)
    assert run(case) == [
        Finding(case / SPEC, row_message),
        Finding(None, f"{name}: in the oracle but not in the spec table"),
    ]


@pytest.mark.parametrize(
    "marker", ["○ sometimes", "✔", "-", "–", "● company owner", "● / ● / ●", "● / ○ own"]
)
def test_an_unknown_marker_is_reported_and_its_cell_is_not_compared(case: Path, marker: str):
    replace_spec(case, READ_ROW, f"| `project.read` | see the project | {marker} |")
    assert run(case) == [
        Finding(case / SPEC, f'row 1 (project.read), Owner: unknown marker "{marker}"')
    ]


def test_a_cell_with_too_few_markers_for_a_compound_row_is_reported(case: Path):
    replace_spec(case, AGENT_ROW, AGENT_ROW.replace("● / ● / — |", "● / ● |"))
    assert run(case) == [
        Finding(
            case / SPEC,
            "row 9 (agent.edit / agent.measure / agent.publish), Developer: "
            "2 markers for 3 permissions",
        )
    ]


def test_one_marker_in_a_compound_row_holds_for_each_of_its_permissions(case: Path):
    replace_spec(case, AGENT_ROW, "| ● / ● / ● | ● / ● / ● | ○ own | ● / ● / — |")
    assert run(case) == [
        Finding(None, f'{name}: Product owner is "deny" in the oracle, "own" in the spec table')
        for name in THREE_AGENT
    ]
    for name in THREE_AGENT:
        _mutate_oracle(case, _set("permissions", name, "roles", "product_owner", "own"))
    assert run(case) == []


def test_extra_spaces_inside_a_cell_do_not_matter(case: Path):
    replace_spec(case, READ_ROW, "| `project.read` | see the project |  ●  |")
    assert run(case) == []


def _with_spec(case: Path, spec_file: Path) -> list[Finding]:
    return check_permissions(case / ORACLE, spec_file, case / TOOLS, documents(case))


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (None, "not found"),
        (b"", _NO_HEADING),
        (b"\xff\xfe ### Permission matrix\n", "cannot be read as text"),
    ],
    ids=["missing", "empty", "not-utf8"],
)
def test_a_spec_file_that_cannot_be_used_is_one_finding(case: Path, content, message: str):
    path = case / "other-spec.md"
    if content is not None:
        path.write_bytes(content)
    findings = _with_spec(case, path)
    assert [f.path for f in findings] == [path]
    assert findings[0].message.startswith(message)


def _bundle_dir(tmp_path: Path, monkeypatch) -> Path:
    directory = tmp_path / "bundles"
    monkeypatch.setattr(pm, "output_for", lambda plane: directory / f"{plane}.yaml")
    return directory


def test_missing_bundles_then_existing_ones(case, tmp_path, monkeypatch):
    directory = _bundle_dir(tmp_path, monkeypatch)
    expected = [Finding(directory / f"{plane}.yaml", "bundle not found") for plane in pm.PLANES]
    assert check_permissions(case / ORACLE, case / SPEC, case / TOOLS) == expected
    shutil.copytree(FIXTURES / DOCUMENTS, directory)
    assert check_permissions(case / ORACLE, case / SPEC, case / TOOLS) == []


def test_unusable_bundles_are_reported_then_the_unused_permissions(case, tmp_path, monkeypatch):
    directory = _bundle_dir(tmp_path, monkeypatch)
    shutil.copytree(FIXTURES / DOCUMENTS, directory)
    (directory / "data-plane.yaml").write_text("- a\n", encoding="utf-8")
    (directory / "ingest.yaml").write_text("paths: [unclosed\n", encoding="utf-8")
    findings = check_permissions(case / ORACLE, case / SPEC, case / TOOLS)
    assert findings[0] == Finding(
        directory / "data-plane.yaml", "expected a mapping (an OpenAPI document)"
    )
    assert findings[1].path == directory / "ingest.yaml"
    assert findings[1].message.startswith(CANNOT_READ_YAML)
    assert findings[2:] == _unused(*UNUSED_SIX)


def test_findings_come_in_the_documented_order_and_are_deterministic(case: Path):
    _mutate_oracle(case, _set("permissions", "work.cancel", "what", 5))
    _mutate_oracle(case, _append("roles", {"id": "guest", "name": "Guest"}))
    _mutate_oracle(case, _set("permissions", "work.cancel", "roles", "tech_lead", "deny"))
    replace_spec(case, READ_ROW, "| `project.read` | see the project | ✔ |")
    tool = _tool(case, "x.yml")
    tool.write_text("name: x\nx-kroker-permission: work.pul\n", encoding="utf-8")
    docs = documents(case)
    docs["control-plane"]["paths"]["/projects"]["get"][KEY] = "project.rad"
    del docs["control-plane"]["paths"]["/me/preferences"]["get"]
    expected = [
        Finding(case / ORACLE, "work.cancel: what must be a non-empty string, not a number"),
        Finding(case / SPEC, 'row 1 (project.read), Owner: unknown marker "✔"'),
        _roles_line(*ROLES, "Guest"),
        Finding(None, 'work.cancel: Tech lead is "deny" in the oracle, "allow" in the spec table'),
        Finding(None, f"{PROJECTS}: {UNKNOWN.format('project.rad')}"),
        Finding(tool, UNKNOWN.format("work.pul")),
        *_unused("self"),
    ]
    assert run(case, docs) == expected
    assert run(case, docs) == run(case, docs)


def test_main_checks_the_other_planes_when_one_fails_to_bundle(case, tmp_path, monkeypatch, capsys):
    from scripts.contracts.bundle import BundleError
    def fake_bundle(root, output: Path) -> Path:
        if "/data-plane/" in str(root):
            raise BundleError("redocly bundle failed for /x/data-plane/openapi.yaml")
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(FIXTURES / DOCUMENTS / f"{Path(root).parent.name}.yaml", output)
        return output

    monkeypatch.setattr(pm, "ORACLE_FILE", case / ORACLE)
    monkeypatch.setattr(pm, "SPEC_FILE", case / SPEC)
    monkeypatch.setattr(pm, "TOOLS_DIR", case / TOOLS)
    monkeypatch.setattr(pm, "output_for", lambda plane: tmp_path / "bundles" / f"{plane}.yaml")
    monkeypatch.setattr(pm, "bundle", fake_bundle)
    assert pm.main() == 1
    out = capsys.readouterr().out
    unused = ("agent.edit", "agent.measure", "agent.publish", "brain.revert", "work.cancel")
    assert out == "redocly bundle failed for /x/data-plane/openapi.yaml\n" + "".join(
        f"{n}: {UNUSED}\n" for n in unused
    )
    assert "permissions ok" not in out


# --- addendum: whole-list equality above; the three branches below -------------------------


def test_an_oracle_with_no_role_is_a_finding(case: Path):
    edit_oracle(case, lambda o: o.__setitem__("roles", []))
    assert run(case) == [Finding(case / ORACLE, "roles must name at least one role")]


_AGENT_NAMES = "| `agent.edit` / `agent.measure` / `agent.publish` |"


def _twice(row: int, name: str) -> str:
    return f"row {row}: {name} is in the table more than once"


_EDIT_TWICE = "| `agent.edit` / `agent.edit` / `agent.publish` |"
_EDIT_FIRST_AND_THIRD = "| `agent.edit` / `agent.measure` / `agent.edit` |"
_READ_TWICE = "| `project.read` / `project.read` | see the project |"


# fmt: off
@pytest.mark.parametrize(
    ("old", "new", "row", "name", "missing"),
    [
        (_AGENT_NAMES, _EDIT_TWICE, 9, "agent.edit", "agent.measure"),
        (_AGENT_NAMES, _EDIT_FIRST_AND_THIRD, 9, "agent.edit", "agent.publish"),
        ("| `project.read` | see the project |", _READ_TWICE, 1, "project.read", None),
    ],
    ids=["second-position", "third-position-first-marker-wins", "same-permission-twice-in-row-1"],
)
# fmt: on
def test_a_permission_named_twice_in_one_row_is_a_finding(case: Path, old, new, row, name, missing):
    replace_spec(case, old, new)
    expected = [Finding(case / SPEC, _twice(row, name))]
    if missing:
        expected.append(Finding(None, f"{missing}: in the oracle but not in the spec table"))
    assert run(case) == expected


def _patch_main(case: Path, tmp_path: Path, monkeypatch) -> None:
    def fake_bundle(root, output: Path) -> Path:
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(FIXTURES / DOCUMENTS / f"{Path(root).parent.name}.yaml", output)
        return output

    monkeypatch.setattr(pm, "ORACLE_FILE", case / ORACLE)
    monkeypatch.setattr(pm, "SPEC_FILE", case / SPEC)
    monkeypatch.setattr(pm, "TOOLS_DIR", case / TOOLS)
    monkeypatch.setattr(pm, "output_for", lambda plane: tmp_path / "bundles" / f"{plane}.yaml")
    monkeypatch.setattr(pm, "bundle", fake_bundle)


def test_main_with_named_planes(case: Path, tmp_path: Path, monkeypatch, capsys):
    _patch_main(case, tmp_path, monkeypatch)
    assert pm.main(list(pm.PLANES)) == 0
    assert capsys.readouterr().out == (
        "permissions ok: 12 permissions, 3 pseudo-permissions, 7 roles; "
        "declared by 15 operations and 2 tools\n"
    )
    # the two tools still count as uses whatever planes are named
    assert pm.main(["ingest"]) == 1
    left = sorted(set(NAMES + PSEUDO) - {"brain.write", "work.pull", "dataplane.ingest"})
    assert capsys.readouterr().out.splitlines() == [f"{name}: {UNUSED}" for name in left]
    assert len(left) == 12


def test_the_real_oracle_declares_four_pseudo_permissions():
    # CR-P3-02 e3: webhook.signature joins self, public and dataplane.ingest in the real oracle.
    oracle = read(pm.ORACLE_FILE)
    assert sorted(oracle["pseudo_permissions"]) == sorted(
        ["self", "public", "dataplane.ingest", "webhook.signature"]
    )


# --- addendum 2: mutation survivors ---------------------------------------------------------


def test_an_unknown_marker_among_compound_markers_makes_the_whole_cell_unknown(case: Path):
    # (d) two spaces before the bad marker in the file, one in the message.
    replace_spec(case, "| — | ● / ● / — | — | — | — |", "| — | ● /  ✔ / — | — | — | — |")
    assert run(case) == [
        Finding(
            case / SPEC,
            "row 9 (agent.edit / agent.measure / agent.publish), Developer: "
            'unknown marker "● / ✔ / —"',
        )
    ]


def test_only_the_exact_heading_starts_the_matrix(case: Path):
    near_miss = (
        "### Permission matrix (draft)\n\n| Permission | What it allows | A | B |\n"
        "|---|---|---|---|\n| `x.y` | nothing | ● | ✔ |\n\n### Permission matrix\n"
    )
    replace_spec(case, "### Permission matrix\n", near_miss)
    assert run(case) == []


def test_the_first_naming_is_what_the_cells_are_compared_with(case: Path):
    replace_spec(case, "| `work.pull` |", "| `work.cancel` |")
    _mutate_oracle(case, _on_cancel("roles", "tech_lead", "deny"))
    assert run(case) == [
        Finding(case / SPEC, "row 4: work.cancel is in the table more than once"),
        Finding(None, 'work.cancel: Tech lead is "deny" in the oracle, "allow" in the spec table'),
        Finding(None, "work.pull: in the oracle but not in the spec table"),
    ]


def test_main_fails_when_a_plane_cannot_be_bundled_even_if_all_is_declared(
    case: Path, tmp_path: Path, monkeypatch, capsys
):
    from scripts.contracts.bundle import BundleError

    docs = documents(case)
    merged = {"paths": {**docs["control-plane"]["paths"], **docs["data-plane"]["paths"]}}
    _patch_main(case, tmp_path, monkeypatch)
    copying_bundle = pm.bundle

    def fake_bundle(root, output: Path) -> Path:
        plane = Path(root).parent.name
        if plane == "control-plane":
            raise BundleError("redocly bundle failed for /x/control-plane/openapi.yaml")
        if plane != "data-plane":
            return copying_bundle(root, output)
        output.parent.mkdir(parents=True, exist_ok=True)
        return write(output, merged)

    monkeypatch.setattr(pm, "bundle", fake_bundle)
    assert pm.main() == 1
    assert capsys.readouterr().out == (
        "redocly bundle failed for /x/control-plane/openapi.yaml\n"
        "permissions ok: 12 permissions, 3 pseudo-permissions, 7 roles; "
        "declared by 15 operations and 2 tools\n"
    )
