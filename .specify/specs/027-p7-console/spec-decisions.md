# 027-p7-console — Decisions, Inbox, proposals

Part of the P7 specification ([`spec.md`](spec.md)). Milestones M4 (routing,
Inbox), M5, and the kinds added by M6–M8; epics E-96, E-105; FR-1502,
FR-1503, FR-1513. v14 §3, §13.1 "Who decides", §14 rules 2, 5; concept.md
§10.3, §18.2; ADR-26 (the workflow owns the decision); P7-OQ-4.

## Screens and surfaces covered

| Surface | v14 | Status |
|---|---|---|
| Inbox (list, detail, tabs For me / My projects, empty state) | §3 | Partial |
| Decision card in the task's chat | §2.2 | New |
| Inline decision in the swarm view | §5.5 | New |
| Decision through a bound notification channel (Slack) | §3, §14 rule 2 | Planned |
| Proposals (below decisions) | §3 | Partial |
| Sidebar Inbox badge; Home "Waiting on you" | §1.1, §2.1 | Partial |

## Catalogue of decision kinds

The set is **open** (FR-X-016): clients render an unknown kind with its
label, lead and buttons. The identifiers below are the names used in "Who
decides"; the contract fixes the wire spelling, and the engine's existing
kinds (`clarify`, `stage_gate`, `task_escalation`, `merge_gate`) map onto
them. Every kind has the same card anatomy (FR-DEC-020).

| Kind | UI label | Opened by | Default role (P7-OQ-4) | Answers → effect | No answer | Extra permission to answer |
|---|---|---|---|---|---|---|
| `clarify` | Question | clarify step | Product owner | **Send answer** (text required) → delivered to the run | waits | — |
| `triage.hold` *(name proposed)* | Hold for a person | triage holds an item (billing, auth, data migration, alert — v14 §11) | Tech lead (OQ-S13) | pick a route (**Standard** · **Research first** · **Code only**) → the run continues on it · **Close** | waits | — |
| `gate.architecture` | Review | architecture gate | Tech lead | **Approve** · **Revise with guidance** (text required) · **Reject** | auto-reject at the gate's deadline, shown on the card | — |
| `gate.plan` | Review | plan gate | Tech lead | as above | as above | — |
| `gate.task` | Tests still failing | task gate after `max_fix_attempts` | Tech lead | **Approve** (accept task) · **Revise with guidance** (+ "Let the agent edit the locked tests") · **Reject** (task quarantined, run fails) | waits | — |
| `tool.escalation` | Needs permission | containment rule `escalate` | Tech lead | **Allow once** → the deferred call runs in the same session · **Deny** → refusal returned to the agent | **Deny** after the escalation timeout (OQ-S9) | — |
| `design.review` | Design review | a step whose "Who approves" is Designer | Designer | **Approve** · **Revise with guidance** · **Reject** | waits | — |
| `gate.merge` | Merge | merge gate (chains **and** swarms) | Tech lead | **Approve merge** · **Reject** | waits | — |
| `gate.deploy` | Deploy | deploy gate | Tech lead | **Approve** · **Reject** | waits | — |
| `budget` | Over budget | run budget reached | Owner | **Add $‹increment›** (raises the ceiling by one increment: the project's budget-increment setting, default $10) · **Stop the run** | waits; the run stays paused | `budget.edit` not required; Owner holds it by default |
| `factory.measured` | Measured — publish? | a draft measurement finished | Tech lead | **Publish** → publishes that draft as the answering person · **Don't publish** · **Hold** | waits | `pipeline.publish` or `agent.publish` |
| `lab.finalists` | Approve finalists | Lab, daily | Owner (UI word "DRI") | **Approve all** · **Approve ‹id› only** (per finalist) · **Hold** → nothing runs today | lapses at the next daily list | — |
| `swarm.checks_undecided` | Checks could not decide | swarm verification | Tech lead | **Verify the criterion** (it becomes "Verified by ‹person›") · **Send back as a task** (a task goes to the board) | waits; the criterion stays unverified | — |
| `agent.risky_action` | Agent asks for a risky action | agent gateway (any harness, any session) | Tech lead | **Allow once** (this call only) · **Deny** | **Deny** after the escalation timeout (OQ-S9) | — |
| `brain.revert_protected` | Revert request | Brain, protected space | Owner | **Revert** → a new version restores the text · **Keep the edit** → the requester is told | waits | — |

Notes:

- v14 routes `gate.plan` to Product owner and Deploy to QA; the binding
  defaults are Tech lead (spec.md §Reconciled conflicts). Any project MAY
  remap them.
- "DRI" is only a UI word for whoever holds the role `lab.finalists` maps
  to; it is never a role name in the contract or the permission table.
- Labels for swarm answers are written by the workflow per criterion (v14
  example: "Not part of the contract" / "Keep the old order"); the two
  effects above are fixed.

## User stories

### US-DEC-1 — A decision reaches the right people, and only them (P1)

**Independent Test**: three people in distinct roles; open one decision of
each kind; check each person's "For me" and "My projects".

1. **AS-DEC-01** — **Given** Pat (Product owner), Tess (Tech lead) and Olga
   (Owner) in Billing with default "Who decides", **When** one decision of
   every kind opens in Billing, **Then** Pat's "For me" holds exactly
   `clarify`; Tess's holds every kind mapped to Tech lead; Olga's holds
   `budget`, `lab.finalists` and `brain.revert_protected`; and everyone's
   "My projects" holds all of them with "waiting on ‹names›".
2. **AS-DEC-02** — **Given** an open `gate.plan` in Billing, **When** Pat (not
   mapped) tries to answer it through any surface, **Then** it is refused
   and the decision stays open.
3. **AS-DEC-03** — **Given** an open `gate.plan`, **When** Olga remaps
   `gate.plan` to Product owner, **Then** the open decision leaves Tess's
   "For me" and appears in Pat's without a reload beyond the real-time
   budget (SC-004).
4. **AS-DEC-04** — **Given** two Tech leads, **When** both answer the same
   decision within a second, one in Inbox and one in the chat, **Then**
   exactly one answer takes effect, the answering surface of the other
   reports "already decided by ‹first› · ‹outcome›" (not success), and the
   late answer is recorded.
5. **AS-DEC-05** — **Given** an open decision, **When** an agent principal
   (any role, any on-behalf-of) calls the answer operation, **Then** it is
   refused because it is not a person.
6. **AS-DEC-06** — **Given** an automation running as Dana, **When** it
   attempts to answer a decision Dana could answer, **Then** it is refused.
7. **AS-DEC-07** — **Given** a decision reaches a bound Slack channel,
   **When** a Slack user who maps to Tess answers, **Then** it counts as
   Tess's answer; **When** an unmapped Slack user answers, **Then** it is
   refused and the user is told why.

### US-DEC-2 — Plain-language cards, one card on every surface (P1)

1. **AS-DEC-08** — **Given** any open decision, **When** it is opened in
   Inbox, in the task's chat and (for swarms) in the swarm view, **Then**
   the same card shows: kind label, who it is for, a one-sentence lead,
   facts, one outcome line per button, "Open the chat →", "Also sent to
   ‹names›" and a collapsed "Technical details" (type, run, node, schema,
   raw fields, policy text).
2. **AS-DEC-09** — **Given** a decision is answered, **When** any surface
   shows it afterwards, **Then** the card is gone from every "For me" list,
   the chat holds "‹name› decided · ‹outcome›", and the card shows who
   decided and when.
3. **AS-DEC-10** — **Given** a tool escalation that is the second of three
   allowed in the run, **When** it is shown, **Then** the facts include "2
   of 3 requests this run".
4. **AS-DEC-11** — **Given** an unanswered `tool.escalation` or
   `agent.risky_action`, **When** the escalation timeout passes, **Then**
   the call is denied, the card closes with "No answer · denied", and the
   agent receives a refusal.
5. **AS-DEC-12** — **Given** a decision whose facts quote what an agent
   said, **When** it is shown in Inbox or Slack, **Then** agent-written text
   is framed as agent zone and Kroker's check results as system zone, and
   agent text cannot render as a check mark, status or button.

### US-DEC-3 — Proposals are measured before they are applied (P2)

1. **AS-DEC-13** — **Given** a proposal from the retro pass, **When** Dana
   presses "Measure on benchmark", **Then** its state becomes "Measuring…",
   then "Measured · ‹verdict›" with before → after per metric, and nothing
   changed in any definition.
2. **AS-DEC-14** — **Given** a measured proposal, **When** Tess presses
   "Apply as new version", **Then** the change passes the prompt gate and
   becomes a new version that new runs use; running ones keep theirs.
3. **AS-DEC-15** — **Given** an unmeasured proposal, **When** anyone tries to
   apply it, **Then** Apply is not offered and the operation is refused.

## Functional requirements

### Routing and answering

- **FR-DEC-001** Every decision MUST carry its kind, run, project and the
  role it routes to; the role MUST be read from the project's "Who
  decides" at read time, so a remap applies at once (concept §9).
- **FR-DEC-002** "For me" MUST list open decisions in the caller's projects
  whose kind maps to a role the caller holds; "My projects" MUST list every
  open decision in the caller's projects with "waiting on ‹names›".
- **FR-DEC-003** The answer operation MUST accept **person** principals only
  (PR-3), in an interactive session, a token with the decision-answer
  scope, or a mapped notification-channel identity; it MUST refuse agent
  principals and automation contexts (FR-ID-034).
- **FR-DEC-004** The answer operation MUST refuse a person who does not hold
  the mapped role in the decision's project **at answer time**, or who
  lacks the kind's extra permission (catalogue column).
- **FR-DEC-005** Decisions MUST be read from the run that owns them and
  never copied into a second store (ADR-26); a decision card stored in a
  chat is a reference (run, pending key) rendered from the run's state.
- **FR-DEC-006** First answer wins: the run MUST accept exactly one answer
  per decision; every later answer MUST be recorded as late with its
  principal and time; the answering caller MUST learn synchronously
  whether its answer won or was late, and who won (no optimistic success).
- **FR-DEC-007** An answer MUST name the decision version it answers; an
  answer to a decision that is already closed or superseded MUST be
  refused as stale.
- **FR-DEC-008** An answer MUST record: the person, the channel, the
  outcome, any guidance text, and the time. The run's decision record MUST
  list every decision with kind, routed role, answering principal, outcome
  and time (exit part 1).
- **FR-DEC-009** Unanswered `tool.escalation` and `agent.risky_action`
  decisions MUST resolve to Deny after the escalation timeout (OQ-S9). On
  harnesses that cannot pause for a person, escalation MUST become deny
  (v14 §8.3 "Access rules").
- **FR-DEC-010** "Revise with guidance" and "Send answer" MUST require text.
- **FR-DEC-011** Notification channels: a decision MUST reach every bound
  channel the project routes the kind to; answers from a channel MUST be
  mapped to a Kroker person or refused; the channel MUST be told the result
  (won, late, refused).
- **FR-DEC-012** Answering MUST post "‹name› decided · ‹outcome›" into the
  task's chat and remove the card from every "For me".
- **FR-DEC-013** When no one holds the mapped role, the decision MUST stay
  open, show "no one holds ‹role›" on "My projects", and alert the
  project's Owners.
- **FR-DEC-014** `factory.measured` and the Publish button MUST converge:
  both perform the same publish of the same draft; whichever happens first
  closes the other (a publish by button closes the decision as "published
  by ‹name›"; an answer disables the button).

- **FR-DEC-015** The chat's "Approve / deny tool" card is the
  `tool.escalation` decision itself, rendered in the thread: answering it
  follows FR-DEC-001…012 (mapped role, first answer wins, deny on timeout);
  it is not a card confirm (FR-CHT-002).

### The decision card

- **FR-DEC-020** Every card MUST show: kind label, age, plain title, project
  · work item, who it is for (role and names), one-sentence lead, facts,
  one outcome line per answer, "Open the chat →", "Also sent to ‹names›",
  and collapsed "Technical details".
- **FR-DEC-021** Lead, title and facts are class B (FR-X-017); detail that
  is customer content (diffs, test output, artifact text) is linked through
  the data-plane gateway, not embedded. The contract bounds each of these
  fields at 4,000 characters (FR-CHT-012's bound), and a longer one is
  refused where it is written.
- **FR-DEC-022** Facts per kind MUST be as v14 §3: tool escalation (file or
  command, why the agent asked, "n of m requests this run"); tests still
  failing (failing tests, agent and model); over budget (spent vs limit,
  where it paused); review (artifact summary, revisions left, auto-reject
  deadline); question (question, why it matters, what Kroker found);
  approve finalists (finalists with island and validation score, cost of
  the hidden run); checks could not decide (criterion, what the agent says,
  which checks ran, related Brain document); risky action (session, on
  behalf of, role, command, why it asked, default); revert request (edit,
  version, author session, change, space); measured (before → after per
  metric, cases, verdict).
- **FR-DEC-023** Agent-written text on a card MUST be framed as agent zone
  and escaped on every surface, including notification channels;
  Kroker-written results MUST be framed as system zone (skeptic, unlisted
  mode 3).

### Inbox screen

- **FR-DEC-030** Inbox MUST be two panes (list, selected decision) with the
  subtitle "Decisions that wait on you. The same card is in the task's
  chat.", tabs **For me** and **My projects**, and the empty state "Nothing
  waiting on you."
- **FR-DEC-031** The sidebar Inbox badge and Home "Waiting on you" (up to 5)
  MUST count exactly the "For me" set.
- **FR-DEC-032** The project switcher MUST filter Inbox; "All projects" MUST
  show the union of memberships only.

### Proposals

- **FR-DEC-040** Proposals MUST be listed below decisions under "ideas to
  improve the factory · nothing changes until you apply", each with title
  and state (Not measured yet / Measuring… / Measured · helped | hurt | no
  observed effect | confounded).
- **FR-DEC-041** A proposal's detail MUST show Now, Proposed and Why, and
  after measurement before → after per metric and a verdict.
- **FR-DEC-042** One proposal holds one change; a measurement measures one
  change.
- **FR-DEC-043** Apply MUST be offered only for a measured proposal, MUST
  pass the prompt gate, and MUST create a new version that new runs pin
  (FR-X-003). Dismiss (`proposal.apply`) MUST close the proposal and record
  who dismissed it.
- **FR-DEC-044** Enterprise MAY require a second person to approve before
  apply (capability); in Community apply is one person with
  `proposal.apply`.
- **FR-DEC-045** A proposal's Now, Proposed and Why are text the retro pass
  chose to publish, under FR-CHT-012's rule: at most 4,000 characters each,
  no embedded customer content (runs, diffs and test output are linked by
  reference through the data-plane gateway). The proposed change itself is
  a definition change — configuration, class C — applied through the
  draft path, never free text.

## Edge cases

- A run is cancelled while its decision is open: the decision closes as
  "run cancelled" on every surface; late answers are refused as stale.
- A run continues-as-new while a decision is open: the decision's address
  stays valid (it names the run by its stable id).
- The deny timeout fires at the same moment a person allows: first wins;
  the loser's surface shows the actual result.
- A notification channel is unbound while decisions are out on it: answers
  from it are refused from then on; the decisions stay open in Inbox.
- Budget "Add $10" pressed twice by two Owners: one increment applies; the
  second is late.
