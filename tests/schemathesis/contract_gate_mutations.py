"""QA-2 Q206: the contract-gate mutation runner — the gates fail a breaking change.

A STANDALONE COMMAND (`python -m tests.schemathesis.contract_gate_mutations`), not a pytest test:
the gates it runs may start pytest themselves (tasks-qa.md §Rules). It works in a detached git
worktree of HEAD under `/var/tmp/kroker-qa/mutations/`, first asserts each gate green on the
unmutated tree, then applies one mutation at a time and asserts the gate that holds the rule exits
non-zero:

- `permission-removed`: an operation's `x-kroker-permission` line dropped → gate step
  `permissions` (`python scripts/check_contracts.py --only permissions`);
- `codegen-hand-edit`: a hand edit appended to `src/kroker_api/` (generated, do not edit) → gate
  step `codegen` (regenerate in place, fail on drift);
- `required-response-property-removed`: a required response property dropped from a control-plane
  schema → gate step `oasdiff` (breaking mode against `api-v1.0.0`);
- `core-imports-ee`: `import ee` added to `src/sdlc/__init__.py` with `ee/` deleted →
  `python -c "import sdlc"` exits non-zero (the failure the `core-without-ee` gate reports;
  `.importlinter` holds no rule for `ee`).

It judges the gates only by exit codes and outputs — executes, never reads. One output line per
mutation names its id, its gate and the exit code; the worktree is removed on exit. `--repo`,
`--parent` and `--mutation ID` scope the run; the gate command runner is injectable
(`main(..., run=...)`, `gate_exit(..., run=...)`), which is what the unit tests use.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PARENT = Path("/var/tmp/kroker-qa/mutations")
RUNNER = Callable[[list[str], Path, dict[str, str]], int]
CORE_WITHOUT_EE = "core-without-ee"


class MutationError(RuntimeError):
    """A mutation found no target to mutate in the tree it was given."""


@dataclass(frozen=True)
class Mutation:
    """One breaking change: its id, the rule it guards, the gates that must flip, the edit."""

    id: str
    rule: str
    gates: tuple[str, ...]
    apply: Callable[[Path], None]


def _drop_first_permission_line(root: Path) -> None:
    """Remove the first `x-kroker-permission` line of the control-plane path items."""
    for path in sorted((root / "api" / "control-plane" / "paths").rglob("*.yaml")):
        lines = path.read_text(encoding="utf-8").splitlines()
        kept = [line for line in lines if "x-kroker-permission" not in line]
        if len(lines) - len(kept) == 1:
            path.write_text("\n".join(kept) + "\n", encoding="utf-8")
            return
    raise MutationError("no x-kroker-permission line found under api/control-plane/paths")


def _append_hand_edit(root: Path) -> None:
    """Hand-edit the generated code two ways: append to `src/kroker_api/__init__.py` (the Python
    generator self-heals it — its regeneration rewrote the file and the check passed green in
    probing) and drop a stray module into the generated TS home, which regeneration leaves alone.
    The drift check must catch the stray file (an untracked path counts "whether or not git
    ignores it")."""
    target = root / "src" / "kroker_api" / "__init__.py"
    if not target.is_file():
        raise MutationError("src/kroker_api/__init__.py does not exist in this tree")
    target.write_text(
        target.read_text(encoding="utf-8") + "\n# hand edit: the drift check must catch this\n",
        encoding="utf-8",
    )
    stray = (
        root
        / "interfaces"
        / "dashboard"
        / "frontend"
        / "src"
        / "api"
        / "generated"
        / "kroker_hand_edit.ts"
    )
    stray.parent.mkdir(parents=True, exist_ok=True)
    stray.write_text(
        "// a hand edit in the generated client: the drift check must catch this\n",
        encoding="utf-8",
    )


def _drop_a_required_response_property(root: Path) -> None:
    """Remove one required property from a control-plane schema: oasdiff's breaking-mode diff.
    Schema files are named maps (`AgentConnection: {type, required, properties, …}`); a bare
    schema document works too."""
    schemas = root / "api" / "control-plane" / "components" / "schemas"
    for path in sorted(schemas.rglob("*.yaml")):
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(document, dict):
            continue
        definitions = (
            [document]
            if "required" in document and "properties" in document
            else [
                definition
                for definition in document.values()
                if isinstance(definition, dict)
                and "required" in definition
                and "properties" in definition
            ]
        )
        for schema in definitions:
            victim = next(
                (name for name in reversed(schema["required"]) if name in schema["properties"]),
                None,
            )
            if victim is None:
                continue
            schema["required"] = [name for name in schema["required"] if name != victim]
            schema["properties"] = {
                name: body for name, body in schema["properties"].items() if name != victim
            }
            path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
            return
    raise MutationError("no control-plane schema with a required property found")


def _import_ee_and_delete_it(root: Path) -> None:
    """`import ee` at the core's top level, with `ee/` deleted: `import sdlc` must fail."""
    init = root / "src" / "sdlc" / "__init__.py"
    if not init.is_file():
        raise MutationError("src/sdlc/__init__.py does not exist in this tree")
    init.write_text(init.read_text(encoding="utf-8") + "import ee  # noqa: the mutation\n", "utf-8")
    ee = root / "ee"
    if ee.is_dir():
        subprocess.run(["rm", "-rf", str(ee)], check=True)


MUTATIONS: tuple[Mutation, ...] = (
    Mutation(
        id="permission-removed",
        rule="every guarded operation names its permission (the oracle compares the cells)",
        gates=("permissions",),
        apply=_drop_first_permission_line,
    ),
    Mutation(
        id="codegen-hand-edit",
        rule="generated code is never hand-edited: codegen regenerates and fails on drift",
        gates=("codegen",),
        apply=_append_hand_edit,
    ),
    Mutation(
        id="required-response-property-removed",
        rule="a released response property is not removed: oasdiff runs in breaking mode",
        gates=("oasdiff",),
        apply=_drop_a_required_response_property,
    ),
    Mutation(
        id="core-imports-ee",
        rule="the core imports without ee/ (the core-without-ee gate); .importlinter holds no "
        "rule for ee, so the check is the import itself",
        gates=(CORE_WITHOUT_EE,),
        apply=_import_ee_and_delete_it,
    ),
)


@contextmanager
def scratch_worktree(repo: Path = REPO_ROOT, parent: Path = DEFAULT_PARENT) -> Iterator[Path]:
    """A detached git worktree of `repo`'s HEAD under `parent`, removed on exit — even on error."""
    parent.mkdir(parents=True, exist_ok=True)
    tree = parent / f"kroker-qa-mutation-{uuid.uuid4().hex}"
    subprocess.run(
        ["git", "-C", str(repo), "worktree", "add", "--detach", str(tree), "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    node_modules = repo / "node_modules"
    if node_modules.is_dir() and not (tree / "node_modules").exists():
        # node_modules is gitignored, so a fresh worktree does not have it; the gates' redocly and
        # codegen steps need it. A symlink keeps the copy cheap and the binaries resolvable.
        (tree / "node_modules").symlink_to(node_modules)
    try:
        yield tree
    finally:
        subprocess.run(
            ["git", "-C", str(repo), "worktree", "remove", "--force", str(tree)],
            check=False,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            ["git", "-C", str(repo), "worktree", "prune"], check=False, capture_output=True
        )


def _shell(command: list[str], cwd: Path, env: dict[str, str]) -> int:
    return subprocess.run(command, cwd=cwd, env=env, check=False).returncode


def _default_env(root: Path) -> dict[str, str]:
    """The gate environment: the scratch tree's `src` first on the import path, so the mutated
    tree — not the virtualenv's editable install — is what imports."""
    existing = os.environ.get("PYTHONPATH", "")
    return {**os.environ, "PYTHONPATH": str(root / "src") + os.pathsep + existing}


def gate_exit(
    root: Path, step: str, run: RUNNER | None = None, env: dict[str, str] | None = None
) -> int:
    """One gate's exit code in `root`: a `scripts/check_contracts.py` step, or the core import.

    `oasdiff` runs its own script: the step function takes no arguments but `oasdiff.main()` reads
    `sys.argv`, so `check_contracts.py --only oasdiff` would leak `--only` into it."""
    if step == CORE_WITHOUT_EE:
        command = [sys.executable, "-c", "import sdlc"]
    elif step == "oasdiff":
        command = [sys.executable, "scripts/contracts/oasdiff.py"]
    elif any(name == step for name, _ in _check_contracts_steps()):
        command = [sys.executable, "scripts/check_contracts.py", "--only", step]
    else:
        raise ValueError(
            f"{step!r} is not a gate: not a check_contracts step, not {CORE_WITHOUT_EE}"
        )
    runner = run if run is not None else _shell
    return runner(command, Path(root), env if env is not None else _default_env(root))


def _check_contracts_steps() -> list[tuple[str, Any]]:
    from scripts.check_contracts import STEPS

    return list(STEPS)


def _baseline_gates(selected: list[Mutation]) -> tuple[str, ...]:
    """Every gate the selected mutations name, once, in table order."""
    seen: dict[str, None] = {}
    for mutation in selected:
        for gate in mutation.gates:
            seen.setdefault(gate, None)
    return tuple(seen)


def main(argv: list[str] | None = None, *, run: RUNNER | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="tests.schemathesis.contract_gate_mutations",
        description="The contract gates must fail a breaking change (tasks-qa.md Q206).",
    )
    parser.add_argument("--repo", type=Path, default=REPO_ROOT, help="the checkout to mutate")
    parser.add_argument(
        "--parent", type=Path, default=DEFAULT_PARENT, help="where scratch worktrees live"
    )
    parser.add_argument("--mutation", help="run only this mutation's id")
    args = parser.parse_args(argv)
    if args.mutation is not None and args.mutation not in {m.id for m in MUTATIONS}:
        print(f"no mutation named {args.mutation!r}: known ids are {[m.id for m in MUTATIONS]}")
        return 2
    selected = [m for m in MUTATIONS if args.mutation is None or m.id == args.mutation]

    with scratch_worktree(args.repo, args.parent) as tree:
        baseline = {gate: gate_exit(tree, gate, run=run) for gate in _baseline_gates(selected)}
        red = {gate: code for gate, code in baseline.items() if code != 0}
        if red:
            print(f"baseline: gates already red, mutating nothing: {red}")
            return 1
        print(f"baseline: {len(baseline)} gate(s) green on the unmutated tree")
        behaved = True
        for mutation in selected:
            with scratch_worktree(args.repo, args.parent) as tree:
                try:
                    mutation.apply(tree)
                except MutationError as error:
                    print(f"{mutation.id}: apply failed: {error}")
                    behaved = False
                    continue
                for gate in mutation.gates:
                    code = gate_exit(tree, gate, run=run)
                    print(f"{mutation.id}: gate {gate} exit {code}")
                    if code == 0:
                        behaved = False
    return 0 if behaved else 1


if __name__ == "__main__":
    sys.exit(main())
