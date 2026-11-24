# Idea Research: Production console architecture

- **Slug**: production-console
- **Created**: 2026-11-22
- **Evidence confidence (overall)**: medium

## Users & Demand

- The v13 and v14 console specs (owner, 2026-11-22) define the users and
  screens: projects with people and roles, decisions routed to roles, chat,
  swarm runs, Company Brain, Lab, editions.
- The only user today is one operator on one machine (repository audit
  below). ASSUMPTION: no external team has used Kroker yet.

## Prior Art

- **PostHog** — one codebase, multi-tenant by design (organisation → project
  ids on rows), cloud plus a self-hosted "hobby" install; open core with a
  source-available `ee/` directory and a FOSS mirror; paid self-hosted
  Kubernetes deployments were discontinued in 2023 because supporting
  customer installs was costly; backend on Django. From recollection, not
  re-verified for this assessment.
- **Temporal Cloud / GitHub Actions self-hosted runners** — the hybrid model
  adopted here: the vendor hosts the control plane; customer workers only
  make outbound connections; Temporal payload codecs keep payloads opaque to
  the server.
- **BitGN Brain experiment** (owner's research note, Oct 2026) — a community
  swarm on a shared, versioned document store over MCP reached the top 10
  of a benchmark, then overfit with regexes; 10k documents and 100k versions
  filled a 45 GB disk; agents tried voting, sabotage and a sandbox escape
  through history. Lessons: cheap revert, quotas, and integrity enforced by
  structure, not agreement.
- **AI R&D labs** (same note: AlphaEvolve, Darwin Gödel Machine,
  Co-Scientist, Anthropic Research, METR reward-hacking work) — integrity
  rests on an evaluator agents cannot reach, an archive of diverse
  solutions, separated roles, multi-metric scoring, and a person at the end.
- **The parked swarm spec** (`.specify/specs/parked-swarm-mode-skeleton/`)
  and the ADR-22 amendment (2026-11-11) — swarm as a second mode beside the
  chain, coordinating through the agent board, one trust layer.

## Market & Context

- Open core is the owner's chosen model (v14 §16, 2026-11-22).
- Customers run agents with their own keys on their own code, so the first
  product is self-hosted; a hosted control plane is a later option.

## Data & Constraints

**Repository state (audited 2026-11-22):**
- One FastAPI process composes board (SQLite), dashboard (Temporal, 17
  routes, in-process fleet poller) and chat; localhost-bound,
  unauthenticated, `X-Actor` self-asserted.
- Artifacts on local disk (`LocalFileStore`); Temporal dev server
  (`temporalio/temporal:latest`); model and GitHub keys in the worker env.
- One task queue by default (`ai-sdlc`); a harness queue exists since round
  024 (E-91) with routing off; harness sessions resumable on one host only.
- Frontend: Vue 3 + Pinia + `@kroker/ui`, ~17 kLOC, wire types hand-mirrored
  from pydantic (`api/types.ts`, `read-types.ts`, `graph-types.ts`).
- Backend: ~80 kLOC Python under `src/sdlc/`.
- Phase status (ROADMAP): P1, P2 demonstrated; P3 measurable with targets
  missed (calibration cold start, no memory benefit); P4 SC-1 = 0.60, fleet
  scale not started; P5 missing its before/after delta; P6 deferred.

**django-modern-rest** (read 2026-11-22 from its docs, PyPI and GitHub):
0.17.0 (2026-11-01), Development Status Alpha, breaking minors roughly
monthly; class controllers with typed `Body`/`Query`/`Headers`; pydantic,
msgspec, attrs; sync and async; OpenAPI 3.1/3.2 generated from code; strict
runtime response validation by default; SSE; JWT, session and basic auth;
schemathesis integration. Code-first: its "spec-first" path is an LLM skill
(`dmr-openapi-skeleton`) that scaffolds from OpenAPI without guaranteeing
compliance. Agent docs: `llms.txt`, per-page `.md`, Claude Code plugin with
skills `dmr`, `dmr-upgrade`, `dmr-openapi-skeleton` and migration skills.

**Monty** (read 2026-11-22): v1.0.0, MIT, a Rust sandbox for a CPython 3.14
subset; language-level isolation ("no container, no seccomp filter and no
virtual machine"); no filesystem, network, env or subprocess unless handed
in; no third-party packages; ~1 ms start from a pool; snapshot and resume of
interpreter state. Powers CodeMode in `pydantic-ai-harness`, which Kroker's
research stage already uses.

**OS-level sandboxes** (from general knowledge, not re-verified): rootless
Docker/Podman (shared kernel, user namespaces); gVisor `runsc` (user-space
kernel, OCI runtime, no KVM, I/O overhead); Sysbox (safe nested Docker);
Kata Containers and Firecracker (microVMs, need KVM); E2B, Daytona, Modal
(managed; content leaves the data plane unless self-hosted).

## Evidence Against the Idea

- Platform milestones (M0–M3) delay visible features.
- The HTTP library is alpha; its API breaks between minors.
- A second stateful system (control DB) to migrate, back up and restore.
- The engine's quality targets (SC-1, SC-4, SC-6) are missed today; a
  console on an unreliable factory could demonstrate little (hence the
  engine-quality track Q1–Q3).

## Gaps & Open Questions

See `decision.md` §22.

## Sources

- https://github.com/wemake-services/django-modern-rest ; https://django-modern-rest.readthedocs.io/llms.txt ; https://pypi.org/project/django-modern-rest/
- https://pydantic.dev/docs/monty/get-started/ ; https://pydantic.dev/docs/monty/concepts/security/ ; https://pydantic.dev/docs/monty/limitations/ ; https://github.com/pydantic/monty
- Owner research note "Как крупные AI-лаборатории строят самоулучшающиеся системы" (2026-10-27, pasted 2026-11-22)
- Repository: `ROADMAP.md`, `PRD.md`, `docs/adr.md`, `docs/roadmap/console.md`, `src/sdlc/pools.py`, `docs/operations/worker-pools.md`, `docs/reports/Kroker Agent Architecture & Implementation Plan.md`
