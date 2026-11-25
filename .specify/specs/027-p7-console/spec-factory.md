# 027-p7-console — Factory and reach

Part of the P7 specification ([`spec.md`](spec.md)). Milestones M8 (pipeline
half: definitions, draft → measure → publish, shadow, `agent.custom`,
layered config, proposals) and M9 (connections, routing, automations);
epics E-102, E-103, E-104, E-106, E-107, E-108, E-109; FR-1507…FR-1512,
FR-1514. v14 §5.3, §5.4, §7–§11, §13.1 (Connected resources, Agent access),
§13.2 (Integrations, Models and keys, Budgets); concept.md §9, §15, §18.3.

The Lab's path to a published version is in
[`spec-agents.md`](spec-agents.md); proposals are in
[`spec-decisions.md`](spec-decisions.md).

## Screens and surfaces covered

| Surface | v14 | Status |
|---|---|---|
| Factory header, scope switch, tabs Pipeline · Agents · Connected agents · Harnesses | §7 | New |
| Pipeline: top bar, change strip, phases and steps, step panel, rules | §7.1–§7.5 | Exists / New |
| Design (Detailed graph editor) | §5.3 | Exists |
| Graphs (catalog, Definition history, PipelineConfig checks), Compare, Interfaces | §5.4 | Exists |
| Agents: list, page header, sections and fields, "What will run" | §8.1–§8.4 | Exists / New |
| Harnesses: table, company rules, catalog and install | §9 | Exists / New |
| Agent builder: step, agent and automation modes; Configure; Test | §10 | New |
| Automations: templates, Yours, From Kroker | §11 | Partial / New |
| Settings → Project → Connected resources, Agent access | §13.1 | Planned / New |
| Settings → Instance → Integrations, Models and keys, Budgets | §13.2 | Partial / Planned |

## User stories

### US-FAC-1 — Change a pipeline safely (P1, exit part 2)

**Independent Test**: AS-EXIT2-01…04 in spec.md, plus the scenarios below.

1. **AS-FAC-01** — **Given** the simple view of Standard, **When** Tess opens
   it, **Then** steps sit in Understand, Design, Build and Ship by their
   canonical stage, gates appear as a badge on the step they follow with the
   deciding role, and no wiring is shown.
2. **AS-FAC-02** — **Given** a draft with three changes, **When** Tess opens
   the change strip, **Then** it reads "Draft · 3 unpublished changes:
   ‹list›" with Discard, Measure and Publish; Discard returns to the last
   published version.
3. **AS-FAC-03** — **Given** the step Architecture, **When** Tess presses
   Remove step, **Then** it is refused with the reason ("Plan needs its
   output") and "Use another pipeline instead"; for "Plan check" the removal
   is a draft change.
4. **AS-FAC-04** — **Given** Definition history, **When** Tess presses "Make
   live" on an older version, **Then** new runs pin that version, running
   runs keep theirs, and the audit records it.
5. **AS-FAC-05** — **Given** the Detailed editor, **When** Dana drags an
   out-port to an in-port whose payload names differ, **Then** the
   connection is refused; the validation panel lists every failed check and
   "Save version" stores a version addressed by its content.

### US-FAC-2 — Add a custom step in shadow, then make it live (P2)

1. **AS-FAC-06** — **Given** Pipeline → Build → "+ Add a step", **When** Tess
   describes "security review" in the builder and presses "Add as shadow
   step", **Then** an agent is saved, a dashed "shadow" step appears after
   the last Build step in the draft, and the step's output is one of the
   three typed outputs (check report, document, code change).
2. **AS-FAC-07** — **Given** the shadow step published, **When** runs pass
   it, **Then** it records its verdicts but never changes the route, blocks,
   opens a decision or posts externally.
3. **AS-FAC-08** — **Given** the shadow step, **When** Tess presses "Go live"
   and publishes, **Then** later runs route on its verdict; earlier runs do
   not.

### US-FAC-3 — Configure an agent in layers (P2)

1. **AS-FAC-09** — **Given** the reviewer agent, **When** Tess opens its
   page, **Then** every field shows its source (company or instance,
   project, role file, agent, edited) and edited fields offer reset.
2. **AS-FAC-10** — **Given** dev runs on GLM, **When** Tess picks a GLM model
   for reviewer, **Then** the choice is blocked with "Checks never run on
   dev's model family (ADR-6)" and a one-click fix.
3. **AS-FAC-11** — **Given** a project override of the reviewer's model is
   published, **When** a run starts, **Then** it pins that override by
   version, and changing the override later does not affect it.
4. **AS-FAC-12** — **Given** OpenCode as the harness for dev, **When** the
   page renders Safety → Access rules, **Then** it shows that escalate
   becomes deny on OpenCode, and "What will run" lists "OpenCode cannot ask
   a person".

### US-FAC-4 — Harnesses (P3, off the exit path)

1. **AS-FAC-13** — **Given** Harnesses, **When** it renders, **Then** each
   installed harness shows what Kroker controls (limits access, asks a
   person, session visible, counts cost), its pinned version, status and
   users; Cursor shows "Refused under strict containment".
2. **AS-FAC-14** — **Given** a registry entry, **When** the Owner installs
   it, **Then** it is not selectable until its adapter is present and one
   benchmark case has passed with it.

### US-FAC-5 — Build an agent by talking to Kroker (P3, off the exit path)

1. **AS-FAC-15** — **Given** the builder in agent mode, **When** Tess writes
   "review migrations for safety", **Then** Kroker infers type Check, drafts
   name, instructions, model, access and skills with reasons, and every
   field stays editable on the right.
2. **AS-FAC-16** — **Given** the Test tab, **When** Tess runs the draft on the
   last 5 runs, **Then** per run it shows a verdict and detail, and nothing
   is written and nobody is asked.

### US-FAC-6 — Automations (P2, exit part 3)

1. **AS-AUT-01** — **Given** Automations, **When** Tess creates one from the
   template "Triage new Sentry issues", **Then** it is in Yours, in shadow,
   with trigger, action, run-as and budget owner set.
2. **AS-AUT-02** — **Given** an automation whose trigger needs a tracker
   that is not bound to the project, **When** Tess tries to make it live,
   **Then** it is refused naming the missing binding.
3. **AS-AUT-03** — **Given** a scheduled automation switched off, **When**
   its time comes, **Then** nothing starts; items it started earlier keep
   running.
4. **AS-AUT-04** — **Given** a scheduled automation, **When** Dana presses
   Run now, **Then** one run is queued as the automation's run-as identity,
   with the automation as its source.

### US-FAC-7 — Connections, bindings, access (P2)

1. **AS-CON-01** — **Given** Olga connects GitHub, **When** she reviews the
   connection, **Then** the review shows scopes, the egress host it adds and
   that an audit entry will be written; after Connect, the card shows
   status, detail, who connected it and projects using it.
2. **AS-CON-02** — **Given** Tess, **When** she binds two repositories and a
   Slack channel to Billing, **Then** they show under Connected resources,
   and Tess cannot connect a new integration (owners connect, leads bind).
3. **AS-CON-03** — **Given** Agent access gives builder "write" on GitHub and
   reviewer "comment", **When** a run's sandbox for a builder task starts,
   **Then** it holds exactly the GitHub credential that grant resolves to
   and no other secret.
4. **AS-CON-04** — **Given** Models and keys, **When** Olga adds an Anthropic
   key, **Then** the value is stored in the data plane, the control plane
   keeps only its reference and metadata, and the key is shown masked
   afterwards.

## Functional requirements

### Definitions, drafts, versions (E-102, FR-1507)

- **FR-FAC-001** Pipelines and agents are definitions with content-addressed
  versions and one live pointer per definition and scope; at most one draft
  per definition and scope holds unpublished changes.
- **FR-FAC-002** Repository files that define today's pipelines and agents
  MUST become the seed set ("From Kroker" templates); a run MUST receive
  the resolved definition **by value with its content address** at start,
  so execution never reads the configuration store (ADR-5).
- **FR-FAC-003** Draft edits MUST be guarded against concurrent edits: a
  stale write is refused and shows the current draft.
- **FR-FAC-004** Measure MUST benchmark the draft against the live version
  on named benchmark cases, report before → after per metric, and open
  `factory.measured` (spec-decisions.md).
- **FR-FAC-005** Publish MUST create a new version, move the live pointer,
  and write an audit entry with the policy diff; "running ones keep
  theirs" (FR-X-003). Publish without a measurement MUST be allowed only
  with an explicit "publish unmeasured" confirmation that the audit records.
- **FR-FAC-006** "Make live" on an older version MUST move the pointer with
  the same rules.
- **FR-FAC-007** The change strip MUST show, with no draft, the last change
  with its measured result and "History →"; after a model change, "You
  moved ‹role› to ‹model› · not measured · Measure →"; with a draft, its
  changes, Discard, Measure, Publish.
- **FR-FAC-008** The draft diff MUST list added steps, steps made live,
  removed steps and gate policy changes.

### Simple view (v14 §7)

- **FR-FAC-010** The top bar MUST offer the pipeline picker (Standard,
  Research first, Code only, project pipelines), Simple · Detailed, and "+
  New pipeline" (name: lowercase, digits, hyphens, unique; blank or a copy;
  opens as a draft). Usage lines MUST be real counts or absent.
- **FR-FAC-011** Steps MUST be mapped to Understand, Design, Build, Ship by
  canonical stage, with the "who" and marks of v14 §7.3; gates are a badge
  on the step they follow; shadow steps are dashed.
- **FR-FAC-012** **[Conditional: Q1]** Gate policy on gated steps MUST offer
  Always asks · Asks if unsure · Never asks (merge and deploy: Always /
  Never); "Asks if unsure" auto-approves above the confidence threshold
  (default plan 0.80) and asks otherwise.
- **FR-FAC-013** The step panel MUST show phase, name, purpose, warnings with
  Fix, agents on the step with model and family flag and Change, the facts
  grid of v14 §7.4, gate policy, and actions (Agent settings, Go live,
  Remove step).
- **FR-FAC-014** Remove step MUST be refused for steps whose output another
  step needs (Clarify → Architecture, Architecture → Plan, Plan → Code,
  Code → Analyze and Merge, Merge → Deploy) and for fixed ones (Intake,
  Deploy, seeded inputs), with the reason; allowed for custom and optional
  steps (research, plan check, map the code).
- **FR-FAC-015** Revise loops are bounded by `max_traversals` (default 2);
  one more revise ends the run escalated (v14 rule 3).

### Detailed editor, Graphs, Compare, Interfaces (v14 §5.3, §5.4)

- **FR-FAC-020** The Detailed editor MUST keep today's behaviour: palette
  grouped by canonical stage with a "Planned · not shipped" section; port
  connections refused unless payload names match exactly; edge edit of
  `max_traversals`; undo and redo; node inspector; validation panel
  (reachability, port compatibility, required in-ports, bounded cycles,
  references resolve, gate shape, path to a terminal outcome, role models);
  Save version by content address (layout excluded); Run asks to save first.
- **FR-FAC-021** Graphs MUST list the catalog and Definition history
  (version, graph, what changed, saved by, runs, completed %, live / Make
  live); Compare MUST show arms × graphs with the SC composite (0.6 quality
  + 0.2 cost + 0.2 speed) and the rework heatmap; Interfaces stays a
  secondary view, superseded by Harnesses.

### Shadow steps and `agent.custom` (E-104, FR-1508)

- **FR-FAC-030** A custom step MUST be a typed node whose output is one of:
  check report, document, code change; there is no untyped node.
- **FR-FAC-031** Custom roles MUST be configuration-only (no code).
- **FR-FAC-032** A shadow step, agent or automation MUST run and record its
  verdicts and outputs, and MUST NOT route, block, open a decision or post
  externally. "Go live" is a draft change like any other.
- **FR-FAC-033** Steps added from the builder land after the last step of
  the chosen phase, as shadow.

### Agents and layered configuration (E-103, FR-1509)

- **FR-AGD-001** The agent list MUST group Check (reviewer, qa,
  merge_verdict, risk), Write (clarify, research, architect, planner,
  devops_planner, analyst, maintainer) and Change code (dev, test, devops),
  with search, "+ New", and dots for "check on dev's model family" and
  "prompt under 100 words"; custom agents are tagged "new".
- **FR-AGD-002** The agent page MUST show name, template chip, runtime chip,
  See in pipeline, Duplicate, the source note, and a draft bar (Discard ·
  Measure · Publish) when edited.
- **FR-AGD-003** Every field of v14 §8.3 not marked *planned* MUST be
  editable with its source and reset; fields that do not apply to a
  harness read "Not set here · ‹Harness› runs its own loop"; fields marked
  *planned* are out of scope (spec.md §Scope).
- **FR-AGD-004** Resolution order MUST be company (instance in Community) →
  project → agent, and the effective value MUST show where it comes from.
- **FR-AGD-005** Project overrides MUST be versioned by content address and
  pinned by runs like definitions (E-103's "decide in the spec").
- **FR-AGD-006** Rules: Change code cannot be run by Kroker; Check and Write
  cannot be a harness; Files "write" only for Change code; the system
  prompt is not editable for dev, test, devops; switching the model source
  resets the model to that source's first model.
- **FR-AGD-007** "What will run" MUST show the checks before publishing
  (same family as dev, thin prompt, no eval cases, Cursor enforces no
  access rules, OpenCode cannot ask a person, no budget) and the effective
  configuration.
- **FR-AGD-008** Agent changes go through draft → measure → publish exactly
  as pipelines (FR-FAC-001…008); prompt changes go through the prompt gate.

### Harnesses (E-106, FR-1511)

- **FR-HRN-001** Harnesses MUST list each installed harness with Runs the
  loop, Detail (version, pinned or not, rule layers), Limits access, Asks a
  person, Session visible, Counts cost, Status, Used by — real values from
  each adapter.
- **FR-HRN-002** Company rules: strict containment refuses a harness that
  enforces nothing; a judge runs where its model is checked by identity;
  a new harness runs one benchmark case before any agent can use it;
  version drift is reported.
- **FR-HRN-003** The catalog MUST list installed harnesses first, then a
  registry of known coding agents; a registry entry is not selectable
  until installed; install = adapter + one verified benchmark case.

### Agent builder (E-107, FR-1510)

- **FR-BLD-001** The builder is a full-screen overlay with a conversation on
  the left and a live draft (Configure, Test) on the right, in step, agent
  and automation modes with the titles, buttons and results of v14 §10.1.
- **FR-BLD-002** Allowed step types per phase MUST be as v14 §10.2 (Ask,
  Research, Write, Check, Do), with "From Kroker" templates.
- **FR-BLD-003** The builder MUST be a model-backed agent whose tools write
  only the same draft fields as the forms; every field it sets stays
  editable; it starts in shadow and never publishes on its own.
- **FR-BLD-004** Configure MUST enforce: Check never on the project default
  or dev's family; Do picks a harness with "What Kroker controls"; access
  "Write in its own branch" only for Do.
- **FR-BLD-005** Test MUST replay the draft read-only on stored inputs of
  recent runs of the project; nothing is written and nobody is asked.

### Automations (E-109, FR-1512)

- **FR-AUT-001** Every automation MUST have a trigger, an action (a pipeline
  or a single agent), a run-as identity and a budget owner, and MUST start
  in shadow.
- **FR-AUT-002** Run-as in Community: the Kroker principal (UI label "Kroker
  service") or a member
  (service accounts with team budgets are Enterprise). A run started by an
  automation records the automation as its source and the run-as as the
  starting principal, in an automation context (FR-ID-034).
- **FR-AUT-003** Triggers from Linear, GitHub, Slack and Sentry MUST enter
  through the issue-intake step and need a bound connection; schedules
  ("Every Monday", "Every night") and webhooks are triggers too (open set).
- **FR-AUT-004** Yours MUST list every automation with switch, name and
  trigger, Then, Runs as, Last run, Run now (scheduled and custom), and the
  rows that exist today as views over what already runs (terminal starts,
  MCP work, benchmark sweeps, schedules, retro digest).
- **FR-AUT-005** The switch off MUST stop new starts and keep open items
  running.
- **FR-AUT-006** "From Kroker" MUST show the managed automations (Triage,
  Retro digest, Nightly memory reflect) as views over what runs; a person
  can override triage's route on an item.
- **FR-AUT-007** Going live MUST require `automation.golive`, a bound
  connection for its trigger, and a budget owner who is a member; it is
  audited.

### Connections, bindings, agent access (E-108, FR-1514)

- **FR-CON-001** Integrations are connected at company (instance) level by
  Owners and bound per project by Owners and Tech leads; every change is a
  policy diff in the audit log.
- **FR-CON-002** Integrations MUST show per card: status (Connected, Needs
  attention, Not connected), detail, who connected it, projects using it,
  Connect / Fix / Manage, grouped in the eight groups of v14 §13.1.
- **FR-CON-003** Connect MUST show a review (scopes, egress host added,
  audit entry) before it takes effect.
- **FR-CON-004** Connected resources MUST show per group what is bound to
  the project (repositories, tracker team, channel, error-tracker projects,
  payment test mode, design file) with Bind / Nothing bound.
- **FR-CON-005** Agent access MUST be a matrix agent role × tool with values
  none / read / write / test / comment, enforced for every run through
  containment and, for agent sessions, through the gateway; payment
  providers allow test mode only.
- **FR-CON-006** A sandbox MUST receive exactly the secrets its task's
  grants resolve to and nothing else.
- **FR-CON-010** Models and keys MUST list model sources (API key, coding
  plan, cloud IAM role with no stored secret, company gateway) with masked
  credential, models, data terms, 30-day spend and Rotate; "+ Add
  provider".
- **FR-CON-011** Secret values MUST be written to and stored in the data
  plane only; the control plane stores the reference and its metadata (who
  set it, when, which projects bind it).
- **FR-CON-012** Routing per project MUST list role, model, source,
  fallback and the ADR-6 check with a one-click fix.
- **FR-CON-013** Budgets MUST show the company and each project, used /
  cap, for the month; per-run and per-agent budgets apply as v14 rule 10.

## Edge cases

- A publish while a measurement of an older draft is still running: the
  measurement finishes and its decision says it measured a draft that is no
  longer current; Publish from it is refused as stale.
- Two people edit the same draft: the second save is refused as stale.
- A harness's version drifts from its pin: Harnesses shows the drift and
  new runs refuse to start on it until it is re-verified.
- A connection's token expires: its card shows "Needs attention"; runs that
  need it fail their task with that reason; nothing silently degrades.
- An automation's budget owner leaves the company: the automation is
  switched off with a notice to Owners.
- The cloud-IAM model source: no secret is stored; Rotate is not offered.
