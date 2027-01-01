"""CR-P3-14: the chaos rows over the 403 of `projects_updateProject` (qa-chaos, RED first).

The happy rows are `test_projects_update_403.py` (CR-1 to CR-9). Each row here copies what the
reader reads under `tmp_path` (`_room`), first shows that the happy row it names passes there
unedited, then puts one claim on the copy and requires that row to fail. The tree's files are only
read. The copy pattern is `test_projects_chaos.py`'s.

The rows, on the landed contract (the 403 is an open enum of exactly `csrf_rejected` and
`scope_missing`, with one example of each):
- C1: the enum drops `scope_missing`; CR-1 fails.
- C2a: the scope-missing example file is removed; CR-5 fails.
- C2b: the scope-missing entry (its `$ref`) is dropped from the path's 403; CR-4 fails.
- C3: a third code, `not_a_person`, joins the enum; CR-1 fails (the admitted set is exactly two).

Written RED first: on the pre-change tree every row failed at its premise, because the happy rows
were red (the 403 still pinned `const: csrf_rejected` and had no scope-missing example). On the
applied tree every row passes.
"""

from pathlib import Path

import pytest

from tests.contracts.test_projects_chaos import (
    _inside,
    _named,
    _operation,
    _property,
    _refused,
    _room,
)
from tests.contracts.test_projects_update_403 import (
    SCHEMA,
    _example_file,
)
from tests.contracts.test_projects_update_403 import (
    test_cr14_01_the_403_code_is_an_open_enum_of_exactly_the_two_codes as cr1,
)
from tests.contracts.test_projects_update_403 import (
    test_cr14_04_the_403_carries_exactly_the_two_cases as cr4,
)
from tests.contracts.test_projects_update_403 import (
    test_cr14_05_each_case_refers_to_its_example_file_under_the_examples as cr5,
)

CASE = "scope-missing"
THIRD = "not_a_person"


# C1 — the enum drops scope_missing: CR-1 fails. The premise is that the enum holds it.
def test_c1_the_enum_dropping_scope_missing_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    cr1()
    with _property(SCHEMA, "code") as code:
        enum = code.get("enum")
        assert isinstance(enum, list) and "scope_missing" in enum, (
            f"premise of the claim: the enum holds no scope_missing, returned {enum!r}"
        )
        code["enum"] = [item for item in enum if item != "scope_missing"]
    _refused("CR-1", cr1, "the enum of the code drops scope_missing")


# C2a — the scope-missing example file is removed from the copy: CR-5 fails, since the path still
# refers to a file that is not there.
def test_c2a_the_scope_missing_example_file_removed_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    cr4()
    cr5()
    file = _example_file(CASE)
    assert file.is_file(), f"premise of the claim: {file} is absent, returned no file"
    _inside(file).unlink()
    _refused("CR-5", cr5, f"{file.name} is removed from the examples")


# C2b — the scope-missing entry is dropped from the path's 403 examples (its $ref with it): CR-4
# fails, since the 403 no longer carries exactly the two cases.
def test_c2b_the_scope_missing_ref_dropped_from_the_path_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    cr4()
    cr5()
    row = _named("PATCH", "/projects/{project_id}")
    removed = 0
    with _operation(row) as operation:
        for key in operation["responses"]:
            if str(key) != "403":
                continue
            for media in operation["responses"][key].get("content", {}).values():
                examples = media.get("examples") if isinstance(media, dict) else None
                if isinstance(examples, dict) and CASE in examples:
                    del examples[CASE]
                    removed += 1
    assert removed, f"premise of the claim: the 403 of {row['operation_id']} holds no {CASE}"
    _refused("CR-4", cr4, f"the {CASE} case is dropped from the 403 of {row['operation_id']}")


# C3 — a third code joins the enum: CR-1 fails, since the admitted set is exactly two.
def test_c3_a_third_code_admitted_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    cr1()
    with _property(SCHEMA, "code") as code:
        enum = code.get("enum")
        assert isinstance(enum, list) and THIRD not in enum, (
            f"premise of the claim: the enum is {enum!r}, expected no {THIRD}"
        )
        code["enum"] = [*enum, THIRD]
    _refused("CR-1", cr1, f"the enum of the code admits {THIRD} as a third code")
