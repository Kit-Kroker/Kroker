"""CR-P3-15: the chaos rows over the artifacts contract (qa-chaos).

The happy rows are `test_artifacts_cr15.py` (CR15-1 to CR15-5), which take a `root` argument. Each
row here copies `api/` under `tmp_path`, first shows that the happy row it names passes on the copy
unedited, then applies ONE mutation to the copy and requires that row to fail. The tree's files are
only read; every write lands under the copy.

The rows:
- C1: the chip is re-spelled with three spaces in one enum (Artifact.yaml); CR15-1 fails.
- C2: the `published · ‹time›` form is deleted from one status description (Artifact.yaml); CR15-2
  fails.
- C3: the 500 is removed from `artifacts_getArtifact`; CR15-3 fails.
- C4: the 500 problem's code const is changed from `internal_error` to `not_found`; CR15-3 fails,
  since its example no longer validates.

Written RED first: on the pre-change tree every row failed at its premise, because the happy rows
were red (the three-space spelling was still there, the status named two forms, the 500s were
undeclared, and Problem500InternalError.yaml did not exist yet). On the applied tree every row
passes.
"""

import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.contracts.test_artifacts_cr15 import (
    ONE_SPACE,
    THREE_SPACES,
)
from tests.contracts.test_artifacts_cr15 import (
    test_cr15_01_the_kind_enum_is_one_space_in_all_three_places_and_three_spaces_nowhere as cr1,
)
from tests.contracts.test_artifacts_cr15 import (
    test_cr15_02_both_status_descriptions_name_the_third_form_and_cite_as_rd_01 as cr2,
)
from tests.contracts.test_artifacts_cr15 import (
    test_cr15_03_get_artifact_declares_the_500_and_its_example_validates as cr3,
)

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_REL = Path("api/data-plane/components/schemas/artifacts")
PATHS_REL = Path("api/data-plane/paths/artifacts.yaml")
PROBLEM_REL = SCHEMA_REL / "Problem500InternalError.yaml"
PUBLISHED = "published · ‹time›"
READ = "artifacts_getArtifact"
INTERNAL = "internal_error"
WRONG_CODE = "not_found"

Row = Callable[[], object]


def _room(tmp_path: Path) -> Path:
    """A copy of `api/` under `tmp_path`: the happy rows take it as their root."""
    room = tmp_path.resolve() / "room"
    shutil.copytree(ROOT / "api", room / "api")
    return room


def _refused(name: str, row: Row, claim: str) -> None:
    """The happy row must now fail; a return is reported with the row and the claim."""
    with pytest.raises(AssertionError):
        returned = row()
        pytest.fail(f"{name} is expected to fail where {claim}; it returned {returned!r}")


@contextmanager
def _edit(room: Path, relative: Path) -> Iterator[Any]:
    """The copy's YAML document at `relative`, written back on leaving. Only the copy is written."""
    file = room / relative
    assert file.resolve().is_relative_to(room.resolve()), f"{file}: not in the copy"
    document = yaml.safe_load(file.read_text(encoding="utf-8"))
    yield document
    file.write_text(yaml.safe_dump(document, sort_keys=False, allow_unicode=True), encoding="utf-8")


def _operation(paths: dict[str, Any], operation_id: str) -> dict[str, Any] | None:
    """The operation with `operation_id` in a path file's document; None when it is not there."""
    for item in paths.values():
        if not isinstance(item, dict):
            continue
        for operation in item.values():
            if isinstance(operation, dict) and operation.get("operationId") == operation_id:
                return operation
    return None


def _recode(node: Any, old: str, new: str) -> int:
    """Every `code` property under `node` whose const (or enum) holds `old` is moved to `new`."""
    changed = 0
    if isinstance(node, dict):
        properties = node.get("properties")
        code = properties.get("code") if isinstance(properties, dict) else None
        if isinstance(code, dict):
            if code.get("const") == old:
                code["const"] = new
                changed += 1
            if old in code.get("enum", []):
                code["enum"] = [new if item == old else item for item in code["enum"]]
                changed += 1
        for value in node.values():
            changed += _recode(value, old, new)
    elif isinstance(node, list):
        for value in node:
            changed += _recode(value, old, new)
    return changed


# C1 — the chip re-spelled with three spaces in one enum (the kind of Artifact.yaml): CR15-1 fails.
def test_c1_the_chip_respelled_with_three_spaces_in_one_enum_is_refused(tmp_path: Path) -> None:
    room = _room(tmp_path)
    cr1(root=room)
    with _edit(room, SCHEMA_REL / "Artifact.yaml") as document:
        enum = document["Artifact"]["properties"]["kind"]["enum"]
        assert ONE_SPACE in enum, f"premise of the claim: no {ONE_SPACE!r} in {enum!r}"
        enum[enum.index(ONE_SPACE)] = THREE_SPACES
    _refused("CR15-1", lambda: cr1(root=room), "Artifact.yaml spells the chip with three spaces")


# C2 — the `published · ‹time›` form deleted from one status description: CR15-2 fails.
def test_c2_the_published_form_deleted_from_a_status_description_is_refused(tmp_path: Path) -> None:
    room = _room(tmp_path)
    cr2(root=room)
    with _edit(room, SCHEMA_REL / "Artifact.yaml") as document:
        status = document["Artifact"]["properties"]["status"]
        assert PUBLISHED in status.get("description", ""), (
            f"premise of the claim: the status names no {PUBLISHED!r}"
        )
        status["description"] = status["description"].replace(PUBLISHED, "")
    _refused("CR15-2", lambda: cr2(root=room), "Artifact.yaml's status drops the published form")


# C3 — the 500 removed from artifacts_getArtifact: CR15-3 fails.
def test_c3_the_500_removed_from_get_artifact_is_refused(tmp_path: Path) -> None:
    room = _room(tmp_path)
    cr3(root=room)
    with _edit(room, PATHS_REL) as paths:
        responses = _operation(paths, READ)["responses"]
        keys = [key for key in responses if str(key) == "500"]
        assert keys, f"premise of the claim: {READ} documents no 500"
        del responses[keys[0]]
    _refused("CR15-3", lambda: cr3(root=room), f"{READ} declares no 500")


# C4 — the 500 problem's code const changed from internal_error to not_found: the example still
# says internal_error, so CR15-3 fails when it validates against the problem.
def test_c4_the_500_problem_code_changed_to_not_found_is_refused(tmp_path: Path) -> None:
    room = _room(tmp_path)
    cr3(root=room)
    with _edit(room, PROBLEM_REL) as document:
        changed = _recode(document, INTERNAL, WRONG_CODE)
        assert changed, f"premise of the claim: {PROBLEM_REL} holds no code {INTERNAL}"
    _refused(
        "CR15-3",
        lambda: cr3(root=room),
        f"the 500 problem's code is {WRONG_CODE}, not {INTERNAL}",
    )
