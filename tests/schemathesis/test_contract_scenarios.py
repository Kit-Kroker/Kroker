"""QA-2 Q205: contract-level scenarios (AS-ID-16, AS-ID-21, AS-GW-06). Stub and document checks, no
server.

- AS-ID-16: the frozen contract carries no Enterprise operation (`x-kroker-capability`), so a
  Community client can reach none; the shared 404 says so in its own words.

- AS-ID-21: no operation in any plane changes or deletes an audit entry, and no gateway tool reads
  the audit log.

- AS-GW-06: for every tool any gateway role holds, its `x-kroker-zone` is never the system zone.

Live legs (a path no plane declares answers 404 on the stack) are Q207."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.contracts.bundle import bundle, root_for

pytestmark = pytest.mark.contract

ROOT = Path(__file__).resolve().parents[2]
PLANES = ("control-plane", "data-plane", "ingest")
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})
NOT_FOUND = "Not found — or an `x-kroker-capability` operation with the capability off."


@pytest.fixture(scope="module")
def documents(tmp_path_factory) -> dict[str, dict[str, Any]]:
    directory = tmp_path_factory.mktemp("bundles")
    loaded = {}
    for plane in PLANES:
        output = directory / f"{plane}.yaml"
        bundle(root_for(plane), output)
        loaded[plane] = yaml.safe_load(output.read_text(encoding="utf-8"))
    return loaded


@pytest.fixture(scope="module")
def gateway() -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    roles = yaml.safe_load(
        (ROOT / "api" / "agent-gateway" / "roles.yaml").read_text(encoding="utf-8")
    )
    tools = {}
    for path in sorted((ROOT / "api" / "agent-gateway" / "tools").glob("*.yaml")):
        tool = yaml.safe_load(path.read_text(encoding="utf-8"))
        tools[tool["name"]] = tool
    return roles, tools


def _operations(document: dict[str, Any]):
    for path, item in (document.get("paths") or {}).items():
        for method, operation in item.items():
            if method in METHODS and isinstance(operation, dict):
                yield path, method, operation


def test_no_operation_carries_an_enterprise_capability(documents):
    carrying = [
        operation.get("operationId")
        for document in documents.values()
        for _, _, operation in _operations(document)
        if "x-kroker-capability" in operation
    ]
    assert carrying == [], f"operations with x-kroker-capability: {carrying}"


def test_the_shared_not_found_names_the_capability_case():
    responses = yaml.safe_load(
        (ROOT / "api" / "control-plane" / "components" / "responses.yaml").read_text(
            encoding="utf-8"
        )
    )
    descriptions = [
        str(response.get("description", ""))
        for response in responses.values()
        if isinstance(response, dict)
    ]
    assert NOT_FOUND in descriptions


def test_no_operation_changes_or_deletes_an_audit_entry(documents):
    """Entries are appended (the ingest worker's POST), never changed or removed."""
    for plane, document in documents.items():
        for path, method, _ in _operations(document):
            if "audit" in path:
                assert method in {"get", "post"}, f"{plane}: {method} {path} changes an audit entry"


def test_the_control_plane_audit_domain_offers_a_read_only(documents):
    """The audit domain of the control plane is read-only: `audit_listEntries` and nothing else."""
    listed = [
        operation.get("operationId")
        for path, _, operation in _operations(documents["control-plane"])
        if "audit" in path
    ]
    assert listed == ["audit_listEntries"]


def test_only_the_ingest_plane_appends_to_the_audit_log(documents):
    appends = [
        (plane, operation.get("operationId"))
        for plane, document in documents.items()
        for path, method, operation in _operations(document)
        if "audit" in path and method == "post"
    ]
    assert appends == [("ingest", "hints_postAudit")]


def test_no_gateway_tool_reads_the_audit_log(gateway):
    _, tools = gateway
    assert not [name for name in tools if "audit" in name]


def test_no_tool_held_by_a_role_writes_the_system_zone(gateway):
    roles, tools = gateway
    held = {tool for role in roles["roles"].values() for tool in role.get("tools", [])}
    assert held <= set(tools), f"roles hold tools with no file: {sorted(held - set(tools))}"
    system = sorted(name for name in held if tools[name].get("x-kroker-zone") == "system")
    assert system == [], f"held tools that write the system zone: {system}"


# --- QA-2 chaos pass (Q205): capability markers at any depth, audit surface, gateway zone ---

_AUDIT_LOG_REACH = re.compile(r"audit[\s_.\-]*(?:log|entr|trail)|\baudit[_.]", re.IGNORECASE)


def _resolved(document: dict[str, Any], node: Any) -> Any:
    """Follow `$ref` pointers in the bundled document; a broken chain raises, it is not skipped."""
    for _ in range(12):
        if not (isinstance(node, dict) and "$ref" in node):
            return node
        pointer = node["$ref"]
        node = document
        for token in pointer.lstrip("#/").split("/"):
            node = node[token.replace("~1", "/").replace("~0", "~")]
    raise AssertionError("$ref chain deeper than 12")


def _capability_gaps(document: dict[str, Any]) -> list[str]:
    """An Enterprise operation must answer the shared not-found wording on its 404 (AS-ID-16)."""
    gaps = []
    for _, _, operation in _operations(document):
        if "x-kroker-capability" not in operation:
            continue
        response = _resolved(document, (operation.get("responses") or {}).get("404"))
        described = response.get("description") if isinstance(response, dict) else None
        if described != NOT_FOUND:
            gaps.append(f"{operation.get('operationId')}: 404 is {described!r}")
    return gaps


def _audit_surfaces(documents: dict[str, dict[str, Any]]) -> list[tuple[str, str, str, str]]:
    found = []
    for plane, document in documents.items():
        for path, method, operation in _operations(document):
            op_id = str(operation.get("operationId", ""))
            if "audit" in path.lower() or "audit" in op_id.lower():
                found.append((plane, method, path, op_id))
    return sorted(found)


def _audit_edits(surfaces: list[tuple[str, str, str, str]]) -> list[str]:
    """Reads are GET; the one append is a POST to the bare collection. Anything else edits or
    deletes an entry (AS-ID-21): a PUT, PATCH or DELETE, or a POST that names an entry by id."""
    return [
        f"{plane} {method} {path} ({op_id})"
        for plane, method, path, op_id in surfaces
        if method not in {"get", "post"} or (method == "post" and "{" in path)
    ]


def _audit_reach(tool: dict[str, Any]) -> list[str]:
    return [m.group(0) for m in _AUDIT_LOG_REACH.finditer(json.dumps(tool, ensure_ascii=False))]


def _unwritable_write_spaces(roles: dict[str, Any]) -> list[str]:
    spaces = roles["brain_spaces"]
    bad = []
    for role, body in roles["roles"].items():
        for space in body.get("brain_write_spaces", []):
            info = spaces.get(space)
            if info is None or not info.get("agent_writable") or info.get("protected"):
                bad.append(f"{role}:{space}")
    return bad


def _held_not_agent(roles: dict[str, Any], tools: dict[str, dict[str, Any]]) -> list[str]:
    """A held tool whose zone is anything but `agent`: `system`, or no zone declared at all."""
    held = {name for role in roles["roles"].values() for name in role.get("tools", [])}
    return sorted(name for name in held if tools.get(name, {}).get("x-kroker-zone") != "agent")


def test_no_capability_marker_hides_at_any_depth(documents):  # clause: Q205-CAP-1
    """The marker may sit on an operation, a path item or a response. Zero may be found anywhere."""

    def walk(node: Any, trail: str) -> Iterator[str]:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "x-kroker-capability":
                    yield trail
                yield from walk(value, f"{trail}/{key}")
        elif isinstance(node, list):
            for index, value in enumerate(node):
                yield from walk(value, f"{trail}/{index}")

    found = {plane: list(walk(document, plane)) for plane, document in documents.items()}
    assert {k: v for k, v in found.items() if v} == {}, f"capability markers: {found}"


def test_a_capability_operation_needs_the_shared_not_found_on_its_404():  # clause: Q205-CAP-2
    """Positive and negative control for the AS-ID-16 gate, on synthetic documents."""

    def document(responses: dict[str, Any]) -> dict[str, Any]:
        operation = {
            "operationId": "flagged_op",
            "x-kroker-capability": "identity",
            "responses": responses,
        }
        return {
            "paths": {"/flagged": {"get": operation}},
            "components": {"responses": {"NotFound": {"description": NOT_FOUND}}},
        }

    shared = {"404": {"$ref": "#/components/responses/NotFound"}}
    assert _capability_gaps(document(shared)) == []
    own_wording = {"404": {"description": "Not found."}}
    assert _capability_gaps(document(own_wording)) == [f"flagged_op: 404 is {'Not found.'!r}"]
    assert _capability_gaps(document({"200": {"description": "ok"}})) == ["flagged_op: 404 is None"]


def test_the_real_contract_has_no_capability_gap(documents):  # clause: Q205-CAP-3
    for plane, document in documents.items():
        assert _capability_gaps(document) == [], f"{plane} has a capability gap"


def test_the_shared_not_found_wording_appears_once_and_verbatim():  # clause: Q205-NF-1
    responses = yaml.safe_load(
        (ROOT / "api" / "control-plane" / "components" / "responses.yaml").read_text(
            encoding="utf-8"
        )
    )
    mentions = [
        str(response.get("description", ""))
        for response in responses.values()
        if isinstance(response, dict)
        and "x-kroker-capability" in str(response.get("description", ""))
    ]
    assert mentions == [NOT_FOUND], f"capability wording drifted: {mentions}"


def test_the_audit_surface_is_exactly_the_read_and_the_one_append(
    documents,
):  # clause: Q205-AUDIT-1
    """Pinned across the planes: the audit domain answers one GET and one POST, and nothing else."""
    assert _audit_surfaces(documents) == [
        ("control-plane", "get", "/audit", "audit_listEntries"),
        ("ingest", "post", "/audit", "hints_postAudit"),
    ]


def test_no_audit_operation_edits_or_deletes_an_entry(documents):  # clause: Q205-AUDIT-2
    """AS-ID-21 in every plane; positive and negative controls on synthetic surfaces."""
    assert _audit_edits(_audit_surfaces(documents)) == []
    assert _audit_edits([("control-plane", "put", "/audit/{entry_id}", "x")]) != []
    assert _audit_edits([("ingest", "post", "/audit/{entry_id}", "y")]) != []
    assert _audit_edits([("ingest", "post", "/audit", "z")]) == []


def test_no_gateway_tool_describes_reaching_the_audit_log(gateway):  # clause: Q205-AUDIT-3
    _, tools = gateway
    reaching = {name: _audit_reach(tool) for name, tool in tools.items() if _audit_reach(tool)}
    assert reaching == {}, f"gateway tools that reach the audit log: {reaching}"
    assert _audit_reach({"description": "Reads the audit log."}) == ["audit log"]
    assert _audit_reach({"x-kroker-roles": ["auditor"]}) == []


def test_no_gateway_permission_names_the_audit_domain(gateway):  # clause: Q205-AUDIT-4
    _, tools = gateway
    named = {
        name: tool.get("x-kroker-permission")
        for name, tool in tools.items()
        if "audit" in str(tool.get("x-kroker-permission", "")).lower()
    }
    assert named == {}, f"permissions naming the audit domain: {named}"


def test_every_gateway_tool_declares_the_agent_zone_explicitly(gateway):  # clause: Q205-GW-1
    _, tools = gateway
    zones = {name: tool.get("x-kroker-zone") for name, tool in tools.items()}
    assert {name: zone for name, zone in zones.items() if zone != "agent"} == {}


def test_no_role_writes_a_space_the_table_leaves_protected_or_unknown(gateway):  # clause: Q205-GW-2
    roles, _ = gateway
    assert _unwritable_write_spaces(roles) == []
    synthetic = {
        "brain_spaces": {"decisions": {"protected": True, "agent_writable": False}},
        "roles": {"coordinator": {"tools": [], "brain_write_spaces": ["decisions"]}},
    }
    assert _unwritable_write_spaces(synthetic) == ["coordinator:decisions"]


def test_no_held_tool_is_outside_the_agent_zone(gateway):  # clause: Q205-GW-3
    roles, tools = gateway
    assert _held_not_agent(roles, tools) == []
    roles_held = {"roles": {"researcher": {"tools": ["system.write", "no.zone", "fine"]}}}
    tools_held = {
        "system.write": {"x-kroker-zone": "system"},
        "no.zone": {},
        "fine": {"x-kroker-zone": "agent"},
        "unheld.system": {"x-kroker-zone": "system"},
    }
    assert _held_not_agent(roles_held, tools_held) == ["no.zone", "system.write"]


def test_as_id_16(documents):  # clause: AS-ID-16
    """AS-ID-16, the scenario the map names: zero Enterprise capability operations are frozen in P7,
    and none hides at any depth."""
    test_no_operation_carries_an_enterprise_capability(documents)
    test_no_capability_marker_hides_at_any_depth(documents)


def test_as_id_21(documents, gateway):  # clause: AS-ID-21
    """AS-ID-21, the scenario the map names: no operation changes or deletes an audit entry, the
    audit domain is read-only, and no gateway tool reaches the log."""
    test_no_operation_changes_or_deletes_an_audit_entry(documents)
    test_the_control_plane_audit_domain_offers_a_read_only(documents)
    test_only_the_ingest_plane_appends_to_the_audit_log(documents)
    test_no_gateway_tool_reads_the_audit_log(gateway)


def test_as_gw_06(gateway):  # clause: AS-GW-06
    """AS-GW-06, the scenario the map names: no tool any role holds writes the system zone."""
    test_no_tool_held_by_a_role_writes_the_system_zone(gateway)
