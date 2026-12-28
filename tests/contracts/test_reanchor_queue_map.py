"""T103 (BE-1): happy path and refusals of `scripts/contracts/reanchor_queue_map.py`.

The script moves the anchors and the counts of `docs/data-model/queues.md` to the AST walk of
`src/`, and refuses, with a named error, every change request: a row added, a row removed, a Class
cell changed. Each test works on a copy of the repository's `src/` and map under `tmp_path`; the
tree itself is read, never written.
"""

import importlib
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from sdlc.pools import HARNESS_ACTIVITIES

ROOT = Path(__file__).resolve().parents[2]
MAP = Path("docs/data-model/queues.md")
SCRIPT = ROOT / "scripts" / "contracts" / "reanchor_queue_map.py"
POOLS_LINE = re.compile(r"built: src/sdlc/pools\.py:(\d+)")
STALE_FILES = ("src/sdlc/pools.py", "src/sdlc/vcs/integration.py", "src/sdlc/demo/fakes.py")


def mod() -> Any:
    return importlib.import_module("scripts.contracts.reanchor_queue_map")


def repo(tmp_path: Path) -> Path:
    """A copy of the tree's src/ and map under tmp_path, anchored as the tree is."""
    root = tmp_path / "repo"
    shutil.copytree(ROOT / "src", root / "src", ignore=shutil.ignore_patterns("__pycache__"))
    (root / MAP).parent.mkdir(parents=True)
    shutil.copyfile(ROOT / MAP, root / MAP)
    return root


def text_of(root: Path) -> str:
    return (root / MAP).read_text(encoding="utf-8")


def cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def row(text: str, name: str) -> str:
    """The one line of the map that is the live row of `name`."""
    lines = [line for line in text.splitlines() if line.startswith(f"| `{name}` |")]
    assert len(lines) == 1, f"{name}: {len(lines)} lines start its row"
    return lines[0]


def activity_lines(lines: list[str]) -> list[str]:
    """The lines of the live table: the rows of the Activities section."""
    start = lines.index("## Activities")
    end = lines.index("## Planned activities")
    return [line for line in lines[start:end] if line.startswith("| `")]


def stale_src(root: Path) -> None:
    """Moves every line of three files down by one: a blank line on top of each."""
    for rel in STALE_FILES:
        path = root / rel
        path.write_text("\n" + path.read_text(encoding="utf-8"), encoding="utf-8")


def edit_row(text: str, name: str, old: str, new: str) -> str:
    line = row(text, name)
    assert old in line, f"{name}: {old!r} is not in its row"
    return text.replace(line, line.replace(old, new))


def adds_two_defns(root: Path, text: str) -> str:
    """Two activity defns under names the live table does not hold."""
    (root / "src" / "sdlc" / "qa_probe.py").write_text(
        "from temporalio import activity\n\n\n"
        '@activity.defn(name="qa_probe_one")\n'
        "async def probe_one() -> None:\n"
        "    return None\n\n\n"
        '@activity.defn(name="qa_probe_two")\n'
        "async def probe_two() -> None:\n"
        "    return None\n",
        encoding="utf-8",
    )
    return text


def removes_a_defn(root: Path, text: str) -> str:
    """assess_risk loses its decorator, so the walk no longer finds its name."""
    path = root / "src" / "sdlc" / "assessment" / "activities.py"
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    index = next(i for i, line in enumerate(lines) if line.startswith("async def assess_risk("))
    assert lines[index - 1] == "@activity.defn\n"
    del lines[index - 1]
    path.write_text("".join(lines), encoding="utf-8")
    return text


def builds_a_row_outside_harness(root: Path, text: str) -> str:
    """assess_risk is cited as built, but its name is not a HARNESS_ACTIVITIES literal."""
    return edit_row(text, "assess_risk", "design: docs/adr.md:103", "built: src/sdlc/pools.py:54")


def drops_a_harness_build(root: Path, text: str) -> str:
    """build_verification_branch is a HARNESS_ACTIVITIES literal, but its By cites no build.
    The built cell is read from the live map, so a re-anchored pools.py cannot stale this."""
    built = re.search(r"built: src/sdlc/pools\.py:\d+", row(text, "build_verification_branch"))
    assert built is not None, "build_verification_branch's row cites no build"
    return edit_row(text, "build_verification_branch", built.group(0), "design: docs/adr.md:103")


# (the case's id, the error's kind, the change put on the copy, the names the error must hold)
REFUSALS: list[Any] = [
    ("add-row", "add-row", adds_two_defns, ("qa_probe_one", "qa_probe_two")),
    ("remove-row", "remove-row", removes_a_defn, ("assess_risk",)),
    (
        "change-class-built-outside-harness",
        "change-class",
        builds_a_row_outside_harness,
        ("assess_risk",),
    ),
    (
        "change-class-harness-without-built",
        "change-class",
        drops_a_harness_build,
        ("build_verification_branch",),
    ),
]


def test_the_trees_own_map_is_already_anchored() -> None:
    original = (ROOT / MAP).read_text(encoding="utf-8")
    assert mod().reanchor(original, ROOT) == original


_CITED = re.compile(r"`(src/[^`]+?):(\d+)`")


def _shifted(line: str) -> str:
    """The row as it must read once every line of the three stale files moved down by
    one; every other citation stays. Derived from the LIVE row, so a re-anchored tree
    cannot stale this expectation."""

    def bump(match: re.Match[str]) -> str:
        path, number = match.group(1), int(match.group(2))
        return f"`{path}:{number + 1 if path in STALE_FILES else number}`"

    line = _CITED.sub(bump, line)
    built = POOLS_LINE.search(line)
    if built is not None:
        line = line.replace(built.group(0), f"built: src/sdlc/pools.py:{int(built.group(1)) + 1}")
    return line


def test_stale_defined_in_cells_cite_the_walks_lines_with_fakes_last(tmp_path: Path) -> None:
    root = repo(tmp_path)
    original = text_of(root)
    stale_src(root)
    result = mod().reanchor(original, root)
    assert row(result, "build_verification_branch") == _shifted(
        row(original, "build_verification_branch")
    )
    retention = row(result, "apply_session_retention")
    assert retention == _shifted(row(original, "apply_session_retention"))
    # fakes last: the real definition is cited before the demo fake
    assert retention.index("retention.py") < retention.index("demo/fakes.py")


def test_stale_built_cells_cite_the_pools_literal_lines(tmp_path: Path) -> None:
    root = repo(tmp_path)
    original = text_of(root)
    stale_src(root)
    result = mod().reanchor(original, root)
    built = [line for line in original.splitlines() if "| built: src/sdlc/pools.py:" in line]
    assert len(built) == len(HARNESS_ACTIVITIES)  # every harness literal has its built: row
    for line in built:
        name = cells(line)[0].strip("`")
        number = int(POOLS_LINE.search(line).group(1))
        assert cells(row(result, name))[-1] == f"built: src/sdlc/pools.py:{number + 1}"


def test_a_stale_activities_count_is_set_to_the_live_rows_of_its_class(tmp_path: Path) -> None:
    root = repo(tmp_path)
    original = text_of(root)
    class_row = next(
        line for line in original.splitlines() if line.startswith("| `kroker-sandbox` |")
    )
    assert original.count(class_row) == 1
    count = f"| {len(HARNESS_ACTIVITIES)} |"
    stale = original.replace(
        class_row, class_row.replace(count, f"| {len(HARNESS_ACTIVITIES) - 1} |")
    )
    assert stale != original
    assert mod().reanchor(stale, root) == original


def test_reanchoring_a_stale_map_twice_changes_nothing_more(tmp_path: Path) -> None:
    root = repo(tmp_path)
    original = text_of(root)
    stale_src(root)
    once = mod().reanchor(original, root)
    assert once != original
    assert mod().reanchor(once, root) == once


def test_only_the_anchor_cells_change(tmp_path: Path) -> None:
    root = repo(tmp_path)
    original = text_of(root)
    stale_src(root)
    result = mod().reanchor(original, root)
    before, after = original.splitlines(), result.splitlines()
    assert len(after) == len(before)
    live = set(activity_lines(before))
    changed = [(old, new) for old, new in zip(before, after, strict=True) if old != new]
    assert len(changed) >= 2
    for old, new in changed:
        assert old in live, f"a line outside the live table changed: {old!r}"
        old_cells, new_cells = cells(old), cells(new)
        assert len(old_cells) == len(new_cells) == 4
        assert new_cells[0] == old_cells[0]
        assert new_cells[2] == old_cells[2]
        if old_cells[3].startswith("design:"):
            assert new_cells[3] == old_cells[3]


def test_main_rewrites_a_stale_map_and_prints_one_line(tmp_path: Path, capsys: Any) -> None:
    root = repo(tmp_path)
    original = text_of(root)
    stale_src(root)
    expected = mod().reanchor(original, root)
    assert expected != original
    assert mod().main(["--root", str(root)]) == 0
    assert text_of(root) == expected
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 1 and out[0].startswith(mod().PREFIX)


def test_main_leaves_an_anchored_map_byte_identical(tmp_path: Path, capsys: Any) -> None:
    root = repo(tmp_path)
    before = (root / MAP).read_bytes()
    assert mod().main(["--root", str(root)]) == 0
    assert (root / MAP).read_bytes() == before
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 1 and out[0].startswith(mod().PREFIX)


def test_main_leaves_an_anchored_map_unwritten_a_read_only_map_is_no_error(
    tmp_path: Path, capsys: Any
) -> None:
    root = repo(tmp_path)
    path = root / MAP
    before = path.read_bytes()
    path.chmod(0o444)
    try:
        assert mod().main(["--root", str(root)]) == 0
        assert path.read_bytes() == before
        out = capsys.readouterr().out.splitlines()
        assert len(out) == 1 and out[0].startswith(mod().PREFIX)
    finally:
        path.chmod(0o644)


def test_the_script_runs_as_a_file_and_rewrites_a_stale_map(tmp_path: Path) -> None:
    root = repo(tmp_path)
    stale_src(root)
    run = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 0, run.stderr
    assert row(text_of(root), "apply_session_retention") == (
        "| `apply_session_retention` | `src/sdlc/artifacts/retention.py:35`, "
        "`src/sdlc/demo/fakes.py:226` | kroker-light | design: docs/adr.md:103 |"
    )


def test_a_map_whose_activities_header_differs_is_a_map_error_naming_the_path(
    tmp_path: Path,
) -> None:
    root = repo(tmp_path)
    text = text_of(root).replace(
        "| Activity | Defined in | Class | By |", "| Activity | Defined in | Class | Basis |"
    )
    with pytest.raises(mod().MapError) as caught:
        mod().reanchor(text, root)
    assert "queues.md" in str(caught.value)


def test_main_refuses_an_absent_map_with_one_stderr_line_naming_its_path(
    tmp_path: Path, capsys: Any
) -> None:
    root = repo(tmp_path)
    (root / MAP).unlink()
    assert mod().main(["--root", str(root)]) == 1
    assert not (root / MAP).exists()
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 1 and err[0].startswith(mod().PREFIX)
    assert "queues.md" in err[0]


@pytest.mark.parametrize(
    ("case", "kind", "names"),
    [pytest.param(case, kind, names, id=case_id) for case_id, kind, case, names in REFUSALS],
)
def test_a_refusal_names_its_kind_and_every_activity_it_concerns(
    tmp_path: Path, case: Callable[[Path, str], str], kind: str, names: tuple[str, ...]
) -> None:
    root = repo(tmp_path)
    text = case(root, text_of(root))
    with pytest.raises(mod().Refused) as caught:
        mod().reanchor(text, root)
    assert caught.value.kind == kind
    for name in names:
        assert name in str(caught.value)


@pytest.mark.parametrize(
    ("case", "kind", "names"),
    [pytest.param(case, kind, names, id=case_id) for case_id, kind, case, names in REFUSALS],
)
def test_main_refuses_with_one_stderr_line_and_leaves_the_map_byte_identical(
    tmp_path: Path,
    capsys: Any,
    case: Callable[[Path, str], str],
    kind: str,
    names: tuple[str, ...],
) -> None:
    root = repo(tmp_path)
    (root / MAP).write_text(case(root, text_of(root)), encoding="utf-8")
    before = (root / MAP).read_bytes()
    assert mod().main(["--root", str(root)]) == 1
    assert (root / MAP).read_bytes() == before
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 1 and err[0].startswith(mod().PREFIX)
    for name in names:
        assert name in err[0]


# ---- adversarial: qa-chaos (T103) ----

NOTIFY = "`src/sdlc/notify/activities.py:31`"
NOTIFY_FAKE = "`src/sdlc/demo/fakes.py:262`"


def put(root: Path, rel: str, source: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")


def swap(root: Path, rel: str, old: str, new: str) -> None:
    """Replaces the one `old` of a file under the root."""
    path = root / rel
    source = path.read_text(encoding="utf-8")
    assert source.count(old) == 1, f"{rel}: {source.count(old)} of {old!r}"
    path.write_text(source.replace(old, new), encoding="utf-8")


def defn(name: str) -> str:
    """A module of one activity registered as `name`; its def is on line 5."""
    return (
        "from temporalio import activity\n\n\n"
        f'@activity.defn(name="{name}")\n'
        "async def probe() -> None:\n"
        "    return None\n"
    )


def class_line(text: str, key: str) -> str:
    lines = [line for line in text.splitlines() if line.startswith(f"| `{key}` |")]
    assert len(lines) == 1, f"{key}: {len(lines)} classes rows"
    return lines[0]


def counted(text: str, key: str, value: str) -> str:
    """The text with the Activities cell of a classes row set."""
    line = class_line(text, key)
    head = line.rstrip().rstrip("|").rsplit("|", 1)[0]
    return text.replace(line, f"{head}| {value} |")


def test_the_walk_takes_the_name_keyword_else_the_function_name(tmp_path: Path) -> None:
    put(
        tmp_path,
        "src/pkg/a.py",
        "from temporalio import activity\n\n\n"
        "@activity.defn\n"
        "def bare():\n    pass\n\n\n"
        "@activity.defn()\n"
        "async def called():\n    pass\n\n\n"
        '@activity.defn(name="registered")\n'
        "async def function_name():\n    pass\n",
    )
    assert mod().activity_defns(tmp_path) == {
        "bare": [("src/pkg/a.py", 5)],
        "called": [("src/pkg/a.py", 10)],
        "registered": [("src/pkg/a.py", 15)],
    }


def test_the_walk_cites_the_def_line_under_a_long_decorator_stack(tmp_path: Path) -> None:
    put(
        tmp_path,
        "src/a.py",
        "from temporalio import activity\n\n\n"
        "@activity.defn(\n"
        '    name="spread",\n'
        ")\n"
        "@staticmethod\n"
        "async def probe():\n    pass\n",
    )
    assert mod().activity_defns(tmp_path) == {"spread": [("src/a.py", 8)]}


def test_the_walk_orders_one_name_by_posix_path_then_line(tmp_path: Path) -> None:
    put(
        tmp_path,
        "src/a/z.py",
        "from temporalio import activity\n\n\n"
        "class Holder:\n"
        '    @activity.defn(name="twice")\n'
        "    def method(self):\n        pass\n\n\n"
        "@activity.defn\n"
        "def twice():\n    pass\n\n\n"
        "def factory():\n"
        "    @activity.defn\n"
        "    async def twice():\n        pass\n",
    )
    put(tmp_path, "src/a.py", defn("twice"))
    assert mod().activity_defns(tmp_path) == {
        "twice": [("src/a.py", 5), ("src/a/z.py", 6), ("src/a/z.py", 11), ("src/a/z.py", 17)]
    }


def test_the_walk_counts_only_activity_defn_under_src(tmp_path: Path) -> None:
    put(
        tmp_path,
        "src/a.py",
        "from temporalio import activity, workflow\n"
        "from temporalio import activity as act\n"
        "from temporalio.activity import defn\n\n\n"
        "@workflow.defn\n"
        "class Flow:\n    pass\n\n\n"
        "@act.defn\n"
        "def aliased():\n    pass\n\n\n"
        "@defn\n"
        "def imported():\n    pass\n\n\n"
        "# @activity.defn\n"
        "def commented():\n"
        '    return "@activity.defn"\n',
    )
    put(tmp_path, "tests/b.py", defn("outside_src"))
    assert mod().activity_defns(tmp_path) == {}


def test_built_lines_reads_only_the_sets_literals_at_their_first_line(tmp_path: Path) -> None:
    source = (
        '''"""Names "run_lint"."""'''
        "\n"
        'OTHER = {"run_lint", "stranger"}\n'
        '# "run_lint"\n'
        "HARNESS_ACTIVITIES: frozenset[str] = frozenset(\n"
        "    {\n"
        '        # "commented"\n'
        '        "beta",\n'
        '        "run_lint",\n'
        '        "beta",\n'
        "    }\n"
        ")\n"
        'LATER = "run_lint"\n'
    )
    put(tmp_path, "src/sdlc/pools.py", source)
    assert mod().built_lines(tmp_path) == {"beta": 7, "run_lint": 8}


def test_a_defn_outside_demo_fakes_is_cited_before_the_fake_wherever_it_sorts(
    tmp_path: Path,
) -> None:
    root = repo(tmp_path)
    put(root, "src/sdlc/aa/fakes.py", defn("notify"))
    put(root, "src/sdlc/zz_probe.py", defn("notify"))
    result = mod().reanchor(text_of(root), root)
    assert cells(row(result, "notify"))[1] == (
        f"`src/sdlc/aa/fakes.py:5`, {NOTIFY}, `src/sdlc/zz_probe.py:5`, {NOTIFY_FAKE}"
    )


def test_a_name_only_the_fakes_define_keeps_its_row_citing_the_fake(tmp_path: Path) -> None:
    root = repo(tmp_path)
    path = root / "src" / "sdlc" / "notify" / "activities.py"
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    assert lines[29].startswith("@activity.defn"), f"premise: line 30 is {lines[29]!r}"
    lines[29] = "# no longer an activity\n"
    path.write_text("".join(lines), encoding="utf-8")
    result = mod().reanchor(text_of(root), root)
    assert cells(row(result, "notify"))[1] == NOTIFY_FAKE


def padless(text: str) -> list[Any]:
    """The lines, a table line as its cells: the padding of a refilled empty cell is open."""
    return [cells(line) if line.startswith("|") else line for line in text.split("\n")]


@pytest.mark.parametrize(
    "stale",
    [
        pytest.param("gone", id="prose"),
        pytest.param("", id="empty"),
        pytest.param("`src/sdlc/nope.py:1`", id="absent-file"),
        pytest.param(f"{NOTIFY_FAKE}, {NOTIFY}", id="fake-first"),
        pytest.param(NOTIFY, id="fake-dropped"),
    ],
)
def test_any_stale_defined_in_cell_is_replaced_by_the_walks(tmp_path: Path, stale: str) -> None:
    root = repo(tmp_path)
    original = text_of(root)
    text = edit_row(original, "notify", f"{NOTIFY}, {NOTIFY_FAKE}", stale)
    assert text != original
    assert padless(mod().reanchor(text, root)) == padless(original)


@pytest.mark.parametrize(
    "stale",
    [
        pytest.param("built: somewhere", id="no-path"),
        pytest.param("built: src/sdlc/nope.py:1", id="absent-file"),
        pytest.param("built:", id="bare"),
    ],
)
def test_a_malformed_built_cell_is_replaced_by_the_literals_line(
    tmp_path: Path, stale: str
) -> None:
    root = repo(tmp_path)
    original = text_of(root)
    built = re.search(r"built: src/sdlc/pools\.py:\d+", row(original, "build_verification_branch"))
    assert built is not None
    text = edit_row(original, "build_verification_branch", built.group(0), stale)
    assert mod().reanchor(text, root) == original


@pytest.mark.parametrize(
    ("key", "stale"),
    [
        pytest.param("kroker-eval", "5", id="class-with-no-live-row"),
        pytest.param("kroker-light", "many", id="not-a-number"),
        pytest.param("kroker-memory", "", id="empty"),
    ],
)
def test_any_stale_activities_cell_is_replaced_by_the_count(
    tmp_path: Path, key: str, stale: str
) -> None:
    root = repo(tmp_path)
    original = text_of(root)
    text = counted(original, key, stale)
    assert text != original
    assert padless(mod().reanchor(text, root)) == padless(original)


def test_counts_follow_the_class_cells_and_the_class_cell_is_left(tmp_path: Path) -> None:
    root = repo(tmp_path)
    original = text_of(root)
    moved = edit_row(original, "notify", "| kroker-light |", "| kroker-repo-read |")
    expected = counted(counted(moved, "kroker-light", "60"), "kroker-repo-read", "1")
    assert mod().reanchor(moved, root) == expected


def test_a_moved_anchor_leaves_the_rows_odd_spacing_as_it_was(tmp_path: Path) -> None:
    root = repo(tmp_path)
    original = text_of(root)
    stale_src(root)
    plain = row(original, "build_verification_branch")
    # the odd row is built from the LIVE anchors, so a re-anchored tree cannot stale it
    integ = re.search(r"src/sdlc/vcs/integration\.py:\d+", plain).group(0)
    pools = re.search(r"built: src/sdlc/pools\.py:\d+", plain).group(0)
    odd = "| `build_verification_branch` |   `" + integ + "`|kroker-sandbox  |" + pools + "    |  "
    result = mod().reanchor(original.replace(plain, odd), root)

    def bumped(cell: str) -> str:
        path, number = cell.rsplit(":", 1)
        return f"{path}:{int(number) + 1}"

    expected = odd.replace(integ, bumped(integ)).replace(pools, bumped(pools))
    assert expected in result.split("\n")


def test_crlf_line_endings_survive_a_rewrite(tmp_path: Path) -> None:
    root = repo(tmp_path)
    anchored = text_of(root).replace("\n", "\r\n")
    stale = counted(anchored.replace("\r\n", "\n"), "kroker-sandbox", "27").replace("\n", "\r\n")
    assert mod().reanchor(stale, root) == anchored


@pytest.mark.parametrize(
    "ending", [pytest.param("", id="none"), pytest.param("\n\n\n", id="blank-lines")]
)
def test_the_texts_ending_survives_a_rewrite(tmp_path: Path, ending: str) -> None:
    root = repo(tmp_path)
    anchored = text_of(root).rstrip("\n") + ending
    assert mod().reanchor(counted(anchored, "kroker-sandbox", "27"), root) == anchored


def test_a_stale_planned_anchor_and_a_fenced_row_are_left_alone(tmp_path: Path) -> None:
    root = repo(tmp_path)
    original = text_of(root)
    assert original.count("concept.md:832` | planned |") == 1
    fenced = "```\n| `notify` | `src/sdlc/nope.py:1` | kroker-light | built: nowhere |\n```\n\n"
    text = original.replace("concept.md:832` | planned |", "concept.md:1` | planned |")
    text = text.replace("## Planned activities", fenced + "## Planned activities")
    assert mod().reanchor(text, root) == text


def test_a_map_of_the_three_tables_alone_is_reanchored(tmp_path: Path) -> None:
    root = repo(tmp_path)
    original = text_of(root)
    start = original.index("## The eight classes")
    end = original.index("## What the table does not hold")
    tables = "".join(
        line
        for line in original[start:end].splitlines(keepends=True)
        if line.startswith(("## ", "|", "\n"))
    )
    assert mod().reanchor(counted(tables, "kroker-sandbox", "27"), root) == tables


def without_separator(text: str, header: str) -> str:
    lines = text.split("\n")
    at = lines.index(header) + 1
    assert set(lines[at]) <= set("|-: ") and "-" in lines[at]
    del lines[at]
    return "\n".join(lines)


CLASSES_HEADER = "| Class | Zone | Runs | Activities |"
LIVE_HEADER = "| Activity | Defined in | Class | By |"
PLANNED_HEADER = "| Activity | Class | Named at | Status |"


@pytest.mark.parametrize(
    "broken",
    [
        pytest.param(lambda t: without_separator(t, CLASSES_HEADER), id="classes-separator"),
        pytest.param(lambda t: without_separator(t, LIVE_HEADER), id="activities-separator"),
        pytest.param(lambda t: without_separator(t, PLANNED_HEADER), id="planned-separator"),
        pytest.param(
            lambda t: t.replace("## Planned activities", "## Planned"), id="planned-heading"
        ),
        pytest.param(
            lambda t: t.replace(PLANNED_HEADER, "| Activity | Class | Named at | State |"),
            id="planned-header",
        ),
        pytest.param(
            lambda t: t.replace(
                "## Planned activities",
                f"{LIVE_HEADER}\n| --- | --- | --- | --- |\n\n## Planned activities",
            ),
            id="second-activities-table",
        ),
    ],
)
def test_a_map_out_of_shape_is_a_map_error_and_the_file_is_left(
    tmp_path: Path, capsys: Any, broken: Callable[[str], str]
) -> None:
    root = repo(tmp_path)
    original = text_of(root)
    text = broken(original)
    assert text != original
    with pytest.raises(mod().MapError) as caught:
        mod().reanchor(text, root)
    assert "queues.md" in str(caught.value)
    (root / MAP).write_text(text, encoding="utf-8")
    assert mod().main(["--root", str(root)]) == 1
    assert (root / MAP).read_bytes() == text.encode("utf-8")
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 1 and err[0].startswith(mod().PREFIX)


def test_a_built_planned_activity_is_an_add_row(tmp_path: Path) -> None:
    root = repo(tmp_path)
    put(root, "src/sdlc/qa_probe.py", defn("publish_event"))
    with pytest.raises(mod().Refused) as caught:
        mod().reanchor(text_of(root), root)
    assert caught.value.kind == "add-row"
    assert "publish_event" in str(caught.value)


def test_a_harness_literal_left_only_in_a_comment_is_a_change_of_class(tmp_path: Path) -> None:
    root = repo(tmp_path)
    swap(root, "src/sdlc/pools.py", '"run_lint",', '# "run_lint",')
    with pytest.raises(mod().Refused) as caught:
        mod().reanchor(text_of(root), root)
    assert caught.value.kind == "change-class"
    assert "run_lint" in str(caught.value)


def test_two_removed_rows_are_both_named(tmp_path: Path) -> None:
    root = repo(tmp_path)
    ghost = "| `{}` | `src/sdlc/nope.py:1` | kroker-light | design: docs/adr.md:103 |"
    first = row(text_of(root), "apply_session_retention")
    text = text_of(root).replace(
        first, "\n".join([ghost.format("aaa_ghost"), first, ghost.format("zzz_ghost")])
    )
    with pytest.raises(mod().Refused) as caught:
        mod().reanchor(text, root)
    assert caught.value.kind == "remove-row"
    assert "aaa_ghost" in str(caught.value) and "zzz_ghost" in str(caught.value)


def test_both_directions_of_a_class_change_are_named_in_one_error(tmp_path: Path) -> None:
    root = repo(tmp_path)
    text = builds_a_row_outside_harness(root, drops_a_harness_build(root, text_of(root)))
    with pytest.raises(mod().Refused) as caught:
        mod().reanchor(text, root)
    assert caught.value.kind == "change-class"
    assert "assess_risk" in str(caught.value)
    assert "build_verification_branch" in str(caught.value)


@pytest.mark.parametrize(
    ("changes", "kind", "name"),
    [
        pytest.param(
            (drops_a_harness_build, removes_a_defn, adds_two_defns),
            "add-row",
            "qa_probe_one",
            id="all-three",
        ),
        pytest.param(
            (drops_a_harness_build, removes_a_defn),
            "remove-row",
            "assess_risk",
            id="remove-over-change",
        ),
    ],
)
def test_the_first_kind_in_kinds_order_is_the_one_raised(
    tmp_path: Path, changes: tuple[Callable[[Path, str], str], ...], kind: str, name: str
) -> None:
    root = repo(tmp_path)
    text = text_of(root)
    for change in changes:
        text = change(root, text)
    with pytest.raises(mod().Refused) as caught:
        mod().reanchor(text, root)
    assert mod().KINDS == ("add-row", "remove-row", "change-class")
    assert caught.value.kind == kind
    assert name in str(caught.value)


def test_a_refusal_with_stale_anchors_rewrites_nothing(tmp_path: Path, capsys: Any) -> None:
    root = repo(tmp_path)
    stale_src(root)
    adds_two_defns(root, "")
    before = (root / MAP).read_bytes()
    assert mod().main(["--root", str(root)]) == 1
    assert (root / MAP).read_bytes() == before
    assert capsys.readouterr().out == ""


def test_an_unknown_argument_is_a_usage_error_and_nothing_is_written(tmp_path: Path) -> None:
    root = repo(tmp_path)
    stale_src(root)
    before = (root / MAP).read_bytes()
    main = mod().main
    try:
        status = main(["--root", str(root), "--force"])
    except SystemExit as stop:
        status = stop.code
    assert status == 2
    assert (root / MAP).read_bytes() == before


def test_a_root_that_does_not_exist_is_one_stderr_line_naming_the_map(
    tmp_path: Path, capsys: Any
) -> None:
    root = tmp_path / "nowhere"
    assert mod().main(["--root", str(root)]) == 1
    assert not root.exists()
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 1 and err[0].startswith(mod().PREFIX)
    assert "queues.md" in err[0]
