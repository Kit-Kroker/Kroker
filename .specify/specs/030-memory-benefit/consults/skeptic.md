# Skeptic consult: 030 memory benefit — pressure-testing the locked decisions

Read-only audit of `.specify/specs/030-memory-benefit/spec.md`, current source on `030-memory-benefit` (`bc08a55a`), and round 027 evidence (`/home/maksim/work/kroker-fleet-runs-027/` and `-evidence/`). Gate 1 rulings are taken as fixed; each finding identifies where a ruling yields a wrong, poisoned, or misleading result and gives the smallest fix.

## Summary of critical blockers before execution

| # | Area | Verdict | Highest-impact flaw |
|---|---|---|---|
| 1 | The cause | Holds for `deveval-readtime` / single-mode greenfield; incomplete overall | Clarifier prompt (`agents/clarify/instructions.md:1`) still never instructs the model to treat recalled answers as settled — storage-only fix can still produce a false "no benefit". |
| 2 | Primary test | **Fails as stated** | Post-hoc cold-run dropping biases outcomes; sequential memory-on runs share one bank (non-exchangeable: shared-bank ICC=0.25 doubles Type I error from 5% to ~10.3%); 9-vs-10 power for a 2-question drop is ~61–80% under realistic spread/ramp, not ~90%. |
| 3 | Short runs | **Fails on hidden side effect & budget margin** | Rejecting 20 runs at `gate.architecture` writes **20 fake `outcome_label=0.0` samples** into the 028 calibration ledger (`src/sdlc/calibration/labels.py:164`), permanently poisoning `(architecture, zai:glm-5.3)`. $15 ceiling omits trial runs (~$1.10), retries, smoke stamp, and unmetered Hindsight LLM extraction. |
| 4 | One identical idea ×10 | Holds as upper-bound smoke test only | Near-identical retrieval in a single-case bank cannot support any claim about multi-feature real use or production SC-4. |
| 5 | Hand labels | **Fails without blinding & rubric** | Readers are unblinded (arm, run order, timestamps visible; only ON runs labelled), and 027 questions are compound/bundled, making binary "repeat" labels unreliable. |
| 6 | Counts as proxy | **Fails silently on bad drops** | Bundling, wrong/contradictory stored answers (027's attendant itself had `"200 WPM default"` vs `case.yaml`'s `265`), and premature omission drop counts without any rubric judge (`rubrics: {}`) or oracle check catching it. |
| 7 | Storage fix | **Multiple concrete breakages** | `"project"` is not in `TAG_PROMOTED_KEYS` (silently degrades recall to `[]`); dropping `"stage": "clarify"` zeroes `MEMORY_RECALLED.stage`; `OpenQuestion` has no `answered_by` (`GatePolicy.OFF` auto-fills look identical to human answers); `BenchmarkWorkflow` leaves `project_key="default"` and reads `SDLC_MEMORY_ENABLED` inside the workflow sandbox; async `retain` races run $k+1$; `RECALL_KEEP=10` evicts subjects once Hindsight splits 1 Q&A into multiple nodes. |
| 8 | Instrument | **Misleading on 5 concrete inputs** | Includes cold/degraded runs in ON mean (disagrees with `verification.md`); failed-clarify vs 0-question ambiguity; `RunSummary` has no `case_id`/`arm`/`project_bank`/`clarify_probes_enabled`; `tests/test_benchmark_sc_rollup.py` is already 972/1000 lines. |

---

## 1. The cause

**Verdict:** **Holds for `deveval-readtime` and default greenfield single-mode runs; incomplete as a universal claim, and misses a second active cause.**

### Concrete failures
1. **Memory path is genuinely blocked today (verified):**
   - `clarify.step` recalls with `filters={"stage": "clarify"}` (`src/sdlc/stages/clarify/step.py:195-200`).
   - `HindsightMemory.recall` sends `tags=["stage:clarify"]` with `tags_match="all_strict"` (`src/sdlc/memory/hindsight_client.py:224-230`), and `FakeMemory.recall` enforces the same filter (`src/sdlc/memory/fake.py:55-56`).
   - The sole writer of `stage="clarify"` is `clarify_node`, which retains only `text=f"clarify: {reqs.summary}"` (`src/sdlc/workflows/graph_nodes/precode.py:172-178`). `reqs.summary` is authored before `ask_and_wait` runs (`src/sdlc/stages/clarify/step.py:293-328`), so it cannot contain human answers.
   - `retro.step` retains `RunSummary` under `stage="retro"` (`src/sdlc/stages/retro/step.py:86-91`), and `ClarificationOutcome` does not store answer text anyway (`src/sdlc/core/models.py:523-536`, `src/sdlc/observability/summary.py:165-182`).
   - `architecture`, `plan`, `research`, and `gate_feedback` retains all carry other tags (`src/sdlc/stages/architecture/step.py:299-305`, `src/sdlc/stages/plan/step.py:214-220`, `src/sdlc/workflows/run_host.py:88-94`) excluded by `all_strict`.
   - `t_clarify` has no tools or board reader (`agents/clarify/agent.py:16-24`), and `research_node` passes only `brief_digest` to `clarify_node`, never `ResearchBrief` prose (`src/sdlc/workflows/graph_nodes/precode.py:145-160`).
   - All 30 items recalled across the 3 scored warm 027 runs (`e3bc19`, `264986`, `8bc4bd`) come strictly from `reqs.summary` (`kroker-fleet-runs-027/pipeline/bench-deveval-readtime-*/**/recall/*.json`).
2. **Non-memory path exists in brownfield + fan-out / upstream-drafter configurations (not active in 027):**
   - If an earlier brownfield run merges code implementing an answered decision, later runs can read the updated repository via `codebase_map` in fan-out mode (`clarify_probes_enabled=True`, `src/sdlc/stages/clarify/step.py:265` — single mode leaves the map slot vacant, `src/sdlc/stages/clarify/prompts.py:345`) or via opt-in `constitution`/`requirements` stages (`src/sdlc/stages/clarify/step.py:224-235, 245`). None of these run on greenfield `deveval-readtime`.
3. **Second independent cause left unfixed:**
   - `agents/clarify/instructions.md:1` never mentions memory or instructs the clarifier to treat recalled Q&As as settled and omit them. `src/sdlc/stages/clarify/prompts.py:331-348` appends items under bare `\nRelevant memory:\n- ...`.
   - `spec.md` §Out of scope explicitly leaves the prompt untouched. If the model receives stored answers and still re-asks them because its instructions say only to list open questions from the idea brief, the paid round can fail with "no benefit" for a *prompting* reason rather than a *memory* reason.

### Smallest fix
- Scope the cause statement in `spec.md` to "from memory (and via no other path in default greenfield single-mode runs)".
- Make the precondition trial run check **both** (a) an earlier answer appears in `recall_snapshot`, **and** (b) the clarifier actually drops that settled question. If (a) passes and (b) fails in the trial, pause before spending $11–$15 so the owner can decide whether to add a one-sentence instruction to `agents/clarify/instructions.md` rather than running a foredoomed paid round.

### Evidence
- `src/sdlc/workflows/graph_nodes/precode.py:144-178`
- `src/sdlc/stages/clarify/step.py:195-200, 224-269, 293-328`
- `src/sdlc/stages/clarify/prompts.py:331-348`
- `agents/clarify/instructions.md:1`, `agents/clarify/agent.py:16-24`
- `src/sdlc/memory/hindsight_client.py:224-230`, `src/sdlc/memory/fake.py:55-56`
- `src/sdlc/core/models.py:523-536`, `src/sdlc/observability/summary.py:165-182`
- `kroker-fleet-runs-027/pipeline/bench-deveval-readtime-{1795141018-e3bc19,1795162442-264986,1795173338-8bc4bd}/**/recall/*.json`

---

## 2. The primary test

**Verdict:** **Does not hold as stated.** Dropping cold runs after the fact introduces selection bias, memory-on runs violate exchangeability (inflating Type I error), and the power claim is optimistic for 9-vs-10.

### Concrete failures
1. **Dropping cold runs after the fact is illegitimate beyond pre-registered run 1:**
   - Excluding **run 1** is valid *only* because run 1 starts on a deterministically empty bank by design (known before run 1 executes).
   - Excluding any run $k \ge 2$ *after the fact* because recall returned 0 items is post-hoc per-protocol selection with no symmetric rule on the memory-off side. In 027, run 2 (`b884e8`) had `degraded=False, items=[]` despite 108 nodes in the bank (`kroker-fleet-runs-027-evidence/runs/announce.log`, `kroker-fleet-runs-027/pipeline/bench-deveval-readtime-1795134695-b884e8/**/recall/d0a5d2f7*.json`), and the two 0-item runs (`432162`, `b884e8`) had the lowest question counts (`6, 6`), shifting the ON mean from `7.2` (all 5) to `8.0` (3 warm). Moreover, a production user still pays for silent empty recalls — excluding them hides reliability failures.
2. **Memory-on runs are NOT exchangeable (pseudoreplication inflates $\alpha$):**
   - Exact permutation validity at $\alpha = 0.05$ requires exchangeability under $H_0$. Memory-off runs are independent draws; memory-on runs $2 \dots 10$ all read from **one shared, monotonically growing bank** seeded by run 1.
   - Any random quirk in run 1's questions or Hindsight's LLM extraction persists across runs $2 \dots 10$. Under $H_0$ (equal true means, total $\text{SD}=1.5$, 9 vs 10 one-sided exact permutation at nominal $\alpha=0.05$, 1000 Monte Carlo trials), a shared-bank intra-class correlation of just $\text{ICC}=0.25$ raises actual Type I error to **10.3%**; $\text{ICC}=0.50 \to \mathbf{16.7\%}$; $\text{ICC}=0.75 \to \mathbf{21.1\%}$.
   - Under $H_1$, runs $2 \dots 10$ are also non-stationary (early warm runs have partial coverage of subjects; late runs have full coverage or eviction pressure), so pooling runs $2 \dots 10$ into one flat mean conflates ramp-up with run-10 performance.
3. **Power of 9-vs-10 (not 10-vs-10) for a drop of 2 is overstated:**
   - The primary comparison is **9 warm vs 10 off** (or 8 vs 10 if one warm recall fails), not 10 vs 10.
   - 027's within-arm pooled $\text{SD}=1.33$ (overall $\text{SD}=1.50$) rests on $\text{df}=5$ (5 ON + 2 OFF), whose 95% CI on true $\sigma$ spans roughly $[0.83, 3.25]$.
   - Simulated one-sided permutation power ($\alpha=0.05$, 9 vs 10, rounded Normal / Poisson count draws):
     - $\text{SD}=1.35$ (027 pooled): **87.8%** for $\Delta=2$, **36.5%** for $\Delta=1$.
     - $\text{SD}=1.50$ (027 overall): **79.5%** for $\Delta=2$, **33.8%** for $\Delta=1$.
     - $\text{SD}=2.00$ (inside 027's 95% $\sigma$ CI): **61.3%** for $\Delta=2$, **20.2%** for $\Delta=1$.
     - $\text{Poisson}(8)$ ($\text{SD}=2.83$): **45.5%** for $\Delta=2$.
     - Realistic ramp-up `[0.5, 1.0, 1.5, 2, 2, 2, 2, 2, 2]` (mean drop 1.67): **64.8%** at $\text{SD}=1.50$, **43.5%** at $\text{SD}=2.00$.

### Smallest fix
- **Fix the exclusion rule before run 1:** Pre-register that **only run 1** (empty-bank seed) is excluded from the primary test; runs $2 \dots 10$ remain in the primary intent-to-treat set regardless of recall count (report an explicit *sensitivity* line excluding degraded/empty recalls if one occurs, and keep the stop rule at 2 post-seed empty recalls).
- **State the single-bank pseudoreplication limit in the plan and `verification.md`:** Frame the permutation $p$-value as testing this single bank trajectory against the memory-off baseline (not independent bank replications), and add a pre-registered **trend check** (Spearman correlation of count vs run index $1 \dots 10$ plus descriptive runs 6–10 mean) to capture ramp-up separately from the pooled mean.
- **Revise the power wording** in `spec.md` from "~9 of 10" (10 vs 10) to "~6–8 of 10 for 9 warm vs 10 off depending on true spread and ramp-up" so Outcome 2 does not overstate negative certainty.

### Evidence
- `.specify/specs/030-memory-benefit/spec.md` §Measurement plan ("Runs", "Primary result", power paragraph)
- `kroker-fleet-runs-027/pipeline/bench-deveval-readtime-*/**/summary.json` (counts: ON `6, 6, 7, 9, 8`, OFF `8, 10`; overall $\text{SD}=1.50$, pooled $\text{SD}=1.33$)
- `kroker-fleet-runs-027/pipeline/bench-deveval-readtime-1795134695-b884e8/**/recall/d0a5d2f7a388f79be1b4126fd8cc62a42559540dd52bd7d4c8d68876bac5fdca.json`

---

## 3. Short runs

**Verdict:** **Partially holds for clarify recall inputs; FAILS on a critical calibration-ledger side effect, async-retain timing, and $15 budget completeness.**

### Concrete failures
1. **CRITICAL SIDE EFFECT — 20 architecture-gate rejections permanently poison the 028 calibration ledger:**
   - Rejecting at `gate.architecture` terminates the graph cleanly (`outcome = "rejected:architecture"`, `src/sdlc/workflows/graph_dispatch.py:371`), and `GraphWorkflow.run` **still runs `self._retro`** (`src/sdlc/workflows/graph.py:211` → `src/sdlc/workflows/run_host.py:113-147` → `src/sdlc/stages/retro/step.py:147-159`).
   - `retro.step` calls `calibration_samples_for(summary, max_fix_attempts=cfg.max_fix_attempts, benchmarking=True)` (`src/sdlc/stages/retro/step.py:147-152`).
   - In `src/sdlc/calibration/labels.py:137-184`, `architecture` is in `_FIX_ATTEMPT_GATES` (`labels.py:55`), `policy` is `soft`/`hard` (`labels.py:98`), `confidence` and `author_model` are set (`src/sdlc/workflows/graph_nodes/gate.py:60-88`), and the attendant rejects with `decided_by="human"`, `approved=False`. **Row 7 (`labels.py:164`) fires unconditionally and records `outcome_label = 0.0`.**
   - Running 20 short runs writes **20 fake `0.0` rejection samples** into `gate_calibration` (`src/sdlc/calibration/store.py:57, 141`) for `(architecture, zai:glm-5.3|benchmark)` — hitting the exact 20-sample floor with 100% synthetic failures and permanently breaking SOFT calibration for that bucket.
2. **Memory side effects of short runs vs full runs:**
   - Because `all_strict` filters clarify recall to its own tag, skipping `plan`/`code`/`merge` does not remove items clarify reads.
   - However, `gate_node` **still calls `architecture_finish` on REJECT** (`src/sdlc/workflows/graph_nodes/gate.py:98-100`), which runs `ctx.judge(..., "architect", ...)` (`src/sdlc/stages/architecture/step.py:278`), records `outcome=BenchmarkOutcome.REVISED` (`step.py:294` — mislabelling reject as `revise`), and retains `architect` summary (`step.py:299-305`). `RunHost._on_gate_decided` also retains `"gate architecture#1: reject"` (`src/sdlc/workflows/run_host.py:88-94`), and `retro.step` retains `RUN_SUMMARY` and fires `reflect` (`retro/step.py:86-104`) with a 30s timeout (`_MEM_ACT`, `retro/step.py:36-39`, vs `POLL_DEADLINE_S=540s` in `hindsight_client.py:143`).
   - Shorter inter-run wall clock (13.5–27.7 min vs 84–183 min in 027) tightens the async-retain window for Hindsight's `"async": True` extraction (`hindsight_client.py:210`), especially with 6–10× more retains per run.
   - `BenchmarkWorkflow` still runs `measure_code_axis` on `harness_queue` after `rejected:architecture` (`src/sdlc/benchmarks/workflow.py:505-520`), so the harness worker pool must remain up even though no code runs.
3. **Cost verification ($0.55/run) and what is missing from the $15 ceiling:**
   - Exact 027 per-run totals (`clarify + architect + research`, from all 7 scored summaries in `kroker-fleet-runs-027/pipeline/bench-deveval-readtime-*/**/summary.json`):
     - `clarify`: `$0.0257–$0.0653`, mean **`$0.0475`** (9% of cost; 2.0–3.4 min).
     - `architect`: `$0.1225–$0.2457`, mean **`$0.1720`**.
     - `research` (architect's tool): `$0.2423–$0.3768`, mean **`$0.3296`**.
     - **Sum**: min `$0.4504`, **mean `$0.5491`** ($\text{SD}=\$0.0751$), max **`$0.6848`**. Wall clock: mean **20.0 min** (min 13.5, max 27.7; 20 runs ≈ 6.7 h).
   - `$0.55/run` ($10.98 for 20 runs) is accurate for **mean priced proposer roles alone**, but **four items are missing from the $15 ceiling**:
     1. **Trial runs:** Proving an earlier answer is recalled requires at least **2 runs** (seed + recall) ≈ **`$1.10`**, uncounted in the 20 runs.
     2. **Variance:** At 027's max (`$0.6848/run`), 20 runs alone cost **`$13.70`**.
     3. **Infra retries / lost runs:** 027 lost 1 of 8 runs (`~$0.90`); 1–2 lost runs over 7 hours add **`$0.55–$1.10`**.
     4. **Smoke stamp & unmetered Hindsight LLM:** Landing the storage fix changes the commit; `docs/operations/fleet-runs.md:67` requires a paid Anthropic-judged smoke stamp (`~$1.94` in 025) unless explicitly waived. Hindsight's `claude-haiku-4-5` extraction/recall/reflect LLM is **unmetered** by Kroker (`kroker-fleet-runs-027/fleet-report.md:102`) and jumps 6–10× in retain calls (~80 Q&As + 10 recalls + 10 reflects). (`deveval-readtime/case.yaml` has `rubrics: {}`, so judge cost is currently $0, but would become non-zero if rubrics are ever added.)

### Smallest fix
- **Isolate the calibration ledger during T306:** Run the T306 worker against a throwaway SQLite/Postgres calibration DB (zero code change) so the 20 synthetic `gate.architecture` rejections cannot contaminate the real `gate_calibration` table.
- **Make the T306 spend approval explicit:** State that the $15 ceiling covers only Kroker-metered proposer spend for the 20 scored runs (or raise the ceiling to **$18** to cover 2 trial runs + 1–2 retries + variance), explicitly record whether the post-fix smoke stamp is waived by the owner, and confirm Hindsight's LLM route is flat-rate or meter its token count separately.

### Evidence
- `src/sdlc/workflows/graph.py:211`, `src/sdlc/workflows/run_host.py:88-94, 113-147`
- `src/sdlc/stages/retro/step.py:36-39, 86-104, 147-159`
- `src/sdlc/calibration/labels.py:55, 98, 137-184`, `src/sdlc/calibration/store.py:57, 141`
- `src/sdlc/workflows/graph_nodes/gate.py:96-100`, `src/sdlc/stages/architecture/step.py:278-305`
- `src/sdlc/benchmarks/workflow.py:505-520`
- `docs/operations/fleet-runs.md:67`, `kroker-fleet-runs-027/fleet-report.md:102`
- `benchmarks/cases/deveval-readtime/case.yaml` (`rubrics: {}`)

---

## 4. One identical idea ten times

**Verdict:** **Holds strictly as a necessary-condition / upper-bound feasibility test; fails as evidence of real-world memory benefit.**

### Concrete failures
1. **Trivial retrieval geometry:** Repeating byte-identical `IdeaBrief` (`deveval-readtime`) yields near-1.0 query-to-memory similarity (`query="clarify:deveval-readtime"`) in a clean, single-case bank with zero distractor features. Real project use asks *different* feature ideas over weeks against a cluttered bank competing for `RECALL_KEEP = 10` (`src/sdlc/memory/hindsight_client.py:101`).
2. **Synthetic attendant & single slice:** Clean pinned answers, greenfield mode, single-call clarifier (`clarify_probes_enabled=False`), and one model (`zai:glm-5.3`) say nothing about messy human answers, brownfield repos, fan-out probes, or cross-model instruction following.
3. **Asymmetry of inference:** A *negative* result here strongly predicts failure in real use; a *positive* result proves only that the mechanism *can* work under maximally favourable repetition — NOT that PRD SC-4 holds in production.

### What `verification.md` must NOT claim
- Must **not** claim memory reduces questions across *different* features on a real project.
- Must **not** claim PRD SC-4 is satisfied in production (even if run 10 hits `<10%` repeats on identical prompts).
- Must **not** claim any improvement in code quality, oracle grade, operator time, or total run cost.
- Must **not** claim recall scales past 10 distinct stored facts or survives multi-feature bank clutter.
- Must **not** authorize P7 Recall UI copy that promises cross-feature question reduction without explicitly scoping the claim to same-prompt repetition (or gating stronger copy on a multi-feature follow-up).

### Smallest fix
- Add a mandatory **"Prohibited claims / Scope limits"** section under FR-013 in `spec.md` requiring `verification.md` to state the five limits above verbatim and classify any positive result as *"same-prompt upper-bound feasibility only"*.

### Evidence
- `.specify/specs/030-memory-benefit/spec.md` §Measurement plan ("Case"), §Assumptions
- `PRD.md` §8 (SC-4: "same question re-asked on same project trends to < 10% by run 10")
- `src/sdlc/memory/hindsight_client.py:101` (`RECALL_KEEP = 10`)

---

## 5. Hand labels

**Verdict:** **Does not hold as specified.** Unblinded readers labelling compound questions without a written rubric or reliability threshold will produce contested, unrepeatable repeat rates.

### Concrete failures
1. **Readers are NOT blind to memory on/off or run order:**
   - `spec.md` scopes hand labelling to *"each memory-on run"* only. Readers know every labelled run is memory-on AND know its position $1 \dots 10$ — textbook expectancy bias toward lower repeat rates on runs 8–10.
   - Even if both arms were handed over, `run_id` embeds epoch timestamps (`bench-deveval-readtime-<epoch>-<hex>`), `summary.json` carries `memory_enabled`/`memory_watermark`, and `events.jsonl` carries `memory_recalled`.
2. **Compound / bundled questions break binary "repeat" labelling (verified in 027):**
   - `432162 OQ-2` bundles **three** topics into one question (rounding, `Result.text()` format, empty input), which `e3bc19` splits into `OQ-3` and `OQ-4`.
   - `8bc4bd OQ-1` combines an already-asked topic (seconds per image) with a new sub-question (`<picture>`, CSS backgrounds).
   - `689c9e OQ-8` fuses WPM default (asked before) with `wpm <= 0`, non-string content, and empty text.
   - Without an explicit partial-repeat rule, two readers can diverge by 20–40 percentage points on the exact same transcript.
3. **Follow-ups to underspecified answers & tiny run-10 denominator:**
   - If an earlier answer left a detail open (as 027's `attendant.py:42` did by answering `"Plain sum of per-image times, no decay"` without stating seconds per image), is a later question asking for the number of seconds a "repeat" or a new clarification?
   - `spec.md` sets no inter-rater reliability metric (Cohen's $\kappa$), no disagreement adjudication rule, and relies on run 10 alone where 1 question out of 5 swings the rate by **20 percentage points** across SC-4's 10% line.

### Smallest fix
- **Blind via subject-set tagging over ALL 20 runs:** Before unblinding, define a fixed canonical subject list for `deveval-readtime` (~12 subjects from 027, plus `"other:<new>"`). Export all questions from all 20 runs (ON and OFF) with randomized anonymous IDs (`Q001..Q160`) and stripped of `run_id`, timestamps, arm, and order. Both readers independently tag each question with its set of subject IDs.
- **Derive repeats mechanically after blind adjudication:** Compute Cohen's $\kappa$ on subject tags, adjudicate disagreements while still blind, then unblind run order/arm and compute repeats mechanically under both pre-registered rules: **strict** (all tagged subjects previously answered in that arm) and **any-overlap** (at least one tagged subject previously answered). Report both run 10 and the pooled runs 6–10 window.

### Evidence
- `.specify/specs/030-memory-benefit/spec.md` §Measurement plan ("Second result"), §Open questions #3
- `kroker-fleet-runs-027/pipeline/bench-deveval-readtime-{1795129158-432162,1795141018-e3bc19,1795173338-8bc4bd,1795227148-689c9e}/**/summary.json` (questions `OQ-2`, `OQ-3`/`OQ-4`, `OQ-1`, `OQ-8`)
- `kroker-fleet-runs-027-evidence/tooling/attendant.py:42`

---

## 6. Counts as a proxy

**Verdict:** **Does not hold on its own — the plan as written would NOT notice a bad count reduction.**

### Concrete failures
1. **Four ways counts can drop for bad reasons:**
   - **Bundling:** Merging 8 atomic questions into 4 compound multi-part questions cuts count by 50% while keeping ambiguity and operator work constant (already observed in 027: `432162 OQ-2`, `8bc4bd OQ-7`, `689c9e OQ-8`).
   - **Memory poisoning / wrong stored answers silencing needed questions:** In 027, `attendant.py:42` answered `"Plain sum of per-image times, no decay; 200 WPM default."` — directly contradicting `benchmarks/cases/deveval-readtime/case.yaml:33` (`"The default WPM rate is 265"`), and `attendant.py:49` matched substring `"markdown"` on `of_markdown` in WPM/HTML/re-export questions (`b884e8 Q3`, `8bc4bd OQ-6`, `689c9e OQ-9`), injecting off-topic answers. Once stored and recalled, wrong answers silence real ambiguities while embedding bugs into requirements.
   - **Premature incuriosity / silent assumptions:** Longer prompts with 10 memory bullets can make the model treat the brief as settled and silently drop genuinely unanswered topics (e.g. operators or empty-input semantics) without recording the rule.
   - **Accidental cap / mode drift:** Enabling `clarify_probes_enabled=True` caps output at `clarify_question_cap=5` (`src/sdlc/core/models.py:438`); neither `RunSummary` nor `BenchmarkRecord` records `clarify_probes_enabled` or `dropped`.
2. **Why the plan would NOT notice:**
   - Short runs never write code or run the oracle (`spec.md` §Assumptions).
   - `deveval-readtime/case.yaml` sets `rubrics: {}`, so `ctx.judge(..., "clarifier", ...)` (`src/sdlc/stages/clarify/step.py:331`) skips judging and returns `score=None` (`src/sdlc/workflows/benchmark_host.py:157-159`).
   - `RunSummary.clarifications` does not store `ClarifiedRequirements.functional_requirements` or `suggested_answer` (`src/sdlc/core/models.py:523-536`).

### Smallest fix
- **Audit the pinned answer map before run 1** against `benchmarks/cases/deveval-readtime/case.yaml` (remove the `200 WPM` contradiction, specify concrete seconds per image, and replace fragile substring triggers like `"markdown"` with explicit regex/subject checks or manual review of unmatched questions).
- **Add two zero-token checks to `verification.md`:**
  1. **Bundling check:** Report **distinct tagged subjects per run** (free from #5's subject-set tagging) and **mean characters/words per question** beside raw question count.
  2. **Incorporation spot-check:** Archive the board's `requirements` JSON (already published by `src/sdlc/workflows/graph_nodes/precode.py:171`) for runs 8–10 and verify that every omitted canonical subject actually appears with the correct stored answer inside `ClarifiedRequirements.functional_requirements`.

### Evidence
- `benchmarks/cases/deveval-readtime/case.yaml:33, 180` (`265 WPM`, `rubrics: {}`)
- `kroker-fleet-runs-027-evidence/tooling/attendant.py:42-61`
- `kroker-fleet-runs-027-evidence/attendant.jsonl` (`b884e8 Q3`, `8bc4bd OQ-6`, `689c9e OQ-9`)
- `src/sdlc/workflows/benchmark_host.py:137-159`, `src/sdlc/core/models.py:438, 523-536`
- `src/sdlc/workflows/graph_nodes/precode.py:171`

---

## 7. The proposed storage fix

**Verdict:** **Fails in at least six concrete ways if implemented naively against the current memory and workflow code.**

### Concrete failures
1. **Silent total recall failure on `"project"` filter (`src/sdlc/memory/hindsight_client.py:79, 99, 110-120`):**
   - Today `TAG_PROMOTED_KEYS = ("stage", "gate")` and `_FILTERABLE = frozenset(TAG_PROMOTED_KEYS) | {"kind"}`.
   - Passing `filters={"kind": ..., "project": ...}` raises `ValueError` in `_filter_tags()`, which `recall_snapshot` catches and **silently degrades** to `items=[], degraded=True` (`src/sdlc/memory/activities.py:115-128`).
   - `_tags()` (`hindsight_client.py:82-85`) also interpolates `f"{k}:{item.metadata[k]}"` unsanitized — spaces/colons/slashes in project identifiers need sanitization, and `hindsight_client.py:75-78` explicitly warns against unbounded tag cardinality.
2. **Every project/benchmark STILL collides on `"default"` unless project identity is wired:**
   - `PipelineConfig.project_key` defaults to `"default"` (`src/sdlc/core/models.py:377`) and `BenchmarkWorkflow._cell_config` **never sets `cfg.project_key`** (zero occurrences of `project_key` in `src/sdlc/benchmarks/`).
   - `MemoryConfig.project_bank` defaults to `"project:default"` (`src/sdlc/core/models.py:275`) with **no env var** to override it. Tagging with `cfg.project_key` leaves every benchmark case tagged `project:default` (still cross-contaminating); tagging with `idea.title` breaks cross-feature sharing on real projects; tagging with `idea.repo_url` collapses greenfield runs (`None` or `/var/sdlc/repo`).
   - **Interleaving hazard for T306:** `BenchmarkWorkflow.run` constructs `base = PipelineConfig()` **inside the workflow sandbox** (`src/sdlc/benchmarks/workflow.py:335`), where `MemoryConfig.enabled` reads `os.environ.get("SDLC_MEMORY_ENABLED")` (`src/sdlc/core/models.py:267-269`). Flipping worker env vars to interleave ON/OFF runs forces worker restarts and violates Temporal replay determinism for any replaying `BenchmarkWorkflow`. (Note: `SDLC_MEMORY_TENANT` at `src/sdlc/memory/activities.py:46` is activity-side and *can* isolate a fresh store for the whole round without changing workflow code, provided only one store is needed per worker process.)
3. **Dropping `"stage": "clarify"` from `filters` breaks `MEMORY_RECALLED` event attribution:**
   - `MemoryHost._recall` emits `RunEventKind.MEMORY_RECALLED` with `stage=filters.get("stage")` (`src/sdlc/workflows/memory_host.py:75`).
   - Narrowing `clarify/step.py:199` from `filters={"stage": "clarify"}` to `filters={"kind": ..., "project": ...}` sets `stage=None` on every clarify recall event, breaking stage attribution in `events.jsonl` and inspection scripts.
4. **Cannot tell human-answered from `GatePolicy.OFF` suggested answers in `precode.py`:**
   - `OpenQuestion` has `answer: str | None` and `suggested_answer: str | None`, with **no `answered_by` field** (`src/sdlc/stages/clarify/models.py:16-26`).
   - When `clarify` gate policy is `OFF`, `clarify/step.py:310-311` fills `q.answer = q.suggested_answer`. Checking `if q.answer:` in `precode.py` will wrongly retain unreviewed AI guesses as human answers — and comparing `q.answer == q.suggested_answer` cannot distinguish `GatePolicy.OFF` from a human clicking "accept suggestion".
5. **Async `retain` race condition + silent error swallow + broken `memory_retains` counter:**
   - `HindsightMemory.retain` submits `"async": True` and returns immediately without waiting for LLM extraction (`src/sdlc/memory/hindsight_client.py:210`). `MemoryHost._retain` swallows all exceptions (`except Exception: pass`, `src/sdlc/workflows/memory_host.py:98-99`) and never emits `RunEventKind.MEMORY_RETAINED` — which is why `RunSummary.memory_retains` is **`0`** on all 5 memory-on runs in 027 (`src/sdlc/observability/summary.py:198`).
   - Moving from 1 retain to 6–10 retains per clarify multiplies async Haiku extraction jobs by 6–10× per run. In 027, even 1 retain failed to show up by run 2 (`b884e8` recalled 0 items; 6 Hindsight extraction ops failed over the round, `fleet-report.md:97`). Starting run $k+1$ before `pending_operations == 0` causes silent cold recalls.
6. **`RECALL_KEEP = 10` eviction & duplicate-fact crowding (`src/sdlc/memory/hindsight_client.py:101, 235`):**
   - Hindsight's LLM fact extractor expands 1 retained document into multiple nodes (027: 10 docs → 108 nodes). With 8 Q&As/run, even 1–2 runs can exceed 10 extracted nodes, and reworded repeat questions create new `_document_id` hashes (`hindsight_client.py:88-90`) whose near-duplicate facts crowd out other subjects inside the hard `[:10]` slice (`hindsight_client.py:235`). In 027 run `8bc4bd`, 6 of 10 recalled items were near-duplicate paraphrases of the same 265 WPM sentence.
   - Conversely, byte-identical Q+A text collides on `_document_id` and reuses the same `operation_id` (`hindsight_client.py:211`), whose idempotency/timestamp-refresh behavior on Hindsight must be verified against watermark filtering (`_within_watermark`, `hindsight_client.py:127-136`).
7. **Contract & replay constraints (`AGENTS.md`, `PRD.md` FR-1001):**
   - Changing `clarify_node` / `clarify.step` requires updating `src/sdlc/stages/clarify/clarify.md` in the same diff (`AGENTS.md` artifact boundary) and adding a pre-030 replay test in `tests/replay/` (mirroring `tests/replay/test_pre028_replay.py`) proving old histories without the patch replay cleanly.
   - Per `PRD.md` FR-1001, a `"project"` tag inside shared `project:default` is single-tenant scoping only — never a multi-tenant security boundary.

### Smallest fix
- Promote `"project"` in `TAG_PROMOTED_KEYS` (`hindsight_client.py:79`) with value sanitization, AND keep `"stage": "clarify"` in `filters` (or pass `stage="clarify"` to `MemoryHost._recall`) so `MEMORY_RECALLED` retains `stage="clarify"`.
- Define project tag explicitly as `cfg.benchmark.case_id or cfg.project_key` (or set `cfg.project_key = spec.case_id` in `_cell_config` behind a clean boundary), and add a proper `CaseSpec`/config field for `memory_enabled` / `project_bank` (or isolate the store via activity-side `SDLC_MEMORY_TENANT` and pass `memory_enabled` in workflow input) so ON/OFF runs interleave without flipping worker env vars inside a workflow sandbox.
- Guard human-only retention by checking `clarify_policy != GatePolicy.OFF` (or adding optional backwards-compatible `answered_by: Literal["human", "suggested", "unanswered"] | None = None` on `OpenQuestion` in `src/sdlc/stages/clarify/models.py`), and emit `RunEventKind.MEMORY_RETAINED` in `MemoryHost._retain` (pure event mutation, replay-safe) so `RunSummary.memory_retains` is truthful.
- Format each retained Q&A as one concise, self-contained declarative rule (e.g., `"Clarified requirement (<project>): <question> Answer: <answer>"`), verify in the trial run how many nodes Hindsight extracts per Q&A, raise `RECALL_KEEP` (or make it per-call) if 8–10 Q&As overflow 10 nodes, and require the T306 post-run check to wait until Hindsight `/stats` reports `pending_operations == 0` (and `failed_operations` delta == 0) before launching the next ON run.
- Gate both the new `retain` loop and the narrowed `recall` filters behind `workflow.patched("030-clarify-answer-retain")`, update `src/sdlc/stages/clarify/clarify.md`, and add a pre-030 replay test.

### Evidence
- `src/sdlc/memory/hindsight_client.py:75-120, 127-136, 191-235`
- `src/sdlc/memory/activities.py:46, 115-128`
- `src/sdlc/workflows/memory_host.py:75, 83-99`
- `src/sdlc/core/models.py:267-275, 377`
- `src/sdlc/benchmarks/workflow.py:335`
- `src/sdlc/stages/clarify/models.py:16-26`, `src/sdlc/stages/clarify/step.py:301-328`
- `src/sdlc/observability/summary.py:198`
- `kroker-fleet-runs-027/fleet-report.md:97`

---

## 8. The instrument

**Verdict:** **Holds for the happy path, but five concrete input classes make it silently mislead.**

### Constructed adversarial inputs

1. **Cold + degraded runs inflating the apparent memory benefit (and disagreeing with `verification.md`):**
   - *Input:* Round 027's 5 ON runs (`6 [degraded], 6 [empty], 7, 9, 8`) plus 5 OFF runs (`8, 10, 8, 9, 8`).
   - *Misleading output:* Reading only `RunSummary.memory_enabled` (`src/sdlc/core/models.py:591`), the instrument reports `ON mean = 7.20 (n=5)`, `OFF mean = 8.60 (n=5)`, `diff = +1.40` — when warm runs actually averaged `8.00` (`diff = +0.60`). Worse, in T306 itself, the rollup reports `n_on = 10` (including cold run 1) while `verification.md`'s primary test reports `n_on = 9` — two conflicting means/diffs for the same round.
2. **Failed/aborted clarify stage counted as `0` questions (or unvouched summaries leaking in):**
   - *Input A:* A run enters `clarify`, fails/aborts mid-stage, writes `StageOutcome(stage="clarify", outcome="fail")` with `clarifications=[]`. If "reached clarify" checks only `any(st.stage == "clarify" for st in s.stages)` without `outcome == "pass"`, the crashed stage is counted as **`0` questions**, sharply dragging down the arm mean.
   - *Input B:* Stray non-benchmark summaries sitting under `pipeline/` (literally present right now in `kroker-fleet-runs-027/pipeline/feature-t/` and `feature-no-server-running/`, both `outcome="rejected:intake"`, `clarifications=[]`). `sc_rollup.py:150` scopes `_sc1` to `vouched` (in `records`) while `_sc4` uses `ordered` (all summaries). If the new series uses `ordered` without `vouched`, stray summaries enter an `"unknown"` group; if it omits `no_summary` runs (`evidence.py:293-301`), crashed/terminated runs vanish (violating SC-003).
3. **Model-configuration grouping collision / fragmentation:**
   - *Input A (fragmentation):* `RunSummary` has no `arm` field (`core/models.py:568-606`), only `roles: list[RoleUsage]` for roles that *ran*. If grouping hashes `RunSummary.roles`, a short run (`{clarify, architect, research}`) and a full run (`{clarify, ..., analyst}`) of the exact same arm split into separate groups — and a run ending at `clarify` splits into a third group of `n=1` (`n/a`).
   - *Input B (silent collision):* Grouping only by `BenchmarkRecord.arm` silently merges two runs both named `arm="strong"` even if one changed the `clarify` model or flipped `clarify_probes_enabled=True` (`clarify_question_cap=5`, unrecorded in both `RunSummary` and `BenchmarkRecord`), creating a fake `+3` to `+5` drop.
4. **Bank reset or mixed banks stitched into one chronological series:**
   - *Input:* 5 ON runs on bank A (`8, 6, 4, 3, 2`), then a bank reset and 5 ON runs on fresh bank B (`8, 6, 4, 3, 2`) in the same runs root.
   - *Misleading output:* `RunSummary` does not store `project_bank` (`core/models.py:591-593`). Ordered by `started_at`, the instrument renders `8, 6, 4, 3, 2, 8, 6, 4, 3, 2` — disguising two clean learning curves as a broken sawtooth.
5. **Broken zero-question runs, multi-round clarify, and single-outlier mean skew:**
   - *Input A:* A model/prompt regression returns `open_questions=[]` on 5 ON runs (`0, 0, 0, 0, 0` vs OFF `8, 9, 8, 9, 8`). The instrument reports `diff = +8.40` — looking like a 100% win.
   - *Input B:* A custom graph runs `clarify` twice in one run; `summary.py:155-182` appends both batches (double-counting questions) while overwriting `answered_events` on colliding `question_id` (`OQ-1`).
   - *Input C:* At the floor `n=5`, one outlier OFF run with 25 questions moves `mean_off - mean_on` by `+3.4` even when both medians are `8.0`.
6. **Repo file-size constraint trap (`scripts/check_file_size.py`):**
   - `src/sdlc/benchmarks/sc_rollup.py` is 479 lines and `sc_render.py` is 131 lines (safe), **but `tests/test_benchmark_sc_rollup.py` is already 972 lines**. Adding T305 tests there will breach the hard 1000-line ceiling.

### Smallest fix
- **Pin "measured" strictly:** Count a summarized run as measured iff `any(st.stage == "clarify" and st.outcome == BenchmarkOutcome.PASS.value for st in s.stages)` (never `0` when `clarify` failed or is absent; classify those alongside `no_summary` runs as `not_measured` with an explicit reason so SC-003 holds).
- **Pin the grouping key:** Group by `(case_id, arm_label, clarify_model)` where `case_id`/`arm_label` join from `BenchmarkRecord` (default `"unknown"` when unvouched) and `clarify_model` comes from the `stage=="clarify"` record (falling back to `role=="clarify"` in `RunSummary.roles`, else `"unknown"`). That stays stable across short vs full runs while preventing arm-name collisions.
- **Guard against silent misreading in all 3 formats (Markdown/HTML/JSON):** Surface `zero_question_runs` count and `median_diff` beside `mean_diff`; explicitly state in the rollup note and `docs/operations/fleet-runs.md` that the ON side includes cold/degraded runs and does not detect bank resets or `clarify_probes_enabled` changes.
- **Keep tests under the 1000-line ceiling:** Put T305 unit tests in a new file (e.g., `tests/test_benchmark_sc_rollup_clarifications.py`), never in `tests/test_benchmark_sc_rollup.py` (972 lines).

### Evidence
- `src/sdlc/benchmarks/sc_rollup.py:127-170, 404-429`
- `src/sdlc/benchmarks/sc_render.py:1-131`
- `src/sdlc/benchmarks/evidence.py:277-301`
- `src/sdlc/core/models.py:568-606`
- `src/sdlc/observability/summary.py:155-188`
- `kroker-fleet-runs-027/pipeline/{feature-t,feature-no-server-running}/summary.json`
- `tests/test_benchmark_sc_rollup.py` (972 lines; `scripts/check_file_size.py:29` `CEILING = 1000`)
