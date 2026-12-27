"""C7: the gate paths consult the ledger before honouring a confidence.

This is audit row 8's fix at the two call sites. The tests are source-level
where they pin wiring and behavioural where they pin the decision, because
the decision itself is already covered by test_calibration_decision.py.
"""

import asyncio
import pathlib
from typing import Any

from sdlc.calibration.models import CalibrationVerdict
from sdlc.core.models import GateConfig, GatePolicy, PipelineConfig
from sdlc.workflows import role_host

ROLE_HOST = pathlib.Path("src/sdlc/workflows/role_host.py")
MERGE = pathlib.Path("src/sdlc/stages/merge/step.py")


def test_the_rule_has_exactly_one_home():
    """Before C7 this rule existed twice, logically identical. Plumbing a new
    conjunct through two copies is how they drift apart again."""
    assert "def auto_decision_for(" not in ROLE_HOST.read_text(encoding="utf-8")
    assert "def _auto_decision_for(" not in ROLE_HOST.read_text(encoding="utf-8")
    assert "def _auto_decision_for(" not in MERGE.read_text(encoding="utf-8")


def test_both_call_sites_import_the_shared_rule():
    for path in (ROLE_HOST, MERGE):
        src = path.read_text(encoding="utf-8")
        assert "auto_decision_for" in src, path
        assert "calibration" in src, path


def test_revisable_stage_conditions_the_lookup_on_soft_with_confidence():
    """SG-4: HARD, OFF and None-confidence rounds must not pay for an
    activity call, and must not gain a dependency on the ledger being up."""
    src = ROLE_HOST.read_text(encoding="utf-8")
    idx = src.find("async def _revisable_stage")
    assert idx != -1
    body = src[idx:]
    assert "confidence is not None" in body
    assert "GatePolicy.SOFT" in body


def test_revisable_stage_still_passes_the_auto_decision_into_the_gate():
    src = ROLE_HOST.read_text(encoding="utf-8")
    assert "auto_decision=auto" in src


def test_no_gate_name_is_special_cased():
    """SG-3, ruling OQ2. Merge stops auto-approving because it is never
    labelled, not because the code knows its name."""
    for path in (ROLE_HOST, MERGE, pathlib.Path("src/sdlc/calibration/decision.py")):
        src = path.read_text(encoding="utf-8")
        assert '== "merge"' not in src, path


def test_a_lookup_failure_degrades_to_insufficient_not_an_exception():
    src = ROLE_HOST.read_text(encoding="utf-8")
    idx = src.find("_calibration_verdict")
    assert idx != -1
    assert "INSUFFICIENT" in src[idx : idx + 900]
    assert "except Exception" in src[idx : idx + 900]


# ---------------------------------------------------------------------------
# 020 T006 (plan T013, R-7, C2): pin the LIVE gate path. _revisable_stage is
# the topology's old home and dies with the step() composites this round, so
# these tests read the graph node that replaces it.
# ---------------------------------------------------------------------------

GATE_NODE = pathlib.Path("src/sdlc/workflows/graph_nodes/gate.py")


def _gate_node_body() -> str:
    src = GATE_NODE.read_text(encoding="utf-8")
    idx = src.find("async def gate_node(")
    assert idx != -1, "gate.py no longer defines gate_node"
    return src[idx:]


def test_gate_node_takes_the_author_from_the_stored_payload():
    """C2/C7: the author is the producer's resolved model, carried on the
    stored payload. Reading it from the gate name would be the stage-key trap
    (resolve_role_model is keyed by role, not by gate)."""
    assert "author = stored.author_model or" in _gate_node_body()


def test_gate_node_plumbs_author_model_into_both_gate_calls():
    """The in-loop call (revise available) and the final-round call (revise
    unavailable) both hand the author to ctx.gate, so the decision row records
    who authored the artifact on either path."""
    body = _gate_node_body()
    calls = body.split("nc.ctx.gate(")[1:]
    assert len(calls) == 2, "expected one in-loop and one final ctx.gate call"
    for call in calls:
        args = call[: call.index("\n        )")]
        assert "author_model=author" in args


def test_only_the_in_loop_gate_call_carries_auto_decision_and_confidence():
    """The in-loop call (revise available) hands the calibration-conditioned
    auto decision and the confidence to ctx.gate; the final-round call reads
    nothing and passes neither (the docstring's 'final round reads nothing')."""
    body = _gate_node_body()
    in_loop, final = (call[: call.index("\n        )")] for call in body.split("nc.ctx.gate(")[1:])
    assert "auto_decision=auto" in in_loop
    assert "confidence=confidence" in in_loop
    assert "auto_decision=" not in final
    assert "confidence=" not in final


def test_gate_node_consults_calibration_through_the_host_then_the_shared_rule():
    """Pins the consult path: the host lookup (which owns the C7 INSUFFICIENT
    fallback) feeds the one shared rule.

    Note on the brief: it named a `judge_error` argument. No symbol called
    judge_error exists anywhere in src/, so nothing here asserts on it. The
    judge-failure degradation is the lookup's `except Exception -> INSUFFICIENT`,
    pinned in test_calibration_lookup_failure_is_insufficient_on_the_live_path
    below.
    """
    body = _gate_node_body()
    consult = "await nc.host._calibration_verdict(cfg, name, author)"
    rule = "auto_decision_for(name, cfg, confidence, calibration, verdict)"
    assert consult in body
    assert rule in body
    assert body.index(consult) < body.index(rule)


def test_calibration_lookup_failure_is_insufficient_on_the_live_path():
    """The live path's consult degrades to INSUFFICIENT on any lookup failure,
    never an exception, so a ledger outage cannot fail the run."""
    src = pathlib.Path("src/sdlc/workflows/role_host.py").read_text(encoding="utf-8")
    idx = src.find("async def _calibration_verdict(")
    assert idx != -1
    window = src[idx : idx + 900]
    assert "except Exception" in window
    assert "return INSUFFICIENT" in window


# ---------------------------------------------------------------------------
# ADR-24 (FR-301): the deterministic conjunct's wiring at the three call
# sites -- provider lookup by gate name, never a gate-name branch.
# ---------------------------------------------------------------------------


def test_gate_node_computes_the_verdict_from_the_provider_registry():
    """The lookup is by gate name through GATE_PROVIDERS (subscript: an
    unknown gate resolves to the vacuous provider), it runs inside the SOFT
    predicate block, and it feeds the shared rule. FR-301 Task 3: the
    requirements doc rides the artifact producer's carry -- plan_check
    stashes it on its ok port -- so coverage runs for real on graphs that
    wire the requirements_doc edge and stays vacuous for a planner-fed
    gate (old pinned graphs: no stash, None by construction)."""
    body = _gate_node_body()
    lookup = "verdict = GATE_PROVIDERS[name](artifact, requirements)"
    assert lookup in body
    assert body.index(lookup) < body.index("auto_decision_for(")
    assert 'requirements = nc.carry(producer_node).get("requirements_doc")' in body


def test_revisable_stage_computes_the_verdict_from_the_provider_registry():
    src = ROLE_HOST.read_text(encoding="utf-8")
    idx = src.find("async def _revisable_stage")
    assert idx != -1
    body = src[idx : idx + 2400]
    assert "verdict = GATE_PROVIDERS[name](artifact, None)" in body
    assert body.index("GATE_PROVIDERS[name]") < body.index("auto_decision_for(")


def test_merge_soft_path_hands_the_rule_a_clean_verdict_by_construction():
    """5d runs only after the DeterministicQualityGate passed clean, so the
    merge call site passes a ran-and-passed verdict; anything a provider
    computed would re-run checks the gate already decided."""
    src = MERGE.read_text(encoding="utf-8")
    idx = src.rfind('"merge_verdict"')
    assert idx != -1
    # 028 T005 grew the lookup by the threshold it passes on (three lines)
    tail = src[idx : idx + 2000]
    assert "Verdict(checks_run=True, ok=True)" in tail


# ---------------------------------------------------------------------------
# 028 T004 (R1, data-model "Verdict lookup"): a lookup counts only the samples
# at or above the gate's own threshold, so both call sites hand the activity
# a min_confidence taken from that gate's config.
# ---------------------------------------------------------------------------


def _lookup_input(monkeypatch, cfg: PipelineConfig, gate: str) -> Any:
    """Run the live host lookup with the activity call replaced by a recorder,
    and return the VerdictInput the host built. The lookup swallows exceptions
    as INSUFFICIENT, so the recorder's call count is asserted, not assumed."""
    sent: list[Any] = []

    async def recorder(_activity, inp, **_opts):
        sent.append(inp)
        return CalibrationVerdict(verdict="insufficient_data")

    monkeypatch.setattr(role_host.workflow, "execute_activity", recorder)
    asyncio.run(role_host.RoleHost()._calibration_verdict(cfg, gate, "some/model"))
    assert len(sent) == 1, "the lookup never reached the activity call"
    return sent[0]


def test_the_host_lookup_passes_the_gates_own_threshold(monkeypatch):
    """A SOFT gate configured at 0.66 is looked up at 0.66: samples between the
    default bar and this one count toward the gate that set it."""
    cfg = PipelineConfig(gates={"architecture": GateConfig(policy=GatePolicy.SOFT, threshold=0.66)})
    inp = _lookup_input(monkeypatch, cfg, "architecture")
    assert inp.min_confidence == 0.66


def test_the_host_lookup_of_an_unconfigured_gate_uses_the_default_threshold(monkeypatch):
    """No gate entry -> GateConfig's own default (0.8), never a literal copy."""
    inp = _lookup_input(monkeypatch, PipelineConfig(), "architecture")
    assert inp.min_confidence == GateConfig().threshold == 0.8


def test_the_merge_lookup_passes_the_merge_gates_threshold():
    """The merge call site builds its VerdictInput inline, so it is pinned by
    source, in the same style as the rest of this file: the threshold it sends
    is the merge gate's own config, not a fixed number."""
    src = MERGE.read_text(encoding="utf-8")
    idx = src.find('VerdictInput.at_gate_threshold("merge"')
    assert idx != -1
    # The factory (calibration/activities.py) reads the threshold off cfg.
    acts = pathlib.Path("src/sdlc/calibration/activities.py").read_text(encoding="utf-8")
    assert "min_confidence=cfg.gates.get(gate, GateConfig()).threshold" in acts
