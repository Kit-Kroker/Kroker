"""027 BE-4 (portion 2, unit 3): the restore drill's step 1 pulls an image that is built here.

deploy/scripts/drill.sh step 1 builds the kroker image from this tree (`build migrate`, which
tags the shared kroker-worker image), then pulls the pinned images from GHCR: postgres,
temporal-schema, temporal, temporal-namespace, rustfs and rustfs-init. The `temporal` service's
image is ghcr.io/kit-kroker/kroker-temporal, built from this checkout (its build context is
deploy/temporal/authorizer, docker-compose.prod.yml) and not published to GHCR, so the pull dies
with "denied" and the drill never reaches its restore. install.sh says the same thing about the
Temporal server's image ("it is built from this checkout", the check on the line that names
TEMPORAL_IMAGE). The drill's own `up --no-build` for the Temporal services (step 2) needs that
image already built locally.

The fix belongs to the implementer: add `temporal` to the build line and drop it from the pull
list. These rows are the failing pins for it. They take the script's text so that a mutation of
the text can be run through the same helpers; the rows call them on the real file.

Rows (fast tier, no Docker; RED today):
  d01 the pull line names no tree-built image: `temporal` is not pulled, and the pinned externals
      are (RED today: the pull line names temporal)
  d02 a build line builds migrate and temporal together (RED today: no build line names temporal)
"""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DRILL = REPO_ROOT / "deploy/scripts/drill.sh"
PINNED_EXTERNALS = ("postgres", "temporal-schema", "temporal-namespace", "rustfs", "rustfs-init")
TREE_BUILT = "temporal"


def _pull_lists(text: str) -> list[list[str]]:
    """The service names on every `pull -q ...` command, one list per line. A shell operator or
    redirection (`>`, `|`, `&`, `;`) ends the names, so `>/dev/null 2>&1 ||` is not a name."""
    lists: list[list[str]] = []
    for line in text.splitlines():
        tokens = line.split()
        for i in range(len(tokens) - 1):
            if tokens[i] == "pull" and tokens[i + 1] == "-q":
                names: list[str] = []
                for tok in tokens[i + 2 :]:
                    if any(ch in tok for ch in "<>|&;"):
                        break
                    names.append(tok)
                lists.append(names)
    return lists


def _pull_list_names_no_tree_built_image(text: str) -> None:
    pulls = _pull_lists(text)
    assert pulls, "no `pull -q` command in the script"
    for names in pulls:
        assert TREE_BUILT not in names, (
            f"the pull names {TREE_BUILT!r}, an image built from this checkout and not on GHCR: "
            f"{' '.join(names)}"
        )
        for pinned in PINNED_EXTERNALS:
            assert pinned in names, f"the pinned image {pinned!r} is not pulled: {' '.join(names)}"


def _build_line_covers_the_tree_built_images(text: str) -> None:
    """A `build` command that names migrate (the shared kroker-worker image) must also name
    temporal. Tokens, not substrings: `temporal-schema` is not `temporal`, and a path is not a
    service."""
    builds = [line for line in text.splitlines() if {"build", "migrate"} <= set(line.split())]
    assert builds, "no `build` command in the script names migrate"
    assert any(TREE_BUILT in line.split() for line in builds), (
        f"no build line names {TREE_BUILT!r} beside migrate; the Temporal image is built from "
        f"this checkout, so step 1 must build it: {builds[0].strip()}"
    )


def test_d01_the_pull_line_names_no_tree_built_image():
    _pull_list_names_no_tree_built_image(DRILL.read_text(encoding="utf-8"))


def test_d02_a_build_line_covers_the_tree_built_images():
    _build_line_covers_the_tree_built_images(DRILL.read_text(encoding="utf-8"))
