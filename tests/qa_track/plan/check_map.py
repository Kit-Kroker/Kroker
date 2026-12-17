"""Q102: the scenario-map checker — a map row per acceptance scenario, requirement and milestone.

Checks (tasks-qa.md Q102) a scenario-map YAML against the frozen spec set:

1. the scenario ids defined in `spec*.md` (lines `N. **AS-…**`) equal the map's scenario keys,
   each once — in the spec and in the map: a duplicated key is a failure, never silently kept;
2. every row carries `test` (a pytest node id, a `qa/e2e/specs/<file>.pw.ts › <title>` form, or a
   `python -m tests.…` command), `level`, `owner`, `task`, `target` and `unblocked_by` — nothing
   else — with `unblocked_by` T-ids existing in `tasks-be.md` when that file is present in the
   spec set (skipped, not failed, while it is absent);
3. every `traceability.md` row naming `QA-n` has a requirement row;
4. every milestone M0–M10 of decision.md §19 has a milestone row, and the map has no others;
5. with `--strict`, every cited test exists in the checkout.

`check()` returns failure lines, each starting `rule N:` and naming the row it concerns — one line
per defect, sorted. The CLI exits 0 when green and 1 when red.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SPEC_DIR = ROOT / ".specify" / "specs" / "027-p7-console"
DEFAULT_DECISION_PATH = ROOT / ".specify" / "assessments" / "production-console" / "decision.md"

SCENARIO_LINE = re.compile(r"^\s*\d+\.\s+\*\*(?P<id>AS-[A-Za-z0-9]+-\d+)\*\*")
TRACEABILITY_ROW = re.compile(r"^\|(?P<requirement>[^|]+)\|(?P<covered>[^|]+)\|")
QA_STAGE = re.compile(r"QA-\d")
MILESTONE_ROW = re.compile(r"\|\s*\*\*(?P<id>M\d+)\*\*")
TASK_BE_ID = re.compile(r"\bT\d+\b")
Q_ID = re.compile(r"Q\d{3}")
MILESTONE_ID = re.compile(r"M\d+")
SECTION_LINE = re.compile(r"^(?P<section>[A-Za-z][\w-]*):\s*$")
NESTED_KEY_LINE = re.compile(r"^  (?P<key>[^\s#][^:]*):")

# The rule each top-level map section is checked by; duplicate keys are reported there.
SECTION_RULES = {"scenarios": 1, "requirements": 3, "milestones": 4}

LEVELS = frozenset({"contract", "e2e", "cli", "adversarial", "operations", "exit"})
OWNERS = frozenset({"qa-plan", "qa-contract", "qa-e2e", "qa-adversarial", "qa-ops"})
TARGETS = frozenset({"stub", "msw", "stack", "ci"})
ROW_FIELDS = ("test", "level", "owner", "task", "target", "unblocked_by")


def _load_map(map_path: Path) -> dict[str, Any]:
    with map_path.open("r", encoding="utf-8") as stream:
        data = yaml.safe_load(stream)
    if not isinstance(data, dict):
        raise ValueError("the map is not a mapping")
    return data


def _duplicate_keys(map_path: Path) -> list[tuple[str, str]]:
    """The (section, key) pairs keyed twice in the map file, section by section.

    A plain YAML load keeps the last duplicate silently, so the raw text is read instead."""
    found: list[tuple[str, str]] = []
    section = ""
    seen: dict[str, list[str]] = {}
    for line in map_path.read_text(encoding="utf-8").splitlines():
        top = SECTION_LINE.match(line)
        if top:
            section = top.group("section")
            seen.setdefault(section, [])
            continue
        nested = NESTED_KEY_LINE.match(line)
        if nested and section:
            key = nested.group("key").strip().strip("\"'")
            if key in seen[section]:
                found.append((section, key))
            else:
                seen[section].append(key)
    return found


def _spec_scenario_ids(spec_dir: Path) -> dict[str, int]:
    """Every scenario id of `spec*.md` with its definition count ('each once')."""
    counts: dict[str, int] = {}
    for path in sorted(spec_dir.glob("spec*.md")):
        for line in path.read_text(encoding="utf-8").splitlines():
            match = SCENARIO_LINE.match(line)
            if match:
                counts[match.group("id")] = counts.get(match.group("id"), 0) + 1
    return counts


def _traceability_requirements(spec_dir: Path) -> set[str]:
    """The requirement ids of the traceability.md table rows that name a QA stage."""
    found: set[str] = set()
    path = spec_dir / "traceability.md"
    for line in path.read_text(encoding="utf-8").splitlines():
        match = TRACEABILITY_ROW.match(line.strip())
        if match and QA_STAGE.search(match.group("covered")):
            found.add(match.group("requirement").strip())
    return found


def _decision_milestones(decision_path: Path) -> set[str]:
    """The milestone ids of decision.md §19's milestone table."""
    found: set[str] = set()
    for line in decision_path.read_text(encoding="utf-8").splitlines():
        match = MILESTONE_ROW.search(line)
        if match:
            found.add(match.group("id"))
    return found


def _tasks_be_ids(spec_dir: Path) -> set[str] | None:
    """The task ids of tasks-be.md, or None while that file is absent from the spec set."""
    path = spec_dir / "tasks-be.md"
    if not path.is_file():
        return None
    return set(TASK_BE_ID.findall(path.read_text(encoding="utf-8")))


def _rule_1(data: dict[str, Any], spec_dir: Path) -> list[str]:
    scenarios = data.get("scenarios")
    if not isinstance(scenarios, dict):
        return [f"rule 1: the map has no scenarios mapping (expected keys of {spec_dir}/spec*.md)"]
    failures: list[str] = []
    spec_ids = _spec_scenario_ids(spec_dir)
    if not spec_ids:
        return [f"rule 1: no `N. **AS-…**` scenario lines found under {spec_dir}"]
    for scenario_id, count in sorted(spec_ids.items()):
        if count > 1:
            failures.append(f"rule 1: {scenario_id} is defined {count} times in spec*.md")
        elif scenario_id not in scenarios:
            failures.append(f"rule 1: {scenario_id} has no scenario row")
    for scenario_id in sorted(scenarios):
        if scenario_id not in spec_ids:
            failures.append(f"rule 1: {scenario_id} is not a scenario line of spec*.md")
    return failures


def _unblocked_by_failures(scenario_id: str, unblocked: str, spec_dir: Path) -> list[str]:
    if unblocked in ("none", "FE merge"):
        return []
    failures: list[str] = []
    task_ids = _tasks_be_ids(spec_dir)
    for part in (part.strip() for part in unblocked.split(",")):
        if not part:
            failures.append(f"rule 2: {scenario_id} has an empty entry in unblocked_by")
        elif not re.fullmatch(r"T\d+", part):
            failures.append(
                f"rule 2: {scenario_id} unblocked_by names {part!r}: not 'none', 'FE merge' "
                "or a T-id"
            )
        elif task_ids is not None and part not in task_ids:
            failures.append(f"rule 2: {scenario_id} unblocked_by names {part}: not in tasks-be.md")
    return failures


def _rule_2(data: dict[str, Any], spec_dir: Path) -> list[str]:
    scenarios = data.get("scenarios")
    if not isinstance(scenarios, dict):
        return []
    failures: list[str] = []
    for scenario_id, row in sorted(scenarios.items()):
        if not isinstance(row, dict):
            failures.append(f"rule 2: {scenario_id} is not a mapping of row fields")
            continue
        for field in sorted(set(row) - set(ROW_FIELDS)):
            failures.append(f"rule 2: {scenario_id} has unknown field {field!r} (a typo?)")
        failures += _row_failures(scenario_id, row, spec_dir)
    return failures


def _row_failures(scenario_id: str, row: dict[str, Any], spec_dir: Path) -> list[str]:
    failures: list[str] = []

    level = row.get("level")
    if level is None:
        failures.append(f"rule 2: {scenario_id} has no level")
    elif level not in LEVELS:
        failures.append(f"rule 2: {scenario_id} has level {level!r}: not a level")

    owner = row.get("owner")
    if owner is None:
        failures.append(f"rule 2: {scenario_id} has no owner")
    elif owner not in OWNERS:
        failures.append(f"rule 2: {scenario_id} has owner {owner!r}: not a QA seat")

    task = row.get("task")
    if task is None:
        failures.append(f"rule 2: {scenario_id} has no task")
    elif not isinstance(task, str) or not Q_ID.fullmatch(task):
        failures.append(f"rule 2: {scenario_id} has task {task!r}: not a Q-id of tasks-qa.md")

    target = row.get("target")
    if target is None:
        failures.append(f"rule 2: {scenario_id} has no target")
    else:
        targets = [target] if isinstance(target, str) else target
        if not isinstance(targets, list) or not targets:
            failures.append(f"rule 2: {scenario_id} has target {target!r}: not a target")
        for one in targets if isinstance(targets, list) else []:
            if one not in TARGETS:
                failures.append(
                    f"rule 2: {scenario_id} has target {one!r}: not stub, msw, stack or ci"
                )

    test = row.get("test")
    if test is None:
        failures.append(f"rule 2: {scenario_id} has no test")
    elif not isinstance(test, str) or not _test_shape(test):
        failures.append(
            f"rule 2: {scenario_id} has test {test!r}: not a pytest node id, a "
            "`qa/e2e/specs/<file>.pw.ts › <title>` form or a `python -m tests.…` command"
        )

    unblocked = row.get("unblocked_by")
    if unblocked is None:
        failures.append(f"rule 2: {scenario_id} has no unblocked_by")
    elif isinstance(unblocked, str):
        failures += _unblocked_by_failures(scenario_id, unblocked, spec_dir)
    else:
        failures.append(f"rule 2: {scenario_id} has a non-text unblocked_by ({unblocked!r})")
    return failures


def _test_shape(test: str) -> bool:
    if test.startswith("python -m "):
        return bool(re.fullmatch(r"python -m [A-Za-z0-9_.]+", test))
    if " › " in test:
        file, _, title = test.partition(" › ")
        return file.startswith("qa/e2e/specs/") and file.endswith(".pw.ts") and bool(title.strip())
    if "::" in test:
        path, _, chain = test.partition("::")
        base = chain.rpartition("::")[2].partition("[")[0]
        return path.endswith(".py") and bool(re.fullmatch(r"[A-Za-z_]\w*", base))
    return False


def _rule_3(data: dict[str, Any], spec_dir: Path) -> list[str]:
    requirements = data.get("requirements")
    if not isinstance(requirements, dict):
        requirements = {}
    return [
        f"rule 3: {requirement_id} names a QA stage in traceability.md but has no requirement row"
        for requirement_id in sorted(_traceability_requirements(spec_dir))
        if requirement_id not in requirements
    ]


def _rule_4(data: dict[str, Any], decision_path: Path) -> list[str]:
    milestones = data.get("milestones")
    if not isinstance(milestones, dict):
        milestones = {}
    decided = _decision_milestones(decision_path)
    if not decided:
        return [f"rule 4: no milestone table (| **M0** | …) found in {decision_path}"]
    failures = [
        f"rule 4: {milestone_id} has an exit check in decision.md §19 but no milestone row"
        for milestone_id in sorted(decided)
        if milestone_id not in milestones
    ]
    for key in sorted(milestones):
        if key in decided:
            continue
        if MILESTONE_ID.fullmatch(key):
            failures.append(f"rule 4: {key} is not a milestone of decision.md §19 (M0–M10)")
        else:
            failures.append(f"rule 4: {key} is not a milestone id (M0–M10)")
    return failures


def _rule_5(data: dict[str, Any], root: Path) -> list[str]:
    scenarios = data.get("scenarios")
    if not isinstance(scenarios, dict):
        return []
    return [
        f"rule 5: {scenario_id} cites a test that does not exist: {row.get('test')!r}"
        for scenario_id, row in sorted(scenarios.items())
        if isinstance(row, dict)
        and isinstance(row.get("test"), str)
        and not _test_exists(row["test"], root)
    ]


def _test_exists(test: str, root: Path) -> bool:
    if test.startswith("python -m "):
        module = test.removeprefix("python -m ")
        return (root / Path(*module.split(".")).with_suffix(".py")).is_file()
    if " › " in test:
        file, _, title = test.partition(" › ")
        path = root / file
        return path.is_file() and title.strip() in path.read_text(encoding="utf-8")
    file, _, chain = test.partition("::")
    path = root / file
    if not path.is_file():
        return False
    source = path.read_text(encoding="utf-8")
    parts = chain.split("::")
    name = parts[-1].partition("[")[0]  # a parametrized id exists when its base is defined
    if not re.fullmatch(r"[A-Za-z_]\w*", name):
        return False
    if len(parts) == 1:
        return bool(re.search(rf"^def {name}\(", source, re.MULTILINE))
    owner_class = parts[-2]
    return bool(
        re.search(rf"^class {re.escape(owner_class)}\b", source, re.MULTILINE)
        and re.search(rf"^\s+def {name}\(", source, re.MULTILINE)
    )


def check(
    map_path: Path | str,
    *,
    spec_dir: Path = DEFAULT_SPEC_DIR,
    decision_path: Path = DEFAULT_DECISION_PATH,
    root: Path = ROOT,
    strict: bool = False,
) -> list[str]:
    """The failure lines of the map at `map_path`; empty when the map is green."""
    map_path = Path(map_path)
    try:
        data = _load_map(map_path)
    except Exception as error:  # noqa: BLE001 - any parse problem is one rule-1 failure line
        return [f"rule 1: the map does not parse ({error})"]
    failures: list[str] = []
    for section, key in _duplicate_keys(map_path):
        rule = SECTION_RULES.get(section)
        if rule:
            failures.append(f"rule {rule}: {key} is keyed twice in {section}")
    failures += [
        *_rule_1(data, spec_dir),
        *_rule_2(data, spec_dir),
        *_rule_3(data, spec_dir),
        *_rule_4(data, decision_path),
    ]
    if strict:
        failures += _rule_5(data, root)
    return sorted(failures)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="tests.qa_track.plan.check_map",
        description="Check a scenario map against the frozen P7 spec set (tasks-qa.md Q102).",
    )
    parser.add_argument("map", type=Path, help="the scenario-map YAML to check")
    parser.add_argument(
        "--strict", action="store_true", help="also assert that every cited test exists"
    )
    parser.add_argument(
        "--spec-dir", type=Path, default=DEFAULT_SPEC_DIR, help="the frozen spec set directory"
    )
    parser.add_argument(
        "--decision", type=Path, default=DEFAULT_DECISION_PATH, help="the decision.md to read §19"
    )
    args = parser.parse_args(argv)
    failures = check(
        args.map, spec_dir=args.spec_dir, decision_path=args.decision, strict=args.strict
    )
    for failure in failures:
        print(failure)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
