# Specification Quality Checklist: P7 team console (027-p7-console)

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-11-24
**Feature**: [spec.md](../spec.md) (+ spec-identity, spec-decisions, spec-work, spec-factory, spec-agents, spec-platform, contract-review)

## Content Quality

- [x] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [x] No implementation details leak into specification

## Notes

- **Iteration 1 (2026-11-24)**: all items pass.
- **Implementation detail**: no framework, language or database name
  appears in the spec files (checked by search); third-party product names
  appear only as scenario fixtures and UI labels (corrected after pass 2). The spec does use the
  architecture vocabulary accepted at gate 1 — control and data plane,
  trust zones, content classes, principals, sandbox tiers, queues, the
  identity protocol — because these are binding constraints from ADR-27…36,
  not choices made here. `contract-review.md` is a review of the contract
  skeleton and talks about contract shapes by design; it is not a
  requirements file.
- **Non-technical readers**: the exit stories (spec.md) and the screen
  stories read for a product owner; spec-platform.md is necessarily
  operational and is aimed at the BE and QA tracks.
- **Clarifications**: none left inline. Eleven open questions
  (OQ-S1, OQ-S2, OQ-S5…OQ-S13; OQ-S3 and OQ-S4 were retired in drafting)
  were answered by the owner at the spec gate (every recommendation
  accepted, binding). Contract-shape questions are CR-01…CR-25.
- **Conditional requirements**: FR-WRK-014, FR-FAC-012 (Q1), User Story 1
  and FR-SWM-008 (Q2), FR-BRN-020 (Q3) are marked; their acceptance waits on
  BE-3.
- **Testability check**: every acceptance scenario names a surface, an
  actor and an observable outcome; ids are `AS-<area>-<nn>` for direct use
  as `x-kroker-scenario` values (CR-07). Cross-file references were checked
  mechanically: no duplicate ids and no reference to an undefined id.
- **File size**: every file under the 1000-line ceiling (largest: spec.md,
  about 730 lines after the review fixes).

---

# Pass 2 — SPEC & PLAN REVIEWER (spec domain)

**Created**: 2026-11-24 · **Artifact**: [spec.md](../spec.md) + spec-identity, spec-work, spec-decisions, spec-factory, spec-agents, spec-platform (2,629 lines, all read; `contract-review.md` not judged) · **Domain**: spec
**Pass**: 2 · **Depth**: standard · **Audience/timing**: SPEC & PLAN REVIEWER, after the owner's spec-gate ruling (spec.md:7), before the gate-2 freeze
**Method note**: `/speckit-checklist` with the target named by the requester; FEATURE_DIR from `.specify/feature.json` (the prerequisite script is PowerShell-only on this host; its resolution replicated). No clarifying questions. No `before_checklist`/`after_checklist` hooks. Constitution v1.1.0 loaded. Sources of record read where an item depends on them: decision.md §19, v14 §2.2, §4.1, §6.2, §14, §16.3, concept.md §18, open-questions.md, PRD.md §7. spec.md changed at 22:21 during the review (Status and the ruling paragraph at spec.md:560); line numbers are against that revision. `[x]` holds · `[~]` partial · `[ ]` gap.

## Requirement Completeness

- [x] CHK001 — Does every milestone exit check exist as an acceptance scenario? [Coverage, Spec §FR-EXIT-003 (spec.md:434); decision.md §19] — 3 of 32 exit clauses have none: M0 "every CI contract gate live"; M3 "P5's tidy-up demonstration re-run with its before/after delta recorded"; M4 "Work filters by project, **source** and mode". `tidy`, `P5` and `contract gate` occur 0 times in the seven files, and no scenario filters Work by source → Gap 1
- [x] CHK002 — Does every functional requirement trace to at least one acceptance scenario? [Traceability, Gap] — there is no FR → scenario map (§Coverage map is epic, milestone, screen and flow → file) and no scenario cites an FR id; 309 FRs share 159 scenarios. Sampled, with no scenario: FR-ID-043, -050, -052, -060, -061; FR-DEC-010, -042; FR-CHT-010; FR-RT-004; FR-BRN-011, -012; FR-SWM-018; FR-PLT-005, -016, -019, -030, -031 → Gap 2
- [x] CHK003 — Is every acceptance scenario inside a prioritised, independently testable story? [Completeness, Spec §User Scenarios (mandatory); spec-template "INDEPENDENTLY TESTABLE", "Assign priorities"] — 29 scenarios in spec-agents.md (AS-GW-\*, AS-BRN-\*, AS-SWM-\*, AS-LAB-\*) belong to no story; 23 of the 27 domain stories have no Independent Test and none a priority rationale; the five exit stories have both → Gap 3
- [x] CHK004 — Is every screen, flow, decision kind and role of the sources of record carried or excluded? [Coverage, Spec §Scope, §Coverage map] — v14 §16.3: all 20 areas carried or excluded; concept.md §18: 5 of 5 flows; the catalogue's 15 kinds cover the engine's default gates (clarify, architecture, plan, merge, deploy) plus task, tool and budget; 7 Community roles × 35 permissions, 5 agent roles; FR-1500…1515 and E-93…E-109 each cited
- [x] CHK005 — Are identifiers complete and unique across the split files? [Consistency, Spec §File map] — 309 FR, 159 AS, 10 SC, 7 PR, 27 US, 11 OQ-S ids; no duplicate, no reference to an undefined id (mechanical)
- [x] CHK006 — Is every cross-cutting business rule of v14 §14 carried? [Coverage, v14 §14 rule 11; Spec §Cross-cutting rules] — 21 of 22 are. Rule 11 (Brain and memory are advisory; validators and contracts outrank them; retains are scrubbed; recall is snapshotted per run) survives only as FR-BRN-007's "no scores"; `outrank`, `scrubbed` and `snapshotted` occur 0 times → Gap 5

## Requirement Consistency

- [x] CHK007 — Are requirements that govern one action consistent across files? [Conflict] — three pairs are not. (a) FR-CHT-002 (spec-work.md:218) "Apply proposal starts measurement first and applies only after it" against FR-DEC-043 (spec-decisions.md:223) and AS-DEC-15 (:124): Apply is not offered and is refused for an unmeasured proposal, and applying is a separate person's action after measuring. (b) FR-CLI-001 (spec-work.md:375): benchmark start and score are operations acting as the token's person, against FR-CLI-003 (:381) and PR-7 (spec.md:113): benchmarks are internal tools that reach the engine directly as Kroker; P7-OQ-7's answer carries both readings and §Reconciled conflicts (spec.md:544) does not list it. (c) The Kroker card "Approve / deny tool" (FR-CHT-002, FR-CHT-003 :222: a confirm checked against a permission) against the `tool.escalation` decision (FR-DEC-004 spec-decisions.md:141: routed role, first answer wins, deny on timeout); v14 §2.2 says the card does "Same as Inbox", the spec does not → Gap 4
- [x] CHK008 — Are the Work screen's filters consistent with its list contract and its exit check? [Conflict, FR-WRK-003 (spec-work.md:259) ↔ FR-WRK-008 (:273); decision.md §19 M4] — FR-WRK-003 offers Mode and four status filters, as v14 §4.1, with no source filter; FR-WRK-008 requires filtering by source; AS-WRK-04 (:94) exercises Mode and "Needs you" only → Gap 1
- [~] CHK009 — Are enumerated vocabularies consistent where they overlap? [Consistency] — FR-SH-004 (spec-work.md:184) defines five status-dot states; FR-WRK-005 (:266) defines six outcomes and `escalated` has no dot. FR-GW-003 (spec-agents.md:71) cites SC-009 for the role-table test; SC-009 (spec.md:516) lists five adversarial checks and not that test, which is AS-GW-06 (spec-agents.md:46) → Gap 7
- [~] CHK010 — Is one concept named one way across the files? [Consistency, Spec §Vocabulary, PR-1] — PR-1 fixes three principal kinds, but the system kind appears as "Kroker (the system)" (spec.md:76), "Kroker service" (FR-ID-034 spec-identity.md:195, FR-AUT-002 spec-factory.md:282), "system principal" (AS-EXIT2-05 spec.md:285) and "Kroker principal" (PR-7 spec.md:117, FR-CLI-003 spec-work.md:382) → Gap 8

## Acceptance Criteria Quality

- [x] CHK011 — Is every success criterion measurable? [Measurability, Spec §Success Criteria] — SC-001…010 each state a count, a rate or a bound (100 %, 0, 2 s in 95 % of cases, 5 runs on 2 hosts)
- [~] CHK012 — Can every acceptance scenario's outcome be observed? [Measurability, AS-PLT-01 (spec-platform.md:20)] — "the run completes with the same outcome it would have had" compares against an unobservable counterfactual; "completes `completed`, like an uninterrupted run of the same inputs" is observable → Gap 6
- [x] CHK013 — Is the record of the spec-gate ruling complete and reproducible? [Consistency, Spec §Open questions (spec.md:558-576)] — the table holds 11 rows (OQ-S1, S2, S5…S13) and the ruling binds "every recommended option below"; pass 1 of this file says "Thirteen open questions (OQ-S1…OQ-S13)"; OQ-S3 and OQ-S4 are neither defined nor cited, with no note; the column is still headed "Provisional" (:564) and OQ-S8 still reads "owner to confirm" (:571) though the ruling accepted it → Gap 9

## Non-Functional Requirements

- [x] CHK014 — Are the PRD's non-functional requirements mapped as carried, tightened or deferred? [Gap, Dependency, PRD.md §7; delivery plan §3.1 names the PRD as a source] — "NFR" occurs 0 times in the seven files. NFR-1 "waits of ≥ 7 days supported" has no stated chain wait limit and sits against the catalogue's gate deadlines (auto-reject at the gate's deadline); NFR-2 "50 concurrent runs" against SC-007's 5; NFR-4 (every retry and cost item reconstructible) and NFR-5's scrub clause have no counterpart; NFR-3, -5, -7 and -9 are carried in substance; NFR-8 and NFR-10 are neither carried nor declared out of scope → Gap 5
- [x] CHK015 — Are non-functional requirements specified where the screens and the platform depend on them? [Gap] — none for accessibility (keyboard, focus, contrast, screen reader: 0 mentions), browser support and responsive behaviour, localisation, data retention, recovery objectives (RPO/RTO; US-PLT-1 "Nothing is lost" rests on a backup of unstated age), a failed upgrade and rollback, API latency budgets. The `process` tier is "development and tests only" (FR-PLT-022 spec-platform.md:126) but nothing forbids it under `prod`, where PRD NFR-9 treats every repository as hostile → Gap 5

## Requirement Clarity

- [x] CHK016 — Is the spec free of placeholders and unresolved markers? [Ambiguity] — no TODO, TBD, ??? or [NEEDS CLARIFICATION]; the one open name (`triage.hold`, "name proposed", spec-decisions.md:30) is flagged where it is used
- [~] CHK017 — Is every threshold and window that a test or a contract depends on quantified? [Clarity] — not: the licence grace period (FR-ID-042 spec-identity.md:250); the budget increment (catalogue `budget`, spec-decisions.md:38); the event retention window (FR-RT-003 spec-work.md:367); the data-plane token's life, "minutes" (FR-PLT-004 spec-platform.md:75); toast durations, "about 3 s" (FR-X-012 spec.md:161); what "readably" renders for an unknown value (FR-X-016 spec.md:177); the Brain storage-bar threshold, stated only by AS-BRN-06's example (spec-agents.md:153; v14 §6.2: above 80 %) and not by FR-BRN-002 (:164); what decides that a version "reads as instructions to agents" (FR-BRN-006 :179) → Gap 6
- [~] CHK018 — Does every person action name its permission? [Clarity, Spec §Permission matrix (spec-identity.md:202-237); SC-003] — every permission token used in the seven files is defined in the matrix; "Dismiss" a proposal (FR-DEC-043, spec-decisions.md:225) names none and no row covers it → Gap 6
- [x] CHK019 — Are the conditional requirements marked and consistent with the engine-quality table? [Consistency, Spec §Engine-quality dependencies (spec.md:438)] — FR-WRK-014 and FR-FAC-012 (Q1), FR-SWM-008 (Q2), FR-BRN-020 (Q3) carry the marker; the table names the same four with a deadline

## Dependencies & Assumptions

- [x] CHK020 — Are the sources of record, the assumptions and the resolved source conflicts stated, and do the cited ids exist? [Assumption, Spec §Sources of record, §Assumptions, §Reconciled conflicts] — 7 assumptions, 9 reconciled conflicts; every ADR (5, 6, 9, 21, 26…36), epic (E-93…E-109) and FR-1500…1515 cited exists in its source; P7-OQ-8 resolves to decision.md:168
- [~] CHK021 — Does every section reference resolve? [Consistency] — one does not: spec-decisions.md:5 cites "§14 rules 2, 23" and v14 §14 has 22 rules → Gap 7

## Notes on pass 1 above

- "No framework, language, database or product name appears in the spec files": product names do appear, as scenario fixtures (Claude Code, Codex CLI, Cursor, OpenCode, GitHub, Slack, Sentry, Linear, Anthropic). Harmless; the claim is wider than the fact.
- "Thirteen open questions (OQ-S1…OQ-S13)": eleven are listed (CHK013).
- "Cross-file references were checked mechanically … no reference to an undefined id": holds for FR, AS, SC, PR, US and OQ-S ids (CHK005); section references are not covered by it (CHK021).

## Findings

1. **Exit-check clauses without an acceptance scenario — BLOCKING (CHK001, CHK008).** FR-EXIT-003 makes every exit check of decision.md §19 a mapped test; three clauses have no scenario to map to. Fix: add scenarios for M0's CI contract gates and M3's tidy-up re-run, or state in FR-EXIT-003 that those two are tracked by the delivery plan and not by this spec; for M4, give FR-WRK-003 a source filter and a scenario, or record that the exit check's "source" is API-only (FR-WRK-008).
2. **No requirement → scenario trace; sampled requirements with none — BLOCKING (CHK002).** Pass 1 ticks "All functional requirements have clear acceptance criteria" without evidence; 17 sampled FRs, among them three the constitution states directly (FR-PLT-005, -016, -030), have no scenario. Fix: add an FR → AS column to §Coverage map, and for each FR that has none either a scenario or an explicit "verified by inspection: …".
3. **Scenarios outside a story; stories without an independent test — non-blocking (CHK003).** Wrap the 29 scenarios of spec-agents.md in prioritised stories and give the 23 stories an Independent Test, or state in spec.md that the scenario is the unit of test and stories only group them.
4. **Three conflicting requirement pairs — BLOCKING (CHK007).** Each decides a contract: the precondition of Apply (proposals), whether benchmark commands are operations, and who may approve a tool escalation. Fix: pick one reading per pair, align the other file, and list pair (b) in §Reconciled conflicts.
5. **Non-functional requirements — non-blocking (CHK006, CHK014, CHK015).** Add an NFR section that maps PRD NFR-1…10, carries v14 rule 11, and states recovery objectives, retention, upgrade and rollback, accessibility, browser support and latency budgets, or names each as out of scope for P7.
6. **Unquantified parameters and an unobservable outcome — non-blocking (CHK012, CHK017, CHK018).** Give each listed threshold a value or a setting with a default; reword AS-PLT-01; name the permission for Dismiss.
7. **Reference and vocabulary slips — non-blocking (CHK009, CHK021).** "rules 2, 23" → the intended rule; FR-GW-003 → AS-GW-06; one mapping from outcome to status dot.
8. **Four names for the system principal — non-blocking (CHK010).** Use one term (the vocabulary's Kroker) in PR-7, FR-ID-034, FR-AUT-002, FR-CLI-003 and AS-EXIT2-05; the contract encodes principal kinds.
9. **Spec-gate ruling record — non-blocking (CHK013).** State what became of OQ-S3 and OQ-S4, correct "Thirteen", retitle the column "Decision", and drop "owner to confirm" from OQ-S8.

## Metrics

- Checklist items: 21 — hold 6, partial 6, gap 9
- Sources checked: decision.md §19 (32 exit clauses, 3 uncarried) · v14 §14 (22 rules, 1 uncarried) · v14 §16.3 (20 areas, 20 carried or excluded) · concept.md §18 (5 of 5 flows) · PRD.md §7 (10 NFRs, 0 cited)
- Ids: 309 FR · 159 AS · 10 SC · 7 PR · 27 US (32 with the five exit stories) · 11 OQ-S — duplicates 0, undefined references 0
- Stories with an Independent Test: 9 of 32 · scenarios outside a story: 29 of 159
- BLOCKING gaps: 3 (1, 2, 4) · non-blocking: 6 (3, 5, 6, 7, 8, 9)

VERDICT: fixes-needed

---

# Pass 3 — SPEC & PLAN REVIEWER (spec domain, re-verification)

**Created**: 2026-11-24 · **Artifact**: [spec.md](../spec.md) + the six domain files, [`traceability.md`](../traceability.md) · **Domain**: spec
**Pass**: 3 · **Depth**: standard · **Audience/timing**: SPEC & PLAN REVIEWER, after the author's answers to pass 2, before the gate-2 freeze
**Request**: review brief `.workspace/tmp/2026-11-24-027-review-plan-brief.md`, part 1 — re-verify findings 1–9 of pass 2.
**Method note**: `/speckit-checklist`; each fix read at its site in the current files, plus the mechanical battery of pass 2 repeated (ids, permissions, trace). Files judged, by modification time: spec.md 22:40:44 (716 lines); spec-work.md 22:38:18; spec-identity.md 22:38:28; spec-decisions.md and spec-factory.md 22:38:41; spec-platform.md 22:38:55; spec-agents.md 22:39:08; traceability.md 22:40:33. plan.md and tasks.md were not judged here; where a spec claim depends on them the item says so and is taken up in Parts 2 and 4. `[x]` holds · `[~]` partial · `[ ]` gap.

## Requirement Completeness

- [x] CHK022 — Does every milestone exit check of decision.md §19 exist as an acceptance scenario? [Coverage; FR-EXIT-003 (spec.md:443-445); pass-2 finding 1] — the three clauses missing in pass 2 now have one. M0 "every CI contract gate live" → AS-PAR-02 (spec-work.md:169-173). M3 "P5's tidy-up demonstration re-run with its before/after delta recorded" → AS-PLT-10 (spec-platform.md:35-39) and FR-PLT-028 (:152-155), whose three defect ids exist in ROADMAP.md and decision.md. M4 "Work filters by project, source and mode" → the Source filter of FR-WRK-003 (spec-work.md:277-281) and AS-WRK-07 (:103-107). The other 29 clauses were verified in pass 2; their requirements are unchanged in id and were spot-read
- [x] CHK023 — Does every functional requirement trace to an acceptance scenario or to a named check? [Traceability; traceability.md; pass-2 finding 2] — 312 rows for 312 requirements: each once, none absent, none under the wrong file heading; every scenario id cited exists. 250 rows name a scenario (213 only a scenario, 37 a scenario and a check); 62 name only a check, a test or an inspection, each with a kind label (25 component, 15 backend, 16 QA-stage, 6 contract, 6 inspection, 5 lint, 2 phase-2 check). The 17 requirements sampled in pass 2 are all traced
- [x] CHK024 — Is the unit of test stated where the stories do not carry it? [Completeness; spec.md:193-198; pass-2 finding 3] — "the acceptance scenario is the unit of test: stories only group scenarios … the QA track maps tests to scenario ids (QA-1)"; QA-1 of p7-delivery §4.3 is that map

## Requirement Consistency

- [x] CHK025 — Are the three pairs that conflicted in pass 2 consistent now? [Conflict; pass-2 finding 4] — (a) FR-CHT-002 (spec-work.md:230-239) never applies an unmeasured proposal, as FR-DEC-043 (spec-decisions.md:228-231) and AS-DEC-15 (:124-125). (b) FR-CLI-001 (spec-work.md:395-397), FR-CLI-003 (:401-404) and PR-7 (spec.md:114-120) agree: benchmark start and score are operations, the corpus and record tooling stay internal; §Reconciled conflicts has the row (spec.md:587). (c) The "Approve / deny tool" card is the `tool.escalation` decision (FR-CHT-002, FR-CHT-003 :240-243, FR-DEC-015 spec-decisions.md:177-180)
- [~] CHK026 — Is the second step of the Apply proposal card one card confirm or two? [Conflict, Clarity; FR-CHT-002 (spec-work.md:234-236) ↔ FR-CHT-004 (:244-247), AS-CHT-01 (:71-74); CR-16 (contract-review.md:53)] — FR-CHT-002: a confirm starts the measurement, and "once measured, the card offers Apply, which applies as the confirming person". FR-CHT-004: a card is confirmable once and a later confirm is refused. Read as a second confirm of the same card, Apply is refused; read as FR-DEC-043's Apply operation, which "under FR-DEC-043" suggests, it is not a card confirm and both hold. New with the fix for (a); one clause removes the doubt → Note 1

## Non-Functional Requirements

- [x] CHK027 — Are the non-functional requirements stated, mapped and carried? [NFR; spec.md:496-517; pass-2 finding 5] — 15 rows; PRD NFR-1…10 each mapped (NFR-2 deferred beyond the exit, NFR-8 carried as project isolation, NFR-10 out of scope). v14 rule 11 is FR-BRN-021 (spec-agents.md:215-220). The `prod` profile refuses the `process` tier (FR-PLT-022 spec-platform.md:132-136; NFR-P7-08). Recovery (NFR-P7-10), retention (NFR-P7-11), accessibility (NFR-P7-12), browsers (NFR-P7-13), language (NFR-P7-14) and latency (NFR-P7-15) have values
- [x] CHK028 — Is every threshold a test or a contract depends on quantified, and is AS-PLT-01 observable? [Clarity, Measurability; pass-2 finding 6] — toasts 2.8 s and 5.2 s (FR-X-012 spec.md:163-165); an unknown value as a neutral chip with the raw value (FR-X-016 :179-182); licence grace 30 days (FR-ID-042 spec-identity.md:251-253); budget increment a project setting, default $10 (spec-decisions.md:38); hints kept 24 hours (FR-RT-003 spec-work.md:387-390); gateway token 10 minutes (FR-PLT-004 spec-platform.md:81-84); storage bar above 80 % (FR-BRN-002 spec-agents.md:164-166); the injection filter "a versioned rule set, fixed in the plan" (FR-BRN-006 :180-186). AS-PLT-01 ends `completed` with no step missing or duplicated (spec-platform.md:20-23). Dismiss needs `proposal.apply` (FR-DEC-043 spec-decisions.md:230-231; matrix spec-identity.md:223)

## Requirement Clarity

- [x] CHK029 — Are the reference slips of pass 2 corrected? [Consistency; pass-2 finding 7] — spec-decisions.md:5 cites "§14 rules 2, 5" and both are the rules the file uses; FR-GW-003 cites AS-GW-06 (spec-agents.md:71-74); FR-SH-004 maps the six outcomes of FR-WRK-005 (spec-work.md:286-288) to five dots (:194-197)
- [x] CHK030 — Is the system principal named one way? [Consistency, Spec §Vocabulary; pass-2 finding 8] — "the Kroker principal" in PR-7 (spec.md:119), AS-EXIT2-05 (:297), AS-EXIT4-03 (:359-360), FR-ID-034 (spec-identity.md:196), FR-AUT-002 (spec-factory.md:282) and FR-CLI-003 (spec-work.md:403). "Kroker service" is only the UI label those two requirements define and the run-as value of AS-EXIT3-01 (spec.md:321-322); "system principal" occurs 0 times

## Dependencies & Assumptions

- [x] CHK031 — Is the record of the spec-gate ruling complete? [Consistency; spec.md:591-610; pass-2 finding 9] — OQ-S3 and OQ-S4 are marked retired (:593-595); the column is "Decision" (:598); OQ-S8 reads "(a)" (:605); the pass-1 notes are corrected (this file, :35-43 and :47-51)
- [x] CHK032 — Are the identifiers still unique and defined after the edits, and is every permission used in the matrix? [Consistency; pass-2 CHK005, CHK018] — 312 FR, 162 AS, 15 NFR-P7, 10 SC, 7 PR, 27 US, 11 OQ-S; no duplicate, no reference to an undefined id. 35 permissions in the matrix; every permission token used in the seven files is among them
- [~] CHK033 — Do the checks the trace and the NFR rows rely on exist where they are said to be fixed? [Dependency; traceability.md; FR-BRN-006 (spec-agents.md:182); NFR-P7-01, -12, -13, -15 (spec.md:503, :514-517)] — QA-1…QA-6, BE-2, T019 and T043 resolve (p7-delivery §4.3; plan.md; tasks.md). Not resolved in the files read for this pass: the four lint rules the trace names (`kroker/open-enum`, `kroker/permission-required`, `kroker/content-class`, `kroker/starts-work-idempotency`) are in research.md only, not in plan.md (22:27:40) or tasks.md (22:41:40); "axe scan per screen", "browser matrix", "7-day wait with a time-skipped engine" and "timing run" are in none of plan.md, tasks.md and p7-delivery.md, and the QA-3, QA-4 and QA-5 rows of p7-delivery §4.3 do not list them. A plan and tasks matter → carried to Parts 2 and 4
- [~] CHK034 — Is the trace complete in the other direction, and are the new cells exact? [Traceability, Clarity] — six scenarios are cited by no requirement row: AS-EXIT1-05 (spec.md:239), AS-HYB-02 (:392), AS-FAC-08 (spec-factory.md:65), AS-ID-21 (spec-identity.md:116), AS-PLT-01 (spec-platform.md:20), AS-WRK-06 (spec-work.md:100). NFR-P7-04 (spec.md:506) cites PRD NFR-6 as carried, but its text carries NFR-6's auditability half only; the cache-hit half is neither in the row nor marked "unchanged by P7". NFR-P7-13 (:515) reads as a full browser × system matrix, and Safari exists on macOS only. FR-X-016 renders an unknown value as a neutral chip while FR-SH-004 renders an unknown outcome as the hollow dot (spec-work.md:194-197). The pass-1 notes still say "provisional answer … the owner confirms" (this file, :47-51) and "682 lines" (:59-60); spec.md is 716 → Notes 2–4

## Result of pass 2, finding by finding

| Pass-2 finding | Status | Evidence |
|---|---|---|
| 1 Exit clauses without a scenario (blocking) | resolved | CHK022 |
| 2 No requirement → scenario trace (blocking) | resolved | CHK023 |
| 3 Scenarios outside a story; no Independent Test | resolved | CHK024 |
| 4 Three conflicting pairs (blocking) | resolved; one new doubt | CHK025, CHK026 |
| 5 Non-functional requirements | resolved | CHK027 |
| 6 Unquantified parameters; unobservable outcome; Dismiss | resolved | CHK028 |
| 7 Reference and vocabulary slips | resolved | CHK029 |
| 8 Four names for the system principal | resolved | CHK030 |
| 9 Spec-gate ruling record | resolved | CHK031 |

## Notes (none blocks)

1. **The Apply proposal card's second step (CHK026).** State that after the measurement the card leads to FR-DEC-043's Apply operation, which is not a card confirm, or exempt this card in FR-CHT-004. Until it is stated, CR-16's `409 card_already_confirmed` is the unconditional reading.
2. **Trace and NFR cells (CHK034).** Cite the six scenarios under the requirements they verify, or say the trace runs one way. Mark PRD NFR-6's cache-hit half as unchanged by P7 or cite AS-EXIT4-06. Write the browser matrix per system.
3. **Wording (CHK034).** One rendering for an unknown value (FR-X-016, FR-SH-004). Refresh the two pass-1 notes.
4. **Carried forward (CHK033).** Part 2: the plan's lint rule set and FR-BRN-006's injection rule set. Part 4: tasks for the axe scan, the browser matrix, the 7-day wait and the timing run.

## Addendum — the 22:52 revision

Between 22:52 and 22:53 the author answered the four notes (spec.md 22:52:22, 730 lines; spec-work.md 22:52:34; traceability.md 22:52:34; plan.md, research.md, tasks.md and `contracts/control-plane.md` 22:53:04). Each answer was read at its site and the battery was repeated.

- Note 1 resolved — FR-CHT-002 (spec-work.md:231-241): applying is "the proposal's Apply operation (`proposal.apply`), not a second confirm of this card, so FR-CHT-004 is unaffected"; the tool card is "the UI surface of the same routed `tool.escalation` decision". CHK026 now holds.
- Note 2 resolved — the six scenarios are cited in the trace: AS-EXIT1-05 under FR-X-002 (traceability.md:20), AS-HYB-02 under FR-EXIT-002 (:38), AS-ID-21 under FR-ID-070 (:79), AS-WRK-06 under FR-WRK-003 (:144), AS-FAC-08 under FR-FAC-032 (:204), AS-PLT-01 under FR-PLT-015 (:334). NFR-P7-04 (spec.md:512) carries NFR-6's auditability half and marks the cache-hit half unchanged by P7; NFR-P7-13 (:521) lists the browsers per system. The trace and NFR cells of CHK034 now hold.
- Note 3 resolved — FR-SH-004 (spec-work.md:194-198) shows the hollow dot beside FR-X-016's neutral chip; the pass-1 notes read "answered by the owner at the spec gate" (this file, :47-50) and "about 730 lines" (:58-59).
- Note 4 taken up by the plan — W2 names the ten lint rules (plan.md:162); research R-25 (research.md:249) fixes the injection rule set as `api/agent-gateway/injection-rules.yaml`, with a test in T071; §Commitments (plan.md:215-233) hands the QA-3…QA-6 additions to the track files through T080. CHK033 now holds.
- Battery on the 22:52 revision: 312 FR, 162 AS, 15 NFR-P7, 10 SC, 7 PR, 27 US, 11 OQ-S — duplicates 0, references to undefined ids 0; trace 312 of 312, no scenario uncited.
- Correction: CHK032 above and CHK004 of pass 2 say 35 permissions. The matrix holds 36 — 34 rows, and the agents row names three (spec-identity.md:221).
- Handed to Parts 2 and 3, because the fix belongs to the plan or to a spec line outside the nine findings: the plan's inventory uses `company.update`, which the matrix lacks, and adds `board.read`, which FR-GW-002 lacks (spec-agents.md:61-70); `projects_changeMemberRole` is not person-only, though FR-ID-034 forbids role changes from an automation context; and FR-CHT-011 (spec-work.md:267-269) classes agent- and Kroker-authored chat text as B, where the constitution lists completions under class A.

## Addendum 2 — the 23:13 revision

The author answered the plan review partly in the spec (spec-work.md, spec-agents.md, spec-identity.md and traceability.md 23:13:37). Read at their sites:

- Resolved in the spec: FR-GW-002 lists `board.read` for all five roles and `board.release` for the three that claim (spec-agents.md:61-75); `company.update` is a matrix row (spec-identity.md:206 — the matrix now holds 37 permissions); FR-CHT-012 is new (spec-work.md:271-277): model-written chat text follows the rule for decision cards — published text, at most 4,000 characters per message, customer content linked through the gateway.
- Battery at 23:13: 313 FR, 162 AS, 15 NFR-P7, 10 SC, 7 PR, 27 US, 11 OQ-S — duplicates 0, references to undefined ids 0; trace 313 of 313, no scenario uncited.
- New at this revision, outside the nine findings and reported in Parts 2–4: FR-CHT-012 places its bound on "the posting path (ingest)" (spec-work.md:276-277), but FR-PLT-003 (spec-platform.md:77-80) lets the ingest interface carry "event hints and the lookups an activity needs", and no requirement says how a Kroker or agent message, or a proposed card, reaches the control store (FR-CHT-001; data-model.md:29-30). One clause in FR-PLT-003 and one ingest operation close it.
- Still open for the spec: the text of a proposal written by the retro pass (spec-decisions.md:117; data-model.md:35) has no rule like FR-CHT-012.

## Metrics

- Checklist items: 13 — hold 13 after the addendum (10 on first reading, 3 on re-check), partial 0, gap 0
- Pass-2 findings: 9 of 9 resolved; notes 3 resolved on re-check, 1 taken up by the plan
- Battery, latest (23:13): 313 FR · 162 AS · 15 NFR-P7 · 10 SC · 7 PR · 27 US · 11 OQ-S — duplicates 0, undefined references 0; matrix 37 permissions
- Trace: 313 of 313 requirements; 251 with a scenario, 62 by a check only; no scenario uncited
- Exit checks of decision.md §19: 32; 3 newly carried, 29 carried in pass 2

VERDICT: pass

---

# Pass 4 — SPEC & PLAN REVIEWER (spec domain, round 2)

**Created**: 2026-11-24 · **Artifact**: [spec.md](../spec.md) + the six domain files, [`traceability.md`](../traceability.md) · **Domain**: spec
**Pass**: 4 · **Depth**: standard · **Audience/timing**: SPEC & PLAN REVIEWER, before the gate-2 freeze
**Request**: review brief `.workspace/tmp/2026-11-24-027-review-round2-brief.md`, part 1 — the delta since pass 3 and the orchestrator's rulings (a)–(c).
**Method note**: `/speckit-checklist`; each item of the brief read at its site; the mechanical battery repeated. Files judged, by modification time: spec.md 22:52:22 (730 lines); spec-work.md, spec-agents.md, spec-identity.md 23:13:37; spec-decisions.md, spec-platform.md, traceability.md 23:25:30; spec-factory.md 22:38:41. `[x]` holds · `[~]` partial · `[ ]` gap.

## Requirement Consistency

- [x] CHK035 — Is each orchestrator ruling written once, and do the other requirements agree with it? [Conflict] — (a) FR-CHT-002 (spec-work.md:231-241): on an unmeasured proposal the card's only confirm is Measure, and Apply is the proposal's own operation, "not a second confirm of this card"; FR-CHT-004 (:246-249), FR-DEC-043 (spec-decisions.md:228-231) and AS-DEC-15 (:124-125) all hold. (b) PR-7 (spec.md:114-124), FR-CLI-001 (spec-work.md:406-410), FR-CLI-003 (:414-420) and the §Reconciled conflicts row (spec.md:593) say the same thing: benchmark start and score are operations authorised and audited as the calling person, and the run they start executes as the Kroker principal. (c) The tool card is the UI surface of the routed `tool.escalation` decision (FR-CHT-002; FR-CHT-003 :242-245; FR-DEC-015 spec-decisions.md:177-180)
- [x] CHK036 — Does every exit clause name its scenario, and does the coverage map point to the trace? [Traceability; FR-EXIT-003 (spec.md:445-451); §Coverage map (:618-626)] — FR-EXIT-003 names AS-PAR-02, AS-PLT-10 and AS-WRK-07 and states that no clause is left to the delivery plan; the map's first subsection sends the FR → AS column to traceability.md
- [x] CHK037 — Does the trace run both ways? [Traceability; traceability.md:9-12] — 314 rows for 314 requirements, each once; every cited scenario exists; no scenario uncited; the file states that a generator checks both directions

## Non-Functional Requirements

- [x] CHK038 — Is model-written text classed, bounded and enforced in every file that touches it? [NFR, Consistency; FR-CHT-011 (spec-work.md:267-270), FR-CHT-012 (:271-277); FR-DEC-045 (spec-decisions.md:235-240); FR-PLT-003 (spec-platform.md:77-85)] — the three agree: class B, published text only, at most 4,000 characters, customer content linked as references, and ingest refusing class-A fields and text over the bound. The trace names the check for each (traceability.md:114, :143, :329). Against constitution II this closes the question the plan review raised: what is stored is text the workflow chose to publish, not a completion

## Requirement Completeness

- [x] CHK039 — Are the two contract decisions the plan review raised now in the spec? [Completeness] — FR-GW-002 lists `board.read` for all five roles and `board.release` for the three that claim (spec-agents.md:61-75); `company.update` is a matrix row (spec-identity.md:206)
- [x] CHK040 — Are the pass-3 notes still resolved? [Consistency] — re-read at the 23:13 and 23:25 revisions: NFR-P7-04 and NFR-P7-13 (spec.md:512, :521), FR-SH-004 (spec-work.md:194-198) and the pass-1 notes (this file, :47-50 and :58-59) are unchanged
- [x] CHK041 — Are the identifiers still unique and defined? [Consistency] — 314 FR, 162 AS, 15 NFR-P7, 10 SC, 7 PR, 27 US, 11 OQ-S; duplicates 0; references to undefined ids 0; 37 permissions in the matrix, and every permission token used in the seven files is among them

## Requirement Clarity

- [~] CHK042 — Is the new text exact where it meets other requirements? [Consistency, Clarity] — three small things. spec.md:622-623 says the trace has "312 rows"; it has 314. FR-X-017 (spec.md:185-189) still says "every people-written text field", while FR-CHT-011 classes chat text as B "whoever wrote it". FR-DEC-045 makes the change "a definition change — configuration, class C — applied through the draft path", and FR-PLT-003 lists what ingest carries, but neither says how a proposal's change reaches the control plane that Apply needs (FR-DEC-043); the plan's inventory row says "by reference" (plan pass 2, CHK024) → Note

## Notes (none blocks)

1. Correct the row count and the FR-X-017 wording.
2. Say where a proposal's change lives between the retro pass and Apply, together with the plan's answer to the same question.

## Metrics

- Checklist items: 8 — hold 7, partial 1, gap 0
- Brief's delta list: 7 of 7 groups verified
- Ids: 314 FR · 162 AS · 15 NFR-P7 · 10 SC · 7 PR · 27 US · 11 OQ-S · 37 permissions — duplicates 0, undefined references 0
- Trace: 314 of 314; 252 with a scenario, 62 by a check only

VERDICT: pass

---

# Bookkeeping — the markers brought current through T037 (28 Nov 2026, 00:14)

By the implementer seat under the orchestrator's ruling received at 23:53 (`.workspace/tmp/p7-t038/ruling-orchestrator-2353.txt`, item 2; ordered again in `ruling-orchestrator-0006.txt`), in one pass over the three checklists. Not a reviewer's pass: no question was re-judged and no row's text changed. Each row in the table was marked open with a finding; a later pass of this file records that finding resolved, and the rows named hold it. Each evidence row was read again at its site on 28 Nov 2026.

| Row | Was | Is | Its finding | Resolved by |
|---|---|---|---|---|
| CHK001 | open | done | pass 2, finding 1 | CHK022 (pass 3); CHK036 (pass 4) |
| CHK002 | open | done | pass 2, finding 2 | CHK023 (pass 3); CHK037 (pass 4) |
| CHK003 | open | done | pass 2, finding 3 | CHK024 (pass 3) |
| CHK006 | open | done | pass 2, finding 5 | CHK027 (pass 3) |
| CHK007 | open | done | pass 2, finding 4 | CHK025 (pass 3); CHK035 (pass 4); the doubt of pass 3's note 1 closed by the addendum of the 22:52 revision |
| CHK008 | open | done | pass 2, finding 1 | CHK022 (pass 3) |
| CHK013 | open | done | pass 2, finding 9 | CHK031 (pass 3) |
| CHK014 | open | done | pass 2, finding 5 | CHK027 (pass 3) |
| CHK015 | open | done | pass 2, finding 5 | CHK027 (pass 3) |

Open after this pass, in this file: none. The partial rows are the reviewer's and are not touched.


---

# Pass 5 — SPEC & PLAN REVIEWER (spec domain, 027-be1-platform)

**Created**: 2026-12-15 · **Artifact**: [spec.md](../spec.md) + the six domain files, [`traceability.md`](../traceability.md), as committed in c3df3752 · **Domain**: spec
**Pass**: 5 · **Depth**: standard · **Audience/timing**: SPEC & PLAN REVIEWER, dispatched on branch `027-be1-platform` with the spec, plan and tasks domains named and no review brief
**Method note**: `/speckit-checklist`; FEATURE_DIR from `.specify/feature.json` (the prerequisite script is PowerShell-only on this host; its resolution replicated). No clarifying questions; no `before_checklist`/`after_checklist` hooks. Constitution v1.1.0 loaded. The battery of passes 2–4 repeated on the committed set; the frozen contract and the two signed change requests read where an item depends on them. `[x]` holds · `[~]` partial · `[ ]` gap.

## Requirement Completeness

- [x] CHK043 — Are the identifiers unique, defined and traced in both directions on the committed set? [Consistency, Traceability; traceability.md:9-14, :366-367] — yes: 314 FR, 162 AS, 15 NFR-P7, 10 SC, 7 PR, 5 US, 11 OQ-S and 37 matrix permissions, the counts of pass 4; no id defined twice; no reference to an undefined FR or AS; every permission-shaped token in the seven files is in the matrix or is plainly not a permission (tool names, `agent.custom`, `safe.directory`, file names). The trace has 314 rows for 314 requirements (252 with a scenario, 62 by a check only); `gen_traceability.py`'s own checks pass and no row differs from its map
- [x] CHK044 — Are pass 4's two notes applied? [Consistency; spec.md:185-190 (FR-X-017), :623-624] — yes: FR-X-017 reads "Every class-B text field, whoever wrote it (…)", and the coverage map counts 314 rows
- [~] CHK045 — Is the replay of a published write specified as an edge case? [Edge Case, Coverage; FR-CHT-004 (spec-work.md:246), FR-CHT-012 (:271), FR-DEC-045 (spec-decisions.md:237), FR-PLT-003 (spec-platform.md:77); spec.md:406-428] — no. A publish is an activity and so runs at least once (constitution IV). FR-CHT-004 holds per card: a replayed card post makes a second confirmable card, and a replayed "Queue work" can start two runs (FR-X-001). Neither FR-PLT-003 nor FR-CHT-004 states what a replay does, the frozen bodies carry no key (`api/ingest/`: no `Idempotency-Key`), and §Edge cases has no entry. The spec is one of the two places plan pass 2 named for the fix → carried to `checklists/plan.md` CHK029

## Requirement Consistency

- [~] CHK046 — Is a name the contract froze still hedged in the spec? [Consistency; spec-decisions.md:30] — one: `triage.hold` is marked _(name proposed)_, while the kind is frozen (`api/control-plane/components/schemas/core/core.yaml:155`, four examples). Pass 2 CHK016 accepted the flag where it stood; since gate 2 it reads as open → Note 1

## Notes (none blocks)

1. Drop _(name proposed)_ from `triage.hold` (CHK046).
2. CHK045 is settled with plan CHK029: a clause in FR-PLT-003 or FR-CHT-004, or a change request that adds the key.

## Metrics

- Checklist items: 4 — hold 2 (CHK043, CHK044), partial 2 (CHK045, CHK046), gap 0
- Battery: 314 FR · 162 AS · 15 NFR-P7 · 10 SC · 7 PR · 5 US · 11 OQ-S · 37 permissions — duplicates 0, undefined references 0; trace 314 of 314, no scenario uncited; placeholders 0
- The spec set was committed in c3df3752 (25 Nov, after pass 4); its id battery equals pass 4's; every file is under the 1000-line ceiling (largest spec.md, 731)

VERDICT: pass
