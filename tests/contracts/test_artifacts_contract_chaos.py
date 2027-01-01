"""027 T426 (CR-P3-13) chaos, static: the artifacts contract, its data columns, the engine's patch
gate and the report's best-effort publish. Fast tier, no database.

Contract: .workspace/tmp/be4/t426/contract.md. Rows:
- a: the three operations (api/data-plane/paths/artifacts.yaml) are declared and served, and the
  pending list and the gateway router agree with that; a02 pins the kind filter's chip as
  `Codebase map` with one space (CR-P3-15 §2; it was three spaces before);
- m: migration versions/data/0002_artifact_meta.sql and docs/data-model/data.sql add five nullable
  columns to system.board_artifact_version, and data 0001 stays frozen;
- p: ArtifactMeta and PublishArtifactInput.meta exist, with None defaults;
- g: every new publish sits behind workflow.patched("artifact-chips"), and the existing publishes
  do not (old histories replay).

A row that checks for a file or a name that does not exist yet fails with that reason. The rows
that pass today pin what must keep holding.
"""

from __future__ import annotations

import ast
import inspect
import re
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
API = REPO / "api" / "data-plane"
PATCH = "artifact-chips"
NEW_KEYS = ("codebase_map", "research_brief", "pull_request", "report")
COLUMNS = {
    "title": "text",
    "kind": "text",
    "approved_by": "text",
    "soft_score": "double precision",
    "decided_at": "timestamptz",
}
OPERATIONS = ("artifacts_listArtifacts", "artifacts_getArtifact", "artifacts_getArtifactContent")


def _operations() -> dict[str, dict]:
    found: dict[str, dict] = {}
    text = (API / "paths" / "artifacts.yaml").read_text(encoding="utf-8")
    for match in re.finditer(r"operationId: (\w+)", text):
        found[match.group(1)] = {}
    return found


def _source_files() -> list[Path]:
    return sorted(SRC.rglob("*.py"))


def _parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def _patched_in(node: ast.AST) -> bool:
    """Whether the node is a call of workflow.patched("artifact-chips") itself."""
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "patched"
        and bool(node.args)
        and isinstance(node.args[0], ast.Constant)
        and node.args[0].value == PATCH
    )


def _gated(call: ast.Call, parents: dict[ast.AST, ast.AST]) -> bool:
    """Whether the call sits inside the body of an `if` whose test is the patch gate."""
    node: ast.AST = call
    while node in parents:
        parent = parents[node]
        if isinstance(parent, ast.If) and any(_patched_in(n) for n in ast.walk(parent.test)):
            return True
        node = parent
    return False


def _publish_sites() -> list[tuple[Path, ast.Call, str, dict]]:
    """Every `_board_publish(cfg, "<key>", ...)` call under src/sdlc, with its file, its key
    literal, and the parent map of THAT file's tree: a node is found only in its own tree."""
    sites = []
    for path in _source_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parents = _parents(tree)
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "_board_publish"
                and len(node.args) >= 2
                and isinstance(node.args[1], ast.Constant)
                and isinstance(node.args[1].value, str)
            ):
                sites.append((path, node, node.args[1].value, parents))
    return sites


# --- a: the operations ---------------------------------------------------------------------------


def test_a01_the_three_operations_are_declared_on_the_data_plane_with_the_gateway_scheme():
    found = _operations()
    assert set(OPERATIONS) <= set(found), sorted(found)  # precondition: the contract is there
    text = (API / "paths" / "artifacts.yaml").read_text(encoding="utf-8")
    assert text.count("x-kroker-permission: project.read") == 3
    assert text.count("- gatewayJwt: []") == 3


def test_a02_the_kind_filter_spells_the_codebase_map_chip_with_one_space():
    text = (API / "paths" / "artifacts.yaml").read_text(encoding="utf-8")
    enums = [line for line in text.splitlines() if "enum: [" in line]
    assert any("Codebase map" in line for line in enums), (
        enums
    )  # CR-P3-15 §2: the chip is spelled with one space, as FR-RD-001 says
    assert all("Codebase   map" not in line for line in enums), enums


def test_a03_the_three_artifacts_operations_leave_the_pending_list():
    pending = yaml.safe_load(
        (REPO / "tests" / "conformance" / "pending_operations.yaml").read_text(encoding="utf-8")
    )
    names = pending if isinstance(pending, list) else pending.get("operations", pending)
    still = [op for op in OPERATIONS if op in str(names)]
    assert not still, f"still pending: {still}"


def test_a04_the_gateway_router_registers_the_artifact_routes():
    text = (SRC / "kroker_gateway" / "urls.py").read_text(encoding="utf-8")
    assert "BoardProjects" in text  # precondition: the router is there
    assert "artifacts" in text, "no artifacts route in kroker_gateway/urls.py"


def test_a05_the_artifact_routes_use_gateway_auth_and_the_module_authorizes_each_read():
    path = SRC / "kroker_gateway" / "artifacts.py"
    assert path.exists(), "kroker_gateway/artifacts.py does not exist"
    text = path.read_text(encoding="utf-8")
    for operation in OPERATIONS:
        assert f'"{operation}"' in text, f"artifacts.py does not authorize {operation}"
    assert "authorize(" in text
    # the three controllers in api.py carry the gateway's scheme, as every data-plane route does
    api = ast.parse((SRC / "kroker_gateway" / "api.py").read_text(encoding="utf-8"))
    controllers = {node.name: node for node in api.body if isinstance(node, ast.ClassDef)}
    for name in ("ArtifactsRoute", "ArtifactRoute", "ArtifactContentRoute"):
        assert name in controllers, f"api.py has no {name}"
        assigned = [
            ast.unparse(stmt.value)
            for stmt in controllers[name].body
            if isinstance(stmt, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "auth" for t in stmt.targets)
        ]
        assert assigned == ["[GatewayAuth()]"], (name, assigned)


# --- m: the migration and the data model ---------------------------------------------------------


def test_m01_the_frozen_data_zero_one_has_no_artifact_meta_columns():
    text = (
        REPO / "src" / "kroker_migrate" / "versions" / "data" / "0001_frozen_ddl.sql"
    ).read_text(encoding="utf-8")
    start = text.index("CREATE TABLE system.board_artifact_version")  # precondition
    block = text[start : text.index(");", start)]
    for column, sql_type in COLUMNS.items():
        assert not re.search(rf"\b{column}\s+{sql_type}\b", block), column


def test_m02_migration_zero_two_adds_the_five_nullable_columns():
    path = REPO / "src" / "kroker_migrate" / "versions" / "data" / "0002_artifact_meta.sql"
    assert path.exists(), "versions/data/0002_artifact_meta.sql does not exist"
    text = path.read_text(encoding="utf-8")
    for column, sql_type in COLUMNS.items():
        assert re.search(
            rf"ADD COLUMN\s+(IF NOT EXISTS\s+)?{column}\s+{sql_type}\s*(,|;)", text, re.I
        ), column
        assert not re.search(rf"{column}\s+{sql_type}\s+NOT NULL", text, re.I), column


def test_m03_migration_zero_two_ends_at_its_semicolon_with_no_trailing_comment():
    path = REPO / "src" / "kroker_migrate" / "versions" / "data" / "0002_artifact_meta.sql"
    assert path.exists(), "versions/data/0002_artifact_meta.sql does not exist"
    last = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()][-1]
    assert last.rstrip().endswith(";") and "--" not in last, last


def test_m04_the_data_model_document_declares_the_five_columns_nullable():
    text = (REPO / "docs" / "data-model" / "data.sql").read_text(encoding="utf-8")
    block = text[text.index("CREATE TABLE system.board_artifact_version") :]
    block = block[: block.index(");")]
    for column, sql_type in COLUMNS.items():
        assert re.search(rf"\b{column}\s+{sql_type}\b", block), column
        assert not re.search(rf"\b{column}\s+{sql_type}\s+NOT NULL", block), column


# --- p: the engine's model ------------------------------------------------------------------------


def test_p01_artifact_meta_has_the_contract_fields_and_none_defaults():
    from sdlc.board import activities

    meta = getattr(activities, "ArtifactMeta", None)
    assert meta is not None, "no ArtifactMeta in sdlc.board.activities"
    fields = meta.model_fields
    assert set(fields) == {"kind", "title", "approved_by", "soft_score", "decided_at"}, set(fields)
    assert fields["approved_by"].default is None and fields["soft_score"].default is None
    assert fields["decided_at"].default is None


def test_p02_publish_artifact_input_takes_meta_defaulting_to_none():
    from sdlc.board.activities import PublishArtifactInput

    assert PublishArtifactInput.model_fields["meta"].default is None


def test_p03_the_board_store_publish_takes_meta_as_a_keyword():
    from sdlc.board import store

    parameters = inspect.signature(store.BoardStore.publish_artifact_version).parameters
    assert "meta" in parameters, "BoardStore.publish_artifact_version has no meta parameter"
    assert parameters["meta"].default is None


# --- g: the patch gate and the publish sites ------------------------------------------------------


def test_g01_the_four_new_publish_sites_exist_with_their_keys():
    keys = {key for _, _, key, _ in _publish_sites()}
    assert "requirements" in keys  # precondition: the existing literal site is found
    missing = [key for key in NEW_KEYS if key not in keys]
    assert not missing, f"no publish of {missing} in src/sdlc"


def test_g02_every_new_publish_is_behind_the_artifact_chips_patch():
    new = [
        (path, call, key, parents)
        for path, call, key, parents in _publish_sites()
        if key in NEW_KEYS
    ]
    assert len(new) == 4, [key for _, _, key, _ in new]  # precondition: all four are found
    for path, call, key, parents in new:
        assert _gated(call, parents), f"{key} in {path.relative_to(REPO)} is not gated on {PATCH}"


def test_g03_the_existing_publishes_are_not_behind_the_patch():
    old = [(p, c, k, parents) for p, c, k, parents in _publish_sites() if k == "requirements"]
    assert old, "the existing requirements publish is not found"  # precondition
    for _path, call, key, parents in old:
        assert not _gated(call, parents), f"{key} is gated: old histories would not replay it"


def test_g04_the_patch_id_is_checked_at_exactly_the_four_new_publish_sites():
    gates = []
    for path in _source_files():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if _patched_in(node):
                gates.append(path.relative_to(REPO).as_posix())
    assert len(gates) == 4, (
        gates
    )  # four publishes: two in precode, one in postplan, one in run_host
    assert {g.rsplit("/", 1)[-1] for g in gates} == {"precode.py", "postplan.py", "run_host.py"}, (
        gates
    )


def test_g05_the_gate_finalize_publish_keeps_its_call_shape():
    text = (SRC / "sdlc" / "workflows" / "graph_nodes" / "gate.py").read_text(encoding="utf-8")
    assert "approved=decision.approved" in text  # old histories: the call stays as it was


@pytest.mark.parametrize("name", ["approved_by", "decided_at", "soft_score"])
def test_g06_the_gate_finalize_fills_the_approval_fields(name):
    text = (SRC / "sdlc" / "workflows" / "graph_nodes" / "gate.py").read_text(encoding="utf-8")
    assert name in text, f"gate.py never sets {name}"
