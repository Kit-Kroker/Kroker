"""QA-2 Q206, unit leg: the contract-gate mutation runner (fast tier, no server, no pytest inside).

The subject is `tests/schemathesis/contract_gate_mutations.py`, written by the executor after this
RED is verified. It is a STANDALONE COMMAND
(`python -m tests.schemathesis.contract_gate_mutations`), not a pytest test, because the gates
it runs may start pytest themselves. It judges the repository's own gates only by exit codes
and outputs: it executes them and never reads their source.

Pinned API, which the executor implements to these tests:

- `MUTATIONS`: a tuple of `Mutation(id, rule, gates, apply)`. `apply(root: Path) -> None` mutates a
  checkout in place; `gates` names the `scripts/check_contracts.py` steps (or `core-without-ee`)
  that must exit non-zero afterwards.
- `MutationError(RuntimeError)`: raised by `apply` when the tree has no target to mutate.
- `scratch_worktree(repo=REPO_ROOT, parent=DEFAULT_PARENT)`: a context manager yielding a DETACHED
  worktree of `HEAD` under `parent` (created if missing); removed on exit, even on an error.
- `gate_exit(root, step, run=None) -> int`: runs ONE gate in `root`. A check_contracts step runs as
  `<venv python> scripts/check_contracts.py --only <step>` with cwd `root` and `PYTHONPATH` starting
  at `root/src`. `core-without-ee` runs `<venv python> -c "import sdlc"`. `run` is the injected
  runner `(command, cwd, env) -> int`; tests pass a fake, the default shells out.
- `main(argv=None, *, run=None) -> int`: gates green on the unmutated tree first; then one mutation
  at a time (a fresh worktree per mutation), apply, run the named gates, expect non-zero, remove the
  worktree. One output line per mutation names its id, gate and exit code. Options: `--repo DIR`,
  `--parent DIR`, `--mutation ID`. Exit 0 iff every gate behaved; 2 on a usage error.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.schemathesis.contract_gate_mutations import (
    DEFAULT_PARENT,
    MUTATIONS,
    MutationError,
    gate_exit,
    main,
    scratch_worktree,
)

REPO = Path(__file__).resolve().parents[2]
GIT_ID = ("-c", "user.name=qa", "-c", "user.email=qa@example.invalid")
EXPECTED = {
    "permission-removed": ("permissions",),
    "codegen-hand-edit": ("codegen",),
    "required-response-property-removed": ("oasdiff",),
    "core-imports-ee": ("core-without-ee",),
}


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *GIT_ID, *args], cwd=cwd, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


def _make_repo(root: Path) -> Path:
    """A tiny committed repository holding every target the four mutations touch."""
    files = {
        "api/control-plane/paths/work.yaml": (
            "/runs:\n  post:\n    operationId: work_startRun\n"
            "    x-kroker-permission: work.start\n    responses: {}\n"
        ),
        "api/control-plane/components/schemas/run.yaml": (
            "type: object\nrequired: [id, name]\nproperties:\n"
            "  id:\n    type: string\n  name:\n    type: string\n"
        ),
        "src/kroker_api/__init__.py": "# generated, do not edit\n",
        "src/sdlc/__init__.py": "\n",
        "ee/__init__.py": "",
    }
    for relative, text in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "synthetic contract tree")
    return root


def _by_id(mutation_id: str) -> Any:
    found = [m for m in MUTATIONS if m.id == mutation_id]
    assert len(found) == 1, f"no single mutation named {mutation_id!r}"
    return found[0]


def _tree_gate(command, cwd, env) -> int:
    """A fake gate that fails exactly when the tree differs from HEAD: each mutation changes the
    tree, and nothing else does. It is gate-agnostic on purpose."""
    status = subprocess.run(
        ["git", "status", "--porcelain"], cwd=cwd, capture_output=True, text=True, check=True
    ).stdout
    return 1 if status.strip() else 0


def _always(code: int):
    def run(command, cwd, env) -> int:
        return code

    return run


# --- the pinned table --------------------------------------------------------------------------


def test_the_four_mutations_are_pinned_by_id_and_gate():  # clause: Q206-PIN-1
    assert {m.id: m.gates for m in MUTATIONS} == EXPECTED


def test_each_mutation_states_the_rule_it_guards():  # clause: Q206-RULE-1
    for mutation in MUTATIONS:
        assert mutation.rule.strip(), f"{mutation.id} names no rule"
        assert callable(mutation.apply), f"{mutation.id} has no apply"


def test_every_named_gate_is_a_check_contracts_step_or_the_core_import():  # clause: Q206-GATE-1
    from scripts.check_contracts import STEPS

    known = {name for name, _ in STEPS} | {"core-without-ee"}
    for mutation in MUTATIONS:
        assert set(mutation.gates) <= known, f"{mutation.id} names an unknown gate"


# --- apply(root): each mutation's change on a synthetic tree -----------------------------------


def test_permission_removal_drops_exactly_one_permission_line(tmp_path):  # clause: Q206-PERM-1
    root = _make_repo(tmp_path / "tree")
    target = root / "api/control-plane/paths/work.yaml"
    before = target.read_text(encoding="utf-8").splitlines()
    _by_id("permission-removed").apply(root)
    after = target.read_text(encoding="utf-8").splitlines()
    assert [line for line in before if "x-kroker-permission" not in line] == after
    assert len(before) - len(after) == 1
    assert any("operationId: work_startRun" in line for line in after)


def test_permission_removal_refuses_a_tree_with_no_permission(tmp_path):  # clause: Q206-PERM-2
    root = tmp_path / "bare"
    (root / "api/control-plane/paths").mkdir(parents=True)
    (root / "api/control-plane/paths/x.yaml").write_text("/x: {}\n", encoding="utf-8")
    with pytest.raises(MutationError):
        _by_id("permission-removed").apply(root)


def test_codegen_hand_edit_changes_a_generated_file_and_keeps_the_rest(
    tmp_path,
):  # clause: Q206-CODE-1
    root = _make_repo(tmp_path / "tree")
    target = root / "src/kroker_api/__init__.py"
    before = target.read_text(encoding="utf-8")
    _by_id("codegen-hand-edit").apply(root)
    after = target.read_text(encoding="utf-8")
    assert after != before
    assert after.startswith(before), "a hand edit appends; it must not rewrite the generated text"


def test_codegen_hand_edit_refuses_a_tree_with_no_generated_package(
    tmp_path,
):  # clause: Q206-CODE-2
    root = tmp_path / "bare"
    (root / "src/sdlc").mkdir(parents=True)
    (root / "src/sdlc/__init__.py").write_text("\n", encoding="utf-8")
    with pytest.raises(MutationError):
        _by_id("codegen-hand-edit").apply(root)


def test_removed_required_property_leaves_the_schema_without_it(tmp_path):  # clause: Q206-OAS-1
    root = _make_repo(tmp_path / "tree")
    _by_id("required-response-property-removed").apply(root)
    schema = yaml.safe_load(
        (root / "api/control-plane/components/schemas/run.yaml").read_text(encoding="utf-8")
    )
    assert "name" not in schema["properties"]
    assert "name" not in schema["required"]
    assert "id" in schema["properties"] and "id" in schema["required"]


def test_removed_required_property_refuses_a_schema_with_no_required_list(
    tmp_path,
):  # clause: Q206-OAS-2
    root = tmp_path / "bare"
    (root / "api/control-plane/components/schemas").mkdir(parents=True)
    (root / "api/control-plane/components/schemas/x.yaml").write_text(
        "type: string\n", encoding="utf-8"
    )
    with pytest.raises(MutationError):
        _by_id("required-response-property-removed").apply(root)


def test_core_import_of_ee_is_added_and_ee_is_deleted(tmp_path):  # clause: Q206-EE-1
    root = _make_repo(tmp_path / "tree")
    _by_id("core-imports-ee").apply(root)
    assert "import ee" in (root / "src/sdlc/__init__.py").read_text(encoding="utf-8")
    assert not (root / "ee").exists()


# --- gate_exit: the command, the environment, the exit code -------------------------------------


def test_gate_exit_returns_the_exit_code_of_the_gate_it_ran(tmp_path):  # clause: Q206-GATE-2
    calls: list[tuple[list[str], Path, dict[str, str]]] = []

    def run(command, cwd, env) -> int:
        calls.append((list(command), Path(cwd), dict(env)))
        return 3

    assert gate_exit(tmp_path, "permissions", run=run) == 3
    command, cwd, env = calls[0]
    assert cwd == tmp_path
    assert command[1] == "scripts/check_contracts.py"
    assert command[-2:] == ["--only", "permissions"]


def test_gate_exit_puts_the_scratch_src_first_on_the_import_path(tmp_path):  # clause: Q206-GATE-3
    seen: list[dict[str, str]] = []

    def run(command, cwd, env) -> int:
        seen.append(dict(env))
        return 0

    gate_exit(tmp_path, "codegen", run=run)
    assert seen[0]["PYTHONPATH"].split(os.pathsep)[0] == str(tmp_path / "src")


def test_gate_exit_runs_the_core_import_as_python_dash_c(tmp_path):  # clause: Q206-GATE-4
    calls: list[list[str]] = []

    def run(command, cwd, env) -> int:
        calls.append(list(command))
        return 1

    assert gate_exit(tmp_path, "core-without-ee", run=run) == 1
    assert calls[0][1:] == ["-c", "import sdlc"]


def test_gate_exit_refuses_a_step_that_is_not_a_gate(tmp_path):  # clause: Q206-GATE-5
    with pytest.raises(ValueError):
        gate_exit(tmp_path, "no-such-step", run=_always(0))


# --- scratch_worktree: real git in throwaway repositories ----------------------------------------


def test_the_default_parent_is_the_qa_mutations_directory():  # clause: Q206-WT-1
    assert DEFAULT_PARENT == Path("/var/tmp/kroker-qa/mutations")


def test_scratch_worktree_is_a_detached_checkout_of_head(tmp_path):  # clause: Q206-WT-2
    repo = _make_repo(tmp_path / "repo")
    parent = tmp_path / "parents" / "deeper"
    with scratch_worktree(repo, parent=parent) as tree:
        assert tree.is_dir()
        assert tree.is_relative_to(parent), "the worktree is not under the parent given"
        assert (tree / "src/sdlc/__init__.py").is_file()
        assert _git(tree, "rev-parse", "HEAD") == _git(repo, "rev-parse", "HEAD")
        assert _git(tree, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD", "not detached"


def test_scratch_worktree_is_removed_on_exit(tmp_path):  # clause: Q206-WT-3
    repo = _make_repo(tmp_path / "repo")
    with scratch_worktree(repo, parent=tmp_path / "parents") as tree:
        kept = tree
    assert not kept.exists()
    assert str(kept) not in _git(repo, "worktree", "list", "--porcelain")


def test_scratch_worktree_is_removed_even_when_the_body_raises(tmp_path):  # clause: Q206-WT-4
    repo = _make_repo(tmp_path / "repo")
    kept: list[Path] = []
    with pytest.raises(RuntimeError, match="gate broke"):
        with scratch_worktree(repo, parent=tmp_path / "parents") as tree:
            kept.append(tree)
            raise RuntimeError("gate broke")
    assert not kept[0].exists()
    assert str(kept[0]) not in _git(repo, "worktree", "list", "--porcelain")


# --- main: green baseline, one mutation at a time, revert discipline -----------------------------


def test_main_exits_zero_and_prints_one_line_per_mutation(tmp_path, capsys):  # clause: Q206-MAIN-1
    repo = _make_repo(tmp_path / "repo")
    status = main(["--repo", str(repo), "--parent", str(tmp_path / "p")], run=_tree_gate)
    out = capsys.readouterr().out
    assert status == 0, out
    for mutation in MUTATIONS:
        lines = [line for line in out.splitlines() if mutation.id in line]
        assert len(lines) == 1, f"{mutation.id}: {len(lines)} lines"
        for gate in mutation.gates:
            assert re.search(rf"\b{re.escape(gate)}\b", lines[0]), lines[0]
        assert re.search(r"\b1\b", lines[0]), lines[0]


def test_main_removes_every_scratch_worktree_it_made(tmp_path):  # clause: Q206-MAIN-2
    repo = _make_repo(tmp_path / "repo")
    parent = tmp_path / "p"
    main(["--repo", str(repo), "--parent", str(parent)], run=_tree_gate)
    listed = _git(repo, "worktree", "list", "--porcelain")
    assert listed.count("worktree ") == 1, listed
    assert not parent.exists() or list(parent.iterdir()) == []


def test_main_puts_every_worktree_under_the_parent_it_was_given(tmp_path):  # clause: Q206-MAIN-3
    repo = _make_repo(tmp_path / "repo")
    parent = tmp_path / "p"
    roots: list[Path] = []

    def run(command, cwd, env) -> int:
        roots.append(Path(cwd))
        return _tree_gate(command, cwd, env)

    main(["--repo", str(repo), "--parent", str(parent)], run=run)
    assert roots and all(r.is_relative_to(parent) for r in roots)


def test_main_stops_before_mutating_when_the_unmutated_gates_are_red(
    tmp_path, capsys
):  # clause: Q206-MAIN-4
    repo = _make_repo(tmp_path / "repo")
    status = main(["--repo", str(repo), "--parent", str(tmp_path / "p")], run=_always(1))
    out = capsys.readouterr()
    assert status != 0
    for mutation in MUTATIONS:
        assert mutation.id not in out.out + out.err, "a mutation ran on a red baseline"


def test_main_fails_and_names_a_mutation_whose_gate_stays_green(
    tmp_path, capsys
):  # clause: Q206-MAIN-5
    """The revert discipline: a gate that does not flip is a failure, named by its mutation."""
    repo = _make_repo(tmp_path / "repo")
    status = main(["--repo", str(repo), "--parent", str(tmp_path / "p")], run=_always(0))
    captured = capsys.readouterr()
    text = captured.out + captured.err
    assert status != 0
    for mutation in MUTATIONS:
        assert mutation.id in text, f"{mutation.id} is not named when its gate stays green"


def test_main_runs_only_the_named_mutation_with_the_mutation_option(
    tmp_path, capsys
):  # clause: Q206-MAIN-6
    repo = _make_repo(tmp_path / "repo")
    status = main(
        [
            "--repo",
            str(repo),
            "--parent",
            str(tmp_path / "p"),
            "--mutation",
            "codegen-hand-edit",
        ],
        run=_tree_gate,
    )
    lines = [
        line for line in capsys.readouterr().out.splitlines() if " exit" in line or "=" in line
    ]
    assert status == 0
    assert [line for line in lines if "codegen-hand-edit" in line]
    assert not [line for line in lines if "core-imports-ee" in line]


def test_main_refuses_an_unknown_mutation_id(tmp_path):  # clause: Q206-MAIN-7
    repo = _make_repo(tmp_path / "repo")
    status = main(
        ["--repo", str(repo), "--parent", str(tmp_path / "p"), "--mutation", "nope"],
        run=_tree_gate,
    )
    assert status == 2


def test_the_command_help_exits_zero_from_the_repository_root():  # clause: Q206-CLI-1
    done = subprocess.run(
        [sys.executable, "-m", "tests.schemathesis.contract_gate_mutations", "--help"],
        cwd=REPO,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHON_DOTENV_DISABLED": "1"},
        check=False,
    )
    assert done.returncode == 0, done.stderr
