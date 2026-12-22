"""'Thinking' role agents — Pydantic AI, durable via the TemporalDurability
capability (003).

These agents never touch the repo. They read artifacts (via tools if
needed) and emit typed pipeline contracts. Model requests and tool calls
are automatically offloaded to Temporal activities by the capability each
agent is constructed with.

IMPORTANT: agent names and toolset ids become Temporal activity names.
Set them explicitly and never rename after deploying to production.
"""

from __future__ import annotations

import hashlib
from datetime import timedelta

from pydantic_ai import Agent
from pydantic_ai.durable_exec.temporal import TemporalDurability
from temporalio.common import RetryPolicy
from temporalio.workflow import ActivityConfig

from ..core.models import PipelineConfig
from ..stages.clarify.models import ClarifyRoute, ProbeResult
from ..stages.clarify.prompts import PROBE_SYSTEM, ROUTE_SCOPE
from .loader import build_agents, effective_validation_retries, load_registry
from .model_ids import single_retry_layer
from .payload_guard import payload_guard

# Bounded (bug e2e-proposer-hang): with no retry_policy Temporal's default
# is UNLIMITED attempts, and a retryable failure -- or an activity no worker
# serves -- never exhausts. The workflow-side t_<role>.run(...) await then
# never resolves and the stage HANGS instead of failing into its degrade /
# fail-closed path; every other activity config in this repo was already
# bounded and this was the sole outlier. Errors raised non-retryable (e.g.
# ApplicationError(non_retryable=True), such as non-transient 4xx or exhausted 429/5xx backoff)
# still fail on the first attempt -- Temporal honors that flag regardless
# of the policy -- so the bound only turns "retries forever" into
# "retries, exhausts, raises".
AGENT_ACTIVITY_MAX_ATTEMPTS = 3
AGENT_ACTIVITY_CONFIG = ActivityConfig(
    start_to_close_timeout=timedelta(minutes=10),
    retry_policy=RetryPolicy(maximum_attempts=AGENT_ACTIVITY_MAX_ATTEMPTS),
)

# E-85: the clarify fan-out's own config. Spec §8 and decision D10 say a
# dead probe degrades to "that dimension asked nothing" while its siblings
# still report, and _clarify_fanout implements that with
# asyncio.gather(return_exceptions=True). A probe whose failure never
# exhausts never raises, so gather never returns and the stage HANGS
# instead of degrading; a bounded maximum_attempts is what makes fail-open
# true rather than aspirational.
#
# Deliberately a separate ActivityConfig even though the shared one is
# bounded now: the fan-out's budget and the serial-call norm move for
# different reasons (D10 vs a single model call's transient blip), and
# fusing the knobs would couple them.
CLARIFY_FANOUT_MAX_ATTEMPTS = 3
CLARIFY_FANOUT_ACTIVITY_CONFIG = ActivityConfig(
    start_to_close_timeout=timedelta(minutes=10),
    retry_policy=RetryPolicy(maximum_attempts=CLARIFY_FANOUT_MAX_ATTEMPTS),
)

# The registry (FR-201) is the single source of every role's model. It is
# loaded AND validated here at import (loader.load_registry validates), so a
# registry violating ADR-6 cannot even import this module, let alone boot a
# worker. There is deliberately no fleet-wide default model constant: a role's
# model comes from its own registry entry or the registry is incomplete and
# fails closed.
REGISTRY = load_registry()


def _model(role: str) -> str:
    """The model this role declares. KeyError is unreachable — REQUIRED_ROLES
    is checked during load_registry above."""
    model = REGISTRY[role].model
    assert model is not None
    return model


# Re-exported from agents/settings.py, which carries the rationale. It lives
# there so the eval path can import the settings without triggering this
# module's ~18s eager agent construction (E-82). This name stays importable
# from `sdlc.agents.roles` -- feature.py and worker.py rely on it.
from .settings import MODEL_SETTINGS  # noqa: E402


def shared_durability() -> TemporalDurability:
    """Fresh durability capability per role (003 D3): the registry's shared
    bounded config, with the model-request heartbeat explicitly DISABLED so
    the scheduled command attributes stay byte-identical to the pre-migration
    wrapper's (FR-019 strict neutrality — TemporalDurability's own default
    is a 30 s model heartbeat the old wrapper never had)."""

    return TemporalDurability(
        activity_config=AGENT_ACTIVITY_CONFIG,
        model_activity_config={"heartbeat_timeout": None},
    )


AGENTS = build_agents(REGISTRY, MODEL_SETTINGS, durability_factory=shared_durability)

# Module-level names are preserved verbatim: feature.py and worker.py import
# these and must not change. Note role name != agent name for two of them.
clarify_agent = AGENTS["clarify"]
architect_agent = AGENTS["architect"]
planner_agent = AGENTS["planner"]
qa_analyst_agent = AGENTS["qa"]  # role 'qa'
reviewer_agent = AGENTS["reviewer"]
analyst_agent = AGENTS["analyst"]
merge_verdict_agent = AGENTS["merge_verdict"]
devops_agent = AGENTS["devops_planner"]  # role 'devops_planner'

# Optional research agent (2026-07-17). Present iff agents/research/ ships,
# which it does; the STAGE runs only under cfg.research_enabled (feature.py).
research_agent = AGENTS.get("research")

# Optional deep_review agent (E-39). Present iff agents/deep_review/ ships;
# the STAGE runs only under cfg.deep_review_enabled (feature.py).
deep_review_agent = AGENTS.get("deep_review")

# Optional handoff extractor (FR-805). Present iff agents/handoff/ ships.
handoff_agent = AGENTS.get("handoff")

# Optional adversarial reviewer (spec part 2). Present iff agents/adversary/
# ships; the LENS runs only under cfg.adversarial_review_enabled (feature.py).
adversary_agent = AGENTS.get("adversary")

# Optional discover proposer (E-48 DD7). Present iff agents/discover/ ships.
discover_agent = AGENTS.get("discover")

# Optional risk proposer (E-49 RD7). Present iff agents/risk/ ships.
risk_agent = AGENTS.get("risk")

# Optional maintainer proposer (023a R8): the DAPER maintenance loop's
# repair planner, called directly by MaintenanceWorkflow (never a stage).
maintainer_agent = AGENTS.get("maintainer")

# Optional constitution drafter (FR-112). Present iff agents/constitution/
# ships; the STAGE runs only when the run enables the flag (feature.py).
constitution_agent = AGENTS.get("constitution")

# Optional product (requirements) drafter (FR-113). Present iff
# agents/product/ ships; the STAGE runs only when the run enables the flag.
product_agent = AGENTS.get("product")

# E-85: two extra agents for the clarify fan-out. NOT new registry roles --
# they reuse the clarify role's model, so agents/ stays at 15 roles and the
# loader is untouched.
#
# Only the ROUTE agent inherits agents/clarify/instructions.md. It IS the
# requirements analyst that file describes -- it authors the body and the
# out-of-scope list -- and ROUTE_SCOPE opens with "You are ALSO the ROUTER",
# composing with the preamble rather than replacing it.
#
# The PROBE agent does not, and must not: instructions.md tells its reader to
# extract requirements and define what is out of scope, while PROBE_SYSTEM
# says "You own exactly one dimension... Depth on your own dimension is the
# entire job" over an output_type (ProbeResult) with no field for either. Two
# role assignments in one system prompt is a coin flip, not a prompt.
#
# They exist as separate Agents rather than per-run output_type overrides
# because an Agent's output type is fixed at build time and t_clarify is
# pinned to ClarifiedRequirements. Keeping them as durable Agents (003:
# TemporalDurability capability attached at construction) means every
# call still goes through _run_role, so E-33's single model-egress accounting
# prices and attributes the spend -- research had to hand RoleUsage back from
# its activities precisely because fan-out moved its calls out of that reach.
_clarify_role = REGISTRY["clarify"]
assert _clarify_role.instructions is not None

clarify_route_agent = Agent(
    _clarify_role.model,
    name="clarify_route_agent",  # Temporal activity name -- NEVER rename
    output_type=ClarifyRoute,
    model_settings=MODEL_SETTINGS,
    system_prompt=_clarify_role.instructions + "\n\n" + ROUTE_SCOPE,
    capabilities=[
        # 003: the fan-out's OWN bounded config (D3) with the FR-019
        # heartbeat override, matching shared_durability()'s shape.
        TemporalDurability(
            activity_config=CLARIFY_FANOUT_ACTIVITY_CONFIG,
            model_activity_config={"heartbeat_timeout": None},
        ),
        # 004 T012: the single-retry resolver, fresh instance per agent —
        # the fan-out agents reuse the clarify role, so an override-named
        # provider must not stack SDK retries under the fan-out budget (E2).
        single_retry_layer(),
        # 007 T005: the proposer payload guard, fresh per agent — the
        # fan-out agents are durable and workflow-scheduled, so their
        # requests are measured like every other proposer's.
        payload_guard(),
    ],
)

clarify_probe_agent = Agent(
    _clarify_role.model,
    name="clarify_probe_agent",  # Temporal activity name -- NEVER rename
    output_type=ProbeResult,
    model_settings=MODEL_SETTINGS,
    system_prompt=PROBE_SYSTEM,  # standalone -- see the note above
    capabilities=[
        TemporalDurability(
            activity_config=CLARIFY_FANOUT_ACTIVITY_CONFIG,
            model_activity_config={"heartbeat_timeout": None},
        ),
        single_retry_layer(),  # 004 T012 — same as the route agent above
        payload_guard(),  # 007 T005 — same as the route agent above
    ],
)

# Stage name -> registry role. Stage names (feature.py's pipeline vocabulary)
# and role names (the registry's) genuinely differ — 'plan'/'planner',
# 'review'/'reviewer', 'analyze'/'analyst', 'devops'/'devops_planner'. This
# table is the ONE place that divergence is reconciled.
STAGE_ROLES: dict[str, str] = {
    "clarify": "clarify",
    "architect": "architect",
    "plan": "planner",
    "devops": "devops_planner",
    "review": "reviewer",
    "analyze": "analyst",
    "qa": "qa",
    "merge_verdict": "merge_verdict",
    "research": "research",  # optional; present iff the folder ships
    "deep_review": "deep_review",  # optional; present iff the folder ships
    "handoff": "handoff",  # optional; present iff the folder ships
    "adversary": "adversary",  # optional; present iff the folder ships
    "discover": "discover",  # optional; present iff the folder ships
    "risk": "risk",  # optional; present iff the folder ships
    "constitution": "constitution",  # optional; present iff the folder ships
    "requirements": "product",  # optional; present iff the folder ships
    "maintenance": "maintainer",  # optional; 023a loop's proposer, not a stage
}

# Both maps are keyed by stage and looked up together in _cached_stage. Keep
# their keyspaces identical (tests/test_stage_models.py asserts it). The
# tolerant `if role in REGISTRY` covers optional roles whose folder is absent
# (research today, possibly others later) — without it, _model(role) would
# KeyError at import on a tree that ships an OPTIONAL_ROLES slot but no folder.
STAGE_MODELS: dict[str, str] = {
    stage: _model(role) for stage, role in STAGE_ROLES.items() if role in REGISTRY
}

# FR-202: each role's validated-output retry budget, keyed by ROLE name like
# REGISTRY (not by stage like STAGE_MODELS -- consumers resolve a role, and
# role names are the registry's vocabulary). Proposer and research roles
# only: harness roles run a CLI and emit no validated artifacts to retry,
# and the loader already rejects the knob on them (VR-1b). Values are ints
# by construction -- VR-1 materializes None to the registry default during
# _parse -- read back through effective_validation_retries for the type
# guarantee. Unlike the agent names in this module this is plain data, not
# a Temporal activity name, so it is not a wire contract.
OUTPUT_RETRIES: dict[str, int] = {
    name: effective_validation_retries(REGISTRY, name)
    for name, cfg in REGISTRY.items()
    if cfg.kind != "harness"
}


def resolve_role_model(cfg: PipelineConfig, stage: str) -> str:
    """The model this run uses for `stage`. A per-run override in cfg.roles
    (keyed by the registry ROLE name) wins; otherwise the registry default
    (STAGE_MODELS[stage]). Keyed by stage because STAGE_ROLES is the one place
    stage↔role divergence is reconciled."""
    role = STAGE_ROLES[stage]
    rc = cfg.roles.get(role)
    if rc is not None and rc.model is not None:
        return rc.model
    return STAGE_MODELS[stage]


# Prompt text now lives in agents/<role>/instructions.md (E-2). The hash is
# over the same bytes it was over when the text was a Python constant --
# tests/test_prompt_migration.py pins every value.
_STAGE_PROMPTS: dict[str, str] = {
    stage: prompt
    for stage, role in STAGE_ROLES.items()
    if role in REGISTRY and (prompt := REGISTRY[role].instructions) is not None
}

PROMPT_SHAS: dict[str, str] = {
    stage: hashlib.sha256(prompt.encode()).hexdigest() for stage, prompt in _STAGE_PROMPTS.items()
}

# The workflow-facing handles. Since 003 the agents themselves are durable
# (the capability is attached at construction), so these are plain aliases —
# the module-level names are the import surface feature.py, assessment.py
# and the worker rely on, kept verbatim. Note role name != agent name for
# two of them.
# 027 T202 (FR-PLT-030): the registry role behind each Temporal agent, by the agent's Temporal
# name. A role's own activities (``agent__<name>__<kind>``) take their class from the role's spec
# (``RoleConfig.queue_class``), and this mapping is where an agent says which role it belongs to:
# the two clarify fan-out agents are built here from the clarify role, the rest by build_agents.
AGENT_ROLE: dict[str, str] = {
    agent.name: role
    for role, agent in AGENTS.items()
    if agent is not None and agent.name is not None
}
AGENT_ROLE["clarify_route_agent"] = "clarify"
AGENT_ROLE["clarify_probe_agent"] = "clarify"

t_clarify = clarify_agent
t_clarify_route = clarify_route_agent
t_clarify_probe = clarify_probe_agent
t_architect = architect_agent
t_planner = planner_agent
t_qa = qa_analyst_agent
t_reviewer = reviewer_agent
t_analyst = analyst_agent
t_merge_verdict = merge_verdict_agent
t_devops = devops_agent

# Optional agents are None when their folder did not ship; the None-able
# t_* handles keep that contract unchanged (feature.py and assessment.py
# guard on `is not None`).
t_research = research_agent

t_deep_review = deep_review_agent

t_handoff = handoff_agent

t_adversary = adversary_agent

t_discover = discover_agent

t_risk = risk_agent

t_constitution = constitution_agent

t_product = product_agent

t_maintainer = maintainer_agent

ALL_TEMPORAL_AGENTS = [
    t_clarify,
    t_clarify_route,
    t_clarify_probe,
    t_architect,
    t_planner,
    t_qa,
    t_reviewer,
    t_analyst,
    t_merge_verdict,
    t_devops,
]
if t_research is not None:
    ALL_TEMPORAL_AGENTS.append(t_research)
if t_deep_review is not None:
    ALL_TEMPORAL_AGENTS.append(t_deep_review)
if t_handoff is not None:
    ALL_TEMPORAL_AGENTS.append(t_handoff)
if t_adversary is not None:
    ALL_TEMPORAL_AGENTS.append(t_adversary)
if t_discover is not None:
    ALL_TEMPORAL_AGENTS.append(t_discover)
if t_risk is not None:
    ALL_TEMPORAL_AGENTS.append(t_risk)
if t_constitution is not None:
    ALL_TEMPORAL_AGENTS.append(t_constitution)
if t_product is not None:
    ALL_TEMPORAL_AGENTS.append(t_product)
if t_maintainer is not None:
    ALL_TEMPORAL_AGENTS.append(t_maintainer)
