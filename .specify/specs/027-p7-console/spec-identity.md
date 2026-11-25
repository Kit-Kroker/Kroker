# 027-p7-console — Identity, projects, permissions, editions, settings

Part of the P7 specification ([`spec.md`](spec.md)). Milestones M0 (capabilities,
`ee/` boundary) and M1 (identity, company, projects); epics E-93, E-94;
FR-1501. v14 §13 (Settings), §16 (Editions); concept.md §10, §17.1; ADR-30,
ADR-36; P7-OQ-3, P7-OQ-4, P7-OQ-7.

## Screens and surfaces covered

| Surface | v14 | Status in v14 |
|---|---|---|
| Sign-in, sign-out, first-run Owner bootstrap | §16.3 "Projects and people" | New |
| Project switcher, New project | §1.1 | New |
| Settings → Project → Members and roles | §13.1 | New |
| Settings → Project → Who decides (all rows, incl. v14 rows) | §13.1 | Planned / New |
| Settings → Instance (Community) / Company (Enterprise) → People | §13.2, §16.4 | New |
| Settings → Instance → Where data lives | §13.2 | New |
| Settings → Organization (what Enterprise adds, licence key) | §16.4 | New |
| Settings → You → My agents (MCP) and personal tokens; theme | §13.3, §1.1 | Partial |
| Audit log | §16.3 "Audit" | New |

Connected resources, Agent access, Integrations, Models and keys and Budgets
are in [`spec-factory.md`](spec-factory.md); Quotas and Agent access →
Brain spaces are in [`spec-agents.md`](spec-agents.md).

## User stories

### US-ID-1 — Sign in and see only my projects (P1)

**Independent Test**: two people with memberships in different projects
sign in; each sees only their own projects, counters and lists.

1. **AS-ID-01** — **Given** an anonymous browser, **When** it opens any
   console page or calls any operation, **Then** pages redirect to sign-in
   and every operation answers "unauthenticated" (no data, no counts).
2. **AS-ID-02** — **Given** Ann is a member of Billing only and Ben of
   Search only, **When** each opens Work, Inbox, chats, Artifacts and
   Metrics with "All projects", **Then** Ann sees only Billing items and
   Ben only Search items, and every counter counts only those.
3. **AS-ID-03** — **Given** Ann is signed in, **When** the console loads,
   **Then** it shows her name, her projects with colour and description,
   and her role in each, all from one "who am I" read.
4. **AS-ID-04** — **Given** Ann signs out, **When** she presses Back or
   reuses an old tab, **Then** no data is shown and every call is refused
   until she signs in again.

### US-ID-2 — Bootstrap and run a company (P1)

1. **AS-ID-05** — **Given** a fresh install, **When** the installer opens the
   one-time bootstrap link, **Then** the person who completes sign-in
   becomes the company Owner, the link stops working, and the audit log
   records the bootstrap.
2. **AS-ID-06** — **Given** an install without its own identity provider,
   **When** it is started with the bundled identity-provider profile,
   **Then** people can be invited by email and sign in with local accounts
   through the same sign-in flow (P7-OQ-3).
3. **AS-ID-07** — **Given** Olga is the company Owner, **When** she creates
   the project "Billing" with a goal and colour, **Then** it appears in her
   switcher, she is its Owner, and the audit log records it.

### US-ID-3 — Members, roles and who decides (P1)

1. **AS-ID-08** — **Given** Olga owns Billing, **When** she invites Tess as
   Tech lead, **Then** Tess, after signing in, sees Billing with role Tech
   lead, and Settings → Members shows what Tess decides (from "Who
   decides").
2. **AS-ID-09** — **Given** Tess is Tech lead of Billing, **When** she tries
   to make someone Owner, **Then** it is refused: only an Owner grants or
   removes Owner.
3. **AS-ID-10** — **Given** Billing's "Who decides" maps `gate.plan` to Tech
   lead, **When** Olga changes it to Product owner, **Then** open and future
   `gate.plan` decisions in Billing route to Product owners at once, and the
   change is an audited policy diff.
4. **AS-ID-11** — **Given** "Who decides", **When** someone maps a decision
   kind to Viewer, or to a role that does not hold the permission that
   answering it needs, **Then** the change is refused with the reason.

### US-ID-4 — Tokens for the CLI and MCP clients (P2)

1. **AS-ID-12** — **Given** Dana in Settings → You → My agents, **When** she
   creates a personal access token for projects Billing and Search with an
   expiry, **Then** the secret is shown once, the list shows name, scope,
   expiry and last used, and the CLI with it acts as Dana.
2. **AS-ID-13** — **Given** Dana's token without the decision-answer scope,
   **When** the CLI tries to answer a decision Dana could answer in the
   browser, **Then** it is refused for scope; with the scope it succeeds and
   the audit row records the token as the channel.
3. **AS-ID-14** — **Given** Dana revokes a token, **When** a client uses it,
   **Then** the next call is refused.

### US-ID-5 — Editions and capabilities (P2)

1. **AS-ID-15** — **Given** an install with no licence key, **When** any
   person opens the console, **Then** the console is complete for
   Community, shows no padlocks and no disabled Enterprise controls, and
   Settings → Organization lists what Enterprise adds and where to enter a
   key.
2. **AS-ID-16** — **Given** a Community install, **When** a client calls an
   operation that belongs to an Enterprise capability, **Then** it answers
   "not found".
3. **AS-ID-17** — **Given** the Owner enters a valid key, **When** the
   console reloads its capabilities, **Then** the covered features appear
   without a deploy.
4. **AS-ID-18** — **Given** the key expires, **When** the grace period ends,
   **Then** Enterprise settings become read-only and no running work stops.
5. **AS-ID-19** — **Given** the source tree with the Enterprise directory
   deleted, **When** the core suite runs, **Then** it passes.

### US-ID-6 — Audit (P2)

1. **AS-ID-20** — **Given** any change to a role, binding, grant, "Who
   decides" row, definition's live version, automation state or token,
   **When** the Owner opens the audit log, **Then** there is one entry with
   the principal (and its channel), the action, the object, the project,
   the time and, for policy, the before → after diff.
2. **AS-ID-21** — **Given** the audit log, **When** anyone tries to edit or
   delete an entry through any surface, **Then** there is no such operation.

## Functional requirements

### Sign-in and sessions

- **FR-ID-001** People MUST sign in through an OIDC provider; the browser
  holds only a session cookie (no token readable by page scripts) and a
  CSRF token that every write must carry.
- **FR-ID-002** Any OIDC provider MUST work. An optional bundled identity
  provider (install profile) MUST provide local accounts, invite by email
  and the same sign-in flow (P7-OQ-3).
- **FR-ID-003** A first-run bootstrap MUST create the company Owner from a
  one-time install link; the link MUST be single-use.
- **FR-ID-004** Every operation except sign-in, the sign-in callback and the
  bootstrap MUST refuse unauthenticated callers.
- **FR-ID-005** A "who am I" read MUST return the principal, its projects
  with colour and description, and its role in each; the console renders
  identity, switcher and role-dependent controls from it.
- **FR-ID-006** The `dev` install profile MUST sign in a development person
  automatically; the CLI and every other surface still act through the API
  (P7-OQ-7).

### Company, projects and members

- **FR-ID-010** One company per install. The company Owner MAY create
  projects; a project has a name, goal, colour, description, bound
  repositories and tools.
- **FR-ID-011** Every work item, chat, decision, artifact, metric, Brain
  space grant, automation and binding MUST belong to exactly one project
  (FR-1501).
- **FR-ID-012** A person MAY hold one role per project. Roles: Owner, Tech
  lead, Product owner, Developer, Designer, QA, Viewer; Owner MAY also be
  company-wide (P7-OQ-4). The role set MUST be open in the contract so
  Enterprise custom roles add values without breaking clients.
- **FR-ID-013** Only an Owner MAY grant or remove the Owner role; the last
  company Owner MUST NOT be removable.
- **FR-ID-014** Invites MUST name the project and role; members, roles and
  "what they decide" MUST be listed in Settings → Project → Members.
- **FR-ID-015** A role change MUST take effect on the next request (no
  sign-out needed), including decision routing.
- **FR-ID-016** Runs started before P7 carry no project. They MUST appear in
  a read-only **"No project"** bucket visible to company Owners only; their
  pending decisions route to the Owner, and answering them is the only
  write allowed on that bucket. Every run started in P7 MUST carry a
  project; a start without one is refused (OQ-S6).

### "Who decides"

- **FR-ID-020** Each project MUST have a "Who decides" table mapping every
  decision kind (spec-decisions.md §Catalogue) to one role, seeded with the
  defaults of that catalogue.
- **FR-ID-021** The page MUST show, per kind: the role, the people holding
  it, and the surfaces it reaches them on (Inbox, chat, bound channels).
- **FR-ID-022** A row MUST NOT map to Viewer, and MUST NOT map to a role that
  lacks the permission answering that kind requires (routing never grants a
  permission).
- **FR-ID-023** A kind whose role has no holder in the project MUST be
  flagged on the page and to Owners.
- **FR-ID-024** Changes MUST take effect at once for open decisions and be
  recorded as policy diffs in the audit log.

### Permission matrix

- **FR-ID-030** Every API operation MUST declare exactly one required
  permission; the server MUST check it against the caller's role in the
  operation's project (or company-wide for company operations).
- **FR-ID-031** The role → permission defaults MUST be the table below. A
  generated test MUST walk every operation × every role, plus an agent
  principal and an anonymous caller, and assert the table (SC-003).
- **FR-ID-032** Agent sessions MUST NOT be authorised through this table;
  they act only through the agent gateway's role table (spec-agents.md),
  and every API operation that changes system-zone state or answers a
  decision MUST refuse an agent principal server-side, independent of the
  console (rule 15 is also enforced by the API).
- **FR-ID-033** Personal access tokens MUST carry an explicit project scope
  and an expiry; the decision-answer scope MUST be opt-in at creation
  (default off). A token never exceeds its owner's current role.
- **FR-ID-034** A caller acting in an **automation** context (an automation
  running as a member or as the Kroker principal — UI label "Kroker
  service") MUST NOT answer decisions,
  confirm cards or change roles, grants or bindings.

Legend: ● allowed · ○ allowed with the noted limit · — refused. "Own" = the
caller's own object.

| Permission | What it allows | Owner | Tech lead | Product owner | Developer | Designer | QA | Viewer |
|---|---|---|---|---|---|---|---|---|
| `project.read` | see the project, its work, chats (by visibility), decisions, artifacts, metrics, Brain, Lab | ● | ● | ● | ● | ● | ● | ● |
| `company.update` | company name and company-level settings | ● company Owner | — | — | — | — | — | — |
| `project.create` | create a project | ● company Owner | — | — | — | — | — | — |
| `project.update` | name, goal, colour, description | ● | ● | — | — | — | — | — |
| `member.manage` | invite, change role, remove | ● | ○ not Owner | — | — | — | — | — |
| `deciders.update` | edit "Who decides" | ● | ● | — | — | — | — | — |
| `audit.read` | read the audit log | ● | ○ own project | — | — | — | — | — |
| `work.start` | start a chain or a swarm; confirm "Queue work" | ● | ● | ● | ● | ● | ● | — |
| `work.steer` | steer a run or a swarm | ● | ● | — | ● | — | ● | — |
| `work.cancel` | cancel a run | ● | ● | ○ own | ○ own | ○ own | ○ own | — |
| `work.pull` | pull a task to local, push back, release | ● | ● | — | ● | — | — | — |
| `decision.answer` | answer a decision whose kind maps to a role the caller holds | ● | ● | ● | ● | ● | ● | — |
| `chat.post` | post in chats the caller can see; create chats | ● | ● | ● | ● | ● | ● | — |
| `chat.manage` | participants, visibility of a chat the caller is in | ● | ● | ● | ● | ● | ● | — |
| `pipeline.edit` | edit drafts, discard, save versions, new pipeline | ● | ● | — | ● | — | — | — |
| `pipeline.measure` | measure a draft | ● | ● | — | ● | — | — | — |
| `pipeline.publish` | publish, make live, make an older version live | ● | ● | — | — | — | — | — |
| `agent.edit` / `agent.measure` / `agent.publish` | same split as pipelines, for agents and agent overrides | ● / ● / ● | ● / ● / ● | — | ● / ● / — | — | — | — |
| `proposal.measure` | measure a proposal | ● | ● | ● | ● | — | ● | — |
| `proposal.apply` | apply a measured proposal as a version; dismiss a proposal | ● | ● | — | — | — | — | — |
| `harness.install` | install a harness | ● company Owner | — | — | — | — | — | — |
| `automation.edit` | create, edit, switch on/off | ● | ● | — | — | — | — | — |
| `automation.golive` | make an automation live | ● | ● | — | — | — | — | — |
| `automation.run` | Run now | ● | ● | — | ● | — | ● | — |
| `connection.manage` | connect, fix, remove a company connection; add model providers and keys | ● company Owner | — | — | — | — | — | — |
| `connection.bind` | bind connected resources to the project | ● | ● | — | — | — | — | — |
| `access.edit` | Agent access, Brain-space permissions, quotas, model routing for the project | ● | ● | — | — | — | — | — |
| `budget.edit` | budgets of the company and projects | ● | — | — | — | — | — | — |
| `agentsession.create` | connect an agent on behalf of **me** / of **the project** | ● / ● | ● / ● | ● / — | ● / — | ● / — | ● / — | — |
| `agentsession.revoke` | revoke a session | ● | ● | ○ own | ○ own | ○ own | ○ own | — |
| `brain.write` | edit documents in spaces open to people | ● | ● | ● | ● | ● | ● | — |
| `brain.revert` | revert an edit (unprotected spaces); in protected spaces only the Owner, others ask | ● | ○ unprotected | ○ unprotected | ○ unprotected | ○ unprotected | ○ unprotected | — |
| `brain.quarantine` | keep quarantined or release as quoted text | ● | ● | — | — | — | — | — |
| `lab.rules.edit` | edit Lab rules through a draft | ● | — | — | — | — | — | — |
| `license.manage` | enter or replace the licence key | ● company Owner | — | — | — | — | — | — |

- **FR-ID-035** Reads (`project.read`) MUST still respect chat visibility
  ("Only people here") and the project scope rule FR-X-006.

### Capabilities and editions

- **FR-ID-040** A capability read MUST return the edition, the enabled
  feature flags and the limits; the console MUST render Enterprise controls
  only when their flag is on (FR-X-014).
- **FR-ID-041** A Community install (no key) MUST be complete for one team
  end to end (v14 §16.2) and MUST include every "never paid" feature
  (FR-X-015).
- **FR-ID-042** A licence key MUST be a signed file checked offline at start
  and daily; on expiry, after a 30-day grace period, Enterprise settings become
  read-only and running work never stops.
- **FR-ID-043** In Community the configuration layers are instance →
  project → item; the console shows "Instance settings" where Enterprise
  shows "Company" and team pages (v14 §16.4).
- **FR-ID-044** The core MUST expose the extension points of v14 §16.5
  (identity provider, access control, decision router, policy store, budget
  ledger, secrets backend, audit sink, memory scope, metrics scope) with a
  Community implementation each; the core MUST never depend on the
  Enterprise directory, and the core suite MUST pass with it deleted.

### Settings → You

- **FR-ID-050** Theme (dark/light), pinned chats and other per-person state
  MUST persist per person across devices.
- **FR-ID-051** My agents MUST show per-client connect instructions, the
  person's tokens (name, project scope, last used, expiry) and Revoke.
- **FR-ID-052** "Connected agents" (spec-agents.md) is the project view of
  every session; My agents stays the person's own tokens (v14 §8.5).

### Settings → Instance → People, Where data lives

- **FR-ID-060** People MUST list every member with title and projects.
- **FR-ID-061** Where data lives MUST show two cards, control plane and data
  plane, each with what it holds and its live health; the data-plane card
  shows its last heartbeat. A table MUST list each kind of data with its
  plane, store and content class, as in concept.md §6.1 and §6.3. Health
  values MUST be real (no synthetic numbers).

### Audit

- **FR-ID-070** The audit log MUST be append-only and record for every
  write: principal (kind, id, and for agents role and on-behalf-of), the
  channel (browser, token, chat confirm, notification channel, automation,
  gateway), action, object, project, time and, for policy changes, the
  before → after diff.
- **FR-ID-071** Writes people make through the data-plane gateway (Brain
  edits, reverts, quarantine decisions, secret values) MUST also produce an
  audit entry in the control-plane log (without class-A content).
- **FR-ID-072** The audit log MUST be readable by Owners (all) and Tech leads
  (their projects), filtered by project, principal, action and time.

## Edge cases

- A person is removed from a project while they have an open session: the
  next request no longer shows that project; their personal tokens lose it;
  their agent sessions on behalf of them lose that project's rights on the
  next tool call (spec-agents.md FR-GW-006).
- The identity provider is down: signed-in sessions keep working until they
  expire; new sign-ins fail with a clear message.
- Two Owners edit "Who decides" at once: the second write is refused as
  stale and shows the current table.
- A company Owner is also a project member with a lower role: the
  company-wide Owner role applies for company operations; the project role
  applies inside the project, except that a company Owner may always manage
  members (to recover a project with no Owner).
