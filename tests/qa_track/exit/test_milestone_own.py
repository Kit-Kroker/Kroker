"""Q606: the milestone clauses no other task tests. AS-PAR-01 (M0), AS-PLT-10 (M3).

Marker `qa_stack`, as Q606's Verify names it: the gate runs on the stack target, though these checks
are local. Each runs without a stack:

- `test_as_par_01`: every route of today has its parity operation (`python -m
  scripts.contracts.parity`, judged by exit code), and FastAPI is gone from the
  lockfile (a text scan of `uv.lock`, which reads no source). The parity half is
  green now; the lockfile half is red until T521 removes the package, and the
  failure says so.
- `test_as_plt_10`: P5's tidy-up re-run completed through the API and its before/after delta is
  recorded in `verification.md`. That record does not exist yet; the test skips, naming its owners
  (M3's BE tasks T218 and T219) and the missing file, rather than failing.

The PAR-01 clause "the existing end-to-end suite passes against the new services"
has no suite in this test file. The QA-3 suite rerun on the stack in phase 4 is
that proof, and milestones.yaml names it in the M0 entry.

`test_milestones_yaml_pins_the_exit_table` holds milestones.yaml to the table: the task set of each
milestone is the table's, so an edit that drops a proof fails here, before Q608 runs it.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from tests.qa_track.exit.core_without_ee import CORE_MARKERS

pytestmark = pytest.mark.qa_stack

REPO = Path(__file__).resolve().parents[3]
MILESTONES = REPO / "tests" / "qa_track" / "exit" / "milestones.yaml"
LOCKFILE = REPO / "uv.lock"
PLT10_RECORD = REPO / ".specify" / "specs" / "027-p7-console" / "verification.md"

# The task set of each milestone, from tasks-qa.md §Milestone exits. The QA-3 suite row of M0 is the
# phase-4 rerun, named by the suite rather than a Q-id, so it is listed as "QA-3".
EXIT_TABLE: dict[str, set[str]] = {
    "M0": {"Q606", "Q206", "QA-3"},
    "M1": {"Q203", "Q207", "Q407", "Q601", "Q406"},
    "M2": {"Q502", "Q503", "Q404"},
    "M3": {"Q504", "Q403", "Q404", "Q606"},
    "M4": {"Q307", "Q406", "Q304", "Q601"},
    "M5": {"Q601"},
    "M6": {"Q405", "Q310", "Q408", "Q205"},
    "M7": {"Q604"},
    "M8": {"Q602"},
    "M9": {"Q603"},
    "M10": {"Q509", "Q605"},
}
FASTAPI_PACKAGE = re.compile(r'^name = "fastapi"$', re.MULTILINE)


def test_as_par_01():  # clause: AS-PAR-01
    """AS-PAR-01 (M0): every route of today has its parity operation, and FastAPI is gone from the
    lockfile. The parity check runs as a command and is judged by its exit code."""
    parity = subprocess.run(
        [sys.executable, "-m", "scripts.contracts.parity"],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    assert parity.returncode == 0, (
        f"`python -m scripts.contracts.parity` exited {parity.returncode}; a route of today has no "
        f"parity operation. Output tail: {(parity.stdout + parity.stderr)[-600:]!r}"
    )
    lock = LOCKFILE.read_text(encoding="utf-8")
    assert not FASTAPI_PACKAGE.search(lock), (
        "uv.lock still names the fastapi package: M0 needs FastAPI gone from the lockfile "
        "(T521 removes it)"
    )


def test_as_plt_10():  # clause: AS-PLT-10
    """AS-PLT-10 (M3): P5's tidy-up re-run completed through the API, and its before/after delta is
    recorded in verification.md. The record is M3's BE output; until it exists, the test skips."""
    if not PLT10_RECORD.is_file():
        pytest.skip(
            f"AS-PLT-10 / FR-PLT-028: the tidy-up re-run record {PLT10_RECORD.relative_to(REPO)} "
            "does not exist yet. Its owners are M3's BE tasks T218 and T219."
        )
    text = PLT10_RECORD.read_text(encoding="utf-8")
    assert re.search(r"tidy", text, re.IGNORECASE), "the record names no tidy-up re-run"
    assert re.search(r"\bbefore\b", text, re.IGNORECASE) and re.search(
        r"\bafter\b", text, re.IGNORECASE
    ), "the record has no before/after delta"
    assert re.search(r"\bAPI\b", text), "the record does not show the re-run going through the API"


def test_milestones_yaml_pins_the_exit_table():  # clause: AS-PAR-01
    """milestones.yaml names, for each milestone, exactly the tasks of the §Milestone exits table,
    and every proof names a node, a command, or both."""
    document = yaml.safe_load(MILESTONES.read_text(encoding="utf-8"))
    milestones = document.get("milestones") if isinstance(document, dict) else None
    assert isinstance(milestones, dict), "milestones.yaml has no `milestones` mapping"
    assert set(milestones) == set(EXIT_TABLE), (
        f"the milestones are {sorted(milestones)}, expected {sorted(EXIT_TABLE)}"
    )
    for name, expected in EXIT_TABLE.items():
        entry = milestones[name]
        proofs = entry.get("proofs") or []
        tasks = {str(proof.get("task", "")).split()[0] for proof in proofs}
        assert tasks == expected, (
            f"{name}: the proofs name tasks {sorted(tasks)}, "
            f"the exit table names {sorted(expected)}"
        )
        assert entry.get("exit"), f"{name} has no exit clause text"
        for proof in proofs:
            assert proof.get("node") or proof.get("command"), (
                f"{name}: the proof for {proof.get('task')} names neither a node nor a command"
            )


def test_core_without_ee_pins_the_fast_tier_expression():  # clause: AS-ID-19
    """AS-ID-19: the core suite the standalone command runs is the fast tier's own expression, so a
    drift in what counts as core fails here, not silently in the exit run."""
    assert CORE_MARKERS == (
        "not slow and not temporal and not docker and not prompt_eval and not crew and not mcp "
        "and not contract and not qa_stack"
    ), f"the core suite's marker expression drifted: {CORE_MARKERS!r}"
