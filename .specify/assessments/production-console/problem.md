# Problem Definition: Production console — from single-operator PoC to a team product

- **Slug**: production-console
- **Created**: 2026-11-22
- **Inputs used**: intake.md | research.md | owner interview (2026-11-22)

> **Section numbers are shared** across this assessment: `problem.md` holds §1–§3, `concept.md` §4–§18, `decision.md` §19–§23. A reference such as "§14.5" means `concept.md` §14.5.

## Problem Statement (§1)

Kroker today is built for one operator on one machine: no authentication,
a localhost-bound FastAPI process that composes three surfaces, SQLite for
the board, artifacts on local disk, a Temporal dev server, model and GitHub
keys in the worker's environment, and harness runs that share one worker's
disk. That shape proved the pipeline works. It cannot carry a team, and it
cannot be sold.

The v13 console (FR-1500) is the feature target: projects with people and
roles, decisions routed to the role that owns them, a chat thread per task,
draft → measure → publish for every change to how work gets done, shadow-first
automations. This design is the platform that target needs, reached in
milestones that each leave a working, tested system.

**Deployment model (owner decision, 2026-11-22).** Self-hosted first: one
company per installation, everything in the customer's infrastructure. The
architecture is **hybrid-ready** from the first milestone: the code is split
into a *control plane* and a *data plane* with a fixed set of channels between
them, so that the control plane can later be hosted by us while the data plane
— which executes code and holds the customer's repositories, keys and
artifacts — stays with the customer. The model is the one Temporal Cloud and
GitHub Actions self-hosted runners use: the customer side only makes outbound
connections.

**What v14 adds (2026-11-22).** The v14 console spec turns the factory from
a chain of stages into a place where agents and people work together:
- two **run modes** — *chain* (the pipeline graph) and *swarm* (a goal with
  acceptance criteria, agents claiming tasks from a board), one trust layer
  and one merge gate for both (ADR-22 amendment, the parked swarm spec);
- **agent sessions as principals**, internal roles and people's own coding
  agents alike, each with one role locked per session;
- a **Company Brain**: versioned shared documents with per-edit revert;
- a **Lab** in which the factory improves itself against case sets it
  cannot see all of (dev / validation / hidden);
- **Community and Enterprise editions** in one repository.

The lesson of the research that fed v14 is that honesty cannot be agreed
among agents; it has to be built into who may write what. That becomes the
second axis of this design: **trust zones** (§6.4), orthogonal to the
planes.

## Affected Users & Stakeholders

- **Users**: team members in one company (Owner, Tech lead, Product owner,
  Developer, Designer, QA, Viewer — confirmed by P7-OQ-4, 2026-11-24) — today they cannot use
  Kroker at all: there is one implicit operator and no identity.
- **Users**: developers' own coding agents (Claude Code, Codex, Cursor) —
  today they reach Kroker only through a local stdio MCP with a
  self-asserted actor.
- **Users**: the platform admin installing Kroker in the company's
  infrastructure — today there is no install, upgrade or restore path.
- **Stakeholders**: the owner (product direction, edition model, every
  decision recorded as "owner" here).

## Goals, Non-Goals, Anti-Goals (§2)

**Goals**
- G1. Every v13 feature marked Exists/Partial/Planned/New in the spec has a
  home in this architecture, with its data owner named (§9).
- G2. Multi-user from the first line of new code: every request has a
  principal, every row a `company_id`, every decision an answering person.
- G3. API-first: one OpenAPI contract per plane is the source of truth; the
  backend, frontend, mocks and tests are generated from it or checked against
  it in CI (§11).
- G4. Horizontal scale of workers across hosts without host affinity (§14).
- G5. A self-hosted install is one command, upgrades are one command, and a
  backup can be restored by a script that CI exercises (§17).
- G6. The control plane / data plane split is enforced by code boundaries and
  tests, not by convention, so hybrid is a deployment change later (§6).
- G7. No agent principal can write a score, a verdict, a verified status, a
  registry entry, a lab rule or the hidden set — enforced by credentials and
  the absence of tools, not by prompts or content filters (§6.4).
- G8. Every action names its principal: a person, Kroker, or an agent
  session with its role and on-behalf-of (§10.4).
- G9. One codebase serves Community and Enterprise; core code runs and is
  tested with `ee/` deleted (§17.1).

**Non-goals (this design)**
- Hosted multi-tenant operation (P8): self-serve sign-up, billing, metering,
  tenant onboarding. The design keeps them possible (G2, G6) and builds none.
- Rewriting the engine. `GraphWorkflow`, stages, harness adapters, memory,
  validators and benchmarks stay; they get a service boundary, not a rewrite.
- A second job system. Background work is Temporal workflows; no Celery, no
  cron containers.
- Mobile clients, offline mode, i18n (the UI is English, spec §0).

**Anti-goals (failure even if it technically works)**
- A console that only looks multi-user: self-asserted identities, a shared
  admin token, or role checks in the frontend only.
- A contract that drifts: hand-edited TypeScript mirrors of Python models,
  or a YAML nobody checks the server against.
- Customer code, diffs, prompts, memory or keys stored in the control plane.
  Once that happens, hybrid is a data migration instead of a deployment.
- Django leaking into the engine. Workflow code that imports an ORM breaks
  Temporal's determinism sandbox and couples the engine to the web layer.
- A self-hosted install that only its author can upgrade.
- A self-improving loop that improves the metric instead of the factory:
  agents that can read the hidden set, edit the evaluator, or approve their
  own experiments.
- A Community edition that is less safe than Enterprise. Containment, gates,
  ADR-6, per-task sandboxes and the trust zones are never paid features.

## Success Metrics

P7's exit criterion (PRD §9, as amended 2026-11-22), in one project with at
least three people in distinct roles:
1. a work item started from chat reaches merge with every decision routed by
   role and recorded with a real principal (M5);
2. one pipeline or agent change goes draft → measure → publish (M8);
3. one automation from an external trigger goes shadow → live (M9);
4. one swarm with an internal roster and one external agent session reaches
   the merge gate with every acceptance criterion verified by Kroker or a
   person (M7).

Platform metrics per milestone are the exit checks in `decision.md` §19.

## Cost of Inaction

The v14 console cannot be built on the current shape: no principal means no
role routing, no audit and no agent sessions; SQLite and local disk mean one
host; one queue means one slow sandbox task competes with every LLM call; an
unauthenticated localhost API cannot be installed for a team. Every feature
built before the platform changes would be rebuilt after it.

## Constraints (§3)

| Constraint | Source | Consequence here |
|---|---|---|
| Run state lives in Temporal; surfaces own no run state | FR-604 as narrowed by ADR-26 | Work lists and inbox read Temporal visibility (§13), never a copied table |
| Objects with no run live in one Postgres control-plane store, every row with `company_id` | ADR-26 | Django ORM owns exactly this database (§12) |
| A run pins its graph `content_sha` and role config | ADR-5, FR-1203 | Definitions travel to a run by hash at start (§9) |
| Workflow code is deterministic, no I/O | `docs/framework.md` | Control-plane data reaches a workflow only as start input or through activities |
| A custom step is a typed node, never untyped | NG8, FR-1508 | Unchanged |
| Checker never on the writer's model family | ADR-6 | Enforced in the agent-config service at choice time and in `graph/validate.py` |
| Python 3.13, `uv`, 1000-line file ceiling, docs rules | repo | New packages follow them |
| Self-hosted, one company per install for P7 | owner, 2026-11-22 | Single Temporal namespace and single company row in P7; both multiply in hybrid |

## Open Questions

Carried in `decision.md` §22.
