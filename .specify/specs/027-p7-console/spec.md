# Feature Specification: P7 team console (programme specification)

**Feature Branch**: `027-p7-console`

**Created**: 2026-11-24

**Status**: Approved at the spec gate (owner, 2026-11-24): every open question answered as recommended; frozen with the contracts at gate 2

**Input**: User description: "Author the P7 phase-2 specification, slug
027-p7-console" — task brief `.workspace/tmp/2026-11-24-p7-phase2-spec-brief.md`;
charter `docs/roadmap/p7-delivery.md` §3.1.

This is the **one** P7 specification (constitution v1.1.0, Development
Workflow, "Programme delivery"). The three delivery tracks (BE, FE, QA) and
the contract authors read it; after gate 2 it changes only through change
control (`docs/roadmap/p7-delivery.md` §6).

## File map

The spec is split by domain (allowed by the delivery plan §3.1). Every file
is part of the specification; requirement and scenario ids are unique across
all of them.

| File | Covers | Milestones | Epics / FRs |
|---|---|---|---|
| `spec.md` (this file) | scope, vocabulary, principals and roles, cross-cutting rules, the **P7 exit** (parts 1–4 + hybrid) as acceptance scenarios, success criteria, assumptions, open questions, coverage map | all | FR-1500 exit |
| [`spec-identity.md`](spec-identity.md) | sign-in, company, projects, members, roles, the permission matrix, "Who decides" settings, tokens, capabilities and editions, audit, Settings (Project, Instance/Company, You), Where data lives | M0, M1 | E-93, E-94; FR-1501 |
| [`spec-decisions.md`](spec-decisions.md) | every decision kind, routing by role, first answer wins, plain-language card, Inbox, proposals | M4, M5, M6–M8 kinds | E-96, E-105; FR-1502, FR-1503, FR-1513 |
| [`spec-work.md`](spec-work.md) | shell, command palette, toasts, Home, Chat and cards, Work, New work item, run view (Observe), Board tab, live session and steer, pull to local, Artifacts, Recall, Metrics, real-time events, CLI | M0, M4, M5, off-path E-100/E-101 | E-95, E-97, E-98, E-99, E-100, E-101; FR-1504, FR-1505, FR-1506, FR-1515 |
| [`spec-factory.md`](spec-factory.md) | Pipeline (simple view, Detailed editor, Graphs, Compare, Interfaces), draft → measure → publish, shadow and custom steps, Agents and layered config, Harnesses, Agent builder, Automations, Connections, Agent access, Models and keys, Budgets | M8 (pipeline half), M9 | E-102…E-104, E-106…E-109; FR-1507…FR-1512, FR-1514 |
| [`spec-agents.md`](spec-agents.md) | agent sessions and the agent gateway, Connected agents, Quotas, Company Brain, Swarm mode and the Swarm run view, Lab | M6, M7, M8 (Lab) | v14 §5.5, §6.2, §8.5, §17; ADR-32…ADR-35 |
| [`spec-platform.md`](spec-platform.md) | planes, channels, content classes, trust zones as enforced properties; storage, backup, restore; sandboxes and execution; queues; resilience; hybrid readiness | M0, M2, M3, M10 | ADR-27…ADR-29, ADR-9 amendment, ADR-31 |
| [`traceability.md`](traceability.md) | every functional requirement → the acceptance scenarios, or the check or inspection, that verify it | — | — |
| [`contract-review.md`](contract-review.md) | the pre-crew contract skeleton (`api/CONVENTIONS.md`, `api/control-plane/openapi.yaml`, 87331539) checked against concept.md §11 and this spec; every deviation as an open contract question | — | p7-delivery §3.2 |

Sources of record: `.specify/assessments/production-console/` (concept.md,
decision.md §19–§23, open-questions.md — every answer binding),
`docs/adr.md` ADR-27…ADR-36 and the ADR-9 amendment, `ROADMAP.md` §Console
(FR-1501…FR-1515), `docs/roadmap/console.md` (E-93…E-109, Q1–Q3), and the v14
screen spec (local reference; cited as *v14 §n*). Where v14 and a gate-1
answer disagree, the gate-1 answer wins and the conflict is listed in
§Reconciled conflicts.

## Scope

**In scope.** The content of milestones M0–M10 (decision.md §19); every
screen of v14 marked Exists, Partial, Planned or New, except the exclusions
below; the five key flows of concept.md §18; every decision kind; the
permissions of the seven Community roles and the five agent permission
roles; the P7 exit, parts 1–4, and the hybrid-readiness check.

**Out of scope (P8 or later, or never built in P7).**

- Hosted multi-tenant operation, self-serve sign-up, billing and metering
  (P8); the outcome loop (P9); mobile clients.
- Remote MCP over OAuth 2.1 with SSO (E-60, P8); minted per-run repository
  tokens (E-59, P8); the model proxy and a key vault (P8). In P7 credentials
  reach sandboxes as an allowlisted environment.
- Memory edit and forget (FR-1007, P8); audit depth E-52…E-56 (after P7).
- v14 fields marked *planned* with no backend: Advisor, Sub-agents, Own
  notebook, Tool call judge, "Learns from corrections", the SDK harness
  ("Your agent · SDK"), "Kroker models" as a model source.
- Enterprise behaviour behind `ee/` is specified only as far as the core
  must expose an extension point and a capability flag for it (v14 §16.3,
  §16.5); Enterprise screens and rules are not acceptance-tested in P7
  except "absent when the capability is off".
- Synthetic values in the prototype (counts, costs, percentages, health
  values, usage lines) are **not** requirements; a screen shows real data
  or an empty state.

## Vocabulary

| Term | Meaning in this spec |
|---|---|
| Company | The one organisation an install serves. In Community the company layer of configuration is the **instance** (v14 §16.4) |
| Project | People plus a goal; binds repositories and tools. Every work item, chat, decision, artifact and metric carries exactly one project |
| Principal | Anyone who acts. Three kinds: **person**, **Kroker** (the system), **agent session** |
| Role | A person's role **in one project**: Owner, Tech lead, Product owner, Developer, Designer, QA, Viewer. Owner is also company-wide. The list is an open set: Enterprise adds custom roles without breaking clients |
| Permission | A fine-grained right (`work.start`, `decision.answer`, `pipeline.publish`, …). Roles map to permission sets (spec-identity.md §Permission matrix) |
| Agent permission role | What the agent gateway lets a session do: researcher, builder, reviewer, auditor, coordinator. One per session, locked. Shown in the UI as **"Can do"** |
| Agent definition | A registry agent (clarify, architect, dev, reviewer, qa, …). Shown in the UI as **"Agent"**. A swarm roster entry pairs a permission role with an agent definition (P7-OQ-10) |
| On behalf of | The project or named person whose budget and permissions bound an agent session |
| Work item | The console's name for one run plus its provenance (source, external reference, project, waiting-on). Its id is the run id (OQ-S2) |
| Run mode | `chain` (a pipeline graph) or `swarm` (a goal with acceptance criteria). Every run has exactly one |
| Decision | Something a person must answer, opened by a workflow or a service, routed to a role by its **decision kind** |
| Content class | A: customer content; B: work metadata — written by people, or published by a workflow (cards, model-written chat, proposals; FR-CHT-012); C: configuration; D: identity and audit (concept §6.3) |
| Trust zone | **Agent zone** (agents and people may write) or **system zone** (only Kroker writes, and people where a decision is theirs) (concept §6.4) |
| Draft → measure → publish | The only way a pipeline or agent definition changes; runs pin the version they started with |
| Shadow | A step, agent, automation or roster that runs and records but does not route, block, open decisions, post externally or reach merge |

## Principals, roles and agent roles (binding decisions)

- **PR-1** Three principal kinds exist: person, Kroker, agent session. Every
  write the system records — decision answers, claims, evidence, Brain
  edits, experiments, audit rows, chat messages — stores its principal; an
  agent-session principal also stores its permission role, model family and
  on-behalf-of.
- **PR-2** Seven fixed Community roles: Owner (per project and
  company-wide), Tech lead, Product owner, Developer, Designer, QA, Viewer
  (P7-OQ-4). v14's Marketing, Lead and Platform engineer are not Community
  roles; they are examples of Enterprise custom roles.
- **PR-3** Decision-answer operations accept **person** principals only. An
  agent session gets a refusal; Kroker never answers a decision that is
  routed to a role.
- **PR-4** One agent permission role per session, locked by the gateway for
  the session's life; another role needs another connection (v14 rule 17).
- **PR-5** An agent session never exceeds its on-behalf-of: for a person,
  its rights are the role's tools intersected with that person's project
  permissions; for a project, the role's tools intersected with the
  project's agent-access grants.
- **PR-6** No self-review: a reviewer or auditor session never judges work
  produced by its own session or by a session of the same model family
  (ADR-6 extended, v14 rule 18).
- **PR-7** Every surface — browser, CLI, MCP clients, chat, Slack —
  acts through the public API as a principal. The CLI has no serverless
  mode; the `dev` install profile signs in a development person
  automatically (P7-OQ-7). Internal tools that are not product surfaces
  (the benchmark corpus and record tooling, replay, doctor) act as the
  Kroker principal and are named in the plan. Starting and scoring a
  benchmark from the CLI are API operations **authorised as the calling
  person** and **executed as the Kroker principal** (FR-CLI-001,
  FR-CLI-003).

## Cross-cutting rules

These hold on every screen and every surface. Each is a requirement.

- **FR-X-001 Kroker proposes, a person confirms.** No run, pipeline,
  version, proposal or automation changes state from chat or the assistant
  without a person's confirm action; the confirm executes as that person
  (v14 rule 1).
- **FR-X-002 Routed to roles.** A decision reaches every person who holds
  its mapped role in the decision's project, on every surface (Inbox, the
  task's chat, the swarm view, bound notification channels); the first
  answer wins and records its principal (v14 rule 2).
- **FR-X-003 Versions are pinned.** A run pins the pipeline version, the
  agent configuration and the layered overrides it started with; publishing
  or making an older version live affects only runs started afterwards
  (v14 rule 4).
- **FR-X-004 Shadow first.** New steps, agents, automations and swarm
  roster templates start in shadow (v14 rules 6, 22).
- **FR-X-005 ADR-6.** A checker never runs on the model family of the role
  that writes code; checked by model identity, not by provider name; the UI
  blocks the choice and offers a fix (v14 rule 7).
- **FR-X-006 Scope of data.** Every list, counter and search is limited to
  the projects the principal belongs to; "All projects" is the union of
  memberships; nothing outside a principal's projects is ever returned or
  counted (v14 rule 12).
- **FR-X-007 Stuck work is visible.** Any item waiting on a person shows who
  in Work, the chat list ("you"), Home and Inbox (v14 rule 13).
- **FR-X-008 Two run modes, one trust layer.** Chain and swarm share checks,
  decisions and the merge gate; the mode is shown wherever a run appears
  (v14 rule 14).
- **FR-X-009 No agent judges.** No surface offers an agent principal a
  control that writes a score, approval, verified status, registry entry or
  lab rule; the API refuses such writes from agent principals (v14 rule 15).
- **FR-X-010 Every action names its principal** (v14 rule 16), rendered with
  the principal display of v14 §0: person round with initials; Kroker
  square filled; agent session square dashed with monospace id, an "agent"
  chip and "on behalf of ‹project or person›".
- **FR-X-011 Zones are labelled.** Where a value from either trust zone is
  shown, its zone is visible: agent zone dashed, "Agent zone · agents may
  write"; system zone solid, "System zone · only Kroker writes", with
  "Verified by Kroker" or "Verified by ‹person›" (v14 §0).
- **FR-X-012 Toasts say what changed and for whom.** Every write ends in a
  confirmation naming its effect ("new runs use it", "running ones keep
  theirs"); success messages last 2.8 s, errors 5.2 s (v14 §1.3).
- **FR-X-013 Platform-neutral.** Shortcuts are written Mod+‹key› and shown as
  "Ctrl+" on Windows and Linux and "⌘" on macOS; no shortcut uses a
  combination the browser or OS reserves; wording names no OS product
  (v14 §0).
- **FR-X-014 Capabilities, not editions.** The console renders from the
  capability set the server reports (edition, flags, limits). Enterprise
  controls are absent, not disabled, when their capability is off; one
  Settings page, Organization, names what Enterprise adds. An operation that
  belongs to an off capability answers "not found" (v14 §16.4).
- **FR-X-015 Never paid.** Agent safety (containment, gates, the ADR-6
  check, secret redaction, sandboxes, the agent gateway's role lock and
  quotas) and agent quality (benchmarks, measurement, shadow mode, the Lab
  including the hidden set) are Community features (v14 §16.2).
- **FR-X-016 Unknown values render.** Lists of kinds that grow (decision
  kinds, sources, trigger kinds, roles, run states) render an unknown value
  instead of failing: as a neutral chip showing the raw value, with no
  action attached to it.
- **FR-X-017 Class-B text goes through one decode point.** Every
  class-B text field, whoever wrote it (titles, chat messages from people,
  agents or Kroker, decision titles, leads and facts, proposal text;
  FR-CHT-011, FR-CHT-012, FR-DEC-045) is marked as class B in the contract and rendered through a
  single decode step that does nothing in self-hosted and decodes with the
  customer's key in hybrid (P7-OQ-H1).
- **FR-X-018 Synthetic numbers are not shipped.** A screen with no real data
  for a block shows its empty state, never a placeholder value.

## User Scenarios & Testing *(mandatory)*

The domain files hold the per-screen stories. In the domain files the
**acceptance scenario is the unit of test**: stories only group
scenarios, carry a priority where the grouping is a deliverable on its
own, and the QA track maps tests to scenario ids (QA-1). Every functional
requirement is traced to its scenarios, or to the inspection or check
that verifies it, in [`traceability.md`](traceability.md). The stories below are the
**P7 exit** (decision.md §19, delivery plan §7) and are the acceptance
tests of the programme. All run in **one project with at least three people
in distinct roles** — the fixture is: Pat (Product owner), Tess (Tech lead),
Dana (Developer), Olga (Owner), plus Vic (Viewer) for negative checks.

### User Story 1 — Work started from chat reaches merge (Priority: P1) — exit part 1

A Product owner describes work in chat; Kroker proposes a "Queue work" card;
the person confirms; the run proceeds through its gates; every decision
reaches only the role that owns it and records the person who answered; the
run ends merged.

**Why this priority**: it is the daily loop the console exists for, and the
first P7 exit check (M5).

**Independent Test**: on the integrated stack with the fixture project, run
the scenario end to end through the browser and through the CLI, and read
the run's decision record.

**Acceptance Scenarios**:

1. **AS-EXIT1-01** — **Given** Pat is signed in and has a chat open in the
   fixture project, **When** Pat sends "Add CSV export to billing",
   **Then** a Kroker "Queue work" card appears in the thread within the
   real-time budget (SC-004) with rows work, graph, mode and budget, and no
   run exists yet.
2. **AS-EXIT1-02** — **Given** the card from AS-EXIT1-01, **When** Pat
   confirms it, **Then** a run starts in the fixture project with source
   `chat`, it appears in Work and the sidebar counter, the thread shows the
   system line "Pat queued work", and the audit log records Pat as the
   principal of the start.
3. **AS-EXIT1-03** — **Given** the run reaches `gate.plan`, **When** the
   decision opens, **Then** it appears in Tess's Inbox "For me" and in the
   task's chat, it does **not** appear in Dana's or Vic's "For me", and it
   appears in every member's "My projects" tab with "waiting on Tess".
4. **AS-EXIT1-04** — **Given** the open `gate.plan` decision, **When** Tess
   approves it in Inbox and a second Tech lead answers "reject" seconds
   later through a bound Slack channel, **Then** the run continues on
   Tess's approval, the second answer is recorded as late, and every
   surface shows "decided by Tess · approve".
5. **AS-EXIT1-05** — **Given** the run reaches the clarify step with a
   question, **When** the question opens, **Then** it reaches Pat only (the
   Product owner by default), and Pat's answer is delivered to the run.
6. **AS-EXIT1-06** — **Given** the run reaches the merge gate, **When** Tess
   approves merge, **Then** the run ends `completed` with a merged pull
   request, and the run's decision record lists, for each decision, its
   kind, the role it was routed to, the answering person and the time.
7. **AS-EXIT1-07** — **Given** any decision of this run is open, **When** an
   agent-session token or Vic's token tries to answer it, **Then** the
   answer is refused (agent: not a person; Viewer: not in the mapped role)
   and the decision stays open.
8. **AS-EXIT1-08** — **Given** the same flow, **When** it is driven from the
   CLI with Pat's personal access token (start, list, answer), **Then** the
   same records result, with Pat as the principal, and no CLI command
   reaches the run without going through the API.

*Conditional:* this story needs the collector to report honest verdicts
(engine item **Q2**) for the run to reach merge; gate tiles that offer
"asks if n% sure" need **Q1**. See §Engine-quality dependencies.

---

### User Story 2 — A pipeline or agent change goes draft → measure → publish, with the Lab path once (Priority: P2) — exit part 2

A Tech lead changes a pipeline (or an agent), measures the draft against the
live version, sees the result as a decision and publishes; separately, one
Lab experiment walks the full lifecycle to a published version.

**Why this priority**: it is how the factory changes safely (M8), second
exit check.

**Independent Test**: on the integrated stack, edit the fixture project's
pipeline, measure on benchmark cases, publish, then start a run and inspect
which version it pinned; run one Lab experiment on the Kroker SDLC bench.

**Acceptance Scenarios**:

1. **AS-EXIT2-01** — **Given** Tess opens Factory → Pipeline with no draft,
   **When** Tess changes the gate policy of Plan, **Then** a draft exists
   with "1 unpublished change", the live version is unchanged and running
   work is unaffected.
2. **AS-EXIT2-02** — **Given** the draft, **When** Tess presses Measure,
   **Then** a measurement starts comparing the draft against the live
   version on benchmark cases, and when it finishes a decision with before
   → after per metric reaches the role mapped for the measurement kind
   (OQ-S5).
3. **AS-EXIT2-03** — **Given** a run R1 is in flight on the live version,
   **When** Tess publishes the draft, **Then** a new version becomes live,
   R1 keeps its pinned version to the end, a run R2 started afterwards pins
   the new version, and the audit log records Tess and the policy diff.
4. **AS-EXIT2-04** — **Given** the same steps attempted by Dana
   (Developer), **When** Dana presses Publish, **Then** publishing is
   refused (Developer does not hold `pipeline.publish`) and the draft
   stays.
5. **AS-EXIT2-05** — **Given** a researcher session proposes and submits an
   experiment on the Kroker SDLC bench, **When** the Lab processes it,
   **Then** its lifecycle shows, in order, gated → evaluated → finalist →
   approved → scored, each transition naming the principal that wrote it
   (the Kroker principal — the Lab workflow or an evaluator acting as
   Kroker — except "approved", which names the person who answered
   `lab.finalists`).
6. **AS-EXIT2-06** — **Given** the scored experiment beats the live
   version on the hidden score, **When** a person chooses "Publish as a new
   version (draft)", **Then** a draft is created and published through the
   same draft → publish path (AS-EXIT2-03), and no agent principal could
   have performed any of the approve, score or publish steps.

---

### User Story 3 — An automation from an external trigger goes shadow → live (Priority: P2) — exit part 3

**Why this priority**: third exit check (M9); proves reach beyond the
console.

**Independent Test**: bind an issue tracker to the fixture project, create
an automation on its trigger, observe shadow behaviour, make it live,
observe live behaviour.

**Acceptance Scenarios**:

1. **AS-EXIT3-01** — **Given** Olga has connected an issue tracker and Tess
   has bound it to the fixture project, **When** Tess creates an automation
   "issues labelled kroker → triage picks the graph", run as the Kroker
   service with Olga as budget owner, **Then** it is listed in Yours in
   shadow with its trigger, action, run-as and budget owner.
2. **AS-EXIT3-02** — **Given** the shadow automation, **When** a labelled
   issue arrives, **Then** a run is recorded with source set to the
   tracker and its external reference, and nothing is posted to the
   tracker, no decision opens and the route is not changed by the shadow
   automation.
3. **AS-EXIT3-03** — **Given** Tess makes the automation live, **When** the
   next labelled issue arrives, **Then** a live run starts in the fixture
   project, shows the issue's reference in Work, opens decisions routed by
   role, and the audit log records Tess as the principal of "go live".

---

### User Story 4 — A swarm with an internal roster and one external session reaches the merge gate (Priority: P1) — exit part 4

**Why this priority**: the owner put swarm mode on P7's exit (P7-OQ-8);
it exercises the agent gateway, trust zones and verdicts (M6, M7).

**Independent Test**: start a swarm in the fixture project with a standard
roster (not a new template, so not in shadow) that allows people's
connected agents; connect one external MCP session as builder on behalf of
Dana; let it run to the merge gate; inspect every criterion's verifier.

**Acceptance Scenarios**:

1. **AS-EXIT4-01** — **Given** Tess opens New work item, picks Swarm, enters
   a goal and three acceptance criteria, the standard roster, bounds and
   "Also people's connected agents", **When** Tess presses Start swarm,
   **Then** a swarm run starts with mode `swarm` and the swarm view opens.
2. **AS-EXIT4-02** — **Given** Dana creates a connection as builder on
   behalf of Dana and an external client uses it, **When** the session
   claims a task, **Then** the claim names the session, carries a lease
   expiry, and the session can call only the builder tools.
3. **AS-EXIT4-03** — **Given** the external session posts evidence on a
   task, **When** Kroker verifies it, **Then** the verification ran in a
   Kroker sandbox against the session's own branch, and the task moves to
   "Verified by Kroker" or "Rejected by Kroker" written by the Kroker
   principal — never by the session.
4. **AS-EXIT4-04** — **Given** a criterion no deterministic check can
   decide, **When** Kroker opens "Checks could not decide", **Then** it
   reaches the Tech lead role, and Tess's answer marks the criterion
   "Verified by Tess (person)".
5. **AS-EXIT4-05** — **Given** every criterion is verified by Kroker or a
   person, **When** the swarm reaches the merge gate, **Then** the merge
   banner appears, the same merge gate a chain ends at is open for the
   Tech lead, and Tess's "Approve merge" completes the swarm with Tess
   recorded.
6. **AS-EXIT4-06** — **Given** the chain replay corpus and benchmark records
   from before swarm mode, **When** they are replayed after swarm mode
   lands, **Then** they are byte-identical.

---

### User Story 5 — Full chain and swarm runs across the control/data split (Priority: P3) — hybrid readiness

**Why this priority**: P7 is hybrid-*ready* (M10); the exit includes one run
of each mode across the split.

**Independent Test**: deploy the control plane in one network and the data
plane in another that permits outbound connections only; run one chain and
one swarm; scan the control store.

**Acceptance Scenarios**:

1. **AS-HYB-01** — **Given** the split deployment, **When** a chain run is
   started from the console, **Then** it completes through merge, with
   every data-plane component reaching the control plane only by outbound
   connections and no connection opened from the control plane into the
   data plane.
2. **AS-HYB-02** — **Given** the split deployment, **When** a swarm run is
   started, **Then** it reaches the merge gate as in User Story 4.
3. **AS-HYB-03** — **Given** the control-plane store after both runs,
   **When** a schema and content scan runs, **Then** it finds no field of
   content class A, and every class-B field is stored encrypted with the
   customer-held key.
4. **AS-HYB-04** — **Given** a person viewing a work-item title and a chat
   message in the browser, **When** the page renders, **Then** the text is
   decoded through the codec endpoint inside the customer network, and
   title search is not offered (self-hosted only).

### Edge Cases

- A decision is answered on two surfaces at the same time: the workflow
  keeps the first, records the second as late, and both surfaces converge
  on "decided by ‹first›" (FR-DEC-006).
- A person's role changes while a decision is open: routing is read at
  read time, so the decision moves to the new role-holders at once; an
  answer from someone who lost the role is refused (FR-DEC-004).
- The last holder of a mapped role leaves the project: the decision stays
  open, shows "no one holds ‹role›" to Owners, and the "Who decides" page
  flags the gap (FR-DEC-013).
- An agent session is revoked mid-claim: its open claims return to Open and
  its Brain edits stay revertible (FR-GW-008).
- The real-time stream drops: the console reconnects, resumes from the last
  event it saw, refetches what changed, and never shows a stale "pending"
  as answered or the reverse (FR-RT-003).
- A run started before P7 has no project: it is shown in the "No project"
  bucket (OQ-S6), never silently assigned.
- The licence expires: Enterprise settings become read-only after the
  grace period; running work never stops (FR-ID-042).
- A swarm reaches a bound while evidence is being verified: no new claim
  starts; the verification in flight finishes and its verdict is written
  (FR-SWM-014).

## Requirements *(mandatory)*

Functional requirements live in the domain files with these prefixes:
FR-ID (identity and settings), FR-DEC (decisions), FR-SH, FR-HOME, FR-CHT,
FR-WRK, FR-RUN, FR-RD, FR-RT, FR-CLI (work and reads), FR-FAC, FR-AGD,
FR-HRN, FR-BLD, FR-AUT, FR-CON (factory and reach), FR-GW, FR-BRN, FR-SWM,
FR-LAB (agent layer), FR-PLT, FR-HYB (platform). Cross-cutting rules are
FR-X-001…FR-X-018 above; principal rules PR-1…PR-7.

### Exit requirements

- **FR-EXIT-001** The P7 exit (User Stories 1–4) MUST be demonstrated on the
  integrated system in one project with at least three people in distinct
  roles, and recorded in `verification.md`.
- **FR-EXIT-002** The hybrid check (User Story 5) MUST be demonstrated on
  the split-plane deployment.
- **FR-EXIT-003** Every milestone exit check of decision.md §19 MUST exist
  as an automated test in the QA track, mapped to the acceptance scenario
  ids of this spec (QA-1, QA-6). Every clause has a scenario in this spec;
  none is left to the delivery plan. The three clauses added at the spec
  review are M0 "every CI contract gate live" → AS-PAR-02, M3 "P5's tidy-up
  demonstration re-run with its before/after delta" → AS-PLT-10, and M4
  "Work filters by project, source and mode" → AS-WRK-07.

### Engine-quality dependencies (conditional requirements)

Requirements that depend on an engine-quality item are marked
**[Conditional: Qn]**. They are part of the frozen spec, but their
acceptance waits until the item closes in the backend track (BE-3).

| Item | What depends on it | Must close before |
|---|---|---|
| **Q1** calibration cold start | SOFT gate behaviour and the "Asks if ‹n›% sure" gate tiles (FR-WRK-014, FR-FAC-012) | integration (phase 4), and before the decision services (BE-5) |
| **Q2** collector verdict from the contract test | a work item reaching merge (User Story 1), the swarm's verification of test criteria (FR-SWM-008) | integration (phase 4) |
| **Q3** memory benefit measured | the Recall tab and any claim that recall helps (FR-BRN-020) | integration of the Recall screen |

### Key Entities

- **Company**: the install's organisation; holds connections, model
  sources, budgets, templates, the licence.
- **Project**: name, goal, colour, bound repositories and tools, members
  with a role each, a "Who decides" table, quotas, agent-access grants.
- **Person (member)**: identity from the identity provider; per-project
  role; personal tokens; per-user state (theme, pins).
- **Agent session**: id, client, internal/external, permission role
  (locked), model family, on-behalf-of, granted tools, quotas, state
  (waiting for the first call, live, ended, revoked).
- **Work item / run**: run id, mode, title (class B), source and external
  reference, project, pinned versions, outcome, waiting-on, cost, elapsed.
- **Decision**: kind (open set), run, project, routed role, lead and facts
  (class B), answer options with their outcomes, technical details, state,
  answering principal, late answers.
- **Chat thread**: messages (person, Kroker, agent, system), cards, decision
  cards (references), participants, visibility, pin.
- **Pipeline / agent definition and version**: content-addressed versions,
  a live pointer, at most one draft per definition and scope.
- **Measurement**: draft vs live on named cases, per-metric before → after,
  verdict.
- **Proposal**: now, proposed, why, state, measurement, verdict.
- **Automation**: trigger, action, run-as, budget owner, shadow or live,
  on/off, runs.
- **Connection and binding**: company-level connection metadata and secret
  reference; per-project binding; agent-access grant (role × tool).
- **Swarm**: goal, criteria, roster entries (permission role, agent
  definition), bounds and usage, board tasks, claims with leases, evidence,
  verdicts with their verifier principal.
- **Brain space, document, version**: permissions per agent role, quota,
  versions with author principal, diff, flags and reverted-by; quarantine
  items; read log.
- **Experiment, case set, lab rules**: as v14 §17 Data; transitions are
  system-zone rows.
- **Audit entry**: principal, action, object, project, time, policy diff.

## Non-functional requirements

PRD §7 mapped (carried, tightened, or out of P7), plus what the screens and
the platform need.

| Id | Requirement | Source | Verified by |
|---|---|---|---|
| NFR-P7-01 | No run state is lost on a restart of any service; a run waits on a person for **at least 7 days**; gate deadlines (auto-reject) are policy settings whose default is never under 7 days | PRD NFR-1 (carried) | AS-PLT-01, AS-PLT-02; QA-5 7-day wait with a time-skipped engine |
| NFR-P7-02 | Capacity: P7's exit proves 5 concurrent runs on 2 sandbox hosts (SC-007); the PRD's 50 runs / 200 harness tasks stay the v1 target, reached by adding hosts, and are **not** a P7 acceptance check | PRD NFR-2 (deferred beyond the exit) | AS-PLT-03; FR-PLT-033 |
| NFR-P7-03 | Surfaces reflect a change within 2 s in 95% of cases (tightens 5 s); an answer takes effect in the run within 2 s | PRD NFR-3 (tightened) | SC-004; AS-RT-01 |
| NFR-P7-04 | Every artifact, decision (with principal and channel), retry and cost item is reconstructible from run history, the artifact store and the audit log | PRD NFR-4 and NFR-6's auditability half (carried); NFR-6's cache-hit half is unchanged by P7 (no memoization change) | FR-DEC-008, FR-ID-070; QA-6 reconstruction check; AS-EXIT4-06 (replay and records byte-identical) |
| NFR-P7-05 | Secrets never appear in prompts, history, memory, Brain, logs or examples; retains are scrubbed before storage | PRD NFR-5 (carried) | FR-GW-005, FR-CON-006, FR-BRN-021; QA-4 secret-canary check |
| NFR-P7-06 | Self-hostable with no mandatory SaaS | PRD NFR-7 (carried) | FR-PLT-017; FR-PLT-025 |
| NFR-P7-07 | Tenant isolation: one company per install in P7; between projects of one company no data path exists outside membership (FR-X-006), proven by an adversarial cross-project read; between companies, hybrid adds row-level isolation and a namespace per company | PRD NFR-8 (carried as project isolation; multi-tenant is P8) | AS-ID-02; FR-HYB-002; QA-4 |
| NFR-P7-08 | Every connected repository is hostile input; its code runs only in a sandbox tier, never in `process` under `prod` | PRD NFR-9 (carried) | FR-PLT-022, FR-PLT-023, AS-PLT-07 |
| NFR-P7-09 | Assessment reproducibility is unchanged by P7 | PRD NFR-10 (out of P7 scope: no assessment change) | — |
| NFR-P7-10 | Recovery: backups at least daily (RPO ≤ 24 h); a restore of the reference stack completes within 2 h (RTO); the upgrade command takes a backup first, and a failed migration leaves the previous version running | — | AS-PLT-05; FR-PLT-017, FR-PLT-018 |
| NFR-P7-11 | Retention: run history and artifacts until deleted by a person (P7 has no purge); audit append-only, kept; event hints 24 h; harness session raw events compacted at checkpoints; Brain history never deleted (compaction only, FR-BRN-011) | concept §13.3, §21 | FR-RT-003, FR-BRN-011 |
| NFR-P7-12 | Accessibility: every new screen is operable by keyboard alone with visible focus, meets WCAG 2.2 AA contrast, and names every control for screen readers | — | FE component tests; QA-3 axe scan per screen |
| NFR-P7-13 | Browsers, the two latest versions of each: Chrome, Edge and Firefox on Windows and Linux; Chrome, Edge, Firefox and Safari on macOS. Desktop layouts from 1280 px wide, usable at 1024 px | v14 §0 | QA-3 browser matrix |
| NFR-P7-14 | Language: English only in P7 (v14 §0); no localisation | v14 §0 | — |
| NFR-P7-15 | Latency budgets: list and detail reads p95 under 500 ms at the exit fixture's scale; starting work acknowledged within 1 s | — | QA-5 timing run |

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001** All four P7 exit parts and the hybrid check pass on the
  integrated system, each recorded with its run ids and principals.
- **SC-002** In the exit project, 100% of decisions recorded for the exit
  runs carry a person principal who held the mapped role at answer time,
  and 0 decisions were answered by an agent or by someone outside the
  mapped role.
- **SC-003** For every operation and every role (and for an agent
  principal and an anonymous caller), the generated permission test
  returns the outcome this spec's matrix states: 100% agreement, 0
  operations without a declared permission.
- **SC-004** A change a person makes (an answer, a confirm, a new work
  item) is visible to the other people looking at the same project within
  2 seconds in 95% of cases on the compose stack.
- **SC-005** A person reaches their next decision from any screen in at
  most 2 actions (sidebar Inbox or the palette), and Home shows up to 5
  items waiting on them without scrolling.
- **SC-006** Every screen of the file map has a working state against the
  contract mocks before integration, and every one of them renders with an
  agent principal without any score, approve, verify, registry or
  lab-rule control (rule 15 test: 0 violations).
- **SC-007** Losing any single service or one of two sandbox hosts during a
  run loses no run: the run resumes and completes (5 concurrent runs on 2
  hosts).
- **SC-008** A restore of the last backup into a fresh stack completes and a
  smoke run passes, in CI, on every change to storage.
- **SC-009** Adversarial checks — escaping a sandbox, reaching a host that
  is not allowlisted, reaching a system-zone queue or bucket, injecting
  instructions through Brain, an agent principal on a decision endpoint —
  all fail closed: 0 successes.
- **SC-010** The core suite passes with the Enterprise directory deleted.

## Assumptions

- One company per install in P7; the company layer is the instance in
  Community (v14 §16.4).
- People sign in through any OIDC provider; installs without one may run
  the bundled identity provider profile (P7-OQ-3). Local accounts and
  invite by email are the bundled provider's.
- A bound Slack (or other notification) channel can map a Slack user to a
  Kroker person; an answer from an unmapped user is refused, never
  attributed to a guessed person.
- Real-time hints carry ids only; content is always refetched through the
  API or the data-plane gateway.
- The Kroker SDLC bench and the `deveval-*` cases (with QA-written
  generators) are the benchmark and hidden-tier corpus (P7-OQ-9).
- Budgets are in US dollars; cost is "unpriced" for a harness that does
  not report cost.
- Default quotas and bounds are v14's values (spec-agents.md); they are
  settings, not constants.
- The permission matrix in spec-identity.md is this spec's proposal for
  the roles' defaults: the sources fix the role list and "Who decides",
  not every role × permission cell (OQ-S8).

## Reconciled conflicts (sources disagree; the binding answer applies)

| Topic | v14 says | Binding source | This spec |
|---|---|---|---|
| Role list | §13.1: ten roles | P7-OQ-4 | seven Community roles; Marketing, Lead, Platform engineer are Enterprise custom roles |
| `gate.plan` decider | §3 Review row, §7.3: Product owner | P7-OQ-4 default "Who decides" | Tech lead by default; any project may map it to Product owner |
| Deploy decider | §7.3: ✋ QA | P7-OQ-4 | Tech lead by default; editable per project |
| `lab.finalists` decider | "DRI" | P7-OQ-4 lists no DRI role | default role per OQ-S1; "DRI" is the UI word for whoever holds that role |
| Brain rejects writes of scores | §6.2 "service rejects" | decision.md §23 | enforced structurally (no tool writes the system zone; nothing reads scores from Brain); no content classifier |
| Secrets "encrypted in the database" | §16.5 | decision.md §23 | encrypted in the **data** store, never the control store |
| Multi-host, sandboxes | §16.3: several worker pools Enterprise | decision.md §23 | multi-host and per-task sandboxes are Community; Enterprise sells HA packaging and support |
| Benchmark commands | — (P7-OQ-7 names "benchmark start/score" as CLI commands **and** "benchmarks" as internal tooling) | P7-OQ-7 | Both halves hold: benchmark start and score are API operations, authorised as the calling person (`pipeline.measure`, audited with that person), and the benchmark run executes as the Kroker principal, because benchmarks stay internal tooling (FR-CLI-001, FR-CLI-003; orchestrator ruling at the spec review) |
| Core licence | §16.1: MIT | P7-OQ-6 | stays Apache-2.0 until relicensing before the first external install; no P7 acceptance depends on it |
| `GET /api/capabilities` | §16.4 | concept §11.2 | the capability read lives under the versioned control-plane base |

## Open questions for the spec gate

**Answered (owner, 2026-11-24):** every recommended option below was
accepted and is binding. Numbers OQ-S3 and OQ-S4 were retired during
drafting (folded into OQ-S2 and the contract review) and are not used.
Contract-shape questions are in [`contract-review.md`](contract-review.md).

| # | Question | Options | Decision |
|---|---|---|---|
| OQ-S1 | Which role decides `lab.finalists` (v14: "DRI", not a role) | (a) Owner by default, editable; (b) Tech lead by default; (c) a named person per project | (a) |
| OQ-S2 | Is a work item the run, or its own object | (a) one id = the run id; (b) separate work-item object that may exist before or across runs | (a) |
| OQ-S5 | Is "measurement finished, publish?" a routed decision kind | (a) yes, routed by "Who decides" (default Tech lead), answering Publish publishes as that person; (b) a notification row only | (a) |
| OQ-S6 | How pre-P7 runs without a project appear | (a) read-only "No project" bucket for the Owner only; (b) visible to every member | (a) |
| OQ-S7 | A swarm roster with no reviewer of another model family than its builders | (a) refuse to start; (b) start and open "Checks could not decide" for every review criterion | (a) |
| OQ-S8 | The permission matrix's cells beyond role list and "Who decides" | (a) accept the matrix in spec-identity.md; (b) owner edits cells before gate 2 | (a) |
| OQ-S9 | Deny-on-timeout window for tool escalations and risky actions | (a) the run's existing escalation timeout; (b) a project setting with a default | (b), default 30 minutes |
| OQ-S10 | What reverting a Brain version reopens in a swarm (skeptic S4) | (a) reopen tasks whose rejection named it **and** re-verify tasks verified on evidence that read it, merge gate blocked meanwhile; (b) reopen rejected tasks only; (c) also reopen verified tasks to Open | (a) — FR-SWM-017 |
| OQ-S11 | Idle limit for a swarm waiting only on a person (skeptic S5) | (a) 14 days, a project setting; (b) 7 days; (c) none | (a) — FR-SWM-013 |
| OQ-S12 | External sessions as reviewer or auditor, whose model family is self-declared (skeptic, unlisted 1) | (a) allowed, but a declared family never counts as the independent review; (b) external sessions limited to builder and researcher; (c) trusted as declared | (a) — FR-GW-012 |
| OQ-S13 | Default role for a triage hold ("hold for a person", v14 §11), which no source maps | (a) Tech lead; (b) Product owner | (a) — spec-decisions.md catalogue |

## Coverage map

### By functional requirement → acceptance scenario

The FR → AS column lives in [`traceability.md`](traceability.md) (314
rows, generated and checked: every FR once, every cited scenario exists;
it would push this file past the 1000-line ceiling). Requirements no
scenario can show are traced to the named check, test or inspection —
"verified by inspection" only where that is honest.

### By requirement row (ROADMAP.md §Console)

| FR | File | Sections |
|---|---|---|
| FR-1501 projects | spec-identity.md | Projects, members; scope rule FR-X-006 |
| FR-1502 decisions routed to roles | spec-decisions.md | Routing, first answer wins |
| FR-1503 plain-language decisions | spec-decisions.md | The decision card |
| FR-1504 chat, propose/confirm | spec-work.md | Chat |
| FR-1505 work items with provenance | spec-work.md | Work, New work item |
| FR-1506 live session, steer, pull to local | spec-work.md | Run view (E-100, E-101) |
| FR-1507 draft → measure → publish | spec-factory.md | Pipeline, Agents |
| FR-1508 shadow, `agent.custom` | spec-factory.md | Shadow and custom steps |
| FR-1509 layered configuration | spec-factory.md | Agents |
| FR-1510 agent builder, dry-run | spec-factory.md | Agent builder |
| FR-1511 harness catalogue | spec-factory.md | Harnesses |
| FR-1512 automations | spec-factory.md | Automations |
| FR-1513 proposals measured | spec-decisions.md | Proposals |
| FR-1514 connections, bindings, access | spec-factory.md | Connections; spec-identity.md Settings |
| FR-1515 read surfaces | spec-work.md | Artifacts, Metrics; spec-agents.md Brain → Recall |

### By epic and milestone

| Epic / item | File | | Milestone | File |
|---|---|---|---|---|
| E-93, E-94 | spec-identity.md | | M0 parity, capabilities, `ee/` | spec-identity.md, spec-work.md (CLI, parity), spec-platform.md |
| E-95 | spec-work.md | | M1 identity | spec-identity.md |
| E-96 | spec-decisions.md | | M2 storage | spec-platform.md |
| E-97, E-98, E-99 | spec-work.md | | M3 execution | spec-platform.md |
| E-100, E-101 (off exit path) | spec-work.md | | M4 shell and daily loop | spec-work.md, spec-decisions.md |
| E-102, E-103, E-104 | spec-factory.md | | M5 chat and reads | spec-work.md |
| E-105 | spec-decisions.md | | M6 gateway and Brain | spec-agents.md |
| E-106, E-107 (off exit path) | spec-factory.md | | M7 swarm | spec-agents.md |
| E-108, E-109 | spec-factory.md | | M8 factory and Lab | spec-factory.md, spec-agents.md |
| Q1–Q3 | this file | | M9 reach | spec-factory.md |
| | | | M10 hybrid | spec-platform.md |

### By v14 screen

| v14 § | Screen | File |
|---|---|---|
| §1 | Shell, palette, toasts | spec-work.md |
| §2.1, §2.2 | Home, Chat, chat dock | spec-work.md |
| §3 | Inbox, decision kinds, proposals | spec-decisions.md |
| §4.1, §4.2 | Work, New work item | spec-work.md |
| §5.1–§5.4 | Run view, Board, Design editor, Graphs, Compare, Interfaces | spec-work.md (Observe, Board), spec-factory.md (Design, Graphs, Compare, Interfaces) |
| §5.5 | Swarm run view | spec-agents.md |
| §6.1 | Artifacts | spec-work.md |
| §6.2 | Brain (incl. Recall) | spec-agents.md |
| §7 | Factory → Pipeline | spec-factory.md |
| §8.1–§8.4 | Factory → Agents | spec-factory.md |
| §8.5 | Factory → Connected agents | spec-agents.md |
| §9 | Factory → Harnesses | spec-factory.md |
| §10 | Agent builder | spec-factory.md |
| §11 | Automations | spec-factory.md |
| §12 | Metrics | spec-work.md |
| §13.1 | Settings → Project (members, Who decides, resources, quotas, agent access, Brain spaces) | spec-identity.md (members, Who decides), spec-factory.md (resources, agent access), spec-agents.md (quotas, Brain spaces) |
| §13.2 | Settings → Company/Instance (people, integrations, models and keys, budgets, where data lives) | spec-identity.md, spec-factory.md |
| §13.3 | Settings → You (My agents) | spec-identity.md |
| §16 | Editions, capabilities, Organization page | spec-identity.md |
| §17 | Factory → Lab | spec-agents.md |

### By key flow (concept.md §18)

| Flow | Acceptance scenarios |
|---|---|
| §18.1 work started from chat | AS-EXIT1-01…02, AS-CHT-* (spec-work.md) |
| §18.2 decision routed by role, first answer wins | AS-EXIT1-03…04, AS-DEC-* (spec-decisions.md) |
| §18.3 draft → measure → publish | AS-EXIT2-01…04, AS-FAC-* (spec-factory.md) |
| §18.4 swarm task: claim, evidence, verdict, revert | AS-EXIT4-*, AS-SWM-* (spec-agents.md) |
| §18.5 Lab finalist reaches the hidden set | AS-EXIT2-05…06, AS-LAB-* (spec-agents.md) |

## Consultations

Both were consulted before the open design choices were settled; their full
answers are in the crew workspace (`.workspace/tmp/2026-11-24-027-*-answer.md`,
untracked).

**Advisor** (design trade-offs A1–A7): agreed with every provisional pick and
changed the spec as follows.

| Item | Change |
|---|---|
| A1 `lab.finalists` | "DRI" is a UI word only, never a role in the contract; `lab.finalists` has a default row (Owner) |
| A2 work item = run | re-runs are new runs with a link; triage holds are runs waiting on a decision (FR-WRK-015); no pre-run work items in P7; CR-01 |
| A3 decision identity | `dec_` id encoding (stable workflow id, pending key); answers name a version; stale → refused (FR-DEC-007, CR-02, CR-03) |
| A4 Brain for people | data-plane gateway routes for people; people's data-plane writes audited in the control plane (FR-ID-071); `brain.quarantine` permission; p7-delivery §3.2 scope line (CR-06) |
| A5 `factory.measured` | answers Publish / Don't publish / Hold; answering needs `pipeline.publish` at answer time; button and decision converge (FR-DEC-014) — and the general rule that routing never grants a permission (FR-ID-022) |
| A6 no-project runs | their pending decisions route to the Owner; answering is the bucket's only write (FR-ID-016). The advisor's note about a serverless local `sdlc run` does not apply: P7-OQ-7 removed it |
| A7 roster validation | validated at edit and at start, one model-to-family table, a stable error naming the family; runtime unavailability still opens "Checks could not decide" (FR-SWM-003) |

**Skeptic** (risky calls S1–S5 plus unlisted failure modes): changed the spec
as follows.

| Item | Change |
|---|---|
| S1 principals | automation contexts can never answer or confirm (FR-ID-034); tokens answer only with an opt-in scope (FR-ID-033); a card is confirmable once, atomically (FR-CHT-004); the answering surface learns synchronously whether it won (FR-DEC-006); audit records the channel (FR-ID-070) |
| S2 sessions | revocation and on-behalf-of rights checked on every tool call (FR-GW-006); fencing values on claims (FR-GW-007); revoke is one step that also cancels in-flight work and push credentials (FR-GW-008) |
| S3 zones | checks come from the base commit or the system-zone criterion, never the evidence's own diff; a diff touching its checks cannot verify deterministically (FR-SWM-009); API-side refusal of agent principals, not only the UI test (FR-ID-032); the revert-triggered reopen is listed as a system write |
| S4 verdicts | evidence pinned to an exact commit copied to a Kroker ref (FR-SWM-008); combined verification before the merge gate (FR-SWM-012); causality only from flagged versions the session read (FR-SWM-016); reopen scope is OQ-S10 |
| S5 bounds | wall-clock counts active time, every person-wait pauses it, an idle limit ends abandoned swarms (FR-SWM-013, OQ-S11); budget reserved before dispatch, claims bound covers unpriced harnesses (FR-SWM-015) |
| Unlisted 1 | external sessions' model family is declared and never satisfies independence (FR-GW-012, OQ-S12) |
| Unlisted 2 | one authority owns claim state (FR-SWM-006); a swarm never fails for its own length (FR-SWM-019) — the mechanism is the plan's |
| Unlisted 3 | agent text framed and escaped on decision cards, including Slack (FR-DEC-023); injection screen before a version is readable (FR-BRN-006) |
