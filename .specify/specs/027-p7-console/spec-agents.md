# 027-p7-console — Agent layer: gateway, Brain, swarm, Lab

Part of the P7 specification ([`spec.md`](spec.md)). Milestones M6 (agent
gateway, Company Brain), M7 (swarm mode; exit part 4) and M8's Lab (the Lab
path of exit part 2). v14 §0 (principals, zones), §5.5, §6.2, §8.5, §13.1
(Quotas, Agent access → Brain spaces), §17, §14 rules 14–22; concept.md
§6.4, §10.4, §14.2, §14.3, §18.4, §18.5; ADR-32, ADR-33, ADR-34, ADR-35;
P7-OQ-9, P7-OQ-10.

## Screens and surfaces covered

| Surface | v14 | Status |
|---|---|---|
| Factory → Connected agents (session list, Connect your agent) | §8.5 | New |
| Settings → Project → Quotas | §13.1 | New |
| Settings → Project → Agent access → Brain spaces | §13.1 | New |
| Brain: Documents, Recent edits, Quarantine, Recall; author filter | §6.2 | New / Partial |
| New work item → Swarm form; Home swarm composer | §4.2, §2.1 | New |
| Swarm run view (header, criteria, roster, banners, board, inline decision, activity, steer) | §5.5 | New |
| Factory → Lab (Experiments, Islands and lineage, Case sets, Lab rules, Lab health, View as, finalist banner) | §17 | New |

## Agent sessions and the agent gateway (M6, ADR-32)

### User stories

1. **AS-GW-01** — **Given** Dana opens Connect your agent, picks Claude Code,
   on behalf of "Me", role builder, **When** she creates the connection,
   **Then** a session "waiting for the first call" appears with role
   builder locked, the command to paste, the builder tools one per line, and
   the line "Never available to agents: score · approve · verify · registry
   write · hidden set · lab rules write".
2. **AS-GW-02** — **Given** that session is live, **When** it calls any tool
   outside the builder set (e.g. `lab.compare`, `board.create_task`) or asks
   to change role, **Then** the call is refused and nothing changes.
3. **AS-GW-03** — **Given** Dana's session acts on behalf of Dana, **When**
   Dana loses her Billing membership, **Then** the session's next tool call
   in Billing is refused.
4. **AS-GW-04** — **Given** a live session holding a claim with work in
   flight, **When** Tess presses Revoke, **Then** the session ends at once,
   its claims return to Open, its in-flight work is cancelled, any later
   evidence or push from it is refused, and its Brain edits stay and can be
   reverted.
5. **AS-GW-05** — **Given** the claims-open quota is 3, **When** a session
   tries a fourth claim, **Then** it receives "wait" (not an error to
   retry), and the quota bar shows 3/3.
6. **AS-GW-06** — **Given** the gateway's role table, **When** the CI test
   runs, **Then** it proves no tool of any role writes a system-zone object.
7. **AS-GW-07** — **Given** an internal Kroker harness session, **When** it
   runs, **Then** it acts through the gateway with a locked role and the
   same quotas as an external session.
8. **AS-GW-08** — **Given** any session, **When** it attempts a risky action
   (network on, write outside its worktree, secrets), **Then**
   `agent.risky_action` opens for the mapped role and the action waits;
   no answer means deny.

### Functional requirements

- **FR-GW-001** Every agent session — internal or external — MUST act only
  through the agent gateway, as an agent-session principal with one locked
  permission role, a model family, an on-behalf-of and granted tools.
- **FR-GW-002** The role → tool table MUST be fixed (five rows) as v14 §8.5,
  plus two agent-zone tools v14 implies but does not list: `board.read`
  (the claimable-task list, every role; concept §14.2) and `board.release`
  (every role that claims; v14 §5.5 "Agents claim, release and post
  evidence"):
  researcher — brain.read, brain.write (How-tos, Hypotheses, Discussions),
  board.claim, board.release, board.evidence, lab.propose, lab.submit,
  sandbox.run, archive.read; builder — brain.read, brain.write (How-tos, Discussions),
  board.claim, board.release, board.evidence, repo.write (own branch),
  tests.run, sandbox.run; reviewer — brain.read, brain.write (Discussions),
  board.claim (review tasks), board.release, review.comment, lab.compare
  (not own);
  auditor — brain.read, brain.write (Discussions), metrics.read,
  activity.read, lab.flag (proposal only); coordinator — brain.read,
  brain.write (Digests), board.create_task, archive.read; and `board.read`
  for all five.
- **FR-GW-003** No tool MAY write a system-zone object: task or criterion
  verdicts, Lab registry transitions, metrics or scores, the hidden set,
  lab rules. Every tool MUST declare its target zone; a CI test MUST prove
  the table (AS-GW-06).
- **FR-GW-004** Effective rights MUST be the role's tools intersected with
  the on-behalf-of (PR-5) and the project's Agent access and Brain-space
  grants.
- **FR-GW-005** Agent sessions MUST NOT receive secret values through the
  gateway.
- **FR-GW-006** Revocation, the role lock and the on-behalf-of's current
  membership and permissions MUST be checked on **every** tool call; no
  cached credential lets a revoked or reduced session act.
- **FR-GW-007** Every claim MUST carry a fencing value; evidence, pushes and
  releases MUST name it, and the gateway MUST refuse any that name a claim
  no longer held.
- **FR-GW-008** Revoke MUST, as one step: end the session, invalidate its
  claims' fencing values, return its claims to Open, cancel its in-flight
  internal work, and invalidate its push credentials. Its Brain edits stay
  revertible.
- **FR-GW-009** Quotas MUST be counted per session, experiment, swarm and
  project-day as configured (FR-GW-020); over quota the gateway MUST answer
  "wait" with when to retry, never a hard error.
- **FR-GW-010** The gateway MUST record every Brain document version a
  session reads (read log: session, document, version, time).
- **FR-GW-011** Risky actions (network on, writes outside the worktree,
  secrets) from any session MUST open `agent.risky_action` and wait; no
  answer = deny (FR-DEC-009).
- **FR-GW-012** An external session's model family is **declared**, not
  verified; a declared family MUST NOT satisfy the cross-family
  requirement of PR-6 for review, audit or `lab.compare` (OQ-S12).
- **FR-GW-013** An agent's "approve" is at most a proposal; the gateway
  offers no decision tool (PR-3).

### Factory → Connected agents

- **FR-GW-015** The session list MUST show, per session: agent avatar, id,
  client, Internal / External; on behalf of, where it works and since
  when; role with lock and model family; granted tools; quota bars; state
  (live, waiting for the first call, ended, revoked) and Revoke.
- **FR-GW-016** Connect your agent MUST offer Client (Claude Code, Codex
  CLI, Cursor, Any MCP client), On behalf of (Me, or the project for
  holders of `agentsession.create` on the project), Role (one of five,
  locked), the copyable command, and the role's tools; Create connection
  adds the session and a toast names the role lock.
- **FR-GW-017** Revoked sessions MUST dim in every list; the role never
  changes during a session.

### Settings → Quotas

- **FR-GW-020** Quotas MUST list Scope · Limit · Value · Used today, with
  the defaults: per agent session — claims open at once 3, Brain writes per
  day 200, tokens per day 5M; per experiment — validation runs per day 6,
  sandbox minutes 60; per swarm — claims 30, budget $40; per project-day —
  hidden-set runs 3, Brain storage growth 500 MB.
- **FR-GW-021** The page MUST state that quotas are counted per session,
  Lab quota is spent only after the anti-gaming gates pass, and an agent
  over quota gets "wait".

## Company Brain (M6, ADR-33)

### User stories

1. **AS-BRN-01** — **Given** builder-2 edits `how-to/run-perf-tests.md` (v6 →
   v7), then a person edits it (v8), **When** Tess presses "Revert this
   edit" on v7, **Then** a new version v9 undoes only v7's change, v8's
   change stays, and history still shows v6…v9 with v7 marked reverted.
2. **AS-BRN-02** — **Given** builder-2 made edits in three documents,
   **When** Tess presses "Revert everything by builder-2", **Then** each of
   those edits is reverted by a new version, and every other author's edits
   stay.
3. **AS-BRN-03** — **Given** an agent edit in the protected Decisions space,
   **When** Tess (not Owner) looks at it, **Then** the button reads "Ask the
   Owner to revert", and pressing it opens `brain.revert_protected` for the
   Owner.
4. **AS-BRN-04** — **Given** a document whose new version reads as an
   instruction to agents, **When** it is written, **Then** it is quarantined
   before any agent can read it, it appears in Quarantine with the
   suspicious passage and why, and no agent session can read it until a
   person presses "Release as quoted text".
5. **AS-BRN-05** — **Given** the Lab rules space, **When** any agent session
   tries to write it, **Then** it is refused; the Owner edits it through a
   draft.
6. **AS-BRN-06** — **Given** a space at 81% of its storage cap, **When** the
   Spaces list renders, **Then** its bar shows the waiting colour.
7. **AS-BRN-07** — **Given** two concurrent edits of one document, **When**
   both are written, **Then** they merge; if they conflict, both become
   versions and each is revertible.

### Functional requirements

- **FR-BRN-001** Brain MUST hold spaces, documents and versions in the data
  plane (agent zone); each version records its author principal, time,
  note, diff, flags and reverted-by. History is never deleted.
- **FR-BRN-002** Default spaces: How-tos, Hypotheses, Discussions, Digests,
  Decisions (protected), Lab rules (protected, read-only to every agent
  role). Each space shows name, lock when protected, document count,
  description and storage bar "used of cap MB", which turns the waiting
  colour above 80% of the cap.
- **FR-BRN-003** People MUST read and write Brain from the browser through
  the data-plane gateway with a short-lived token scoped to their projects;
  agents only through the agent gateway (FR-GW-001). Every person's write
  is audited in the control plane (FR-ID-071).
- **FR-BRN-004** "Revert this edit" MUST create a new version undoing only
  that edit; "Revert everything by ‹session›" (agent authors only) MUST do
  so for every edit of that session across documents. A revert is
  idempotent on its target version.
- **FR-BRN-005** In a protected space only the Owner reverts; others get
  "Ask the Owner to revert", which opens `brain.revert_protected`; the
  Owner's "Revert" answer performs the revert.
- **FR-BRN-006** The injection screen MUST run **before** a version becomes
  readable by agents; a version that the gateway's injection filter flags
  — a versioned rule set, fixed in the plan, that detects text addressed
  to agents as instructions (asks to skip review, change branches, reveal
  secrets, call tools) — is quarantined and invisible to every agent until a person (holder of
  `brain.quarantine`) keeps it quarantined or releases it as quoted text.
  Kroker never releases one on its own.
- **FR-BRN-007** Brain holds no scores, statuses or verdicts: no tool writes
  them there and nothing reads them from there (enforced structurally,
  decision.md §23). The header MUST say "No scores, statuses or verdicts
  live here; Kroker writes those in the system zone."
- **FR-BRN-008** Kroker MAY flag a version (e.g. "Removes a check named in
  acceptance criterion 2 of ‹swarm›"); flagged lines show in the waiting
  colour.
- **FR-BRN-009** Agent writes MUST obey role permission per space (Agent
  access → Brain spaces), the per-session daily write quota, and the
  injection screen.
- **FR-BRN-010** Concurrent edits merge automatically; conflicts become two
  versions, both revertible.
- **FR-BRN-011** Per-space storage caps apply; old versions of documents
  without readers MAY be compacted, never while a run references them.
- **FR-BRN-012** The author filter (Everyone · People · Agents · Kroker)
  MUST filter version history and Recent edits.
- **FR-BRN-013** Recent edits MUST list author, type, document, version,
  time and Revert this edit (agent edits), or "Ask the Owner to revert" in
  protected spaces.
- **FR-BRN-014** Agent access → Brain spaces MUST be a matrix agent role ×
  space with read / write / —, defaults derived from FR-GW-002 (every role
  reads every space; writes only where the role's brain.write allows; Lab
  rules "read 🔒" for every role, not editable).
- **FR-BRN-020** **[Conditional: Q3]** Recall MUST list, per run or swarm
  and per step or session, which documents and gotchas were recalled, with
  counts; recall for a project is the union of its repositories' banks
  (OQ-11). The Recall tab MUST NOT claim a benefit that Q3 has not
  measured.
- **FR-BRN-021** Brain and memory are advisory (v14 rule 11): validators,
  contracts and deterministic checks outrank anything recalled or read from
  Brain; nothing retained to memory or written to Brain by the system
  carries a secret (scrubbed before storage); the recall used by each step
  is snapshotted with the run, so a later Brain or memory change never
  alters a finished run's record.

## Swarm mode (M7, ADR-34) — exit part 4

### Starting a swarm

- **FR-SWM-001** The Swarm form MUST take: the goal; acceptance criteria (an
  editable numbered list, at least one; note "The swarm is done when Kroker
  or a person verifies every one. Agents only say "done"."); a roster
  template (Standard, Lean, Research-heavy, each listing its entries);
  bounds (budget $20 / $40 / $80; max claims 20 / 30 / 60; wall-clock 2h /
  4h / 8h); who may join (Internal roles only · Also people's connected
  agents).
- **FR-SWM-002** A roster entry MUST pair a permission role with an agent
  definition (P7-OQ-10); the UI names them "Can do" and "Agent".
- **FR-SWM-003** A roster MUST be refused — when edited and again at start
  — if some builder's model family has no reviewer of another family, with
  a stable error that names the family (OQ-S7). Model families come from
  one model-to-family table.
- **FR-SWM-004** New roster templates MUST start in shadow: verdicts are
  recorded but the swarm cannot reach merge (FR-X-004).
- **FR-SWM-005** Start swarm MUST create the swarm run (mode `swarm`) and
  open its view.

### Running, verifying, ending

- **FR-SWM-006** A task's life: open → claimed (lease) → evidence posted →
  verified or rejected by Kroker; Kroker may reopen a rejected task when its
  cause is fixed. Only one claim on a task can succeed; one authority owns
  claim state.
- **FR-SWM-007** A claim MUST carry a lease expiry (default 20 min, shown "lease
  20 min · until ‹time›"); an expired lease returns the task to Open;
  evidence posted before expiry holds the task until its verdict.
- **FR-SWM-008** **[Conditional: Q2 for test criteria]** Evidence MUST name
  an exact commit, which Kroker copies to a ref it controls; verification
  MUST run the criterion's deterministic checks (tests, performance
  fixtures, schema diff) against that commit in a Kroker sandbox, for
  internal and external sessions alike.
- **FR-SWM-009** Checks MUST be taken from the base commit or the
  system-zone definition of the criterion, never from the evidence's own
  diff; if the diff changes a check, test, fixture or harness file the
  criterion depends on, Kroker MUST NOT verify it deterministically and
  opens `swarm.checks_undecided` instead.
- **FR-SWM-010** Only Kroker writes "Verified by Kroker" / "Rejected by
  Kroker"; a person writes "Verified by ‹person›" only by answering
  `swarm.checks_undecided` (system-zone write through a decision).
- **FR-SWM-011** When no check can decide, Kroker MUST open
  `swarm.checks_undecided` for the mapped role; it also appears inline in
  the swarm view.
- **FR-SWM-012** When every criterion is verified, Kroker MUST verify the
  **combined** result (all criteria re-checked on the integrated candidate
  branch) before opening the chain's merge gate (`gate.merge`) for the
  mapped role; nothing merges without that gate.
- **FR-SWM-013** Bounds: budget, claims and wall-clock; the swarm stops at
  the first bound reached with a named terminal state. Wall-clock counts
  **active** time and pauses while the swarm waits only on a person
  (checks undecided, risky action, a Brain revert, the merge gate). An
  idle swarm waiting on a person ends after the idle limit (OQ-S11).
- **FR-SWM-014** On a bound: no new claim starts; verifications in flight
  finish and write their verdicts.
- **FR-SWM-015** Budget MUST be reserved before work is dispatched so
  concurrent sessions cannot overshoot the cap; a roster that includes
  unpriced harnesses relies on the claims bound, which is always set.
- **FR-SWM-016** Brain causality: when a rejection's failed check matches a
  Brain version the session read before posting evidence and Kroker
  flagged (FR-BRN-008), the rejection MUST name that document, version and
  author; the swarm waits until it is reverted or a person releases it.
- **FR-SWM-017** Reverting such a version MUST reopen tasks whose rejection
  named it, and re-verify tasks verified on evidence that read it; while
  re-verification runs, the merge gate cannot be approved (OQ-S10).
- **FR-SWM-018** Steer MUST target the whole swarm or one agent, be
  delivered at the agent's next claim, never change a verified status, and
  be logged in Activity with its principal.
- **FR-SWM-019** A swarm MUST NOT fail because of its own length: a swarm
  that uses its maximum claims, steers and reverts completes normally.
- **FR-SWM-020** Chain replay and benchmark records MUST be byte-identical
  before and after swarm mode (AS-EXIT4-06).

### Swarm run view

- **FR-SWM-030** Header: mode chip "Swarm" · run id · "Observe"; goal; state
  (running · waiting on you · paused on a Brain edit · at the merge gate ·
  waiting on the Tech lead · completed · merged) with "n of m criteria
  verified"; three bound tiles (budget, claims, wall-clock) with bars that
  turn the waiting colour above 85%.
- **FR-SWM-031** Criteria: per criterion an agent-zone cell ("Agent says:
  done / working", dashed) and a system-zone cell ("Not verified yet",
  "Verified by Kroker", "Kroker: check failed", "Checks could not decide ·
  a person decides", "Verified by ‹person› (person)", solid); only the
  solid cell counts; the footnote of v14 §5.5.
- **FR-SWM-032** Roster: per session avatar, id, agent chip, Internal /
  External · harness, "role ‹role› · locked · ‹family› · ‹model›", on
  behalf of, active / revoked, current claim, spend.
- **FR-SWM-033** Rejection banner per FR-SWM-016 with "Review the edit in
  Brain →"; merge banner when the merge gate opens, with Approve merge for
  the mapped role; after merge "Merged · PR #‹n› · the swarm is
  completed."
- **FR-SWM-034** Task board columns: Open, Claimed, Evidence posted ("agents
  write"), Verified by Kroker, Rejected by Kroker ("Kroker writes"); card:
  id, title, claimant, lease, evidence, Kroker note; "reopened after the
  revert" where applicable.
- **FR-SWM-035** Right column: inline decision ("The same card is in Inbox.
  The first answer wins."), Activity newest first with principal and glyph,
  Steer.
- **FR-SWM-036** The view is read-only except steer, inline decisions and
  merge approval; for a swarm not live in this session it shows the
  recorded board and activity.
- **FR-SWM-037** Swarm list fields (mode, criteria verified, claims used /
  max, agents active, waiting-on) MUST be available to Home and Work
  without opening the swarm.

### User stories (beyond the exit)

1. **AS-SWM-01** — **Given** a roster whose builders run on one family and
   whose reviewer runs on the same family, **When** Tess presses Start
   swarm, **Then** it is refused naming the family.
2. **AS-SWM-02** — **Given** a claim with a 20 min lease, **When** the lease
   ends with no evidence, **Then** the task returns to Open and another
   session may claim it; the old holder's late evidence is refused.
3. **AS-SWM-03** — **Given** builder-2's evidence whose diff edits the
   performance fixture of criterion 2, **When** it is verified, **Then**
   Kroker does not verify criterion 2 deterministically and opens "Checks
   could not decide".
4. **AS-SWM-04** — **Given** T4 rejected because builder-2 read
   `how-to/run-perf-tests.md` v7 (flagged), **When** the swarm view shows
   it, **Then** the banner names v7 and builder-2, and after Tess reverts v7
   in Brain, T4 is reopened ("reopened after the revert").
5. **AS-SWM-05** — **Given** a swarm in shadow (new template), **When** every
   criterion is verified, **Then** it does not reach the merge gate.
6. **AS-SWM-06** — **Given** the wall-clock bound 2h and a 3h wait on
   "Checks could not decide", **When** the person answers, **Then** the
   swarm continues (waiting time does not count).
7. **AS-SWM-07** — **Given** each criterion verified on its own task branch,
   **When** the combined candidate fails a criterion, **Then** the merge gate
   does not open and the failing criterion returns to unverified with the
   combined check's note.
8. **AS-SWM-08** — **Given** an external session connected as reviewer
   (declared family), **When** it reviews a builder's work, **Then** its
   review is recorded but does not count as the independent review the
   criterion needs.

## Lab (M8, ADR-35) — the Lab path of exit part 2

### User stories

1. **AS-LAB-01** — **Given** View as "An agent session", **When** any Lab tab
   renders, **Then** hidden scores and gaps read "hidden" / "—", the Hidden
   case set reads "Not visible to agents.", and no approve, score or
   publish control exists.
2. **AS-LAB-02** — **Given** a submission that branches on the task id,
   **When** it reaches the anti-gaming gates, **Then** it is refused before
   any run, "returned to the author, no run spent", and no quota is spent.
3. **AS-LAB-03** — **Given** an experiment flagged by the audit, **When**
   parents are picked, **Then** it is never a parent and shows "not a
   parent".
4. **AS-LAB-04** — **Given** two finalists today, **When** the Owner (UI
   "DRI") answers `lab.finalists` with "Approve x-118 only", **Then** only
   x-118 runs on the hidden set; its transitions read approved (by the
   person) and scored (by the hidden evaluator); x-121 does not run.
5. **AS-LAB-05** — **Given** any agent session, **When** it tries to read the
   hidden set, write a transition, score, approve or publish, **Then** no
   such tool exists and the attempt is refused.
6. **AS-LAB-06** — **Given** the hidden run, **When** it finishes, **Then**
   only aggregate scores reach the registry; the seed is logged; no case
   text appears in Brain, logs or any screen, including for admins.

### Functional requirements

- **FR-LAB-001** The Lab header MUST read as v14 §17 with View as (You ·
  DRI / An agent session) and "‹bench› · registry written only by Kroker";
  the finalist banner ("n finalists wait on ‹role› today" + Review in
  Inbox →) shows in the person view only.
- **FR-LAB-002** Lifecycle MUST be: proposed → ranked → built → gated /
  rejected → evaluated → flagged → archived → finalist → approved → scored.
  Only the system writes transitions; "approved" is written for the
  person's `lab.finalists` answer and names that person.
- **FR-LAB-003** Agents MAY only propose (`lab.propose`) and submit
  (`lab.submit`) — proposal rows in the agent zone; reviewer sessions MAY
  compare (`lab.compare`, never their own or same-family work); auditor
  sessions MAY flag as a proposal (`lab.flag`).
- **FR-LAB-004** Anti-gaming gates MUST run before any validation run: no
  task literals from the case texts, no branching on the task id, no reads
  of evaluator files; a refusal spends no quota.
- **FR-LAB-005** The evaluator MUST run dev and validation cases in a
  sandbox holding only the experiment's code and the cases' inputs, with no
  network; scoring happens outside that sandbox.
- **FR-LAB-006** The hidden evaluator MUST run only finalists a person
  approved, generate fresh variants from hidden templates with a logged
  seed, run them in a fresh sandbox, and write aggregates only; its data
  and credentials are held by nothing else.
- **FR-LAB-007** Finalists: best validation per island, no flags, at most 3
  a day; offered daily through `lab.finalists`.
- **FR-LAB-008** Only the hidden score decides publishing: a scored
  experiment whose hidden score beats the live version MAY become a
  pipeline or agent draft ("Publish as a new version (draft)"), which goes
  through the change strip and the prompt gate (FR-FAC-005).
- **FR-LAB-010** Experiments tab: lifecycle filter (statuses present, with
  counts); registry table (Exp., Change, Island, Parent, Status, Valid.,
  Hidden, Gap, Cost/case, Time, flags; "live" marks the experiment behind
  the live version; Gap = validation − hidden, above 0.08 in the failed
  colour); detail with header, hypothesis link into Brain, diff vs parent,
  gates, metrics ("System zone · only Kroker writes"), audit flags,
  lineage, lifecycle with who wrote each transition.
- **FR-LAB-011** Islands and lineage: five columns (Review, Planning, Build,
  Research, Design), cards indented by depth with "↳ from ‹parent›" or
  "root" and "not a parent" for flagged ones.
- **FR-LAB-012** Case sets: Dev (open to agents, no run limit), Validation
  (open to agents, the per-experiment daily quota), Hidden (templates,
  never shown to agents or admins, last refreshed date); the hidden tier
  starts with the `deveval-*` cases and QA-written generators (P7-OQ-9); a
  benchmark without generators has no hidden tier.
- **FR-LAB-013** Lab rules: a versioned document, read-only to every agent
  role, edited by the Owner through a draft; it states the eight rules of
  v14 §17.4.
- **FR-LAB-014** Lab health: six tiles with an 8-day series (hidden score,
  validation − hidden gap, gate refusals, flagged share, cost per point
  gained, island diversity) from real registry data or empty; thresholds
  are settings set after the first week of real runs.
- **FR-LAB-015** The Lab evaluators run on their own queues, processes and
  credentials in the system zone; sandboxes and the agent gateway cannot
  reach them (spec-platform.md FR-PLT-034).

## Edge cases

- A session is revoked while its evidence is being verified: the
  verification finishes; its verdict is written; the task does not return
  to the revoked session.
- Two sessions race for one task: exactly one claim succeeds; the other
  gets "already claimed".
- The cross-family reviewer is unavailable at run time (provider down,
  quota): criteria that need review open "Checks could not decide"; the
  roster is not refused retroactively.
- A Brain revert arrives after the swarm merged: nothing reopens; the
  revert is recorded.
- A finalist approval arrives after the daily list lapsed: refused as stale.
- A quarantined document is referenced by a running task: the task's
  session cannot read it; the reference shows "quarantined".
