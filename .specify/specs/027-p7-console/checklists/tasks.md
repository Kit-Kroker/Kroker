# Tasks Quality Checklist: P7 phase 2 — contracts and toolchain (027-p7-console)

# Pass 1 — SPEC & PLAN REVIEWER (tasks domain)

**Created**: 2026-11-24 · **Artifact**: [tasks.md](../tasks.md), read against [plan.md](../plan.md), [research.md](../research.md), the two inventories under `contracts/`, and the repository files the tasks change (`scripts/verify.py`, `tests/test_verify.py`, `scripts/check_file_size.py`, `scripts/check_raw_colours.py`, `pyproject.toml`, `AGENTS.md`) · **Domain**: tasks
**Pass**: 1 · **Depth**: standard · **Audience/timing**: SPEC & PLAN REVIEWER, before `/speckit-implement`
**Request**: review brief `.workspace/tmp/2026-11-24-027-review-plan-brief.md`, part 4.
**Method note**: `/speckit-checklist`. tasks.md read in full at its 22:53:04 revision (80 tasks); plan.md and research.md at 22:53:04; every claim about an existing script checked in the tree. `[x]` holds · `[~]` partial · `[ ]` gap.

## Order and test-first

- [~] CHK001 — Does the toolchain precede every contract file it checks? [Consistency; tasks.md:18-19, 41-50, 52-90] — for Phases 4–8, yes: nothing under `api/`, `docs/data-model/` or `src/sdlc/contracts/` is written before the Phase-3 checkpoint (tasks.md:90). Phase 2 is the one exception, by design: CONVENTIONS, the oracle, `core.yaml` with `EventHint` and `DecisionKind`, and the three roots are written first because the toolchain reads their shapes (plan.md:162). They are re-checked by T078, and `EventHint` by T038. T005 and T010 are prose and get no check beyond file size
- [x] CHK002 — Is every check tested on a good and a bad fixture before it guards real files? [Completeness; tasks.md:14-16; constitution.md:134] — yes where the order can be read. T011 precedes T012; T014–T020 except T021, T022, T025, T028, T029 and T032 open with "Test first"; T026 proves the harness on a fixture document; T018 skips while `roles.yaml` is absent; T044 is a strict xfail until T077
- [~] CHK003 — Do the tasks that name a test say that the failing test comes first? [Clarity; constitution.md:134; tasks.md:74-75, 78, 95-99, 101-102, 105] — ten do not: T023, T024, T033–T037, T039, T040 and T043 name a test in the same breath as the code. T027 (`.importlinter`) has no test that a violating import is caught → Note 1

## Paths and verify commands

- [x] CHK004 — Does every task have exact paths and a verify command? [Completeness; tasks.md:28-30] — 66 of 80 do; Phase 5 and Phase 6 by their shared `cc --only` line (tasks.md:113-114, :137). Fourteen do not: T003, T018, T029, T035, T036, T037, T039, T040, T042, T044, T069, T070, T079, T080. T075's verify is "reviewer reads". T069 and T070 do not restate the tools' directory, which only T068 names → Gap 1

## Traceability

- [x] CHK005 — Does every contract-review item map to tasks? [Traceability; tasks.md:175-187; contract-review.md:36-62] — CR-01…CR-25, 25 of 25; every cited task exists; the map agrees with the CR column of the two inventories
- [x] CHK006 — Is every inventory row written by a task? [Coverage; contracts/control-plane.md, contracts/data-plane-ingest-gateway.md; plan.md:105-143; tasks.md:94-150] — yes: 141 control-plane operations (T045–T062), 34 data-plane (T063–T066), 9 ingest (T067), 18 tools and `roles.yaml` (T068–T071), 7 engine-contract modules (T032–T037), the DDL, DB roles, zones and queue map (T039–T043), and every toolchain file in the plan's tree. One entry in the tree has no owner: the "409/403 variants" of `components/responses.yaml` (plan.md:118), which CONVENTIONS forbids domain authors to edit → Note 2
- [~] CHK007 — Do the spec lines the tasks lean on exist, or does a task bring them? [Dependency; tasks.md:44 (T006), :66 (T018), :117 (T046), :150 (T071); spec-identity.md:195-198, 203-238; spec-agents.md:61-70] — no, in three places. T006 writes `company.update` into the oracle; no matrix row has it. T018 and T071 add `board.read` to every role; FR-GW-002 lists no such tool and no task edits it. T046 writes `projects_changeMemberRole` from an inventory row without the person-only mark that FR-ID-034 needs → Gap 3

## Dependencies

- [x] CHK008 — Are the dependencies complete, and do `[P]` tasks touch different files? [Consistency; tasks.md:19, 166-173] — no, in four places. T025 is parallel to T024, but `diff_emitted.py` runs the `oasdiff` binary that T024 downloads (research R-07). T039 and T040 are both `[P]` and both edit `tests/data_model/test_annotations.py` (tasks.md:101-102). T061's create-connection result "returns the … role's tools" (tasks.md:132) is drawn from `roles.yaml`, which T071 writes in a parallel phase. T068 runs beside T069 and T070 but carries no `[P]` → Gap 2
- [~] CHK009 — Can each verify pass when its task ends? [Ambiguity; tasks.md:87 (T030), :67 (T019), :100 (T038)] — T030's cannot: `python scripts/check_contracts.py` runs every step at the end of Phase 3, and two of them cannot pass there — engine-contract drift, whose input arrives with T038, and parity, a strict xfail until T077. The task should say which steps skip while their input is absent, or verify with `--only` → Gap 2

## The verify.py contract

- [x] CHK010 — Are the constraints of `scripts/verify.py` and `tests/test_verify.py` honoured? [Consistency; scripts/verify.py:40-55; tests/test_verify.py:46-60; tasks.md:88 (T031)] — yes. Each new CI line is one Python entry point (`python scripts/check_contracts.py`, `python scripts/check_core_without_ee.py`) or `lint-imports`, and each has a gate with the same two-token key. The `pip install` and `uv sync` lines are exempt by the test. Node comes from `actions/setup-node` and `npm ci` runs inside the wrapper, so no `npm` line reaches the test. `ruff < mypy < pytest` is kept. The `contract` marker is registered and excluded from `addopts` (T001), so the schemathesis self-test and the `docker` test stay opt-in in CI and in verify alike
- [x] CHK011 — Will the gates that already exist accept what the tasks generate? [Conflict; pyproject.toml:91, 109-112; scripts/check_raw_colours.py:31-42; tasks.md:73 (T022), :71 (T020), :156 (T074)] — no provision is made. `ruff check .` and `ruff format --check .` will read the generated `src/kroker_api/` modules, and ruff excludes two other paths only. The raw-colour gate scans every `.ts` under `interfaces/dashboard/frontend/src` and flags `#` followed by 3–8 hex digits; the generated MSW handlers will contain them as soon as an example carries a colour or an issue reference. `mypy src` covers the generated package: T074 names it, T020 does not. Only the file-size ceiling exempts generated paths (R-23) → Gap 2
- [~] CHK012 — Do the tasks keep `AGENTS.md` true? [Dependency; constitution.md:149-150; tasks.md:36 (T001), :39 (T004); AGENTS.md:45-50, :131] — no. T001 adds a pytest marker and T004 moves the file-size ceiling over `api/`. The marker table and the list of covered directories in AGENTS.md say otherwise, and no task edits them → Gap 3

## Format

- [~] CHK013 — Is the format rule kept? [Consistency; tasks.md:21-27; api/CONVENTIONS.md:106-107] — three contract tasks carry no story (T038, T042, T043) and three tasks carry no track (T078–T080). T074 says "Generate and commit"; CONVENTIONS rule 2 leaves committing to the orchestrator → Note 2

## Findings

1. **Verify commands — BLOCKING (CHK004).** The brief's criterion, and the template's: a task ends with one observable condition. Give each of the fourteen the command that must pass. For most it is the test the task already names (`pytest tests/contracts/test_queries.py -q`, …); for T003 and T042, `python scripts/check_file_size.py --full`; for T069 and T070, `pytest tests/contracts/test_agent_roles.py -q && cc --only permissions`; for T029, what T030 now carries alone.
2. **Dependencies and the gates that exist — BLOCKING (CHK008, CHK009, CHK011).** Sequence T024 → T025 and T039 → T040, or give T040 its own test file; mark T068 `[P]`; let T030's verify name the steps that exist; and exclude the generated paths from ruff and from the raw-colour gate in T020 and T022, with the mypy decision in T020 rather than T074.
3. **Spec lines the tasks lean on — blocking until the spec says them (CHK007, CHK012).** `company.update` in the matrix, `board.read` in FR-GW-002, the person-only mark on `projects_changeMemberRole`, and the two `AGENTS.md` edits inside the tasks that make them true.
4. **Notes — non-blocking (CHK001, CHK003, CHK006, CHK013).** State the failing-first order in the ten tasks; give `.importlinter` a violating-import test; assign `responses.yaml` to T007; complete the labels; say who commits.

## Metrics

- Checklist items: 13 — hold 4, partial 6, gap 3
- Tasks: 80; with a verify command 66; `[P]` 36; "Test first" 12; without a track label 3; contract tasks without a story 3
- Inventory rows: 141 + 34 + 9 operations and 18 tools, each written by a task
- Contract review: 25 of 25 items mapped to tasks
- BLOCKING gaps: 3 (1, 2, 3) · non-blocking notes: 1 (4)
- First reading, 22:53 revision. The 23:14 revision is re-verified below.

## Addendum — the 23:14 revision

tasks.md 23:14:40 was re-read in full.

- Resolved: CHK007. `company.update` is in the matrix (spec-identity.md:206); FR-GW-002 lists `board.read` and `board.release` (spec-agents.md:61-75); T017 checks the oracle cell by cell (tasks.md:73); T018 and T071 name the two tools (tasks.md:74, :158); the inventory row T046 writes is person-only (contracts/control-plane.md:44). The header now says who executes — crew agents in the primary checkout, never Kroker's sandboxed harnesses; authors do not commit (tasks.md:21-24) — and CONVENTIONS rules 1–2 follow in T005 (tasks.md:48-51).
- Unchanged: CHK004 (the fourteen tasks, now at tasks.md:43, 74, 94, 105-107, 109-110, 112, 114, 156-157, 169-170), CHK008, CHK009, CHK011, CHK012.
- New: no task carries FR-CHT-012, the 4,000-character bound on the posting path (spec-work.md:271-277), or an ingest write for a published message or card; T067 lists the nine ingest rows of the inventory (tasks.md:151), and none of them carries text.

## Findings at the 23:14 revision

1. **Verify commands — BLOCKING (CHK004).** Unchanged.
2. **Dependencies and the gates that exist — BLOCKING (CHK008, CHK009, CHK011).** Unchanged.
3. **The ingest write and its bound — BLOCKING (new; the plan's finding 1).** Add the ingest row beside T067, the bound on T052's message schema, and the task that writes both.
4. **`AGENTS.md` — blocking until it is in T001 and T004 (CHK012).**
5. **Notes — unchanged (CHK001, CHK003, CHK006, CHK013).** T074's "commit" now also contradicts the header.

## Metrics at the 23:14 revision

- Checklist items: 13 — hold 5 (CHK002, CHK005, CHK006, CHK007, CHK010), partial 5 (CHK001, CHK003, CHK009, CHK012, CHK013), gap 3 (CHK004, CHK008, CHK011)
- BLOCKING gaps: 4 (1–4) · non-blocking notes: 1 (5)

VERDICT: fixes-needed

---

# Pass 2 — SPEC & PLAN REVIEWER (tasks domain, round 2 re-check)

**Created**: 2026-11-24 · **Artifact**: [tasks.md](../tasks.md) at its 23:26:50 revision (80 tasks), read against plan.md, research.md and the two inventories (23:25:55), the spec files of pass 4, and the same repository files as pass 1 · **Domain**: tasks
**Pass**: 2 · **Depth**: standard · **Audience/timing**: SPEC & PLAN REVIEWER, before `/speckit-implement`
**Request**: review brief `.workspace/tmp/2026-11-24-027-review-round2-brief.md`, part 4.
**Method note**: `/speckit-checklist`. tasks.md read in full; verify lines, `[P]` marks, task ids, the CR map and the R and plan-section references checked by script. `[x]` holds · `[~]` partial · `[ ]` gap.

## Re-check of the round-1 findings

- [x] CHK014 — Does every task have exact paths and a verify command? [Completeness; tasks.md:33-35] — yes: 80 of 80 carry a verify line. Phase 5's tasks repeat the shared `cc --only` line each (tasks.md:121-138); T018 (:71), T029 (:91), T035–T037 (:102-104), T039 and T040 (:106-107), T042 (:109), T044 (:111) and T069–T070 (:153-154) have theirs; T075's is a command (:162); T069 and T070 name the tools' directory
- [x] CHK015 — Are the dependencies complete and the `[P]` tasks file-disjoint? [Consistency; tasks.md:19, 171-178] — yes, in the tasks: T025 follows T024 (:84); T040 has its own test file (:107); T068 is `[P]` (:152); by script, no two `[P]` tasks of a phase name the same file. One sentence lags: §Dependencies still says "T024…T028 in parallel" (:174) → Note 1
- [x] CHK016 — Can each verify pass when its task ends? [Ambiguity; tasks.md:92 (T030)] — yes: T030 verifies with `--only lint,bundle,examples,scenarios,permissions,roles,codegen,oasdiff` and names the two steps that wait — `engine` for T038, `parity` for T077
- [x] CHK017 — Will the gates that already exist accept what the tasks generate? [Conflict; tasks.md:76 (T020), :78 (T022), :161 (T074)] — yes: T020 excludes `src/kroker_api/` from ruff and keeps it under `mypy src`; T022 excludes `interfaces/dashboard/frontend/src/api/generated/` from the raw-colour gate and adds a case to its test (`tests/test_check_raw_colours.py` exists)
- [x] CHK018 — Is the ingest write written, with its bound? [Coverage; tasks.md:103 (T036), :105 (T038), :128 (T052), :148 (T067); CR map :185] — yes: `published.py` with its tests (T036), a drift test from each model to its ingest body (T038), `maxLength: 4000` on the message schema (T052) and the three writes in the ingest document (T067); CR-11 maps to T067
- [x] CHK019 — Do the tasks keep `AGENTS.md` true? [Dependency; tasks.md:41 (T001), :44 (T004)] — yes: the marker's row and the covered-directories sentence are both named
- [x] CHK020 — Are the round-1 notes resolved in the tasks? [Clarity, Consistency] — yes: 22 tasks state the failing-first order (script); T027 proves each import-linter contract with a violating import (:86); `responses.yaml` belongs to T007 (:50); T038, T042 and T043 carry a story and T078–T080 a track; T074 leaves committing to the orchestrator (:161)

## New at this revision

- [ ] CHK021 — Can T036, T049 and T067 be written as the plan stands? [Dependency; tasks.md:103, :125, :148; plan pass 2, CHK024 and CHK025] — not yet. The plan has not said what a proposal's change is in the ingest body — T036's `PublishedProposal`, T049's proposal schema and T067's `published_postProposal` — nor whether the three `published_*` writes carry an idempotency key. Both are contract fields these tasks freeze → Gap 1
- [~] CHK022 — Is everything the tasks touch carried along? [Completeness; tasks.md:52-53, :155, :167, :203, :206] — five small things. T009 lists the ingest tags without `published`. T010 carries four of the nine QA commitments of plan.md:236-245 into p7-delivery §4.3. T071's verify does not run the test it adds. T080's verify is a read, not a command. The story view omits T038 under US1 and T042, T043 under US4 → Note 2

## Notes

1. §Dependencies (tasks.md:174): "T024 → T025; T026…T028 in parallel".
2. CHK022: five one-line edits.

## Findings

1. **The two open plan decisions reach three tasks — blocking until the plan settles them (CHK021).** After plan pass 2's findings 1 and 2: add the proposal's change to T036, T049 and T067, and the idempotency key to T036 and T067.
2. **Notes — non-blocking (CHK015, CHK022).**

## Metrics

- Checklist items: 9 — hold 7, partial 1, gap 1
- Tasks: 80; with a verify line 80; `[P]` 36; failing-first order stated in 22; CR-01…CR-25 mapped 25 of 25; every R id and plan section a task cites exists
- Round-1 findings: 5 of 5 resolved; round-1 notes: resolved, five small ones remain (CHK022)
- BLOCKING gaps: 1 (1) · non-blocking notes: 1 (2)

VERDICT: fixes-needed

---

# Bookkeeping — the markers brought current through T037 (28 Nov 2026, 00:14)

By the implementer seat under the orchestrator's ruling received at 23:53 (`.workspace/tmp/p7-t038/ruling-orchestrator-2353.txt`, item 2; ordered again in `ruling-orchestrator-0006.txt`), in one pass over the three checklists. Not a reviewer's pass: no question was re-judged and no row's text changed. Each row in the table was marked open with a finding; a later pass of this file records that finding resolved, and the rows named hold it. Each evidence row was read again at its site on 28 Nov 2026.

| Row | Was | Is | Its finding | Resolved by |
|---|---|---|---|---|
| CHK004 | open | done | pass 1, finding 1 | CHK014 (pass 2) |
| CHK008 | open | done | pass 1, finding 2 | CHK015 (pass 2) |
| CHK011 | open | done | pass 1, finding 2 | CHK017 (pass 2) |

Open after this pass: **CHK021**, as the reviewer left it. Read on 28 Nov 2026: T036 is ticked - written, committed and accepted, its contract having settled the change's shape for the ingest body (F-T36-9) and frozen the three bodies without an idempotency key (F-T36-7), its reviewer approving both defaults; T049 and T067 are open, and for them the plan's two findings are still open (plan.md:22-27): what the referenced change is, and whether the ingest rows carry a key. The partial rows are the reviewer's and are not touched.


---

# Pass 3 — SPEC & PLAN REVIEWER (tasks domain, phase 2 — closing CHK021)

**Created**: 2026-12-15 · **Artifact**: [tasks.md](../tasks.md) (80 tasks, all ticked) · **Domain**: tasks · **Pass**: 3 · **Audience/timing**: SPEC & PLAN REVIEWER, dispatched on branch `027-be1-platform`
**Method note**: `/speckit-checklist` (Pass 3 appended starting at `CHK023`; Passes 1–2 and the bookkeeping preserved verbatim). The phase-2 file was re-read for its one open row and its format only; it is complete. `[x]` holds · `[~]` partial · `[ ]` gap.

- [x] CHK023 — Are T036, T049 and T067 written, and is CHK021 closed? [Dependency; tasks.md:103 (T036), :125 (T049), :148 (T067); this file, CHK021 and the bookkeeping of 28 Nov] — yes. All 80 tasks are ticked, each carries a verify line (T067's reads "Verify additionally") and the file holds no placeholder. The two contract questions CHK021 waited on were closed at the task level by approved defaults — one change id by reference (F-T36-9), the three bodies without an idempotency key (F-T36-7) — so the tasks could be and were written. Both stay open as questions: they are `checklists/plan.md` CHK028 and CHK029, and the backend tasks that meet them are T511 and T710 of `tasks-be.md`

## Metrics

- Checklist items: 1 — hold 1, partial 0, gap 0
- Tasks: 80, all ticked; verify lines 80 of 80; placeholders 0
- Open rows in this file after this pass: none

VERDICT: pass
