# Cross-artifact analysis: spec, plan, tasks (027-p7-console)

**Created**: 2026-11-24 · **Command**: `/speckit-analyze` · **Analyst**: SPEC & PLAN REVIEWER · **Request**: review brief `.workspace/tmp/2026-11-24-027-review-plan-brief.md`, part 3
**Artifacts**: spec.md and its six domain files, traceability.md, contract-review.md · plan.md, research.md, data-model.md, quickstart.md, `contracts/` · tasks.md · `.specify/memory/constitution.md` v1.1.0
**Revisions judged, by modification time**: spec.md 22:52:22 (730 lines); spec-work.md 22:52:34; traceability.md 22:52:34; spec-agents.md 22:39:08; spec-decisions.md and spec-factory.md 22:38:41; spec-platform.md 22:38:55; spec-identity.md 22:38:28; plan.md, research.md, tasks.md and contracts/control-plane.md 22:53:04; contracts/data-plane-ingest-gateway.md 22:25:41; data-model.md and quickstart.md 22:26:27
**Method**: read-only. All artifacts read in full; ids, references, counts and task marks checked by script; the constitution read line by line against the plan's Constitution Check. The prerequisite script is PowerShell-only on this host; FEATURE_DIR was taken from `.specify/feature.json` and all three artifacts exist. A violated constitution MUST is rated critical, as the constitution requires.

## Specification Analysis Report

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|---|---|---|---|---|---|
| D1 | Constitution | CRITICAL | spec-work.md:227-229, 267-268 (FR-CHT-001, FR-CHT-011); data-model.md:29, 35; contracts/control-plane.md:97 | Chat text written by Kroker or an agent, and proposal text written by the retro pass, are class B in the control store. Constitution II lists "prompts and completions" under class A, which MUST NOT be stored in the control plane. Concept §6.3 exempts decision cards only ("a class-B lead and facts the workflow chose to publish"). No source settles the class of these texts, and the planned test passes because the column is tagged B | Record one decision before the DDL and the chat contract are written: the decision-card rule extended in writing (concept §6.3, CONVENTIONS, FR-CHT-011, owner's ruling), or bodies in the data plane with a reference in the control row |
| D2 | Constitution | HIGH | plan.md:165-167; api/CONVENTIONS.md:102-107; tasks.md:21-23 | No artifact says who writes contract files. "Domain authors" and CONVENTIONS rules 1–2 (authors who do not commit; the orchestrator integrates) fit sandboxed harnesses, which constitution VIII and AGENTS.md limit to code and tests | State in plan.md §Workstreams and in the tasks header that `[CT]` files are written by orchestrator agents in the primary checkout |
| D3 | Constitution | MEDIUM | tasks.md:36 (T001), :39 (T004); AGENTS.md:45-50, :131 | A new pytest marker and a new directory under the file-size ceiling, without the AGENTS.md edits that constitution VIII requires in the same diff | Add the marker-table row to T001 and the scope sentence to T004 |
| D4 | Constitution | HIGH | spec-identity.md:195-198 (FR-ID-034); contracts/control-plane.md:41 | FR-ID-034: an automation context MUST NOT change roles. The inventory's `projects_changeMemberRole` is not marked person-only, so the contract would allow it | Mark it `x-kroker-principal: person`, with 403 `automation_context` |
| E1 | Coverage | HIGH | spec-identity.md:184-186, 203-238; tasks.md:44 (T006); spec-agents.md:61-70 (FR-GW-002); tasks.md:66, 150 (T018, T071) | Two contract decisions depart from the spec and no task brings the spec in line: `company.update` enters the oracle but is in no matrix row; `board.read` enters every role but is in no FR-GW-002 row. After gate 2 each would be a change request | Add both to the spec before gate 2: one matrix row, one list |
| E2 | Coverage | MEDIUM | research.md:136-137 (R-11); tasks.md:65 (T017) | The oracle is checked for names, use and role order, never cell by cell against the matrix. SC-003 asserts "this spec's matrix", so a wrong cell would be enforced, not caught | Add a gate-2 step that shows `api/permissions.yaml` equal to the matrix |
| E3 | Coverage | LOW | contracts/control-plane.md:37, 124, 127, 132, 146, 148, 150, 180-182, 197-199; contracts/data-plane-ingest-gateway.md:21-23 | 16 operations name no requirement | Cite the requirement of their resource, or say they are CRUD companions |
| E4 | Coverage | LOW | spec.md:503-521 (NFR-P7-01, -12, -13, -15); plan.md:215-233; p7-delivery.md:163-165 | The axe scan, the browser matrix, the timing run and the 7-day wait have no task; plan.md §Commitments hands them to the track files, but the QA-3…QA-5 rows of p7-delivery §4.3 do not list them | Keep §Commitments; add the four to the §4.3 rows in the same edit that T010 makes |
| F1 | Inconsistency | MEDIUM | tasks.md:78-79 (T024, T025) | T025 is parallel to T024, but `diff_emitted.py` runs the `oasdiff` binary that T024 downloads | Make T025 depend on T024 |
| F2 | Inconsistency | MEDIUM | tasks.md:101-102 (T039, T040) | Both are `[P]` and both edit `tests/data_model/test_annotations.py` (T039 creates it, T040 extends it) | Sequence them, or give T040 its own test file |
| F3 | Inconsistency | MEDIUM | tasks.md:87 (T030), :67 (T019), :100 (T038) | T030's verify runs every step of `check_contracts.py` at the end of Phase 3; the engine-drift step arrives with T038 and parity is a strict xfail until T077 | Say which steps are skipped while their input is absent, or verify with `--only` |
| F4 | Inconsistency | MEDIUM | tasks.md:73 (T022), :156 (T074); pyproject.toml:91, 109-112; scripts/check_raw_colours.py:31-42 | Generated code meets three existing gates unprepared: `ruff check .` and `ruff format --check .` over `src/kroker_api/`; `mypy src`; and the raw-colour gate, which scans every `.ts` under the dashboard and flags `#` followed by 3–8 hex digits, as generated MSW handlers will | Exclude the generated paths from ruff and from the raw-colour gate (and from mypy if needed) in the tasks that generate them |
| F5 | Inconsistency | MEDIUM | tasks.md:38, 66, 86, 97-99, 101-102, 104, 106, 148-149, 161-162 | 14 tasks have no verify command (T003, T018, T029, T035–T037, T039, T040, T042, T044, T069, T070, T079, T080); T075's is a human read | Give each the command that must pass: the test it names, `cc --only …`, or the file-size check |
| F6 | Inconsistency | LOW | tasks.md:132 (T061), :150 (T071) | T061's create-connection example "returns the role's tools" from `roles.yaml`, which a parallel phase writes; no check ties the example to the table | Have the example read from `roles.yaml`, or test it against the table |
| F7 | Inconsistency | LOW | plan.md:6, 60-61, 93, 105-143; research.md:168-182; quickstart.md:41 | Six slips: 35 against 34 data-plane operations; 8 against 7 engine-contract modules; "R-00…R-24" against 25; a tree that omits two files; "OQ-S1…OQ-S13" against 11 ruled; a quickstart pointer to a plan section in tasks.md | Correct the six |
| F8 | Inconsistency | LOW | tasks.md:62-67, :80 | `tests/contracts/` and `tests/contract/` differ by one letter | Rename `tests/contract/` to `tests/schemathesis/` |
| A1 | Duplication | LOW | spec-identity.md:203-238; tasks.md:44, 65; research.md:137-139 | The role → permission matrix will exist in three places (spec, oracle, `ROLE_PERMISSIONS`); only oracle ↔ code is compared | The step of E2 closes the second pair |
| B1 | Ambiguity | MEDIUM | contracts/data-plane-ingest-gateway.md:80; research.md:205-209 | `board.read` returns "tasks (claimable)" to a role that cannot claim; whether the output carries evidence bodies is not said | State the output fields, and that evidence bodies are not among them |
| B2 | Ambiguity | LOW | research.md:249-261 (R-25); tasks.md:150 (T071) | "Patterns" and the "reference matcher" are not defined: substring or regex, and on which text | Say what a pattern is and which fields it runs on |
| B3 | Ambiguity | LOW | tasks.md:64 (T016) | "API-facing = every area except `PLT`, unless listed" decides by default which scenarios need an example | List the non-API areas positively |
| C1 | Underspecification | LOW | plan.md:72; contracts/control-plane.md; contracts/data-plane-ingest-gateway.md | No inventory row is Enterprise, so `x-kroker-capability` is never exercised; the Principle I row implies it is | State that P7 freezes no Enterprise operation, or mark the ones that are |
| C2 | Underspecification | LOW | plan.md:118; tasks.md:45 (T007); api/CONVENTIONS.md:104-105 | `responses.yaml` gains "409/403 variants as needed"; no task owns it and domain authors may not edit it | Assign the additions to T007 |

### Coverage Summary

Tasks here are phase-2 tasks: they write the contracts a requirement is served by. The behaviour behind each requirement is the three track files, written after gate 2 (research R-00).

| Requirement key | Has task? | Task IDs | Notes |
|---|---|---|---|
| FR-ID (37), FR-PAR (1) | yes | T045, T046, T047, T061 | `company.update` and the role-change mark: D4, E1 |
| FR-DEC (27) | yes | T033, T048, T049 | — |
| FR-WRK (14), FR-RUN (10), FR-SH (8), FR-HOME (4), FR-CHT (11), FR-RD (7), FR-RT (4), FR-CLI (3) | yes | T050–T053, T062, T063 | chat text class: D1 |
| FR-FAC (20), FR-AGD (8), FR-HRN (3), FR-BLD (5), FR-AUT (7), FR-CON (10) | yes | T054–T060 | — |
| FR-GW (18), FR-BRN (16), FR-SWM (28), FR-LAB (14) | yes | T061, T064, T065, T068–T071, T040, T041 | `board.read`: E1, B1 |
| FR-PLT (30), FR-HYB (6) | contract side only | T037, T039–T044, T066, T067 | behaviour is the backend track |
| FR-X (18) | by lint rule and DDL test | T007, T011–T013, T039, T044 | — |
| FR-EXIT (3) | by story slice | T045–T071 | demonstrated in phase 5 |
| SC-001…SC-010, NFR-P7-01…NFR-P7-15 | phase 3 | — | plan.md §Commitments; E4 |

### Constitution Alignment Issues

- **D1 — CRITICAL.** II: "Customer content (class A: … prompts and completions …) MUST NOT be stored in the control plane." The plan's Principle II row (plan.md:73, 81-83) says there is none.
- **D2 — HIGH.** VIII: "Sandboxed coding harnesses may change only code and tests, never the contracts or specs they are judged against." The Principle VIII row (plan.md:79) does not address it.
- **D3 — MEDIUM.** VIII: "Documents move with their code in the same diff: stage clauses, `AGENTS.md` files, module docstrings."
- **D4 — HIGH.** V and FR-ID-034: an automation context MUST NOT change roles; the inventory does not mark the operation.

### Unmapped Tasks

- No requirement, by design: T001–T004 (setup), T011–T031 (the toolchain of p7-delivery §3.3), T072–T080 (the freeze).
- Contract tasks without a story label, against the format rule of tasks.md:21-27: T038, T042, T043.
- Without a track label, against the same rule: T078, T079, T080 (freeze tasks; `[INF]` fits them).

### Metrics

- Total requirements: 312 FR · 10 SC · 15 NFR-P7
- Total tasks: 80 (51 `[CT]`, 26 `[INF]`, 3 without a track label: T078–T080)
- Coverage: 137 FR (44 %) are named by an inventory row that a task writes; the other 175 are screen behaviour and platform work, left to the track files by R-00. Of the API-dependent requirements spot-checked, 15 are served and 1 carries a wrong mark (D4)
- Ambiguity count: 3 · Duplication count: 1 · Underspecification count: 2
- Critical issues: 1 (D1) · High: 3 (D2, D4, E1) · Medium: 8 · Low: 10 · Total: 22

### Next Actions (at the first reading)

1. Resolve D1 before `/speckit-implement`: it decides a table and an operation shape.
2. Resolve D2, D4 and E1 in the same round: two spec lines, one contract mark, one paragraph.
3. Then adjust tasks.md for D3, E2 and F1–F5 and run `/speckit-tasks` or a tasks checklist again.

### Addendum — the 23:14 revision

The author answered the first reading between 23:13 and 23:14 (plan.md 23:14:22; research.md 23:14:46; tasks.md, contracts/control-plane.md and quickstart.md 23:14:40; spec-work.md, spec-agents.md and spec-identity.md 23:13:37). Each answer was read at its site.

| ID | Status at 23:14 | Evidence |
|---|---|---|
| D1 | Resolved for chat; open for proposals, now MEDIUM | FR-CHT-012 (spec-work.md:271-277); the Principle II row records the reading and flags it for the owner at gate 2 (plan.md:73). The `proposal` row (data-model.md:35), written by the retro pass, has no such rule |
| D2 | Resolved | plan.md:155-163 and :79; tasks.md:21-24; T005 |
| D3 | Open | T001 and T004 unchanged; AGENTS.md untouched |
| D4 | Resolved | control-plane.md:43-45 |
| E1 | Resolved | spec-identity.md:206; spec-agents.md:61-75 |
| E2 | Resolved | research.md:141-143; T017 |
| E3 | Resolved | control-plane.md:10-11 |
| E4 | Open, low | p7-delivery.md:163-165 unchanged |
| E5 (new) | HIGH | No ingest write carries an assistant message or a proposed card. The ingest rows are hints (ids only), heartbeat, audit and six lookups (contracts/data-plane-ingest-gateway.md:60-68). `chat_message` and `chat_card` are control-store tables (data-model.md:29-30). FR-CHT-012 names "the posting path (ingest)" (spec-work.md:276-277); FR-PLT-003 lists "event hints and the lookups an activity needs" (spec-platform.md:77-80); concept.md:1223 shows the card arriving by ingest. AS-EXIT1-01 depends on it |
| F1–F5 | Open | tasks.md:86-87 (T024, T025), :95 (T030), :109-110 (T039, T040), :155-157 (T068–T070), and the fourteen tasks without a verify command are unchanged |
| F6 | Open, low | tasks.md:140 (T061) |
| F7 | Resolved | plan.md:6, 60-63, 93-94, 125; quickstart.md:41 |
| F8, A1 | Unchanged, low | — |
| F9 (new) | LOW | R-11 parses the spec's Markdown table for the cell check and still lists that as its rejected alternative (research.md:141-148) |
| B1–B3, C1, C2 | Open, low | Unchanged |

Metrics at 23:14: 24 findings — resolved 6 · Critical 0 · High 1 (E5) · Medium 8 (D1, D3, F1–F5, B1) · Low 9. Coverage and task counts are unchanged (313 requirements after FR-CHT-012; 80 tasks).

### Next Actions (at the 23:14 revision)

1. Add the ingest write for a published message or card before `/speckit-implement`: the operation, its engine-contract shape, the 4,000-character bound, a clause in FR-PLT-003 and a task (E5).
2. In the same round: the proposal text's rule (D1) and the two `AGENTS.md` edits (D3).
3. Then tasks.md for F1–F5 and a tasks checklist again.

Remediation edits are suggested, not applied; no spec, plan or tasks file was changed.

VERDICT: fixes-needed

---

## Analysis re-run — round 2

**Request**: review brief `.workspace/tmp/2026-11-24-027-review-round2-brief.md`, part 3. Read-only.
**Revisions judged, by modification time**: spec.md 22:52:22; spec-work.md, spec-agents.md, spec-identity.md 23:13:37; spec-decisions.md, spec-platform.md, traceability.md 23:25:30; spec-factory.md 22:38:41; plan.md, research.md, quickstart.md, contracts/data-plane-ingest-gateway.md 23:25:55; contracts/control-plane.md 23:14:40; data-model.md 22:26:27; tasks.md 23:26:50.

### Status of the round-1 findings

| ID | Status | Evidence |
|---|---|---|
| D1 | Resolved in the artifacts; the owner's ruling is still due at gate 2 | FR-CHT-012 (spec-work.md:271-277), FR-DEC-045 (spec-decisions.md:235-240), FR-PLT-003 (spec-platform.md:77-85); plan.md:73 records the reading and flags it for the owner. concept §6.3 is unchanged; one sentence there, once the owner rules, makes the architecture of record match |
| D2 | Resolved | plan.md:155-163; tasks.md:21-24; T005 |
| D3 | Resolved | T001 and T004 (tasks.md:41, :44) edit `AGENTS.md` |
| D4 | Resolved | control-plane.md:43-45 |
| E1, E2, E3 | Resolved | spec-identity.md:206; spec-agents.md:61-75; research.md:141-143; control-plane.md:10-11 |
| E4 | Mostly resolved | T010 (tasks.md:53) carries four of the nine QA commitments into p7-delivery §4.3; T080 hands all of them to the track files → G7 |
| E5 | Resolved | the three `published_*` rows (contracts/data-plane-ingest-gateway.md:69-71), `published.py` (:114), FR-PLT-003, and tasks T036, T038, T052, T067 |
| F1–F5 | Resolved | T025 after T024 (tasks.md:84); T040's own test file (:107); T068 `[P]` (:152); T030 `--only` (:92); the ruff and raw-colour exclusions (T020 :76, T022 :78); a verify line on every task |
| F6–F9, A1, B1, B2, B3, C1, C2 | Resolved | T071 (tasks.md:155); plan.md:6, 60-63, 93-94, 125; quickstart.md:41; `tests/schemathesis/`; research.md:148-150; T017; contracts/data-plane-ingest-gateway.md:83; research.md:267-282; T016 (tasks.md:69); plan.md:72; T007 (tasks.md:50) |

### New findings

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|---|---|---|---|---|---|
| G1 | Underspecification | HIGH | contracts/data-plane-ingest-gateway.md:71; contracts/control-plane.md:72-73; data-model.md:35; spec-decisions.md:228-240; spec-platform.md:77-85; tasks.md:103, :125, :148 | A proposal's change has no carrier. The ingest row says "definition change by reference"; `decisions_applyProposal` takes no body and MUST create a new version (FR-DEC-043); the `proposal` row holds now, proposed and why and no draft or change; FR-PLT-003 does not let ingest carry a class-C change; no write creates a draft. T036, T049 and T067 cannot be written without deciding it | Choose the shape — a structured class-C change in the ingest body, or a reference to a draft with a named creator — and write it into FR-DEC-045 or FR-PLT-003, the `proposal` row, the inventory row and the three tasks |
| G2 | Underspecification | MEDIUM | contracts/data-plane-ingest-gateway.md:69-71; research.md:187-190; spec-work.md:246-249; constitution.md:88; spec-platform.md:214-216 | The three `published_*` writes carry no idempotency key, on a channel that delivers at least once (an activity; hints queue and arrive later). A retry posts a message, or a confirmable card, twice; FR-CHT-004's "confirmable once" holds per card and does not cover it | A deterministic key on each write, 409 on a replay with another body, one clause in FR-PLT-003 or FR-CHT-004 |
| G3 | Inconsistency | MEDIUM | spec.md:117-120; spec-work.md:414-420; traceability.md:181; plan.md | PR-7 and FR-CLI-003 promise that the plan names the internal tools that reach the engine directly, and the trace verifies FR-CLI-003 by "the plan's named list". plan.md has no such list | One line in plan.md with the tools and their paths |
| G4 | Inconsistency | LOW | spec.md:622-623; traceability.md | The coverage map says the trace has "312 rows"; it has 314 | Correct the count, or drop it |
| G5 | Inconsistency | LOW | spec.md:185-189; spec-work.md:267-270 | FR-X-017 says "people-written text field"; FR-CHT-011 classes chat text as B whoever wrote it | Align FR-X-017 |
| G6 | Inconsistency | LOW | tasks.md:84, :174 | T025 says "after T024"; §Dependencies still lists T024…T028 in parallel | Fix the dependencies line |
| G7 | Inconsistency | LOW | tasks.md:53; plan.md:236-245; p7-delivery.md:163-166 | T010 adds four of the nine QA commitments to p7-delivery §4.3 | Add the other five, or say the rows are a summary |
| G8 | Underspecification | LOW | tasks.md:52, :155, :167, :203, :206 | T009 does not list the `published` tag; T071's verify leaves out the test it adds; T080's verify is a read, not a command; the story view omits T038 (US1) and T042, T043 (US4) | Four one-line edits |
| G9 | Inconsistency | LOW | contracts/data-plane-ingest-gateway.md:75-77; research.md:284-288; tasks.md:49 | Three stale sentences: the gateway heading's "FR-GW-002 + `board.read`", the open item for R-18, T006's "plus `company.update`" | Refresh |

### Constitution Alignment Issues

None open. D1's reading (model-written chat and proposal text is class B, published, bounded) is written in the spec and the plan and waits for the owner at gate 2.

### Coverage Summary (change since round 1)

| Requirement key | Has task? | Task IDs | Notes |
|---|---|---|---|
| FR-CHT-011, FR-CHT-012, FR-PLT-003, FR-DEC-045 | yes | T036, T038, T052, T067 | G1, G2 |
| All other groups | unchanged | — | 314 requirements after FR-DEC-045 |

### Metrics (round 2)

- Total requirements: 314 FR · 10 SC · 15 NFR-P7 · Total tasks: 80 (51 `[CT]`, 29 `[INF]`)
- Coverage: 158 of 314 FR (50 %) are named by an inventory row that a task writes, with the inventory's ranges expanded; round 1 counted 137 of 312 without expanding them
- Round-1 findings: 24 — 23 resolved, 1 mostly (E4 → G7)
- New findings: 9 — Critical 0 · High 1 (G1) · Medium 2 (G2, G3) · Low 6

### Next Actions (round 2)

1. Settle G1 and G2 before T036, T049 and T067 are written (plan pass 2, findings 1 and 2).
2. G3 and the two spec lines (G4, G5) in the same round.
3. Then the tasks notes (G6–G8).

Remediation edits are suggested, not applied; no spec, plan or tasks file was changed.

VERDICT: fixes-needed
