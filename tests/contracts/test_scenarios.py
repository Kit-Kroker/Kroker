"""P7 scenario coverage (T016): every API-facing acceptance scenario has an example or an exemption.

An acceptance scenario `AS-<area>-<nn>` is cited in the spec files; a contract
example names the scenario it serves with a top-level `x-kroker-scenario`
key. The fixtures under `fixtures/scenarios/` are a stand-in spec, example
set and exemptions file. Every test that changes the set works on a copy
(`case`) in `tmp_path`, never on the fixtures.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest
import yaml

import scripts.contracts.scenarios as sc
from scripts.contracts.scenarios import (
    API_AREAS,
    NON_API_AREAS,
    Exemption,
    Finding,
    check_scenarios,
    load_exemptions,
    read_spec_ids,
)

FIXTURES = Path(__file__).parent / "fixtures" / "scenarios"
EXEMPTIONS = "exemptions.yaml"
CHAT = "examples/control-plane/chat"
PARITY_EXAMPLE = "examples/control-plane/projects/projects_listProjects.ok.yaml"
UNCOVERED = "API-facing scenario with no example and no exemption"

IDS = [
    "AS-CHT-01",
    "AS-CHT-02",
    "AS-EXIT1-01",
    "AS-EXIT1-02",
    "AS-HYB-05",
    "AS-HYB-06",
    "AS-ID-01",
    "AS-PAR-01",
    "AS-PAR-02",
    "AS-PLT-01",
    "AS-PLT-02",
]

SCENARIO_ID = re.compile(r"(?<![A-Za-z0-9])AS-[A-Z0-9]+-[0-9]{2}(?![A-Za-z0-9])")


@pytest.fixture
def case(tmp_path: Path) -> Path:
    """A writable copy of the fixtures: spec/, examples/, exemptions.yaml."""
    for part in ("spec", "examples"):
        shutil.copytree(FIXTURES / part, tmp_path / part)
    shutil.copy(FIXTURES / EXEMPTIONS, tmp_path / EXEMPTIONS)
    return tmp_path


def run(case: Path) -> list[Finding]:
    return check_scenarios(case / "spec", case / "examples", case / EXEMPTIONS)


def uncovered(findings: list[Finding]) -> list[str]:
    suffix = ": " + UNCOVERED
    return sorted(f.message.removesuffix(suffix) for f in findings if f.message.endswith(suffix))


def with_a_path(findings: list[Finding]) -> list[Finding]:
    return [f for f in findings if f.path is not None]


def write_example(case: Path, relative: str, text: str) -> Path:
    target = case / "examples" / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def append_entries(case: Path, text: str) -> Path:
    target = case / EXEMPTIONS
    with target.open("a", encoding="utf-8") as handle:
        handle.write(text)
    return target


def test_clean_set_passes(case: Path):
    # Six scenarios have examples; the three API-facing ones left are exempt; PLT needs nothing.
    assert run(case) == []


def test_an_unknown_scenario_id_fails(case: Path):
    # A citation of an id the spec does not hold is a finding, and it exempts nothing
    # it meant to cover.
    target = write_example(
        case,
        "control-plane/chat/threads_startRun.ok.yaml",
        "summary: A run started from chat\nx-kroker-scenario: AS-CHT-09\nvalue: {run_id: run_1}\n",
    )
    assert run(case) == [
        Finding(target, 'x-kroker-scenario "AS-CHT-09" is not a scenario id in the spec files'),
        Finding(None, f"AS-CHT-01: {UNCOVERED}"),
    ]


def test_an_api_facing_scenario_with_neither_example_nor_exemption_fails(case: Path):
    # Removing the only example of AS-PAR-01 leaves it neither exemplified nor exempt.
    (case / PARITY_EXAMPLE).unlink()
    assert run(case) == [Finding(None, f"AS-PAR-01: {UNCOVERED}")]


def test_an_exemption_without_reason_fails(case: Path):
    # The entry still exempts AS-PAR-02, so the only problem reported is the missing reason.
    path = case / EXEMPTIONS
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["exemptions"][-1] = {"id": "AS-PAR-02"}
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    assert run(case) == [
        Finding(path, "entry 4 (AS-PAR-02): reason must be a non-empty string"),
    ]


def test_an_exemption_covers_the_gap(case: Path):
    # A reasoned exemption for an otherwise uncovered API-facing scenario clears its finding.
    (case / PARITY_EXAMPLE).unlink()
    append_entries(case, "  - id: AS-PAR-01\n    reason: Covered by the end-to-end suite.\n")
    assert run(case) == []


def test_a_non_api_scenario_needs_neither_an_example_nor_an_exemption(case: Path):
    # Dropping the PLT wildcard leaves the two PLT scenarios uncovered, which is correct.
    path = case / EXEMPTIONS
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["exemptions"] = [e for e in data["exemptions"] if e["id"] != "AS-PLT-*"]
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    assert run(case) == []


def test_read_spec_ids():
    # Ids come from spec*.md directly in the directory only; the README, traceability.md
    # and spec/notes/ cite ids that must not be read.
    assert read_spec_ids(FIXTURES / "spec") == (IDS, [])


def test_read_spec_ids_of_an_empty_directory(tmp_path: Path):
    # A directory with no spec files is a single finding, naming it.
    empty = tmp_path / "empty"
    empty.mkdir()
    assert read_spec_ids(empty) == ([], [Finding(None, f"no spec files (spec*.md) under {empty}")])


def test_load_exemptions():
    # The fixture file has four entries in file order, each with a non-blank reason.
    exemptions, findings = load_exemptions(FIXTURES / EXEMPTIONS)
    assert findings == []
    assert all(isinstance(e, Exemption) for e in exemptions)
    assert [(e.id, e.area) for e in exemptions] == [
        ("AS-PLT-*", "PLT"),
        ("AS-HYB-05", "HYB"),
        ("AS-HYB-06", "HYB"),
        ("AS-PAR-02", "PAR"),
    ]
    assert all(e.reason.strip() for e in exemptions)


def test_load_exemptions_of_a_missing_file(tmp_path: Path):
    # A missing exemptions file is one finding on that path and returns no entries.
    missing = tmp_path / "nope.yaml"
    assert load_exemptions(missing) == ([], [Finding(missing, "exemptions file not found")])


def test_area_lists_are_the_task_s():
    # The task names 23 API-facing areas and one non-API area; no area is on both lists.
    assert API_AREAS == {
        "EXIT1",
        "EXIT2",
        "EXIT3",
        "EXIT4",
        "ID",
        "DEC",
        "SH",
        "HOME",
        "CHT",
        "WRK",
        "RUN",
        "RD",
        "RT",
        "CLI",
        "PAR",
        "FAC",
        "AUT",
        "CON",
        "GW",
        "BRN",
        "SWM",
        "LAB",
        "HYB",
    }
    assert NON_API_AREAS == {"PLT"}
    assert API_AREAS.isdisjoint(NON_API_AREAS)


def test_main_passes_then_fails_on_an_uncovered_scenario(case: Path, monkeypatch, capsys):
    # main reads the module attributes at call time, so the fixture paths are patched in.
    monkeypatch.setattr(sc, "SPEC_DIR", case / "spec")
    monkeypatch.setattr(sc, "EXAMPLES_ROOT", case / "examples")
    monkeypatch.setattr(sc, "EXEMPTIONS_FILE", case / EXEMPTIONS)

    assert sc.main() == 0
    assert capsys.readouterr().out == (
        "scenarios ok: 11 scenarios (9 API-facing: 3 exempt, 6 with examples)\n"
    )

    (case / PARITY_EXAMPLE).unlink()
    assert sc.main() == 1
    assert capsys.readouterr().out == f"AS-PAR-01: {UNCOVERED}\n"


def test_the_real_repository_is_clean_except_for_coverage_gaps():
    # Against the real spec and exemptions. Expected to report coverage gaps until the
    # examples are written; no finding may concern a file or a malformed entry.
    spec_files = sorted(sc.SPEC_DIR.glob("spec*.md"))
    cited = {
        m for path in spec_files for m in SCENARIO_ID.findall(path.read_text(encoding="utf-8"))
    }
    assert cited, "no scenario ids in the real spec: this check must not pass vacuously"
    assert all(i.split("-")[1] in API_AREAS | NON_API_AREAS for i in cited)
    assert read_spec_ids(sc.SPEC_DIR) == (sorted(cited), [])

    exemptions, load_findings = load_exemptions(sc.EXEMPTIONS_FILE)
    assert load_findings == []
    assert [e.id for e in exemptions] == [
        "AS-PLT-*",
        "AS-HYB-05",
        "AS-HYB-06",
        "AS-PAR-02",
        "AS-CLI-02",
        "AS-EXIT1-08",
        "AS-EXIT4-03",
        "AS-EXIT4-06",
        "AS-FAC-07",
        "AS-FAC-08",
        "AS-GW-02",
        "AS-GW-06",
        "AS-GW-07",
        "AS-GW-08",
        "AS-HOME-02",
        "AS-HYB-01",
        "AS-HYB-02",
        "AS-HYB-03",
        "AS-ID-06",
        "AS-ID-16",
        "AS-ID-19",
        "AS-PAR-01",
        "AS-SH-01",
        "AS-SH-02",
        "AS-SH-03",
        "AS-SWM-03",
        "AS-SWM-05",
        "AS-SWM-06",
        "AS-SWM-08",
    ]

    findings = check_scenarios(sc.SPEC_DIR, sc.EXAMPLES_ROOT, sc.EXEMPTIONS_FILE)
    assert all(f.path is None for f in findings), [str(f) for f in findings if f.path]
    assert all(f.message.endswith(UNCOVERED) for f in findings), [str(f) for f in findings]


# --- qa-chaos (T016): where the scenario check could go wrong -------------------------

UNKNOWN = 'x-kroker-scenario "{}" is not a scenario id in the spec files'
STALE = "no longer needed: every scenario it covers has an example"
WILDCARD_API = "a wildcard exemption may cover only a non-API area; CHT is API-facing"
NOT_A_MAPPING = 'expected a mapping with one key "exemptions" (a list)'
START_RUN = "control-plane/chat/threads_startRun.ok.yaml"
OTHER_RUN = "control-plane/chat/threads_otherRun.ok.yaml"
THREE_EXEMPT = ["AS-HYB-05", "AS-HYB-06", "AS-PAR-02"]


def _cite(value: str) -> str:
    return f"summary: x\nx-kroker-scenario: {value}\nvalue: {{}}\n"


def _scenario_line(value: str) -> str:
    return f"summary: A run started from chat\nx-kroker-scenario: {value}\nvalue: {{}}\n"


@pytest.mark.parametrize(
    ("value", "kind"),
    [
        ("[AS-CHT-01, AS-CHT-02]", "a list"),
        ("{id: AS-CHT-01}", "a mapping"),
        ("", "null"),
        ("true", "a boolean"),
        ("1", "a number"),
        ("1.5", "a number"),
    ],
)
def test_a_scenario_key_that_is_not_a_string_is_reported_by_kind(case: Path, value: str, kind: str):
    target = write_example(case, START_RUN, _scenario_line(value))
    findings = run(case)
    assert with_a_path(findings) == [
        Finding(target, f"x-kroker-scenario must be one scenario id (a string), not {kind}")
    ]
    assert uncovered(findings) == ["AS-CHT-01"]


@pytest.mark.parametrize(
    ("line", "echoed"),
    [
        ("first answer wins", "first answer wins"),
        ("as-cht-01", "as-cht-01"),
        ("FR-CHT-001", "FR-CHT-001"),
        ("AS-XYZ-01", "AS-XYZ-01"),
        ("AS-CHT-9", "AS-CHT-9"),
        ("AS-CHT-011", "AS-CHT-011"),
        ('"AS-CHT-01 "', "AS-CHT-01 "),
        ("AS-CHT-01 (copy)", "AS-CHT-01 (copy)"),
        ("AS-CHT-*", "AS-CHT-*"),
        ("AS-GONE-01", "AS-GONE-01"),
        ("AS-DRAFT-01", "AS-DRAFT-01"),
        ("''", ""),
    ],
)
def test_a_string_that_is_not_a_spec_id_is_reported_with_its_text(
    case: Path, line: str, echoed: str
):
    target = write_example(case, START_RUN, _scenario_line(line))
    findings = run(case)
    assert with_a_path(findings) == [Finding(target, UNKNOWN.format(echoed))]
    assert uncovered(findings) == ["AS-CHT-01"]


@pytest.mark.parametrize("cited", ["AS-NOWHERE-01", "AS-CHT-01"])
def test_the_scenario_key_is_read_at_the_top_level_only(case: Path, cited: str):
    (case / "examples" / START_RUN).unlink()
    write_example(case, OTHER_RUN, f"summary: x\nvalue:\n  x-kroker-scenario: {cited}\n")
    assert run(case) == [Finding(None, f"AS-CHT-01: {UNCOVERED}")]


@pytest.mark.parametrize(
    "content", ["- a\n- b\n", "just a string\n", "", "value: {x-kroker-scenario: 1}\n"]
)
def test_a_file_without_a_top_level_key_is_not_this_checks_business(case: Path, content: str):
    write_example(case, OTHER_RUN, content)
    assert run(case) == []


def test_an_unreadable_example_is_one_finding_and_leaves_its_scenario_uncovered(case: Path):
    target = write_example(
        case, START_RUN, "summary: [unclosed\nx-kroker-scenario: AS-CHT-01\nvalue: {}\n"
    )
    findings = run(case)
    assert [f.path for f in findings if f.path is not None] == [target]
    assert with_a_path(findings)[0].message.startswith("cannot be read as YAML")
    assert uncovered(findings) == ["AS-CHT-01"]


def test_every_yaml_file_under_a_plane_is_read_whatever_its_layout(case: Path):
    stray = write_example(case, "control-plane/stray.yaml", "x-kroker-scenario: AS-NOWHERE-01\n")
    assert run(case) == [Finding(stray, UNKNOWN.format("AS-NOWHERE-01"))]
    stray.write_text("x-kroker-scenario: AS-HYB-06\n", encoding="utf-8")
    assert with_a_path(run(case)) == [Finding(case / EXEMPTIONS, f"AS-HYB-06: {STALE}")]


def test_only_plane_directories_and_yaml_files_are_read(case: Path):
    text = "x-kroker-scenario: AS-NOWHERE-01\n"
    for relative in (
        "other-plane/x/ops_get.ok.yaml",
        "control-plane/README.md",
        "control-plane/x.json",
    ):
        write_example(case, relative, text)
    assert run(case) == []
    target = write_example(case, "control-plane/x.yml", text)
    assert run(case) == [Finding(target, UNKNOWN.format("AS-NOWHERE-01"))]


def test_findings_come_in_the_documented_order_and_are_deterministic(case: Path, monkeypatch):
    monkeypatch.setattr(sc, "PLANES", ("ingest", "data-plane", "control-plane"))
    paths = {}
    for plane, name, letter in (
        ("control-plane", "z/ops_z", "Z"),
        ("control-plane", "a/ops_a", "A"),
        ("ingest", "x/ops_i", "I"),
        ("data-plane", "x/ops_d", "D"),
    ):
        paths[letter] = write_example(
            case, f"{plane}/{name}.ok.yaml", f"x-kroker-scenario: AS-NOWHERE-{letter}\n"
        )
    exemptions = append_entries(
        case, "  - id: AS-CHT-*\n    reason: blanket\n  - id: AS-CHT-09\n    reason: gone\n"
    )
    (case / PARITY_EXAMPLE).unlink()
    (case / "spec" / "spec-new.md").write_text(
        "# new\n1. **AS-NEW-01** — **Given** x.\n", encoding="utf-8"
    )
    expected = [
        *(Finding(paths[k], UNKNOWN.format(f"AS-NOWHERE-{k}")) for k in "IDAZ"),
        Finding(exemptions, f"AS-CHT-*: {WILDCARD_API}"),
        Finding(exemptions, "AS-CHT-09: not a scenario id in the spec files"),
        Finding(
            None,
            "area NEW is neither API-facing nor non-API (AS-NEW-01): "
            "add it to API_AREAS or NON_API_AREAS",
        ),
        Finding(None, f"AS-PAR-01: {UNCOVERED}"),
    ]
    assert run(case) == expected
    assert run(case) == run(case)


def test_one_scenario_may_have_several_examples_on_any_plane(case: Path):
    write_example(case, "data-plane/runs/runs_getRun.started.yaml", _cite("AS-CHT-01"))
    write_example(case, "ingest/hints/hints_ingestHint.restart.yaml", _cite("AS-PLT-02"))
    assert run(case) == []


@pytest.mark.parametrize(
    "content",
    [
        "- AS-HYB-05\n",
        "version: 1\n",
        "exemptions: {AS-HYB-05: because}\n",
        "exemptions: none\n",
        "",
        "exemptions: []\nnotes: free\n",
    ],
)
def test_a_malformed_exemptions_file_is_one_finding_and_exempts_nothing(case: Path, content: str):
    (case / EXEMPTIONS).write_text(content, encoding="utf-8")
    findings = run(case)
    assert with_a_path(findings) == [Finding(case / EXEMPTIONS, NOT_A_MAPPING)]
    assert uncovered(findings) == THREE_EXEMPT


@pytest.mark.parametrize(
    "entry",
    [
        "  - AS-HYB-05\n",
        "  - reason: because\n",
        "  - {id: AS-HYB-05, reason: because, note: extra}\n",
        "  - {why: because}\n",
    ],
)
def test_an_entry_that_is_not_a_mapping_of_id_and_reason_is_reported(case: Path, entry: str):
    target = append_entries(case, entry)
    assert with_a_path(run(case)) == [
        Finding(target, "entry 5: expected a mapping with the keys id and reason")
    ]


@pytest.mark.parametrize(
    ("value", "printed"),
    [
        ("5", "5"),
        ("[AS-HYB-05]", "['AS-HYB-05']"),
        ("true", "True"),
        ("AS-PAR", "'AS-PAR'"),
        ("AS-*-01", "'AS-*-01'"),
        ("'*'", "'*'"),
        ("as-par-02", "'as-par-02'"),
        ("AS-PAR-2", "'AS-PAR-2'"),
        ("AS-PAR-022", "'AS-PAR-022'"),
        ("'AS-PAR-02 '", "'AS-PAR-02 '"),
        ("AS-PAR-02*", "'AS-PAR-02*'"),
        ("AS-PAR_02", "'AS-PAR_02'"),
    ],
)
def test_an_entry_id_that_is_neither_a_scenario_nor_an_area_is_reported(
    case: Path, value: str, printed: str
):
    target = append_entries(case, f"  - {{id: {value}, reason: because}}\n")
    assert run(case) == [
        Finding(
            target,
            f"entry 5: {printed} is not a scenario id (AS-<area>-<nn>) "
            "or an area wildcard (AS-<area>-*)",
        )
    ]


@pytest.mark.parametrize(
    "entry",
    ["  - id: AS-PAR-01\n"]
    + [
        f"  - {{id: AS-PAR-01, reason: {r}}}\n" for r in ("null", "'   '", "[because]", "5", "true")
    ],
)
def test_an_entry_without_a_usable_reason_still_exempts_and_is_reported_once(
    case: Path, entry: str
):
    (case / PARITY_EXAMPLE).unlink()
    target = append_entries(case, entry)
    assert run(case) == [Finding(target, "entry 5 (AS-PAR-01): reason must be a non-empty string")]


def test_a_repeated_entry_is_reported_and_the_first_one_stands(case: Path):
    target = append_entries(case, "  - id: AS-HYB-05\n    reason: again\n")
    assert run(case) == [Finding(target, "entry 5 (AS-HYB-05): exempted more than once")]


@pytest.mark.parametrize(
    ("entry_id", "message"),
    [
        ("AS-CHT-09", "AS-CHT-09: not a scenario id in the spec files"),
        ("AS-XYZ-*", "AS-XYZ-*: no scenario in the spec files has area XYZ"),
    ],
)
def test_an_entry_naming_what_the_spec_does_not_hold_exempts_nothing(
    case: Path, entry_id: str, message: str
):
    (case / PARITY_EXAMPLE).unlink()
    target = append_entries(case, f"  - id: {entry_id}\n    reason: because\n")
    assert run(case) == [Finding(target, message), Finding(None, f"AS-PAR-01: {UNCOVERED}")]


def test_a_wildcard_may_cover_only_a_non_api_area(case: Path):
    (case / "examples" / START_RUN).unlink()
    target = append_entries(case, "  - id: AS-CHT-*\n    reason: blanket\n")
    assert run(case) == [
        Finding(target, f"AS-CHT-*: {WILDCARD_API}"),
        Finding(None, f"AS-CHT-01: {UNCOVERED}"),
    ]


def test_a_stale_exemption_is_reported_once_every_scenario_it_covers_has_an_example(case: Path):
    path = case / EXEMPTIONS
    write_example(case, "control-plane/work/work_list.parity.yaml", _cite("AS-PAR-02"))
    assert run(case) == [Finding(path, f"AS-PAR-02: {STALE}")]
    write_example(case, "control-plane/runs/runs_getRun.restarted.yaml", _cite("AS-PLT-02"))
    assert run(case) == [Finding(path, f"AS-PAR-02: {STALE}")]  # PLT-01 still needs the wildcard
    write_example(case, "control-plane/runs/runs_getRun.lost-host.yaml", _cite("AS-PLT-01"))
    assert run(case) == [Finding(path, f"AS-PLT-*: {STALE}"), Finding(path, f"AS-PAR-02: {STALE}")]


def test_without_a_usable_exemptions_file_every_exemption_lapses(case: Path):
    path = case / EXEMPTIONS
    gaps = [Finding(None, f"{i}: {UNCOVERED}") for i in THREE_EXEMPT]
    path.write_text("exemptions: []\n", encoding="utf-8")
    assert run(case) == gaps
    path.unlink()
    assert run(case) == [Finding(path, "exemptions file not found"), *gaps]
    path.write_text("exemptions: [unclosed\n", encoding="utf-8")
    findings = run(case)
    assert [f.path for f in findings if f.path is not None] == [path]
    assert with_a_path(findings)[0].message.startswith("cannot be read as YAML")
    assert [f for f in findings if f.path is None] == gaps


def test_without_a_scenario_id_nothing_else_is_reported(case: Path):
    stray = write_example(case, "control-plane/x/ops_x.ok.yaml", _cite("AS-NOWHERE-01"))
    assert run(case) == [Finding(stray, UNKNOWN.format("AS-NOWHERE-01"))]
    shutil.rmtree(case / "spec")
    assert run(case) == [Finding(None, f"no spec files (spec*.md) under {case / 'spec'}")]
    (case / "spec").mkdir()
    (case / "spec" / "spec.md").write_text(
        "# no scenarios here\nAS-CHT-* is a wildcard, not an id\n", encoding="utf-8"
    )
    assert run(case) == [Finding(None, f"no scenario ids in the spec files under {case / 'spec'}")]


def test_an_unreadable_spec_file_is_reported_and_its_ids_are_unknown(case: Path):
    spec_file = case / "spec" / "spec-work.md"
    spec_file.write_bytes(b"\xff\xfe AS-CHT-01\n")
    findings = run(case)
    assert len(findings) == 4, [str(f) for f in findings]
    assert findings[0].path == spec_file
    assert findings[0].message.startswith("cannot be read as text")
    examples = case / "examples" / "control-plane"
    assert findings[1:] == [
        Finding(examples / "chat" / "threads_reportRun.ok.yaml", UNKNOWN.format("AS-CHT-02")),
        Finding(examples / "chat" / "threads_startRun.ok.yaml", UNKNOWN.format("AS-CHT-01")),
        Finding(
            examples / "projects" / "projects_listProjects.ok.yaml", UNKNOWN.format("AS-PAR-01")
        ),
    ]


def test_an_area_on_neither_list_is_one_finding_and_needs_no_example(case: Path):
    (case / "spec" / "spec-new.md").write_text(
        "# new\n1. **AS-NEW-01** — **Given** x.\n2. **AS-NEW-02** — **Given** y.\n",
        encoding="utf-8",
    )
    write_example(case, "control-plane/new/new_get.ok.yaml", _cite("AS-NEW-01"))
    assert run(case) == [
        Finding(
            None,
            "area NEW is neither API-facing nor non-API (AS-NEW-01, AS-NEW-02): "
            "add it to API_AREAS or NON_API_AREAS",
        )
    ]


@pytest.mark.parametrize(
    ("line", "ids"),
    [
        ("**AS-CHT-01** — **Given** x", ["AS-CHT-01"]),
        ("(AS-CHT-01)", ["AS-CHT-01"]),
        ("| AS-CHT-01 |", ["AS-CHT-01"]),
        ("see AS-CHT-01.", ["AS-CHT-01"]),
        ("AS-EXIT1-01…02", ["AS-EXIT1-01"]),
        ("AS-CHT-02 and AS-CHT-01", ["AS-CHT-01", "AS-CHT-02"]),
        ("AS-CHT-01 AS-CHT-01", ["AS-CHT-01"]),
        ("AS-CHT-*", []),
        ("XAS-CHT-01", []),
        ("AS-CHT-011", []),
        ("AS-CHT-9", []),
        ("as-cht-01", []),
        ("AS-cht-01", []),
    ],
)
def test_how_ids_are_read_from_a_spec_line(tmp_path: Path, line: str, ids: list[str]):
    (tmp_path / "spec.md").write_text(f"# fixture\n\n{line}\n", encoding="utf-8")
    expected_findings = (
        [] if ids else [Finding(None, f"no scenario ids in the spec files under {tmp_path}")]
    )
    assert read_spec_ids(tmp_path) == (ids, expected_findings)


def test_only_spec_md_files_directly_in_the_directory_are_read(tmp_path: Path):
    nested = tmp_path / "spec-draft.md"
    nested.mkdir()
    (nested / "spec.md").write_text("**AS-NESTED-01**\n", encoding="utf-8")
    (tmp_path / "spec.md.bak").write_text("**AS-BAK-01**\n", encoding="utf-8")
    (tmp_path / "traceability.md").write_text("**AS-TRACE-01**\n", encoding="utf-8")
    (tmp_path / "spec.md").write_text("**AS-CHT-01**\n", encoding="utf-8")
    assert read_spec_ids(tmp_path) == (["AS-CHT-01"], [])


def test_load_exemptions_returns_a_reasonless_entry_and_drops_malformed_ones(tmp_path: Path):
    path = tmp_path / "ex.yaml"
    path.write_text(
        "exemptions:\n  - id: AS-HYB-05\n  - {id: AS-PAR-02, reason: ok}\n  - AS-X\n"
        "  - {id: AS-PAR-02, reason: again}\n  - {id: bad, reason: x}\n",
        encoding="utf-8",
    )
    exemptions, findings = load_exemptions(path)
    assert [(e.id, e.area, e.reason) for e in exemptions] == [
        ("AS-HYB-05", "HYB", ""),
        ("AS-PAR-02", "PAR", "ok"),
    ]
    assert [f.path for f in findings] == [path] * 4
    assert [f.message.split(":")[0] for f in findings] == [
        "entry 1 (AS-HYB-05)",
        "entry 3",
        "entry 4 (AS-PAR-02)",
        "entry 5",
    ]


def test_load_exemptions_of_unreadable_yaml_reads_nothing_else(tmp_path: Path):
    path = tmp_path / "ex.yaml"
    path.write_text("exemptions: [unclosed\n", encoding="utf-8")
    exemptions, findings = load_exemptions(path)
    assert exemptions == []
    assert [f.path for f in findings] == [path]
    assert findings[0].message.startswith("cannot be read as YAML")


def test_the_finding_class_is_the_example_checkers_and_the_constants_are_fixed():
    import scripts.contracts.validate_examples as ve

    assert sc.Finding is ve.Finding
    assert isinstance(API_AREAS, frozenset) and isinstance(NON_API_AREAS, frozenset)
    assert tuple(sc.PLANES) == ("control-plane", "data-plane", "ingest")
    assert sc.EXEMPTIONS_FILE.name == "scenario-exemptions.yaml"
    assert sc.EXAMPLES_ROOT.name == "examples"
    with pytest.raises(AttributeError):
        Exemption("AS-PAR-02", "PAR", "x").reason = "changed"  # frozen


def test_main_prints_a_path_prefixed_finding_for_a_bad_exemption(case: Path, monkeypatch, capsys):
    monkeypatch.setattr(sc, "SPEC_DIR", case / "spec")
    monkeypatch.setattr(sc, "EXAMPLES_ROOT", case / "examples")
    monkeypatch.setattr(sc, "EXEMPTIONS_FILE", case / EXEMPTIONS)
    target = append_entries(case, "  - id: AS-HYB-05\n    reason: again\n")
    assert sc.main() == 1
    assert capsys.readouterr().out == f"{target}: entry 5 (AS-HYB-05): exempted more than once\n"
