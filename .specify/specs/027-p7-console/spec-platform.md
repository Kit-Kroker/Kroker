# 027-p7-console — Platform: planes, zones, storage, execution, hybrid

Part of the P7 specification ([`spec.md`](spec.md)). Milestones M0 (contract
foundation), M2 (production storage), M3 (execution isolation and scale),
M10 (hybrid readiness). concept.md §6, §9, §10.5, §13, §14, §15, §17;
ADR-27, ADR-28, ADR-29, ADR-31, the ADR-9 amendment; P7-OQ-5, P7-OQ-12,
P7-OQ-H1.

These requirements have no screen of their own (Settings → Where data lives
shows their result, spec-identity.md FR-ID-061); they are acceptance-tested
by the QA track's operations and adversarial suites (QA-4, QA-5).

## User stories

### US-PLT-1 — Nothing is lost when something breaks (P1)

**Independent Test**: on the compose `prod` stack, kill services and a
sandbox host during runs; restore a backup into a fresh stack.

1. **AS-PLT-01** — **Given** a chain run mid-way, **When** any single
   service container is killed and restarted, **Then** the run ends
   `completed`, like an uninterrupted run of the same inputs on the same
   recorded fixtures, with no step missing or duplicated in its history.
2. **AS-PLT-02** — **Given** a code task running on sandbox host A, **When**
   host A is lost, **Then** the task resumes on host B from its last
   checkpoint (branch and session snapshot) and the run completes.
3. **AS-PLT-03** — **Given** two sandbox hosts, **When** five runs start
   together, **Then** all five complete, spread across both hosts.
4. **AS-PLT-04** — **Given** a run restarted under the same id, **When** it
   finishes, **Then** no stale work branch from the earlier attempt remains.
5. **AS-PLT-05** — **Given** the last backup, **When** it is restored into a
   fresh stack, **Then** a smoke run passes, and this is a CI job.
6. **AS-PLT-06** — **Given** the `prod` profile, **When** its storage is
   inspected, **Then** no store is a local file or local disk of a service.
7. **AS-PLT-10** — **Given** M3's sandboxes and the three absorbed P5
   defects fixed, **When** P5's tidy-up demonstration is re-run on a
   repository without a GitHub origin, with `safe.directory` set and the
   clone on another device, **Then** it completes, and its before/after
   delta is recorded in `verification.md` (M3 exit check).

### US-PLT-2 — Agents cannot get out (P1)

1. **AS-PLT-07** — **Given** an adversarial agent in a sandbox, **When** it
   tries to read outside its sandbox, reach a host not on the allowlist,
   poll a system-zone queue, or read the case-set or hidden-set storage,
   **Then** every attempt fails and is logged.
2. **AS-PLT-08** — **Given** the agent's database role, **When** it tries to
   insert or update a system-zone table, **Then** it is refused.
3. **AS-PLT-09** — **Given** the agent gateway's and sandboxes'
   credentials, **When** they try to schedule work on an evaluator queue,
   **Then** it is refused.

### US-PLT-3 — Hybrid is a deployment change (P3)

1. **AS-HYB-05** — **Given** the control plane in network C and the data
   plane in network D (outbound only), **When** the stack runs, **Then**
   data-plane workers poll for work and post events outward, the browser
   reads content from the data-plane gateway on its own origin inside D,
   and nothing in C opens a connection into D.
2. **AS-HYB-06** — **Given** hybrid, **When** a person opens Work, **Then**
   titles render decoded in the browser, sorting and searching by title are
   not offered, and everything else works.

AS-HYB-01…04 in spec.md complete the hybrid acceptance.

## Functional requirements

### Planes, channels, content classes (ADR-28)

- **FR-PLT-001** The control plane MUST hold only content classes B, C and
  D; class A (source, diffs, artifacts, prompts and completions, memory,
  session events, test output, Brain bodies, secret values) MUST live only
  in the data plane (concept §6.1, §6.3).
- **FR-PLT-002** The control plane MUST NOT open connections into the data
  plane: it makes the data plane act only by starting or signalling work
  that data-plane workers pick up by polling (channel A).
- **FR-PLT-003** Data-plane workers MUST reach the control plane only
  through the ingest interface, authenticated as the data plane with a
  credential minted at install (channel B). Ingest carries event hints (ids
  only), the lookups an activity needs, heartbeats, audit entries of
  people's data-plane writes, and the **published class-B text** that
  workflows write into control-plane objects: the assistant's and agents'
  chat messages and proposed cards (FR-CHT-012, concept §18.1) and the
  retro pass's proposals (FR-DEC-045). Ingest refuses class-A fields and
  text over its bound.
- **FR-PLT-004** The browser MUST read class-A content from the data-plane
  gateway with a short-lived token (10 minutes) the API mints for the
  principal and its project ids (channel C); the gateway holds no session
  state.
- **FR-PLT-005** CI MUST enforce: the control-plane code cannot import
  content modules; the control-plane store has no class-A field; the
  gateway contract contains every content route and the control-plane
  contract none.
- **FR-PLT-006** Every class-B field in a contract MUST be marked as class B
  (P7-OQ-H1); a lint rule MUST fail an unmarked class-B text field, whether
  people write it or a workflow publishes it (FR-CHT-011, FR-CHT-012).

### Trust zones as enforced properties (ADR-32)

- **FR-PLT-010** Agent-zone and system-zone data MUST be in separate tables
  (and separate storage buckets) with separate database roles from the
  first migration; the agent role has no insert or update right on
  system-zone tables.
- **FR-PLT-011** The board MUST keep agent-written rows (claims, evidence,
  advisory status) apart from system-written rows (task and criterion
  verdicts); the Lab registry likewise (proposal rows vs transitions).
- **FR-PLT-012** Sandboxes MUST reach only the agent zone: network policy
  and storage credentials keep them from evaluator queues, the registry,
  case-set and hidden-set storage.

### Storage and operations (M2)

- **FR-PLT-015** Production storage: a control store and a data store
  (relational, both with zone schemas), an object store for artifacts,
  session snapshots and large workflow payloads, and the workflow engine on
  durable storage with search over run attributes. No local-disk store in
  `prod`.
- **FR-PLT-016** Every row of the control store MUST carry the company id
  from the first migration.
- **FR-PLT-017** Install profiles: `dev` (single user, local-process
  sandbox, development person), `prod` (everything, mutual TLS between
  services, durable engine), `idp` (bundled identity provider). One install
  command and one upgrade command (pull → migrate as a one-shot job →
  rolling restart).
- **FR-PLT-018** Backup MUST cover every database, the object store and the
  secrets; restore MUST be scripted and drilled in CI (AS-PLT-05).
- **FR-PLT-019** Logs MUST be structured and carry company, project, run and
  principal; traces MUST follow a request from the API into the work it
  starts.

### Execution and sandboxes (M3, ADR-29, P7-OQ-5)

- **FR-PLT-020** Every code task MUST run in its own sandbox addressed by a
  deterministic id; no task needs a particular worker.
- **FR-PLT-021** A sandbox MUST push a checkpoint branch and a session
  snapshot at each checkpoint; after host loss it MUST be re-created on
  another host from them (AS-PLT-02). A repository without an `origin` has
  no checkpoint branch: under the `dev` profile that is a recorded warning,
  under any other profile the run fails (T210, ruled 2026-12-29).
- **FR-PLT-022** Sandbox tiers: `script` (language-level, for agent-written
  orchestration code and the builder's dry-run), `container` (the
  Community default, a user-space kernel runtime; rootless with a syscall
  filter as fallback), `container-nested` (tasks that need containers
  inside), `microvm` (the Lab evaluators, and a hardened profile wherever
  hardware virtualisation exists), `process` (development and tests only;
  the `prod` profile MUST refuse to start with the `process` tier
  configured).
- **FR-PLT-023** Every OS-level tier MUST have egress only through an
  allowlist (model API, git host, package mirror), exactly the secrets its
  task's grants resolve to, a read-only root, no capabilities, and limits
  on CPU, memory, processes and disk.
- **FR-PLT-024** Evaluation sandboxes MUST have no network, receive only
  case inputs, be fresh per run and never compute a score inside.
- **FR-PLT-025** A third-party remote sandbox service MUST NOT be a
  default (it would move class A out of the data plane).
- **FR-PLT-026** Restarting a run under the same id MUST leave no stale
  branch (deterministic checkpoint branches). A restart supersedes the earlier
  attempt: its `sdlc/<run>/*` branches, on `origin` too, and its checkpoint
  branches are removed after their tips are kept under `refs/sdlc-archive/` in
  the run's repository. A pull request still open from the earlier attempt is
  closed by this (T211, ruled 2026-12-29).
- **FR-PLT-027** Multi-host scaling and per-task sandboxes are Community
  features (FR-X-015).
- **FR-PLT-028** The P5 clone and git-environment defects absorbed by M3
  (`tidyup-fix-run-needs-github-origin`, `safe-directory-env-ignored-on-clone`,
  `build-probe-clone-hardlinks-cross-device`) MUST be fixed, and P5's tidy-up
  demonstration MUST be re-run with its before/after delta recorded.

### Queues and workers (ADR-9 amendment, P7-OQ-12)

- **FR-PLT-030** Work MUST be split across eight queues — orchestration,
  light I/O, model calls, read-only repository roles, sandbox work, memory,
  evaluator, hidden evaluator — with one authority that maps every
  activity to exactly one queue class; a CI test proves every call site is
  routed.
- **FR-PLT-031** Renaming today's queues MUST drain, not cut over: old
  queues stay served until their last run closes, and the doctor reports
  runs left per old queue.
- **FR-PLT-032** Fairness across projects: quotas and swarm bounds first;
  then per-project fairness and internal priority in the workflow engine.
  Neither the fairness key nor priority is part of any contract.
- **FR-PLT-033** Sandbox hosts MUST each cap concurrent sandbox work; adding
  a host adds capacity without configuration elsewhere.
- **FR-PLT-034** No credential held by the agent zone (the agent gateway,
  sandboxes) MAY schedule work on the evaluator or hidden-evaluator
  queues; their workers run as separate processes with their own
  credentials, even on one node.

### Secrets (concept §15)

- **FR-PLT-040** Secrets MUST be stored encrypted in the **data** store
  (Community; envelope encryption with the install's key), named per
  company or per project; Enterprise MAY plug in external secret stores.
- **FR-PLT-041** The control plane stores only references and metadata;
  setting a value happens in the data plane (FR-CON-011).

### Hybrid readiness (M10, P7-OQ-H1)

- **FR-HYB-001** Control plane and data plane MUST be deployable separately,
  with packaging for each, the data plane needing outbound connections
  only.
- **FR-HYB-002** In hybrid, each company MUST have its own workflow
  namespace, and the control store MUST enforce row-level isolation by
  company id as defence in depth.
- **FR-HYB-003** Workflow payloads MUST be encrypted with a customer-held
  key, and the browser MUST decode them through a codec endpoint on the
  data-plane gateway inside the customer network.
- **FR-HYB-004** Class-B fields MUST be stored in the control plane
  encrypted with the customer-held key in hybrid and decoded in the
  browser through the same codec endpoint (FR-X-017); server-side search
  and sort on class-B text, and the run-title search attribute, are
  self-hosted only.
- **FR-HYB-005** The data-plane gateway and the agent gateway MUST run on
  their own origins in hybrid; in self-hosted one edge proxy MAY serve all
  planes under one origin.
- **FR-HYB-006** The data plane's credential to the control plane MUST be a
  client certificate in hybrid.

## Edge cases

- The ingest interface is unreachable: workers keep running; hints queue
  and are delivered later; the console shows data with a delay, never a
  wrong state.
- The object store is full: new runs fail to start with that reason;
  running runs fail their next write with it; nothing is silently dropped.
- A run started on an old queue during the drain: it completes there.
- The `container` default runtime is absent on a host: that host uses the
  rootless fallback and Where data lives / the doctor says so.
- Clock skew between planes: leases and expiries are judged by the
  workflow engine's clock, not the client's.
