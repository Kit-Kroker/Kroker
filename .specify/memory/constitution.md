<!--
Sync Impact Report
- Version change: 1.0.0 → 1.1.0 (MINOR: Development Workflow materially expanded;
  Principle I's freeze rule restated at programme level; no principle removed)
- Modified principles: I. Contract First — "a slice's contract merges first"
  → the programme's contracts freeze at gate 2, changes only by change request
- Added sections: Development Workflow → "Programme delivery" (phases 0–5,
  gates, three independent track waterfalls) and "Change control"
- Removed sections: none (the slice workflow is narrowed to single-track work)
- Templates:
  ✅ .specify/templates/tasks-template.md — track note: one tasks file per track
     for programme work; single-track features unchanged
  ✅ .specify/templates/plan-template.md — no change needed (Constitution Check is
     generated from this file)
  ✅ .specify/templates/spec-template.md — no change needed
  ✅ .specify/assessments/production-console/decision.md — "How delivery runs"
  ✅ docs/roadmap/console.md — milestones are content, order from p7-delivery.md
  ✅ CLAUDE.md — points at docs/roadmap/p7-delivery.md
- Follow-up TODOs: none
Sources: docs/roadmap/p7-delivery.md (owner decision 2026-11-24);
v1.0.0 sources: .specify/assessments/production-console/, AGENTS.md,
docs/framework.md, docs/documentation-rules.md, docs/adr.md.
-->
# Kroker Constitution

## Core Principles

### I. Contract First

Every HTTP surface and every agent-gateway tool is defined in the repository's
contract (`api/`: OpenAPI 3.1 per plane, JSON Schema per MCP tool) **before** it
is implemented.
- Generated code (pydantic DTOs, the TypeScript client, mocks) is never edited by
  hand; regenerating it MUST produce no diff in CI.
- The server-emitted OpenAPI MUST equal the contract; a breaking change inside a
  major version MUST fail CI (`oasdiff`); a live server MUST pass schemathesis
  against the contract.
- Every operation declares its permission (`x-kroker-permission`) and, for
  Enterprise features, its capability (`x-kroker-capability`).
- Contracts freeze before any track builds on them. For programme work every
  contract of the programme freezes together at gate 2 (Development Workflow);
  afterwards a contract changes only by change request. Single-track work
  merges its contract first, as its own PR.

*Rationale:* backend, frontend and tests are built in parallel only if one
artifact all three can trust exists before any of them starts.

### II. Plane Boundary and Content Classes

Kroker has a control plane (people, projects, chat, configuration, the public
API) and a data plane (code, artifacts, Brain, memory, secrets, workers,
sandboxes), joined by exactly three channels: control → data only through
Temporal; data → control only through the outbound ingest API; browser → data
plane for content.
- Customer content (class A: code, diffs, artifacts, prompts and completions,
  memory, session events, secret values) MUST NOT be stored in the control
  plane.
- Control-plane packages MUST NOT import data-plane stores; import-linter
  enforces it.
- The control plane MUST NOT open a connection into the data plane.

*Rationale:* hybrid deployment (our control plane, the customer's data plane)
stays a deployment change instead of a data migration.

### III. Agents Never Judge (Trust Zones)

Inside the data plane, an agent zone (Brain, claims, evidence, advisory status,
sandboxes, drafts) is separated from a system zone (verdicts, verified status,
gate outcomes, the Lab registry, case sets, the hidden set, lab rules).
- No agent principal may write, approve or publish anything in the system
  zone. This MUST be enforced by credentials and the absence of tools
  (separate tables and DB roles, buckets, task queues), never by prompts or
  content filters.
- Deterministic checks decide wherever they can; when they cannot, a person
  decides. A model observes; code decides.
- No session reviews, compares or audits its own work, and a judging role
  never runs on the same model family as the role it judges (ADR-6).
- Sandboxes reach only the agent zone. The hidden evaluator's data is held by
  nothing else.

*Rationale:* a self-improving system without an evaluator it cannot reach
optimises the metric instead of the work.

### IV. Deterministic, Framework-Free Engine

The engine (`src/sdlc/`) is framework-free and its workflows are deterministic.
- Workflow code performs no I/O and no nondeterminism; every model call, tool
  call and side effect is an activity (`docs/framework.md`).
- `sdlc` MUST NOT import Django or the API services; Django lives only in the
  HTTP services (`kroker_server`, `kroker_gateway`).
- Run state is owned by Temporal; surfaces never copy it into their own store.
- Workflow changes are replay-safe: patch-gated where history differs, and the
  replay corpus MUST stay green.
- Cross-stage calls are banned; the orchestrator is the sole coordinator; the
  producer owns its artifacts.
- Every activity has exactly one queue class, defined in one authority
  (`pools.py`).

*Rationale:* durability and replay are the product's core guarantee; a web
framework inside the workflow sandbox breaks both.

### V. Every Action Has a Principal

Every write records its principal: a person, Kroker (system), or an agent
session with its locked role and on-behalf-of.
- Every request is authenticated; unauthenticated access MUST be refused on
  every operation outside explicitly public routes.
- Kroker proposes, a person confirms: nothing proposed in chat or by an agent
  changes state without a person's confirm.
- Decisions are routed to roles, the first answer on any surface wins, and the
  answering person is recorded. Decision endpoints accept only person
  principals; an unanswered risky action resolves as deny.
- Every row carries `company_id`.

*Rationale:* a team product without trustworthy identity is a single-user tool
with a login screen.

### VI. Safety and Quality Are Never Paid

Community is everything one team needs to run the factory end to end;
Enterprise (`ee/`) adds identity federation, cross-team governance, compliance,
money, scale packaging and support.
- Containment, gates, ADR-6, per-task sandboxes, trust zones, secret handling,
  benchmarks and measurement MUST be in the core.
- Core code MUST NOT import `ee/`; `ee/` registers implementations of the core's
  extension points; the core suite MUST pass with `ee/` deleted.
- The UI renders by capabilities, never by checking the edition name.

*Rationale:* a Community user must never run a less safe factory.

### VII. Measured Before Trusted

Nothing is called done, fixed or better without evidence.
- Behaviour changes are test-driven: a failing test first, then the code.
- Each milestone's exit check is automated where it can be, and its result is
  recorded (`verification.md`, the roadmap's last-verified log).
- Claims about quality (success rate, calibration, memory benefit) cite a
  measurement; a missing measurement is recorded as not collected, never as
  zero or pass.
- Performance-sensitive choices (sandbox runtime, queue topology) are confirmed
  by measurement before they become defaults.

*Rationale:* the factory sells measurement; its own development is held to the
same bar.

### VIII. Repository Hygiene

- One hard ceiling: 1000 physical lines per file (`scripts/check_file_size.py`).
- Documents move with their code in the same diff: stage clauses, `AGENTS.md`
  files, module docstrings.
- `ARCHITECTURE.md` and `ROADMAP.md` describe `main`; intent lives in
  assessments and specs until it lands.
- Sandboxed coding harnesses may change only code and tests, never the
  contracts or specs they are judged against.

*Rationale:* agents read this repository; what they read must be true, small
and owned.

## Architecture Constraints

- **Engine:** Python 3.13, Temporal (production server on Postgres with
  advanced visibility), Pydantic AI; coding harnesses behind `CodingHarness`.
- **HTTP services:** Django + django-modern-rest, version pinned exactly,
  controllers thin; uvicorn (ASGI).
- **Stores:** Postgres (control DB; data DB with agent-zone and system-zone
  schemas; Temporal; Hindsight); S3-compatible object storage (MinIO
  self-hosted) for artifacts, payload offload and Brain bodies. SQLite and local
  disk are not production stores.
- **Frontend:** Vue 3 + Pinia + `@kroker/ui`; `ui/` never imports `dashboard/`.
- **Identity:** OIDC for people; personal access tokens for machines; agent
  sessions through the agent gateway only.
- **Secrets:** in the data plane behind `SecretsBackend`; the control plane holds
  references only.
- **Execution:** sandboxes in tiers behind `SandboxRuntime` (`script`,
  `container`, `container-nested`, `microvm`); egress through an allowlisting
  proxy; a sandbox receives only its task's secrets.
- **Deployment:** self-hosted first, hybrid-ready; one image set for both
  editions.

The architecture of record is `.specify/assessments/production-console/concept.md`;
decisions that outlive it are recorded as ADRs in `docs/adr.md`.

## Development Workflow

Work is either **programme work** — several tracks (backend, frontend, tests)
building one product increment, such as P7 — or **single-track work** — an
engine fix, an engine-quality item, a change one track can finish alone.

### Programme delivery (waterfall)

Programme work runs as one waterfall. Each phase ends at a gate the owner
signs; nothing from a later phase starts before its gate. The programme's
delivery plan (for P7: `docs/roadmap/p7-delivery.md`) lists the content.

0. **Prerequisites.** The repository describes the process it will follow.
1. **Architecture freeze.** Discovery under `.specify/assessments/` ends with a
   `go`; every ADR of the programme is accepted and every open question that
   could change a contract is answered (by the owner, or by a measurement whose
   code is thrown away).
2. **Specification and contracts freeze.** One programme spec
   (`.specify/specs/<NNN>-<programme>/`, split by domain if large) with every
   acceptance scenario, and **all** contracts: the HTTP contracts and
   agent-gateway tools in `api/`, the engine contracts in `sdlc.contracts`
   (workflow inputs, signals, queries, event hints, search attributes), the
   data model with its zones and DB roles, and the activity → queue map. The
   toolchain that checks them (lint, codegen, oasdiff, emitted-vs-contract,
   drift, schemathesis, MSW) is built in this phase. Each track owner signs
   that the set is enough to build their track alone.
3. **Three independent track waterfalls** — backend `[BE]` (with
   infrastructure), frontend `[FE]`, tests `[QA]`. A track reads only the frozen
   spec and contracts, never another track's code or progress. CI checks every
   track against the contract daily (BE by schemathesis and the emitted
   OpenAPI, FE by the generated client on MSW, QA by running on MSW). Each
   track has its own `plan` section, its own tasks file and its own exit gate.
4. **Integration.** The frontend switches from MSW to the real API; the QA
   suite runs on every deployment shape the programme promises. Defects go to
   the owning track; contract defects go through change control.
5. **Acceptance.** The programme's exit checks are demonstrated on the
   integrated system and recorded in `verification.md`.

### Change control

After gate 2 a contract changes only by a change request: a written reason,
the diff, sign-off from all three track owners, a version bump, regeneration,
and an entry in `api/CHANGELOG.md`. A track never works around a contract it
believes is wrong; it files the request and builds against the contract as
written until the request is decided.

### Single-track work

1. **One spec per feature.** `.specify/specs/<NNN>-<feature>/spec.md` states the
   behaviour and the acceptance scenarios.
2. **Plan.** `plan.md` with the Constitution Check table, one row per
   principle above.
3. **Contract first** where the feature touches a contract: its contract PR
   merges before the code; during a programme's phases 3–4 that PR is a change
   request.
4. **Exit.** The feature closes with `verification.md`.

A plan that violates a principle records the violation and its justification
in Complexity Tracking; an unjustified violation blocks the plan.

## Governance

This constitution governs every Spec Kit artifact (specs, plans, tasks,
analyses) and every review of work produced from them. `AGENTS.md` files remain
binding for how the repository is edited; where the two disagree, the stricter
rule applies and the conflict is fixed by amending one of them.

- **Amendments** are made with `/speckit-constitution`, carry a Sync Impact
  Report, and are approved by the owner.
- **Versioning:** MAJOR for removing or redefining a principle, MINOR for adding
  a principle or materially expanding one, PATCH for wording.
- **Compliance:** `/speckit-plan` fills the Constitution Check; `/speckit-analyze`
  and code review treat a violated MUST as critical.

**Version**: 1.1.0 | **Ratified**: 2026-11-22 | **Last Amended**: 2026-11-24
