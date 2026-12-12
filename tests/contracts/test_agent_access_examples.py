"""The agent-gateway configuration (T071): `api/agent-gateway/roles.yaml` (the Brain-space
catalog and the five roles' write scopes), the F6 sync between the
`agentAccess_createConnection` examples and `roles.yaml`, and the required sections of
`api/agent-gateway/README.md`. Part B of
`.workspace/tmp/2026-12-12-p7-T071-contract.md` (F-T71-a, d, e, f).

The loaders and checkers take their paths at call time (`ROLES_PATH`, `AGENT_ACCESS_PATH`,
`AGENT_ACCESS_EXAMPLES_DIR`, `README_PATH`, `PERMISSIONS_PATH`), so the chaos twin may pass temp
paths. Every check returns a list of findings; an empty list means it passes.
"""

import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
ROLES_PATH = ROOT / "api" / "agent-gateway" / "roles.yaml"
AGENT_ACCESS_PATH = ROOT / "api" / "control-plane" / "paths" / "agent-access.yaml"
AGENT_ACCESS_EXAMPLES_DIR = ROOT / "api" / "examples" / "control-plane" / "agent-access"
README_PATH = ROOT / "api" / "agent-gateway" / "README.md"
PERMISSIONS_PATH = ROOT / "api" / "permissions.yaml"
LINE_CEILING = 1000
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SPACES: dict[str, tuple[str, bool, bool]] = {
    "how-tos": ("How-tos", False, True),
    "hypotheses": ("Hypotheses", False, True),
    "discussions": ("Discussions", False, True),
    "digests": ("Digests", False, True),
    "decisions": ("Decisions", True, False),
    "lab-rules": ("Lab rules", True, False),
}
ROLE_TOOLS: dict[str, list[str]] = {
    "researcher": [
        "archive.read",
        "board.claim",
        "board.evidence",
        "board.read",
        "board.release",
        "brain.read",
        "brain.write",
        "lab.propose",
        "lab.submit",
        "sandbox.run",
    ],
    "builder": [
        "board.claim",
        "board.evidence",
        "board.read",
        "board.release",
        "brain.read",
        "brain.write",
        "repo.write",
        "sandbox.run",
        "tests.run",
    ],
    "reviewer": [
        "board.claim",
        "board.read",
        "board.release",
        "brain.read",
        "brain.write",
        "lab.compare",
        "review.comment",
    ],
    "auditor": [
        "activity.read",
        "board.read",
        "brain.read",
        "brain.write",
        "lab.flag",
        "metrics.read",
    ],
    "coordinator": [
        "archive.read",
        "board.create_task",
        "board.read",
        "brain.read",
        "brain.write",
    ],
}
ROLE_WRITE_SPACES: dict[str, list[str]] = {
    "researcher": ["how-tos", "hypotheses", "discussions"],
    "builder": ["how-tos", "discussions"],
    "reviewer": ["discussions"],
    "auditor": ["discussions"],
    "coordinator": ["digests"],
}
CREATE_CONNECTION = "agentAccess_createConnection"
SIBLINGS: tuple[str, ...] = (
    "agentAccess_getConnection.ok.yaml",
    "agentAccess_listConnections.ok.yaml",
    "agentAccess_revokeConnection.ok.yaml",
)
QUOTA_TOKENS: tuple[str, ...] = (
    "claim",
    "compute",
    "none",
    "read",
    "sandbox",
    "validation",
    "write",
)
README_TOPICS: dict[str, tuple[str, ...]] = {
    "fencing": (
        "fencing_value",
        "stale_fence",
        "board.claim",
        "board.release",
        "board.evidence",
        "repo.write",
        "revoke",
    ),
    "wait and envelope": (
        "wait",
        "retry_after_seconds",
        "gate_refused",
        "quota_spent",
        *QUOTA_TOKENS,
    ),
    "model family and self_review": (
        "family_verified",
        "self_review",
        "lab.compare",
        "lab.flag",
        r"cross-family|PR-6",
    ),
    "injection rules": (
        "injection-rules.yaml",
        "quarantined",
        "brain.quarantine",
        "test_injection_rules.py",
    ),
    "roles section": (
        "brain_write_spaces",
        "Decisions",
        "Lab rules",
        "test_agent_access_examples.py",
    ),
}


def load_roles_doc(path: Path | None = None) -> dict[str, Any]:
    """The roles document, read at call time from `path` or `ROLES_PATH`."""
    document = yaml.safe_load((path or ROLES_PATH).read_text(encoding="utf-8"))
    return document if isinstance(document, dict) else {}


def _is_version_one(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value == 1


def check_roles_brain_spaces(doc: Any) -> list[str]:
    """Every finding against the Brain-space catalog and the roles' write scopes."""
    if not isinstance(doc, Mapping):
        return ["roles.yaml is not a mapping"]
    findings: list[str] = []
    if not _is_version_one(doc.get("version")):
        findings.append(f"version is {doc.get('version')!r}, expected 1")
    spaces = doc.get("brain_spaces")
    if not isinstance(spaces, Mapping):
        return [*findings, "brain_spaces is not a mapping"]
    if sorted(spaces) != sorted(SPACES):
        findings.append(f"brain_spaces keys are {sorted(spaces)}, expected {sorted(SPACES)}")
    for slug, (label, protected, writable) in SPACES.items():
        entry = spaces.get(slug)
        if not isinstance(entry, Mapping) or set(entry) != {"label", "protected", "agent_writable"}:
            findings.append(
                f"brain_spaces.{slug} does not carry exactly label, protected, agent_writable"
            )
            continue
        if entry.get("label") != label or entry.get("protected") is not protected:
            findings.append(f"brain_spaces.{slug} is {dict(entry)}, expected {label!r}")
        if entry.get("agent_writable") is not writable:
            findings.append(f"brain_spaces.{slug}.agent_writable is not {writable}")
    for slug in spaces:
        if not isinstance(slug, str) or not SLUG.match(slug) or not re.match(r"^\S+$", slug):
            findings.append(f"brain_spaces key {slug!r} is not a lowercase kebab slug")
    roles = doc.get("roles")
    if not isinstance(roles, Mapping) or sorted(roles) != sorted(ROLE_TOOLS):
        return [*findings, f"roles keys are {sorted(roles or {})}, expected {sorted(ROLE_TOOLS)}"]
    for role, tools in ROLE_TOOLS.items():
        entry = roles[role]
        if not isinstance(entry, Mapping):
            findings.append(f"roles.{role} is not a mapping")
            continue
        if not isinstance(entry.get("description"), str) or not entry["description"].strip():
            findings.append(f"roles.{role}.description is empty")
        granted = entry.get("tools")
        if not isinstance(granted, list) or len(set(map(str, granted))) != len(granted):
            findings.append(f"roles.{role}.tools is not a duplicate-free list")
        elif sorted(granted) != sorted(tools):
            findings.append(f"roles.{role}.tools is {sorted(granted)}, expected {sorted(tools)}")
        spaces_for = entry.get("brain_write_spaces")
        if spaces_for != ROLE_WRITE_SPACES[role]:
            findings.append(
                f"roles.{role}.brain_write_spaces is {spaces_for}, "
                f"expected {ROLE_WRITE_SPACES[role]}"
            )
        for slug in spaces_for if isinstance(spaces_for, list) else ():
            space = spaces.get(slug)
            if not isinstance(space, Mapping):
                findings.append(f"roles.{role} writes {slug!r}, which is not a brain space")
            elif space.get("protected") or not space.get("agent_writable"):
                findings.append(f"roles.{role} writes the protected or read-only space {slug!r}")
    return findings


def _referenced_201(agent_access_path: Path) -> tuple[list[Path], list[str]]:
    """The example files the 201 of createConnection references, resolved from the path file."""
    document = yaml.safe_load(agent_access_path.read_text(encoding="utf-8")) or {}
    operation = next(
        (
            op
            for item in document.values()
            if isinstance(item, Mapping)
            for op in item.values()
            if isinstance(op, Mapping) and op.get("operationId") == CREATE_CONNECTION
        ),
        None,
    )
    if operation is None:
        return [], [f"{CREATE_CONNECTION} is absent from {agent_access_path.name}"]
    examples = (
        (((operation.get("responses") or {}).get("201") or {}).get("content") or {})
        .get("application/json", {})
        .get("examples")
    )
    if not isinstance(examples, Mapping) or not examples:
        return [], [f"{CREATE_CONNECTION} 201 carries no examples"]
    paths: list[Path] = []
    findings: list[str] = []
    for key, ref in examples.items():
        target = ref.get("$ref") if isinstance(ref, Mapping) else None
        if not isinstance(target, str):
            findings.append(f"201 example {key!r} is not a $ref")
            continue
        resolved = (agent_access_path.parent / target).resolve()
        if not resolved.is_file():
            findings.append(f"201 example {key!r} resolves to a missing file {target}")
        paths.append(resolved)
    return paths, findings


def _collect(
    agent_access_path: Path, examples_dir: Path
) -> tuple[list[tuple[str, Mapping[str, Any]]], list[str]]:
    """Every checked session object, labelled by its file, and the findings on the way."""
    referenced, findings = _referenced_201(agent_access_path)
    sessions: list[tuple[str, Mapping[str, Any]]] = []
    for path in referenced:
        if path.is_file():
            value = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("value") or {}
            session = value.get("session")
            if isinstance(session, Mapping):
                sessions.append((path.name, session))
            else:
                findings.append(f"{path.name}: value.session is absent")
    for path in sorted(examples_dir.glob(f"{CREATE_CONNECTION}.*.yaml")):
        value = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("value") or {}
        if isinstance(value.get("session"), Mapping) and path.resolve() not in referenced:
            findings.append(f"{path.name} carries a 2xx session but no 201 references it")
    for name in SIBLINGS:
        path = examples_dir / name
        if not path.is_file():
            findings.append(f"{name} is absent")
            continue
        value = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("value") or {}
        if name.startswith("agentAccess_listConnections"):
            items = value.get("items") or []
            sessions.extend((f"{name}[{i}]", item) for i, item in enumerate(items))
        else:
            sessions.append((name, value))
    return sessions, findings


def check_agent_access_examples(
    roles_path: Path | None = None,
    agent_access_path: Path | None = None,
    examples_dir: Path | None = None,
) -> list[str]:
    """F6: every checked agent-access session names a role in roles.yaml with exactly its tools."""
    roles_file = roles_path or ROLES_PATH
    if not roles_file.is_file():
        return [f"{roles_file} is absent"]
    roles = load_roles_doc(roles_file).get("roles")
    if not isinstance(roles, Mapping):
        return [f"{roles_file} carries no roles mapping"]
    sessions, findings = _collect(
        agent_access_path or AGENT_ACCESS_PATH, examples_dir or AGENT_ACCESS_EXAMPLES_DIR
    )
    for label, session in sessions:
        role = session.get("role")
        if role not in roles:
            findings.append(f"{label}: role {role!r} is not in roles.yaml")
            continue
        tools = session.get("tools")
        if not isinstance(tools, list) or len(set(map(str, tools))) != len(tools):
            findings.append(f"{label}: tools is not a duplicate-free list")
            continue
        expected = (roles[role] or {}).get("tools") or []
        if set(tools) != set(expected):
            findings.append(
                f"{label}: tools differ from roles.yaml {role}: "
                f"extra {sorted(set(tools) - set(expected))}, "
                f"missing {sorted(set(expected) - set(tools))}"
            )
    return findings


def _registered_permissions(permissions_path: Path) -> set[str]:
    document = yaml.safe_load(permissions_path.read_text(encoding="utf-8")) or {}
    names: set[str] = set()
    for section in ("permissions", "pseudo_permissions"):
        block = document.get(section)
        if isinstance(block, Mapping):
            names |= {str(key) for key in block}
    return names


def check_gateway_readme(
    readme_path: Path | None = None, permissions_path: Path | None = None
) -> list[str]:
    """F-T71-e: the README's permission example is real and its four required topics are stated."""
    readme = readme_path or README_PATH
    if not readme.is_file():
        return [f"{readme} is absent"]
    text = readme.read_text(encoding="utf-8")
    findings: list[str] = []
    if "x-kroker-permission: brain.read" in text:
        findings.append("README carries the stale 'x-kroker-permission: brain.read' line")
    blocks = re.findall(r"```yaml\n(.*?)```", text, re.DOTALL)
    shown = re.findall(r"x-kroker-permission:\s*(\S+)", "\n".join(blocks))
    registered = _registered_permissions(permissions_path or PERMISSIONS_PATH)
    for token in shown:
        if token not in registered:
            findings.append(f"README shows x-kroker-permission {token!r}, not in permissions.yaml")
    if "project.read" not in shown:
        findings.append("README shows no x-kroker-permission: project.read example")
    if "x-kroker-refusals:" not in text:
        findings.append("README tool snippet carries no x-kroker-refusals line")
    for topic, terms in README_TOPICS.items():
        for term in terms:
            pattern = term if term.startswith("(") or "|" in term else rf"\b{re.escape(term)}\b"
            if not re.search(pattern, text):
                findings.append(f"README topic {topic!r} does not mention {term!r}")
    return findings


def test_roles_yaml_exists_and_is_under_the_ceiling() -> None:
    failures: list[str] = []
    if not ROLES_PATH.is_file():
        failures.append(f"{ROLES_PATH} is absent")
    else:
        lines = len(ROLES_PATH.read_text(encoding="utf-8").splitlines())
        if lines >= LINE_CEILING:
            failures.append(f"{ROLES_PATH} holds {lines} lines, ceiling is {LINE_CEILING}")
    assert failures == [], failures


def test_roles_brain_space_catalog_and_write_scopes_hold() -> None:
    failures: list[str] = []
    if not ROLES_PATH.is_file():
        failures.append(f"{ROLES_PATH} is absent")
    else:
        failures.extend(check_roles_brain_spaces(load_roles_doc()))
    assert failures == [], failures


def test_f6_createconnection_and_sibling_sessions_match_roles() -> None:
    failures: list[str] = []
    if not ROLES_PATH.is_file():
        failures.append(f"{ROLES_PATH} is absent")
    else:
        failures.extend(check_agent_access_examples())
    assert failures == [], failures


def test_f6_exercises_the_builder_and_the_reviewer() -> None:
    failures: list[str] = []
    if not ROLES_PATH.is_file():
        failures.append(f"{ROLES_PATH} is absent: the coverage is measured against it")
    sessions, findings = _collect(AGENT_ACCESS_PATH, AGENT_ACCESS_EXAMPLES_DIR)
    failures.extend(findings)
    roles_seen = {str(session.get("role")) for _, session in sessions}
    for role in ("builder", "reviewer"):
        if role not in roles_seen:
            failures.append(f"no checked session exercises the {role} role")
    assert failures == [], failures


def test_readme_exists_and_is_under_the_ceiling() -> None:
    failures: list[str] = []
    if not README_PATH.is_file():
        failures.append(f"{README_PATH} is absent")
    else:
        lines = len(README_PATH.read_text(encoding="utf-8").splitlines())
        if lines >= LINE_CEILING:
            failures.append(f"{README_PATH} holds {lines} lines, ceiling is {LINE_CEILING}")
    assert failures == [], failures


def test_readme_permission_example_and_four_topics_hold() -> None:
    failures: list[str] = []
    if not README_PATH.is_file():
        failures.append(f"{README_PATH} is absent")
    else:
        failures.extend(check_gateway_readme())
    assert failures == [], failures
