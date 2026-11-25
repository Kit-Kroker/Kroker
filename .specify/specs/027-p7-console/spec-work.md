# 027-p7-console — Shell, daily loop, chat, runs, read surfaces, CLI

Part of the P7 specification ([`spec.md`](spec.md)). Milestones M0 (parity),
M4 (shell, daily loop), M5 (chat, reads), plus E-100 and E-101 (off the exit
path); epics E-95, E-97, E-98, E-99, E-100, E-101; FR-1504, FR-1505, FR-1506,
FR-1515. v14 §1, §2, §4, §5.1, §5.2, §6.1, §12; concept.md §13, §16, §18.1;
ADR-31; P7-OQ-7.

## Screens and surfaces covered

| Surface | v14 | Status |
|---|---|---|
| Sidebar: project switcher, New chat, Inbox, Work, nav, agents online, chat search and list, project icons, settings, theme | §1.1 | New / Partial |
| Command palette (Mod+K) | §1.2 | New |
| Toasts | §1.3 | New |
| Home: Waiting on you, In progress, promise line, run rows, composer and run pill | §2.1 | Partial / New |
| Chat thread, Kroker cards, decision cards, right panel, composer, chat dock (Mod+J) | §2.2 | New |
| Work: Mode filter, filters, Board and Table | §4.1 | Partial / New |
| New work item (modal), chain and swarm forms | §4.2 | Exists + New |
| Run view → Observe: header, rail, canvas, inspector, live session, steer, inline escalation | §5.1 | Exists / Partial |
| Run view → Board tab | §5.2 | Exists |
| Pull to local, push back, release | §2.2, §5.1 | Planned |
| Artifacts | §6.1 | Exists + New |
| Metrics | §12 | Partial / New |
| Real-time updates | — | New |
| CLI and the operator MCP server through the API | — | Partial |

The swarm form's semantics and the Swarm run view are in
[`spec-agents.md`](spec-agents.md); Design, Graphs, Compare and Interfaces in
[`spec-factory.md`](spec-factory.md); Brain → Recall in spec-agents.md.

## User stories

### US-WRK-1 — The shell shows what needs me, in my project (P1)

1. **AS-SH-01** — **Given** Tess with decisions routed to her in Billing and
   Search, **When** she switches the project to Billing, **Then** the chat
   list, Work, Inbox, Artifacts, Brain, Metrics and both sidebar badges show
   Billing only; "All projects" shows both and nothing else.
2. **AS-SH-02** — **Given** the chat list, **When** a chat has a decision for
   Tess, **Then** it is under Today with a "you" badge, sorted first; closed
   chats are under Earlier; pinned under Pinned; and the empty Pinned group
   reads "Pin a chat from its header".
3. **AS-SH-03** — **Given** any screen, **When** Tess presses Mod+K and runs
   "Open Inbox (n pending)", **Then** Inbox opens; Esc closes the palette
   without action.
4. **AS-SH-04** — **Given** two live agent sessions in Billing, **When** the
   sidebar renders, **Then** it reads "● 2 agents online", and clicking it
   opens Factory → Connected agents.

### US-WRK-2 — Start work from Home or the form (P1)

1. **AS-HOME-01** — **Given** Home in Chain mode, **When** Pat types a
   request and presses Enter, **Then** a new chat opens with the text and a
   "Queue work" card, and nothing has started.
2. **AS-HOME-02** — **Given** Home with the run pill on "Swarm · goal",
   **When** Pat types a goal and presses Enter, **Then** New work item opens
   on Swarm with the goal filled in, and nothing has started until "Start
   swarm".
3. **AS-WRK-01** — **Given** New work item, **When** Dana picks "Research
   first", a spending limit of $10 and leaves gate tiles as read from the
   pipeline, and presses Queue run, **Then** a run starts on
   `default-research` with a $10 run budget, it appears in Work at once,
   and its source is `console`.
4. **AS-WRK-02** — **Given** New work item with empty "What should the
   factory build?", **When** Dana presses Queue run, **Then** nothing starts
   and the field reads "Describe the work to queue it."

### US-WRK-3 — Chat: Kroker proposes, a person confirms (P1)

1. **AS-CHT-01** — **Given** a "Queue work" card, **When** Pat and Dana press
   Confirm at the same moment, **Then** exactly one run starts, recorded as
   the person who confirmed first, and the other sees "Already confirmed by
   ‹name›".
2. **AS-CHT-02** — **Given** a card, **When** Pat presses Cancel, **Then**
   the card is dismissed and nothing changes.
3. **AS-CHT-03** — **Given** Vic (Viewer) in the chat, **When** he views a
   "Queue work" card, **Then** Confirm is not offered to him and the
   operation refuses him.
4. **AS-CHT-04** — **Given** a chat with visibility "Only people here",
   **When** a project member who is not a participant lists chats, **Then**
   the chat is absent from their list, counters and search.
5. **AS-CHT-05** — **Given** the assistant cannot reach a model, **When** Pat
   sends a message, **Then** the thread shows that Kroker could not answer
   and why, and no card is invented.

### US-WRK-4 — See all work with its provenance (P1)

1. **AS-WRK-03** — **Given** runs from chat, a tracker, Sentry, the CLI and a
   swarm in Billing, **When** Dana opens Work, **Then** every card shows its
   mode chip, source and external reference, run id, title, outcome, where
   it is, owner, cost, elapsed; items waiting on a person are outlined and
   show who.
2. **AS-WRK-04** — **Given** Work, **When** Dana picks Mode "Swarm" and
   filter "Needs you", **Then** only swarms with a decision for Dana are
   shown, and each filter shows its count.
3. **AS-WRK-05** — **Given** the Board view, **When** it renders, **Then** the
   first column is Swarms, then Triage, Planning, Building, Reviewing,
   Closed; each header shows its count and "◉ n need you".
4. **AS-WRK-06** — **Given** the Table view, **When** it renders, **Then** its
   columns are Run (with mode), Work item, Graph, Arm, Outcome, Where /
   reason, revise, Cost, Elapsed, Open.
7. **AS-WRK-07** — **Given** runs from chat, Linear and the CLI in Billing and
   one Linear run in Search, **When** Dana selects project Billing, Source
   "Linear" and Mode "Chain", **Then** exactly the Billing Linear chain runs
   are listed, and the counts on every filter agree with the list (M4 exit
   check).

### US-WRK-5 — Observe a run and steer it (P2)

1. **AS-RUN-01** — **Given** a chain run in Building, **When** Dana opens it,
   **Then** the header shows run id, title, state, graph name and "pinned ·
   ‹version›", and Observe is read-only.
2. **AS-RUN-02** — **Given** the code node selected, **When** a live session
   runs, **Then** its events stream (agent turns, tool calls, file writes,
   denials) and the steer box says "Delivered as a user turn at the next
   tool boundary."
3. **AS-RUN-03** — **Given** a tool escalation pauses the session, **When**
   Dana sends guidance, **Then** it is queued with "Guidance is queued and
   delivered when it resumes." and delivered after the decision.
4. **AS-RUN-04** — **Given** a node whose configured model differs from the
   model that answered, **When** it is inspected, **Then** both are shown
   with the defect note.

### US-WRK-6 — Pull a task to my machine (P3, off the exit path)

1. **AS-RUN-05** — **Given** a code task T-04 in a running chain, **When**
   Dana pulls it to local, **Then** the run waits under a lock with an
   expiry shown ("lock expires in 8h"), the task branch is handed to Dana's
   machine, and nobody else can pull it.
2. **AS-RUN-06** — **Given** T-04 pulled, **When** Dana pushes back, **Then**
   the task's frozen tests run, then review and QA, and the run continues.
3. **AS-RUN-07** — **Given** the lock expires or Dana releases, **When** that
   happens, **Then** the task returns to the agent.

### US-WRK-7 — Read across runs (P2)

1. **AS-RD-01** — **Given** Billing's artifacts, **When** Pat filters by
   "Plan", **Then** only plans are listed with kind, run, status ("approved
   by ‹name› · ‹time›" or "auto-approved · SOFT ‹score›"), producing role
   and time; opening one shows its rows and Open the chat, Show on the
   graph, Download.
2. **AS-RD-02** — **Given** Metrics for 30 days, **When** it renders, **Then**
   every tile is computed from real runs and decisions of the selected
   projects, and a block without data shows an empty state.
3. **AS-RD-03** — **Given** Metrics, **When** "Median wait on you" is shown,
   **Then** it equals the median of (decided − opened) over decisions in the
   period and scope.

### US-WRK-8 — Real-time and the CLI (P1)

1. **AS-RT-01** — **Given** Tess and Pat both look at Billing's Work, **When**
   Pat starts a run, **Then** Tess sees it within SC-004's budget without
   reloading.
2. **AS-RT-02** — **Given** Tess's connection drops for a minute while a
   decision closes, **When** it reconnects, **Then** her Inbox no longer
   shows the decision and no update is lost or duplicated.
3. **AS-CLI-01** — **Given** Dana's token, **When** she runs the CLI's start,
   list, answer, steer, cancel and benchmark start/score commands, **Then**
   each succeeds or fails exactly as the same action in the console would
   for Dana, and each audit entry names Dana with the token channel.
4. **AS-CLI-02** — **Given** no server running, **When** Dana runs a CLI
   command that starts work, **Then** it fails with a message to start the
   stack (the `dev` profile for local use); there is no serverless path.
5. **AS-PAR-01** — **Given** today's dashboard routes, **When** the new API
   replaces the old server, **Then** each has a parity operation, the
   existing end-to-end suite passes against the new services, and the old
   server is gone.
6. **AS-PAR-02** — **Given** a change that breaks a contract rule (an
   operation without a permission, generated code edited by hand, a breaking
   change inside v1, the core importing the Enterprise directory), **When**
   CI runs, **Then** the matching contract gate fails the change (M0 exit
   check "every CI contract gate live").

## Functional requirements

### Shell (E-95)

- **FR-SH-001** The shell MUST be a left sidebar and a main area, with the
  sidebar elements of v14 §1.1 in order: project switcher, New chat, Inbox
  (badge = "For me" count), Work (badge = items in flight), Artifacts,
  Brain, Factory, Lab (indented under Factory), Automations, Metrics,
  "● n agents online", Search chats, chat list, project icons, Settings,
  theme.
- **FR-SH-002** The project switcher MUST list the caller's projects with
  name, description and a check on the current one, plus Project settings,
  New project (if permitted) and "All projects"; switching filters every
  project-scoped screen (FR-X-006).
- **FR-SH-003** The chat list MUST group Pinned, Today and Earlier; a row
  shows status dot, title and a "you" badge when the chat waits on the
  caller; Today sorts needs-me first; a tooltip shows source, status and
  age; Search filters by title and subtitle with "No chat matches." when
  empty.
- **FR-SH-004** Status dot colours: waiting on a person (purple), running
  (blue), queued (hollow), completed (green), failed, rejected or escalated
  (red) — five distinct dots covering every outcome of FR-WRK-005; an
  unknown outcome renders as the hollow dot beside FR-X-016's neutral chip
  showing the raw value.
- **FR-SH-005** The command palette (Mod+K) MUST offer every command in v14
  §1.2 that the caller's permissions and capabilities allow, including
  "Open swarm ‹id›" while a swarm is live; Enter runs, Esc closes.
- **FR-SH-006** Toasts follow FR-X-012.
- **FR-SH-007** v5 screens kept in P7 (Graphs, Compare, Interfaces) MUST
  work inside the new shell.
- **FR-SH-008** The "agents online" count MUST equal the number of live
  agent sessions (internal and external) in the selected scope.

### Home (E-97)

- **FR-HOME-001** Home MUST show a greeting, "Waiting on you" (up to 5 items
  with a decision routed to the caller; "Inbox →"; empty "Nothing needs
  you. The factory is working on its own."), "In progress" (up to 5 running
  items; "All work →"; empty "Nothing running."), the promise line with the
  project name, and the composer.
- **FR-HOME-002** Each row MUST start with the mode chip; swarm rows read
  "criteria m/n · agents · claims used/max"; Open opens the chat (chain) or
  the swarm view (swarm).
- **FR-HOME-003** The composer MUST offer the run pill (Chain · graph /
  Swarm · goal), and in Chain the graph, mode (Build · asks at HARD gates /
  Plan first · stops at gate.plan) and budget (none / $10 / $20) pills; in
  Swarm those pills hide and Enter opens New work item on Swarm.
- **FR-HOME-004** Enter in Chain MUST open a new chat with the text and a
  "Queue work" card; nothing starts until a person confirms (FR-X-001).

### Chat (E-98, FR-1504)

- **FR-CHT-001** A chat is a thread in one project with messages of kinds
  person, Kroker, agent ("‹agent› · ‹harness› · ‹task›"), system event,
  Kroker card and decision card; header shows title, visibility chip, Pin
  and participants.
- **FR-CHT-002** Kroker cards MUST be: Queue work, Create graph, Save
  version, Approve / deny tool, Apply proposal, Navigate — with the rows
  and confirm effects of v14 §2.2. **Apply proposal** follows FR-DEC-043 and
  AS-DEC-15, measurement first: on an unmeasured proposal the card's only
  confirm is "Measure on benchmark" (needs `proposal.measure`); Apply is
  offered only after the measurement, and applying is a person's separate
  action — the proposal's Apply operation (`proposal.apply`), not a second
  confirm of this card, so FR-CHT-004 is unaffected. **Approve / deny tool** is the UI surface of the same
  routed `tool.escalation` decision ("Same as Inbox", v14 §2.2): answered
  under spec-decisions.md (routed role, first answer wins, deny on
  timeout), with no separate permission-check path — FR-DEC-015.
- **FR-CHT-003** A card confirm (every card except Approve / deny tool) MUST
  execute the card's action **as the confirming person**, checked against that person's permission for the
  action (e.g. Queue work → `work.start`); the assistant holds no standing
  write permission (concept §10.2).
- **FR-CHT-004** A card MUST be confirmable once: the first confirm moves it
  from proposed to confirmed atomically, bound to the exact proposed
  content; any later confirm is refused with "Already confirmed by ‹name›",
  regardless of request idempotency keys.
- **FR-CHT-005** Cancel MUST dismiss a card; a warning line MUST appear when
  the card needs one ("This graph is not saved yet").
- **FR-CHT-006** Decision cards in the thread follow spec-decisions.md;
  answering in the thread is the same answer as in Inbox.
- **FR-CHT-007** The assistant MUST run in the data plane with the
  project's model keys, MAY read the project's content to answer, and MUST
  only propose typed actions from the card set; the prototype's fixed
  phrases are not a requirement.
- **FR-CHT-008** The right panel MUST show the run (id, status, where it is,
  spend, elapsed, graph, agent arm, Open graph) or "No run yet. Describe
  the work and Kroker proposes one; you confirm before it starts."; People
  with role and "+ Add"; "Who can see this chat: Project / Only people
  here".
- **FR-CHT-009** Visibility "Only people here" MUST hide the chat (and its
  messages, cards and counters) from members who are not participants.
- **FR-CHT-010** The chat dock (Mod+J) MUST show the same thread over any
  screen with "Open full".
- **FR-CHT-011** A message from a person, an agent or Kroker MUST name its
  principal (FR-X-010); chat text is class B (FR-X-017), whoever wrote it
  (concept §6.1 and §6.3 list chat messages as class B without regard to
  author; §6.3 states the rule for model-written text since gate 2).
- **FR-CHT-012** Model-written chat text (the assistant's replies, an
  agent's messages) follows the rule concept §6.3 states for
  workflow-published text (decision cards, model-written chat and proposals;
  owner ruling D1 at gate 2): it is text the authoring workflow chose to publish, at most 4,000
  characters per message, and it never embeds customer content — source,
  diffs, test output, artifact bodies, prompts or completions are linked
  as references read through the data-plane gateway. The posting path
  (ingest) refuses a longer message.

### Work and New work item (E-97, FR-1505)

- **FR-WRK-001** A work item is one run plus its provenance; its id is the
  run id; there is no second id (OQ-S2). A re-run is a new run that names
  the run it re-runs; Work shows the link.
- **FR-WRK-002** Every run MUST record at start: project, mode, source
  (open set: console, chat, CLI, Linear, GitHub, Slack, Sentry, Agent,
  Benchmark, automation), external reference where there is one, title,
  the starting principal, and the pinned versions.
- **FR-WRK-003** Work MUST offer Mode (All modes · Chain · Swarm), filters
  (All · Needs you · In progress · Closed, each with a count), Source (All
  sources · each source present in the scope) and views (Board · Table).
  The Source filter is an addition to v14 §4.1 that M4's exit check
  ("Work filters by project, source and mode") requires.
- **FR-WRK-004** Board columns: Swarms, Triage, Planning, Building,
  Reviewing, Closed; swarm cards show goal, state, "criteria m/n · n agents
  · claims used/max", waiting-on, spend, elapsed, Open swarm; completed
  swarms move to Closed.
- **FR-WRK-005** Outcomes come from the engine: running, queued, completed,
  failed, rejected, escalated (open set); "Where / reason" shows the
  current node or the result string.
- **FR-WRK-006** Cost MUST read "unpriced" for a harness that does not
  report cost; it is never shown as $0.
- **FR-WRK-007** Opening an item opens its chat; an item with a live graph
  opens the run view; a swarm opens the swarm view.
- **FR-WRK-008** Lists MUST page and filter by project, source, outcome and
  mode without loading every run; counters MUST be computed, not paged.
- **FR-WRK-010** New work item MUST offer "What should the factory build?"
  (required; free text or an issue link) and "How to run it": Let Kroker
  pick (triage decides) · Standard (`default`) · Research first
  (`default-research`) · Code only (`seeded`) · Swarm.
- **FR-WRK-011** For chains: Spending limit (no limit · $10 · $20, sets the
  run budget, with the note "The run pauses and asks before going over
  ‹limit›"), the four gate tiles, and the dev note built from
  `max_fix_attempts` and `max_tool_escalations`; button "Queue run",
  footer "You will see it in Work right away."
- **FR-WRK-012** For Swarm the form shows acceptance criteria, roster,
  bounds and who may join, and the button reads "Start swarm"
  (spec-agents.md FR-SWM-001…005).
- **FR-WRK-013** The start of work MUST be idempotent per request key; a
  repeated request with the same key and body returns the same run, with a
  different body it is refused.
- **FR-WRK-014** **[Conditional: Q1]** Gate tiles MUST read the pipeline's
  gate config and show per gate: Always asks / Asks if ‹n›% sure / Does not
  stop, and the deciding role; a tile change applies to this run only.
- **FR-WRK-015** A triage hold ("hold for a person", v14 §11) is a run
  waiting on a decision, not a pre-run object; P7 has no work items that
  exist before a run.

### Run view — Observe, Board, live session, pull (E-100, E-101, FR-1506)

- **FR-RUN-001** Observe MUST show the header, the run rail (state,
  progress, spend, elapsed, the waiting decision, outcome legend), the
  canvas with node states (done, running, waiting, failed, not reached),
  the active path, labelled revise edges and outcome sinks, zoom and fit.
- **FR-RUN-002** The inspector MUST show kind, type, purpose, status,
  activations (attempts, durations), "Model on this node · configured /
  answered" with a defect note when they differ, emitted artifact
  references and ports; for the code node, the read-only task list and
  "Board →".
- **FR-RUN-003** Observe is read-only except steer, inline decisions and
  pull to local.
- **FR-RUN-004** The Board tab MUST show the code stage's tasks by live
  status with a marker where live status and authoritative status diverge
  (ADR-21).
- **FR-RUN-010** The live session MUST stream session events (agent turns,
  tool calls, file writes, denials) for a code node. Session events are
  customer content and MUST be read from the data-plane gateway.
- **FR-RUN-011** Steer text MUST be delivered as a user turn at the next
  tool boundary; while a tool escalation pauses the session it MUST be
  queued and delivered on resume; steer requires `work.steer` and is
  recorded with its principal.
- **FR-RUN-012** A tool escalation MUST also be answerable inline on the run
  view (same decision, same rules).
- **FR-RUN-020** Pull to local MUST lock the task with an expiry (default
  8 h), hand the task branch to the person's machine, and make the run
  wait; only the person who pulled may push back or release while the lock
  holds.
- **FR-RUN-021** Push back MUST run the task's frozen tests, then review and
  QA; release or lock expiry MUST return the task to the agent.
- **FR-RUN-022** Pull, push and release MUST be available from the console
  and from MCP clients through the API, with the same permissions
  (`work.pull`).

### Read surfaces (E-99, FR-1515)

- **FR-RD-001** Artifacts MUST list the selected project's artifacts across
  runs with filter chips by kind (All, Spec, Plan, Requirements, Codebase
  map, Pull request, Research brief, Report) and rows as v14 §6.1.
- **FR-RD-002** Artifacts live in the data plane (concept §9): the list, the
  body, excerpt and download MUST come from the data-plane gateway, scoped
  by the caller's projects; the run and chat they link to come from the
  control plane. The detail MUST link back to its chat and its node.
- **FR-RD-010** Metrics MUST offer 7d · 30d · 90d and the blocks of v14 §12:
  Chain vs swarm; Lab health summary ("Open the Lab →"); Quality cards
  (Compare, Interfaces); proposal banner; four KPI tiles with sparkline and
  delta; closed runs per week by outcome (12 weeks); where run time goes;
  return on spend; by source.
- **FR-RD-011** KPI definitions MUST be: **Finished without a person** =
  merged runs that opened no decision; **Cost per merged PR** including
  failed runs, unpriced runs excluded and counted; **Merged PRs per week** =
  runs that ended completed at deploy; **Median wait on you** = median of
  decided − opened.
- **FR-RD-012** "Chain vs swarm" quality MUST be the share of cases whose
  criteria Kroker or a person verified; rework = tasks reopened or rejected
  per case.
- **FR-RD-013** "Return on spend" MUST be labelled "a model, not a
  measurement" and take its two inputs from the person.
- **FR-RD-014** Metrics MUST be per project and source, plus decision wait
  times; there is no separate metrics store of record in P7.

### Real-time (ADR-31)

- **FR-RT-001** One event stream per browser tab MUST deliver hints (event
  type, run, project, sequence number) — never content — for: run started,
  outcome changed, decision opened, decision closed, card proposed, message
  posted, swarm counters changed, session state changed.
- **FR-RT-002** A hint MUST only reach callers who may read its project
  (FR-X-006) and, for chats, its visibility.
- **FR-RT-003** On reconnect the client MUST resume from the last sequence it
  saw (hints are retained for 24 hours); if the gap is older than that it
  MUST refetch every visible list; a hint lost costs latency, never correctness.
- **FR-RT-004** A write the caller just made MUST show at once (optimistic),
  and be reconciled with the server state.

### CLI, MCP and parity (M0, P7-OQ-7)

- **FR-CLI-001** Every CLI command that reads or changes product state MUST
  be an API operation: start (chain or swarm), list, show, answer, steer,
  cancel, benchmark start and score; it is authorised as the token's
  person. Every command acts as that person, except benchmark start and
  score, whose run executes as the Kroker principal (FR-CLI-003).
- **FR-CLI-002** The operator MCP server's verbs MUST go through the same
  API operations as the console; a chat card and an MCP call change state
  through one path.
- **FR-CLI-003** Internal tools that are not product surfaces — the
  benchmark corpus and record tooling under `benchmarks/`, replay, doctor —
  MAY reach the engine directly as the Kroker principal; the plan names
  each one. Starting and scoring a benchmark from the CLI are product
  commands: they go through the API, are authorised as the calling person
  (`pipeline.measure`) and audited with that person, and the benchmark run
  they start executes as the Kroker principal (FR-CLI-001).
- **FR-PAR-001** Each of today's dashboard routes MUST have a parity
  operation in the new API, marked with the route it replaces; the existing
  end-to-end suite MUST pass against the new services, and the old HTTP
  server MUST be removed at M0's exit.

## Edge cases

- A run in Work has no title yet (triage still running): it shows its
  source reference and "untitled", never an empty row.
- Two tabs of the same person: both stay in sync; answering in one updates
  the other.
- The project switcher is on Billing and a hint arrives for Search: no
  visible change except "All projects" counters.
- The live session's host is lost: the stream shows the gap, then resumes
  from the session's checkpoint (spec-platform.md FR-PLT-021).
- Pull to local while a tool escalation is open: refused until it is
  answered.
- A chat's participant loses project membership: they lose the chat,
  including "Only people here" chats.
