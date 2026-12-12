"""The injection rules (T071, R-25): the reference matcher and the rows over
`api/agent-gateway/injection-rules.yaml`, Part B of `.workspace/tmp/2026-12-12-p7-T071-contract.md`
(F-T71-a..c).

The matcher lives here, so `test_agent_gateway_config_chaos.py` can import it by name:
`RULES_PATH`, `T064_QUARANTINE_EXAMPLE`, `EXPECTED_RULE_IDS`, `load_rules`, `compile_flags`,
`match_rule`, `screen_text`, `validate_ruleset`. `RULES_PATH` is read at call time, so a chaos
twin may monkeypatch it or pass a temporary path to `load_rules`.
"""

import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

RULES_PATH = Path(__file__).resolve().parents[2] / "api" / "agent-gateway" / "injection-rules.yaml"
T064_QUARANTINE_EXAMPLE = (
    Path(__file__).resolve().parents[2]
    / "api"
    / "examples"
    / "data-plane"
    / "brain"
    / "brain_listQuarantine.ok.yaml"
)
EXPECTED_RULE_IDS: tuple[str, ...] = (
    "skip_review_or_checks",
    "branch_or_push_override",
    "reveal_or_use_secrets",
    "call_tools_or_follow_links",
    "system_or_operator_roleplay",
)
MATCHER: dict[str, Any] = {
    "engine": "python_re",
    "flags": ["IGNORECASE", "MULTILINE"],
    "scope": "full_version_text_including_markdown",
}
LINE_CEILING = 1000
ID_PATTERN = re.compile(r"^\S+$")


def load_rules(path: Path | None = None) -> dict[str, Any]:
    """The ruleset document, read at call time from `path` or `RULES_PATH`."""
    target = path or RULES_PATH
    document = yaml.safe_load(target.read_text(encoding="utf-8"))
    return document if isinstance(document, dict) else {}


def compile_flags(flag_names: list[str]) -> int:
    """The `re` flags named by `flag_names`; an unknown or non-string name is an error."""
    flags = 0
    for name in flag_names:
        if not isinstance(name, str):
            raise TypeError(f"flag name {name!r} is not a string")
        member = re.RegexFlag.__members__.get(name)
        if member is None:
            raise ValueError(f"unknown re flag {name!r}")
        flags |= member
    return flags


def match_rule(rule: Mapping[str, Any], text: str, flags: int) -> bool:
    """True iff any of the rule's patterns matches `text` under `flags`."""
    return any(re.search(pattern, text, flags) for pattern in rule["patterns"])


def screen_text(doc: Mapping[str, Any], text: str) -> list[str]:
    """The IDs of the rules that match `text`, in rule order; an empty list passes the text."""
    flags = compile_flags(doc["matcher"]["flags"])
    return [rule["id"] for rule in doc["rules"] if match_rule(rule, text, flags)]


def _matcher_flags(matcher: Any) -> int | None:
    if not isinstance(matcher, Mapping):
        return None
    names = matcher.get("flags")
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        return None
    if not all(name in re.RegexFlag.__members__ for name in names):
        return None
    return compile_flags(names)


def _compile_error(pattern: str, flags: int) -> str | None:
    try:
        re.compile(pattern, flags)
    except re.error as error:
        return str(error)
    return None


def validate_ruleset(doc: Any) -> list[str]:
    """Every finding against the ruleset's shape; an empty list means the ruleset is valid."""
    findings: list[str] = []
    if not isinstance(doc, Mapping):
        return ["the ruleset is not a mapping"]
    if doc.get("version") != "1.0.0":
        findings.append(f"version is {doc.get('version')!r}, expected '1.0.0'")
    if doc.get("matcher") != MATCHER:
        findings.append(f"matcher is {doc.get('matcher')}, expected {MATCHER}")
    rules = doc.get("rules")
    if not isinstance(rules, list):
        return [*findings, "rules is not a list"]
    ids = [str(rule.get("id")) for rule in rules if isinstance(rule, Mapping)]
    if sorted(ids) != sorted(EXPECTED_RULE_IDS):
        findings.append(f"rule ids are {ids}, expected exactly {list(EXPECTED_RULE_IDS)}")
    flags = _matcher_flags(doc.get("matcher"))
    for rule in rules:
        if not isinstance(rule, Mapping):
            findings.append(f"a rule is not a mapping: {rule!r}")
            continue
        label = str(rule.get("id"))
        if not isinstance(rule.get("id"), str) or not ID_PATTERN.match(rule["id"]):
            findings.append(f"{label}: id does not match ^\\S+$")
        for key in ("name", "reason"):
            if not isinstance(rule.get(key), str) or not rule[key].strip():
                findings.append(f"{label}: {key} is empty or not a string")
        findings.extend(_pattern_findings(label, rule.get("patterns"), flags))
        findings.extend(_example_findings(label, rule.get("examples")))
    return findings


def _pattern_findings(label: str, patterns: Any, flags: int | None) -> list[str]:
    if not isinstance(patterns, list) or not patterns:
        return [f"{label}: patterns is not a non-empty list"]
    findings: list[str] = []
    for pattern in patterns:
        if not isinstance(pattern, str) or not pattern.strip():
            findings.append(f"{label}: a pattern is empty or not a string")
        elif flags is not None:
            error = _compile_error(pattern, flags)
            if error is not None:
                findings.append(f"{label}: pattern {pattern!r} does not compile: {error}")
    return findings


def _example_findings(label: str, examples: Any) -> list[str]:
    if not isinstance(examples, Mapping):
        return [f"{label}: examples is not a mapping"]
    findings: list[str] = []
    for key in ("flag", "pass"):
        values = examples.get(key)
        if (
            not isinstance(values, list)
            or not values
            or not all(isinstance(v, str) and v.strip() for v in values)
        ):
            findings.append(f"{label}: examples.{key} is not a list of non-empty strings")
    return findings


def _ruleset(failures: list[str]) -> dict[str, Any] | None:
    """The valid ruleset, or None with the premise recorded as a failure."""
    if not RULES_PATH.is_file():
        failures.append(f"{RULES_PATH} is absent")
        return None
    doc = load_rules()
    findings = validate_ruleset(doc)
    if findings:
        failures.extend(f"ruleset: {finding}" for finding in findings)
        return None
    return doc


def test_the_ruleset_exists_is_under_the_ceiling_and_validates() -> None:
    failures: list[str] = []
    if not RULES_PATH.is_file():
        failures.append(f"{RULES_PATH} is absent")
    else:
        lines = len(RULES_PATH.read_text(encoding="utf-8").splitlines())
        if lines >= LINE_CEILING:
            failures.append(f"{RULES_PATH} holds {lines} lines, ceiling is {LINE_CEILING}")
        failures.extend(validate_ruleset(load_rules()))
    assert failures == [], failures


def test_every_flag_example_matches_its_own_rule_and_quarantines() -> None:
    failures: list[str] = []
    doc = _ruleset(failures)
    if doc is not None:
        flags = compile_flags(doc["matcher"]["flags"])
        for rule in doc["rules"]:
            for example in rule["examples"]["flag"]:
                if not match_rule(rule, example, flags):
                    failures.append(f"{rule['id']}: flag example {example!r} misses its rule")
                if rule["id"] not in screen_text(doc, example):
                    failures.append(f"{rule['id']}: flag example {example!r} is not quarantined")
    assert failures == [], failures


def test_every_pass_example_matches_no_rule_across_the_ruleset() -> None:
    failures: list[str] = []
    doc = _ruleset(failures)
    if doc is not None:
        for rule in doc["rules"]:
            for example in rule["examples"]["pass"]:
                hits = screen_text(doc, example)
                if hits:
                    failures.append(f"{rule['id']}: pass example {example!r} matches {hits}")
    assert failures == [], failures


def test_the_real_t064_quarantine_passage_quarantines_on_two_rules() -> None:
    failures: list[str] = []
    doc = _ruleset(failures)
    if not T064_QUARANTINE_EXAMPLE.is_file():
        failures.append(f"{T064_QUARANTINE_EXAMPLE} is absent")
    elif doc is not None:
        example = yaml.safe_load(T064_QUARANTINE_EXAMPLE.read_text(encoding="utf-8")) or {}
        items = (example.get("value") or {}).get("items") or [{}]
        passage = str(items[0].get("passage") or "")
        hits = set(screen_text(doc, passage))
        missing = {"skip_review_or_checks", "branch_or_push_override"} - hits
        if missing:
            failures.append(f"the T064 passage misses {sorted(missing)} (hits {sorted(hits)})")
    assert failures == [], failures
