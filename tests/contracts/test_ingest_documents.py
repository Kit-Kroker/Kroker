"""The ingest gateway (T067): the documents, the problem schemas, the entities, the examples and the
examples' own words - the rows H07 to H12 of `.workspace/tmp/2026-12-11-p7-T067-contract.md`,
Part D.

The reader is taken by name from `tests/contracts/test_ingest.py`, which holds the walk over the
twelve operations. A row that reads a document the tree does not hold fails by an assertion
naming it, never by an exception: every read is guarded, and a `$ref` that names nothing is
reported as a failure.
"""

import re
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Any, NamedTuple

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from tests.contracts.test_data_plane import _nodes, _oid, _rel, _responses
from tests.contracts.test_ingest import (
    CORE,
    EXAMPLES_DIRS,
    OPENAPI,
    OPERATIONS,
    SCHEMA_FILES,
    SCHEMAS_DIRS,
    TAGS,
    _document,
    _follow,
    _locate_safe,
    _premise,
    admits,
    operations,
    schema_file,
)

# D8's table, by operationId: the response sets of the fifteen documents, verbatim.
STATUSES: dict[str, set[str]] = {
    "hints_postHints": {"202", "401", "403", "422"},
    "hints_postHeartbeat": {"200", "401", "403", "422"},
    "hints_postAudit": {"201", "401", "403", "422"},
    "lookups_getAgentAccess": {"200", "401", "403", "404"},
    "lookups_resolveSecretRef": {"200", "401", "403", "404"},
    "lookups_getRunAs": {"200", "401", "403", "404"},
    "lookups_getAgentSession": {"200", "401", "403", "404"},
    "lookups_getBrainSpacePermissions": {"200", "401", "403", "404"},
    "lookups_getQuotaSettings": {"200", "401", "403", "404"},
    "lookups_getJwks": {"200", "401", "403"},
    "lookups_listProjects": {"200", "401", "403"},
    "published_postMessage": {"201", "401", "403", "404", "422"},
    "published_postCard": {"201", "401", "403", "404", "422"},
    "published_postProposal": {"201", "401", "403", "404", "422"},
    "published_postProjectProposal": {"201", "401", "403", "404", "422"},
}
# D6: the code each problem status pins. Four statuses only - no 409, 412 or 429 anywhere.
PROBLEM_CODE = {
    "401": "unauthenticated",
    "403": "not_in_mapped_role",
    "404": "not_found",
    "422": "validation_failed",
}
# D1 (c), D6: the problem schemas each tag MINTS, by file name, and the status each pins.
PROBLEMS: dict[str, dict[str, str]] = {
    "hints": {
        "Problem401Unauthenticated": "401",
        "Problem403Forbidden": "403",
        "Problem422ValidationFailed": "422",
    },
    "lookups": {
        "Problem401Unauthenticated": "401",
        "Problem403Forbidden": "403",
        "Problem404NotFound": "404",
    },
    "published": {
        "Problem401Unauthenticated": "401",
        "Problem403Forbidden": "403",
        "Problem404NotFound": "404",
        "Problem422ValidationFailed": "422",
    },
}
# D7: the example files each tag's directory holds - 12 + 31 + 20 = 63.
EXAMPLE_COUNTS: dict[str, int] = {"hints": 12, "lookups": 31, "published": 20}
TOTAL_EXAMPLES = 63
EXAMPLE_KEYS = {"summary", "description", "x-kroker-scenario", "value"}
REVOKED = "lookups_getAgentSession.revoked-200.yaml"
SCENARIO_KEY = "x-kroker-scenario"
SCENARIO_ID = "AS-GW-03"
UNTAGGED = ("AS-EXIT1-01", "AS-HYB-05")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
DATE_TYPES = (date, datetime)
MAX_DEPTH = 128


class Example(NamedTuple):
    """One response example the root references: the operation, its status, the file it names,
    the example mapping, the response's body schema and the file that schema lives in."""

    oid: str
    status: str
    file: Path
    raw: dict[str, Any]
    schema: Any
    base: Path


def _collect(failures: list[str]) -> list[Example]:
    """Every example the root references by `$ref` under a response, in the root's order. A
    reference that names nothing is a failure, and is not collected."""
    found: list[Example] = []
    for _, route, op, base in operations():
        oid = _oid(op)
        responses = op.get("responses")
        for status, raw in (responses if isinstance(responses, dict) else {}).items():
            label = f"{oid} at {route} {status}"
            resolved = _follow(raw, base, failures, label)
            if resolved is None or not isinstance(resolved[0], dict):
                continue
            node, rbase = resolved
            content = node.get("content")
            for media in content.values() if isinstance(content, dict) else []:
                if not isinstance(media, dict) or not isinstance(media.get("examples"), dict):
                    continue
                for case, entry in media["examples"].items():
                    ref = entry.get("$ref") if isinstance(entry, dict) else None
                    if not isinstance(ref, str):
                        failures.append(f"{label} {case}: its example is not a $ref")
                        continue
                    try:
                        example, file, _ = _locate_safe(ref, rbase)
                    except ValueError as error:
                        failures.append(f"{label} {case}: {error}")
                        continue
                    if isinstance(example, dict):
                        found.append(
                            Example(oid, str(status), file, example, media.get("schema"), rbase)
                        )
    return found


def _example_files() -> list[Path]:
    """Every file under the three tags' example directories, in order; a directory that is absent
    contributes nothing."""
    found: list[Path] = []
    for tag in TAGS:
        directory = EXAMPLES_DIRS[tag]
        if directory.is_dir():
            found.extend(path for path in directory.rglob("*") if path.is_file())
    return sorted(found)


def _schema_paths() -> list[Path]:
    """The 35 schema files, as the three tag directories name them."""
    return [SCHEMAS_DIRS[tag] / f"{name}.yaml" for tag in TAGS for name in SCHEMA_FILES[tag]]


def _inline(node: Any, base: Path, depth: int = 0) -> Any:
    """`node` with every `$ref` followed and its siblings merged over the target, so that a
    validator can read it alone. Raises ValueError for a ref that names nothing or too deep."""
    if depth > MAX_DEPTH:
        raise ValueError(f"more than {MAX_DEPTH} levels from {_rel(base)}")
    if isinstance(node, dict):
        if isinstance(node.get("$ref"), str):
            target, file, _ = _locate_safe(node["$ref"], base)
            resolved = _inline(target, file, depth + 1)
            siblings = {
                key: _inline(value, base, depth + 1) for key, value in node.items() if key != "$ref"
            }
            return {**resolved, **siblings} if isinstance(resolved, dict) else resolved
        return {key: _inline(value, base, depth + 1) for key, value in node.items()}
    if isinstance(node, list):
        return [_inline(value, base, depth + 1) for value in node]
    return node


def _leaves(node: Any) -> list[Any]:
    """Every scalar under a parsed YAML node, in order."""
    if isinstance(node, dict):
        return [leaf for value in node.values() for leaf in _leaves(value)]
    if isinstance(node, list):
        return [leaf for value in node for leaf in _leaves(value)]
    return [node]


def _ref_points(node: Any, base: Path, target: Path, pointer: str) -> bool:
    """Whether a node is a `$ref` that names `pointer` in `target`, read from `base`."""
    ref = node.get("$ref") if isinstance(node, dict) else None
    if not isinstance(ref, str):
        return False
    try:
        _, file, found = _locate_safe(ref, base)
    except ValueError:
        return False
    return file == target.resolve() and found == pointer


def _last(ref: str) -> str:
    """A ref's last path segment: `core.yaml#/Name` and `x.yaml#/Name` alike name `Name`."""
    return ref.rsplit("#", 1)[-1].rsplit("/", 1)[-1]


def _item_ref(node: Any) -> str | None:
    """The `$ref` of the items of a list-valued `items` property, when the schema has one."""
    props = node.get("properties") if isinstance(node, dict) else None
    items = props.get("items") if isinstance(props, dict) else None
    inner = items.get("items") if isinstance(items, dict) else None
    ref = inner.get("$ref") if isinstance(inner, dict) else None
    return ref if isinstance(ref, str) else None


# H07 - D8: the declared response code sets of the fifteen operations EQUAL the D8 table, verbatim,
# read by operationId; no operation is outside the table, and none of the table is absent.
def test_h07_the_response_sets_are_the_d8_table() -> None:
    failures: list[str] = []
    found = operations()
    _premise(failures, found)
    seen: set[str] = set()
    for _, route, op, _ in found:
        oid = _oid(op)
        seen.add(oid)
        wanted = STATUSES.get(oid)
        if wanted is None:
            failures.append(f"{oid} at {route}: the D8 table names no such operation")
            continue
        held = set(_responses(op))
        if held != wanted:
            failures.append(f"{oid}: its responses are {sorted(held)}, D8 says {sorted(wanted)}")
    for oid in sorted(STATUSES.keys() - seen):
        failures.append(f"{oid}: no operation of the root carries it")
    assert failures == []


# H08 - D1 (c), D6: each tag MINTS its own problem schemas, the ones PROBLEMS names; each is an
# allOf that references core.yaml#/Problem, and its `code` admits exactly the one value its status
# pins. Every `$ref` in the root and in the 35 schema files resolves; a dangling ref fails.
def test_h08_each_domain_mints_its_problem_schemas_and_they_register() -> None:
    failures: list[str] = []
    for tag, names in PROBLEMS.items():
        for name, status in names.items():
            path = SCHEMAS_DIRS[tag] / f"{name}.yaml"
            label = f"{_rel(path)}"
            node = schema_file(path)
            if node is None:
                failures.append(f"{label} is absent or not a mapping")
                continue
            members = node.get("allOf")
            members = members if isinstance(members, list) else []
            if not any(_ref_points(m, path, CORE, "/Problem") for m in members):
                failures.append(f"{label} is not an allOf over core.yaml#/Problem")
            try:
                held = admits(node, path)
            except ValueError as error:
                failures.append(f"{label}: {error}")
                continue
            if held != {PROBLEM_CODE[status]}:
                failures.append(f"{label} admits {sorted(held or [])}, expected code {status}")
    for path in _schema_paths() + [OPENAPI]:
        document = _document(path)
        if document is None:
            continue
        for _, pointer, node in _nodes([(path, document)]):
            ref = node.get("$ref")
            if not isinstance(ref, str):
                continue
            try:
                _locate_safe(ref, path)
            except ValueError as error:
                failures.append(f"{_rel(path)} {pointer}: {error}")
    assert failures == []


# H09 - D8, D4, D6: the 35 schema files exist, and carry their members. SecretRefMetadata is closed
# and never declares `value`; QuotaSettingsLookup's items are QuotaSetting (no usage); the
# AgentAccessLookup's items are AccessGrant; AuditEntryWrite refs core Principal and Channel and is
# closed; the three published identity schemas are closed; RunAsLookup pins automation_context
# const true; AgentSessionLookup carries the six members of D8.
def test_h09_the_entities_carry_their_members_and_their_refs() -> None:
    failures: list[str] = []
    for tag in TAGS:
        for name in SCHEMA_FILES[tag]:
            if not (SCHEMAS_DIRS[tag] / f"{name}.yaml").is_file():
                failures.append(f"{_rel(SCHEMAS_DIRS[tag] / f'{name}.yaml')} is absent")
    _lookups(failures)
    _hints_and_published(failures)
    assert failures == []


def _load(tag: str, name: str, failures: list[str]) -> tuple[dict[str, Any], Path] | None:
    """A schema file unwrapped, with its path; None (and a failure) when it is not held."""
    path = SCHEMAS_DIRS[tag] / f"{name}.yaml"
    node = schema_file(path)
    if node is None:
        failures.append(f"{_rel(path)} is absent or not a mapping")
        return None
    return node, path


def _props(node: dict[str, Any]) -> dict[str, Any]:
    """The `properties` mapping of a schema; {} when it has none."""
    props = node.get("properties")
    return props if isinstance(props, dict) else {}


def _closed(node: dict[str, Any]) -> bool:
    return node.get("additionalProperties") is False


def _lookups(failures: list[str]) -> None:
    """The lookups' entities: the closed secret metadata, the quota settings and access grants,
    run-as, and the agent session's six members."""
    loaded = _load("lookups", "SecretRefMetadata", failures)
    if loaded is not None:
        node, path = loaded
        props = _props(node)
        if not _closed(node) or "value" in props:
            failures.append(f"{_rel(path)} is open or declares value: secrets are metadata only")
    loaded = _load("lookups", "QuotaSettingsLookup", failures)
    if loaded is not None:
        node, path = loaded
        props = _props(node)
        if _last(_item_ref(node) or "") != "QuotaSetting":
            failures.append(f"{_rel(path)} items do not $ref QuotaSetting")
        if "used" in props or "usage" in props:
            failures.append(f"{_rel(path)} carries usage: the settings lookup never does (CR-14)")
    loaded = _load("lookups", "AgentAccessLookup", failures)
    if loaded is not None:
        node, path = loaded
        if _last(_item_ref(node) or "") != "AccessGrant":
            failures.append(f"{_rel(path)} items do not $ref AccessGrant")
    loaded = _load("lookups", "RunAsLookup", failures)
    if loaded is not None:
        node, path = loaded
        props = _props(node)
        automation = props.get("automation_context")
        if not (isinstance(automation, dict) and automation.get("const") is True):
            failures.append(f"{_rel(path)} does not pin automation_context const true")
    loaded = _load("lookups", "AgentSessionLookup", failures)
    if loaded is not None:
        node, path = loaded
        props = _props(node)
        members = {"state", "revoked_at", "on_behalf_of", "on_behalf_of_active"}
        members |= {"current_permissions", "tools"}
        if not members <= set(props):
            failures.append(f"{_rel(path)} lacks {sorted(members - set(props))}")


def _hints_and_published(failures: list[str]) -> None:
    """The audit write (closed, Principal and Channel by ref) and the three published identities
    (closed, matching the engine's Principal)."""
    loaded = _load("hints", "AuditEntryWrite", failures)
    if loaded is not None:
        node, path = loaded
        props = _props(node)
        if not _closed(node):
            failures.append(f"{_rel(path)} is open: its audit row refuses class-A fields")
        if not _ref_points(props.get("principal"), path, CORE, "/Principal"):
            failures.append(f"{_rel(path)} principal does not $ref core.yaml#/Principal")
        if not _ref_points(props.get("channel"), path, CORE, "/Channel"):
            failures.append(f"{_rel(path)} channel does not $ref core.yaml#/Channel")
    for name in ("Principal", "AgentSessionRef", "OnBehalfOf"):
        loaded = _load("published", name, failures)
        if loaded is not None and not _closed(loaded[0]):
            failures.append(f"{_rel(loaded[1])} is open: the engine's identity is closed")


# H10 - D7, D6: the examples are referenced, counted and valid. Every file under the three
# directories is referenced by exactly one response, and the counts per tag are 12, 31 and 20 (63
# in all); each operation's references cover its D8 statuses one each, with two 200s on
# lookups_getAgentSession; each referenced example carries only the five keys and a `value`, and
# that value validates against its response's schema; no example holds an unquoted date.
def test_h10_the_examples_are_referenced_named_valid_and_one_per_code() -> None:
    failures: list[str] = []
    examples = _collect(failures)
    if len(examples) != TOTAL_EXAMPLES:
        failures.append(f"the root references {len(examples)} examples, expected {TOTAL_EXAMPLES}")
    on_disk = _example_files()
    referenced = [example.file for example in examples]
    for tag in TAGS:
        held = [path for path in on_disk if path.parent == EXAMPLES_DIRS[tag].resolve()]
        if len(held) != EXAMPLE_COUNTS[tag]:
            failures.append(
                f"{_rel(EXAMPLES_DIRS[tag])} holds {len(held)} files, expected "
                f"{EXAMPLE_COUNTS[tag]}"
            )
    if sorted(set(referenced)) != sorted(on_disk):
        missing = sorted(set(on_disk) - set(referenced))
        stray = sorted(set(referenced) - set(on_disk))
        failures.append(f"unreferenced examples {[_rel(p) for p in missing]}; stray {stray}")
    if len(set(referenced)) != len(referenced):
        failures.append("an example file is referenced by more than one response")
    for _, _, op, _ in operations():
        oid = _oid(op)
        wanted = Counter(dict.fromkeys(STATUSES.get(oid, set()), 1))
        if oid == "lookups_getAgentSession":
            wanted["200"] = 2
        counted = Counter(example.status for example in examples if example.oid == oid)
        if counted != wanted:
            failures.append(f"{oid}: its examples cover {dict(counted)}, expected {dict(wanted)}")
    for example in examples:
        label = f"{_rel(example.file)} ({example.oid} {example.status})"
        if not set(example.raw) <= EXAMPLE_KEYS or "value" not in example.raw:
            failures.append(f"{label}: its keys are {sorted(example.raw)}")
        _validate(example, label, failures)
    for path in on_disk:
        document = _document(path)
        if document is None:
            failures.append(f"{_rel(path)} does not load as a mapping")
            continue
        if any(isinstance(leaf, DATE_TYPES) for leaf in _leaves(document)):
            failures.append(f"{_rel(path)} holds an unquoted date or timestamp")
    assert failures == []


def _validate(example: Example, label: str, failures: list[str]) -> None:
    """The example's `value` against the schema its response declares, read from its own file."""
    if not isinstance(example.schema, dict):
        failures.append(f"{label}: its response declares no schema")
        return
    try:
        schema = _inline(example.schema, example.base)
        validator = Draft202012Validator(schema)
        validator.check_schema(schema)
    except (ValueError, SchemaError) as error:
        failures.append(f"{label}: its schema does not read: {error}")
        return
    for problem in validator.iter_errors(example.raw.get("value")):
        failures.append(f"{label} does not validate: {problem.message}")


# H11 - D7, F-T67-e (Option A NARROWED): AS-GW-03 is tagged on lookups_getAgentSession's revoked-200
# example and on no other file under api/examples/ingest; AS-EXIT1-01 and AS-HYB-05 appear in no
# file there; no other x-kroker-scenario appears in the tree. The revoked file must exist.
def test_h11_each_scenario_is_tagged_where_the_contract_places_it() -> None:
    failures: list[str] = []
    revoked = (EXAMPLES_DIRS["lookups"] / REVOKED).resolve()
    if not revoked.is_file():
        failures.append(f"{_rel(revoked)} is absent: the revoked 200 is not written")
    else:
        document = _document(revoked) or {}
        if document.get(SCENARIO_KEY) != SCENARIO_ID:
            failures.append(f"{_rel(revoked)} is not tagged {SCENARIO_ID}")
    carriers_of_id: list[Path] = []
    carriers_of_key: list[Path] = []
    for path in _example_files():
        text = path.read_text(encoding="utf-8")
        if SCENARIO_ID in text:
            carriers_of_id.append(path.resolve())
        if SCENARIO_KEY in text:
            carriers_of_key.append(path.resolve())
        for scenario in UNTAGGED:
            if scenario in text:
                failures.append(f"{_rel(path)} names {scenario}: it is not tagged here")
    if carriers_of_id != [revoked]:
        names = [_rel(path) for path in carriers_of_id]
        failures.append(f"{SCENARIO_ID} is carried by {names}, expected only the revoked 200")
    if carriers_of_key != [revoked]:
        names = [_rel(path) for path in carriers_of_key]
        failures.append(f"{SCENARIO_KEY} appears in {names}, expected only the revoked 200")
    assert failures == []


def _named(examples: list[Example], tag: str, name: str, failures: list[str]) -> dict[str, Any]:
    """The value of the referenced example `name` under `tag`'s directory; {} (and a failure) when
    the root does not reference it."""
    target = (EXAMPLES_DIRS[tag] / name).resolve()
    for example in examples:
        if example.file == target and isinstance(example.raw.get("value"), dict):
            return example.raw["value"]
    failures.append(f"{_rel(target)} is not a referenced example with a value")
    return {}


# H12 - D7, D8: the examples hold the contract's own words. The revoked 200 shows the lost
# membership (on_behalf_of_active false, current_permissions and tools empty); the secret's ok
# carries no `value`; the quota's ok carries no `used`; every 403 carries not_in_mapped_role; the
# card's ok has a 64-hex payload_hash and state proposed; the proposal's ok has state open.
def test_h12_the_examples_hold_the_contracts_own_words() -> None:
    failures: list[str] = []
    examples = _collect(failures)
    revoked = _named(examples, "lookups", REVOKED, failures)
    if revoked and (
        revoked.get("on_behalf_of_active") is not False
        or revoked.get("current_permissions") != []
        or revoked.get("tools") != []
    ):
        failures.append(f"{REVOKED} does not show the lost membership")
    secret = _named(examples, "lookups", "lookups_resolveSecretRef.ok.yaml", failures)
    if "value" in secret:
        failures.append("lookups_resolveSecretRef.ok.yaml carries a value")
    quota = _named(examples, "lookups", "lookups_getQuotaSettings.ok.yaml", failures)
    if "used" in quota:
        failures.append("lookups_getQuotaSettings.ok.yaml carries a used key")
    card = _named(examples, "published", "published_postCard.ok.yaml", failures)
    if card and not (
        isinstance(card.get("payload_hash"), str)
        and HEX64.match(card["payload_hash"])
        and card.get("state") == "proposed"
    ):
        failures.append("published_postCard.ok.yaml lacks a 64-hex payload_hash or state proposed")
    proposal = _named(examples, "published", "published_postProposal.ok.yaml", failures)
    if proposal and proposal.get("state") != "open":
        failures.append("published_postProposal.ok.yaml does not show state open")
    forbidden = [example for example in examples if example.status == "403"]
    if len(forbidden) != OPERATIONS:
        failures.append(f"the root references {len(forbidden)} 403 examples, expected {OPERATIONS}")
    for example in forbidden:
        value = example.raw.get("value")
        code = value.get("code") if isinstance(value, dict) else None
        if code != "not_in_mapped_role":
            failures.append(f"{_rel(example.file)} carries code {code!r}, not not_in_mapped_role")
    assert failures == []
