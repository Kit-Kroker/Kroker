"""027 T426: what the graph publishes for the artifact chips (FR-RD-001, AS-RD-01).

Gate finalize (graph_nodes/gate.py) hands the board an ArtifactMeta: an approval by a human names
its reviewer (or "human") and its decision time; an approval by policy records the gate's
confidence as soft_score; a rejection carries no approval field. The four new publishes (codebase
map, research brief, pull request, report) sit behind workflow.patched("artifact-chips") so that
histories from before replay unchanged, and the report publish is best-effort. The publish sites
are found by AST, the gate rows run the real gate_node against a fake host.
"""

from __future__ import annotations

import ast
import asyncio
import inspect
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from sdlc.core.models import GateDecision, GateOutcome, PipelineConfig
from sdlc.graph import NODE_TYPES, validate
from sdlc.graph.router import Activation
from sdlc.workflows.board_host import BoardHost
from sdlc.workflows.graph_catalog import SHIPPED
from sdlc.workflows.graph_nodes import gate as gate_module
from sdlc.workflows.graph_nodes.base import NodeContext, RunFacts, StoredPayload
from tests.fakes.canned import ARCH, PLAN, greenfield_idea
from tests.graph.fixtures.registries import roles


def _meta(**fields):
    """An ArtifactMeta, imported here so a missing model fails its row, not the whole module."""
    from sdlc.board.models import ArtifactMeta

    return ArtifactMeta(**fields)


WHEN = datetime(2026, 12, 31, 8, 0, tzinfo=UTC)
SDLC = Path(__file__).resolve().parents[2] / "src" / "sdlc"
NEW_KINDS = {
    "codebase_map": "Codebase map",
    "research_brief": "Research brief",
    "pull_request": "Pull request",
    "report": "Report",
}
PATCH = "artifact-chips"


class Recorder:
    """The context the gate asks; it answers the one decision the row names."""

    def __init__(self, decision: GateDecision):
        self.decision = decision

    async def gate(self, name, settings, **kw):
        return self.decision


class Host:
    def __init__(self):
        self.published: list[tuple[str, bool]] = []
        self.metas: list[Any] = []
        self._plan_version = None

    async def _calibration_verdict(self, cfg, gate, author_model):
        return "verdict"

    async def _board_publish(self, cfg, key, content_json, *, approved=True, meta=None):
        self.published.append((key, approved))
        self.metas.append(meta)
        return 11


def _decision(outcome: GateOutcome, **fields: Any) -> GateDecision:
    return GateDecision(gate="architecture", round=1, outcome=outcome, guidance="g", **fields)


def _nc(gate_id: str, producer: str, artifact, rec: Recorder, host: Host):
    graph = SHIPPED["default"]
    node = next(n for n in graph.nodes if n.id == gate_id)
    payloads = {
        f"{producer}#1.x": StoredPayload(
            model=artifact, producer=f"{producer}#1", author_model="m-author"
        )
    }
    nc = NodeContext(
        ctx=rec,
        host=host,
        facts=RunFacts(
            idea=greenfield_idea(), repo_path="/r", run_id="wf", seeded=None, memory_watermark=None
        ),
        node=node,
        spec=NODE_TYPES[node.type],
        topology=validate(graph, roles=roles()).topology,
        payloads=payloads,
        carries={producer: {"prep": "PREP"}},
    )
    return nc, f"{producer}#1.x"


def _act(gate_id: str, ref: str) -> Activation:
    return Activation(
        activation_id=f"{gate_id}#1", node_id=gate_id, round=1, inputs={"artifact": ref},
        unavailable_ports={},
    )  # fmt: skip


@pytest.fixture
def finishes(monkeypatch):
    def make(board_key, sets_plan_version):
        async def fin(ctx, prep, *, cfg, artifact, gate):
            return None

        return gate_module.GateFinish(
            finish=fin, board_key=board_key, sets_plan_version=sets_plan_version
        )

    monkeypatch.setattr(
        gate_module,
        "GATE_FINISH",
        {"gate.architecture": make("architecture", False), "gate.plan": make("plan", True)},
    )
    monkeypatch.setattr(
        gate_module,
        "auto_decision_for",
        lambda name, cfg, confidence, calibration, verdict: "AUTO",
    )


def _publish(gate_id: str, producer: str, artifact, decision: GateDecision) -> Host:
    rec, host = Recorder(decision), Host()
    nc, ref = _nc(gate_id, producer, artifact, rec, host)
    out = asyncio.run(
        gate_module.gate_node(nc, _act(gate_id, ref), PipelineConfig())
    )  # fmt: skip
    asyncio.run(out.finalize())
    return host


def test_g00_board_publish_takes_the_meta_keyword_defaulting_to_none():
    params = inspect.signature(BoardHost._board_publish).parameters
    assert "meta" in params, list(params)
    assert params["meta"].default is None
    assert params["approved"].default is True


def test_g01_a_human_approval_names_the_reviewer_and_the_decision_time(finishes):
    host = _publish(
        "architecture", "architect", ARCH,
        _decision(GateOutcome.APPROVE, decided_by="human", reviewer="Ann Martin", decided_at=WHEN),
    )  # fmt: skip
    assert host.published == [("architecture", True)]
    assert host.metas == [
        _meta(kind="Spec", title=greenfield_idea().title, approved_by="Ann Martin",
                     decided_at=WHEN)
    ]  # fmt: skip


def test_g02_a_human_approval_with_no_reviewer_is_approved_by_human(finishes):
    host = _publish(
        "architecture", "architect", ARCH,
        _decision(GateOutcome.APPROVE, decided_by="human", decided_at=WHEN),
    )  # fmt: skip
    meta = host.metas[0]
    assert meta is not None
    assert (meta.approved_by, meta.decided_at, meta.soft_score) == ("human", WHEN, None)


def test_g03_a_policy_approval_records_the_gates_confidence_as_its_soft_score(finishes):
    artifact = ARCH.model_copy(update={"confidence": 0.91})
    host = _publish(
        "architecture", "architect", artifact,
        _decision(GateOutcome.APPROVE, decided_by="policy", decided_at=WHEN),
    )  # fmt: skip
    meta = host.metas[0]
    assert meta is not None
    assert (meta.soft_score, meta.decided_at, meta.approved_by) == (0.91, WHEN, None)


def test_g04_a_rejection_carries_no_approval_field(finishes):
    host = _publish(
        "architecture", "architect", ARCH,
        _decision(GateOutcome.REJECT, decided_by="human", reviewer="Ann Martin", decided_at=WHEN),
    )  # fmt: skip
    assert host.published == [("architecture", False)]
    meta = host.metas[0]
    assert meta is not None
    assert meta.kind == "Spec"
    assert (meta.approved_by, meta.soft_score, meta.decided_at) == (None, None, None)


def test_g05_the_plan_gate_publish_is_kind_plan(finishes):
    host = _publish(
        "plan", "plan_check", PLAN,
        _decision(GateOutcome.APPROVE, decided_by="human", reviewer="Ann Martin", decided_at=WHEN),
    )  # fmt: skip
    assert host.published == [("plan", True)]
    meta = host.metas[0]
    assert meta is not None and meta.kind == "Plan"


# --- the four new publish sites, found by AST -----------------------------------------------------


def _callee(node: ast.Call) -> str | None:
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    if isinstance(node.func, ast.Name):
        return node.func.id
    return None


def _sites() -> list[tuple[Path, ast.Call, dict[ast.AST, ast.AST]]]:
    """Each _board_publish call under src/sdlc whose key is one of the new keys, with its
    parent map (so a row can see the statements that enclose the call)."""
    found = []
    for path in sorted(SDLC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and _callee(node) == "_board_publish"):
                continue
            key = node.args[1] if len(node.args) > 1 else None
            if isinstance(key, ast.Constant) and key.value in NEW_KINDS:
                found.append((path, node, parents))
    return found


def _ancestors(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> list[ast.AST]:
    chain: list[ast.AST] = []
    while node in parents:
        node = parents[node]
        chain.append(node)
    return chain


def test_g06_every_new_key_is_published_by_the_graph():
    keys = {node.args[1].value for _, node, _ in _sites()}
    assert keys == set(NEW_KINDS), sorted(keys)


def test_g07_each_new_publish_sits_behind_the_artifact_chips_patch():
    assert len(_sites()) == len(NEW_KINDS), [str(s[0]) for s in _sites()]
    for _path, node, parents in _sites():
        key = node.args[1].value
        guards = [
            ast.unparse(ancestor.test)
            for ancestor in _ancestors(node, parents)
            if isinstance(ancestor, ast.If)
        ]
        assert any(PATCH in guard for guard in guards), (key, guards)


def test_g08_each_new_publish_names_its_kind_in_its_meta():
    kinds = {}
    for _path, node, _parents in _sites():
        key = node.args[1].value
        meta = next(kw.value for kw in node.keywords if kw.arg == "meta")
        assert isinstance(meta, ast.Call), (key, ast.unparse(meta))
        assert _callee(meta) == "ArtifactMeta", (key, ast.unparse(meta))
        kind = next(kw.value for kw in meta.keywords if kw.arg == "kind")
        assert isinstance(kind, ast.Constant), (key, ast.unparse(kind))
        kinds[key] = kind.value
    assert kinds == NEW_KINDS


def test_g09_the_report_publish_is_best_effort_inside_a_try_that_catches():
    (report,) = [site for site in _sites() if site[1].args[1].value == "report"]
    _path, node, parents = report
    tries = [anc for anc in _ancestors(node, parents) if isinstance(anc, ast.Try)]
    assert tries, "the report publish is not inside a try"
    guarded = [
        anc for anc in tries
        if any(node is inner for stmt in anc.body for inner in ast.walk(stmt))
        and anc.handlers
    ]  # fmt: skip
    assert guarded, "the report publish is in a try with no handler"


def test_g10_the_pull_request_publish_carries_its_url_title_and_body_as_json():
    (pull,) = [site for site in _sites() if site[1].args[1].value == "pull_request"]
    _path, node, _parents = pull
    content = node.args[2]
    text = ast.unparse(content)
    for field in ("url", "title", "body"):
        assert field in text, (field, text)
