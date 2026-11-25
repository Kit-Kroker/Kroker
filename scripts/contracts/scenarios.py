"""Check that the contract's examples cover the spec's acceptance scenarios (R-09, CR-07).

An acceptance scenario is an id of the form ``AS-<area>-<nn>`` cited in the
spec files, ``.specify/specs/027-p7-console/spec*.md``. An example file may
name the scenario it serves with ``x-kroker-scenario``
(``api/examples/README.md``). Three things are checked:

- every ``x-kroker-scenario`` is a scenario id the spec files hold;
- every API-facing scenario has at least one example, or an entry with a
  reason in ``api/examples/scenario-exemptions.yaml``;
- every entry of that file is one the check can stand behind: a scenario
  (or area) the spec holds, a reason, and a gap that still exists.

Which areas are API-facing is decided here, positively (:data:`API_AREAS`);
:data:`NON_API_AREAS` names the rest. An area on neither list is a finding:
a new area is classified, never silently exempted.

Never raises on bad content: every problem is a :class:`Finding`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.contracts.bundle import PLANES, REPO_ROOT
from scripts.contracts.validate_examples import (
    EXAMPLES_ROOT,
    ExampleError,
    Finding,
    example_files,
    read_yaml,
)

SPEC_DIR = REPO_ROOT / ".specify" / "specs" / "027-p7-console"
EXEMPTIONS_FILE = EXAMPLES_ROOT / "scenario-exemptions.yaml"
SPEC_GLOB = "spec*.md"
SCENARIO_KEY = "x-kroker-scenario"
API_AREAS = frozenset(
    {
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
)
NON_API_AREAS = frozenset({"PLT"})
# An id as the spec cites it. The look-arounds keep an id embedded in a longer
# token (``XAS-CHT-01``, ``AS-CHT-011``) from being read as that id. A range
# (``AS-EXIT1-01…02``) yields its first id only and an area wildcard
# (``AS-CHT-*``) nothing; every scenario is also cited on its own.
SCENARIO_ID = re.compile(
    r"(?<![A-Za-z0-9])AS-(?P<area>[A-Z0-9]+)-(?P<number>[0-9]{2})(?![A-Za-z0-9])"
)
# What an exemptions entry may name: one scenario, or every scenario of an area.
ENTRY_ID = re.compile(r"AS-(?P<area>[A-Z0-9]+)-(?:(?P<number>[0-9]{2})|\*)\Z")


@dataclass(frozen=True)
class Exemption:
    """One entry of the exemptions file: a scenario id or an area wildcard
    (``AS-PLT-*``), the area it names, and the reason. ``reason`` is empty
    for an entry that lacks one — which is a finding on the entry."""

    id: str
    area: str
    reason: str


def _area(scenario_id: str) -> str:
    """The area of a scenario id: ``EXIT1`` for ``AS-EXIT1-01``."""
    return scenario_id.split("-")[1]


def _kind(value: Any) -> str:
    """``value`` as a YAML author would name its type."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "a boolean"
    if isinstance(value, (int, float)):
        return "a number"
    if isinstance(value, list):
        return "a list"
    if isinstance(value, Mapping):
        return "a mapping"
    return type(value).__name__


def read_spec_ids(spec_dir: Path) -> tuple[list[str], list[Finding]]:
    """Every scenario id cited in the ``spec*.md`` files under ``spec_dir``.

    Returns the ids, sorted and unique, plus a finding for each file that
    cannot be read. A directory without such a file, or whose files hold no
    id, yields one finding and no ids: with no scenario known, nothing can
    be checked, and an empty set would pass without checking anything.
    """
    spec_dir = Path(spec_dir)
    files = sorted(path for path in spec_dir.glob(SPEC_GLOB) if path.is_file())
    if not files:
        return [], [Finding(None, f"no spec files ({SPEC_GLOB}) under {spec_dir}")]
    findings: list[Finding] = []
    ids: set[str] = set()
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError) as error:
            findings.append(Finding(path, f"cannot be read as text: {error}"))
            continue
        ids.update(match.group(0) for match in SCENARIO_ID.finditer(text))
    if not ids:
        findings.append(Finding(None, f"no scenario ids in the spec files under {spec_dir}"))
    return sorted(ids), findings


def load_exemptions(path: Path) -> tuple[list[Exemption], list[Finding]]:
    """Read the exemptions file: its entries in file order, plus a finding
    for everything wrong with it.

    An entry is an exemption whenever its ``id`` is well formed — a missing
    reason is reported on the entry and never again as a scenario without an
    exemption. An entry that is not a mapping of ``id`` and ``reason`` (other
    keys are refused, so a mistyped key cannot drop a reason), whose ``id``
    is not well formed, or that repeats an earlier id, is a finding only. A
    file that does not exist is a finding: without it every exemption would
    silently lapse.
    """
    path = Path(path)
    if not path.is_file():
        return [], [Finding(path, "exemptions file not found")]
    try:
        loaded = read_yaml(path)
    except ExampleError as error:
        return [], [Finding(path, str(error))]
    if not (
        isinstance(loaded, Mapping)
        and set(loaded) == {"exemptions"}
        and isinstance(loaded["exemptions"], list)
    ):
        return [], [Finding(path, 'expected a mapping with one key "exemptions" (a list)')]
    exemptions: list[Exemption] = []
    findings: list[Finding] = []
    for number, entry in enumerate(loaded["exemptions"], start=1):
        # `reason` may be absent — that is a missing reason, reported below,
        # not a reason to drop the entry (its scenario would then also be
        # reported uncovered: two findings for one cause).
        if not (isinstance(entry, Mapping) and "id" in entry and set(entry) <= {"id", "reason"}):
            findings.append(
                Finding(path, f"entry {number}: expected a mapping with the keys id and reason")
            )
            continue
        entry_id, reason = entry["id"], entry.get("reason")
        named = ENTRY_ID.fullmatch(entry_id) if isinstance(entry_id, str) else None
        if named is None:
            findings.append(
                Finding(
                    path,
                    f"entry {number}: {entry_id!r} is not a scenario id (AS-<area>-<nn>) "
                    "or an area wildcard (AS-<area>-*)",
                )
            )
            continue
        if any(exemption.id == entry_id for exemption in exemptions):
            findings.append(Finding(path, f"entry {number} ({entry_id}): exempted more than once"))
            continue
        if not (isinstance(reason, str) and reason.strip()):
            findings.append(
                Finding(path, f"entry {number} ({entry_id}): reason must be a non-empty string")
            )
        exemptions.append(
            Exemption(entry_id, named["area"], reason if isinstance(reason, str) else "")
        )
    return exemptions, findings


def _check_scenario_key(path: Path, known: set[str], cited: set[str]) -> list[Finding]:
    """Check the ``x-kroker-scenario`` of one example file; record a valid one."""
    try:
        loaded = read_yaml(path)
    except ExampleError as error:
        return [Finding(path, str(error))]
    if not isinstance(loaded, Mapping) or SCENARIO_KEY not in loaded:
        return []
    value = loaded[SCENARIO_KEY]
    if not isinstance(value, str):
        return [
            Finding(path, f"{SCENARIO_KEY} must be one scenario id (a string), not {_kind(value)}")
        ]
    if value not in known:
        return [Finding(path, f'{SCENARIO_KEY} "{value}" is not a scenario id in the spec files')]
    cited.add(value)
    return []


def _exemption_problem(
    exemption: Exemption, ids: list[str], cited: set[str], exempted: set[str]
) -> str | None:
    """Why an entry does not stand up, or None; a sound one is recorded in
    ``exempted``."""
    if exemption.id.endswith("-*"):
        if exemption.area not in {_area(scenario_id) for scenario_id in ids}:
            return f"{exemption.id}: no scenario in the spec files has area {exemption.area}"
        if exemption.area in API_AREAS:
            return (
                f"{exemption.id}: a wildcard exemption may cover only a non-API area; "
                f"{exemption.area} is API-facing"
            )
        matches = [scenario_id for scenario_id in ids if _area(scenario_id) == exemption.area]
    else:
        if exemption.id not in ids:
            return f"{exemption.id}: not a scenario id in the spec files"
        matches = [exemption.id]
    if all(scenario_id in cited for scenario_id in matches):
        return f"{exemption.id}: no longer needed: every scenario it covers has an example"
    exempted.update(matches)
    return None


def _area_findings(ids: list[str]) -> list[Finding]:
    """One finding for each area on neither list, naming its scenarios."""
    findings: list[Finding] = []
    for area in sorted({_area(scenario_id) for scenario_id in ids} - API_AREAS - NON_API_AREAS):
        scenarios = ", ".join(scenario_id for scenario_id in ids if _area(scenario_id) == area)
        findings.append(
            Finding(
                None,
                f"area {area} is neither API-facing nor non-API ({scenarios}): "
                "add it to API_AREAS or NON_API_AREAS",
            )
        )
    return findings


def _check(
    spec_dir: Path, examples_root: Path, exemptions_file: Path
) -> tuple[list[Finding], list[str], set[str], set[str]]:
    """The findings, the scenario ids, and which of them are cited and exempted."""
    findings: list[Finding] = []
    ids, spec_findings = read_spec_ids(spec_dir)
    findings.extend(spec_findings)
    if not ids:
        return findings, ids, set(), set()
    known = set(ids)
    cited: set[str] = set()
    for plane in PLANES:
        for path in example_files(Path(examples_root) / plane):
            findings.extend(_check_scenario_key(path, known, cited))
    exemptions, exemption_findings = load_exemptions(exemptions_file)
    findings.extend(exemption_findings)
    exempted: set[str] = set()
    for exemption in exemptions:
        problem = _exemption_problem(exemption, ids, cited, exempted)
        if problem is not None:
            findings.append(Finding(Path(exemptions_file), problem))
    findings.extend(_area_findings(ids))
    for scenario_id in ids:
        if (
            _area(scenario_id) in API_AREAS
            and scenario_id not in cited
            and scenario_id not in exempted
        ):
            findings.append(
                Finding(
                    None, f"{scenario_id}: API-facing scenario with no example and no exemption"
                )
            )
    return findings, ids, cited, exempted


def check_scenarios(
    spec_dir: Path = SPEC_DIR,
    examples_root: Path = EXAMPLES_ROOT,
    exemptions_file: Path = EXEMPTIONS_FILE,
) -> list[Finding]:
    """Check example files, the exemptions file and the spec against each
    other; [] when every API-facing scenario has an example or an exemption.

    Never raises on bad content. Findings come in a fixed order: example
    files (by plane, then by path), the exemptions file (by entry), areas on
    neither list, then API-facing scenarios without an example or an
    exemption (sorted). With no scenario id readable, only the spec findings
    are returned: they are the one cause of everything else.
    """
    return _check(spec_dir, examples_root, exemptions_file)[0]


def main() -> int:
    """Check the repository; 0 when every API-facing scenario is covered."""
    findings, ids, cited, exempted = _check(SPEC_DIR, EXAMPLES_ROOT, EXEMPTIONS_FILE)
    for finding in findings:
        print(finding)
    if findings:
        return 1
    api = [scenario_id for scenario_id in ids if _area(scenario_id) in API_AREAS]
    with_example = [
        scenario_id for scenario_id in api if scenario_id in cited and scenario_id not in exempted
    ]
    print(
        f"scenarios ok: {len(ids)} scenarios ({len(api)} API-facing: "
        f"{len(api) - len(with_example)} exempt, {len(with_example)} with examples)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
