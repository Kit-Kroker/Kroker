"""Orchestrator envelopes (spec A §2.2 Rule 7).

Aggregates stage artifacts across stages for the orchestrator's own state and
return values. Does not live in core/ (Rule 5/7) and does not live in any single
stage slice.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from ..contracts.starts import GraphStart
from ..core.models import GateConfig, IdeaBrief, PipelineConfig, ProjectMode, RoleConfig
from ..graph.model import PipelineGraph
from ..harness.models import HarnessRunResult
from ..stages.analyze.models import AnalysisReport
from ..stages.architecture.models import ArchitectureSpec
from ..stages.code.models import HandoffSummary
from ..stages.plan.models import ImplementationPlan, PlanDrift
from ..stages.qa.models import QAReport
from ..stages.review.lenses import LensOutcome
from ..stages.review.models import DeepReviewReport, ReviewReport
from ..vcs.models import CodeArtifact, is_network_url


class SeededWork(BaseModel):
    """E-44 D1: an ImplementationPlan authored deterministically rather than by
    the planner.

    The pipeline workflow handed one of these skips stages 0-3 (research, clarify,
    architecture, planning) and enters at the code stage. Everything from
    _dev_task down is unchanged and still binding -- clean-context review
    (ADR-6/FR-204), the bounded fix loop (FR-105), the deterministic quality
    gate (FR-106), the merge gate. Those are the stages that make a run
    GOVERNED (NG5); stages 0-3 decide WHAT to build, and for a mechanical
    triage finding the finding itself already answers that.

    `arch` is seeded rather than made optional because after planning it is
    read at exactly one place -- the PR body -- so seeding it keeps stage 4
    onward free of `| None` handling.
    """

    arch: ArchitectureSpec
    plan: ImplementationPlan

    @model_validator(mode="after")
    def _plan_is_not_empty(self) -> SeededWork:
        if not self.plan.tasks:
            raise ValueError(
                "SeededWork with no tasks would open an empty PR -- the "
                "vacuous-task bypass SC-5 already closed once"
            )
        return self


class TaskResult(BaseModel):
    task_id: str
    status: Literal["done", "failed", "quarantined"]
    attempts: int
    branch: str
    run: HarnessRunResult | None = None
    handoff: HandoffSummary | None = None  # FR-805
    qa: QAReport | None = None  # NEW: evidence for the merge gate
    review: ReviewReport | None = None  # FR-204: clean-context review evidence
    deep_review: DeepReviewReport | None = None  # E-39: advisory lens
    lens_outcomes: list[LensOutcome] = Field(default_factory=list)  # C8: lens-absence tombstones
    plan_drift: PlanDrift | None = None  # E4: drift evidence for the merge gate
    start_ref: str | None = None  # 017: branch point or from_ref for per-task diff
    notes: str = ""


class BuildResult(BaseModel):
    """E-74: the `code` node's output -- every task result, in completion order."""

    task_results: list[TaskResult]


class AnalyzeResult(BaseModel):
    """E-74: the `analyze` node's output. The integration diff is fetched once and
    shared with the merge node (`workflows/graph_nodes/postplan.py`), so it rides
    the payload. `integration_diff` is get_task_diff's CodeArtifact (ADR-3, FR-702):
    the patch text never rides state — consumers materialize it via load_diff."""

    report: AnalysisReport
    untraced: list[str]
    integration_diff: CodeArtifact


class PullRequest(BaseModel):
    """E-74: the `merge` node's output -- the PR url (or the benchmark skip string)."""

    url: str


class GraphRunInput(BaseModel):
    """E-74 §5.1: GraphWorkflow's single, pinned input."""

    idea: IdeaBrief
    cfg: PipelineConfig
    graph: PipelineGraph
    roles: dict[str, RoleConfig]  # registry roles overlaid with cfg.roles, loader fields stripped
    seeded: SeededWork | None = None


# --- the P7 start (027 T415) ------------------------------------------------------------------


def _absent(dumped: Any, given: Any, path: str) -> list[str]:
    """The paths the dump has and the given document does not: fields a default filled in, and a
    default may read the worker's environment."""
    if isinstance(dumped, Mapping):
        if not isinstance(given, Mapping):
            return [path]
        out: list[str] = []
        for name, value in dumped.items():
            where = f"{path}.{name}"
            out += [where] if name not in given else _absent(value, given[name], where)
        return out
    if isinstance(dumped, list) and isinstance(given, list):
        return [
            missing
            for index, (value, held) in enumerate(zip(dumped, given, strict=False))
            for missing in _absent(value, held, f"{path}[{index}]")
        ]
    return []


def _strict(model: type[BaseModel], document: Mapping[str, Any], what: str) -> Any:
    """`document` as `model`, with no field it does not have and no value coerced."""
    unknown = sorted(set(document) - set(model.model_fields))
    if unknown:
        raise ValueError(f"{what} has no field {', '.join(unknown)}")
    return model.model_validate_json(json.dumps(document), strict=True)


def run_input_from(start: GraphStart) -> GraphRunInput:
    """The run input of a P7 start. Reads no environment: the config must be complete.

    ``agent_config`` is ``{"config": <PipelineConfig>, "roles": {role: <RoleConfig>}}`` and
    ``agent_overrides`` ``{role: {field: value}}``. A start with a repository is a brownfield run
    of it (CR-P3-05), else greenfield. Anything invalid is a ValueError.
    """
    pinned = start.agent_config.value
    given, roles = pinned.get("config"), pinned.get("roles")
    if not isinstance(given, Mapping) or not isinstance(roles, Mapping):
        raise ValueError('agent_config is {"config": ..., "roles": ...}')
    cfg = PipelineConfig.model_validate(given)
    missing = _absent(cfg.model_dump(mode="json"), given, "config")
    if missing:
        raise ValueError(f"the pinned config is not complete: {', '.join(missing[:5])}")

    held = {name: RoleConfig.model_validate(role) for name, role in roles.items()}
    for name, change in start.agent_overrides.value.items():
        if name not in held or not isinstance(change, Mapping):
            raise ValueError(f"an override names no role of this start: {name!r}")
        merged = {**held[name].model_dump(mode="json"), **change}
        held[name] = _strict(RoleConfig, merged, f"the role {name!r}")

    gates = dict(cfg.gates)
    for name, change in start.gate_overrides.items():
        if name not in gates or not isinstance(change, Mapping):
            raise ValueError(f"an override names no gate of this config: {name!r}")
        merged = {**gates[name].model_dump(mode="json"), **change}
        gates[name] = _strict(GateConfig, merged, f"the gate {name!r}")
    cfg = cfg.model_copy(
        update={
            "gates": gates,
            "project_key": start.project_id,
            "run_budget_usd": start.budget_usd or 0.0,
        }
    )
    idea = IdeaBrief(title=start.title, description=start.description, mode=ProjectMode.GREENFIELD)
    if start.repository is not None:
        if not is_network_url(start.repository.url):
            raise ValueError("the repository url is a network address with no password")
        idea = idea.model_copy(
            update={
                "mode": ProjectMode.BROWNFIELD,
                "repo_url": start.repository.url,
                "base_branch": start.repository.base_branch,
            }
        )
    return GraphRunInput(
        idea=idea,
        cfg=cfg,
        graph=PipelineGraph.model_validate(start.graph.value),
        roles=held,
    )


def read_input(document: object) -> GraphRunInput | GraphStart:
    """What a GraphWorkflow was started with. A document naming a ``project_id`` is a P7 start and
    is read as nothing else."""
    if isinstance(document, (GraphRunInput, GraphStart)):
        return document
    if isinstance(document, Mapping) and "project_id" in document:
        return GraphStart.model_validate_json(json.dumps(document))
    return GraphRunInput.model_validate(document)
