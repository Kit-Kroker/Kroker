# Decision: Production console architecture

- **Slug**: production-console
- **Decided**: 2026-11-22
- **Verdict**: go
- **Artifacts reviewed**: intake.md | research.md | problem.md | concept.md

> **Section numbers are shared** across this assessment: `problem.md` holds §1–§3, `concept.md` §4–§18, `decision.md` §19–§23. A reference such as "§14.5" means `concept.md` §14.5.

## Scorecard

| Criterion | Rating | Justification |
|-----------|--------|---------------|
| Problem validity | strong | The v13/v14 console needs principals, projects and agent sessions; none exist (problem.md) |
| Evidence strength | adequate | Repository audit, roadmap phase status, PostHog and Temporal hybrid prior art, the BitGN swarm experiment and lab literature (research.md); sandbox performance still to measure |
| Value vs. inaction | strong | Without the platform every console feature is rebuilt later (problem.md, Cost of Inaction) |
| Feasibility / appetite | adequate | Large (M0–M10); the engine is kept, not rewritten; each milestone ships alone |
| Strategic fit | strong | Owner's stated goal: a production product for teams, self-hosted, hybrid-ready, open core |
| Risk posture | adequate | Alpha HTTP library, sandbox runtimes, Goodhart in the Lab — each with a mitigation (§21) |

## Verdict & Rationale

Go with concept option B. The owner approved the plan in conversation on
2026-11-22: self-hosted first and hybrid-ready, API-first on
django-modern-rest, the v14 console (swarm, Company Brain, Lab, editions) as
the feature target, and a swarm reaching merge as part of P7's exit.

## If go — Handoff to `/speckit-specify`

- **Problem**: Kroker is a single-operator PoC; P7 needs a team console on a
  production platform.
- **Chosen approach**: concept.md option B.
- **In scope / out of scope**: §19 milestones M0–M10 / problem.md §2 non-goals.
- **Success metrics**: problem.md Success Metrics; each milestone's exit check.
- **Carried-forward open questions**: §22.

**How delivery runs** *(amended 2026-11-24, owner; replaces the
slice-by-slice delivery recorded on 2026-11-22).* P7 is delivered as one
waterfall, `docs/roadmap/p7-delivery.md`, under the constitution v1.1.0
Development Workflow: phase 0 prerequisites → phase 1 architecture freeze
(every ADR of §20 accepted, every question of §22 answered) → phase 2 one P7
spec and **all** contracts (`api/`, `sdlc.contracts`, data model, queue map)
plus their toolchain, frozen at gate 2 → phase 3 three independent track
waterfalls (backend with infrastructure, frontend, tests), each reading only
the frozen contracts → phase 4 integration → phase 5 acceptance of P7's exit.
After gate 2 a contract changes only by change request. Every plan's
Constitution Check reads `.specify/memory/constitution.md`.

The first spec is the P7 programme spec (phase 2). Engine-quality items
Q1–Q3 are single-track work with their own specs (round 026 is closed; its SC-1 miss is Q2).

---

## 19. Milestones

*Since 2026-11-24 the milestones are the **content** of P7, not its order of
delivery: the order is the waterfall of `docs/roadmap/p7-delivery.md`, where
each milestone's content lands in the backend, frontend and tests tracks and
its exit check becomes a test in the tests track. The dependency notes after
the table now order work inside the backend track.*

Each milestone ends with the whole system working, the suite green, and the
exit check automated where it can be. Epic ids refer to
`docs/roadmap/console.md`. Rev 2 inserts M6 and M7 for the v14 agent layer;
the old M6–M8 become M8–M10.

| # | Milestone | Contents | Exit check |
|---|---|---|---|
| **M0** | Contract foundation and parity | `api/` layout, lint, codegen both sides, all CI gates (§11.3); `kroker_server` and `kroker_gateway` skeletons on pinned django-modern-rest; contract for today's 17 dashboard routes, the board routes and `/chat`, cleaned to v1 conventions; `GET /api/v1/capabilities`; the `ee/` directory with the extension-point registry and the CI job that runs the core with `ee/` deleted; SPA moved to the generated client for them; FastAPI app deleted | Existing Playwright suite green against the new services; every CI contract gate live; core suite green without `ee/`; no FastAPI import left |
| **M1** | Identity, company, projects (E-93, E-94) | OIDC login, sessions, PATs, bootstrap Owner; company, projects, members, roles, "Who decides"; permission matrix and its generated test; **three principal kinds** (person, Kroker, agent session) in the identity model and on every audit row; `project_id` on runs as search attributes; real principal on every `GateDecision`; audit log; MCP and CLI on PATs | Unauthenticated calls get 401 on every operation; matrix test green; two users in different roles each see only their projects; a decision records who answered; decision endpoints refuse agent principals |
| **M2** | Production storage and platform | `kroker-light` split out of the core queue; Postgres for control and data DBs (board backend moved), with **agent-zone and system-zone schemas and DB roles** from the first migration; MinIO artifact store and Temporal payload offload; Temporal on Postgres with advanced visibility; one-shot migration job; backup and restore scripts; compose `prod` profile; edge proxy and TLS | CI restore drill passes; killing any single container mid-run does not lose the run; no SQLite or local-disk store in `prod`; the `kroker_agent` role cannot write a system-zone table |
| **M3** | Execution isolation and scale | `SandboxRuntime` with the `script`, `container` and `container-nested` tiers (§14.5), and the `runc` / `runsc` / Kata measurement on the benchmark corpus that fixes the Community default; sandbox per code task; checkpoint pushes and session snapshots; pool routing on by default with the harness queue renamed `kroker-sandbox` (old queues drain, §14.4); the activity → queue-class map covering every activity; harness workers on two hosts; `SecretsBackend` (encrypted in the data DB) and per-project secret refs; data-plane token on ingest; system-zone queues and buckets closed to sandboxes. Absorbs P4's *fleet scale*, P5's three clone/git-environment cards and P2's stale-branch residual (§19.1) | A run survives losing its harness host and resumes from its checkpoint; an adversarial agent cannot read outside its sandbox, reach a non-allowlisted host, poll a system-zone queue or read a system-zone bucket; 5 concurrent runs across 2 hosts; restarting a run under the same id leaves no stale branch; P5's tidy-up demonstration re-run with its before/after delta recorded |
| **M4** | Console shell and the daily loop (E-95, E-96, E-97) | v13/v14 shell with capability-driven rendering, principal and zone primitives, mode chip; event hints and SSE; Inbox with role routing and plain-language fields; Home; Work board and table with the Mode filter; New work item | Three people in distinct roles: each decision kind reaches only its role; first answer wins across Inbox and Slack; Work filters by project, source and mode |
| **M5** | Chat and read surfaces (E-98, E-99) | Chat threads, cards, confirm; assistant turn workflow; operator MCP re-pointed at the API; gateway artifacts and board reads; Brain → Recall (after OQ-11) | **P7 exit part 1:** a work item started from chat reaches merge with every decision routed by role and recorded with a real principal |
| **M6** | Agent gateway and Company Brain (new) | `kroker-llm` and `kroker-memory` queues; `kroker_agent_gateway`: session tokens, role lock, tool schemas and role table, quotas with "wait", read log, injection filter and quarantine, risky-action escalation for any harness; Kroker's own harness sessions moved behind it; Company Brain service with spaces, permissions, versions, 3-way merge, single-edit and per-session revert, protected-space revert decision; Connected agents and Brain screens; Settings → Quotas and Agent access → Brain spaces | An external Claude Code session connected with a locked role can read and edit Brain within its space grants and quotas and cannot call any other tool; a revert of one agent edit leaves later edits intact; a quarantined document is invisible to every agent; the role table test proves no tool reaches the system zone |
| **M7** | Swarm mode (new; parked spec revived) | `kroker-orchestrator` as a workflow-only queue; `SwarmWorkflow`, `AgentSessionWorkflow`, board claims with leases and evidence, system-zone verdicts, `swarm.checks_undecided` and `agent.risky_action` decisions, Brain-causality reopen, shared merge gate, shadow rosters; Swarm run view; Home and New work item in swarm mode; chain vs swarm in Metrics | **P7 exit part 4:** one swarm with an internal roster and one external session reaches the merge gate with every criterion verified by Kroker or a person; chain replay and benchmark records byte-identical before and after |
| **M8** | Factory and Lab (E-102, E-104, E-103, E-105) | Definitions in the control DB with live pointer; draft → measure → publish for pipelines then agents; shadow mode and `agent.custom`; layered config; proposals measured before applied; **Lab**: registry and lifecycle, dev/validation/hidden case sets and generators, anti-gaming gates, `kroker-eval` and `kroker-hidden` queues with their own worker processes and credentials, on the `microvm` tier with no network, archive with islands, audit heuristics, daily `lab.finalists`, Lab screens including "View as · an agent session" | **P7 exit part 2:** one pipeline or agent change goes draft → measure → publish, with the Lab path (gated → evaluated → finalist → approved → scored → publish) shown once on the Kroker SDLC bench |
| **M9** | Reach (E-108, E-109) | Connections, bindings, access matrix enforced by containment and by the gateway; model routing; automations with triggers through `intake.issue`, shadow → live | **P7 exit part 3:** one automation from an external trigger goes shadow → live |
| **M10** | Hybrid readiness | Control plane and data plane deployed separately; Helm charts; namespace per company; payload codec and codec server; RLS on `company_id`; data-plane gateway and agent gateway on their own origins; P7-OQ-H1 settled | Control plane in one network, data plane in another with outbound connections only; a schema scan finds no class-A column in the control DB; a full chain run and a full swarm run work across the split |

Off the exit path, after M4, in parallel with M5–M9: E-100 live session and
steer, E-101 pull to local, E-106 harness catalogue, E-107 agent builder
(after E-103/E-104/E-109).

M0–M3 are platform work with no new screens. M1 can start as soon as M0's
CI gates are live, and M2 and M3 can run beside M1 because they touch
different code (storage and workers versus the API). M6 needs M3 (sandboxes
behind the gateway) and M4 (principal primitives); M7 needs M6; M8's Lab
needs M6 (proposals arrive through the gateway) but its pipeline half does
not, so M8's draft → publish part can start after M5.

### 19.1 Earlier phases: what P7 absorbs and what must close first

Owner decision, 2026-11-22: P7 starts without closing P3–P6 first. Their
open items are either absorbed by a milestone or run as an engine-quality
track with a deadline inside P7 (tracked in `docs/roadmap/console.md`).

| Open item | From | Goes to |
|---|---|---|
| Fleet scale | P4 | M3 |
| `tidyup-fix-run-needs-github-origin`, `safe-directory-env-ignored-on-clone`, `build-probe-clone-hardlinks-cross-device`; the missing before/after delta | P5 | M3, then the P5 demonstration is re-run |
| Restart under the same workflow id leaves stale `sdlc/*` branches | P2 residual | M3 (deterministic checkpoint branches) |
| Q1 calibration cold start: every SOFT gate behaves as HARD | P3 (SC-6) | Engine track, **before M4** (gate tiles offer "asks if n% sure") |
| Q2 collector verdict masks green contract tests | P4 (SC-1 = 0.60) | Engine track, **before M5** (P7's exit needs a work item to reach merge) |
| Q3 no measurable memory benefit | P3 (SC-4) | Engine track (backend track BE-3), before the Recall screen is integrated; OQ-11 answered without it |
| Swarm mode (parked spec, ADR-22 amendment) | intent 2026-11-11 | M7 |
| Audit depth E-52…E-56 | P6 | After P7 (unchanged) |

---

## 20. ADRs to record

*Recorded in `docs/adr.md` and accepted by the owner at P7 gate 1 on
2026-11-24; none is built.*

| ADR | Title | Amends |
|---|---|---|
| ADR-27 | API-first contract; Django + django-modern-rest for the HTTP layer of both planes | Replaces the FastAPI rows of ARCHITECTURE §13 |
| ADR-28 | Control plane / data plane, three channels, content classes | Extends ADR-26 |
| ADR-29 | Sandbox per code task, no worker affinity; sandbox tiers `script` (Monty) / `container` (rootless + gVisor) / `container-nested` (Sysbox) / `microvm` (Kata, Firecracker) | Supersedes AP-2.6; implements ARCHITECTURE §10's container tier |
| ADR-9 amendment | Eight task queues (§14.4): AP-2.5b's five plus `kroker-light`, `kroker-eval`, `kroker-hidden`; one activity → queue-class authority; drain, not cut over | Extends ADR-9 and E-91 |
| ADR-30 | OIDC identity; every surface acts through the public API as a principal | Absorbs E-94 design; retires the operator verb bridge as a write path |
| ADR-31 | Run read model on Temporal visibility search attributes; event hints for real-time | Retires the E-10 fleet poller |
| ADR-32 | Trust zones; agent sessions as principals; the agent gateway as the only way in for agents | Extends ADR-21's advisory/authoritative split to every agent-written object |
| ADR-33 | Company Brain: versioned documents with per-edit revert; Hindsight as recall built from it | Amends FR-401's memory surface |
| ADR-34 | Swarm as its own workflow family with leases, system-zone verdicts and the chain's merge gate | Implements the ADR-22 amendment; revives the parked swarm spec |
| ADR-35 | Lab: case-set splits, a separate hidden evaluator, only the hidden score publishes | Extends FR-1507 and FR-1513; BENCHMARK.md's held-out oracles |
| ADR-36 | Editions: MIT core plus source-available `ee/`, extension points, capabilities | Changes the repository licence (P7-OQ-6) |

## 21. Risks

| Risk | Mitigation |
|---|---|
| django-modern-rest is alpha (0.17.0, breaking minors monthly) | Exact pin; thin controllers; upgrades as their own PR with the `dmr-upgrade` skill; the contract and schemathesis catch behaviour drift |
| Platform milestones (M0–M3) delay visible features | *Since 2026-11-24:* the frontend track builds every screen on MSW from gate 2, beside the backend's platform stages (`docs/roadmap/p7-delivery.md`) |
| Scope: v14 adds two milestones to P7, and M7 is on its exit path (owner, 2026-11-22) | M6–M7 start after M5; M8's pipeline half runs beside them; the engine-quality track must be closed before M7, since a swarm that reaches merge needs Q2's honest verdicts |
| Visibility limits on custom attributes or query shapes | Attribute list fixed in §13.1 fits the Postgres limits; a derived metrics store is the escape hatch |
| gVisor slows package installs and builds, or breaks a toolchain | M3 measures it on the benchmark corpus; per-tier fallback to rootless + seccomp; `microvm` where KVM exists |
| Sandbox runtime security in compose (container socket access) | Rootless runtime; the launcher is the only component with runtime access; adversarial test in M3 |
| Goodhart: the Lab improves the metric, not the factory | Hidden set with generated variants, gates before runs, multi-metric with the gap, audit, a person approves finalists; the lab-health series in the DRI digest |
| Prompt injection through Brain | Injection filter and quarantine; lab rules read-only; side-effecting tools never take Brain text as permission; risky actions escalate |
| External agents act outside Kroker's sandboxes | They write only to their own branch through the gateway; everything they produce is verified in a Kroker sandbox before any verdict |
| Brain and registry growth (the BitGN 45 GB failure) | Write quotas per session and day, content-addressed bodies, compaction of unreferenced versions, raw logs expire |
| Hidden-set generators are hand work per benchmark | Start with the `deveval-*` cases of the Kroker SDLC bench (P7-OQ-9); a benchmark without generators stays out of the hidden tier |
| Queue rename strands runs on `ai-sdlc` | Old queues stay polled until their last run closes; the doctor reports runs left per old queue |
| Two HTTP stacks during migration | M0 deletes FastAPI at its exit; nothing new is written on it |
| Workflow changes for search attributes and event hints break replay | Patch-gated, replay corpus in CI as for every workflow change |
| Class-B data in a hosted control plane | P7-OQ-H1 answered 2026-11-24: customer-key encryption, class-B fields marked in the contract |

## 22. Open questions

Options, recommendations and the owner's answers for gate 1:
`open-questions.md` (2026-11-24).

*Answered 2026-11-24 (owner) unless marked as being measured; ids renamed from OQ-n to
P7-OQ-n, OQ-11 keeps its PRD number. Under the waterfall every answer is due
at gate 1.*

| # | Question | Answer |
|---|---|---|
| OQ-11 | Memory bank per console project or per repository (PRD) | Per repository; project recall is the union of its repositories' banks; the API is project-scoped either way. Q3 no longer gates gate 1 |
| P7-OQ-H1 | Class-B data in hybrid | Encrypted with a customer-held key, codec-server pattern; class-B fields carry `x-kroker-content-class: B` from gate 2; `KrokerTitle` and title search are self-hosted only |
| P7-OQ-3 | Bundled IdP | Keycloak in an optional `idp` compose profile; licence checked in P7-OQ-6's legal review |
| P7-OQ-4 | Role list, and the library behind roles | Seven fixed Community roles (Owner, Tech lead, Product owner, Developer, Designer, QA, Viewer) as an open enum; custom roles are Enterprise. Implemented by a small core module on Django's async auth API (`Membership`, `ROLE_PERMISSIONS`, an `ahas_perm` backend, a project-scoped manager) behind `AccessControl`; no third-party roles library |
| P7-OQ-5 | Community sandbox default | **Measured 2026-11-24:** `runsc` (gVisor) is the default for the `container` tier: install + test 1.15× `runc`, test results identical; rootless + seccomp is the fallback; Kata stays `microvm` (`measurements/p7-oq5-sandbox-runtimes.md`) |
| P7-OQ-6 | When relicensing to MIT lands | Before the first external install; does not block gate 1 |
| P7-OQ-7 | Local `sdlc run` without a server | No: the CLI always goes through the API; the `dev` compose profile signs in a dev principal |
| P7-OQ-8 | Swarm in P7's exit | *Decided 2026-11-22:* yes (M7, exit part 4) |
| P7-OQ-9 | Lab hidden tier | `deveval-*` cases first; the QA track writes the generators |
| P7-OQ-12 | Temporal priority and fairness keys | **Measured and adopted 2026-11-24 (owner):** both work on the pinned Server 1.32.2 (fairness behind three dynamic configs, per partition); proposed: fairness key = project id, priority internal, neither in the contract (`measurements/p7-oq12-priority-fairness.md`) |
| P7-OQ-10 | Pipeline roles vs swarm roles | Both, on different axes: the five swarm roles are gateway permission roles; a roster entry is (permission role, agent definition) |

---

## 23. Reconciliation with v14

Rev 2 checked v14 against this design. Where they disagreed, this is the
call taken here; each is the author's call for the owner to confirm.

| v14 says | This design | Why |
|---|---|---|
| §16.1: core under MIT | Stays Apache-2.0 until relicensing lands as its own task (P7-OQ-6) | The repository's LICENSE, NOTICE and `pyproject.toml` say Apache-2.0; changing them is a legal act, not a refactor |
| §16.5: Community `SecretsBackend` "encrypted in the database" | Encrypted in the **data** DB, never the control DB | D10: secrets are content-adjacent and must stay in the data plane for hybrid |
| §16.3: "several worker pools", HA and Helm are Enterprise | Multi-host scaling and per-task sandboxes are core; Enterprise sells HA packaging, Helm topology and support | v14 §16.2 itself: agent safety is never paid, and the sandbox is a safety boundary |
| §13.1 ten roles vs §16.3 seven Community roles | Seven fixed in Community; Marketing, Lead and Platform engineer are Enterprise custom roles (P7-OQ-4, owner 2026-11-24) | Needs the owner's list before M1's permission matrix |
| §6.2: "the service rejects writes of those kinds" (scores in Brain) | Enforced structurally: no tool writes the system zone, nothing reads scores from Brain; no content classifier | A classifier on free text is bypassable and produces false refusals |
| §5.5: "paused on a Brain edit" | Requires the gateway's read log (§6.4) | Without recorded reads the causal link cannot be computed |
| §8.5: external sessions get `repo.write (own branch)` | Allowed, with verification always in a Kroker sandbox (§14.2) | External agents run outside Kroker's containment |
