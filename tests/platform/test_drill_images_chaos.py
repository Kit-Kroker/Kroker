"""027 BE-4 (portion 2, unit 3): mutation rows over the drill's image-pull helpers.

The helpers live in tests/platform/test_drill_images.py (qa-happy's file, imported here, not
edited): `_pull_list_names_no_tree_built_image` and `_build_line_covers_the_tree_built_images`.
Both raise AssertionError on a text that gets the drill's image step wrong.

The fix has landed (temporal built beside migrate, pulled never), so on the real
deploy/scripts/drill.sh both helpers pass. These rows re-break the wiring one line at a time
on a tmp copy and require each helper to catch its regression, naming temporal:

  m01 re-add ' temporal' to the real pull line   -> the pull helper must raise;
  m02 drop temporal from the real build line     -> the build helper must raise.

Each row first runs its helper on the real text as the premise (it passes: the fix is in), so a
helper that raised on the fix itself would fail here too. They were written the other way round
when the fix had not landed -- the premises asserted the RED -- and were inverted when it did.

All rows are fast tier: no Docker, no network, no docker compose. Nothing is written outside
tmp_path.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.platform.test_drill_images import (
    DRILL,
    TREE_BUILT,
    _build_line_covers_the_tree_built_images,
    _pull_list_names_no_tree_built_image,
)

PULL_FIXED = "pull -q postgres temporal-schema temporal-namespace rustfs rustfs-init"
PULL_REGRESSED = "pull -q postgres temporal-schema temporal temporal-namespace rustfs rustfs-init"
BUILD_FIXED = "build migrate temporal >/dev/null"
BUILD_REGRESSED = "build migrate >/dev/null"


def _edit(text: str, old: str, new: str) -> str:
    """Replace one exact occurrence. A mutation that matches nothing, or twice, is a bad row."""
    assert text.count(old) == 1, f"expected exactly one {old!r}, found {text.count(old)}"
    return text.replace(old, new)


def _real_text(tmp_path: Path) -> str:
    """drill.sh's text, written to a tmp copy and read back: the rows run on a file, not a
    string, and the repo's own script is never touched."""
    copy = tmp_path / "drill.sh"
    copy.write_text(DRILL.read_text(encoding="utf-8"), encoding="utf-8")
    return copy.read_text(encoding="utf-8")


def test_m01_re_adding_temporal_to_the_pull_line_is_caught(tmp_path: Path):
    real = _real_text(tmp_path)
    _pull_list_names_no_tree_built_image(real)  # premise: the landed fix passes the pull helper
    mutated = _edit(real, PULL_FIXED, PULL_REGRESSED)
    with pytest.raises(AssertionError, match=f"the pull names '{TREE_BUILT}'"):
        _pull_list_names_no_tree_built_image(mutated)


def test_m02_dropping_temporal_from_the_build_line_is_caught(tmp_path: Path):
    real = _real_text(tmp_path)
    _build_line_covers_the_tree_built_images(real)  # premise: the landed fix passes the helper
    mutated = _edit(real, BUILD_FIXED, BUILD_REGRESSED)
    with pytest.raises(AssertionError, match=f"no build line names '{TREE_BUILT}'"):
        _build_line_covers_the_tree_built_images(mutated)
