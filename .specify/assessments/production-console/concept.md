# Concept: Production console architecture — self-hosted first, hybrid-ready

- **Slug**: production-console
- **Created**: 2026-11-22 (rev 2 the same day: v14 folded in; queues and sandbox tiers added)
- **Recommended option**: B — control plane / data plane, API-first, trust zones

> **Section numbers are shared** across this assessment: `problem.md` holds §1–§3, `concept.md` §4–§18, `decision.md` §19–§23. A reference such as "§14.5" means `concept.md` §14.5.

| | |
|---|---|
| Scope | P7 (FR-1500, E-93…E-109, plus the v14 additions) delivered on a production-ready platform |
| Inputs | `docs/reference/kroker-ui-spec-v13.md` and `kroker-ui-spec-v14.md` (local, gitignored), `docs/roadmap/console.md`, PRD v1.3 FR-1500, ADR-22 swarm amendment and the parked swarm spec, ADR-26, ADR-9 / E-91, ARCHITECTURE §8–§10 |
| Notation | C4 (L1 context, L2 containers, L3 components) as Mermaid flowcharts; sequence diagrams for the flows that cross planes |

## Options

### Option A — Harden the current shape in place
- **Sketch**: keep one FastAPI process composing board, dashboard and chat;
  add auth middleware, move SQLite to Postgres, add tables for projects and
  chats beside it, scale by running more copies of the single worker.
- **Appetite**: medium
- **Trade-offs**: fastest to first screen; but no plane boundary (hybrid
  becomes a rewrite), no trust zones (agents and evaluators share
  credentials), the fleet poller and local-disk state cap scale at one host.
- **Rabbit holes**: every v14 feature (agent sessions, Brain, Lab) needs the
  boundaries this option does not draw.

### Option B — Two planes, API-first, trust zones (recommended)
- **Sketch**: a Django + django-modern-rest control plane and a data plane of
  Temporal workers, gateways and stores, joined by three fixed channels;
  OpenAPI contracts as the source of truth; a second axis of trust zones
  that keeps every score and verdict out of agents' reach; sandboxes per
  task in tiers; eight task queues. Detailed in §4–§18 below.
- **Appetite**: large (milestones M0–M10, `decision.md` §19)
- **Trade-offs**: platform milestones M0–M3 before new screens; a second
  stateful system (control DB); an alpha HTTP library (pinned).
- **Rabbit holes**: sandbox runtimes (gVisor performance, KVM availability),
  Temporal visibility limits, hidden-set generators per benchmark.

### Option C — Hosted multi-tenant SaaS first
- **Sketch**: build Kroker as our cloud service from the start, tenants
  onboard themselves.
- **Appetite**: very large
- **Trade-offs**: matches the PostHog revenue model, but Kroker runs
  customers' code with customers' keys; isolation, secret custody and
  billing become the first milestones instead of the console.
- **Rabbit holes**: the risk class of executing untrusted code for many
  tenants. Rejected by the owner (2026-11-22): self-hosted first, hybrid
  (control plane ours, data plane theirs) later.

## Recommendation

Option B. It is the only option in which hybrid is a deployment change
instead of a rewrite, and in which the v14 rule "no agent scores, approves or
verifies" is enforced by credentials rather than by convention. The rest of
this file is the design of option B.

---

## 4. Decisions at a glance

| # | Decision | Rejected | Section |
|---|---|---|---|
| D1 | Two planes, three channels: control → data only through Temporal task queues; data → control only through an outbound ingest API; browser → data plane for content | One flat service (hybrid becomes a rewrite); control plane calling into the customer network (needs inbound access) | §6 |
| D2 | Control-plane API on **Django + django-modern-rest** (pinned), ASGI | FastAPI (owner), Django Ninja (stable but less strict), DRF | §12 |
| D3 | **API-first**: OpenAPI 3.1 YAML per plane is the source; DTOs generated deterministically; server-emitted spec must equal the contract in CI | Code-first; LLM-scaffolded sync | §11 |
| D4 | **One code path**: the SPA, the chat assistant, MCP and the CLI all act through the public API as the acting person | Python verb bridge per surface (today's `operator/tools.py` + Rust MCP bridge) | §12 |
| D5 | Identity is **OIDC** (customer IdP, or a bundled one); browser on a same-origin session cookie; machines on personal access tokens; planes trust each other by signed tokens | Building our own password auth; JWT in browser storage | §10 |
| D6 | Run read model = **Temporal visibility with custom search attributes**; the in-process fleet poller is retired | A run-index table projected from events (copies run state, violates ADR-26) | §13 |
| D7 | Real-time = events as **hints**: workers post to ingest, Postgres `NOTIFY` fans out to SSE on every API replica, clients refetch | WebSocket hub with authoritative state; Redis in P7 | §13 |
| D8 | **Sandbox per code task**, addressed by id, recreated from a pushed checkpoint branch and a session snapshot in object storage — no worker affinity | Worker-specific task queues (AP-2.6); shared session volume across hosts | §14 |
| D9 | Storage: Postgres (control DB, data DB, Temporal, Hindsight), **S3-compatible object store** (RustFS 1.0.7 self-hosted; SeaweedFS 4.57 fallback) for artifacts and Temporal payload offload; SQLite and local disk leave production | Keeping SQLite and `LocalFileStore` behind a volume | §9 |
| D10 | Secrets stay in the data plane behind a `SecretsBackend`; Community encrypts them in the **data** DB, Enterprise adds Vault/KMS; the control plane stores only references | Keys in the control-plane DB; one global env for all projects | §15 |
| D11 | Frontend stays **Vue 3 + Pinia + `@kroker/ui`**; generated client (`openapi-typescript` + `openapi-fetch`), MSW mocks from the contract | Rewriting in React to match the prototype | §16 |
| D12 | Packaging: compose bundle with profiles in P7, Helm chart at the hybrid milestone; migrations and a restore drill in CI | Hand-written install docs | §17 |
| D13 | **Two trust zones** inside the data plane: an agent zone and a system zone, separated by database roles, buckets, task queues and credentials | Trusting agents to respect rules; filtering content for scores | §6.4 |
| D14 | **Agent sessions are principals**; every agent — internal role or a person's external client — reaches Kroker only through the **agent gateway** (MCP), which locks one role per session, grants that role's tools, counts quotas, logs reads and filters injections | Internal agents calling stores directly; external agents on the operator MCP | §8.3, §10.4 |
| D15 | **Company Brain** is a data-plane service: documents and versions in Postgres, bodies content-addressed in the object store, per-role space permissions, single-edit and per-session revert, quarantine, quotas. Hindsight stays as recall built from it | Hindsight as the shared workspace; git as the store; a wiki product | §8.3, §9 |
| D16 | **Swarm is a second workflow family**, not a graph node: `SwarmWorkflow` owns goal, criteria, bounds and verdicts; agents claim tasks on the board under leases; it ends at the chain's merge gate | A coordinator LLM choosing the next agent; swarm as a node type | §14.2, §18.4 |
| D17 | **Lab registry** in the system zone; an **evaluator** and a separate **hidden evaluator** run on their own task queues with their own credentials; only the hidden score publishes | One evaluator that also sees the hidden set; agents writing metrics | §14.3, §18.5 |
| D18 | **Editions**: MIT core plus source-available `ee/` in one repository; extension points registered by entry points; offline-signed licence key; `GET /api/v1/capabilities` drives the UI | A private EE package; edition checks scattered in code | §17.1 |

---

## 5. C4 level 1 — system context

```mermaid
flowchart TB
    classDef person fill:#08427b,color:#fff,stroke:#052e56
    classDef system fill:#1168bd,color:#fff,stroke:#0b4884
    classDef ext fill:#999,color:#fff,stroke:#6b6b6b

    TEAM["Team member<br/>Owner · Tech lead · Product owner · Developer · QA · Viewer"]:::person
    ADMIN["Platform admin<br/>installs, upgrades, connects integrations"]:::person
    DEVAGENT["Developer's own coding agent<br/>Claude Code, Codex, Cursor… via MCP<br/>an agent session with a locked role"]:::person

    KROKER["Kroker<br/>agentic SDLC factory with a team console"]:::system

    IDP["Identity provider<br/>OIDC: Entra, Okta, Google, bundled"]:::ext
    GIT["Git host<br/>GitHub, GitLab"]:::ext
    LLM["Model providers<br/>Anthropic, OpenAI, Google…"]:::ext
    TRACK["Trackers and chat<br/>Linear, GitHub Issues, Slack, Sentry"]:::ext
    CLI_AGENTS["Coding-agent CLIs<br/>claude, opencode, cursor"]:::ext

    TEAM -->|"works in the console, answers decisions"| KROKER
    ADMIN -->|"installs and configures"| KROKER
    DEVAGENT -->|"MCP: claim tasks, post evidence, edit Brain, propose experiments"| KROKER
    KROKER -->|"sign-in"| IDP
    KROKER -->|"clone, push branches, open PRs"| GIT
    KROKER -->|"prompts, with company keys"| LLM
    TRACK -->|"webhooks: issues, alerts"| KROKER
    KROKER -->|"decision cards, digests"| TRACK
    KROKER -->|"runs inside sandboxes"| CLI_AGENTS
```

## 6. Planes and channels

### 6.1 What lives in which plane

| Control plane — "who, what, where" | Data plane — "the customer's content and execution" |
|---|---|
| Companies, projects, members, roles, "Who decides" | Repositories, worktrees, sandboxes |
| Chat threads, messages, cards, pins (content class B, §6.3) | Artifacts: specs, plans, diffs, reports, recall snapshots |
| Automations: trigger, action, run-as, budget owner, state | Hindsight memory banks |
| Connections metadata and per-project bindings; secret *references* | Secret values: model keys, git tokens, integration tokens |
| Agent-access grants, layered config overrides, definition versions and the live pointer | Agent board (task graph, events) |
| Audit log, per-user state (theme, pins), personal access tokens | Harness session event streams |
| The console SPA and the public API | Temporal workers (core and harness pools) |
| Agent connections: session identity, role, on-behalf-of, granted tools, revocation (class D) | Agent gateway: live sessions, quota counters, read log |
| Quota and space-permission *settings* (class C) | Company Brain: spaces, documents, versions, quarantine |
| Licence state and capabilities | Lab: registry, case sets, hidden set, evaluators (system zone) |
| Temporal server and its databases (*self-hosted: customer side; hybrid: ours or Temporal Cloud*) | Data-plane gateway: content reads for the browser |

### 6.2 The three channels

```mermaid
flowchart LR
    classDef cp fill:#1168bd,color:#fff
    classDef dp fill:#2e7d32,color:#fff
    classDef br fill:#08427b,color:#fff

    B["Browser / MCP / CLI"]:::br
    subgraph CP["Control plane"]
        API["Control-plane API"]:::cp
        T["Temporal server"]:::cp
        ING["Ingest API"]:::cp
    end
    subgraph DP["Data plane (customer network)"]
        W["Workers: core + harness"]:::dp
        GW["Data-plane gateway"]:::dp
    end

    B -->|"1. public API: metadata, commands"| API
    API -->|"start, signal, query, visibility"| T
    W -->|"A. long-poll task queues (outbound)"| T
    W -->|"B. events and lookups (outbound HTTPS)"| ING
    B -->|"C. content reads: artifacts, memory, board, live session"| GW
```

- **A — control → data, only through Temporal.** The control plane never
  opens a connection into the data plane. To make the data plane do anything
  (start a run, answer a gate, steer a session, run a measurement, run one
  assistant turn) it starts a workflow or sends a signal; data-plane workers
  pick the work up by long-polling. This is Temporal's own hybrid model.
- **B — data → control, only through the ingest API.** Workers post run event
  hints (§13.3) and fetch control-plane data an activity needs (a project's
  agent-access grants, a secret *reference*, an automation's run-as identity),
  authenticated as the data plane (§10.5).
- **C — browser → data plane for content.** Anything of content class A (§6.3)
  is read by the browser from the data-plane gateway with a short-lived token
  the control plane issues. In self-hosted the edge proxy serves both planes
  under one origin; in hybrid the gateway has its own hostname inside the
  customer network, reachable by employees' browsers only.

**Enforcement.** An import-linter contract forbids the control-plane packages
from importing artifact, memory, board and harness modules; a test asserts
the control-plane DB schema has no column of class A; the gateway contract
contains every content route and the control-plane contract none.

### 6.3 Content classes

| Class | Examples | Where it may live |
|---|---|---|
| A — customer content | source, diffs, artifacts, prompts and completions, memory, session events, test output | Data plane only |
| B — work metadata written by people | work-item titles, chat messages, decision titles and leads | Control plane. **Hybrid (P7-OQ-H1, answered 2026-11-24):** encrypted with a customer-held key and decoded in the browser through a codec endpoint on the data-plane gateway; fields marked `x-kroker-content-class: B` in the contract; `KrokerTitle` and title search self-hosted only |
| C — configuration | graphs, agent configs, gate policy, routing, bindings | Control plane; reaches runs by hash at start |
| D — identity and audit | users, memberships, tokens, audit log | Control plane |

Decision-card text is authored by the workflow (ARCHITECTURE §8) and may quote
content. Cards therefore carry a class-B *lead* and facts the workflow chose to
publish, and link to class-A detail through the gateway.
Model-written chat messages and retro-pass proposals follow the same rule: class
B, text the workflow chose to publish, at most 4,000 characters per field, with
customer content linked rather than embedded (owner ruling D1 at P7 gate 2,
2026-11-25; spec 027-p7-console FR-CHT-012, FR-DEC-045).

### 6.4 Trust zones — the second axis

Planes answer *where data lives*; zones answer *who may write it*. Both
zones sit in the data plane.

| Zone | Writers | Holds | Enforced by |
|---|---|---|---|
| **Agent zone** | agent sessions through the agent gateway; people | Brain documents; claims, leases and evidence on the board; advisory task status; sandboxes and their branches; experiment code and hypotheses; drafts | the gateway's per-role tool set and quotas; DB role `kroker_agent` |
| **System zone** | workflows and system activities; the evaluators; people where the decision is theirs (through the API, as a signal) | verified status and verdicts on tasks and criteria; gate verdicts and run outcomes (Temporal); the Lab registry, its transitions and metrics; case sets, the hidden set and its generators; lab rules | DB role `kroker_system`; separate buckets; separate task queues and credentials; no gateway tool writes here |

Rules that make the split physical rather than conventional:
- **Separate tables, separate DB roles.** The board keeps agent-written
  rows (`task_claim`, `task_evidence`, advisory status) and system-written
  rows (`task_verdict`, `criterion_verdict`) in different tables;
  `kroker_agent` has no `INSERT`/`UPDATE` grant on the system ones. The
  same holds for the Lab registry (agents `lab.propose` / `lab.submit`
  write a proposal row; every lifecycle transition is a system row).
- **No tool, no write.** The gateway exposes no tool that maps to a system
  write. Brain does not try to detect "scores" in text; it simply is not
  where scores live, and nothing reads a score from it.
- **Sandboxes reach only the agent zone.** Network policy and bucket
  credentials keep sandboxes away from the evaluator queues, the registry,
  the case-set bucket and the hidden-set bucket. The adversarial test in M3
  tries each of these.
- **Evaluators are system principals.** The evaluator reads experiment code
  (agent zone) and writes metrics (system zone). The hidden evaluator also
  reads the hidden set; its credentials are held by nothing else, and it
  writes only aggregates.
- **Reads are recorded.** The gateway logs which Brain document *versions*
  each session read. This is what lets Kroker say "T4 failed because the
  agent followed `how-to/run-perf-tests.md` v7, which builder-2 edited"
  (v14 §5.5), and what makes a revert actionable: tasks whose evidence
  depended on a reverted version are reopened.

---

## 7. C4 level 2 — containers

### 7.1 Self-hosted (P7): everything in the customer's infrastructure

```mermaid
flowchart TB
    classDef person fill:#08427b,color:#fff
    classDef cp fill:#1168bd,color:#fff
    classDef dp fill:#2e7d32,color:#fff
    classDef db fill:#555,color:#fff
    classDef ext fill:#999,color:#fff
    classDef sz fill:#b71c1c,color:#fff

    U["Team member"]:::person
    MC["Person's MCP client<br/>operator verbs"]:::person
    XA["External agent session<br/>Claude Code, Codex, Cursor"]:::person

    subgraph INSTALL["One self-hosted installation (compose / later Helm)"]
        EDGE["Edge proxy<br/>Caddy · TLS · routes /, /api, /data"]:::cp
        SPA["Console SPA<br/>Vue 3 · static files"]:::cp
        API["Control-plane API<br/>Django + django-modern-rest · ASGI · N replicas"]:::cp
        MCPS["MCP server<br/>Rust · streamable HTTP · calls the public API"]:::cp
        CPDB[("control DB<br/>Postgres")]:::db
        TEMP["Temporal server<br/>frontend · history · matching · UI"]:::cp
        TDB[("temporal + visibility DBs<br/>Postgres")]:::db

        GW["Data-plane gateway<br/>content reads for the browser"]:::dp
        AGW["Agent gateway<br/>MCP · role lock · quotas · read log · injection filter"]:::dp
        BRAIN["Company Brain service<br/>spaces · versions · revert · quarantine"]:::dp
        CORE["Core workers<br/>chain + swarm workflows · light activities · N replicas"]:::dp
        HARN["Harness workers<br/>sandbox launchers · capped · N replicas"]:::dp
        SBX["Sandboxes<br/>one container per code task or agent claim"]:::dp
        EVAL["Evaluator pool<br/>system zone · gates + dev/validation runs"]:::sz
        HEVAL["Hidden evaluator<br/>system zone · own credentials"]:::sz
        DDB[("data DB<br/>agent-zone and system-zone schemas")]:::db
        OBJ[("Object store<br/>artifacts · payloads · snapshots · Brain bodies")]:::db
        HID[("Hidden-set bucket<br/>hidden evaluator only")]:::db
        HS["Hindsight<br/>recall · its own Postgres"]:::dp
        SEC["SecretsBackend<br/>encrypted in data DB / Vault (ee)"]:::dp
    end

    IDP["OIDC IdP"]:::ext
    GIT["Git host"]:::ext
    LLM["Model APIs"]:::ext

    U --> EDGE
    MC --> MCPS
    EDGE --> SPA
    EDGE -->|"/api"| API
    EDGE -->|"/data"| GW
    MCPS --> API
    API --> CPDB
    API --> TEMP
    API --> IDP
    TEMP --> TDB
    CORE -->|"poll"| TEMP
    HARN -->|"poll"| TEMP
    CORE -->|"ingest"| API
    HARN --> SBX
    SBX --> GIT
    SBX --> LLM
    CORE --> LLM
    CORE --> HS
    CORE --> OBJ
    CORE --> DDB
    HARN --> OBJ
    HARN --> SEC
    GW --> OBJ
    GW --> DDB
    GW --> HS
    XA --> AGW
    SBX -->|"internal agents use the same gateway"| AGW
    AGW --> BRAIN
    AGW --> DDB
    AGW -->|"signals: claim, evidence"| TEMP
    BRAIN --> DDB
    BRAIN --> OBJ
    HS -->|"ingests"| BRAIN
    EVAL -->|"poll evaluator queue"| TEMP
    HEVAL -->|"poll hidden queue"| TEMP
    EVAL --> DDB
    HEVAL --> HID
    HEVAL --> DDB
```

The new class `sz` marks system-zone containers. In P7 the ingest API is a set of routes on the control-plane API with their
own audience; it splits into its own container only if load asks for it.

### 7.2 Hybrid (target, M10): control plane hosted, data plane at the customer

```mermaid
flowchart LR
    classDef cp fill:#1168bd,color:#fff
    classDef dp fill:#2e7d32,color:#fff
    classDef db fill:#555,color:#fff

    subgraph OURS["Kroker cloud (multi-tenant control plane)"]
        API["Control-plane API + SPA + MCP"]:::cp
        CPDB[("control DB<br/>company_id + row-level security")]:::db
        TEMP["Temporal (self-run or Temporal Cloud)<br/>namespace per company · mTLS"]:::cp
    end
    subgraph CUST["Customer network (data plane, Helm chart)"]
        W["Core + harness workers"]:::dp
        CODEC["Codec server<br/>customer-held payload key"]:::dp
        GW["Data-plane gateway"]:::dp
        STORE[("data DB · object store · Hindsight · secrets")]:::db
    end
    W -->|"outbound gRPC, mTLS"| TEMP
    W -->|"outbound HTTPS ingest"| API
    W --> STORE
    GW --> STORE
    API --> CPDB
    API --> TEMP
```

Temporal payloads are encrypted by a payload codec on the worker with a
customer-held key, so workflow inputs and results are opaque in our Temporal;
the Temporal UI and our API decode only through the customer's codec server
when a person inside the customer network asks. Inputs the control plane
itself creates (a start request typed by a person) are class B and follow
P7-OQ-H1: encrypted with the same customer-held key.

---

## 8. C4 level 3 — components

### 8.1 Control-plane API

```mermaid
flowchart TB
    classDef comp fill:#85bbf0,color:#000
    classDef infra fill:#ddd,color:#000

    subgraph APIC["Control-plane API (Django project kroker_server)"]
        HTTP["dmr controllers<br/>thin: parse, authorize, call service, map DTO"]:::comp
        AUTHN["identity<br/>OIDC login, sessions, PATs, plane tokens"]:::comp
        AUTHZ["policy<br/>role → permission matrix, project scope"]:::comp
        PROJ["projects<br/>company, projects, members, roles, who-decides"]:::comp
        WORK["work<br/>start, list, detail via run gateway"]:::comp
        DEC["decisions<br/>inbox by role, answer → signal"]:::comp
        CHAT["chat<br/>threads, messages, cards, confirm"]:::comp
        FAC["factory<br/>drafts, measure, publish, live pointer, agent overrides"]:::comp
        AUTO["automations<br/>triggers, shadow → live"]:::comp
        CONN["connections<br/>integrations, bindings, access grants, secret refs"]:::comp
        MET["metrics<br/>per project/source, decision wait time"]:::comp
        EVT["events<br/>ingest, NOTIFY fan-out, SSE"]:::comp
        AUD["audit<br/>append-only change log, policy diffs"]:::comp
        RUNGW["run gateway<br/>the only Temporal client: start, signal, query, visibility"]:::comp
        ORM[("Django ORM → control DB")]:::infra
        TC[("Temporal client")]:::infra
    end

    HTTP --> AUTHN
    HTTP --> AUTHZ
    HTTP --> PROJ & WORK & DEC & CHAT & FAC & AUTO & CONN & MET & EVT
    WORK --> RUNGW
    DEC --> RUNGW
    CHAT --> RUNGW
    FAC --> RUNGW
    AUTO --> RUNGW
    MET --> RUNGW
    PROJ & CHAT & FAC & AUTO & CONN & AUD --> ORM
    RUNGW --> TC
    DEC --> AUD
    FAC --> AUD
    CONN --> AUD
```

Rules:
- Controllers hold no logic: they parse with the generated DTO, call
  `policy.require(principal, permission, resource)`, call one service
  function, map the result to a generated DTO.
- Each Django app exposes `services.py` (the use cases) and keeps its models
  private; apps call each other only through services.
- `run_gateway` is the only module that imports `temporalio`; it speaks in
  `sdlc` start inputs and signal payloads, which it imports from `sdlc` (pure
  pydantic models, no workflow code).
- Every write appends an audit entry in the same transaction.

### 8.2 Data-plane side

```mermaid
flowchart TB
    classDef comp fill:#a5d6a7,color:#000

    subgraph GWC["Data-plane gateway (kroker_gateway)"]
        GAUTH["token check<br/>verifies control-plane JWT via JWKS"]:::comp
        GART["artifacts<br/>list by project and kind, read body"]:::comp
        GMEM["memory<br/>read by bank and kind, recall snapshots"]:::comp
        GBRD["board<br/>tasks, events (today's board API)"]:::comp
        GSES["live session<br/>SSE tail of session events"]:::comp
    end
    subgraph WK["Workers (sdlc, unchanged engine)"]
        WF["GraphWorkflow, Crew, Maintenance, Triage…"]:::comp
        ACT["activities: LLM roles, memory, git, notify"]:::comp
        HL["harness launcher<br/>creates/attaches sandbox by id"]:::comp
        EV["event publisher<br/>posts hints to ingest"]:::comp
        CP["control-plane client<br/>grants, run-as, secret refs"]:::comp
        SP["SecretsBackend"]:::comp
    end
    WF --> ACT
    WF --> HL
    ACT --> EV
    ACT --> CP
    HL --> SP
```

The gateway reuses the existing `sdlc` stores (`artifacts/`, `memory/`,
`board/`); it has no Django models of its own. Django is used there only as
the HTTP layer, so one framework and one contract toolchain serve both planes.

### 8.3 Agent gateway, Company Brain, Lab

```mermaid
flowchart TB
    classDef comp fill:#a5d6a7,color:#000
    classDef sz fill:#ef9a9a,color:#000

    subgraph AG["Agent gateway (kroker_agent_gateway, MCP streamable HTTP)"]
        SESS["sessions<br/>token → principal, locked role, on-behalf-of"]:::comp
        TOOLS["tool registry<br/>role → tools, progressive disclosure"]:::comp
        QUO["quotas<br/>per session, experiment, swarm, day · 'wait' not error"]:::comp
        INJ["injection filter<br/>quarantines documents, never releases"]:::comp
        RLOG["read log<br/>session × document version"]:::comp
        RISK["risky-action escalation<br/>opens a decision, default deny"]:::comp
    end
    subgraph BR["Company Brain service"]
        SP["spaces + permissions"]:::comp
        DOC["documents, versions, diff, 3-way merge"]:::comp
        REV["revert one edit / all by a session"]:::comp
        QUA["quarantine"]:::comp
    end
    subgraph LAB["Lab (system zone)"]
        REG["registry + lifecycle transitions"]:::sz
        GATES["anti-gaming gates<br/>AST + semgrep rules per task"]:::sz
        EV["evaluator: dev + validation"]:::sz
        HE["hidden evaluator + variant generators"]:::sz
        AUD["audit heuristics + auditor agent's flag proposals"]:::sz
        ARC["archive: islands, lineage, parent selection"]:::sz
    end
    SESS --> TOOLS --> QUO
    TOOLS --> SP & DOC & REV
    TOOLS -->|"lab.propose, lab.submit, lab.compare, lab.flag (proposals only)"| REG
    DOC --> INJ --> QUA
    TOOLS --> RLOG
    TOOLS --> RISK
    REG --> GATES --> EV --> ARC
    EV --> AUD
    REG --> HE
```

- **The gateway is the only way in for agents, including Kroker's own.**
  Internal swarm agents and harness sessions receive a gateway token for
  their session, so one set of rules — role lock, tools, quotas, read log,
  escalation — covers both. External clients connect with a token the person
  created in "Connect your agent" (control plane); the gateway resolves it
  through the ingest API and caches the grant.
- **Operator MCP stays separate.** "My agents (MCP)" (v14 §13.3) acts *as a
  person* through the public API (D4). The agent gateway acts *as an agent
  session* in the data plane. Two endpoints, two audiences, no shared token.
- **Tools are defined once** as JSON Schemas under `api/agent-gateway/`
  (§11.1); the MCP tool list, the Python handlers' DTOs and the per-role
  grant table are generated from them. The role → tool table in v14 §8.5
  is the seed.
- **Brain merges concurrent edits** with a 3-way merge on the markdown;
  a real conflict yields two versions, both revertible (v14 §6.2).
  Bodies are content-addressed, so 100k versions of near-identical text cost
  their differences, not their size. Versions referenced by a run's read log
  are never compacted.
- **The Lab is the factory's draft → measure → publish at scale.** An
  experiment is a draft of a pipeline or agent definition (C3); a scored
  experiment that beats the live version creates a draft that goes through
  the v13 change strip and prompt-gate. Benchmarks (`benchmarks/`) are the
  evaluators' engine; the Lab adds case-set splits, gates, lineage and
  approval around them.

---

## 9. Data ownership

| Object | Store | Plane | Source of truth | Notes |
|---|---|---|---|---|
| Company, project, member, role | control DB | control | control DB | `company_id` on every row from migration 0001 |
| "Who decides" (decision kind → role) | control DB | control | control DB | Read at inbox time, so a role change applies at once |
| Run, its state, pending decisions, `GateDecision` with principal | Temporal | data (workers) / Temporal | Temporal | Never copied (ADR-26) |
| Work-item list fields | Temporal search attributes | Temporal | Temporal | §13 |
| Chat thread, messages, cards | control DB | control | control DB | A decision card stores only `(run_id, pending_key)` and renders the workflow's state |
| Graph and agent definitions (versions) | control DB, content-addressed rows | control | control DB | Today: `graphs/*.yaml`, `agents/<role>/`. Repo files become the seed set ("From Kroker" templates). A run receives the resolved definition **by value with its sha** in the start input, so workers never read the control DB to execute (ADR-5) |
| Live pointer per pipeline/agent | control DB | control | control DB | "Make live" moves the pointer; new runs pin it |
| Automations | control DB (+ Temporal schedules they own) | control | control DB | Schedule ids derived from automation id |
| Connections, bindings, access grants | control DB | control | control DB | Values in the secret provider |
| Secret values | secret provider | data | provider | §15 |
| Artifacts (claim-check), diffs, recall snapshots | object store | data | object store | `ArtifactStore` S3 backend behind today's protocol |
| Temporal large payloads | object store | data | object store | Temporal external storage / payload offload |
| Board task graph and events | data DB (Postgres) | data | data DB | `BoardStore` Postgres backend (ARCHITECTURE §13 names it) |
| Harness session events | data DB, append-only | data | data DB | Tail for SSE; compacted into a snapshot in the object store at checkpoints |
| Memory | Hindsight | data | Hindsight | Bank per repository; a project recalls the union of its repositories' banks (OQ-11, answered 2026-11-24) |
| Audit log | control DB, append-only | control | control DB | Policy diffs for FR-1514 |
| Metrics | derived: Temporal visibility + run outcomes in the object store + decision timestamps | both | derived | No metrics DB in P7 |
| Agent connection (token hash, role, on-behalf-of, grants, revoked) | control DB | control | control DB | Class D, like a person's token |
| Live agent session, quota counters, read log | data DB, agent-zone schema (counters and log written by the gateway) | data | data DB | Read log rows: session, document, version, time |
| Swarm: goal, criteria, bounds, roster, verdicts | Temporal (`SwarmWorkflow` state) + data DB system-zone tables | data | Temporal for state, tables for history | Verdict rows written by system activities only |
| Swarm board: tasks, claims, leases, evidence | data DB, agent-zone tables | data | data DB | Today's board (ADR-21) generalised; leases expire by time |
| Brain spaces, documents, versions, quarantine | data DB + object store (bodies) | data | data DB | Space *permission settings* mirror control-plane config |
| Lab registry, transitions, metrics, archive | data DB, system-zone schema | data | data DB | Append-only transitions; a ClickHouse copy only when analytics needs it |
| Case sets: dev, validation | object store, system-zone bucket | data | object store | Read by evaluators; served to agents through `lab.*` tools as allowed |
| Hidden set and its generators | object store, hidden bucket | data | hidden bucket | Readable by the hidden evaluator only; aggregates out |
| Licence and capabilities | control DB (licence file), computed | control | licence file | Offline-signed; `GET /api/v1/capabilities` |

---

## 10. Identity, authentication and authorization

### 10.1 People

- **OIDC authorization-code flow with PKCE**, performed by the API (backend for
  frontend). The browser gets an `HttpOnly`, `Secure`, `SameSite=Lax` session
  cookie and a CSRF token; no token is ever stored in browser JavaScript.
- Any OIDC provider works. For installs without one the compose bundle can
  start a bundled IdP: Keycloak, in an optional `idp` profile (P7-OQ-3,
  answered 2026-11-24). A first-run bootstrap creates the
  Owner from an install-time one-time link.
- `GET /api/v1/me` returns the principal, their projects and their role in
  each; the SPA renders from it.

### 10.2 Machines acting for people

- **Personal access tokens** (hashed, scoped, expiring, revocable) for the CLI
  and for MCP clients in P7. OAuth 2.1 for remote MCP joins in P8 with SSO
  (E-60).
- The chat assistant acts **as the person who confirmed the card**: the card
  confirm endpoint executes the action with that principal (FR-1504). The
  assistant itself holds no standing write permission.

### 10.3 Authorization model

- Permissions are fine-grained strings (`work.start`, `decision.answer`,
  `pipeline.publish`, `connection.bind`…). Roles map to permission sets in
  code (one table, reviewed like code). Roles are per project; Owner is also
  company-wide.
  The seven Community roles are Owner, Tech lead, Product owner, Developer,
  Designer, QA and Viewer (P7-OQ-4, answered 2026-11-24); custom roles are
  Enterprise. A small core module on Django's async auth API implements
  them (ADR-30), with no third-party roles library.
- Every contract operation declares `x-kroker-permission`; CI fails an
  operation without one. A generated test walks every operation × role and
  asserts allow or deny against the matrix.
- Decision answering is authorized by the "Who decides" table: the principal
  must hold the mapped role in the run's project. The workflow still decides
  "first answer wins" (ADR-26); the API only refuses people who may not answer.
- Data scope: every query goes through a project-scoped manager that requires
  the principal's project set; "All projects" is the union of memberships
  (spec §14 rule 12). Hybrid adds Postgres row-level security on `company_id`
  as defence in depth.

### 10.4 Agent principals

- **Three principal kinds:** person, Kroker (system), agent session. Every
  claim, evidence, Brain edit, experiment and decision row stores the
  principal; an agent session also stores its role and on-behalf-of
  (a project or a named person), whose budget and permissions bound it.
- **One role per session, locked by the gateway.** Another role needs another
  connection (v14 rule 17). Roles: researcher, builder, reviewer, auditor,
  coordinator. These are **permission roles** (what the gateway lets a
  session do); a swarm roster entry pairs one with an agent definition from
  the registry, e.g. (builder, `dev`), (reviewer, `qa`) (P7-OQ-10, answered
  2026-11-24).
- **An agent can never exceed its on-behalf-of.** A session acting for a
  person gets the intersection of the role's tools and that person's project
  permissions. A session acting for a project gets the role's tools and the
  project's agent-access grants.
- **No self-review, extended.** Pairing checks use the session *and* the
  model family: a reviewer or auditor session may not judge work by its own
  session or by a session of the same model family (ADR-6, v14 rule 18). The
  gateway refuses such `lab.compare` / review claims.
- **Decisions are never answered by agents.** The decision endpoints accept
  only person principals; an agent's "approve" is a proposal at most.

### 10.5 Planes and services

- **Data plane → control plane:** a data-plane credential per installation
  (P7: a token minted at install; hybrid: mTLS client certificate) with its
  own audience; it can only post events and read what activities need.
- **Browser → gateway:** a short-lived JWT (minutes) minted by the API for a
  principal, listing their project ids; the gateway verifies it against the
  API's JWKS. No session state in the gateway.
- **Temporal:** mTLS between every client and the server in production
  profiles; one namespace per company in hybrid.

---

## 11. API-first contract

### 11.1 Layout

```
api/
  redocly.yaml                 # lint rules, including Kroker's own
  control-plane/
    openapi.yaml               # root: info, servers, security, tags, $refs
    paths/<domain>.yaml        # projects, work, decisions, chat, factory, ...
    components/schemas/<domain>/*.yaml
    components/responses.yaml  # problem+json responses
  data-plane/
    openapi.yaml               # gateway: artifacts, memory, board, sessions
  ingest/
    openapi.yaml               # worker → control plane
  agent-gateway/
    tools/<tool>.yaml          # one JSON Schema per MCP tool (input, output)
    roles.yaml                 # role → tools, the v14 §8.5 table
  examples/                    # named examples reused by mocks and tests
```

The agent gateway speaks MCP, not REST, so it has no OpenAPI document; its
tool schemas live beside the others, reuse the same component schemas
(`Principal`, `Task`, `Evidence`, `Experiment`) and go through the same lint,
codegen and drift checks. A test asserts that no tool in `roles.yaml` maps to
a system-zone write.

### 11.2 Conventions (enforced by lint rules where possible)

- OpenAPI **3.1** (JSON Schema 2020-12). 3.2's SSE `itemSchema` is adopted when
  the codegen and diff tools support it; until then an SSE stream documents
  its event union as a named schema referenced from `x-kroker-events`.
- Base path `/api/v1` (control), `/data/v1` (gateway). Breaking changes are
  forbidden inside a major version.
- Opaque, prefixed string ids (`prj_`, `usr_`, `cht_`; run ids stay Temporal
  workflow ids). Timestamps RFC 3339 UTC.
- Errors are RFC 9457 `application/problem+json` with a stable `code`.
- Lists use cursor pagination: `?cursor=&limit=` → `{items, next_cursor}`.
- Creating requests that start work accept `Idempotency-Key`.
- Editable configuration (drafts, overrides, bindings) uses `ETag` /
  `If-Match`; a stale write is `412` (the board already works this way).
- Every operation has `operationId`, one domain tag, a `security`
  requirement, `x-kroker-permission`, and documented 4xx responses (the server
  validates responses strictly, §11.4).
- Enums that will grow (decision kinds, sources) are documented as open: the
  client must render an unknown value.
- Every operation that belongs to an Enterprise feature declares
  `x-kroker-capability`; the server returns `404` when the capability is off,
  and `GET /api/v1/capabilities` (edition, flags, limits) tells the SPA what
  to render (v14 §16.4).
- Run payloads carry `mode: chain | swarm`; mode-specific fields are a
  discriminated union, so a client cannot read swarm counters off a chain.

### 11.3 Toolchain

```mermaid
flowchart LR
    classDef src fill:#ffe082,color:#000
    classDef gen fill:#c5e1a5,color:#000
    classDef chk fill:#ef9a9a,color:#000

    Y["api/*/openapi.yaml<br/>source of truth"]:::src
    L["redocly lint + bundle"]:::chk
    PY["datamodel-code-generator<br/>→ pydantic v2 DTOs (committed)"]:::gen
    TS["openapi-typescript<br/>→ schema.d.ts + openapi-fetch client (committed)"]:::gen
    MSW["MSW handlers<br/>typed by schema.d.ts, data from api/examples"]:::gen
    SRV["django-modern-rest server<br/>controllers use the DTOs"]:::gen
    EMIT["server-emitted OpenAPI"]:::gen
    D1["oasdiff: contract vs main<br/>no breaking change"]:::chk
    D2["oasdiff: emitted vs contract<br/>no difference"]:::chk
    ST["schemathesis<br/>live server vs contract, stateful"]:::chk
    DR["codegen drift<br/>regenerate = no diff"]:::chk

    Y --> L --> PY & TS
    TS --> MSW
    PY --> SRV --> EMIT --> D2
    Y --> D1
    Y --> D2
    Y --> ST
    SRV --> ST
    PY --> DR
    TS --> DR
```

- Generated code is committed, so agents and reviewers read it, and CI fails
  if regenerating changes it.
- django-modern-rest validates responses at runtime in dev and tests; a
  handler that returns an undeclared status or shape fails loudly.
- The library is pinned to an exact version. Its own agent skills (`dmr`,
  `dmr-upgrade`) are installed in the repo at the pinned version, and the
  API service's `AGENTS.md` points to the pinned docs (`llms.txt`, per-page
  `.md`) and to three reference endpoints (a CRUD resource, an SSE stream, a
  Temporal signal) that new endpoints copy.

### 11.4 How a feature flows

1. **Contract PR**: paths, schemas, examples, permissions. Reviewed by whoever
   builds both sides. Merging it regenerates both clients.
2. **In parallel**: backend implements against the DTOs; frontend builds the
   screen on MSW mocks; test authors write schemathesis links and e2e
   scenarios from the examples.
3. **Integration**: the frontend switches the screen from mocks to the real
   API behind the same generated client; the e2e suite runs on the compose
   stack.

---

## 12. Backend structure

```
src/sdlc/                  # engine: workflows, stages, harness, memory, graph — framework-free
  contracts/               # NEW: pydantic models shared with the planes (start inputs, signals, event hints)
src/kroker_server/         # NEW: Django project, control-plane API + ingest
  settings/ asgi.py urls.py
  api/_generated/          # DTOs from api/control-plane and api/ingest
  apps/identity projects decisions work chat factory automations connections metrics events audit
  run_gateway/             # the only Temporal client in the control plane
src/kroker_gateway/        # NEW: data-plane gateway (django-modern-rest, no models)
  api/_generated/
src/kroker_agent_gateway/  # NEW: agent gateway (MCP, Python SDK), data plane
src/sdlc/brain/            # NEW: Company Brain store and service logic (framework-free)
src/sdlc/lab/              # NEW: registry, gates, evaluator and hidden-evaluator activities
src/sdlc/workflows/swarm/  # NEW: SwarmWorkflow and agent-session loops
ee/                        # NEW: Enterprise implementations of the extension points
interfaces/dashboard/frontend/   # SPA (Vue), generated client under src/api/generated/
interfaces/mcp/            # Rust operator MCP server, re-pointed at the public API
```

Boundaries, enforced by import-linter in CI:
- `sdlc` imports neither `django` nor `kroker_server` / `kroker_gateway`.
- `sdlc.contracts` holds pure pydantic models only (no I/O, no framework), so
  workflow code may import it without breaking the determinism sandbox.
- `kroker_server` may import `sdlc.contracts` and `sdlc.graph` validation
  (pure), never `sdlc.artifacts`, `sdlc.memory`, `sdlc.board`,
  `sdlc.harness` (plane rule, §6.2).
- `kroker_gateway` may import the data-plane stores, never `kroker_server`.
- `kroker_agent_gateway` may import `sdlc.brain`, the board and the `lab`
  *proposal* API, never the lab's evaluator or hidden-evaluator modules.
- Nothing outside `ee/` imports `ee/`. `ee/` registers its implementations of
  the extension points (`IdentityProvider`, `AccessControl`,
  `DecisionRouter`, `PolicyStore`, `BudgetLedger`, `SecretsBackend`,
  `AuditSink`, `MemoryScope`, `MetricsScope`; v14 §16.5) through entry
  points. CI runs the core suite with `ee/` deleted.

**One code path (D4).** Today the chat agent and the MCP bridge call
`sdlc/operator/tools.py` verbs directly. In the target every surface calls
the public API with the acting principal's credentials, so a chat card, an
MCP call and a button click are the same request and pass the same
authorization and audit. The verbs' read logic moves into control-plane
services; their Temporal calls move into `run_gateway`.

ASGI server: uvicorn (already a dependency). Database access: Django async
ORM on psycopg 3 with a pooler (PgBouncer in the compose bundle once
replicas > 2).

---

## 13. Run read model and real-time

### 13.1 Lists and counters from Temporal visibility

Every Kroker workflow upserts custom search attributes (Temporal advanced
visibility on Postgres):

| Attribute | Type | Set when |
|---|---|---|
| `KrokerCompanyId`, `KrokerProjectId` | Keyword | start |
| `KrokerSource`, `KrokerExternalRef` | Keyword | start |
| `KrokerGraphSha`, `KrokerArm` | Keyword | start |
| `KrokerOutcome` | Keyword | each outcome change |
| `KrokerPendingKinds` | KeywordList | a decision opens or closes |
| `KrokerStage` | KeywordList | stage marks change |
| `KrokerTitle` | Text | start (class B) |
| `KrokerMode` | Keyword | start: `chain` or `swarm` |
| `KrokerCriteriaVerified`, `KrokerClaimsUsed` | Int | swarm: on each verdict and claim |

Swarm counters that change faster than visibility should be upserted (agents
active, spend) come from the swarm's query on the detail view, not from the
list. If the Postgres visibility limits on custom attributes bite, the two
Int attributes fold into one Keyword (`c3/5;k12/30`).

- **Work** (spec §4.1) is a `ListWorkflowExecutions` query by project, outcome
  and source, with Temporal's paging.
- **Inbox "For me"** = runs in my projects whose `KrokerPendingKinds`
  intersect the kinds my roles decide (from "Who decides"). Card details come
  from the run's existing pending-decisions query, one run at a time.
- **Counters** (sidebar badges) use `CountWorkflowExecutions`.
- Visibility is eventually consistent (sub-second in practice); the UI
  tolerates it, and a write the user just made is reflected optimistically.
- The in-process fleet poller (E-10) is retired with the FastAPI app.
  Adding the attributes is a workflow change under the replay rules
  (patch-gated, replay corpus run in CI).

### 13.2 Why not a projection table

A run-index table fed by events would copy run state into the control DB
(against ADR-26), needs reconciliation when an event is lost, and in hybrid
would put class-B data in two places. Visibility already exists, is
maintained by Temporal, and pages and filters. Its limits (number of custom
attributes, no joins) fit the spec's filters; if metrics outgrow it, a
derived, rebuildable metrics store is added later, not a source of truth.

### 13.3 Real-time

```mermaid
sequenceDiagram
    participant WF as Workflow (data plane)
    participant ACT as publish_event activity
    participant ING as Ingest API
    participant PG as control DB (NOTIFY)
    participant API as API replicas (SSE)
    participant B as Browser

    WF->>ACT: outcome changed / decision opened (ids only)
    ACT->>ING: POST /ingest/v1/events (plane token)
    ING->>PG: insert hint row + NOTIFY project channel
    PG-->>API: LISTEN wakes every replica
    API-->>B: SSE event {type, run_id, project_id, seq}
    B->>API: refetch the affected list or card
```

- Hints carry ids, kinds and sequence numbers, never content. Losing one costs
  latency, not correctness: the SSE stream has `Last-Event-ID` resume from
  the hint table (kept for a short window) and clients refetch on reconnect.
- The live harness session (spec §5.1) streams class-A content, so it goes
  through the gateway: workers append session events to the data DB; the
  gateway tails them over SSE. Steer text goes the other way as a signal
  through the control plane (channel A).

---

## 14. Execution and scaling

Today: one worker by default; E-91 built a core pool and a harness pool, with
routing off by default. Scaling across hosts is blocked by state on local
disk: task worktrees, the harness session store (one-host only, R9) and
`LocalFileStore` artifacts.

### 14.1 Target

```mermaid
flowchart LR
    classDef dp fill:#2e7d32,color:#fff
    classDef db fill:#555,color:#fff

    TQ["harness task queue"]
    H1["harness worker host 1"]:::dp
    H2["harness worker host 2"]:::dp
    S["sandbox sbx_run_T04<br/>rootless container · worktree inside · egress-limited"]:::dp
    GIT[("git remote<br/>sdlc/run/T04 checkpoint branch")]:::db
    OBJ[("object store<br/>session snapshot · artifacts")]:::db

    TQ --> H1 & H2
    H1 -->|"create or re-create by id"| S
    S -->|"push at each checkpoint"| GIT
    S -->|"snapshot at each checkpoint"| OBJ
    H2 -.->|"after host loss: re-create from branch + snapshot"| S
```

- **Sandbox per code task**, addressed by a deterministic id. The harness
  activity creates it if absent, attaches if present, and re-creates it from
  the last checkpoint branch and session snapshot if its host is gone. No
  activity needs to land on a particular worker, so worker-specific queues
  (AP-2.6) are not needed.
- The harness worker becomes a launcher. The harness CLI, toolchains and the
  worktree run inside the sandbox image, which carries the containment hook
  layer as today (ADR-17); the sandbox is the container tier ARCHITECTURE §10
  already plans for fleet scale.
- Runtime: rootless Docker/Podman through the compose bundle in P7,
  Kubernetes pods in the Helm chart. The runtime sits behind a
  `SandboxRuntime` protocol with a local-process implementation for
  development and tests.
- Core workers scale freely (stateless); harness workers scale by host, each
  capped by `KROKER_HARNESS_CAP`. Routing to the two pools becomes on by
  default.
- Artifacts move to the S3 backend and Temporal payload offload is enabled on
  every client and worker, so no host keeps run state.
- The five-pool split by role (AP-2.5b) remains an optimisation for later;
  nothing here depends on it.
- Multi-host scaling is core code. Enterprise sells the HA packaging, the
  Helm topology and support around it (v14 §16.3), not the ability: per-task
  sandboxes are a safety property, and safety is never paid (§23).

### 14.2 Swarm execution

- **`SwarmWorkflow`** (one per swarm run) owns the goal, the criteria, the
  roster, the bounds (budget, claims, wall-clock) and every verdict. It is a
  workflow family of its own beside `GraphWorkflow`; chain replay, memo keys
  and benchmark records are untouched (parked spec FR-012).
- **Agent sessions as child workflows.** Each roster member runs as an
  `AgentSessionWorkflow`: ask the gateway for a claimable task → run the role
  (an LLM role activity, or a harness in a sandbox for code) → post evidence
  through the gateway → wait. The session holds a gateway token for its
  locked role, so internal agents obey the same tools and quotas as external
  ones. Continue-as-new bounds its history.
- **External sessions** never run inside a Kroker worker. Their claims and
  evidence reach `SwarmWorkflow` as signals from the gateway. Code they write
  lands on their own branch (`repo.write (own branch)`); verification of that
  branch runs in a Kroker sandbox, exactly as for internal work.
- **Leases.** A claim carries an expiry; the workflow's timer returns an
  expired claim to Open. Optimistic concurrency on the board settles races
  (FR-1303): one claim wins.
- **Verification is a system activity.** When evidence arrives, the workflow
  runs the criterion's deterministic checks (tests, perf fixtures, schema
  diff) in a sandbox and writes the verdict row (system zone). When no check
  can decide, it opens `swarm.checks_undecided` for the role in "Who
  decides" (owner ruling Q3). Risky actions from any session open
  `agent.risky_action`; no answer means deny.
- **Brain causality.** A rejection whose cause is a Brain document version
  (from the read log) is reported with that version and its author; reverting
  the version reopens every task whose evidence read it (v14 §5.5).
- **End.** All criteria verified → the chain's merge gate, the same nine
  required checks and absolute floor. A bound reached → a named terminal
  status. New roster templates start in shadow: verdicts are recorded but the
  swarm cannot reach merge.

### 14.3 Lab evaluation and isolation

- **Queues.** `kroker-eval` (evaluator pool) and `kroker-hidden` (hidden
  evaluator, usually one replica) are task queues only system-zone workers
  poll. Sandboxes and the agent gateway have no Temporal credentials for
  them.
- **Pipeline per submission.** `lab.submit` → anti-gaming gates (AST plus
  task-specific semgrep rules; a refusal costs no quota) → evaluator runs
  dev and validation in a sandbox that holds only the experiment's code and
  the cases' *inputs*; scoring happens outside that sandbox → metrics,
  including the validation − hidden gap once a hidden score exists →
  audit heuristics → archive.
- **Hidden runs.** Only for finalists the DRI approved (`lab.finalists`).
  The hidden evaluator generates fresh case variants from hidden templates
  with a logged seed, runs them in a fresh sandbox and writes aggregates
  only. Its bucket and credentials are held by nothing else.
- **Publishing.** A scored experiment that beats the live version creates a
  draft definition; the draft → publish path (C3) and prompt-gate apply.

### 14.4 Task queues and worker processes

**Today.** One queue by default: `ai-sdlc` (`task_queue.py`) carries every
workflow and activity. Round 024 (E-91) built a second, `ai-sdlc-harness`
(`KROKER_HARNESS_QUEUE`), for the 28 harness-class activities in
`pools.py`, with routing **off** by default and a per-process cap
(`KROKER_HARNESS_CAP`). Children inherit their parent's queue. The plan
documents add five pools routed per role (AP-2.5b) and worker-specific
queues for worktree affinity (AP-2.6); D8 makes AP-2.6 unnecessary.

**Target: eight queues.** The five of AP-2.5b plus one for light I/O and two
for the Lab's system zone.

| Queue | Runs | Zone | Worker credentials | Scales by | From |
|---|---|---|---|---|---|
| `kroker-orchestrator` | workflows only: Graph, Crew, Triage, Tidy-up, Assessment, Benchmark, Deployment, Maintenance, Swarm, AgentSession, AssistantTurn, Lab | system | Temporal only | 1–2 replicas | M7 |
| `kroker-light` | light I/O: event hints to ingest, notifications, store and board writes, control-plane lookups | system | ingest token, data DB (`kroker_system`) | with orchestrator | M2 |
| `kroker-llm` | tool-less LLM role calls: critics, summaries, the chat assistant's turn | agent | model keys | provider rate limits (queue rate limit per provider) | M6 |
| `kroker-repo-read` | ReAct roles with read-only, commit-pinned repo tools | agent | model keys, read-only git | horizontally | with AP-2.1 |
| `kroker-sandbox` | today's harness class: sandbox launch, harness CLIs, tests, lint, scans, PRs, deploys, verification of swarm evidence | boundary | container runtime, per-task git credentials | hosts × cap | M3 |
| `kroker-memory` | recall, retain, reflect, Brain → Hindsight ingestion | agent | Hindsight | 1 replica beside Hindsight | M6 |
| `kroker-eval` | Lab evaluator: anti-gaming gates, dev and validation runs, scoring | **system** | registry, case-set bucket, its own runtime | Lab load | M8 |
| `kroker-hidden` | hidden evaluator | **system** | hidden-set bucket, held by nothing else | 1 replica | M8 |

```mermaid
flowchart LR
    classDef q fill:#fff3e0,color:#000,stroke:#e65100
    classDef p fill:#2e7d32,color:#fff
    classDef sz fill:#b71c1c,color:#fff
    classDef c fill:#1168bd,color:#fff

    API["Control-plane API"]:::c
    AGW["Agent gateway"]:::c
    subgraph T["Temporal (namespace kroker / per company in hybrid)"]
        QO["kroker-orchestrator"]:::q
        QL["kroker-light"]:::q
        QM["kroker-llm"]:::q
        QR["kroker-repo-read"]:::q
        QS["kroker-sandbox"]:::q
        QY["kroker-memory"]:::q
        QE["kroker-eval"]:::q
        QH["kroker-hidden"]:::q
    end
    subgraph P["Worker processes (data plane)"]
        WC["worker-core<br/>orchestrator + light + llm + memory"]:::p
        WR["worker-repo-read"]:::p
        WS["worker-sandbox × hosts<br/>capped"]:::p
        WE["worker-eval<br/>own credentials"]:::sz
        WH["worker-hidden<br/>own credentials"]:::sz
    end
    API -->|"start, signal"| QO
    AGW -->|"signal"| QO
    WC --> QO & QL & QM & QY
    WR --> QR
    WS --> QS
    WE --> QE
    WH --> QH
```

Rules:
- **A queue is not a process.** One process may poll several queues. A
  Community install on one node runs `worker-core`, `worker-sandbox`, and —
  as separate processes with separate credentials even on that node —
  `worker-eval` and `worker-hidden`. Splitting `worker-core` into its four
  queues' own deployments is a scaling step, not a design change.
- **Every activity has exactly one class.** `pools.py` grows from a harness
  set into the single authority mapping every activity name to its queue
  class; LLM roles take theirs from `RoleSpec`. The round-024 tests extend
  with it: the AST walk proves every call site routed and none aliased, the
  recorder proves queues on the wire.
- **No activity reaches a system-zone queue from the agent zone.** Agent
  gateway and sandbox credentials cannot schedule on `kroker-eval` or
  `kroker-hidden`; only `kroker-orchestrator` workflows do. Temporal
  authorization on the namespace (mTLS identities per worker deployment)
  enforces it in `prod`.
- **Renaming `ai-sdlc` drains, it does not cut over.** Running workflows are
  bound to their queue. New runs start on `kroker-orchestrator`; workers keep
  polling `ai-sdlc` and `ai-sdlc-harness` until the last run started there
  closes, the same grace-retention rule as PRD OQ-10. Replay of stored histories
  stays green because queue names are not part of the commands that replay
  compares (proven in round 024, R7).
- **Fairness across projects.** One swarm must not hold every
  `kroker-sandbox` slot. The first line is the gateway's quotas and the
  swarm's bounds; the second is Temporal's task-queue priority and fairness
  keys per project, adopted once verified on the server version we pin
  (P7-OQ-12: measured and adopted 2026-11-24 on Server 1.32.2; the
  fairness key is the project id, set by Kroker, priority is internal, and
  neither is a contract field; `measurements/p7-oq12-priority-fairness.md`).
- **Hybrid.** Every worker runs in the data plane, in the company's
  namespace. The control plane only starts and signals workflows on
  `kroker-orchestrator`; schedules (automations) do the same.

### 14.5 Sandbox tiers

"Sandbox" covers three different jobs, and no single technology does all
three:

1. **Agent-written Python that orchestrates tools** (code mode). No
   subprocess, no third-party packages, millisecond start.
2. **Repository work**: coding-agent CLIs, package installs, builds, test
   suites, git. Needs a real OS, CPython, subprocesses and controlled network.
3. **Untrusted evaluation** in the Lab, where the code's author gains from
   fooling the score. Needs the strongest boundary and no network.

All tiers sit behind one `SandboxRuntime` protocol (D8); the activity asks for
a tier, the runtime decides how.

| Tier | Built on | Used for | Isolation | Needs |
|---|---|---|---|---|
| `script` | **Monty** (pydantic, Rust, v1.0): a CPython-3.14 subset with no filesystem, network, env or subprocess unless handed in; pooled, ~1 ms start; execution can be paused and serialised | CodeMode tool orchestration (already used by the research stage through `pydantic-ai-harness[codemode]`); small checks and scripts agents write in a swarm; the agent builder's dry-run | language level, inside the worker process's pool | nothing |
| `container` (**Community default**) | rootless Docker or Podman with the **gVisor** runtime (`runsc`) when present, otherwise rootless with seccomp | harness CLIs, builds and tests, verification of swarm evidence, external agents' branches | user-space kernel (gVisor) or user namespaces | no KVM |
| `container-nested` | Sysbox | tasks that need Docker inside (testcontainers, `stack.up`, `smoke.browser`) | enhanced container | Sysbox runtime on the host |
| `microvm` | Kata Containers (Firecracker or Cloud Hypervisor) via a K8s RuntimeClass, or Firecracker directly | the Lab evaluator and hidden evaluator; a hardened profile for every repository tier where KVM exists | hardware virtualisation | `/dev/kvm`; on cloud VMs nested virtualisation, not offered everywhere |
| `process` | the worker's own process with a restricted user (today's P1 tier) | development and tests only | none worth the name | — |

An optional `remote` adapter (E2B or Daytona, self-hosted at the customer)
may implement the repository tiers. It is never the default: a third-party
sandbox service moves class-A content out of the data plane.

**Every OS tier** (all but `script`) also gets:
- egress only through an allowlisting proxy (model API, git host, package
  mirror);
- the secrets its task's grants resolve to and nothing else (§15);
- a read-only root filesystem, no capabilities, cgroup limits on CPU,
  memory, pids and disk.

Kernel isolation alone does not make a leaked token harmless; the network
and secret rules do.

**Evaluation sandboxes** (`kroker-eval`, `kroker-hidden`) additionally:
- have no network at all and receive only case inputs;
- are fresh per run;
- never compute the score inside — scoring happens outside the sandbox.

**Default to be confirmed by measurement.** gVisor costs time on I/O-heavy
work (package installs, builds) and has compatibility gaps. M3 runs the
benchmark corpus under `runc`, `runsc` and Kata and fixes the Community
default and the per-tier fallbacks from that measurement (P7-OQ-5).
*Measured 2026-11-24 in phase 1:* `runsc` cost 1.15× `runc` on install +
test with identical test results, so gVisor is the Community default
(`measurements/p7-oq5-sandbox-runtimes.md`).

---

## 15. Secrets and model keys

- A `SecretsBackend` extension point in the data plane. Community encrypts
  secrets in the data DB (envelope encryption, the key from the install's
  environment or a mounted file); Enterprise adds Vault and cloud KMS (v14
  §16.5). Secrets are named `company/<name>` or `project/<id>/<name>`.
- Agent sessions never receive a secret value through the gateway; a sandbox
  gets an allowlisted environment for its task, as below.
- The control plane stores the *reference* and its metadata (who set it,
  when, which projects bind it). Setting a value happens in the data plane:
  in self-hosted, through an admin command or the gateway's write route
  (class A); never through the control-plane DB.
- A harness sandbox receives an allowlisted environment with exactly the
  secrets its agent-access grants resolve to (FR-1514, ARCHITECTURE §10).
  Minted per-run repository tokens (E-59) and the model proxy stay P8.
- Model routing per project ("Models and keys", spec §13) resolves to a
  provider plus a secret reference, checked against ADR-6 at choice time.

---

## 16. Frontend

- **Stays Vue 3 + Pinia + vue-router + `@kroker/ui`.** 17 kLOC, a design
  system with clause contracts (FR-1400…FR-1406) and Playwright tests exist;
  the prototype is a design source, not code to port.
- **v13 shell first** (E-95): sidebar with project switcher and chat list,
  command palette, toasts, settings frame, theme. v5 screens keep working
  inside it until their own epic restyles them.
- **Generated client** replaces `src/api/types.ts`, `read-types.ts`,
  `graph-types.ts` and the hand-written HTTP mappers screen by screen. A
  screen's adapter maps generated DTOs to `@kroker/ui` display props, so the
  cardinal rule (`ui/` never imports `dashboard/`) is unchanged.
- **Mocks**: MSW handlers typed by the generated schema, fed from
  `api/examples/`, used by dev mode, vitest and Storybook-style showcases.
  The current `api/mock/` modules retire as screens move.
- **Auth**: the SPA never sees a token; it calls `/api/v1/me`, redirects to
  login on 401, sends the CSRF header on writes, and asks the API for a
  gateway token before content reads.
- **Real-time**: one `EventSource` per tab on `/api/v1/events`, a small
  store that maps hints to query invalidation, reconnect with
  `Last-Event-ID`.
- Tokens: the prototype's `tokens.css` is reconciled into
  `interfaces/ui/src/tokens/` (E-95), not copied.
- **Capabilities, not editions.** The SPA reads `GET /api/v1/capabilities`
  once per session and renders Enterprise controls only when their flag is
  on; Community shows a complete product with no padlocks, and one Settings →
  Organization page names what Enterprise adds (v14 §16.4).
- **New `@kroker/ui` primitives** with clause contracts: principal avatar
  (person round, Kroker square filled, agent square dashed with "agent" chip
  and on-behalf-of), trust-zone frame (dashed agent zone, solid system zone,
  with their labels), run-mode chip, quota bar, diff view.
- **Platform-neutral shortcuts**: shortcuts are declared as `Mod+<key>` and
  rendered "Ctrl+" or "⌘" by platform (v14 §0).
- **Rule 15 is a test, not a guideline**: a component test renders every
  screen with an agent principal ("View as · an agent session") and asserts
  that no score, approve, verify, registry or lab-rule control exists.

---

## 17. Packaging and operations

- **Images**: `kroker-server` (API + SPA static + migrations), `kroker-gateway`,
  `kroker-agent-gateway`, `kroker-worker` (core, harness, evaluator and hidden
  evaluator, mode by env as today), `kroker-sandbox` (harness CLIs and
  toolchains), plus upstream Temporal, Postgres, RustFS, Hindsight, Caddy,
  optional IdP. One image set serves both editions.
- **Compose bundle** with profiles: `dev` (single user, local process sandbox,
  dev principal, Temporal dev server allowed), `prod` (everything above,
  mTLS, Temporal on Postgres). One install command, one upgrade command
  (`pull` → run migrations as a one-shot job → rolling restart).
- **Migrations**: Django migrations for the control DB, Alembic-free SQL
  migrations for the board backend already in `board/schema.py` style,
  Temporal's own schema tool, all run by the one-shot job.
- **Backup and restore**: `pg_dump` of every database, object-store bucket mirror,
  secrets exported by the provider; a restore script, and a CI job that
  restores a fixture backup into a fresh stack and runs a smoke run.
- **Observability**: OpenTelemetry traces from the API through Temporal
  (Temporal's OTel interceptor) into activities; Logfire stays an exporter.
  Prometheus metrics on API, gateway and workers; JSON logs with
  `company_id`, `project_id`, `run_id`, `principal`.
- **Helm chart** at M10 in two parts: `kroker-control-plane`,
  `kroker-data-plane`.

### 17.1 Editions

Decided in v14 §16 (owner, 2026-11-22): open core on the PostHog model.
- **One repository.** Core under MIT; `ee/` source-available under the
  Kroker Enterprise licence. Same CI, same images.
- **Licence key**: an offline-signed file (seats, projects, expiry) checked
  at start and daily; on expiry Enterprise settings turn read-only after a
  grace period and running work never stops.
- **`kroker-foss` mirror**: a CI job publishes the tree with `ee/` removed,
  built and tested exactly as the core suite runs.
- **Relicensing is its own task.** The repository is Apache-2.0 with a
  NOTICE file today; moving the core to MIT means the licence files and
  headers, `pyproject.toml`'s `license`, and the legal review v14 asks for
  before the first public release. Until that lands the core stays
  Apache-2.0 (P7-OQ-6, answered 2026-11-24: before the first external
  install).
- **What goes where** follows v14 §16.2: Community is everything one team
  needs end to end; Enterprise is identity, cross-team governance,
  compliance, money, scale packaging and support; agent safety and agent
  quality are never paid.

---

## 18. Key flows

### 18.1 Work started from chat (FR-1504)

```mermaid
sequenceDiagram
    actor P as Product owner
    participant SPA
    participant API as Control-plane API
    participant AST as Assistant turn (workflow, data plane)
    participant T as Temporal
    participant W as Workers

    P->>SPA: "Add CSV export to billing"
    SPA->>API: POST /chats/{id}/messages
    API->>T: start AssistantTurnWorkflow(chat, message)
    T->>AST: run turn with project's model keys
    AST-->>API: ingest: proposed card "Queue work" (typed action)
    API-->>SPA: SSE hint → card rendered
    P->>SPA: Confirm
    SPA->>API: POST /cards/{id}/confirm (Idempotency-Key)
    API->>API: authorize work.start for P in project
    API->>T: start GraphWorkflow(input by value: graph sha, config, project, source=chat)
    API->>API: audit + system message "P queued work"
    T->>W: tasks on core and harness queues
```

The assistant runs as a short workflow in the data plane because it needs the
company's model keys and may read class-A context; it can only *propose*
typed actions. Execution of an action happens on the confirm request, as the
person who confirmed.

### 18.2 A decision routed by role, first answer wins (FR-1502)

```mermaid
sequenceDiagram
    participant W as GraphWorkflow
    participant T as Temporal
    participant API
    actor TL as Tech lead A
    actor TL2 as Tech lead B (Slack)

    W->>T: open gate.plan, upsert KrokerPendingKinds += gate.plan
    W->>API: ingest hint decision.opened
    API-->>TL: SSE → Inbox "For me" (role Tech lead decides gate.plan)
    API-->>TL2: notify through bound Slack connection
    TL->>API: POST /decisions/{run}/{key}/answer approve
    API->>API: authorize: TL holds the mapped role in the run's project
    API->>T: signal decide(outcome, principal=TL)
    TL2->>API: answer reject (seconds later)
    API->>T: signal decide(outcome, principal=TL2)
    T->>W: first signal wins, the second is recorded as late
    W->>T: upsert KrokerPendingKinds -= gate.plan
    W->>API: ingest hint decision.closed (by TL)
    API-->>TL2: card shows "decided by A · approve"
```

### 18.3 Draft → measure → publish (FR-1507)

```mermaid
sequenceDiagram
    actor L as Tech lead
    participant API
    participant T as Temporal
    participant B as BenchmarkWorkflow

    L->>API: PATCH /pipelines/{id}/draft (If-Match)
    L->>API: POST /pipelines/{id}/draft/measure
    API->>T: start BenchmarkWorkflow(draft sha vs live sha, cases)
    T->>B: run arms on benchmark cases
    B-->>API: ingest hint measure.done
    API->>API: open a decision "publish?" with before → after
    L->>API: POST /pipelines/{id}/publish
    API->>API: new version row, move live pointer, audit
    Note over API: running work keeps its pinned sha, new runs pin the new one
```

### 18.4 A swarm task: claim, evidence, verdict, revert (v14 §5.5)

```mermaid
sequenceDiagram
    participant A as Agent session builder-2 (locked role)
    participant G as Agent gateway
    participant BR as Company Brain
    participant S as SwarmWorkflow
    participant V as Verification activity (system zone)
    actor TL as Tech lead

    A->>G: board.claim T4
    G->>S: signal claim(T4, session, lease 20 min)
    S-->>G: claim granted
    A->>G: brain.read how-to/run-perf-tests.md
    G->>BR: read v7, log (session, doc, v7)
    A->>G: board.evidence T4 "perf tests pass"
    G->>S: signal evidence(T4)
    S->>V: run the criterion's checks in a sandbox
    V-->>S: memory check missing, rejected
    S->>S: write verdict row, cause = how-to v7 (from the read log)
    S-->>TL: hint, "T4 rejected, review the edit in Brain"
    TL->>BR: revert v7 (a new version v8)
    BR-->>S: hint, version v7 reverted
    S->>S: reopen tasks whose evidence read v7
```

### 18.5 A Lab finalist reaches the hidden set (v14 §17)

```mermaid
sequenceDiagram
    participant R as Researcher session
    participant G as Agent gateway
    participant L as Lab registry (system zone)
    participant E as Evaluator (kroker-eval)
    participant H as Hidden evaluator (kroker-hidden)
    actor DRI

    R->>G: lab.propose (island, parent, hypothesis doc)
    G->>L: proposal row (agent zone input)
    R->>G: lab.submit (code on own branch)
    G->>L: submission
    L->>E: anti-gaming gates
    E-->>L: gated (no quota spent on refusal)
    L->>E: dev + validation runs
    E-->>L: metrics, transition evaluated
    L->>L: audit heuristics, archive, pick finalists per island
    L-->>DRI: decision lab.finalists (daily)
    DRI->>L: approve x-118 (person principal, via the API)
    L->>H: run hidden variants for x-118, seed logged
    H-->>L: aggregate score, transition scored
    L-->>DRI: beats live, a draft version is ready to publish
```

---

## Out of Scope (for the recommended option)

Hosted multi-tenant operation, self-serve sign-up, billing and metering
(P8); the product outcome loop (P9); mobile clients; rewriting the engine
(§2 non-goals).

## Assumptions to Validate

- gVisor's cost on real builds is acceptable for the Community default
  (P7-OQ-5: 1.15× on a small Python corpus, 2026-11-24; heavy builds not
  yet measured).
- django-modern-rest stays usable through its alpha releases behind thin
  controllers (risk in §21).
- Temporal advanced visibility on Postgres carries the §13.1 attributes and
  queries (M2).
- Temporal task-queue fairness keys are mature on the pinned server
  (P7-OQ-12: they work on Server 1.32.2 behind an opt-in; adopted
  2026-11-24).
- Agents connected through the gateway can do useful work inside the tool
  sets of v14 §8.5 (M6).
