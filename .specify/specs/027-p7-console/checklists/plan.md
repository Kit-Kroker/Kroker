# Plan Quality Checklist: P7 phase 2 — contracts and toolchain (027-p7-console)

# Pass 1 — SPEC & PLAN REVIEWER (plan domain)

**Created**: 2026-11-24 · **Artifact**: [plan.md](../plan.md) + [research.md](../research.md), [data-model.md](../data-model.md), [quickstart.md](../quickstart.md), [contracts/control-plane.md](../contracts/control-plane.md), [contracts/data-plane-ingest-gateway.md](../contracts/data-plane-ingest-gateway.md) · **Domain**: plan
**Pass**: 1 · **Depth**: standard · **Audience/timing**: SPEC & PLAN REVIEWER, before the phase-2 tasks run
**Request**: review brief `.workspace/tmp/2026-11-24-027-review-plan-brief.md`, part 2.
**Method note**: `/speckit-checklist`. Every file read in full; each row of the Constitution Check compared with `.specify/memory/constitution.md` v1.1.0 and with the tree (scripts, pyproject, `api/`). Files judged, by modification time: plan.md and research.md 22:53:04; contracts/control-plane.md 22:53:04; contracts/data-plane-ingest-gateway.md 22:25:41; data-model.md and quickstart.md 22:26:27. tasks.md was read where a plan claim rests on a task and is judged in part 4. `[x]` holds · `[~]` partial · `[ ]` gap.

## Contract and Toolchain Coverage

- [x] CHK001 — Does the plan cover every contract of p7-delivery §3.2? [Completeness; p7-delivery.md:91-101; plan.md:105-143, 152-171] — nine of nine. Control plane: W5, 15 path files, 141 inventory rows. Data plane with Brain and Lab: W6, 34 rows. Ingest: 9 rows. Agent gateway: W7, 18 tools and `roles.yaml`. Examples: `api/examples/<plane>/<domain>/`, validated by R-05. CLI: the eight commands of FR-CLI-001 are each an inventory row (CR-08). Engine contracts: W3, 7 modules. Data model: DDL, zones and five DB roles (W4). Queue map: `docs/data-model/queues.md` (R-17)
- [x] CHK002 — Does the plan cover every element of the p7-delivery §3.3 toolchain? [Completeness; p7-delivery.md:105-110; plan.md:162; research.md:21-39] — nine of nine: redocly with the ten Kroker rules, `kroker/content-class` among them; codegen for Python and for TypeScript; MSW handlers generated from the examples; oasdiff; emitted-vs-contract; codegen drift; the schemathesis harness; import-linter; the `ee/`-deleted job. Generated code is committed (R-02, R-03)
- [x] CHK003 — Does every contract-review item have an owner and a stated result? [Traceability; plan.md:173-201; contract-review.md:36-62] — CR-01…CR-25, 25 rows, each naming a workstream or file and what lands. 21 of the 25 appear in the CR column of the two inventories; the other four (CR-07, CR-20, CR-23, CR-24) are convention and root-file items
- [~] CHK004 — Does the inventory serve every requirement that needs an operation? [Coverage; contracts/control-plane.md, contracts/data-plane-ingest-gateway.md] — it does for the spot-check: FR-CLI-001, FR-WRK-003…008, FR-DEC-040…044, FR-CON-010…013, FR-ID-033, FR-GW-020, FR-HYB-003/004, and the "publish unmeasured" confirmation (spec-factory.md:156-157). 137 requirement ids are cited and all are defined; no operationId and no method-and-path repeats. Two misses. `projects_changeMemberRole` (control-plane.md:41) carries no person-only mark, and FR-ID-034 (spec-identity.md:195-198) says an automation context MUST NOT change roles. 16 rows name no requirement (CRUD companions such as projects_getProject, agents_getAgentDraft, automations_updateAutomation, board_getTask) → Gap 3

## Constitution Alignment

- [x] CHK005 — Is the Principle I row true? [Constitution I, constitution.md:28-46; plan.md:72] — yes. Contracts precede implementation (R-00); regenerating produces no diff (R-09); a breaking change fails CI against `api-v1.0.0` (R-06); the emitted diff and the schemathesis harness exist and are proven on fixtures before any server does (R-07, R-08); `kroker/permission-required` and `kroker/capability-404` (R-01)
- [x] CHK006 — Is the Principle II row true: no class-A content in the control plane? [Conflict; constitution.md:55-57; concept.md:180-191; plan.md:73, 81-83; data-model.md:29, 35; spec-work.md:227-229, 267-268] — not as written. `chat_message` is class B for every kind (data-model.md:29), and the kinds include Kroker and agent (FR-CHT-001). FR-CHT-011 classes chat text from "a person, an agent or Kroker" as B. The constitution lists "prompts and completions" under class A, which MUST NOT be stored in the control plane. Concept §6.3 makes one exception, for decision cards: "a class-B lead and facts the workflow chose to publish, and link to class-A detail through the gateway". Nothing extends it to chat replies or to the proposal text the retro pass writes (data-model.md:35). The planned test passes because the column is tagged B, so the toolchain cannot see the question → Gap 1
- [x] CHK007 — Is the Principle III row true? [constitution.md:65-82; plan.md:74; research.md:152-157, 184-203; data-model.md:93-112] — yes. Every tool declares the agent zone and the role table is tested (R-13); the DB roles are applied to Postgres and their grants asserted (R-16); `kroker_agent` has no write on `system`; `lab-cases`, `lab-hidden` and the evaluator queues are separated (R-17)
- [~] CHK008 — Is the Principle IV row true and complete? [constitution.md:84-100; plan.md:75; research.md:121-130, 197-203] — true as far as it goes: no workflow changes; `sdlc.contracts` imports nothing from workflows, activities, stages or harness; the hint schema is tested equal to the contract (R-15). Two things the row does not say. R-10 forbids `kroker_api` → `sdlc` but not `sdlc` → `kroker_api`, a boundary this plan creates. From gate 2 to BE-2 nothing checks `pools.py` against `queues.md`, while the constitution names `pools.py` the one authority → Note 1
- [~] CHK009 — Is the Principle V row true? [constitution.md:102-116; plan.md:76; research.md:132-142; tasks.md:44] — mostly. Person-only operations are linted, the audit row carries principal and channel, the oracle covers every operation and role plus agent and anonymous, and `self`, `public` and `dataplane.ingest` are represented (T006). Two gaps. The oracle gains `company.update` (T006), which the matrix of FR-ID-031 does not have (spec-identity.md:184-186, 203-238), and FR-ID-031 says the defaults MUST be that table. Nothing at contract level marks a route as explicitly public, the constitution's condition for skipping authentication; three inventory rows are `public` (control-plane.md:22-25) → Gap 3
- [x] CHK010 — Is the Principle VI row true? [constitution.md:118-129; plan.md:77; research.md:144-150] — yes. The `core-without-ee` job exists from phase 2 and deletes a real directory (`ee/README.md`; `ee/` is absent today); capabilities are an operation; `kroker/capability-404` makes an off capability answer 404
- [~] CHK011 — Is the Principle VII row true and complete? [constitution.md:131-144; plan.md:78, 235-243; tasks.md:14-16] — true: every check has a good and a bad fixture before it guards real files (T011–T029), and the risk table says what the stub proves. It does not speak to the last two bullets: a quality claim cites a measurement, and a performance-sensitive choice is measured before it becomes a default. Phase 2 freezes the eight-queue map as a contract; the row should say that the routing default stays with M3's measurement (decision.md:72) → Note 1
- [x] CHK012 — Is the Principle VIII row complete? [constitution.md:146-157; plan.md:79, 165-167; api/CONVENTIONS.md:102-107; AGENTS.md "Who may change what"] — no. The row covers the file-size ceiling and documents that move with their code. It is silent on "Sandboxed coding harnesses may change only code and tests, never the contracts or specs they are judged against" (constitution.md:153-154), and AGENTS.md is stricter: harnesses "may modify only code and tests". This plan's output is contracts. Its owners are "domain authors" (plan.md:165-167), and CONVENTIONS rules 1–2 describe authors who do not commit and whose work the orchestrator integrates, which is the harness pattern. Nothing says that contract files are written by orchestrator agents in the primary checkout, as W1 already is → Gap 2

## Flagged decisions

- [~] CHK013 — Is R-11, the permission oracle in `api/`, sound? [Assumption, Dependency; research.md:132-142; plan.md:245-250; tasks.md:43-44, 65] — in principle yes: SC-003's generated test needs a frozen, machine-readable matrix at gate 2; CONVENTIONS is amended in the same change (T005); the deviation is recorded under Complexity Tracking. One hole: the checks compare the roles and their order with the spec, not the cells (research.md:136-137). A wrong cell would make SC-003 assert a table the spec never stated, and T006 already adds a permission outside the matrix → Gap 3
- [~] CHK014 — Is R-18, `board.read` for every role, sound? [Conflict, Dependency; research.md:205-209; spec-agents.md:61-70; tasks.md:66, 150] — in substance yes: researcher, builder and reviewer claim tasks and need the list of claimable ones (concept.md §14.2), and coordinator creates tasks; for the auditor the tool is harmless if it returns task headers only. But FR-GW-002 says the table MUST be fixed as v14 §8.5 and lists no `board.read`. The role-table test will assert an exception to the frozen spec (T018, T071), and no task brings FR-GW-002 in line → Gap 3

## Clarity and Consistency

- [x] CHK015 — Are the plan's counts and references exact where they can be checked? [Consistency; plan.md:60-63, 162, 215-233] — 141 control-plane operations ("about 140"), 9 ingest, 18 tools, 56 tables in four schemas ("~50"), 130 activities today ("130+"); every R id the tasks cite exists in research.md; T019 and T043, cited by the spec's trace, exist as tasks; §Commitments carries the checks the spec assigns to QA-3…QA-6
- [~] CHK016 — Does anything the plan states disagree with the files? [Ambiguity; plan.md:6, 60-61, 93, 105-143, 235-243; research.md:168-182; quickstart.md:41] — six small slips and one unheld risk. "35 data-plane" (the inventory has 34); "8 engine-contract modules" (7 modules in 8 files); the tree says "decisions R-00…R-24" (there are 25) and omits `traceability.md` and `api/agent-gateway/injection-rules.yaml`; the header says "OQ-S1…OQ-S13" (the spec rules on 11); R-15 omits `answers.py`, which the inventory and T033 include; the quickstart sends readers to "tasks.md §Gate-2 readiness", which is plan.md:203. The risk table holds the generated DTOs against the 1000-line ceiling but not the two single documents, which R-23 brings into scope → Note 2

## Findings

1. **Class of model-written text in the control store — BLOCKING (CHK006).** Before the DDL and the chat contract are written, record one decision. Either (a) the rule concept §6.3 states for decision cards is extended in writing — a chat reply, an agent's message and a proposal's text are class-B text their author chose to publish, and quoted class-A content is linked through the gateway — with the owner's ruling in concept.md §6.3, in `api/CONVENTIONS.md` and in FR-CHT-011; or (b) the control row keeps a reference and the bodies are stored in the data plane. Then make the Principle II row say which.
2. **Who may write contract files — BLOCKING (CHK012).** One paragraph in plan.md §Workstreams and one in the tasks header: `[CT]` files (`api/**`, `docs/data-model/**`, `src/sdlc/contracts/`) are written by orchestrator agents in the primary checkout; only `[INF]` tasks go to sandboxed harnesses. Align CONVENTIONS rules 1–2 with it. If the owner intends harnesses to write contracts, the clause to amend is the constitution's, outside this plan.
3. **Inventory against the spec — blocking, one round (CHK004, CHK009, CHK013, CHK014).** Mark `projects_changeMemberRole` person-only. Add `company.update` to the matrix of FR-ID-031, or drop the operation. Add `board.read` to FR-GW-002. Add a gate-2 step that shows `api/permissions.yaml` equal to the matrix cell by cell (a one-off script, or a signed row-by-row read). Mark public routes explicitly (`x-kroker-public`) and lint that only they omit `security`. Cite a requirement for the 16 companion rows, or say they are CRUD.
4. **Notes — non-blocking (CHK008, CHK011, CHK016).** Add `sdlc` → `kroker_api` to R-10 and the `pools.py` equality to §Commitments; complete the Principle VII row; correct the six slips; add the two single documents to the risk table.

## Metrics

- Checklist items: 16 — hold 7, partial 7, gap 2
- p7-delivery §3.2: 9 of 9 contracts covered · §3.3: 9 of 9 toolchain elements
- Constitution: 8 principles — rows that hold 3 (I, III, VI), partial 3 (IV, V, VII), gap 2 (II, VIII)
- Inventory: 141 + 34 + 9 operations, 18 tools; 137 requirement ids cited, all defined; 1 permission named that the spec's matrix lacks (`company.update`)
- Contract review: 25 of 25 items owned
- BLOCKING gaps: 3 (1, 2, 3) · non-blocking notes: 1 (4)
- First reading, 22:53 revision. The 23:14 revision is re-verified below.

## Addendum — the 23:14 revision

The author answered the first reading between 23:13 and 23:14 (plan.md 23:14:22; research.md 23:14:46; tasks.md, contracts/control-plane.md and quickstart.md 23:14:40; spec-work.md, spec-agents.md and spec-identity.md 23:13:37). Each answer was read at its site.

- Finding 1, chat — resolved in writing: FR-CHT-012 (spec-work.md:271-277) and the Principle II row (plan.md:73), which records the reading and flags it for the owner at gate 2. Open: the `proposal` row (data-model.md:35) holds text the retro pass writes (spec-decisions.md:117) and has no such rule; concept §6.3 and `api/CONVENTIONS.md` do not yet carry the chat rule either (the gate-2 ruling is the plan's stated place for it) → CHK006 partial.
- Finding 2 — resolved: §Who writes what (plan.md:155-163), the Principle VIII row (:79), the tasks header (tasks.md:21-24) and T005. CHK012 holds.
- Finding 3 — resolved: `projects_changeMemberRole`, `projects_inviteMember` and `projects_removeMember` are person-only (control-plane.md:43-45); `company.update` is a matrix row (spec-identity.md:206); `board.read` and `board.release` are in FR-GW-002 (spec-agents.md:61-75); the oracle is checked cell by cell against the matrix (research.md:141-143; T017); public routes are marked `x-kroker-public` and linted by `kroker/public-explicit` (control-plane.md:9-10; T011, T012); companion rows are declared (control-plane.md:10-11). CHK004, CHK009, CHK013 and CHK014 hold.
- Finding 4 — resolved: both import directions (R-10; T027), the `pools.py` equality (plan.md:246), the Principle VII row (:78), the counts (34 and 7), the eleven OQ-S answers (plan.md:6), the tree with `traceability.md` and `injection-rules.yaml`, the quickstart pointer and the risk row for the single documents (:257). CHK008, CHK011 and CHK016 hold. One line is now self-contradictory: R-11 parses the spec's Markdown table for the cell check and still lists "parse the spec's Markdown table — fragile" as its rejected alternative (research.md:141-148).
- New at this revision — blocking. **No ingest write carries an assistant message or a proposed card.** The ingest inventory holds hints (ids only), heartbeat, audit and six lookups (contracts/data-plane-ingest-gateway.md:60-68); the engine contracts carry ids only (`hints.py`, :107) and `queries.py` returns decisions and swarm state (:106). But `chat_message` and `chat_card` are control-store tables (data-model.md:29-30) with kinds Kroker and agent (FR-CHT-001); FR-CHT-012 bounds a message on "the posting path (ingest)" (spec-work.md:276-277); FR-PLT-003 lets the ingest interface carry "event hints and the lookups an activity needs" (spec-platform.md:77-80); and concept §18.1 shows the card arriving by ingest (concept.md:1223). Without that operation the first exit scenario (AS-EXIT1-01) cannot be built from the frozen set. Fix: one ingest write for a published message or card, with the 4,000-character bound; its engine-contract shape; a clause in FR-PLT-003; and a task.

## Findings at the 23:14 revision

1. **Ingest write for the assistant's output — BLOCKING (addendum).** As above.
2. **Proposal text written by the retro pass — non-blocking, same round (CHK006).** Give it the rule FR-CHT-012 states for chat, or state that people edit a proposal's text before it is stored.
3. **R-11's alternative sentence — non-blocking.** Delete it or move it.

## Metrics at the 23:14 revision

- Checklist items: 16 — hold 14, partial 2 (CHK004 for the missing ingest write, CHK006 for proposals), gap 0
- Findings of the first reading: 3 of 3 blocking resolved, 1 note resolved
- BLOCKING gaps: 1 (1) · non-blocking: 2 (2, 3)

VERDICT: fixes-needed

---

# Pass 2 — SPEC & PLAN REVIEWER (plan domain, round 2 re-check)

**Created**: 2026-11-24 · **Artifact**: [plan.md](../plan.md), [research.md](../research.md), [quickstart.md](../quickstart.md), [contracts/data-plane-ingest-gateway.md](../contracts/data-plane-ingest-gateway.md), [contracts/control-plane.md](../contracts/control-plane.md), [data-model.md](../data-model.md) · **Domain**: plan
**Pass**: 2 · **Depth**: standard · **Audience/timing**: SPEC & PLAN REVIEWER, before the phase-2 tasks run
**Request**: review brief `.workspace/tmp/2026-11-24-027-review-round2-brief.md`, part 2.
**Method note**: `/speckit-checklist`. Files judged, by modification time: plan.md, research.md, quickstart.md and contracts/data-plane-ingest-gateway.md 23:25:55; contracts/control-plane.md 23:14:40; data-model.md 22:26:27; the spec files as in the spec's pass 4. `[x]` holds · `[~]` partial · `[ ]` gap.

## Re-check of the 23:14 findings and notes

- [x] CHK017 — Is there an ingest write for what workflows publish? [Completeness; contracts/data-plane-ingest-gateway.md:53-71; research.md:177-195; plan.md:60-63] — yes: `published_postMessage`, `published_postCard` and `published_postProposal` under a `published` tag (:69-71), their bodies as `published.py` (:114; research.md:187-190), 12 ingest operations and 8 engine-contract modules in the plan's scale (plan.md:60-61). FR-PLT-003 lists them; tasks T036, T038, T052 and T067 write them
- [x] CHK018 — Is proposal text under the same rule as chat text? [NFR; spec-decisions.md:235-240; plan.md:73] — yes: FR-DEC-045, the Principle II row and R-15
- [x] CHK019 — Does R-11 still contradict itself? [Consistency; research.md:135-150] — no; the rejected alternative is now "derive the oracle from the spec's Markdown table at build time" (:148-150)
- [x] CHK020 — Is `board.read`'s output stated? [Clarity; contracts/data-plane-ingest-gateway.md:83] — task id, title, status, criterion ref, claimant and lease expiry, with a claimable flag that only roles which claim get; "never evidence bodies"
- [x] CHK021 — Is a pattern of R-25 defined? [Clarity; research.md:267-282] — a case-insensitive Python regular expression over the version's full text; a rule flags when any of its patterns matches; a version is quarantined when any rule flags
- [x] CHK022 — Does the Principle I row say what it exercises? [Consistency; plan.md:72] — P7 freezes no Enterprise-only operation, so `x-kroker-capability` is exercised by its lint rule's fixtures only
- [x] CHK023 — Are the two test directories told apart? [Consistency; plan.md:40-43, :144; research.md:99-102; quickstart.md:31] — `tests/schemathesis/` everywhere; tasks.md keeps no `tests/contract/`

## New at this revision

- [ ] CHK024 — Does a proposal's change have a carrier? [Gap; contracts/data-plane-ingest-gateway.md:71; control-plane.md:72-73; data-model.md:35; spec-decisions.md:228-240; spec-platform.md:77-85] — no. The ingest row says "definition change by reference". FR-DEC-045 says the change is "a definition change — configuration, class C — applied through the draft path". `decisions_applyProposal` takes no body and MUST create a new version (FR-DEC-043). But the `proposal` row stores now, proposed and why and names a definition — no draft and no change; FR-PLT-003 lists what ingest carries and a class-C change is not in it; and no ingest write creates a draft. The reference has no referent, and Apply has nothing to make a version from → Gap 1
- [~] CHK025 — Are the three `published_*` writes safe to retry? [Edge Case, Completeness; contracts/data-plane-ingest-gateway.md:69-71; research.md:187-190; constitution.md:88; spec-platform.md:214-216; data-model.md:49] — not stated. Ingest is called from an activity, so delivery is at-least-once, and the spec's own edge case has hints queue and arrive later. A hint may repeat; a repeated `published_postMessage` or `published_postCard` makes a second message, or a second confirmable card with the same payload hash, which FR-CHT-004's "confirmable once" does not cover, because it holds per card (spec-work.md:246-249). The control plane already has the means — the `Idempotency-Key` convention and the `idempotency_key` row — but none of the three rows, nor `published.py`, names a key → Gap 2
- [~] CHK026 — Does the plan name the internal tools the spec says it names? [Dependency; spec.md:117-120; spec-work.md:414-420; traceability.md:181] — no. PR-7 and FR-CLI-003 say the tools that reach the engine directly are named in the plan, and the trace verifies FR-CLI-003 by "the plan's named list"; plan.md and research.md contain no such list → Note 1
- [~] CHK027 — Is the wording current? [Consistency; contracts/data-plane-ingest-gateway.md:75-77; research.md:284-288] — the gateway heading still says "`roles.yaml` = FR-GW-002 + `board.read`", though FR-GW-002 now lists both tools; research §Open items still flags R-18 for a check that is done → Note 2

## Findings

1. **A proposal's change has no carrier — blocking for T036, T049 and T067 (CHK024).** Choose one shape and write it in the three places. Either the ingest body carries a structured class-C change — then FR-PLT-003's list, the `proposal` row and `PublishedProposal` carry it; or it references a draft or a version already in the control plane — then say who creates it and when.
2. **Idempotency of the `published_*` writes — blocking for T036 and T067 (CHK025).** Add a deterministic key to each of the three rows and to `published.py` (for example the workflow id with a per-turn counter), refuse a replay with another body, and say so in FR-PLT-003 or FR-CHT-004.
3. **Notes — non-blocking (CHK026, CHK027).** One line in plan.md naming the internal tools with their paths; refresh the two stale sentences.

## Metrics

- Checklist items: 11 — hold 7, partial 3, gap 1
- Findings of the 23:14 addendum: 3 of 3 resolved; the analyze notes B1, B2, C1 and F8: 4 of 4 resolved
- Inventory: 141 + 34 + 12 operations, 18 tools, 8 engine-contract modules
- BLOCKING gaps: 2 (1, 2) · non-blocking notes: 1 (3)

VERDICT: fixes-needed

---

# Bookkeeping — the markers brought current through T037 (28 Nov 2026, 00:14)

By the implementer seat under the orchestrator's ruling received at 23:53 (`.workspace/tmp/p7-t038/ruling-orchestrator-2353.txt`, item 2; ordered again in `ruling-orchestrator-0006.txt`), in one pass over the three checklists. Not a reviewer's pass: no question was re-judged and no row's text changed. Each row in the table was marked open with a finding; a later pass of this file records that finding resolved, and the rows named hold it. Each evidence row was read again at its site on 28 Nov 2026.

| Row | Was | Is | Its finding | Resolved by |
|---|---|---|---|---|
| CHK006 | open | done | pass 1, finding 1 | the addendum of the 23:14 revision (finding 1, chat); CHK018 (pass 2, proposal text) |
| CHK012 | open | done | pass 1, finding 2 | the addendum of the 23:14 revision (finding 2): "CHK012 holds" |

Open after this pass: **CHK024**, as the reviewer left it. Read on 28 Nov 2026: T036's behaviour contract settled the ingest body's SHAPE - `definition_change` is one id by reference (fork F-T36-9, its default; the alternative `{definition_id, draft_id}` set aside because no source names a draft id) - and T036 is committed and accepted; but no source yet says what that id names, who creates it and when, so the reference still has no referent. The plan carries this finding and finding 2 as open until T049 and T067 are written (plan.md:22-27).

The partial row **CHK025** is unchanged. Read on 28 Nov 2026: the three frozen bodies declare no idempotency key (`src/sdlc/contracts/published.py`: message {kind, principal, text, artifact_ids}; card {action, rows, payload_hash}; proposal {now, proposed, why, definition_change}); the three ingest rows are T067's, not yet written. The other partial rows are the reviewer's and are not touched.


---

# Pass 3 — SPEC & PLAN REVIEWER (plan domain, 027-be1-platform)

**Created**: 2026-12-15 · **Artifact**: [plan.md](../plan.md) as committed in c3df3752, re-read against the frozen contract (`api/**`, `src/sdlc/contracts/published.py`), the two signed change requests ([CR-P3-01](../change-requests/CR-P3-01.md), [CR-P3-02](../change-requests/CR-P3-02.md)), [tasks.md](../tasks.md) and [tasks-be.md](../tasks-be.md) · **Domain**: plan
**Pass**: 3 · **Depth**: standard · **Audience/timing**: SPEC & PLAN REVIEWER, dispatched on branch `027-be1-platform` with the spec, plan and tasks domains named and no review brief
**Method note**: `/speckit-checklist` (Pass 3 appended starting at `CHK028`; Passes 1–2 and the bookkeeping preserved verbatim). The prerequisite script is PowerShell-only on this host; FEATURE_DIR was taken from `.specify/feature.json`. No hooks. Constitution v1.1.0 loaded. `[x]` holds · `[~]` partial · `[ ]` gap.

## The two carried findings

- [ ] CHK028 — Is finding 1 settled: does a proposal's change have a carrier? [Gap, Dependency; plan.md:22-27; CR-P3-01.md:265-293 (e); tasks-be.md:696-700 (T710)] — no. CR-P3-01 (e), signed 2026-12-14 and landed by T102 (4c181fff), adds `proposal.definition_change text NOT NULL` and says of it: "the contract has it as one id under the identifier rule and does not say which table it names" (CR-P3-01.md:287-289). The column stores the reference; nothing yet names its referent, so T710 ("apply exists only for a measured proposal and goes through publish") still has no draft to publish. `plan.md:25-26` says both findings "are settled before T036, T049 and T067 are written"; all three are written and ticked (tasks.md:103, :125, :148), and this one is not → Gap 1
- [ ] CHK029 — Is finding 2 settled: are the three ingest `published_*` writes safe to retry? [Edge Case, Completeness; plan.md:24-25; `api/ingest/`; CR-P3-01.md:230-262 (d); tasks-be.md:474-478 (T511)] — no. `api/ingest/` holds no `Idempotency-Key` and no `idempotency_mismatch` (0 hits today); CR-P3-01 (d) gives a ledger to five data-plane writes, none of them a publish; CR-P3-02 adds no key; and T511 states no replay behaviour. T036 froze the bodies without a key on an approved default (F-T36-7; `checklists/tasks.md:135`). What is owed is the decision in the plan: a change request that adds the key (the senders of T214, T503, T511 and T516 then use a deterministic one), or a clause in FR-PLT-003 / FR-CHT-004 and in T511 that states what a replay does → Gap 2

## Constitution Check

- [x] CHK030 — Does the plan's Constitution Check still hold as the record of phase 2? [Constitution; plan.md:85-103] — yes: eight rows, one per principle, "No violations", and the post-design re-check. The object-store ruling of 2026-12-13 (15d753d6) does not touch this plan; it touches the executing track file and the constitution's Architecture Constraints (`constitution.md:166` still names MinIO) → recorded in `checklists/tasks-be.md` CHK041 and in the analysis, not here

## Plan and executing track

- [~] CHK031 — Does the plan hand the track a complete and current set of open items? [Consistency, Dependency; plan.md:22-27, :248-268; spec.md:114-122 (PR-7); traceability.md:183 (FR-CLI-003); tasks-be.md:503 (T517)] — partial. The 13 rows of §Commitments handed to the track task files are all taken by `tasks-be.md` §Commitments map. The open-findings paragraph is not current: it gives a deadline that has passed (CHK028, CHK029), and it says the pass-2 notes (CHK026, CHK027; analyze G3, G6–G9) ride with the two findings. One of those is still owed to this file: PR-7 and the trace of FR-CLI-003 say the internal tools are named in _the plan_, and the list stands in `tasks-be.md:503` (T517), not here. CR-P3-02 §6.2 adds an open owner choice — how the oasdiff gate treats the growth of an open enum — that the plan does not carry → Gap 1 and Gap 2 for the first; Notes 2a and 2b for the others

## Findings

1. **Record how each carried finding was in fact settled, or carry it to a change request — blocking for the plan's record now, and for T511, T516 and T710 (CHK028, CHK029, CHK031).** Rewrite `plan.md:22-27`. Finding 1: say what `definition_change` names (`definition_draft` or `definition_version`) and which task creates it. Finding 2: name the change request that adds `Idempotency-Key` to the three publishes, or state the accepted replay behaviour.
2. **Notes — non-blocking (CHK031).** (a) Carry CR-P3-02 §6.2's choice (the gate learns `x-open-enum`, or a named ignore) into the plan or into a Crew-only task. (b) Add the internal-tool list to plan.md, or point PR-7 and the FR-CLI-003 trace at `tasks-be.md:503`.

## Metrics

- Checklist items: 4 — hold 1 (CHK030), partial 1 (CHK031), gap 2 (CHK028, CHK029)
- Carried findings: 2 (plan pass 2 CHK024, CHK025; analyze G1, G2) — open since 2026-11-24; the deadline the plan set (before T036, T049 and T067 are written) passed with all three accepted
- Change requests signed 2026-12-14: CR-P3-01 (landed by T102), CR-P3-02 (T424 open); neither adds an idempotency key to a publish; CR-P3-01 (e) names the carrier question and leaves the referent open
- Placeholders in plan.md: 0

VERDICT: fixes-needed
