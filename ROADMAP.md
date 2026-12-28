# Implementation Roadmap — Agentic SDLC Factory

|                           |                                                                                                                                                                                                                                                                                                                                 |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Status                    | Living tracker                                                                                                                                                                                                                                                                                                                  |
| Last verified             | 2026-11-21 (E-51 landed — the `assessment/finish/` package computes FR-918's 14 criteria, the four ABSOLUTE xref domains and seven phase exits, wired inline into `AssessmentWorkflow`; the row stays partial until E-52's c13 evaluates — details in [`docs/roadmap/last-verified-log.md`](docs/roadmap/last-verified-log.md)) |
| Source of truth for scope | `PRD.md`, `ARCHITECTURE.md`, `SDLC-spec.md`                                                                                                                                                                                                                                                                                     |
| Method                    | Every FR / NFR / SC / US / ADR and the 15-stage DAG checked against actual code, not against prior audit claims                                                                                                                                                                                                                 |

**Legend**

- `[x]` — implemented and wired into the live path
- `[ ]` ⚠️ — partial: mechanism exists but incomplete or not fully wired (see note)
- `[ ]` — not started
- `—` — not falsifiable from code alone (needs runtime measurement)
- `AP-n` — Phase _n_ of the agent architecture plan (`docs/roadmap/agent-architecture-plan.md`); `BIP-n` — Phase _n_ of the benchmark improvement plan (`docs/reports/2026-10-06-benchmark-improvement-plan.md`). Two plans number their phases from the same digits, so a bare "Phase n" is not used for either.

> Since the 2026-07-05 audit, the **reviewer stage (ADR-6/FR-204)** and **agent registry (FR-201)** landed (merged `b9455c3`), plus a **coding-harness adapter layer** and **harness observability logging**. Those items are now checked. The audit's `docs/reports/feature-coverage-audit-2026-07-05.md` is superseded by this tracker.

> **2026-10-02 — native zai provider (decision C3 of the 2026-09-30
> forwarding task doc; feature
> `.specify/specs/005-native-zai-provider/`).** The 11 glm proposer roles
> were cut over from `anthropic:glm-5.2` over the Anthropic-compatible
> endpoint to `zai:glm-5.3` on z.ai's native **coding** endpoint, behind a
> base-URL policy in `agents/model_ids.py` applied at every construction
> site. Cost history carries a dated break marker in `BENCHMARK.md`
> (zhipuai fallback 1.103/3.862 → native zai 1.400/4.400 per 1M; research
> budgets tighten 14–27% on the same tokens, not retuned; no re-runs).
> C3 is **landed**.

> **2026-07-16 — ADR-6 correction.** The anti-collusion check was validating `config/agents.yaml`'s `developer` role, which nothing ever ran; `cfg.roles["dev"]` (a second, hardcoded registry in `models.py`) selected the coding model. The invariant held only while two hardcoded lists agreed. `agents.yaml` is now the single registry, the check compares `reviewer` against `dev`, and `PipelineConfig.roles` is asserted at boot to mirror it. Prior `[x]` marks on ADR-6/US-5 were true of the mechanism, not of the pairing it constrained.

> **2026-07-17 — research stage (FR-107).** A grounded research stage lands
> before clarify, off by default. `grounded` means quote-verified against bytes
> fetched this run; unverified claims are inferred or dropped; recall yields
> leads, not truth. It is the pipeline's first outbound egress (raising E-18)
> and the first role a folder genuinely describes. Memoization is preserved by a
> canonical `brief_digest`, not by caching the brief (a cached brief was never
> fetched). `2026-07-17-research-agent-grounded-briefs`.

> **2026-07-19 — benchmark & evaluation design input.** A measurement
> design (`BENCHMARK.md`) folds the existing benchmark harness (E-27)
> and prompt eval loop (E-4) into an instrument for the success criteria.
> It adds **no scope**: each item anchors to an FR/NFR/SC already open, and
> the capabilities that would (held-out oracles, anti-cheat assertions,
> rubric-calibration tracking) are marked **(new scope)** and need a PRD
> line. New work lands as **E-30…E-39** (§9.8), with a language-agnostic
> `ToolchainAdapter` (ADR-15) under E-30 so the grade holds across Python /
> TS / Go / Rust, and canonical claim-checked harness **sessions** (ADR-16,
> E-38) captured on every run so _how_ a diff was reached is measurable, not
> just the diff. The framing: three of four
> phase exits are gated on measurement that does not run yet — P3's exit is
> literally _"SC-4 and SC-6 measurable"_, and SC-1/2/3 are all `—`.

> **2026-10-08 — benchmark record trustworthiness, BIP-1 landed (spec
> 012).** Round 012 made the records the harness writes trustworthy
> before any new benchmark runs: provenance (`kroker_commit`,
> `tree_dirty`, real `prompt_sha`) on every record; one cell label and
> one record file per cell; aborted cells recorded `not_graded` (never
> scored zero) with a per-cell status record; each oracle grade in its
> own clean venv with an allowlisted environment and case-declared
> `oracle/requirements.txt`; an empty diff scores zero without running
> tests; the three attempt records (code/qa/review) partition the
> attempt and carry their own role's verdict and the reviewer's tokens;
> every analyze/merge rejection names its cause on the record; one
> cases location (`SDLC_CASES_ROOT`) for every reader and a missing
> registered rubric stops the run at zero spend. Oracle scores from 012
> on are not comparable with pre-012 ones; pre-012 records load but are
> marked untrusted by every report. **BIP-2 of the benchmark
> improvement plan (`docs/reports/2026-10-06-benchmark-improvement-plan.md`)
> landed in full — round 013 (spec `013-benchmark-scoring-output`) and
> round 015 (spec `015-erosion-verbosity`, item 2.9: erosion and
> verbosity as a second objective quality axis on the produced diff,
> measured at run end and read like any other record); Phases 3–4
> remain open.**

> **2026-07-25 — two new user groups, four new requirement families.** PRD v1.1
> adds repository **triage** (FR-900), the **capability & risk audit** (FR-910,
> porting the EDCR methodology from
> [`BrownKit`](https://github.com/MaksimShevtsov/BrownKit)), the **service
> platform** (FR-1000), and the **product-outcome loop** (FR-1100). New work
> lands as **E-40…E-71** (§§10–13). Three framings worth keeping in view:
> (a) **triage is a separate, cheaper tier than the audit, and gates it** — EDCR
> is enterprise-brownfield machinery (BIAN/TM Forum/ACORD/HL7 blueprints,
> Java/Maven sample) and pointing it at a three-week-old vibe-coded repo
> produces a capability model over structure that does not exist; (b) the port's
> real value is **enforceability** — BrownKit's gates and 14 acceptance criteria
> are prose graded by the model that produced the artifacts, and here they
> become `CheckResult`s computed by pure code; (c) **BrownKit's `not-collected`
> discipline flows back into the existing contracts** (FR-915) — the factory's
> `QAReport.coverage_pct: float | None` conflates a measured zero with a
> never-measured value, which is a defect in a product that sells measurement.
> Spec `docs/superpowers/specs/2026-07-25-brownfield-assessment-and-outcome-measurement-design.md`.

> **2026-08-06 — E-40/E-43 designed and planned, not yet implemented.** The two
> §15 invariants now have an approved design
> (`docs/superpowers/specs/2026-08-06-measurement-and-shared-grounding-verifier-design.md`)
> and a task-by-task plan
> (`docs/superpowers/plans/2026-08-06-measurement-and-shared-grounding-verifier.md`).
> No code has landed: `src/sdlc/measurement.py` and `src/sdlc/grounding.py` do
> not exist, so both items stay `[ ]`. Reading the code before designing against
> it produced **three corrections to this tracker's own framing**, recorded here
> because the roadmap was wrong, not merely incomplete:
> (a) **E-40's stated defect is stale** — the merge gate reads `CoverageReport`,
> which E-30 already gave a `measured: bool` + `detail` discipline;
> `QAReport.coverage_pct` is an LLM-asserted field that _nothing reads_ (it is
> deleted, not retyped);
> (b) **the sharper FR-915 instance is on the absolute floor** — `report_from_sarif`
> returns `SecurityReport(critical=0, findings=[])` for a malformed or partial
> SARIF, byte-identical to a clean scan, and `security_no_critical` is the
> **absolute** SC-5 check, so a broken scanner reads as a passing security floor.
> Latent today (nothing shells semgrep; the regex scan always collects) — which
> is exactly when the guard is cheap to install. The check splits into
> `security_scan_collected` + `security_no_critical`, both in `ABSOLUTE_FLOOR`;
> (c) **E-43 is not an invariant awaiting a consumer** — `HandoffClaim.evidence`
> and `IntegrityFlag.evidence` are _two live consumers_ carrying unverified
> model-asserted quotes into downstream prompts and anti-cheat accusations
> today. The verifier ships with two normalization profiles that must never be
> merged (`EXTRACTED_TEXT` for third-party extractor output, `VERBATIM_BYTES`
> for code and stored transcripts), and it never decides consequences — research
> fails its stage, the two lenses drop the item.

---

## 0. Phase summary (PRD §9)

- [x] **P1** — Greenfield pipeline, CLI, hard gates, no memory → _one project shipped end-to-end_
      Exit criterion **demonstrated**: `tests/test_e2e_greenfield.py` drives the real `FeatureWorkflow` greenfield `IdeaBrief` → `deployed:` end-to-end in CI, and the `security_no_critical` absolute floor now bites (SC-5). Delivered on `feat/p1-consolidation` (`3cfbe62`…`41c9185`).
- [x] **P2** — Brownfield, dashboard + notifications, fix loops, cross-harness review → _first brownfield feature merged via PR_
      Cross-harness review ✅, fix loops ✅, notifications ✅ (E-9), and brownfield ✅ (E-84, 2026-08-15; `CapabilityMap` via E-47a/b/c) all landed. The dashboard backend landed 2026-08-18 (**E-10**, §9.2) — `interfaces/dashboard/api/main.py` now composes the board and dashboard routers, and the frontend's `http` provider serves live Temporal state. **Correction 2026-08-18 — "every part is built" was wrong, and the part that was missing was the _via PR_ clause itself.** `open_pull_request` had never executed outside fakes: its only appearance under `tests/` was `fake_open_pull_request`, every e2e reached `deployed:` through `GIT_FAKES`, and benchmark runs short-circuit it by design (`"skipped:benchmark-run-has-no-remote"`), so nothing had ever forced the real branch. Three things were absent, each of which would have killed the demonstration after every gate had already passed: **`gh` was not in the worker image** (the `Dockerfile` apt line installed `git`, `nodejs`, `npm`); **no GitHub credential reached the worker** (`.env` had no `GH_TOKEN`, and `git push` needs one too, not just `gh`); and **the activity reported none of this** — a missing binary raised `FileNotFoundError` that `ACT` retried six times, and `check=True` raised a `CalledProcessError` whose `str()` drops gh's own diagnostic crossing Temporal, the hazard `_git`'s docstring documents one seam over. _Closed 2026-08-18:_ pinned `gh` 2.97.0 plus a `!gh auth git-credential` helper in the image, `GH_TOKEN` documented in `.env.example`, non-retryable `gh`/`origin` preconditions checked **before** the push (so a misconfigured worker cannot leave a pushed branch with no PR pointing at it), and the activity's first real-git coverage — `tests/test_open_pull_request.py` and the `docker`-marked `tests/test_worker_image.py`. **The exit criterion — _first brownfield feature merged via PR_ — is still a demonstration that has not been run**; what changed is that it can now fail for interesting reasons. One thing to settle before judging it: the pipeline **opens** the PR and never merges it (`activities.py` says so outright), so the `merged-not-deployed:<pr_url>` terminal status means merged _into the integration branch_ — the criterion's final merge is an operator action.

  **2026-08-19 — the demonstration was run twice, against this repository, and
  did not reach the PR step either time. The blocker is no longer plumbing; it
  is the merge gate's own design.** Both runs built the feature successfully
  (E-30a, a `GoToolchain` adapter: `src/sdlc/toolchain/adapters.py` +93 and
  `tests/test_toolchain_go.py` +232, 36 tests, verified passing). Run 1 died at
  a task gate; run 2 reached the merge gate and was rejected
  `absolute-gate-failed:build_integration_green,lint_clean,security_no_critical`.

  **The finding that matters: the absolute floor measures the repository, not
  the change.** `security_scan` takes the whole `integration_worktree`,
  `lint_cmd()` is `ruff check .`, and the integration test run is the entire
  suite; only `measure_coverage` is scoped to `changed_files`. On this
  repository all three fail on `main` itself, before any feature is added:
  `ruff check .` reports **1142 errors**; the security scan reports **4
  criticals**, all in pre-existing files, including `tests/test_security_floor.py`
  — the security floor's _own fixtures_, which contain deliberate fake secrets
  and `eval()` so that detection can be tested (added by `4805c45`, the commit
  that built the floor); and two tests fail (see below). Absolute checks are
  never overridable by design (`gate.py:86`), so **no operator can pass this
  gate, and no brownfield change can ship into a repository carrying any lint
  debt or scanner false positive** — which is every real brownfield repository.
  For greenfield this is correct, because the repo _is_ the change. P2 inherits
  a floor built for P1. Scoping lint and security to the diff, the way
  `measure_coverage` already is, changes what SC-5's security floor _means_ and
  needs its own spec — it is not a patch.

  **2026-09-11 — re-verified and specified.** On `main` at `0aeb25e`, `ruff check .` passes: the 1142 figure predates the dev-tooling baseline (`5903a31`). The 4 criticals include the scanner's own rule table (`qa/activities.py:368`). The never-overridable rule lives at `gate.py:7` / `evaluate_quality_gate`; the `gate.py:86` citation above is stale. Two further whole-tree leaks were found in the same pass: the integration run's `--maxfail=25` hid failures behind pre-existing ones, and a single collection error aborted the whole suite. The absolute checks now judge the change against the run's pinned base — spec `docs/superpowers/specs/2026-09-11-diff-scoped-gates-design.md`, plan `docs/superpowers/plans/2026-09-11-diff-scoped-gates.md`. P2 stays open until the demonstration (spec DS12). New follow-ups: scoped checks per task (shift-left); a lint-policy fence in the harness sandbox; semgrep/SARIF wiring with fingerprint identity.

  Five further defects, each of which needed a real repository, a real worker
  image, or a real operator decision to appear — none was reachable by the
  existing suite:

  - **The per-task gate could not honour REVISE** — _fixed_, `477635e`, with
    `tests/test_task_gate_revise_loop.py` (the first coverage this path has
    ever had). `_dev_task` branched on `decision.approved`, which is False for
    both reject and revise — the exact confusion `GateDecision.approved`'s
    docstring warns callers about — so guidance was recorded in
    `TaskResult.notes` and the task quarantined anyway. Since any quarantined
    task fails the run, APPROVE was the only outcome a run could survive, from
    a gate whose comment promised "accept, retry, or quarantine". This killed
    run 1 after 4h09m. Now bounded by `max_gate_rounds` exactly as
    `_revisable_stage` bounds the stage gates, and exercised live in run 2:
    three revisions were issued across three tasks and every one was honoured.
  - **A task's own tests never ran, and the gate reported on them anyway** —
    the planner authored `pytest tests/ -x -q`; `-x` aborted at an unrelated
    failing test sorting alphabetically _before_ the task's own file, so across
    four attempts the Go adapter's tests executed **zero times**. `QAReport`
    cannot express this: it says `tests_passed: false`, true of the suite and
    silent about the task. **This is E-30's `CoverageReport` problem one layer
    up** — that contract already separates `measured: bool` from a zero;
    `QAReport` has no way to distinguish "failed" from "never ran". The reviewer
    caught it unprompted, on a diff it was otherwise approving.
  - **The retry prompt carries no diagnostic.** `QAReport.issues` keeps the last
    2000 characters of output, which on this repository is entirely PydanticAI
    deprecation warnings, so the traceback is truncated away and every retry
    prompt contains the failing test's _name_ and nothing else. Four consecutive
    tasks — documentation, adapter, tests, CI — none touching the relevant code,
    responded by attacking the named test file, each widening further: editing
    the test, rewriting git handling in `activities.py`, then adding an
    `OSError`-swallowing retry helper that would have masked real defects in the
    checkpoint path. That is one broken signal reproducing the same failure four
    times, not four agents behaving badly. Nothing tells an agent its diff has
    left its assigned files; the reviewer says so only after every attempt is
    spent. **Cheapest high-value fix on this list.**
  - **A contract authored from a false premise cannot be retired.** The planner
    asserted that CI existed and must include the new test paths; there is no
    `.github/workflows` on `main`, and `scan_ci` had already established that.
    The task was then unsatisfiable by construction: the agent invented a CI
    workflow (reverted for scope), and the correct empty diff cannot satisfy
    assertions about a file that should not exist. Only an operator override or
    quarantine — which fails the run — can clear it. The adapters' degrading
    defaults solve exactly this problem one layer down; contracts have no way to
    mark an assertion _inapplicable_ rather than unmet.
  - **`project()` runs in the workflow thread and can trip Temporal's deadlock
    detector.** `_context` projects thirteen scan signals inside the workflow;
    on this repository's ~300KB payload that exceeded the 2s no-yield bound and
    raised `TMPRL1101`. It is load-_order_ dependent: run 1 failed when two large
    results landed in one activation, run 2 passed on identical data because they
    arrived spread out. It self-heals via retry, so **a green run is not evidence
    it is absent**. The fix is a seam move — `project()` is pure and belongs
    behind an activity like the signals it consumes.

  Also observed: `pytest-cov` is **not installed in the worker image**, so
  `test_cmd(coverage=True)` always raises a usage error and
  `run_integration_checks` always falls back to the uninstrumented command —
  E-30's coverage instrumentation cannot function as deployed (it degrades
  honestly, naming the reason, rather than reporting a false zero). The planner
  emitted one task with an empty description, and authored contract commands
  using `pip install -e .`, which `PythonToolchain.install_cmd` rejects in terms
  ("writes `*.egg-info` into the tree under audit") and which duly left
  `src/ai_sdlc_temporal.egg-info` in the worktree. No mechanism tracks which task
  owns which file, so one task delivered a later task's deliverable under a
  different filename and the branch carried duplicate coverage of one class until
  an operator caught it. And `tests/test_coding_task_checkpoint.py::test_checkpoint_survives_dubious_ownership`
  is **flaky inside pipeline runs specifically** — 5/5 failures in runs, 7/7
  passes on direct re-runs including under the exact contract command on pristine
  code. Five hypotheses were tested and eliminated (environmental, pre-existing,
  concurrent `pip install -e .`, the contract command, ambient `GIT_*` differing
  between the worker process and an exec shell — verified byte-identical). It
  remains unexplained.

  **What the two runs cost and bought:** roughly nine hours and two full runs,
  no PR. One defect fixed, six recorded with evidence, and the reason P2 has
  never been demonstrated is now understood and is architectural rather than
  incidental. A proposed `_git_env()` fix from one of the agents — stripping
  ambient `GIT_*` from git subprocesses, a real silent-hijack hazard — was
  reverted for scope and timing and is worth its own branch and tests; it does
  **not** explain the flake (tested).

  **2026-09-12 — DEMONSTRATED. PR #16 merged** (`45aa2b8`, _Add a sdlc gates
  list CLI command_, +201/−1, confined to `cli.py` + one test file). The
  diff-scoped gates spec (DS1–DS12) landed first, and the demonstration run
  returned `merged-not-deployed:<PR #16>` with every DS12 observable held:
  all four absolute checks green with **0 introduced** (security pre-existing
  = 11, exactly the recounted figure; `lint_clean` reported 1 suppression
  added; diff coverage 80%), the advisory `plan_drift` check failed honestly
  (unhinted files) and was approved with a recorded justification, and
  `open_pull_request` returned the URL the operator merged. Getting there
  cost six hotfix commits on `main`, each a defect no unit tier could see:
  `90fa513` lazy step re-export shadowing (`module not callable`),
  `698319e`+`4091f44`+`b42ce8a` the workflow sandbox duplicating pydantic
  classes across nine unmarked stage modules (with `b42ce8a` also finding the
  cycle-safe import form), the Dockerfile's claude-code pin drifting from the
  adapter's (`2.0.44` vs `2.1.218`), and `b56a009` `jsonschema` missing from
  the worker image (5 collection errors → the whole suite uncollectable →
  `NOT_COLLECTED`). One operational finding filed: restarting a run under the
  same workflow id does not clean prior `sdlc/*` branches — `integration-conflict:T1`
  until the operator prunes them. The 2026-08-19 residuals (retry-prompt
  diagnostics, QAReport never-ran, false-premise contracts, `project()`
  deadlock) did not bite this run; they remain open.

- [x] **P3** — Hindsight memory + confidence-gated soft gates → _SC-4 and SC-6 measurable_
      **DONE (R027, 2026-11-21)** — the memory-axis fleet round measured both: **SC-4 = 1.00 @ n=7** (5 memory-ON + 2 OFF runs, `deveval-readtime`, SOFT policy, commit `ec3f128f`) and **SC-6 = 1.00 @ n=34** soft gates (SC-6-advisory 0.147). Both targets MISSED with named causes: SC-6 is pinned by the **calibration cold-start deadlock** (auto-approve needs a calibrated bucket; samples only accrue from auto-approves; the empty ledger makes every SOFT gate effectively HARD), SC-4 by **proxy immobility** (any asked question is human-answered under an attendant; questions-per-run is the live signal and it did not dry: 6→6→7→9→8 ON vs 8,10 OFF). The on/off delta shows **no measurable memory benefit** (ON oracle 0.167×5 vs OFF 0.333/0.167; ≈$1.05 vs $1.21 roles/run, n-noise) — the round's headline negative result. Memory itself worked end-to-end for the first time (bank 552n/59d, grew on every ON run; per-run reflect; recall observed serving during the round — worker-log lines, not preserved past the post-round container recreates): R026's `memory_enabled=True` had been a dead flag (hindsight extraction LLM misconfigured — 1134 failed ops, empty bank, preserved in the R027 preflight snapshot — fixed env-only for R027). Spend $8.6/$15. Report: `kroker-fleet-runs-027/fleet-report.md`. Targets stay open in §4; the two named causes are backlog cards.
      **Rescope 2026-11-22 (owner):** the box means _measurable_, not _at target_. Both named causes move to the engine-quality track in [`docs/roadmap/console.md`](docs/roadmap/console.md) (Q1 calibration cold start, Q3 memory benefit); Q1 must close before P7's M4, because the v13 gate tiles offer SOFT "asks if n% sure". **Q1 cause closed (028-calibration-cold-start, 2026-12-27):** a SOFT gate earns automatic approval as its bucket gathers observed outcomes at the gate's threshold — refusals count 0.0, HARD gates gather evidence while always asking; the R027 corpus still reads `insufficient_data` at the 0.80 threshold, so SC-6 stays unmeasured until a calibrated bucket exists (Q3/T306 measures).
- [ ] ⚠️ **P4** — MCP surface, maintenance loop (DAPER), fleet scale → _SC-1..3 at target_. **R026 fleet ran (2026-11-19): SC-1 0.60 missed (3/5, all three misses the validator/collector-artifact class), SC-2 1.47 min passed, SC-3 0.773/0.842-corrected passed (+0.39 over R025), lint conversion 3/3→0/4, one oracle-1.0 success at $9.72/$13.95** — exit criterion **not met (SC-1)**; the named gap is harness-side (the collector's verdict must derive from the contract test's exit, not a probe chain) (report: `kroker-fleet-runs-026/fleet-report.md`). **R025 for reference:** SC-1/SC-2 n/a-missed, SC-3 0.385 missed, 0/6 successes at $8.755/$8.77 (`kroker-fleet-runs-025/fleet-report.md`).
      MCP surface landed (E-11, 2026-11-14 — FR-602, round 022). DAPER's loop and
      execute/report halves landed (023a loop + gate, 023b execute/report — 2026-11-15;
      FR-502 complete 2026-11-19 — ops risk-classed, execution stays never). Fleet scale not started.
      **Rescope 2026-11-22 (owner):** _fleet scale_ leaves P4 and is delivered by P7's platform milestone M3 (sandbox per code task, harness workers on several hosts, artifacts in object storage; assessment `.specify/assessments/production-console/concept.md` §14). P4's exit is now SC-1..3 at target on the existing worker topology; the SC-1 gap (collector verdict from the contract test's exit) is engine-quality item Q2 in [`docs/roadmap/console.md`](docs/roadmap/console.md) and must close before P7's M5.
- [ ] ⚠️ **P5** — Triage + tidy-up (Tier 0/1), operator-run, single tenant → _one unfamiliar repository triaged, a mechanical backlog fixed through governed runs, before/after delta recorded_
      E-40/E-41/E-42/E-43/E-44 all landed in code. The row's `[x]` means "exit criterion **demonstrated**" (see P1 above). **Partial close, 2026-11-22:** (a) the deferred four-scenario `TidyUpWorkflow` temporal e2e landed as `cd33ab5b` (5 temporal tests: the 4 plan scenarios + 1 chaos edge; reviewer-gated, timing race and vacuous assertions fixed, then approved) — orchestrator-verified: temporal 5/5, fast tier green, ruff/format/mypy/check_file_size green; the triage fan-out e2e (`tests/test_triage_workflow_e2e.py`) passed 10/10 on this host on 2026-11-21, also orchestrator-verified. (b) The live operator-run demonstration (2026-11-21, owner-approved) got as far as: triage of an unfamiliar repository with verdict READY (all four readiness metrics measured, build probe collected); a 5-item MECHANICAL backlog (`misconfig:debug_enabled` high, `misconfig:allowed_hosts_wildcard`, `dependencies:unpinned_dependency` ×2, `baseline:gitignore_missing`); both human gates serviced (`select`, `tidy_up` approve); and a seeded fix run (`tidyup-p5-demo-repo-20261121T210954Z-fix-00`) whose patch PASSED the absolute merge checks — then the run died at `open_pull_request` (no `origin` remote; non-retryable, `merge/activities.py:221`), and fix-01 was terminated mid-flight by an owner STOP ruling. (c) **Honest residual:** no before/after delta was collected — the cycle stopped at the PR/origin blocker by owner STOP. Cards filed 2026-11-22: `safe-directory-env-ignored-on-clone`, `build-probe-clone-hardlinks-cross-device`, `tidyup-fix-run-needs-github-origin`. The delta stays owner-deferred, the same "closed on fixtures" precedent as FR-501. Operator-run only; **does not depend on P7 or P8**.
      **Rescope 2026-11-22 (owner):** the box moves from `[x]` to partial — the exit names a before/after delta and none was recorded. The three cards above are clone and git-environment defects of the shared worker; they are absorbed by P7's M3 (each fix run clones into its own sandbox with an explicit remote) and re-checked there. The demonstration is re-run after M3 to record the delta.
- [ ] ⚠️ **P6** — Capability & risk audit (Tier 2) + evidence bundle → _one repository audited end-to-end with SC-7 held and a bundle handed over_
      **Opened 2026-08-10** with E-45's DAG shell. Gated on P5's readiness verdict (FR-903), not merely sequenced after it — and the gate now requires a **human** approval to admit a tree that is not READY. Three of seven phase bodies are now live and measured end-to-end: scan (E-46), discover (E-48), and assess (E-49, all three plans). **2026-11-22 — remaining depth (E-52…E-56) scheduled after P7** (owner decision on the v13 console re-plan); P6 neither blocks nor is blocked by P7.
- [ ] **P7** — Team console (FR-1500), one company, self-hosted → _in one project with ≥3 people in distinct roles: a work item started from chat reaches merge with every decision routed by role and recorded with a real principal; one pipeline or agent change goes draft → measure → publish; one automation from an external trigger goes shadow → live; one swarm with an internal roster and one external agent session reaches the merge gate with every acceptance criterion verified by Kroker or a person_
      **Opened 2026-11-22** from the v13 console design (`docs/reference/kroker-ui-spec-v13.md`; PRD v1.3). Not started. Epics E-93…E-109 in [`docs/roadmap/console.md`](docs/roadmap/console.md), in five groups: C0 foundations (control-plane store per ADR-26, principals and roles, the v13 shell), C1 daily loop (role-routed decisions, work items with provenance, chat with Kroker's confirmed actions, cross-run read surfaces), C2 run depth (live session, steer, pull to local), C3 factory (draft → measure → publish, layered agent config, shadow `agent.custom` steps, measured proposals, harness catalogue, agent builder), C4 reach (connections and agent access, automations). Takes the company half of FR-1004 from E-60 (as E-94); tenancy, minted credentials and the model proxy stay P8.
      **2026-11-22 — delivered on a production platform, milestones M0…M10** (assessment `.specify/assessments/production-console/`, verdict go; milestones in `decision.md` §19, architecture in `concept.md`): M0 API-first contract, parity and the `ee/` boundary, M1 identity and projects with agent principals, M2 production storage with trust-zone schemas, M3 execution isolation and fleet scale (taken from P4), M4–M5 the shell, daily loop and chat, M6 agent gateway and Company Brain, M7 swarm mode (the parked spec revived; part of P7's exit, owner 2026-11-22), M8 factory and Lab, M9 reach, M10 hybrid readiness. **2026-11-24 — delivered as one waterfall** ([`docs/roadmap/p7-delivery.md`](docs/roadmap/p7-delivery.md)): architecture freeze → all contracts frozen → backend, frontend and tests tracks → integration → acceptance; the milestones are its content. An engine-quality track (Q1…Q3 in `console.md`) closes inside the backend track before integration.
- [ ] **P8** — Hosted multi-tenant service → _NFR-8 adversarial test green; FR-1002 container tier live; a tenant onboards unassisted_
      Not started (§12, E-57…E-63). Was P7 until 2026-11-22; builds on P7's projects and principals. **FR-1002 is the gating item for admitting any external tenant**, not a hardening task: today a customer's `npm install` executes as the worker user with the worker's toolchain and unrestricted network egress.
- [ ] **P9** — Product outcome loop → _one hypothesis pre-registered, shipped, and decided by its own rule (SC-11/SC-12)_
      Not started (§13, E-64…E-71). Was P8 until 2026-11-22. E-67 (`DeployPlan`/`DeployReport`) delivered the deploy contract; the outcome loop still needs the observation/keep-kill half (E-70).

---

## 1. Pipeline — 15-stage DAG (SDLC-spec v2 §1)

**15 of 15 stages live.**

- [x] **0 · intake** — routing greenfield/brownfield/repair. Verified by `classify_repo` activity against git tree (E-84 D3); fails closed when brownfield has nothing to map.
- [x] **1 · constitution (FR-112)** — `Constitution` drafter live: registry proposer (`constitution_agent`) over read-only FileSystem+RepoContext, deterministic partial freeze workflow-side (`CP-n` ids, `""` digest sentinel, empty/whitespace and ungrounded drops), the artifact and its digest feeding clarify/architect/plan prompts and memo keys. Off by default — `constitution_enabled` is overlaid from graph presence; `default-constitution.graph.yaml` ships as the reference opt-in graph. `2026-11-11-constitution-stage`.
- [x] **2 · context (Cartographer)** — `CodebaseMap` projected from scan tree, bounded prompt rendering (`render_for_prompt`), and `check_brownfield_delta` grounding check with 1 retry before failing closed (E-84).
- [x] **3 · requirements (FR-113)** — `Requirements` drafter live: registry proposer (`product_agent`) over read-only FileSystem+RepoContext, deterministic partial freeze workflow-side (US/FR/SC ids — FR/SC global across the artifact, `""` digest sentinel, whitespace/brownfield-ungrounded/duplicate/zero-functional drops, `max_stories` cap), the artifact and its digest feeding clarify's prompt and memo key only. Off by default — `requirements_enabled` is overlaid from graph presence; `default-requirements.graph.yaml` ships as the reference opt-in graph. `2026-11-12-requirements-stage`.
- [x] ✅ **4 · research** (FR-107) — grounded brief before clarify, off by
      default (`research_enabled`): fan-out (`plan_research` → parallel
      `research_subquestion` → `synthesize_brief`), quotes byte-verified against
      pages fetched that run (`verify_brief_activity`), explicit per-run budgets,
      verified findings retained as leads. **Re-verified 2026-11-12** (see
      FR-107). _Residual: never run against a live provider — every test uses
      fakes._
- [x] **5 · clarify** — Clarifier + gate; open-question wait on `answer_question`; recall/retain/memoization wired.
- [x] **6 · architecture** — Architect + gate, with REVISE loop (`_revisable_stage`).
- [x] **7 · planning** — Planner + gate, with REVISE loop.
- [x] **8 · code** — Developer, per-task, ADR-14 integration branch (`_dev_task`). A task may instead run as a **crew** of roles in a `CrewTaskWorkflow` child (E-88, §17) — opt-in per role config, `agents/dev` still ships one opencode session.
- [x] **9 · review** — clean-context `reviewer_agent` (`t_reviewer`) run in `_dev_task`; blocking findings fold into the fix loop. **(new)**
- [x] **10 · analyze (Analyst)** — Analyst clean-context proposer (`t_analyst`) emits `AnalysisReport`; workflow enforces criterion→test traceability against the plan's authoritative criteria (FR-106).
- [x] **11 · qa (+ Resolver)** — clean-context `t_qa` + one bounded fix loop folded into the code stage (all failure signals, one budget; FR-105 amended 2026-11-11, ADR-25 — the dedicated Resolver role and its 3-attempt budget are superseded).
- [x] ✅ **12 · quality_gate** — `DeterministicQualityGate` (`gate.py`): pure absolute/advisory classification, `ABSOLUTE_FLOOR` (`security_no_critical`, `security_scan_collected` — FR-915, 2026-08-06) re-asserted on input, and the `MERGE_REQUIRED_CHECKS` manifest of **9 checks** (`build_integration_green`, `lint_clean`, `security_scan_collected`, `security_no_critical` absolute; `review_severity`, `review_lenses_present`, `traceability`, `coverage`, `plan_drift` advisory — `plan_drift` 2026-09-09 `c88a0ce3`, `review_lenses_present` 2026-09-10 `00f2d32a`): a name absent from the gate input is synthesized as a failing MISCONFIGURED check (C3), so a dropped producer blocks instead of passing quietly. Absolute failure is terminal — `rejected:merge:absolute-gate-failed`, no override path; advisory failure goes to the human merge gate and returns as audited `GateOverride`s; `MergeVerdict` is consulted only under SOFT policy after a clean pass. The absolute checks are **diff-scoped** (2026-09-11, MERGE-1.10): scoped reports measured between the pinned base and the integration head; pre-existing findings are reported, not gated. Traceability is propose-vs-enforce (Analyst proposes, workflow enforces `untraced_criteria`). Coverage is a deterministic diff-scoped Cobertura seam (E-30, Python adapter end-to-end; Go/TS/Rust via E-30a/b/c) — advisory no-op until `coverage_threshold` is set (default 0.0). **Re-verified 2026-11-11** (see FR-106).
- [x] ✅ **13 · deploy** — `DeployPlan`/`DeployReport` split (E-67), deterministic `DeploymentWorkflow` child owning apply → smoke → rollback, `deploy_failed` gate in the parent. Off by default (`PipelineConfig.deploy.enabled`). _Remaining: `devops_planner` does not yet author the plan — a single-liveness-check plan is still built inline (the legacy builder went with its workflow in 020)._
- [x] **14 · retro** — on every terminal path the workflow builds a `RunSummary` from an in-workflow `RunEvent` trace, retains it + best-effort awaits `reflect(project_bank)` (gated on `memory.enabled`), and exports `events.jsonl` + `report.html` via the `export_run_artifacts` activity (E-32). Org promotion is the nightly job's (E-25, closed 2026-11-19); retro stays project-scope per run.

---

## 2. Functional requirements (PRD §6)

### Pipeline (FR-100)

- [x] **FR-101** 15-stage durable DAG — 15/15 stages (see §1).
- [x] **FR-102** greenfield/brownfield classify + `CodebaseMap` + delta. **Landed 2026-08-15 (E-84)**: `classify()` pure rule + `classify_repo` activity; `CodebaseMap` projection from 13 Tier 2 scan signals; bounded prompt rendering; typed `BrownfieldDelta` (added/modified/removed) with activity-side git grounding check in architecture stage.
- [x] **FR-103** memoization, per-run watermark, audit-record-always-kept (`memoization/cache.py`, `content_key`, `_cached_stage`) — each stage's memo key now carries _its own_ role's model (`STAGE_MODELS`), so a per-role model change invalidates exactly that stage. `brief_digest` keeps memoization alive once a non-memoized stage (research) feeds memoized ones: the brief contributes only a canonical (source_url, claim) digest to `content_key`, so identical facts hit and new facts invalidate clarify/architect/planner. ⚠️ **Amendment pending (E-47a, 2026-08-08):** E-46's `(tree hash, signal version)` key gains a third term, `identity_registry_version` — the `CapabilityMap` is a function of the tree _and_ the identity registry, so re-assessing an unchanged tree is no longer unconditionally a cache hit. Deliberately coarse (any identity write invalidates the whole map for that project); the map is a single artifact with no per-capability memoization to preserve. **Clarified (E-46 D10, 2026-08-12):** E-47a's `identity_registry_version` term applies to the `CapabilityMap`, not to E-46's signal keys — E-46 is a pure function of the tree, keyed on `(tree_hash, signal_version, rules_sha)`.
- [x] **FR-104** integration branch, per-task worktree, own-branch-point diff (ADR-14 fully wired).
- [x] **FR-105** fix loops — one bounded fix loop per dev task folds every failure signal of the attempt (deterministic tests, clean-context QA, review/adversary blocking findings) into one repair prompt executed by the task's harness role (`_fix_loop_issues`, `code/step.py:896`); session resume conditional on stack match / context ceiling / FR-802 cap (`code/step.py:161-166`); test-drift backstop escalates directly (`:898-905`); exhaustion escalates to `task:{id}` with revise bounded by `max_gate_rounds` (`:916-966`, CODE-1.5). **PRD FR-105 amended 2026-11-11** (single merged fix loop, default `max_fix_attempts=2`; analyze findings gate at merge per FR-106 — supersedes the two-loop "Developer 2 / Resolver 3" design, ADR-25). The number stays 2 deliberately: no benchmark evidence justifies 3, and the knob is also a calibration input (`fix_attempt_label`); the per-task `fix_attempts` records (BENCHMARK.md §4.3) are the instrument for revisiting it. **Re-verified 2026-11-11** against `stages/code/step.py`, `stages/qa/step.py`, `stages/analyze/` (no repair re-entry — analysis runs once post-integration, untraced criteria advisory at merge).
- [x] **FR-106** deterministic absolute/advisory gate — classification ✅ and load-bearing: 9 required checks with absence-synthesizes-failure (C3), security absolute floor ✅ (`security_no_critical` + `security_scan_collected`, FR-915), traceability enforced ✅ (Analyst proposes the mapping, the workflow enforces it via `untraced_criteria` — the LLM never holds the verdict), coverage wired as a deterministic diff-scoped seam ✅ (Python via E-30; Go/TS/Rust via E-30a/b/c — additive, off the critical path by FR-108's own precedent). Absolute checks judge the change against the run's pinned base (PRD FR-106 amended 2026-09-11, diff-scoped gates); pre-existing findings reported, not gated. `MergeVerdict` is advisory input under SOFT policy only. **Re-verified 2026-11-11** against `src/sdlc/gate.py`, `stages/merge/` (`step.py`, `scoping.py`, `activities.py`), `stages/analyze/`: 158 tests green (`test_quality_gate`, `test_security_floor`, `test_security_collection_gate`, `merge/test_scoped_absolute_checks`, `test_untraced_criteria`, `test_measure_coverage`, `test_scoped_lint`/`test_scoped_tests`/`test_scoped_security_scan`, `test_integration_checks`, `tests/merge/`, `tests/analyze/`). Residuals belong elsewhere: coverage is advisory and vacuous until `coverage_threshold` is set (`core/models.py` default 0.0 — config, not a gate defect); per-criterion outcome recording is the E-51/E-52 data gap; metric traceability is FR-1103/E-66.
- [x] **FR-107 (new scope)** grounded research stage — `ResearchBrief`, quote-verified against bytes fetched this run, off by default (`research_enabled`). Landed 2026-07-17 behind the PRD amendment; `2026-07-17-research-agent-grounded-briefs`. **Re-verified 2026-11-12** against `stages/research/` and its wiring: off by default, routed only under the flag with the research role registered (`core/models.py:391`, `graph_catalog.py:139-141` → `graphs/default-research.graph.yaml` — research before clarify); the brief grounds downstream stages through `brief_digest` into clarify's memo key (`verify.py:87-93`, `precode.py:103-118`, `clarify/step.py:202`); every grounded finding byte-checked against the sha256-keyed page fetched that run, `EXTRACTED_TEXT` profile, `source_unavailable` on never-fetched URLs, verifier non-fail-soft (`research/verify.py:28-84,123-136`); unverifiable claims are `inferred_findings` or dropped, and only `grounded_findings` are ever verified (`research/models.py:24-72`); retention is verified-only leads and recall never restores grounded status (`retain.py`, `memory/models.py:24`, `research/models.py:36-37`, FR-402 GATE 2 ruling 2); explicit per-run limits enforced before the charge (`ResearchConfig` — `core/models.py:274-315`; `budget_store.py:118` `charge_scoped`); human gate via `ctx.gate("research")` (`research/step.py:382`). Evidence: 205 tests green in `tests/research/`; temporal e2e green (4 passed, 1 xfail, 1 deliberate skip — the CodeMode spike, documented reason); 29 wiring tests green (`test_graph_catalog`, `test_research_stage_wiring`, `test_golden_case_loads`); full fast tier at the recorded 8-id known baseline. _Residuals: never run against a live provider (all tests use fakes; the stage is off by default); the `recall_leads` tool bypasses 021 snapshot persistence/scrub/degrade (open card `2026-11-11-recall-leads-snapshot-and-degrade.md` — leads are never grounded inputs by design, so no FR-107 clause is broken)._
- [x] **FR-108 (new scope; ADR-15)** language-agnostic toolchain adapter — `ToolchainAdapter`/`TOOLCHAINS` resolved by marker file, canonical Cobertura + SARIF, Python reference end-to-end; `run_integration_checks` closes the FR-106 coverage-crossing gap. Go/TS/Rust = E-30a/b/c. **2026-09-11:** the adapter contract gains scoped lint (parser, policy globs, suppression pattern) and scoped tests (no-early-stop gate command, selected-id re-runs with JUnit); E-30a implemented them (2026-11-11); E-30b/c must implement them.
- [x] **FR-112 (new scope)** constitution drafter — `Constitution` drafted from the repo's instruction files by an optional proposer (read-only FileSystem + RepoContext), frozen deterministically and partially workflow-side (`CP-n` ids code-assigned, `""` digest sentinel, ungrounded/empty/whitespace/duplicate drops; no gate — the flag can never kill a run), feeding clarify/architect/plan prompts and memo keys; off by default (`constitution_enabled`, overlaid from graph presence; `default-constitution.graph.yaml`). `docs/superpowers/specs/2026-11-11-constitution-stage-design.md`.
- [x] **FR-113 (new scope)** requirements drafter — `Requirements` drafted as story-shaped user stories (US/FR/SC ids code-assigned, FR/SC counters global across the artifact) by an optional Product proposer (read-only FileSystem + RepoContext), frozen deterministically and partially workflow-side (`""` digest sentinel, whitespace-narrative/text, brownfield-ungrounded (`source_ref` strip semantics), global exact-duplicate, zero-functional drops, `max_stories` cap; no gate — the flag can never kill a run), feeding clarify's prompt and memo key only; off by default (`requirements_enabled`, overlaid from graph presence; `default-requirements.graph.yaml`). `docs/superpowers/specs/2026-11-12-requirements-stage-design.md`.

### Agents (FR-200)

- [x] **FR-201** versioned `config/agents.yaml` registry (role/kind/model) — governs all eleven roles (3 harness + 8 proposer); `PipelineConfig.roles` is a purity-mandated mirror asserted at boot.
- [x] **FR-202** schema-validated artifacts + re-prompt — Pydantic `output_type` gives validation; the re-prompt count is now configured: `agents/registry.yaml` `defaults.validation_retries` + per-role `agent.yaml` override (1..5, fail-closed parse, harness roles rejected), forwarded to `agent.run` per call **only when set ≠ 1** (004 D7a precedent — the twelve default roles forward nothing, replay-identical); the four evidenced roles (planner, research, product, constitution) keep their 3 via config, discover/risk are wired at their direct calls (VR-3a), and research's stage-local plan/synthesis agents went 1→3 — the one behavior delta (VR-4, off-by-default stage). `docs/superpowers/specs/2026-11-14-validation-retries-knob-design.md`.
- [x] **FR-203** `claude -p` / `opencode run` adapters, harness-agnostic workflow (`harness/adapters.py`, `HARNESSES`).
- [x] **FR-204** reviewer clean-context, model-family inequality enforced by boot-time `validate_registry`, no session resume. **(new)**
- [x] **FR-205** proposer MAY/MUST NOT validators — closed by the shared `sdlc.validators` library (pure checks `ids_unique`/`deps_resolve`/`dag_acyclic`/`covers_all`/`task_size` + `path_like_tokens`, the `paths_exist` activity, ADR-24 evidence schemas), plan_check's ordered halt family (`failed:plan-validation:*`, board sync only after all pass), and clarify's brownfield evidence-path discard (patch `023-clarify-evidence-paths`). Tracked as AP-2.3.

### Human-in-the-loop (FR-300)

- [x] **FR-301** hard/soft/off + threshold + revise + `MAX_GATE_ROUNDS` — wired for architecture/plan/merge. _Landed (2026-11-15): SOFT auto-approve gains its deterministic per-artifact AND-clause — `plan_valid` (`sdlc/validators/verdicts.py`), a required conjunct in `calibration/decision.py`, fed by the `planner → plan_check → gate.plan` reorder — and the `sdlc calibration` surface shows bucket verdicts, effectively-HARD flags and the SC-6 override rate._
- [x] **FR-302** idempotent signals, `(gate, round)` identity, first-decision-wins.
- [x] **FR-303** notifications + durable timers — notify activity (`log`/`webhook` adapters), reminder + escalation + expiry timers, `on_timeout` per gate (E-9). A `$VAR` route target whose variable is unset is still dropped, but now visibly: one load-time WARNING per dropped route, and `sdlc doctor` lists unset targets (006-B2).
- [x] **FR-304** decisions recorded/queryable — _Landed 2026-11-15:_ the durable record carries the full field set end to end — `GateOutcomeSummary` gains `outcome/comments/reviewer/decided_at` (None on pre-change records), `GateHost._gate` stamps `decided_at` on every decide path, `GATE_DECIDED` emits the full set, `build_run_summary`'s `(gate, round)` dedup enriches (merge's overrides re-emit merges, not clobbers), and `sdlc decisions --run/--gate/--decided-by/--limit/--exports` (`src/sdlc/observability/decisions.py`) queries the retro exports — the `gate_decisions_from_exports` discipline, no second store. Replay corpus green (content-only change, the E-77 precedent). Spec: `docs/superpowers/specs/2026-11-15-fr304-decision-log-design.md`.
- [x] **FR-305** cross-run decision inbox — the CLI `inbox` verb (E-8) and the dashboard's decision inbox (spec 010) both list everything awaiting a human.

### Memory (FR-400)

- [x] **FR-401** retain stage summaries / fix-loop gotchas / gate decisions (incidents included since 023b: one scrubbed record per terminal maintenance incident — an INCIDENT_LESSON for closed, an INCIDENT_EXPERIENCE otherwise; best-effort behind `memory.enabled`).
- [x] **FR-402** stage-level `ctx.recall` snapshots persisted, content-addressed and keyed (021); `recall_leads` excluded (GATE 2 ruling 2, card `2026-11-11-recall-leads-snapshot-and-degrade.md`); live-Hindsight re-runs miss the cache by design (card `2026-11-11-recall-snapshot-pinned-reuse.md`).
- [x] **FR-403** non-blocking retain, fire-and-forget with retries, PII/secret scrub hook (`memory/scrub.py`).
- [x] **FR-404** nightly reflect — project half: `schedules/nightly-reflect.yaml` → `ReflectWorkflow` → `reflect()`, applied via `sdlc schedules apply` (E-12/E-13); the retro stage (E-32) also calls `reflect(project_bank)` per run (best-effort, gated on `memory.enabled`). _Landed 2026-11-19:_ the org half — the nightly job promotes gotchas recurring in ≥2 project banks into `org_bank` (`promote_org_learnings`) and then reflects it (E-25; the asset sets `org_bank: "org"` (promotion threshold at its schema default, 2)). Spec: `docs/superpowers/specs/2026-11-19-org-bank-promotion-design.md`. _Caveat: only `project:default` exists today, so promotion first fires when a second project bank runs with memory on — FR-404 closes on the mechanism._ _R027 (2026-11-21): the per-run reflect ran live on every memory-ON run of the round (bank 552 nodes/59 docs end-state); the R026-era runs' `memory_enabled=True` was a dead flag — the hindsight extraction LLM was misconfigured (1134 failed ops on an empty bank — preserved in the R027 preflight snapshot), fixed env-only before R027._

### Maintenance (FR-500)

- [x] **FR-501** DAPER proactive workflow (timer + nudge) — **closed 2026-11-19; loop + schedule + nudge + gate landed (023a, 2026-11-15), Execute and Report landed (023b, 2026-11-15), re-verified green on the post-024 tree (`tests/maintenance/` 492 fast + 83 temporal)**: `MaintenanceWorkflow` (baseline → detect → plan → confidence gate → execute → report/verify → retain; ops actions proposal-only, never executed — GATE 2 ruling), `MaintenanceKickWorkflow` + discriminated schedule assets (`schedules/maint-example.yaml.sample`), the `maintain enable/incidents/nudge/disable` CLI (`--execute` with the gh/origin/branch preconditions and the four bounded cap flags), incidents in the cross-run inbox. Approved plans run as capped repair children in sandboxed worktrees; incidents re-verify and close, reopen (bounded) or escalate; the loop's only child-gate decision is REJECT. _Residual: the live execution run is owner-deferred (B-FR-022, quickstart §5) — fixture-tier acceptance per 023b GATE 1 Q8, recorded not blocking; Detect is deliberately narrower than ARCHITECTURE §7's prose (triage signals only — CI, quarantined tasks, error budgets, deploy liveness deferred past P4, banner records it)._
- [x] **FR-502** repair `code_fix` as brownfield child runs; risk-classed ops actions — **closed 2026-11-19; both clauses delivered — code-fix clause (023b, re-verified green 2026-11-19), ops clause risk-classed 2026-11-19 (classification pure; HARD-from-birth gate conjunct + reprice suppression behind `maint-risk-class`; classes surfaced in gate context and incidents table), re-verified green (`tests/maintenance/` 502 fast + 85 temporal)**: ops actions are proposals (`rollback|restart|scale`), never executed (023a GATE 2 stands — execution stays never; `OPS_REFUSAL_OUTCOME` pinned by tests); the ops adapters stay deferred past P4 (the taxonomy grows when an adapter earns a lower class); the 2026-11-19 honest-partial recording is superseded by this landing. Spec: `docs/superpowers/specs/2026-11-19-fr502-ops-risk-class-design.md`.
- [x] **FR-503** confidence-gated repair approval; timeout = inaction — **closed 2026-11-19; gate half landed (023a, 2026-11-15), execute half landed (023b, 2026-11-15), re-verified green on the post-024 tree (`tests/maintenance/` 492 fast + 83 temporal)**: the SOFT repair gate (auto-approve only above threshold, strict `>` per R8; silence past `gate_timeout_hours` is `timed_out`, never approved — SC-003) and the HARD detect-escalation gate, both decidable through the existing inbox verbs. Re-verification (probe + verify) closes, reopens (bounded by `--max-reopens`) or escalates; a repair child silent past its timeout is cancelled and times out, never approved.

### Interfaces (FR-600)

- [x] **FR-601** dashboard fleet/spine/inbox — **closed by the v5 console (round 018, 2026-10-29)**: six screens over the `@kroker/ui` library — Fleet (`/fleet/summary` read: arm, traversals, outcome, pending gates), the decision inbox (`interfaces/dashboard/frontend/src/features/inbox/`, spec 010 — resolves clarify answers, gate decisions, merge overrides and escalations), the run page as a tab host (Graph observe canvas, Board kanban, Cost in the run rail), the Graphs catalog + Design editor (`/graphs`, `/graphs/:sha`), Compare (`/compare`, benchmark arms × graphs + the rework heatmap over `$SDLC_RUNS_ROOT`) and Interfaces (`/interfaces`, the harness containment matrix). The old "Gates tab not built" residual is superseded: v5 retired the placeholder (ruling G7 of spec 002) and surfaces pending gates where the operator works — the run rail, the run header and the cross-run inbox. Vue 3 frontend over a FastAPI backend serving live Temporal state (E-10, 2026-08-18); closed runs render from `run_summary()` within Temporal's retention window; older history would need a store (OQ-13). The `http` provider is the default, `VITE_API=mock` selecting the in-memory one (E-89); the mock replays the recorded read fixtures (read-routes rule 4).
- [x] **FR-602** MCP server (list/detail/inbox/answer/decide/start) — **closed by E-11 (round 022, 2026-11-14)**: the Rust `rmcp` server under `interfaces/mcp/` over a Python verb bridge (`src/sdlc/operator/bridge.py`) that re-exports `sdlc/operator/tools.py` — the twelve verbs over stdio, writes approval-gated through E1 form elicitation or E2 MRTR `input_required` with a sealed single-use state, byte-parity pinned by the real-binary suite (`tests/test_operator_mcp_parity.py`). Spec: [`.specify/specs/022-mcp-channel-adapter/`](.specify/specs/022-mcp-channel-adapter/). _Residual: never yet exercised against a live MCP client or a live Temporal dev-server — the parity suite pins the real binary offline; quickstart manual steps 1–5 are the operator's run (recorded in `8b66f4f3`)._
- [x] **FR-603** CLI — `start/status/inbox/answer/approve/revise/reject/benchmark`
      live (`revise` landed with E-7; gate rounds are now derived from the pending item,
      not typed by the operator; the cross-run `inbox` verb is live — the earlier
      "missing" note was stale, spec 010 N7).
- [x] **FR-604** stateless shells, no interface DB — true for CLI. _Narrowed 2026-11-22 by ADR-26:_ run state only through Temporal; objects with no run (projects, people, chats, automations, connections) through the control-plane API (E-93). No surface owns a database.

### Governance & ops (FR-700)

- [x] **FR-701** run-level budgets — research ships the FIRST run-level counters (`max_searches`/`max_fetches`/`max_cost_usd`), stage-scoped and enforced inside the tools; E-19 remains the general version. _Landed (E-33):_ run-level token/cost counters in `RunSummary.roles` + a `run_budget_usd` budget gate that escalates through the FR-301/302 gate machinery on crossing (approve = one more increment, reject = `rejected:budget`). Stage-scoped research budgets (FR-107) unchanged. _Budget at start (2026-10-06, spec 011):_ the budget is settable when a run starts (CLI `--budget-usd`, the dashboard start form; an explicit 0 is rejected); the gate counts priced planning-agent spend only — coding-harness, crew and research-stage spend is not counted (the Cost tab shows total vs counted; a card is filed). "E-19 remains the general version" now means: per-phase budgets (FR-922/E-55) and a pre-run estimate, neither built.
- [x] **FR-702** claim-check `ArtifactRef` / 2MB discipline — _Closed 2026-11-20 (E-92):_ `get_task_diff` stores the full untruncated patch (`kind: "diff"`, `<root>/<run_id>/diffs/<label>.patch`) and returns `sdlc.vcs.models.CodeArtifact` (files/renames/stat inline + `patch_ref`), prompt consumers materialize through the bounded `artifacts/read.py::load_diff` read-back, `AnalyzeResult.integration_diff` and `HarnessRunResult.diff_ref` carry the artifact, and `sdlc.converter.sdlc_data_converter` (`MAX_PAYLOAD_BYTES` = 2MB) refuses oversized payloads at the one serialization chokepoint on every client and worker.
- [ ] ⚠️ **FR-703** egress policy — **research is the pipeline's first outbound egress, and it arrives before the egress policy.** _Partially landed (2026-07-24, E-15/E-16):_ the `pre_tool` hook now exists and denies out-of-worktree writes, recursive deletes, agent-config rewrites, and non-allowlisted hosts (tool-level); approval escalation for `action: escalate` rules lands via the same hook (E-17). Egress is still env-allowlist + tool-level only — network-level egress and the OS/container tier remain open (E-21).
      _2026-08-08 (E-41a):_ `OsvAdvisorySource` adds the pipeline's **second** declared outbound egress after research (FR-107) — declared, opt-in, and off by default. It is still env/tool-level only; E-21 remains the network tier.
- [x] **FR-704** observability export (`events.jsonl` + `report.html`) — landed with the retro stage (E-32, folding E-22/E-23): `src/sdlc/observability/export.py` renders both, and the `export_run_artifacts` activity (`src/sdlc/observability/activities.py`) writes them per run. _Corrected 2026-09-11: this row said "no `observability/` module" after the module had landed._

### Context & continuity (FR-800) — _documented in PRD 2026-07-25, no new scope_

Live since P1, never written into the PRD until now. Listed so the family reads
as tracked rather than accidental.

- [x] **FR-801** per-role `context_budget_tokens` enforced at prompt assembly (`models.py:496`).
- [x] **FR-802** `max_session_resumes` with stack-mismatch override (`feature.py:211,695`).
- [x] **FR-803** `ValidationContract` frozen at planning (`models.py:184`).
- [x] **FR-804** materialized diff for clean-context validators (`activities.py:502`).
- [x] **FR-805** `HandoffSummary` task→task continuity (`models.py:202,275`).
- [x] **FR-806** prompts as versioned assets in the memo hash — **closed 2026-11-19; both clauses verified on today's tree**: prompt bytes are hashed into `content_key` (`PROMPT_SHAS` = sha256 over `agents/<role>/instructions.md` bytes — 17/17 registry↔file match live-verified; `role_host._cached_stage` feeds `PROMPT_SHAS[stage]` into the key and a one-byte prompt edit flips it — E-2/E-3 ✅), and the edit → offline eval → deploy loop is E-4 ✅ (`sdlc eval <role>` A/B-scores a working-tree `instructions.md` against a committed one; the gate's `prompt_sha` joins `BenchmarkRecord.prompt_sha` over the same bytes, pinned by `test_prompt_sha_matches_the_registry_hash`). _Found and fixed in the same round:_ the E-2 pin (`test_prompt_shas_did_not_move`) had sat red on `main` since the 2026-10-19 FR-041 sweep (`31b27dce`) moved all eight pinned prompts (trailing-newline normalisation) with no pin refresh — literals refreshed to today's bytes, and the test now states the FR-806 rule: a deliberate prompt edit refreshes the pin in the same diff, so a red always means an unnoticed move.

### Assessment, Tier 0 — triage (FR-900) _(new scope; PRD v1.1)_

- [x] **FR-901** triage stage → `RepoTriage` + readiness verdict; completes on repos that do not build (E-42). _The `RepoTriage` artifact landed with E-41 (2026-08-06); the stage and the readiness gate landed with E-42 (2026-08-08) — `TriageWorkflow` pins a commit, fans out the seven deterministic signals, and `compute_readiness` produces the verdict. Completes on repositories that do not build: the build probe reports `not_ready` dimensions, not an error._
- [x] **FR-902** hygiene signal set via FR-108 adapters, one implementation
      per signal — **seven of seven landed**: build probe, secrets (incl.
      client-bundle reachability), baseline practice (E-41), plus dependency
      health, generator-scaffold/dead code, framework-default misconfig, and
      size/duplication outliers (E-41a–d, 2026-08-08). **Extended cross-tier by E-46 D2 (2026-08-12):** an assessment signal that duplicates a triage signal **cites** it by `finding_identity` and copies nothing. Two follow-ups from E-49 RD5: an SS1 v2 separating `authn_authz` into distinct authentication and authorization signals, and a monitoring-presence signal so the observability control family has a deterministic source.
- [x] **FR-903** readiness gate blocking Tier 2, overridable by audited decision (E-42). _The gate resolves through the existing FR-301/302 machinery (now in `GateHost`); a verdict that is not READY opens a `readiness` gate, and an APPROVE records a `ReadinessOverride` on the artifact. E-42's admission rule was `verdict is READY or override is not None` (tightened by E-45 — see below)._
      _2026-08-10 (E-45):_ the rule is now one function at two strictnesses
      (`triage/admission.py`). Tier 2 requires `approved_by == "human"`, so a
      `policy` (gate OFF) or `timeout` approval no longer admits an audit; Tier 0
      keeps the broader rule for the build-economics reason `backlog.admitted`
      documents.
- [x] **FR-904** `mechanically_fixable` → brownfield child runs + before/after re-triage (E-44). Landed: `TidyUpWorkflow` turns accepted MECHANICAL findings into seeded `FeatureWorkflow` child runs (one PR each), then re-runs triage against `build_verification_branch`'s composite tree and records `compute_delta`.

### Assessment, Tier 2 — capability & risk audit (FR-910) _(new scope; PRD v1.1)_

- [x] **FR-911** `AssessmentWorkflow` EDCR DAG, report-after-assess, no
      phase-status file (E-45) — **closed 2026-11-19; all four SHALL clauses verified
      on today's tree**: the durable workflow executes init → scan → discover →
      assess → (gate) → report → generate → finish over a repository pinned at a
      commit (`workflows/assessment.py:799`, worker-registered (`worker.py`, `get_worker_activities()`; the line has moved since this was written),
      CLI-started `cli.py:889`); phase state lives in workflow history with no
      tracked status file — deviation (b), replay-pinned
      (`tests/test_assessment_workflow_e2e.py:286`); `report` runs _after_ `assess`
      — deviation (a), pinned at the call site (`assessment.py:832`) and
      `tests/test_assessment_models.py:54`; and `enrich`/`gate` are not phases — the
      gate is FR-917's `GateHost` seam between ASSESS and REPORT (E-50 GD1/GD2),
      and `/enrich` exists in code only as E-56's owed declared input. Three phase
      bodies remain stubs by design, owned on their own rows: REPORT/GENERATE by
      E-52 (FR-921, folding into FR-704), FINISH by E-51 (FR-918) — each reports
      `not_collected` naming its owner (`PHASE_OWNER`, FR-915), and
      `terminal_status` derives `assessed:partial` on an admitted run. _Shell landed
      2026-08-10 with six of seven bodies stubs; E-46 scan, E-48 discover, E-49
      assess filled their bodies (stub count six → three); the E-50 gate landed
      2026-09-02 — full history in the log._
- [x] **FR-912** deterministic scan memoized on `(tree hash, signal version)`; cross-source confidence (E-46). **All three plans landed (2026-08-12, 2026-08-13).** The memo key is `(tree_hash, signal_version, rules_sha)` — `rules_sha` beyond the specified two terms, hashed transitively over shared rule modules and consumed signals, because a hand-maintained version int misses a real input (spec D10). All thirteen signal rows report and every body computes or inherits; `OWED_BY` is empty. Cross-source confidence is live and derived (D8), and now reaches HIGH: S2 and S4 produce, so S5 can merge three or more distinct sources.
- [x] **FR-913** `CapabilityMap` with stable ids + coverage floor + orphan classification — **also satisfies FR-102** (E-47a/E-47b/E-47c/E-48). **All three plans of E-48 landed 2026-08-15**, wiring the complete discover phase into `AssessmentWorkflow`: context building, baseline dispositions, identity lock, finalize with attribution/decomposition/ownership, proposer judgment, quote/ref verification, citation guard, blueprint comparison, and derived domain model. **Identity half landed 2026-08-08 (E-47a):** surrogate `BC-NNN` ids, weighted-Jaccard re-attachment, audited `IdentityCorrection` (`src/sdlc/capability/`). **Coverage floor + orphans landed 2026-08-13 (E-47b):** attribution and orphan classification in `src/sdlc/assessment/discover/`. **L2 + entity ownership landed 2026-08-14 (E-47c):** `decompose()` and `assign()` in `src/sdlc/assessment/discover/`.
- [x] **FR-914** byte-exact quote verification against the pinned commit, fail-closed — shares FR-107's verifier (E-43). **Landed 2026-08-06 (E-43) and fully closed 2026-08-15 (E-48 plan 3):** `verify_discover_refs` byte-verifies every evidence path and quote against the pinned commit using `Profile.VERBATIM_BYTES` before dispositions are applied, and a citation guard fails closed if the fabrication rate exceeds 0.10.
- [x] **FR-915** `not_collected` / `unknown` vs measured value (E-40). **Closed 2026-11-21 — both halves verified:** contract half `src/sdlc/measurement.py`; triage half landed with E-41 — `SignalResult.collected` is a `Measurement`, and a `not_collected` signal cannot carry findings (`triage/models.py:61-73`). _Contract half landed 2026-08-06 (`measurement.py`, retrofitted onto `CoverageReport`/`SecurityReport`/`claim_survival_score`; `QAReport.coverage_pct` deleted) — see spec `docs/superpowers/specs/2026-08-06-measurement-and-shared-grounding-verifier-design.md`. (The triage half was then deferred to E-41, which landed it.) The load-bearing case was the SARIF-malformed-reads-as-clean hole on the absolute floor. **E-44 adds a second consumer:** `compute_delta` reads `SignalResult.collected.state` and emits `UNVERIFIABLE` whenever a side did not collect, so a triage that timed out on the after side cannot read as "all findings fixed"._ **Diff-scoped gates adds three consumers:** `ScopedLintReport`, `ScopedTestReport` and `ScopedSecurityReport` carry `CollectionState`, and a delta that cannot be computed never reads as zero introduced.
- [x] **FR-916** STRIDE + vuln classification + control coverage + composites with 1–3 specific drivers (E-49). **Per-capability half landed 2026-08-16 (Plans 1 and 2):** deterministic baseline composites, severity, factors, rules_sha, memo caching, lifted quote verifier to `assessment/verification.py` (RD6), proposer models and contracts, `render_risk_prompt`, `apply_judgment` with layer-scoped degradation (RD7), `risk` role, memo seam and cache key extension (P2-D3), and `verify_risk_refs` activity. **Plan 3 landed 2026-08-17 (the system view):** the capability→capability projection over `attribution.graph.edges`, shared vulnerabilities keyed on the path-excluded weakness class, bounded cascades from high-security-composite origins, and trust-boundary and privilege-escalation candidates enumerated by code and dispositioned by the proposer. Known limit, stated and tested: escalation chains are authentication-gated, not authorization-gated, because RD5 leaves Authorization with no scan source.
- [ ] ⚠️ **FR-917** risk thresholds as deterministic gate checks; FP dispositions as audited overrides (E-50). _Landed 2026-09-02 (E-50):_ the two live clauses — unaccepted confirmed vulnerability and high-criticality testability blocker — are computed by pure code (`assessment/gates/`) into a `RiskGateReport` that gates the workflow on BLOCK, and dispositions persist across re-runs as audited FR-304 decisions (`src/sdlc/dispositions/` + `sdlc risk dispose`). ⚠️ remains: the composite-threshold clauses (BLOCK ≥ 0.8, WARN 0.6–0.79) are implemented per-capability but carried in `deferred` until E-56 — the roadmap's own RD3 note, now enforced in code rather than merely documented.
- [ ] ⚠️ **FR-918** acceptance criteria computed by code, not self-asserted; cross-reference integrity **absolute** (E-51). _Landed 2026-11-21 (E-51):_ the pure `assessment/finish/` package computes the 14-criterion manifest as `CheckResult`s under FD11's three-state rule (producer phase absent ⇒ owed; a measured producer with a `not_collected` sub-artifact ⇒ evaluated fail carrying the reason; measured inputs ⇒ pass/fail by predicate), the four **absolute** cross-reference domains over typed ids (`xref:bc_ids` / `vulnerability_keys` / `capability_edges` / `threat_vulnerability_keys`, FD15), and the seven per-phase exit checks, merged by `evaluate_finish` into one `FinishReport`; `AssessmentWorkflow._finish` runs it inline per FD16 — zero new commands — behind FD13's short-circuit, with the blocked-gate path binding `risk_gate_skipped`; `PHASE_OWNER` lost its FINISH entry — stubs three → two (REPORT/GENERATE, both E-52). Landing battery: temporal e2e tier 26 passed including the two finish-e2e cells, replay corpus 39 passed, ruff/format/mypy/file-size exit 0, fast tier red only on the two pre-existing worktree-path fixture reds. ⚠️ remains: c13 (the five role reports) is owed on every run until E-52 builds REPORT/GENERATE — the row flips `[x]` when the last criterion evaluates (the owner's close-out ruling).
- [ ] **FR-919** spec seeds → brownfield child runs; seed criteria become run acceptance criteria (E-53).
- [ ] **FR-920** re-assessment, incremental re-scan, per-capability risk delta as first-class output (E-54).
- [ ] **FR-921** evidence bundle: manifest + five role reports + verification status + gates + fix-run sessions (E-52).
- [ ] **FR-922** per-phase budgets; exhaustion escalates, partials marked partial (E-55).

### Service platform (FR-1000) _(new scope; PRD v1.1)_ — P8

_Rows re-aligned with PRD FR-1001…FR-1007 on 2026-11-22: the previous list (token vault, metering + billing, audit log, customer dashboard backend, webhook delivery under FR-1003…FR-1007) had drifted from the PRD's numbering and from the epic file._

- [ ] **FR-1001** tenancy by construction — namespace + store prefix + bank namespace; resolves OQ-4 (E-58). The control-plane store carries `company_id` from its first migration (ADR-26, E-93).
- [ ] **FR-1002** untrusted-code isolation — per-run container, non-root, network-level egress allowlist. **Precondition for any external tenant** (E-21 + E-57).
- [ ] **FR-1003** repository connection — VCS app install, short-TTL repo-scoped tokens minted per run and never persisted, PR-only delivery (E-59).
- [ ] **FR-1004** identity and authorization — authenticated surfaces, a real principal on every `GateDecision`, per-tenant roles. **Company half moves to P7 as E-94** (principals and roles in one company); SSO, per-tenant roles and remote MCP auth stay E-60.
- [ ] **FR-1005** metered cost attribution — per-tenant, per-run cost from the FR-701 counters, exportable, ceilings through the gate machinery (E-61).
- [ ] **FR-1006** deployment topologies — one artifact, on-prem single-tenant or hosted multi-tenant, configurable model provider (E-62). The key vault and per-run model proxy named by the v13 spec have no epic yet; closest fit is here.
- [ ] **FR-1007** retention and audited purge — per-tenant retention for evidence, transcripts and memory (E-63).

### Product outcome (FR-1100) _(new scope; PRD v1.1)_

- [ ] **FR-1101** `Hypothesis` at intake, gated before any code (E-64).
- [ ] **FR-1102** pre-registration freeze + hash, reusing FR-803 semantics (E-65).
- [ ] **FR-1103** metric → instrumentation → emitted-event traceability via the FR-106 mechanism (E-66).
- [x] **FR-1104** `DeployPlan`/`DeployReport` — **closes DAG stage 13 for all runs** (E-67). Delivered on `feat/deploy-contract`; spec `docs/superpowers/specs/2026-08-06-deploy-contract-design.md`.
- [ ] **FR-1105** hosting + analytics adapters, one reference each; no substrate reimplementation (E-68/E-69).
- [ ] **FR-1106** durable observation window → collect → evaluate → keep/kill/extend gate (E-70). See **OQ-9**.
- [ ] **FR-1107** PoC mode: bounded, disposable, marked so it never accrues as debt (E-71).
- [ ] **FR-1108** `inconclusive` is a valid verdict; never a favourable read on insufficient data (E-70).

### Pipeline as data (FR-1200) _(new scope; PRD v1.2 2026-09-12)_

- [x] **FR-1201** typed `PipelineGraph` + node-type registry; nodes carry `RoleConfig`/`GateConfig` verbatim; ports typed by existing model name; `content_sha()` excludes canvas cosmetics (E-72). Landed: E-72 landed the schema, `content_sha()`, YAML io and the seed registry with the `ports_compatible` rule, and E-73's `validate.py` rejects incompatible edges; E-74 projects `node.role` into the run config (a run-level override wins); E-77 completes the registry's stage mapping — every shipped type's `canonical_stage` is self-checked, and unmapped or unregistered types resolve visibly to `unknown`.
- [x] **FR-1202** pure `GraphRouter` + single-source `validate.py` — branching, round-based stale-input invalidation, per-edge `max_traversals` → ESCALATED; legality never reimplemented in the frontend (E-73). **Closed 2026-11-21, all three consumers verified in code:** the interpreter builds its router from the pinned graph through `validate.from_graph` (`workflows/graph.py:155`) and `GraphDispatcher` drives `GraphRouter` (`workflows/graph_dispatch.py:47,114`; router stale/region-invalidation and `ESCALATED` at `graph/router.py:263,325,343`); the API and catalog validate through the same function (`workflows/graph_catalog.py:185`, `dashboard/graph_wire.py:326`, `POST /graphs/validate`); the canvas calls that endpoint (FR-1205).
- [x] **FR-1203** `GraphWorkflow` replaces `_pipeline` big-bang; `default.graph.yaml` reproduces today's stage sequence; graph pinned as workflow input for the run's lifetime. Cutover by **grace-retention** — OQ-10 resolved 2026-09-12 (E-74). Landed: GraphWorkflow serves every new run. **Deletion done 2026-11-10 (round 020):** FeatureWorkflow is gone, its replay fixtures re-baselined from GraphWorkflow, and closed legacy rows surface through the fleet's legacy partition.
- [x] **FR-1204** dashboard graph queries beside the existing run queries — `graph_view` query, `/runs/{id}/graph`, `/runs/{id}/graph_state`, `/graphs/validate`; content-addressed `graphs/<sha>.yaml`, no graph DB (E-75, landed backend-only; canvas wiring is a follow-up).
- [x] **FR-1205** canvas — one renderer, run mode + edit mode; editing a running graph disabled by design; validation via FR-1202. **Closed by the v5 console (round 018; re-checked against code 2026-11-03):** one renderer — `GraphCanvas` (`@kroker/ui/components/graph_canvas/`) serves both the run mode (the Observe canvas in `RunView.vue`) and the edit mode (`DesignView.vue:12`); edits are content-addressed (`graphs/<sha>.yaml`, FR-1204) and a run pins its `graph_sha` for its lifetime (FR-1203), so a Design edit cannot touch a live run; validation is the FR-1202 single source — the Design store calls `POST /graphs/validate` (`graphEditor.store.ts:97`); the run-mode gate action draws the pending item's card over the canvas (CONSOLE-5, spec FR-021), verified in the round's Playwright tier (clauses 243/9/0, verification.md).
- [x] **FR-1206** `canonical_stage` on every node type + `graph_sha` per run; unmapped types record `unknown` (E-77). Landed: `graph_sha` on run summary, live state, benchmark records and a per-run pointer; unmapped types mark `unknown`, never dropped; the fail-edge fix axis is derived but absent until graph-expressed fix loops (E74-OQ-3).

### Component library (FR-1400)

- [x] **FR-1400** component library — `interfaces/ui/` holds presentation components that import no domain type; the dashboard's `src/adapters/` map `Run`/`InboxItem` onto display primitives (E-89, 2026-09-06).
- [x] **FR-1401** every component carries a clause contract co-located with it (`<name>.md` beside `<Name>.vue`, cited by both test tiers) (E-89).
- [x] **FR-1402** every component carries at least one named profile, rendered by the showcase route (E-89).
- [x] **FR-1403** presentation clauses are verified in a real browser — Playwright against the showcase profiles and the assembled SPA on the mock provider (E-89).
- [x] **FR-1404** design tokens are the only place a colour, size or font literal appears; names are semantic per the canvas at `records/2026-09-05-console-restyle/` (E-89).
- [x] **FR-1405** the showcase is exportable as a Claude Design preview bundle (`npm run ds:bundle` → `interfaces/ui/dist-ds/`) (E-89).
- [x] **FR-1406** the Node toolchain is gated in CI — one wrapper, `python scripts/check_ui.py`, invoked identically by `ci.yml` and `scripts/verify.py` (E-89).

### Console (FR-1500) _(new scope; PRD v1.3 2026-11-22)_ — P7

Detail and ordering: [`docs/roadmap/console.md`](docs/roadmap/console.md). Source: `docs/reference/kroker-ui-spec-v13.md`.

- [ ] **FR-1501** projects — people + goal + bound repos/tools; every item, chat, decision, artifact and metric carries its project (E-93, E-95).
- [ ] **FR-1502** decisions routed to roles — per-project "Who decides" table, first answer wins, real principal recorded, unanswered tool escalation = deny (E-94, E-96).
- [ ] **FR-1503** plain-language decisions — lead, facts, outcome per answer, technical details; one card on every surface (E-96).
- [ ] **FR-1504** chat threads; Kroker proposes, a person confirms — typed action set over the operator verbs (E-98).
- [ ] **FR-1505** work items with provenance — source, external ref, project, waiting-on (E-97).
- [ ] **FR-1506** live session, steer at tool boundary, pull to local / push back (E-100, E-101).
- [ ] **FR-1507** draft → measure → publish for pipelines and agents; simple view over `canonical_stage` (E-102, E-103).
- [ ] **FR-1508** shadow first; `agent.custom` with typed outputs (E-104).
- [ ] **FR-1509** layered configuration company → project → agent, ADR-6 at choice time (E-103).
- [ ] **FR-1510** agent builder; read-only dry-run on stored inputs (E-107).
- [ ] **FR-1511** harness catalogue; install = adapter + one verified case (E-106).
- [ ] **FR-1512** automations — trigger, action, identity, budget owner; shadow; `intake.issue` (E-109).
- [ ] **FR-1513** proposals measured before applied, through the prompt gate (E-105).
- [ ] **FR-1514** connections, bindings, agent access (E-108).
- [ ] **FR-1515** cross-run read surfaces — artifacts, memory (blocked on OQ-11), metrics with decision wait time (E-99).

---

## 3. Non-functional requirements (PRD §7)

- [x] **NFR-1** Durability — Temporal-native.
- [x] **NFR-2** Scale / two pools — two capability pools (E-91, round 024): core `ai-sdlc` plus `KROKER_HARNESS_QUEUE` harness, routing off by default; five-pool form AP-2.5b.
- [ ] — **NFR-3** Latency (5s/2s) — untested, not falsifiable from code.
- [x] **NFR-4** Auditability — Temporal history reconstructs runs, the `events.jsonl`/`report.html` export exists (FR-704, E-32), and claim-check is load-bearing for sessions and diffs (FR-702, E-92).
- [ ] ⚠️ **NFR-5** Security — env allowlist done; `pre_tool` hook landed (2026-07-24, E-15/E-16, tool-level destructive-action + egress denial); OS user, container, network-level egress, scoped-cred injection still absent (E-20/E-21).
- [x] **NFR-6** Reproducibility vs memoization — watermark-pinned recall + content-addressed cache. _Pinning is exact on `fake` (entry-count cutoff) and a `mentioned_at` cutoff on `hindsight`, which has no point-in-time read: memories retained after the freeze cannot enter a stage input, but ranking is still contaminated by them and post-freeze consolidation can mint observations carrying pre-freeze timestamps. `2026-08-02-hindsight-real-integration-design` §2.1._
- [x] **NFR-7** Portability — `MemoryConfig.backend` defaults to `fake`; real Hindsight client for self-hosting, verified against a live container by `tests/test_hindsight_live.py` (the client shipped before 2026-08-02 implemented an invented API and could not have worked).
- [ ] **NFR-8** Tenant isolation proven by adversarial cross-tenant read/recall test — no tenant concept exists yet (E-58).
- [ ] **NFR-9** Hostile input — the factory still assumes repositories are its own: the build scripts, test code and manifests of a connected repo are attacker-controlled and executed (E-57). **Rule:** a change that executes a foreign repository's code must say so here. **Exceptions, both operator-run only until E-57/E-21:** **E-41's build probe** is the first stage that knowingly executes a foreign repository's code (bounded, in a throwaway clone, as the worker user with network access); **E-44's tidy-up fix runs** widen it to the repository's own build and test commands, as governed `FeatureWorkflow` children. Every Tier 0/2 scan, discover and risk increment since (E-46 plans 1–3, E-47b/c, E-48, E-49 plans 1–3) executes none: they read blobs at the pinned commit (`git show`), parse committed reports, or project from already-built artifacts.
- [ ] — **NFR-10** Assessment reproducibility — not falsifiable until runs exist. **Deterministic half asserted:** every pure assessment module carries its own byte-identical-across-input-order assertion in its own test file (scan signals via `test_every_pure_signal_module_is_order_independent`; discover, risk and `assessment/verification.py` modules, `build()`'s system view, and `change_scope.py` via `test_delta_is_order_independent`). The fused-layer (proposer) variance half needs measured runs (E-41/E-46 own the deterministic side).

---

## 4. Success criteria (PRD §8)

- [ ] — **SC-1** ≥80% runs reach merge gate unattended — **measured, missed (R026 0.60).** Aggregated by `src/sdlc/benchmarks/sc_rollup.py` / `sdlc benchmark score` over the benchmark matrix (§9.8, E-34).
      **Named cause fixed 2026-12-27 by 029 (T304, Q2):** the tests verdict now comes from the contract test's own exit, with each command run separately and probes kept as diagnostics. The target is not yet measured; the next fleet run measures it.
      **Measured at R025 (2026-11-18, fleet report §SC-1)**: n=6 scored
      runs at one commit — **0 unattended; rate n/a (missed)**. Every run's
      stage gates were decided by the attendant (owner ruling: on-call
      stand-in, interactions counted); the 24 h soft auto-continue path
      never fired. An unattended-mode fleet needs either gates-off runs or
      multi-day parks — an owner decision for the conditional 026.
      **Measured at R026 (2026-11-19, `kroker-fleet-runs-026/
fleet-report.md` §SC)**: **0.60 (3/5, CI95 [0.15, 0.95]) — missed
      vs ≥0.80, +0.60 over R025's n/a-miss.** HARD-policy fleet, PRD rule
      (planned gates fine; escalations unplanned); SC-1-strict 0.0 by
      construction (the automated attendant is a non-policy decider). The
      two failing runs' 3 unplanned escalations are ALL the
      validator/collector-artifact class (green contract tests masked by
      malformed probes) — without it SC-1 reads 5/5.
- [x] **SC-2** ≤15 min operator time — **measured, passed (R026 1.47 min)**.
      **Measured at R025 (2026-11-18, fleet report §SC-2)**: n/a — the
      rollup's operator-time medians read retro `summary.json` exports,
      which benchmark-mode runs do not produce (backlog finding: the
      instrument's export path is unexercised by benchmark fleets).
      Companion disclosure: 87 automated attendant interactions, 0 human,
      across smoke + 6 scored runs; on-call latency seconds-to-minutes
      (20 s poll), one pre-attendant 2 h 45 m park.
      **Measured at R026 (2026-11-19, `kroker-fleet-runs-026/
fleet-report.md` §SC)**: **1.47 min median, shipped and all-scored
      rows alike (n=5, ≤15 target) — PASSED**; the export-path gap is what
      026's FR-001..005 fixed (the rollup reads the runs root; 5/5
      summarized). HARD policy, automated attendant, 0 human interactions
      fleet-wide.
- [x] **SC-3** fix-loop success ≥70% — **measured, passed (R026 0.773 / 0.842-corrected).** Aggregated by `src/sdlc/benchmarks/sc_rollup.py` / `sdlc benchmark score`; fix-loop attempts vs resolution per stage is the E-36 heatmap (§9.8).
      **Measured at R025 (2026-11-18, fleet report §SC-3)**: **0.385 (5/13
      loops, n≥floor) — missed.** Escalations ended in approve-to-proceed,
      not repair; scored set 0/6 successes (best oracle 0.861, blocked at
      `lint_clean` alone).
      **Measured at R026 (2026-11-19, `kroker-fleet-runs-026/
fleet-report.md` §SC)**: **0.773 (17/22) as printed; 0.842 (16/19)
      FR-004-corrected (the rollup counts the smoke's 3 loops — disclosed
      defect, backlog card) — PASSED vs ≥0.70, +0.388/+0.457 over R025.**
      Partition: **SC-3-lint 1.00 (6/6)** — every per-task lint loop
      resolved in-loop (025: lint struck only at merge, blocking 3/3
      merge-reaching runs; 026: 0/4 blocked); SC-3-non-lint 0.769
      corrected. The 3 unresolved loops are all the
      validator/collector-artifact class.
- [ ] — **SC-4** repeat-clarification <10% by run 10 — needs reflect wiring (FR-404) + runs. **The per-run signal now accrues:** the retro stage (E-32) emits a `RunSummary` carrying `clarifications[].answered_by` (`human`/`suggested`/`unanswered`) on every terminal path. The cross-run _aggregation_ into a repeat-clarification rate remains the benchmark's job (§9.8), via the memory-on cells that generate the run-10 series.
      **Aggregation landed** (`src/sdlc/benchmarks/sc_rollup.py`, `sdlc benchmark score`).
      **Measured at R027 (2026-11-21, `kroker-fleet-runs-027/fleet-report.md` §SC):**
      **1.00 @ n=7 — MEASURED, MISSED** (target <0.10). 54 clarifications
      across 5 memory-ON + 2 OFF runs, every one human-answered (deterministic
      attendant; 39 answers from a pinned map, 15 clarifier-suggested on the
      scored runs — 61 fleet-wide incl. the quarantined attempt).
      Questions-per-run did not dry with the warming bank (ON: 6, 6, 7, 9, 8;
      OFF: 8, 10). Two named causes: the proxy cannot move under an attendant
      (any asked question records `human`; the auto-accept path exists only
      under clarify-OFF), and recall did not suppress repeat questions on this
      case. The memory-sensitive signal is questions-per-run, which no rollup
      row charts — backlog card filed.
- [x] **SC-5** zero deploys past a failed **absolute** check — empty/vacuous-task bypass fixed, absolute failure is terminal, and the `security_no_critical` floor is now emitted by the `security_scan` activity and wired as an absolute merge-gate check (`feature.py:807,818`). `tests/test_security_floor.py` asserts a critical finding blocks deploy. Text unchanged by diff-scoped gates (2026-09-11): its absolute checks are FR-106's amended ones, judging the change against the pinned base.
- [ ] — **SC-6** soft-gate override <5% — mechanism exists; not measurable without runs + reflect. **The per-run signal now accrues:** the retro stage (E-32) emits `RunSummary.gates[]` with `policy`/`decided_by`/`confidence`/`overrides` (ARCHITECTURE §10 calibration compare). The cross-run _aggregation_ into an override rate remains the benchmark's job (§9.8). **Cause fixed (028-calibration-cold-start, 2026-12-27):** the cold-start deadlock no longer forces every SOFT gate to ask forever - trust is earned from scored outcomes at the gate's threshold; the measurement itself is still owed (Q3/T306).
      **Aggregation landed** (`src/sdlc/benchmarks/sc_rollup.py`, `sdlc benchmark score`).
      **Measured at R027 (2026-11-21, `kroker-fleet-runs-027/fleet-report.md` §SC):**
      **1.00 @ n=34 — MEASURED, MISSED** (target <0.05; SC-6-advisory 0.147
      @ 5/34). A full SOFT-policy fleet (every gate soft) for the first time;
      every one of the 34 soft gates escalated to the attendant because the
      calibration ledger was and stayed empty — **the cold-start deadlock**:
      auto-approve requires a calibrated bucket (≥20 samples), samples only
      accrue from auto-approved SOFT gates, so an empty ledger can never
      bootstrap and SOFT is effectively HARD from cold. MergeVerdict was
      consulted under SOFT for the first time (merge gates escalated like the
      rest). Backlog card filed (seed path or bootstrap rule).
- [ ] — **SC-7** grounding integrity: 100% of `grounded` findings re-verify byte-exact, zero fabricated path/line refs — **the assessment product's SC-5**: one violation is a defect, not a percentage. Mechanism is E-43 / E-48 (2026-08-15): zero fabricated references is now computed and enforced on every run via the citation guard in `verify_discover_refs`, not only sampled.
- [ ] — **SC-8** capability coverage ≥90% with classified orphans on ≥80% of readiness-passing repos — needs **E-47a + E-47b** (the coverage floor and orphan classification are E-47b; it needs E-47a's identified capability set to classify against) + a corpus. Not E-47c. **(2026-08-14):** E-47a/b/c are all done; the blocker narrows to a corpus of readiness-passing repos.
- [ ] — **SC-9** remediation efficacy: reduced composite for the targeted capability in ≥80% of accepted items, no new critical — needs E-54's delta.
- [ ] — **SC-10** assessment economics per repo-size band — needs E-55 budgets + runs; without this the work cannot be priced. _(2026-10-06, spec 011):_ unchanged by 011; still waits on E-55 per-phase budgets and measured runs per repo-size band.
- [ ] — **SC-11** ≥95% of experiments decided by the pre-registered rule with no _unaudited_ post-hoc change — needs E-65.
- [ ] — **SC-12** 100% of hypothesis metrics traced to an emitted event before the deploy gate — needs E-66.

---

## 5. User stories (PRD §5)

- [ ] ⚠️ **US-1** clarify + one-click suggested answers — CLI clarify + suggested-answer auto-accept ✅; dashboard delivery ✅ (the decision inbox renders an `accept` action when a card carries a suggestion, `interfaces/dashboard/frontend/src/shared/decisionCard.adapter.ts:53`; spec 010); MCP delivery ✅ (`answer_question`, `src/sdlc/operator/tools.py:491`, E-11). **Slack is the one gap:** `channels/` holds only the contract, inbox and transport, and Slack appears solely in a docstring (`channels/contract.py:142`). _Corrected 2026-11-21: the row said "no dashboard/Slack/MCP delivery"._
- [x] **US-2** approve/revise architecture spec — REVISE loop with recorded identity.
- [x] **US-3** task escalation → retry-with-guidance/quarantine — guidance reaches same harness session.
- [x] **US-4** per-project gate config (hard/soft + threshold) — `GateConfig`, no code change.
- [x] **US-5** dev/reviewer different model family; registry rejects same-family — enforced at boot, against `dev` (the role that actually codes) since `2026-07-16-registry-drives-every-role`.
- [x] **US-6** stakeholder one-screen fleet view — `GET /api/runs` plus the `/api/events` SSE stream (E-10).
- [x] **US-7** conversational gate approval — chat agent shipped (E-86, 2026-08-20); MCP server shipped (E-11, 2026-11-14: Rust `rmcp` server under `interfaces/mcp/` over a Python verb bridge re-exporting `sdlc/operator/tools.py`, approval-gated writes). Both halves live.
- [x] **US-8** client connects a repo → readiness verdict + checkable hygiene list (E-41/E-42/E-43/E-44). _Both halves ship: the readiness verdict + `sdlc triage` (E-42), and the per-finding fix-backlog from `mechanical_backlog`, which lands on the `TidyUpReport` even when a repo is not admitted (E-44)._

- [x] **US-9** client approves a tidy-up backlog → PR per item + before/after delta (E-44). `TidyUpWorkflow` opens a `tidy_up` gate with the backlog rendered, `select_items` narrows it, each accepted item becomes one governed fix run, and `compute_delta` records the before/after.
- [ ] **US-10** assessor hands over a bundle whose every claim resolves to evidence (E-51/E-52).
- [ ] **US-11** product owner's decision rule frozen at approval, verdict computed against it (E-64/E-65/E-70).
- [ ] **US-12** platform engineer onboards an isolated tenant (E-57/E-58).

---

## 6. Architecture decision records ([docs/adr.md](docs/adr.md), indexed at ARCHITECTURE.md §12)

- [x] **ADR-1** Temporal owns state
- [x] **ADR-2** Pydantic AI proposers + harness CLIs
- [x] **ADR-3** `CodeArtifact` union (files|diff_ref) — built 2026-11-20 (E-92): `sdlc.vcs.models.CodeArtifact` rides the live path from `get_task_diff` (patch claim-checked); the propose-mode (`files[]`) arm is typed with no producer yet.
- [x] **ADR-4** Gates as policy-driven durable signal waits (revision loop included)
- [x] **ADR-5** Memoization + watermark; auditability/memoization split
- [x] **ADR-6** Anti-collusion review (model-family inequality, clean-context reviewer) — _the boot check validated `agents.yaml`'s `developer` entry, which nothing ran; `cfg.roles["dev"]` did the coding. Re-aimed at `dev` and the two registries mirror-checked at boot (`2026-07-16-registry-drives-every-role`)._
- [x] **ADR-7** Repairs execute through the factory — `MaintenanceWorkflow` starts seeded brownfield repair children for code fixes (`workflows/maintenance_execute.py:90` `start_repair_child`; `src/sdlc/maintenance/`; FR-501/FR-502 closed). Ops actions (`rollback|restart|scale`) are risk-classed proposals and never execute (023a GATE 2, FR-502), so autonomy never bypasses a gate; no ops adapter exists, past P4.
- [ ] ⚠️ **ADR-8** Interfaces as stateless shells — true for CLI. **Two documented exceptions, both deliberate:** the agent board API (E-78) serves durable cross-run state no live workflow holds (ADR-21); and the dashboard backend (E-10) holds an in-process fleet poller and subscriber set — not durable state, but not a stateless shell either. The poller exists because a per-request fan-out costs `N_clients × N_runs` while one shared poller costs `N_runs`. ARCHITECTURE.md §8 scopes the claim accordingly.
- [x] **ADR-9** Two worker pools by capability — built 2026-11-16 (E-91, round 024): core `ai-sdlc` plus `KROKER_HARNESS_QUEUE` harness, run-level routing off by default; the five-pool amendment stays plan (AP-2.5b).
- [ ] ⚠️ **ADR-10** Claim-check for large payloads — _diff claim-check + the 2MB mechanism built 2026-11-20 (E-92):_ `CodeArtifact` from `get_task_diff` + the `load_diff` read-back, and `sdlc.converter.sdlc_data_converter` (`MAX_PAYLOAD_BYTES` = 2MB) refuses to serialize at the chokepoint on every client/worker. _Still uncovered:_ proposer prompts are guarded, not claim-checked (1 MiB, non-retryable `ProposerPayloadTooLarge` before scheduling, 007); aggregate parallel-request overflow, in-activity agents.
- [x] **ADR-11** Deterministic DAG — holds for all 15 stages (§1, FR-101); the "6 stages absent" note predated them and was stale.
- [x] **ADR-12** Contract-first, clean-context validators — QA ✅ and review ✅ both clean-context. **(now complete)**
- [x] **ADR-13** Serial-by-default; resume-bounded; context by reference (`near_context_ceiling` wired).
- [x] **ADR-14** Integration by running branch (fully wired).
- [x] **ADR-15** Language-agnostic toolchain by marker file (`src/sdlc/toolchain/`) — Python reference adapter end-to-end; Go/TS/Rust are E-30a/b/c.
- [x] **ADR-16** Harness sessions as first-class, claim-checked artifacts (E-38).
- [x] **ADR-17** Containment as a declared harness capability — native inner, hook outer, fail closed (E-15/E-16).
- [x] **ADR-18** Triage precedes capability modelling — an unbuildable or structurally-illegible repo is reported as a precondition failure, never capability-mapped (FR-903, E-42). _The readiness gate enforces it; E-45's Tier 2 admission rule (`triage/admission.py`, `require_human=True`) refuses a non-human override, so a `policy`/`timeout` approval no longer admits an audit._
- [ ] ⚠️ **ADR-19** Deployment targets and analytics sources are adapters, not substrate (FR-1105, NG7, E-68/E-69). **Deployment half done** (E-67/E-68: `src/sdlc/deploy/adapters.py`, compose + script). Analytics half open (E-69). Unresolved consequence: **OQ-9**.
- [ ] **ADR-20** Pre-registration reuses `ValidationContract` freeze semantics (FR-1102, FR-803, E-65).
- [x] **ADR-21** Agent board as a durable projection; `authoritative_status` (workflow-written) vs `status` (agent-writable) keeps replay the source of truth (E-78).
- [ ] **ADR-22** A deterministic workflow of bounded ReAct agents — proposer roles gain read-only, commit-pinned repo tools inside a step budget; coordinator and swarm excluded _inside the chain_. **Amended 2026-11-11:** swarm mode is admitted as a second mode beside it (docs/adr.md). Decided 2026-10-11 from `docs/reports/Kroker Agent Architecture & Implementation Plan.md`; not built (AP-2…AP-4).
- [ ] **ADR-23** Kroker owns the role contract; the AI SDK is an adapter behind a `RoleRunner` port. Not built (AP-2.9; a second adapter is AP-6, only when a reason appears).
- [ ] ⚠️ **ADR-24** Evidence before verdict; code computes the verdict (`approve`, `tests_passed`, `plan_valid`). **The `plan_valid` half landed 2026-11-15 (FR-301):** `sdlc/validators/verdicts.py` — the evidence schemas' first consumer — computes it, and the plan gate's SOFT auto-approve conjunct requires it. `approve`/`tests_passed` (reviewer/QA) remain AP-3; architect validators remain AP-4.4. Already-recorded pieces of it: §7's `ReviewReport` field ordering, FR-205 validators.
- [ ] **ADR-26** A control-plane store (Postgres) holds what has no run to live in — projects, people and roles, chats, automations, connections; run state stays in Temporal and is referenced, never copied; narrows FR-604. Decided 2026-11-22 from the v13 console design; not built (E-93).

> **2026-10-11 — amendments to ADR-2, ADR-6, ADR-9 and ADR-12** (docs/adr.md) follow the same plan and are not built. **The ADR-6 `[x]` above is true of the mechanism and not of what it guarantees:** `check_adr6_families` compares provider prefixes, and on `main` the reviewer is `zai:glm-5.3` while `dev` is `zai-coding-plan/glm-5.3` — different prefixes, same model. FR-204 and US-5 inherit the same caveat. The amendment moves the check to the model id and widens it to every judge. **Ordering:** this is AP-1.0, ahead of any conclusion about the reviewer drawn from the benchmark — reviewer data from default-arm runs was produced on the developer's weights. **Landed 2026-11-11 (AP-1.0):** the check compares model ids over every judge (`reviewer`, `deep_review`, `qa`, `merge_verdict`), the judges ship on `zai:glm-5.3-flash`, and the replay fixtures were re-baselined (provenance-only golden diff). Weights are decorrelated, vendor is not.

---

## 7. Structural / repo-hardening items (ARCHITECTURE.md §14)

- [ ] ⚠️ Layered `src/factory/` tree — code still lives in the flattened `src/sdlc/` skeleton; §14 tree is aspirational (documented "P1 hardening", not silent drift).
- [x] `prompts/` as versioned assets **with an eval loop** — prompts live in
      `agents/<role>/instructions.md` and hash into `PROMPT_SHAS` from file content (E-2 ✅); a prompt
      edit is now measurable via `sdlc eval <role>` (E-4 ✅).
- [x] Deterministic CI stand-in for the e2e proof — `tests/fakes/` provides same-named `TemporalAgent` `TestModel` stubs + fake git/subprocess activities (P1 orchestration test). (A `fake_harness.py`-style adapter for real-git fidelity remains future work.)
- [x] Cosmetic: ~~workflow class is `FeatureWorkflow`; docs call it `FactoryWorkflow`~~ (obsolete — the class was deleted in round 020).
- **ReviewReport / MergeVerdict SGR ordering (found in the research spec).**
  `ReviewReport` is `approve → findings → confidence` — the reviewer commits to a
  verdict before writing a finding, contradicting `REVIEWER_PROMPT`'s "set
  approve to false if ANY finding is critical/high". `MergeVerdict` rates its own
  confidence two fields before listing concerns. `AnalysisReport`/`ArchitectureSpec`
  are already evidence-first. A one-line-per-contract fix; its own change and its
  own benchmark run (out of scope for the research increment). Tracked as
  **AP-1.4** — one task, not two.

---

## 8. Recommended next increments (ranked by invariant undercut, not effort)

> **P7 — the team console (opened 2026-11-22).** The owner re-planned the phases on the v13 console design: the console is the next phase after P4, single company and self-hosted; hosted multi-tenancy moves to P8, the outcome loop to P9, and P6's remaining audit depth waits until after P7. Start with C0 in order — **E-93** (control-plane store, ADR-26) → **E-94** (principals and roles) → **E-95** (v13 shell) — then E-96/E-97 in parallel. Settle **OQ-11** (memory bank per project or per repository) before E-99's memory half. Detail: [`docs/roadmap/console.md`](docs/roadmap/console.md).

1. **Finish P4 — DAPER maintenance loop + two worker pools (the active program; owner override 2026-11-14, Option B).** The owner chose P4 first — "finish all of needed" = the P4 row and its exit criterion (SC-1..3 at target) — reversing the 2026-11-11 swarm-first order (the intent doc records this as a dated addendum, its body unedited; spec: [`.specify/specs/023-daper-maintenance-loop/spec.md`](.specify/specs/023-daper-maintenance-loop/spec.md) §A.0). The **loop half landed 023a (2026-11-15)**: E-14 + FR-501's loop/schedule/nudge/gate + FR-503's gate half; **023b's execute/report landed (2026-11-15)** — FR-501/503 complete; **FR-502 complete (2026-11-19)** — ops risk-classed, execution stays never (GATE 2). The **pools half landed (round 024, 2026-11-16)**: two capability queues built (**NFR-2**/ADR-9/AP-2.5a), run-level routing off by default. R025 ran the fleet on 2026-11-18 (SC-1/SC-2 n/a-missed, SC-3 0.385 missed); the conditional round 026 ran and closed 2026-11-19: SC-2 1.47 min and SC-3 0.773/0.842-corrected pass, SC-1 0.60 misses ≥0.80, so P4's exit criterion is still not met (2 of 3; the miss is the validator/collector-artifact class, `.workspace/tasks/2026-11-19-validator-artifacts-mask-green-tests.md`). Swarm mode is parked (item 6).
2. ~~**Close P1 honestly** — CI-runnable end-to-end run through `FeatureWorkflow` + wire the `security_no_critical` absolute check.~~ **Done** on `feat/p1-consolidation` (`3cfbe62`…`41c9185`); plan `docs/superpowers/plans/2026-07-15-p1-consolidation.md`.
3. ~~**Analyze/Analyst stage** — unlocks coverage + criterion→test traceability advisory checks (FR-106).~~ **Done** on `feat/analyst-stage`; plan `docs/superpowers/plans/2026-07-16-analyst-stage.md`, spec `docs/superpowers/specs/2026-07-16-analyst-stage-traceability-coverage-design.md`.
4. ~~**retro/reflect wiring** (FR-404) — starts accumulating the SC-4/SC-6 calibration signal. Tasks: **E-12, E-13** (§9.3).~~ **Done** — schedule mechanism + nightly project reflect (E-12/E-13; plan `docs/superpowers/plans/2026-07-16-schedules-as-files-and-nightly-reflect.md`), the retro stage (E-32), and org promotion in the nightly job (E-25 closed 2026-11-19; spec `docs/superpowers/specs/2026-11-19-org-bank-promotion-design.md`). Signal only accrues on runs with `memory.enabled=true` (defaults `False`), and promotion first fires when a second project bank runs with memory on. _Corrected by R027 (2026-11-21):_ R026's runs had `memory_enabled=True` but a **dead backend** (hindsight extraction LLM misconfigured against its provider — 1134 failed ops, empty bank (preflight-preserved), recall served nothing (operator-observed at fix time; the pre-fix container logs did not survive the recreate)) — the flag is not the signal. R027 fixed the backend (env-only) and ran the first live-memory fleet; see P3's entry. _Follow-on:_ the benchmark instrument (§9.8) is what turns the accruing signal into the SC-1..6 numbers — held-out grade (**E-30/E-31**) and per-role economics (**E-33**) are the load-bearing measurement work, ranked there by invariant undercut.
5. ~~**Harness containment**~~ — `pre_tool` hook ✅ (E-15/E-16) + approval escalation ✅ (E-17); egress beyond tool-level remains **E-21**. Tasks: **E-15…E-18** (§9.4) — note the hook and the gate are one mechanism, not two.
6. **Swarm mode — PARKED (2026-11-14, owner chose P4 first).** The drafted skeleton spec is parked, not deleted: [`.specify/specs/parked-swarm-mode-skeleton/spec.md`](.specify/specs/parked-swarm-mode-skeleton/spec.md); the standing rulings travel with it (Q2 — the platform shell, whenever built, proceeds regardless of any chain-vs-swarm comparison; Q3 — when deterministic checks cannot decide, a swarm agent raises a human gate through FR-301/302 and waits). _For the record, the 2026-11-11 framing:_ goal-driven agents on a shared board beside the chain, not a node type inside the pipeline graph; same trust layer (deterministic checks decide, a human decides risky things). Amends ADR-22 (2026-11-11). Original order inside the item: (a) **AP-1.0 first** — the judge shares `dev`'s model, and a swarm judged by that reviewer inherits the hole (AP-1.0 landed 2026-11-11); (b) swarm spec and build, with the open questions in the intent doc settled in that spec; (c) chain-vs-swarm benchmark on **one commit**, ~6-7 runs per arm, failed runs scored apart, one model (z.ai subscription only, paid runs on the owner's word); (d) _then_ the platform shell (multi-tenancy E-57/E-58, MCP surface, per-role interfaces).
7. **Agent architecture plan — AP-0 baseline, then AP-1 quick wins** (`docs/roadmap/agent-architecture-plan.md`). Ranked here because the plan is the priority document for `ARCHITECTURE.md` (2026-10-11) and AP-1 carries the open ADR-6 hole: reviewer and `dev` run the same model. **Re-ranked 2026-11-11:** below swarm mode; AP-1.0 moves ahead of it and AP-0's chain baseline is absorbed into the same-commit comparison, while AP-2…AP-6 follow the swarm result. AP-0 re-baselines on trusted records; AP-1 is small and lands in existing code paths. AP-2…AP-6 follow, each behind its gate.
8. **Operability** — dashboard FastAPI backend + MCP + cross-run inbox (FR-305/601/602). Tasks: **E-6…E-11** (§9.2) — these four items are one contract plus thin adapters, so E-6/E-7 land before any surface.
9. **Post-P1 roadmap** — run budgets (**E-19**), ~~observability export (**E-22, E-23**)~~ (landed in E-32), brownfield mode, claim-check. _(MaintenanceWorkflow/DAPER and two worker pools moved to item 1 as the active program, 2026-11-14.)_
10. **Repo hardening via agents-as-folders** — closes §7's prompts-as-assets drift. Tasks: **E-1, E-2, E-4** (§9.1). _Re-ranked down_: the memoization payoff that justified it was already banked (see §9.1), and the 2026-07-16 ADR-6 hole it sat next to is closed; the same-weights hole found 2026-10-11 is open (§6 note, AP-1.0). Cheapest self-contained item on this list, but now purely reorganisation.

---

## 9. Epics, by group

The per-epic detail lives in `docs/roadmap/`. This file keeps what is read
end-to-end — phase summary, requirements, criteria, ADR index, and the
ranked next increments above. Each file below tracks what is true on `main`;
in-flight work lives in its design doc until merge.

| Group                                                | File                                                                    |
| ---------------------------------------------------- | ----------------------------------------------------------------------- |
| Filesystem-first work items (`E-`)                   | [`filesystem-first.md`](docs/roadmap/filesystem-first.md)               |
| Tier 0 — repository triage & tidy-up (`E-40`…`E-44`) | [`tier-0-triage.md`](docs/roadmap/tier-0-triage.md)                     |
| Tier 2 — the EDCR port (`E-45`…`E-56`)               | [`tier-2-edcr.md`](docs/roadmap/tier-2-edcr.md)                         |
| Team console, P7 (`E-93`…`E-109`)                    | [`console.md`](docs/roadmap/console.md)                                 |
| Service platform, P8 (`E-57`…`E-63`)                 | [`service-platform.md`](docs/roadmap/service-platform.md)               |
| Product outcome, P9 (`E-64`…`E-71`)                  | [`product-outcome.md`](docs/roadmap/product-outcome.md)                 |
| Pipeline as data (`E-72`…`E-77`)                     | [`pipeline-as-data.md`](docs/roadmap/pipeline-as-data.md)               |
| Suggested ordering across the groups                 | [`ordering.md`](docs/roadmap/ordering.md)                               |
| Agent board (`E-78`)                                 | [`agent-board.md`](docs/roadmap/agent-board.md)                         |
| The crew (`E-88`)                                    | [`crew.md`](docs/roadmap/crew.md)                                       |
| UI component library (`E-89`)                        | [`ui-component-library.md`](docs/roadmap/ui-component-library.md)       |
| Agent architecture plan (`AP-0`…`AP-6`)              | [`agent-architecture-plan.md`](docs/roadmap/agent-architecture-plan.md) |
