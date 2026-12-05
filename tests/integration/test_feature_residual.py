"""Integration residual verification for Task 21.

020 T026: the feature.py ceiling row is deleted with the file itself."""

from __future__ import annotations

import json
import pathlib


def test_the_four_src_entries_left_the_baseline():
    baseline = json.loads(pathlib.Path(".file-size-baseline.json").read_text(encoding="utf-8"))
    assert not [k for k in baseline if k.startswith("src/")], baseline
    # The one survivor is out of A's scope by the spec's "Does not cover".
    # factory.yaml: baselined at its landed count by the ceiling ruling (flag-ceiling-1, 4 Dec
    # 2026, shape (a)); this row amended by its owner under flag-tier-baseline-1 (5 Dec, (a)).
    # agents.yaml: baselined at its landed count on the same standing form (flag-ceiling-1, 4 Dec
    # 2026); this set amended by its owner under flag-tier-baseline-2 (5 Dec 2026, shape (a)).
    assert set(baseline) <= {
        "tests/test_assessment_workflow_e2e.py",
        "api/control-plane/paths/factory.yaml",
        "api/control-plane/paths/agents.yaml",
    }


def test_every_stage_row_says_migrated():
    table = pathlib.Path("AGENTS.md").read_text(encoding="utf-8")
    assert "in `feature.py`" not in table
    assert "types moved, step pending" not in table
