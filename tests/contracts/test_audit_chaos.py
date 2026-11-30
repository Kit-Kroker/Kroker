"""The audit documents, the refusals: what the rows H02, H10 to H12 and H14 to H16 must not let
pass (T047).

Complements `test_capabilities.py` and `test_audit.py`, the happy rows and, in the first, the
reader. This file pins C03, C06, C18 to C21 and C24 to C29 of Part D of the contract
`.workspace/tmp/2026-11-30-p7-T047-contract.md`, written by qa-chaos. Each row copies what the
reader reads under `tmp_path`, redirects the first file's path constants and `_at` (on both happy
modules) to that copy, first shows that the happy row it names passes there unedited, then puts one
claim on the copy and requires that row to fail. The copy and the redirect stand here as in
`test_capabilities_chaos.py`; the editing helpers are that file's, imported. The tree's files are
only read.
"""

import copy
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from tests.contracts import test_audit as audit
from tests.contracts import test_capabilities as reader
from tests.contracts.test_audit import (
    test_h10_the_audit_path_file_holds_the_root_reference_and_the_one_get as h10,
)
from tests.contracts.test_audit import (
    test_h11_the_audit_entry_carries_its_ids_refs_and_policy_diff as h11,
)
from tests.contracts.test_audit import (
    test_h12_the_audit_list_takes_its_filters_and_pages_by_the_envelope as h12,
)
from tests.contracts.test_audit import (
    test_h14_the_examples_name_the_scenarios_the_serves_cells_name as h14,
)
from tests.contracts.test_audit import (
    test_h15_the_free_text_is_classed_and_none_is_a_or_b as h15,
)
from tests.contracts.test_audit import (
    test_h16_the_domains_reference_the_shared_principal_channel_and_project_ref as h16,
)
from tests.contracts.test_capabilities import (
    _example_files,
    _schema_at,
    _walk,
    deref,
    load,
)
from tests.contracts.test_capabilities import (
    test_h02_the_operations_are_the_inventory_rows as h02,
)
from tests.contracts.test_capabilities_chaos import (
    _editing,
    _holder,
    _inside,
    _named,
    _operation,
    _refused,
    _save,
)


def _copied(root: Path, path: Path) -> Path:
    """`_at` while redirected: the constants name the copy already, whatever `root` a default
    bound at import still holds."""
    return path


def _room(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A copy of what the rows read, under `tmp_path`, and the reader redirected to it."""
    tree = reader.ROOT
    room = tmp_path.resolve() / "room"
    sources = (
        reader.OPENAPI.parent,
        reader.EXAMPLES["audit"].parent,
        reader.PERMISSIONS,
        reader.INVENTORY,
    )
    for source in sources:
        target = room / source.relative_to(tree)
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, target)
        elif source.is_file():
            shutil.copyfile(source, target)
    examples = {name: room / path.relative_to(tree) for name, path in reader.EXAMPLES.items()}
    paths = {name: room / path.relative_to(tree) for name, path in reader.PATHS.items()}
    monkeypatch.setattr(reader, "CORE", room / reader.CORE.relative_to(tree))
    monkeypatch.setattr(reader, "EXAMPLES", examples)
    monkeypatch.setattr(reader, "INVENTORY", room / reader.INVENTORY.relative_to(tree))
    monkeypatch.setattr(reader, "OPENAPI", room / reader.OPENAPI.relative_to(tree))
    monkeypatch.setattr(reader, "PATHS", paths)
    monkeypatch.setattr(reader, "PERMISSIONS", room / reader.PERMISSIONS.relative_to(tree))
    monkeypatch.setattr(reader, "SCHEMAS", room / reader.SCHEMAS.relative_to(tree))
    monkeypatch.setattr(reader, "ROOT", room)
    monkeypatch.setattr(reader, "_at", _copied)
    monkeypatch.setattr(audit, "_at", _copied)


def _list() -> dict[str, Any]:
    """The inventory's one row of the audit domain."""
    return _named("GET", "/audit", "audit")


@contextmanager
def _entry() -> Iterator[dict[str, Any]]:
    """The copy's AuditEntry schema, out of its wrapping name, written back on leaving."""
    file = reader.SCHEMAS / "audit" / "AuditEntry.yaml"
    with _editing(file) as document:
        schema = document.get("AuditEntry", document)
        assert "properties" in schema, f"premise of the claim: no properties, returned {document}"
        yield schema


def _tagged() -> list[tuple[Path, str]]:
    """(file, scenario) over both domains' example files in the copy that name a scenario."""
    files = [file for name in reader.DOMAINS for file in _example_files(reader.ROOT, name)]
    found = [(file, load(file).get("x-kroker-scenario")) for file in files]
    tagged = [(file, tag) for file, tag in found if isinstance(tag, str)]
    assert tagged, f"premise of the claim: no example names a scenario, returned {found}"
    return tagged


def _outsider(scenario: str) -> str:
    """`scenario` on one MORE audit file, so that none of the five is lost; the claim, said."""
    file = reader.EXAMPLES["audit"] / "audit_listEntries.outsider.yaml"
    assert not file.exists(), f"H14 claim: {file.name} is there already"
    _save(file, {**load(_tagged()[0][0]), "x-kroker-scenario": scenario})
    return f"{file.name} names {scenario}"


# C03 — the audit operation moved into the capabilities file: H02 fails, and H10 fails.
def test_c03_the_audit_operation_in_the_capabilities_file_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h02()
    h10()
    route = _list()["path"]
    with _editing(reader.PATHS["audit"]) as source:
        moved = source[route]
        source[route] = {}
    with _editing(reader.PATHS["capabilities"]) as target:
        assert route not in target, f"H02 claim: {route} is there already, returned {target}"
        target[route] = moved
    claim = f"{route} stands in the capabilities file and no longer in the audit file"
    _refused("H02", h02, claim)
    _refused("H10", h10, claim)


# C06 — a post, a write operation, added to /audit: H10 fails.
def test_c06_a_write_operation_on_the_audit_log_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h10()
    with _editing(reader.PATHS["audit"]) as document:
        item = document[_list()["path"]]
        assert "post" not in item, f"H10 claim: a post is there already, returned {item}"
        item["post"] = {**copy.deepcopy(item["get"]), "operationId": "audit_createEntry"}
    _refused("H10", h10, "/audit takes a post")


# C18 — channel copied as a closed enum beside the $ref, the two held by one allOf: H11 fails,
# and H16 fails.
def test_c18_channel_copied_beside_its_reference_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h11()
    h16()
    values = load(reader.CORE)["Channel"]["enum"]
    with _entry() as entry:
        held = entry["properties"]["channel"]
        copied = {"type": "string", "enum": list(values), "x-open-enum": False}
        entry["properties"]["channel"] = {"allOf": [held, copied]}
    claim = f"channel holds a closed copy of {values} beside {held}"
    _refused("H11", h11, claim)
    _refused("H16", h16, claim)


# C19 — policy_diff made required: H11 fails.
def test_c19_a_required_policy_diff_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h11()
    with _entry() as entry:
        required = entry.get("required", [])
        assert "policy_diff" not in required, f"H11 claim: required, returned {required}"
        entry["required"] = [*required, "policy_diff"]
    _refused("H11", h11, "AuditEntry requires policy_diff")


# C20 — a filter removed from the list: H12 fails.
def test_c20_a_list_without_a_filter_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h12()
    base = reader.PATHS["audit"]
    with _operation(_list(), "audit") as operation:
        held = operation["parameters"]
        kept = [item for item in held if deref(item, base).get("name") != "principal"]
        assert len(kept) == len(held) - 1, f"H12 claim: no filter principal, returned {held}"
        operation["parameters"] = kept
    _refused("H12", h12, "the list takes no principal filter")


# C21 — next_cursor dropped from the envelope: H12 fails. The envelope is edited where it lives,
# so that no other `$ref` of it is touched.
def test_c21_an_envelope_without_its_cursor_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h12()
    with _operation(_list(), "audit") as operation:
        located = _schema_at(operation, "200", reader.ROOT, "audit")
    assert located, "H12 claim: the 200 holds no body schema, returned None"
    envelope, file = located
    with _editing(file) as document:
        nodes = [node for _, _, node in _walk(document, file, "") if node == envelope]
        assert nodes, f"H12 claim: the envelope is not in {file.name}, returned {document}"
        del _holder(nodes[0], "next_cursor")["next_cursor"]
    _refused("H12", h12, "the envelope holds no next_cursor")


# C24 — AS-ID-02, a scenario of T046's, on a file: H14 fails.
def test_c24_a_scenario_of_another_task_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h14()
    claim = _outsider("AS-ID-02")
    _refused("H14", h14, claim)


# C25 — one of the five with no file: H14 fails.
def test_c25_a_scenario_with_no_file_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h14()
    gone = [file for file, tag in _tagged() if tag == "AS-ID-21"]
    assert gone, "H14 claim: no file names AS-ID-21, returned []"
    for file in gone:
        _inside(file).unlink()
    _refused("H14", h14, f"every file of AS-ID-21 is removed: {[file.name for file in gone]}")


# C26 — AS-ID-16, which no Serves cell names, on a file: H14 fails.
def test_c26_the_unserved_scenario_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h14()
    claim = _outsider("AS-ID-16")
    _refused("H14", h14, claim)


# C27 — the class removed from action: H15 fails.
def test_c27_an_action_without_its_class_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h15()
    with _entry() as entry:
        action = dict(entry["properties"]["action"])
        assert action.pop(reader.MARKER, None), f"H15 claim: no class, returned {action}"
        entry["properties"]["action"] = action
    _refused("H15", h15, "AuditEntry.action declares no content class")


# C28 — object marked B: H15 fails.
def test_c28_an_object_marked_b_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _room(tmp_path, monkeypatch)
    h15()
    with _entry() as entry:
        target = entry["properties"]["object"]
        assert target.get(reader.MARKER) != "B", f"H15 claim: B already, returned {target}"
        entry["properties"]["object"] = {**target, reader.MARKER: "B"}
    _refused("H15", h15, "AuditEntry.object is marked B")


# C29 — a schema restating Principal's fields beside the $ref: H16 fails.
def test_c29_principal_restated_beside_its_reference_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h16()
    fields = load(reader.CORE)["Principal"]["properties"]
    with _entry() as entry:
        properties = entry["properties"]
        assert "restated" not in properties, f"H16 claim: there already, returned {properties}"
        properties["restated"] = {"type": "object", "properties": copy.deepcopy(fields)}
    _refused("H16", h16, f"AuditEntry restates {sorted(fields)} beside the reference")
