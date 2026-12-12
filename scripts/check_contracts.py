"""P7's one entry point for the contract checks (T030): the steps of R-09, in order.

`python scripts/check_contracts.py` runs every step of ``STEPS`` — ``npm ci``, redocly lint,
the bundle, the examples, the scenario ids, the permission oracle, the agent roles, the
engine-contract drift check, parity, the codegen drift check, oasdiff — and stops at the first
that fails, naming it and what was not run.
``--only lint,bundle`` runs just those, still in the table's order.
``tests/contracts/test_check_contracts.py`` is the contract of this behaviour (T029).

The two child-process steps FAIL when ``npm`` or ``node`` is not on PATH; they never skip. A
skipped check is a green run that checked nothing (``scripts/check_ui.py`` skips, and says why).

``install`` runs ``npm ci`` at the repository root: every workspace, by the orchestrator's ruling of
2026-11-27. It is not the task's own ``npm ci -w api``: measured on 2026-11-27 with npm 10.9.3, in a
checkout where every workspace was installed (237 entries), it left 26 — the dashboard's and the
UI's packages were removed. ``npm ci`` removes ``node_modules`` and installs it again from the
lockfile, every workspace.
"""

from __future__ import annotations

import argparse
import inspect
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

# Run as a script (`python scripts/check_contracts.py`), the script's directory is on the path,
# not the repository root.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.contracts import (
    agent_roles,
    bundle,
    codegen,
    engine_drift,
    oasdiff,
    parity,
    permissions,
    scenarios,
    validate_examples,
)
from scripts.contracts.bundle import REDOCLY_CLI, REPO_ROOT

API = REPO_ROOT / "api"
# Python 3.14's argparse colours its usage and error lines when the terminal asks for it
# (FORCE_COLOR, a tty); 3.13's has no colour. The wrapper's own lines read the same in every
# terminal and every log, so colour is off where there is any.
_ARGPARSE_COLOURS = "color" in inspect.signature(argparse.ArgumentParser.__init__).parameters
_COLOUR_OFF: dict[str, Any] = {"color": False} if _ARGPARSE_COLOURS else {}


def _child(step: str, command: list[str], cwd: Path, env: dict[str, str] | None = None) -> int:
    """Run `command` for `step`; the child's status is the step's.

    The child's output is not captured: it goes where the wrapper's own goes, in place.
    """
    program = shutil.which(command[0])
    if program is None:
        print(
            f"check {step}: error: {command[0]} is not on PATH; the step did not run",
            file=sys.stderr,
        )
        return 1
    status = subprocess.run([program, *command[1:]], cwd=cwd, env=env, check=False).returncode
    if status:
        print(f"check {step}: error: {' '.join(command)} exited {status}", file=sys.stderr)
    return status


def step_install() -> int:
    """``npm ci``, from the repository root: every workspace."""
    return _child("install", ["npm", "ci"], REPO_ROOT)


def step_lint() -> int:
    """redocly lint of every document `api/redocly.yaml` lists, from `api/` as its header says."""
    if not REDOCLY_CLI.is_file():
        print(
            f"check lint: error: {REDOCLY_CLI} is not installed; run the step install first",
            file=sys.stderr,
        )
        return 1
    return _child(
        "lint",
        ["node", str(REDOCLY_CLI), "lint"],
        API,
        {**os.environ, "REDOCLY_TELEMETRY": "off"},
    )


def step_bundle() -> int:
    """The three documents bundled into `build/contracts/`."""
    return bundle.main()


def step_examples() -> int:
    """Every example validated against its bundle."""
    return validate_examples.main()


def step_scenarios() -> int:
    """The scenario-id check."""
    return scenarios.main()


def step_permissions() -> int:
    """The permission-oracle check."""
    return permissions.main()


def step_roles() -> int:
    """The role-table zone check."""
    return agent_roles.main()


def step_engine() -> int:
    """The engine-contract drift check: the models' JSON Schema against the documents'."""
    return engine_drift.main()


def step_parity() -> int:
    """The parity check: every route today's code serves, carried once."""
    return parity.main()


def step_codegen() -> int:
    """The drift check: regenerate in place, then fail on any drift from the index."""
    return codegen.main(["check"])


def step_oasdiff() -> int:
    """The breaking-change diff against the released tag."""
    return oasdiff.main()


STEPS: tuple[tuple[str, Callable[[], int]], ...] = (
    ("install", step_install),
    ("lint", step_lint),
    ("bundle", step_bundle),
    ("examples", step_examples),
    ("scenarios", step_scenarios),
    ("permissions", step_permissions),
    ("roles", step_roles),
    ("engine", step_engine),
    ("parity", step_parity),
    ("codegen", step_codegen),
    ("oasdiff", step_oasdiff),
)

BANNER = "=== contracts: {} ==="
OK = "check contracts ok: {} of {} steps"
STOP = "check contracts: stopped at {} (status {}); not run: {}"


def _selection(argv: list[str] | None, names: list[str]) -> list[str]:
    """The steps to run, in the table's order; a usage error on any name that is not a step."""
    # ASCII only in what the wrapper prints: under a locale that is not UTF-8 a character
    # outside ASCII makes the write fail (tests/contracts/test_check_contracts_ascii.py).
    parser = argparse.ArgumentParser(
        prog="check_contracts.py",
        description="Run the contract checks in order - "
        + ", ".join(names)
        + " - and stop at the first that fails.",
        allow_abbrev=False,
        **_COLOUR_OFF,
    )
    parser.add_argument(
        "--only",
        action="append",
        default=[],
        metavar="STEPS",
        help="comma-separated steps to run (default: every step, in order)",
    )
    arguments = parser.parse_args(argv)
    if not arguments.only:
        return list(names)
    wanted = [name.strip() for value in arguments.only for name in value.split(",")]
    unknown = [name for name in wanted if name not in names]
    if unknown:
        parser.error(
            f"--only: no such step: {', '.join(repr(name) for name in unknown)}; "
            f"steps: {', '.join(names)}"
        )
    return [name for name in names if name in wanted]


def main(argv: list[str] | None = None) -> int:
    """Run the selected steps; 0 when each returned 0, 1 when one did not."""
    names = [name for name, _ in STEPS]
    functions = dict(STEPS)
    chosen = _selection(argv if argv is not None else sys.argv[1:], names)
    for index, name in enumerate(chosen):
        print(BANNER.format(name), flush=True)
        outcome: int | str
        try:
            outcome = functions[name]()
        except SystemExit as error:  # an exit is not a return: the step has not passed
            outcome = f"SystemExit({error.code!r})"
        if outcome != 0:
            print(
                STOP.format(name, outcome, ", ".join(chosen[index + 1 :]) or "none"),
                file=sys.stderr,
                flush=True,
            )
            return 1
    print(OK.format(len(chosen), len(names)), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
