# Architecture decision records

The ADR catalogue for the Agentic SDLC Factory, split out of
`ARCHITECTURE.md` §12 on 2026-10-12 for the 1000-line file-size
ceiling. Section numbering in `ARCHITECTURE.md` is unchanged, so
existing "ARCHITECTURE.md §12" references resolve to its short
pointer; the catalogue itself lives here. ADR-22, ADR-23 and ADR-24
and the 2026-10-11 amendments to ADR-2, ADR-6, ADR-9 and ADR-12 carry
the agent architecture plan's decisions (see
`docs/roadmap/agent-architecture-plan.md`; targets there are marked
per `docs/documentation-rules.md`). ADR-22 was amended again on
2026-11-11 to admit swarm mode as a second mode. ADR-27…ADR-36 and the
2026-11-24 amendment to ADR-9 were drafted in P7's phase 1 and accepted by
the owner at gate 1 on 2026-11-24 (`docs/roadmap/p7-delivery.md`); none is
built.

## 12. Architecture decision records

- **ADR-1 Temporal owns state** (not a custom manifest/event-log
  orchestrator). Durable timers, signals, retries, visibility for free; the
  v1 hand-rolled engine's ideas survive as workflow code; `events.jsonl`
  demoted to export. *Trade-off:* determinism discipline required in
  workflow code (enforced by import-linter).
- **ADR-2 Pydantic AI for proposers, harness CLIs for doers.** Typed,
  validated artifacts where thinking happens; full agentic tool use where
  code gets written. The `TemporalDurability` capability (003; previously
  the deprecated `TemporalAgent` wrapper) gives durability without custom
  glue.
  *Trade-off:* two agent runtimes to operate.
  *Amended 2026-10-11 (plan, not built):* "proposers think, doers act"
  becomes "roles read, doers write". Proposer roles may hold read-only,
  commit-pinned repo tools inside a step budget (ADR-22); only harness
  roles write. pydantic-ai becomes one adapter behind the `RoleRunner`
  port (ADR-23), and a pydantic-ai coding agent is an allowed dev-harness
  option beside the CLIs.
- **ADR-3 `CodeArtifact` = files[] | diff_ref union.** Propose-mode for
  small/greenfield and test files; harness-mode (diff in worktree) for real
  iterative work. Downstream consumers see one materialized diff.
- **ADR-4 Gates as policy-driven durable signal waits** (hard/soft/off +
  confidence threshold). A decision's outcome is `{approve, reject, revise}`,
  and gate identity is `(gate_name, round)` so `revise` loops back
  (bounded) while idempotency holds per round. One mechanism serves
  approvals, questions, escalations, repairs, *and revisions* — one inbox
  everywhere. *Trade-off:* calibrated confidence is a prompt-engineering
  liability → monitored via SC-6.
- **ADR-5 Hindsight as advisory memory; auditability vs memoization split.**
  Auditability (persisted artifacts + snapshots + history) is the invariant;
  memoization is a best-effort dev-loop cache. A per-run memory watermark
  pins recall — reusing the persisted snapshot *is* the freeze — so memory is
  refreshed on purpose, not busted by nightly `reflect`. *Trade-off:* extra
  artifact per stage; the memoization module and watermark are real (if
  small) components Temporal does not provide.
- **ADR-6 Anti-collusion review by construction.** The real invariant is
  *different model family than the developer's authoring model*; the reviewer
  is a clean-context proposer (no tools/repo/session) by default, so the doer
  has tools and the judge does not. The registry validator enforces
  model-family inequality. **Precise boundary for sessions (ADR-16):** the
  default `review` starts from a clean context and **never resumes the
  developer's session**; the optional, opt-in `deep_review` tier (ROADMAP
  E-39) reads the **scrubbed** `HarnessSession` as *data* (never the raw
  session, never via resume-handle), stays ADR-6 family-independent of the
  developer, and is an **additional** decorrelated lens, not a replacement
  for clean-context review — so it additionally rejects same harness+family.
  Default review starts clean and never resumes the developer's session. The
  optional `deep_review` tier (FR-111/E-39) reads the *scrubbed* HarnessSession
  as data — never the raw session, never via resume-handle — is ADR-6
  family-independent of `dev`, and is advisory-only: an additional lens, never a
  replacement for the clean-context reviewer.
  Structural, not prompt-based.
  *Amended 2026-10-11 (plan, not built):* (a) the inequality is checked on
  the **model**, not the provider prefix. `main` compares prefixes
  (`check_adr6_families` → `model_family`), so `zai:glm-5.3` (reviewer) and
  `zai-coding-plan/glm-5.3` (dev) pass as different families while being
  the same weights — the invariant does not hold today. Benchmark data
  about reviewer behaviour from runs on the default arm was therefore
  produced with the reviewer on the developer's weights and is not
  evidence for or against ADR-6; the fix is a precondition for the plan's
  AP-3 gate, not part of it. It cannot land alone: once the check
  compares models, the shipped registry fails it, so the reviewer's second
  family has to be chosen first. (b) It widens from
  the reviewer to every judge: reviewer lenses, architect critic, plan
  critic. (c) "The judge has no tools" becomes "the judge has no write
  tool and no view of the developer's session"; read-only repo access is
  allowed.
  *Landed 2026-11-11 (AP-1.0):* (a) is built. `check_adr6_families` compares
  model ids, and every judge (`reviewer`, `deep_review`, `qa`, `merge_verdict`)
  must differ from `dev`. The judges ship on `zai:glm-5.3-flash`, so the
  weights are decorrelated but the vendor is not; a true second family
  stays a separate, one-variable change if judge quality demands it.
- **ADR-7 Repairs execute through the factory.** MaintenanceWorkflow starts
  brownfield children for code fixes; autonomy never bypasses gates.
- **ADR-8 Interfaces are stateless signal/query shells.** No interface DB;
  Temporal is the single source of run truth; surfaces cannot drift.
- **ADR-9 Two worker pools by capability.** Proposer vs. harness queues:
  independent scaling, credential isolation, cheap fleet economics.
  *Two capability queues built 2026-11-16 (E-91):* the core pool on
  `ai-sdlc` plus the harness pool on `KROKER_HARNESS_QUEUE`, run-level
  routing off by default (`docs/operations/worker-pools.md`). *The
  five-pool amendment stays plan (AP-2.5b):* pools routed per role (§9),
  with worktree affinity and shared storage as prerequisites.
  *Amended 2026-11-24 (accepted at P7 gate 1; authority, processes and drain built by 027 T202/T203, routing by class built by 027 T220; concept §14.4):*
  **eight task queues**, AP-2.5b's five plus three. `kroker-orchestrator`
  (workflows only), `kroker-light` (event hints, notifications, store and
  board writes, control-plane lookups), `kroker-llm` (tool-less LLM role
  calls), `kroker-repo-read` (read-only ReAct roles), `kroker-sandbox`
  (today's harness class, renamed), `kroker-memory` (recall, retain,
  reflect, Brain ingestion), and two system-zone queues for the Lab,
  `kroker-eval` and `kroker-hidden`, polled only by their own worker
  processes with their own credentials. A queue is not a process: a
  one-node install runs `worker-core` (orchestrator, light, llm, memory),
  `worker-sandbox`, and separate `worker-eval` and `worker-hidden`.
  `pools.py` becomes the single authority mapping **every** activity to one
  queue class (LLM roles take theirs from `RoleSpec`), checked by round
  024's AST walk and wire recorder. Agent-zone credentials cannot schedule
  on a system-zone queue (Temporal authorization by mTLS identity in
  `prod`). Renaming `ai-sdlc` **drains, it does not cut over**: new runs
  start on the new queues, workers keep polling the old ones until their
  last run closes. Worktree affinity is no longer a prerequisite: ADR-29's
  sandbox per task replaces it. Fairness across projects is quotas and
  bounds first, then Temporal fairness keys (**P7-OQ-12**, measured and
  adopted 2026-11-24 on the pinned Server 1.32.2): the fairness key is the
  project id, set by Kroker when it starts work, with
  `matching.useNewMatcher`, `matching.enableFairness` and
  `matching.enableMigration` on in the `prod` profile; priority keys are
  internal, putting system work ahead of agent work. Neither is a contract
  field. Both order tasks per partition, so they are approximate at low
  volume.
- **ADR-10 Claim-check for all large payloads.** 2MB history limit as a
  design forcing-function; `ArtifactRef{kind, uri, sha256}` everywhere.
  *Diff claim-check + the 2MB mechanism built 2026-11-20 (E-92):*
  `get_task_diff` returns `sdlc.vcs.models.CodeArtifact` — the full patch
  stored under `kind: "diff"`, consumers read it back through the bounded
  `artifacts/read.py::load_diff` — and the limit is enforced, not
  conventional: `sdlc.converter.sdlc_data_converter` refuses to serialize
  any payload ≥ `MAX_PAYLOAD_BYTES` (2MB) at the one chokepoint on every
  client and worker, decode untouched (spec
  `docs/superpowers/specs/2026-11-19-fr702-claim-check-diffs-design.md`).
  *Still open:* proposer prompts stay guarded, not claim-checked (007's 1 MiB
  `ProposerPayloadTooLarge`); aggregate parallel-request overflow and
  in-activity agents.
- **ADR-11 Deterministic DAG, deliberately — contra the "Bitter Lesson."**
  Current practice argues orchestration should live in prompts/skills so
  architectures improve with each model release. We adopt that *within*
  stages (agent behavior, registry config, prompts) and reject it *between*
  stages: an SDLC needs auditability, gates that cannot be reasoned around,
  and reproducible re-runs — properties only a fixed, deterministic DAG
  provides. *Trade-off:* pipeline shape changes require code + versioning
  discipline; accepted as the price of governance.
- **ADR-12 Contract-first validation with clean-context validators.**
  Validation Contracts freeze "done" before implementation; validators never
  see the worker's narrative or session. Correctness is measured against
  requirements, not implementation bias — the structural complement to
  ADR-6's cross-harness rule. *Trade-off:* planning gets heavier; contracts
  can be wrong — which is exactly what the plan gate reviews.
  *Amended 2026-10-11 (plan, not built):* clean context means no view of
  the worker's session or narrative; read-only access to the worktree is
  allowed. Contracts stop relying on the plan gate alone to be right: code
  dry-runs every contract command before implementation starts.
- **ADR-13 Serial-by-default implementation; context by reference.**
  Worktrees prevent file collisions, not design divergence, so
  implementation defaults to serial with declared-overlap serialization in
  wave mode; agent context is handles + scoped extracts with per-role
  budgets, and sessions are resume-bounded (fresh session + structured
  handoff past the ceiling — compaction is failure). The ceiling is
  *measured*: `input_tokens > fraction × context_window` (from the harness
  result JSON), with `max_session_resumes` as a hard fallback — not a blind
  resume count. *Trade-off:* lower throughput per run and stricter
  prompt-assembly plumbing, in exchange for design consistency and sustained
  reasoning quality over long runs.
- **ADR-14 Integration by running branch.** Worktrees isolate but do not
  compose; a `sdlc/<run_id>/integration` branch accumulates completed task
  work, tasks branch from its head, and merge back on QA pass. The merge PR
  is `integration → base` (resolves the old OQ-2). Validator diffs anchor to
  the branch point; a wave-mode merge conflict is a falsified `overlaps`
  declaration → serialize or escalate. *Trade-off:* integration fixes
  visibility, not divergence (still serial-by-default's job); adds a
  merge-back activity and run-scoped worktree paths.
- **ADR-15 Toolchain adapters for language-agnostic evaluation.** Generated
  projects are not one language, so the stage-11/12 quality activities
  (`run_test_suite`, `run_lint`, `security_scan`, `measure_coverage`) cannot
  hardcode one toolchain. A `ToolchainAdapter` registry (`TOOLCHAINS`, beside
  `HARNESSES`) resolves **by marker file in the produced repo**
  (`pyproject.toml`/`package.json`/`go.mod`/`Cargo.toml` — the built artifact
  decides, not the Architect's stated stack) and normalises
  `build()/test()/lint()/coverage()` into the existing `TestReport`. Two format
  invariants keep the deterministic gate language-agnostic and *unchanged*:
  canonical coverage is **Cobertura XML** (each adapter translates into it;
  `measure_coverage` already reads `coverage.xml`), and the absolute security
  floor is **semgrep → SARIF** (one multi-language tool, so `security_no_critical`
  / SC-5 stays a single check, not per-language sprawl). This is the exact
  shape of ADR-2/3's harness adapter, applied to the evaluation toolchain:
  adding a language is adding an adapter, never a fork. Rollout is incremental
  — one reference adapter (Python) proves the seam end-to-end; further languages
  are added on demand as the benchmark corpus needs them (ROADMAP §9.8,
  E-30/E-30a-c). *Trade-off:* a new abstraction and registry to maintain, and a
  per-language translation shim, in exchange for a grade that holds across every
  language the factory can emit. **New scope** vs a Python-only pipeline —
  likely a PRD line for the multi-language capability, not only this ADR.
  *2026-08-08 (E-41a–d):* the adapter gains its first pure per-language
  **parser** member, `function_spans`, beside its command strings. It runs no
  subprocess and touches no filesystem, so ADR-15's purity rule holds; it is
  the same kind of member as `classify_test_exit` — a per-language
  interpretation rather than a command. Framework fingerprints and
  misconfiguration rules deliberately do **not** live here: one language
  serves many frameworks.
- **ADR-16 Harness sessions as first-class, claim-checked artifacts.**
  Every harness run emits a canonical `HarnessSession` — a normalised
  transcript (tool-calls, file reads/writes, commands + exit status, model
  turns) — as `session_ref: ArtifactRef{kind: harness_session}` on
  `HarnessRunResult` (§4). Normalising the transcript is the **harness
  adapter's** responsibility, beside the resume-handle it already owns
  (`claude --resume` / `opencode -s`) — same registry and pattern as the
  toolchain adapter (ADR-15). Because capture is **always-on**, three
  properties are hot-path invariants, not options: claim-check is
  unconditional (transcripts are large, never touch workflow state — the
  second reason FR-702 must close, beside diffs); the memory scrub
  (`pre_retain`) runs over the session **before** storage, **fail-closed**
  like the SC-5 security floor (an injected credential in an always-stored
  transcript is a leak by default); and retention follows a decided policy —
  full transcript on fail / benchmark / any run with >0 fix-loop attempts, a
  structured `SessionDigest` (§4.3 waste aggregates + decision-skeleton,
  computed pre-truncation and always kept) on clean-green runs, never a blind
  byte-truncation; scrub runs fail-closed **before** the full-vs-digest
  branch, so a scrub failure stores nothing either way (full-transcript TTL
  is the one open sub-point, OQ-B7). The session is the concrete **P5 trajectory
  seam** (§10): most of what `events.jsonl`/`report.html` render and the
  extraction point for trajectory eval + small-model distillation. Consumers
  are the offline benchmark/anti-cheat, the opt-in `deep_review` lens
  (ADR-6, E-39), trajectory harvesting, and retro distillation into memory —
  **never** the default clean-context reviewer (ADR-6). *Trade-off:* a
  storage + scrub cost on every run, in exchange for making agent behaviour
  (not just its output diff) a first-class, measurable signal. **New scope.**
- **ADR-17** Containment as a declared harness capability — a `CodingHarness`
  declares which layers it can enforce (`native` / `hook`); the policy is one
  versioned asset (`policy/containment.yaml`) compiled per adapter. Native
  config is the **inner** layer and the hook the outer one, which is
  structural rather than conventional: a hook's `allow` cannot bypass a
  `permissions.deny` rule (verified against claude 2.1.219). Because a native
  denial is **not** structurally reported (`permission_denials` is empty for
  it) while a hook denial is, `layer:` declares a rule's *minimum* capability
  and each adapter enforces at every layer it has. Total absence of layers
  fails closed (cursor); partial coverage is recorded in `ContainmentReport`,
  never silent; `strict` promotes partial coverage to a refusal. The hook
  (`python -m sdlc.harness.hook`) is its own import-light module — it runs
  once per tool call and must not import Temporal/pydantic_ai — and receives
  the policy path explicitly (`--policy`), because its cwd is the task
  worktree (a temp dir) where repo-root discovery would fail. **Adapter
  reality (unequal mechanisms):** claude compiles to `permissions.deny` +
  `hooks.PreToolUse` (full, observable); opencode (1.18.4) has no config flag
  and no config env var, so its native deny is written into the worktree's
  own `opencode.json` — self-protecting via the `edit` deny the same
  compilation emits for agent-config paths; cursor surfaces neither and fails
  closed. **This is a fence, not a sandbox:** egress denial is tool-level only
  (a socket opened inside an allowed `Bash` call is invisible); the
  OS-user/container tier is E-21.
- **ADR-18** Triage precedes capability modelling — a repository that does not
  build, or whose structure is not discernible, is **not** capability-mapped;
  the factory reports the precondition as unmet (FR-903) instead of emitting a
  low-confidence model. The forcing case is the repository class the assessment
  product exists for: the EDCR methodology is enterprise-brownfield machinery
  (BIAN / TM Forum / ACORD / HL7 blueprints), and against a three-week-old
  vibe-coded repo its ≥90% file→capability coverage has nothing to map to,
  every QA composite degenerates to `unknown`, and per-capability STRIDE
  reasoning is paid for over structure that does not exist. So Tier 0 triage
  (FR-900) is a distinct, cheaper, deterministic tier that **gates** Tier 2
  (FR-910) rather than a first pass of it. *Trade-off:* two artifact families
  and two workflows instead of one, in exchange for never shipping a
  confident-looking capability model derived from absent structure — a wrong
  answer here is not a weaker audit, it is a misleading one. **New scope.**
- **ADR-19** Deployment targets and product-analytics sources are **adapters,
  not substrate** — resolved from configuration exactly as toolchains are
  (ADR-15), with one reference adapter each and no hosting, feature-flagging,
  or analytics implementation of our own (NG7). This is what keeps the
  product-outcome loop (FR-1100) an adjacent capability rather than a second
  product: what remains after the substrate is excluded is a frozen contract, a
  traceability check, a durable timer, and a gate — all mechanisms this system
  already has. *Trade-off:* the factory's verdict depends on a metric read from
  a system it does not control, which is FR-914's grounding problem outside our
  trust boundary and is recorded unresolved as **OQ-9**. **New scope.**
- **ADR-20** Pre-registration reuses contract-freeze semantics — an
  experiment's decision rule is frozen and hashed at the hypothesis gate
  precisely as `ValidationContract` freezes at planning (FR-803), and a
  post-hoc change is a new audited gate round retaining both versions, never a
  silent rewrite. One freeze mechanism, one audit shape, and the property that
  carries the value (the rule cannot be edited once the data is visible) is
  inherited rather than reinvented. *Trade-off:* rigidity is the point — an
  owner who genuinely learns something mid-window must pay an audited round to
  act on it, which is the cost of the guarantee. **New scope.**

  *Extended 2026-07-25 (E-17):* the same hook carries approval, not only
  denial. claude's `permissionDecision: "defer"` suspends the call and ends
  the print-mode run, so the durable wait lives in the workflow's existing
  gate rather than in an activity awaiting a signal. `defer` is print-mode
  only and **solo-only** — a defer emitted for a batched call is discarded
  and the call falls through to `acceptEdits` — so the hook counts sibling
  tool_use blocks and denies when it cannot guarantee a solo defer.
  Degradation is always toward deny.

- **ADR-21 The agent board is a durable projection, never a second source of
  truth.** Typed stage artifacts (`ClarifiedRequirements`, `ArchitectureSpec`,
  `ImplementationPlan`, `DevTask[]`) previously existed only in Temporal
  history, so "what design did run X propose?" required a replay and nothing
  could carry a *status*. The board makes them addressable: immutable bodies in
  the claim-check store, a mutable graph in SQLite, versioned per project with
  lineage across runs. Agents may move task status; the workflow alone writes
  `authoritative_status`. **That split is the whole design.** Statistics,
  scoring, and any human reading "what happened" consume
  `authoritative_status` only, so an agent that crashes mid-claim,
  double-claims, or reports optimistically corrupts the live view and nothing
  else — Temporal history still reconstructs the run, preserving §12's
  auditability invariant. Divergence between the two columns is itself a
  surfaced signal. Storage splits on the mutable/immutable line because they
  have different needs: bodies want content addressing (sha256, already built
  for ADR-16), state wants transactions. SQLite supplies serialization from the
  standard library — `BEGIN IMMEDIATE` plus a `row_version` compare-and-swap is
  what makes two agents racing for one task yield one winner and one `409`.
  *Rejected:* a git-backed board in the target repo (most reviewable, but status
  churn becomes merge conflicts and every claim is a commit) and extending
  Hindsight (already project-scoped, but a semantic recall system has no state
  machine and no compare-and-swap). *Trade-off:* one SQLite file is correct for
  a single worker container and must become Postgres before a second one — the
  same threshold at which `server start-dev` has to go. **New scope.**

  *Idempotency is a load-bearing requirement, not a nicety.* Temporal executes
  activities at least once: an activity that commits and then loses its worker
  before reporting completion is re-run. Board writes must therefore absorb
  re-execution — a repeated terminal transition is a no-op returning the
  current row, not an `InvalidTransition`, because the latter fails identically
  on every retry and turns a transient worker blip into a permanently failed
  run.

  *Deferred, deliberately:* replacing the deterministic pipeline with an LLM
  scheduler that reads the board and dispatches. Externalizing state is what
  makes dynamic task graphs, resume, and re-entry possible, and Temporal can
  read the board and dispatch without surrendering replay. Building the
  orchestrator on top later means it can be *measured* against the workflow
  rather than adopted on faith; adopting it now would trade replay,
  gate semantics, and benchmark signal-to-noise for flexibility already
  obtained.

- **ADR-22 A deterministic workflow of bounded ReAct agents** *(decided
  2026-10-11 from the plan; not built)*. Workflow outside, agents inside:
  the orchestrator owns order, retries, budgets and gates, and no model
  decides what runs next. Inside one role step an agent may loop over
  read-only tools up to its step budget, then must return structured
  output. Of the common agentic patterns the system uses custom logic as
  its backbone plus sequential, parallel, bounded loop, review-and-critique,
  iterative refinement, ReAct inside roles and human-in-the-loop;
  **coordinator and swarm are excluded on purpose** — no LLM picks the next
  agent, and agents exchange only typed evidence, so judges stay
  independent. *Rejected:* one autonomous agent running the pipeline —
  harder to measure, and the workflow, gates and prompt-gate already give
  the skeleton. *Trade-off:* predictability over flexibility; more tool
  calls, tokens and latency per role, held by per-role budgets.
  *Amended 2026-11-11 (owner intent, `docs/intent/2026-11-11-swarm-mode-and-poc-finish.md`; not built):*
  the exclusion of coordinator and swarm holds **inside the chain** and is
  lifted for a **second mode** that sits beside it. In swarm mode
  goal-driven agents pull work from a shared board and no workflow fixes
  the order; it is its own mode, not a node type in the pipeline graph.
  Both modes share one trust layer: deterministic checks decide, a human
  decides risky things, and judges stay independent of the roles they
  judge (AP-1.0 applies to swarm too). Every model and tool call stays a
  Temporal activity (ADR-23). The mode is admitted to be *measured*, as
  ADR-21's note on the orchestrator anticipated: swarm and chain run on
  one commit and the same cases, about 6-7 runs per arm, before either
  wins by assertion. *Still open (settled in the swarm spec, not here):*
  stop or raise a gate when checks cannot decide; which actions are risky
  and where that is enforced on a harness with no hook layer; whether the
  agent board (E-78, ADR-21) is the coordination surface. *Trade-off:*
  flexibility the chain gave up for predictability, bought back in one
  place and kept out of the chain's replay and benchmark signal.
- **ADR-23 Kroker owns the role contract; the AI SDK is an adapter**
  *(decided 2026-10-11 from the plan; not built)*. A `RoleRunner` port sits
  between roles and the SDK, as `CodingHarness` already sits between tasks
  and the CLIs. Validators and verdicts run in Kroker code after the SDK
  returns, and a failed check resumes the same conversation with the error;
  SDK hooks stay an implementation detail of their adapter. Every model and
  tool call remains a Temporal activity. `RoleSpec` names the SDK beside
  the model. *Trade-off:* a port to maintain with one adapter behind it; a
  second SDK is added only for a stated reason, since each brings its own
  replay tests and durability bugs.
- **ADR-24 Evidence before verdict; code computes the verdict** *(decided
  2026-10-11 from the plan; not built)*. Every output schema lists evidence
  fields before status fields, judges run with thinking on, and no stage
  passes on a model's say-so: `approve`, `tests_passed`, `plan_valid` and
  their kin are pure, unit-tested functions over typed evidence. *Trade-off:*
  a stricter reviewer may block too much, so false-block rate is tracked on
  a seeded-mutation set and the human waiver path stays. The north-star
  metric becomes reviewer–oracle agreement beside task pass rate. Every
  prompt or model change ships with a before/after on prompt-gate or the
  benchmark, one variable at a time, behind a per-role flag.
  *Landed 2026-11-15 (FR-301):* the `plan_valid` half is built —
  `sdlc/validators/verdicts.py`, the evidence schemas' first consumer,
  computes the verdict over the FR-205 checks, and the plan gate's SOFT
  auto-approve conjunct requires it (`calibration/decision.py`, where the
  verdict is a required parameter with no default). `approve`/`tests_passed`
  (reviewer/QA) remain AP-3; architect validators remain AP-4.4.
- **ADR-25 One merged fix loop per dev task** *(decided 2026-11-11,
  ratifying shipped behaviour; amends FR-105 and supersedes the two-loop
  design of SDLC-spec v2 §1)*. Spec v2 prescribed two repair loops — a
  Developer loop (default 2) for review/analyze failures resuming the same
  harness session, and a dedicated Test-Error-Resolver loop (default 3) for
  QA failures. Shipped reality is one loop inside the code stage: every
  failure signal of an attempt (deterministic test results, clean-context
  QA findings, review/adversary blocking findings) folds into one `issues`
  list that the task's own harness role repairs — a single doer already
  holds the worktree and the session context a second role would have to
  rebuild; the "Resolver" was never a separate role. Session resume is
  conditional (stack match, context ceiling, the FR-802 resume cap), not
  unconditional: a wrong-stack or near-ceiling session resumed is cost
  without benefit. The test-drift backstop escalates directly, spending no
  attempts — a fenced session cannot honestly restore what it broke. One
  knob (`max_fix_attempts`, default 2) and one escalation path (`task:{id}`
  human gate, revise bounded by `max_gate_rounds`) instead of two of each.
  Analyze findings never re-enter repair: analysis runs once over the
  integrated diff, and its untraced criteria surface as the advisory
  traceability check at merge (FR-106), where a human overrides or the run
  ends `rejected:merge:advisory` — a post-integration repair wave would
  re-open tasks the DAG deliberately closes at the gate. *Rejected:* two
  loops with separate budgets — it re-implements a distinction the loop's
  signals already collapse; which trigger fired is not observable in the
  outcome, only in the prompt. *Trade-off:* per-trigger budgets are lost;
  the knob is per-run config, and the benchmark's per-task `fix_attempts`
  records (BENCHMARK.md §4.3) are the instrument for revisiting the number.
- **ADR-26 A control-plane store holds what has no run to live in**
  *(decided 2026-11-22 from the v13 console design,
  `docs/reference/kroker-ui-spec-v13.md`; not built; amends FR-604)*. The
  v13 console needs durable objects that belong to no workflow: the company,
  projects, members and their roles, the per-project "Who decides" table,
  chat threads and their messages and cards, automations, integration
  connections and per-project bindings, agent-access grants, per-user MCP
  tokens, and small per-user state (pins, theme). These live in one
  **control-plane store, Postgres**, behind a `control_plane/` service in
  `src/sdlc/` with its own API; no interface owns a database. The split is
  the same as ADR-21's: **run state stays in Temporal** (runs, pending
  decisions, `GateDecision`s and who made them), artifacts stay in the
  claim-check store, memory in Hindsight, graphs content-addressed under
  `graphs/<sha>.yaml`, agent configuration in `agents/<role>/` files. The
  control plane references a run by workflow id and a decision by its
  pending key; it never copies their state. Answering a decision is always a
  Temporal signal, so "first answer wins" is decided by the workflow, and a
  chat's decision card is a reference that renders the workflow's answer.
  Every row carries `company_id` from the first migration, so FR-1001 later
  becomes a placement change (schema or database per tenant), not a data
  migration. **FR-604 is narrowed, not dropped:** surfaces stay stateless
  shells over Temporal for run state, and over the control-plane API for
  everything else. *Rejected:* YAML files in the repository, as
  `schedules/` does (no safe concurrent writes from many people, and a chat
  message is not a file); a Temporal entity workflow per chat or project
  (history grows without bound, listing across entities needs visibility
  queries that cannot sort or page by project, and continue-as-new would
  carry every message forward); extending the board's SQLite (ADR-21 scopes
  it to one project's task graph, and a single file is not a multi-user
  service). *Trade-off:* a second stateful system to migrate, back up and
  restore; on-prem packaging (FR-1006) ships it as one more container.

### P7 architecture (accepted at gate 1)

ADR-27…ADR-36 and the 2026-11-24 amendment to ADR-9 were drafted in P7's
phase 1 and **accepted by the owner at gate 1 on 2026-11-24**
(`docs/roadmap/p7-delivery.md`). They are targets: nothing in them is built,
and each stays marked *not built* until it lands. The architecture they
record is `.specify/assessments/production-console/concept.md` (decisions
D1–D18, cited per ADR); the open questions they name were answered before
gate 1 (`.specify/assessments/production-console/open-questions.md`).

- **ADR-27 API-first contract; Django + django-modern-rest for the HTTP layer
  of both planes** *(accepted 2026-11-24 at P7 gate 1; not built; replaces the
  FastAPI rows of ARCHITECTURE §13; concept D2, D3, D4, D11, §11, §12)*.
  Every HTTP surface and every agent-gateway tool is written first as a
  contract in `api/`: OpenAPI 3.1 per plane (`control-plane`, `data-plane`,
  `ingest`) and one JSON Schema per MCP tool. Pydantic DTOs
  (`datamodel-code-generator`) and the TypeScript client (`openapi-typescript`
  + `openapi-fetch`) and MSW mocks are generated from it and committed. CI
  holds the contract: redocly lint with Kroker's rules, `oasdiff` against
  `main` (no breaking change inside a major version), the server-emitted
  OpenAPI equal to the contract, codegen drift, schemathesis against a live
  server. Conventions: `/api/v1` and `/data/v1`, prefixed opaque ids, RFC
  9457 problem responses with a stable `code`, cursor pagination,
  `Idempotency-Key` on starts, `ETag`/`If-Match` on editable configuration,
  `x-kroker-permission` on every operation, `x-kroker-capability` on
  Enterprise ones, open enums. The HTTP services (`kroker_server`,
  `kroker_gateway`) run Django with **django-modern-rest pinned to an exact
  version** on uvicorn; controllers stay thin and call services. Django
  lives only there: `sdlc` never imports it, and `sdlc.contracts` holds the
  pure pydantic models the planes share with workflows. **One code path:**
  the SPA, the chat assistant, the operator MCP and the CLI all act through
  the public API as the acting principal; the `operator/tools.py` verb
  bridge stops being a write path. The FastAPI app is deleted once its
  routes are ported; nothing new is written on it. *Rejected:* FastAPI
  (owner); Django Ninja (stable, but does not validate responses as
  strictly); DRF (serializer layer duplicates the DTOs); code-first with the
  spec emitted from code (the frontend and tests would wait for the
  backend); an LLM keeping code and spec in sync. *Trade-off:* the library
  is alpha (0.17, breaking minors monthly), held by the exact pin, an
  upgrade as its own change, and schemathesis catching behaviour drift; the
  contract is written before anything runs, so a wrong contract costs a
  change request in three tracks.
- **ADR-28 Control plane and data plane, three channels, content classes**
  *(accepted 2026-11-24 at P7 gate 1; not built; extends ADR-26; concept D1,
  D9, D10, §6.1–§6.3, §9, §15)*. Kroker is two planes. The **control plane**
  holds who, what and where: companies, projects, members and roles, "Who
  decides", chat, automations, connection metadata, secret *references*,
  definitions and live pointers, agent connections, audit, the public API
  and Temporal's server. The **data plane** holds the customer's content and
  execution: repositories and sandboxes, artifacts, memory, Brain, the
  board, harness session events, secret values, every worker, the
  data-plane gateway, the agent gateway and the Lab. Exactly three channels
  join them: **(A)** control → data only through Temporal (start, signal,
  query; workers long-poll), **(B)** data → control only through the
  outbound ingest API with a plane credential, **(C)** browser → data plane
  for content, with a short-lived token the control plane mints. Content
  classes decide placement: **A** customer content (code, diffs, artifacts,
  prompts, memory, session events, secret values) only in the data plane;
  **B** work metadata people write (titles, chat) in the control plane,
  encrypted in hybrid with a customer-held key and decoded in the browser
  through a codec endpoint on the data-plane gateway (**P7-OQ-H1**, owner
  2026-11-24), so every class-B field carries `x-kroker-content-class: B`
  in the contract from the start; **C** configuration and **D**
  identity and audit in the control plane. Stores: Postgres for the control
  DB, the data DB, Temporal (advanced visibility) and Hindsight;
  S3-compatible object storage (MinIO self-hosted) for artifacts, Brain
  bodies and Temporal payload offload; SQLite and local disk leave
  production, and the board moves to Postgres as ADR-21's trade-off
  foresaw. Secrets live behind a `SecretsBackend` in the data plane
  (Community: envelope-encrypted in the data DB; Enterprise: Vault, KMS);
  the control plane never stores a value. Enforcement: import-linter
  forbids control-plane packages from importing artifact, memory, board and
  harness modules; a schema test finds no class-A column in the control
  DB; the data-plane contract holds every content route and the
  control-plane contract none. *Rejected:* one flat service (hybrid becomes
  a rewrite); the control plane calling into the customer network (needs
  inbound access); keeping SQLite and local stores behind a volume (no
  second host, no restore drill); secrets in the control DB. *Trade-off:*
  two deployables and a token exchange where one service would do for a
  single install; the split is paid for now so hybrid (M10) is a deployment
  change, not a data migration.
- **ADR-29 Sandbox per code task, no worker affinity; sandbox tiers**
  *(accepted 2026-11-24 at P7 gate 1; tiers partly built since 027 T205; supersedes AP-2.6;
  implements ARCHITECTURE §10's container tier; concept D8, §14.1, §14.5)*.
  Every code task runs in its own sandbox, addressed by a deterministic id.
  The harness activity creates it if absent, attaches if present, and
  re-creates it from the task's last **checkpoint branch** (pushed to the
  git remote) and **session snapshot** (object store) if its host is gone.
  No activity needs a particular worker, so worker-specific queues are not
  needed, and a restart under the same workflow id reuses deterministic
  branch names instead of leaving stale ones. The harness worker becomes a
  launcher; CLIs, toolchains and the worktree live in the sandbox image with
  the containment hook layer (ADR-17). One `SandboxRuntime` protocol serves
  tiers: `script` (Monty, in-process, no OS access: code-mode tool
  orchestration and small agent scripts), `container` (rootless with gVisor
  where present, otherwise rootless with seccomp: harness CLIs, builds,
  tests, verification), `container-nested` (Sysbox: Docker inside),
  `microvm` (Kata or Firecracker: Lab evaluation, hardened repository
  profile where KVM exists), and `process` for development and tests only.
  Every OS tier gets egress only through an allowlisting proxy, only its
  task's secrets, a read-only root, no capabilities and cgroup limits;
  evaluation sandboxes also get no network, fresh state and no scoring
  inside. A `remote` adapter (E2B, Daytona) is allowed self-hosted at the
  customer and never the default. **Measured (P7-OQ-5, 2026-11-24):** on the
  five round-026 branches `runsc` cost 1.15× `runc` on install + test (worst
  1.19×) with identical test results, so **gVisor is the Community default**
  for the `container` tier and rootless + seccomp the fallback; Kata on QEMU
  cost 1.28× plus its VM start. The corpus is small Python only; re-measure
  on the first heavy one. *Rejected:* worker-specific task queues
  (AP-2.6: affinity, and a lost host loses the task); a shared session
  volume across hosts; one technology for all three jobs. *Trade-off:* an
  image to build and a runtime to operate per host; gVisor slows I/O-heavy
  work, which the measurement prices before it becomes the default.
- **ADR-30 OIDC identity; every surface acts through the public API as a
  principal** *(accepted 2026-11-24 at P7 gate 1; not built; absorbs the
  E-94 design; retires the operator verb bridge as a write path; concept
  D4, D5, §10.1–§10.3, §10.5)*. People sign in by **OIDC
  authorization-code with PKCE**, performed by the API as backend for
  frontend; the browser holds an `HttpOnly`, `Secure`, `SameSite=Lax`
  session cookie and a CSRF token, never a token in JavaScript. A first-run
  bootstrap creates the Owner from a one-time install link. Machines act
  for people with **personal access tokens** (hashed, scoped, expiring,
  revocable): the CLI and MCP clients in P7, OAuth 2.1 for remote MCP in
  P8. The chat assistant has no standing write permission: a card's confirm
  runs the action as the person who confirmed it. Authorization is
  permission strings (`work.start`, `decision.answer`, `pipeline.publish`…)
  mapped from per-project roles in one reviewed table; every contract
  operation declares its permission and a generated test walks operation ×
  role. Answering a decision requires the role "Who decides" maps for that
  kind in the run's project; the workflow still decides first answer wins
  (ADR-26). Every query is project-scoped through the principal's
  memberships. Planes trust each other by credential: a data-plane token
  (mTLS in hybrid) on ingest, a minutes-long JWT verified against the API's
  JWKS on the gateway, mTLS to Temporal in `prod`. The gateway reads the key
  set through ingest (`lookups_getJwks`), the only road from the data plane to
  the control plane (CR-P3-02 a). **Decided (owner
  2026-11-24):** installs without an IdP use Keycloak from an optional `idp`
  compose profile (**P7-OQ-3**); the CLI always goes through the API, and
  the compose `dev` profile signs in a dev principal for local use
  (**P7-OQ-7**). Roles (**P7-OQ-4**): seven fixed Community roles — Owner,
  Tech lead, Product owner, Developer, Designer, QA, Viewer — as an open
  enum, custom roles in `ee/`. They are implemented by a small core module,
  not a third-party library: a `Membership(user, project, role)` model, the
  `ROLE_PERMISSIONS` table, an auth backend implementing `ahas_perm(user,
  perm, obj=project)` on Django 5.2's async backends, and a project-scoped
  manager that refuses unscoped queries, all behind the `AccessControl`
  extension point (PyCasbin's RBAC with domains is the first candidate for
  `ee/` custom roles). Compared and rejected: django-guardian (a row per
  permission per object, no roles), django-role-permissions (global roles),
  django-rules (sync, quiet), OpenFGA / SpiceDB (another service). *Rejected:* our
  own password store; JWTs in browser storage; a verb bridge per surface
  (each surface re-implements authorization and audit). *Trade-off:* an IdP
  becomes an install prerequisite (or a bundled one to operate), and every
  internal surface pays an HTTP hop it skipped before.
- **ADR-31 The run read model is Temporal visibility; real-time is event
  hints** *(accepted 2026-11-24 at P7 gate 1; not built; retires the E-10
  fleet poller; concept D6, D7, §13)*. Every Kroker workflow upserts custom
  search attributes on Temporal advanced visibility (Postgres):
  `KrokerCompanyId`, `KrokerProjectId`, `KrokerSource`,
  `KrokerExternalRef`, `KrokerGraphSha`, `KrokerArm`, `KrokerOutcome`,
  `KrokerPendingKinds`, `KrokerStage`, `KrokerTitle`, `KrokerMode`, and for
  swarms `KrokerCriteriaVerified` and `KrokerClaimsUsed`. Work lists,
  "For me" and badge counters are visibility list and count queries; card
  detail comes from the run's own query. Visibility is eventually
  consistent and the UI says so by reflecting the user's own writes
  optimistically. Real-time is **hints, not state**: a `publish_event`
  activity posts ids, kinds and a sequence number to ingest; ingest writes
  a short-lived hint row and `NOTIFY`s; every API replica's `LISTEN` feeds
  SSE on `/api/v1/events`, with `Last-Event-ID` resume; clients refetch.
  Live harness content is class A and streams from the data-plane gateway,
  not through hints. Adding the attributes and the activity are workflow
  changes under the replay rules (patch-gated, replay corpus in CI).
  *Rejected:* a run-index table projected from events (copies run state
  against ADR-26, needs reconciliation, puts class-B data in two places); a
  WebSocket hub carrying authoritative state; Redis in P7. *Trade-off:*
  list filters are bounded by visibility's attribute limits and lack of
  joins (fallback: fold the two Int attributes into one Keyword; later a
  derived, rebuildable metrics store, never a source of truth).
  `KrokerTitle` and title search are self-hosted only: search attributes
  are not encrypted, so in hybrid the title lives in the encrypted memo
  (P7-OQ-H1).
- **ADR-32 Trust zones; agent sessions are principals; the agent gateway is
  the only way in for agents** *(accepted 2026-11-24 at P7 gate 1; not built;
  extends ADR-21's advisory/authoritative split to every agent-written
  object; concept D13, D14, §6.4, §8.3, §10.4)*. Inside the data plane an
  **agent zone** (Brain, claims, leases, evidence, advisory status,
  sandboxes and their branches, experiment code, drafts) is separated from
  a **system zone** (verdicts, verified status, gate outcomes, the Lab
  registry and its transitions, case sets, the hidden set, lab rules). The
  split is physical: separate tables with DB roles `kroker_agent` and
  `kroker_system` (the agent role has no write grant on system tables),
  separate buckets, separate task queues and credentials. **No agent
  principal writes the system zone, by the absence of a tool, not by a
  filter.** There are three principal kinds — person, Kroker (system),
  agent session — and every claim, evidence, Brain edit, experiment and
  decision row records one; an agent session also records its locked role
  and on-behalf-of (a person or a project) and never exceeds it (the
  intersection of the role's tools with that principal's permissions or
  the project's agent-access grants). Every agent, Kroker's own harness and
  swarm sessions included, reaches Kroker only through the **agent gateway**
  (MCP, data plane): one role per session, tools from the role table
  generated from `api/agent-gateway/`, quotas per session, experiment,
  swarm and day that answer "wait" rather than fail, a read log of every
  Brain document version read, an injection filter that quarantines and
  never auto-releases, and risky-action escalation that opens a decision
  and denies by default. Decision endpoints accept person principals only;
  an agent's "approve" is a proposal. ADR-6 extends to sessions: a reviewer
  or auditor may not judge its own session's work or work by the same model
  family. The operator MCP stays separate: it acts as a person through the
  public API (ADR-30); the agent gateway acts as an agent session; they
  share no token. A CI test proves no tool in `roles.yaml` maps to a
  system-zone write. *Rejected:* trusting agents to respect rules; a
  content classifier that refuses "scores" in text (bypassable, false
  refusals); internal agents calling stores directly; external agents on
  the operator MCP. *Trade-off:* every agent call pays a gateway hop and a
  token, and Kroker's existing harness sessions move behind it.
- **ADR-33 Company Brain: versioned documents with per-edit revert;
  Hindsight is recall built from it** *(accepted 2026-11-24 at P7 gate 1;
  not built; amends FR-401's memory surface; concept D15, §8.3, §9)*. The
  shared workspace agents and people write is a data-plane **Company Brain**
  service in the agent zone: spaces with per-role permissions (settings
  mirrored from control-plane configuration), markdown documents with
  versions, diffs and a 3-way merge for concurrent edits (a real conflict
  yields two revertible versions), revert of one edit or of everything one
  session wrote, quarantine from the gateway's injection filter, write
  quotas per session and day. Rows live in the data DB; bodies are
  content-addressed in the object store, so near-identical versions cost
  their differences; unreferenced versions compact, and versions a run's
  read log references never do. Reverting a version reopens the tasks whose
  evidence read it (ADR-32's read log). Protected spaces revert only through
  a person's decision. Brain is never where scores or verdicts live, and
  nothing reads one from it. Hindsight stays, as recall built from Brain by
  a `kroker-memory` ingestion. **Decided (OQ-11, owner 2026-11-24):** banks
  stay per repository; a project's recall is the union of its repositories'
  banks, and the API exposes recall by project, so the choice stays behind
  it. Q3's measurement of memory benefit must close before the Recall
  screen is integrated, not before gate 1. *Rejected:* Hindsight as the shared
  workspace (semantic recall has no versions or revert); git as the store
  (every edit a commit, conflicts as merge failures); a wiki product
  (another system outside the zones and the read log). *Trade-off:* a new
  stateful service with growth to bound (quotas, compaction) and an
  injection surface to police.
- **ADR-34 Swarm is its own workflow family, with leases, system-zone
  verdicts and the chain's merge gate** *(accepted 2026-11-24 at P7 gate 1;
  not built; implements the ADR-22 amendment of 2026-11-11 and revives the
  parked swarm spec; concept D16, §14.2, §18.4)*. `SwarmWorkflow` owns the
  goal, the criteria, the roster, the bounds (budget, claims, wall-clock)
  and every verdict; it sits beside `GraphWorkflow` and leaves chain
  replay, memo keys and benchmark records untouched. Each roster member is
  an `AgentSessionWorkflow` child: claim through the gateway, run its role
  (an LLM activity, or a harness in a sandbox for code), post evidence,
  wait; it holds a gateway token for its locked role, so internal agents
  obey the same tools and quotas as external ones; continue-as-new bounds
  its history. External sessions run outside Kroker; their claims and
  evidence arrive as signals from the gateway, and their code lands on
  their own branch, verified in a Kroker sandbox. Claims carry **leases**
  that a workflow timer expires; optimistic concurrency on the board picks
  one winner. **Verification is a system activity**: deterministic checks
  in a sandbox write the verdict row. This settles ADR-22's open items:
  when no check can decide, the workflow opens `swarm.checks_undecided` for
  the role "Who decides" names; risky actions from any harness open
  `agent.risky_action` through the gateway and an unanswered one is denied;
  the agent board (ADR-21) is the coordination surface. A rejection caused
  by a Brain version is reported with that version and its author. All
  criteria verified leads to the chain's merge gate with the same required
  checks and absolute floor; a reached bound ends in a named terminal
  status; a new roster starts in shadow, recording verdicts without
  reaching merge. Swarms run on `kroker-orchestrator` (ADR-9 amendment).
  **Decided (P7-OQ-10, owner 2026-11-24):** the five swarm roles are gateway
  **permission roles**; a roster entry is a pair (permission role, agent
  definition from the registry), e.g. (builder, `dev`), (reviewer, `qa`), and
  ADR-6's family check runs on the agent definition's model. Fairness
  between projects' swarms uses Temporal fairness keys per project
  (P7-OQ-12, adopted 2026-11-24; ADR-9 amendment) behind the gateway's
  quotas and the swarm's bounds. *Rejected:* a coordinator
  LLM choosing the next agent; swarm as a node type in the graph.
  *Trade-off:* a second workflow family to test and replay, and a mode
  whose benefit over the chain is to be measured (chain vs swarm in
  Metrics), not assumed.
- **ADR-35 Lab: case-set splits, a separate hidden evaluator, only the
  hidden score publishes** *(accepted 2026-11-24 at P7 gate 1; not built;
  extends FR-1507 and FR-1513 and BENCHMARK.md's held-out oracles; concept
  D17, §8.3, §14.3, §18.5)*. The Lab is draft → measure → publish at scale
  for pipeline and agent definitions. Its registry, lifecycle transitions,
  metrics and archive (islands, lineage, parent selection) are system-zone
  rows; agents only write proposals (`lab.propose`, `lab.submit`,
  `lab.compare`, `lab.flag`). Each submission passes anti-gaming gates (AST
  and task-specific semgrep rules; a refusal costs no quota), then the
  **evaluator** on `kroker-eval` runs the dev and validation case sets in a
  `microvm` sandbox holding only the experiment's code and the case
  inputs, with scoring outside the sandbox, then audit heuristics and the
  archive. Finalists a person approves (`lab.finalists`) go to the
  **hidden evaluator** on `kroker-hidden`: fresh variants generated from
  hidden templates with a logged seed, a fresh sandbox, aggregates out. Its
  bucket and credentials are held by nothing else. Only the hidden score
  publishes; a winner becomes a draft definition that still goes through
  the change strip and prompt-gate. Metrics include the validation − hidden
  gap as the Goodhart signal, reported in the DRI digest. **Decided (P7-OQ-9,
  owner 2026-11-24):** the `deveval-*` cases get the hidden tier first; the
  tests track writes their generators. A benchmark without generators stays
  out of the hidden tier. *Rejected:*
  one evaluator that also sees the hidden set; agents writing metrics.
  *Trade-off:* two extra worker processes with their own credentials even
  on a one-node install, KVM for the `microvm` tier, and generators written
  by hand per benchmark.
- **ADR-36 Editions: open core plus source-available `ee/`, extension
  points, capabilities** *(accepted 2026-11-24 at P7 gate 1; not built;
  changes the repository licence once P7-OQ-6 lands; concept D18, §17.1)*.
  One repository and one image set serve both editions. The core is
  everything one team needs end to end; `ee/` (source-available, Kroker
  Enterprise licence) adds identity federation, cross-team governance,
  compliance, money, scale packaging and support. **Safety and quality are
  never paid**: containment, gates, ADR-6, per-task sandboxes, trust zones,
  secret handling, multi-host execution, benchmarks and the Lab's isolation
  are core. `ee/` registers implementations of the core's extension points
  (`IdentityProvider`, `AccessControl`, `DecisionRouter`, `PolicyStore`,
  `BudgetLedger`, `SecretsBackend`, `AuditSink`, `MemoryScope`,
  `MetricsScope`) through entry points; nothing outside `ee/` imports it,
  and CI runs the core suite with `ee/` deleted and publishes that tree as
  a `kroker-foss` mirror. A licence is an offline-signed file (seats,
  projects, expiry) checked at start and daily; on expiry Enterprise
  settings turn read-only after a grace period and running work never
  stops. Operations that belong to Enterprise declare
  `x-kroker-capability` and return `404` when it is off; the SPA renders
  from `GET /api/v1/capabilities`, never from the edition name, and
  Community shows no padlocks. **Decided (P7-OQ-6, owner
  2026-11-24):** the core moves from Apache-2.0 to MIT before the first
  external install, after its legal review; until then it stays
  Apache-2.0. *Rejected:* a private Enterprise package (two release
  trains, drift); edition checks scattered in code. *Trade-off:* the
  extension points must exist in the core before anything uses them, and
  every Enterprise feature carries a capability flag through contract,
  server and UI.
