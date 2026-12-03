---

description: "Phase-2 tasks for 027-p7-console: toolchain, then the full contract set, then the freeze"
---

# Tasks: P7 phase 2 — contracts and toolchain

**Input**: [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/](contracts/), [spec.md](spec.md) and its domain files, [contract-review.md](contract-review.md)

**Scope**: the phase-2 deliverable only (research R-00). The three track
files (`tasks-be.md`, `tasks-fe.md`, `tasks-qa.md`) are written after gate 2.

**Tests**: required. Every check is tested on a good and a bad fixture
**before** it is built (constitution VII); every contract file is verified
by the checks that already exist when it is written.

**Ordering rule**: the toolchain (Phase 3) precedes every contract file it
checks (Phases 4–8). Within a phase, `[P]` tasks touch different files.

**Who executes**: every task here — `[CT]` and `[INF]` — is done by crew
agents (the orchestrator and the herdr seats it assigns) in the primary
checkout, never by Kroker's sandboxed coding harnesses (constitution VIII,
plan.md §Who writes what). Authors do not commit; the orchestrator does.

## Format: `[ID] [P?] [Track] [Story] Description`

- **[Track]**: `[INF]` toolchain and CI, `[CT]` contract.
- **[Story]**: the spec's exit stories — `[US1]` daily loop (exit part 1),
  `[US2]` factory and Lab (exit part 2), `[US3]` automations and reach (exit
  part 3), `[US4]` gateway and swarm (exit part 4), `[US5]` hybrid. Setup,
  foundation, toolchain and freeze tasks carry no story.
- **Verify** gives the command that must pass when the task is done.
  `cc` = `python scripts/check_contracts.py`; `cc --only <steps>` runs
  named steps (built in T030).

---

## Phase 1: Setup

- [x] T001 [INF] Pin Python tools: add `datamodel-code-generator`, `schemathesis`, `import-linter` (exact versions) to the `dev` extra in `pyproject.toml`; `uv lock`; register pytest marker `contract` in `[tool.pytest.ini_options]` and add its row to the marker table in `AGENTS.md` ("Test" section) and exclude it from `addopts` like `docker`. Verify: `uv sync --frozen --extra dev && pytest -q --co tests | tail -1`.
- [x] T002 [INF] Create the npm workspace `api/package.json` (`kroker-contracts`, private) with exact pins of `@redocly/cli` and `openapi-typescript`; add `"api"` to root `package.json` workspaces; add `openapi-fetch` (dependency) and `msw` (dev) to `interfaces/dashboard/frontend/package.json`; `npm install` to update `package-lock.json`. Verify: `npm ci && npx -w api redocly --version`.
- [x] T003 [P] [INF] Create `ee/README.md`: what `ee/` is (source-available Enterprise directory, v14 §16.1), the rule "core never imports `ee/`", and that `scripts/check_core_without_ee.py` deletes it in CI. Verify: `python scripts/check_file_size.py --full`.
- [x] T004 [P] [INF] File-size scope (R-23): in `scripts/check_file_size.py` add `"api/"` to `IN_SCOPE_PREFIXES` (and add `api/` to the covered-directories sentence of `AGENTS.md` "File size") and exempt `src/kroker_api/*` and `interfaces/dashboard/frontend/src/api/generated/*`; extend `tests/test_check_file_size.py` (or create it) with one case per new prefix and pattern. Verify: `pytest tests/test_check_file_size.py -q && python scripts/check_file_size.py --full`.

## Phase 2: Foundation — conventions and shared parts (orchestrator-owned files)

- [x] T005 [CT] Amend `api/CONVENTIONS.md`: prefixes add `dec_` (encoding = stable workflow id + pending key, CR-02), `mbr_`, `inv_`, `prp_`, `exp_` (replacing generic `lab_` for experiments) (CR-22); `x-kroker-scenario` values are spec `AS-…` ids (CR-07); CSRF header on every unsafe method under the cookie scheme (CR-20); fixed layout renames `gateway` → `agent-access` (CR-23); the permission oracle `api/permissions.yaml` (R-11) replaces "roles → permission sets live in code" with "…in code, tested equal to the oracle"; markers `x-kroker-principal: person`, `x-kroker-starts-work`, `x-kroker-editable`, `x-kroker-parity`; Lab reads are data-plane (CR-04); marker `x-kroker-public`; rules 1–2 restated per plan.md §Who writes what (crew agents in the primary checkout); data-plane and ingest roots may split path items and schemas into `paths/<tag>.yaml` and `components/schemas/<tag>/` (R-23). Verify: `python scripts/check_file_size.py --full`.
- [x] T006 [CT] Write `api/permissions.yaml` from spec-identity.md §Permission matrix: the seven roles in order, every permission with its allowed roles and named limits (`own`, `not_owner`, `unprotected`, `company_owner`), plus `self`, `public`, `company.update` (Owner, company-wide) and `dataplane.ingest` (data-plane principal only). Verify: `python -c "import yaml;yaml.safe_load(open('api/permissions.yaml'))"` (structure check comes with T017).
- [x] T007 [CT] Extend `api/control-plane/components/schemas/core/core.yaml`: `DecisionRef` (`dec_` id + `version`), `DecisionKind` (open enum, the 15 catalogue kinds of spec-decisions.md, CR-25), `Channel` (open), `ContentClass`, `RunMode`, `Money`, `Period`, `EventHint` (union per contracts/data-plane-ingest-gateway.md §Engine contracts); add the 403/409 variants the domains need (`not_a_person`, `automation_context`, `decision_stale`, `card_already_confirmed`) to `api/control-plane/components/responses.yaml`; register problem codes `not_a_person`, `automation_context`, `not_in_mapped_role`, `decision_stale`, `card_already_confirmed`, `capability_off`, `stale_if_match`, `idempotency_mismatch`, `roster_family_uncovered`, `scope_missing`, `quota_wait`. Verify: `npx -w api redocly lint api/control-plane/openapi.yaml` (unresolved-refs only at this point).
- [x] T008 [CT] Rewrite the root `api/control-plane/openapi.yaml` from contracts/control-plane.md: one `$ref` per path of every inventory row; remove `/work-items*` (CR-01); remove `/lab/case-sets`, `/lab/experiments`, `/lab/experiments/{experiment_id}`, `/lab/finalists` and add `/lab/rules/draft`, `/lab/rules/publish`, `/lab/experiments/{experiment_id}/draft` (CR-04); add `/graphs/*`, `/compare`, `/interfaces`, `/benchmarks*` (CR-08, CR-10), `/proposals*` (CR-11), `/gateway-tokens` (CR-05), `/me/preferences` (CR-15), `/license`, `/health/planes` (CR-17), `/builder/sessions*` (CR-18), `/people`, `/automation-templates`, `/budgets`, metrics paths (CR-13); split `/automations/{id}/state` into `enabled` and `go-live`; rename tag and path file `gateway` → `agent-access` (CR-23); document the CSRF header on `sessionCookie` (CR-20). Create each referenced `paths/<domain>.yaml` as an empty mapping so refs resolve. Verify: `npx -w api redocly lint api/control-plane/openapi.yaml --skip-rule operation-4xx-response` reports only empty-path warnings.
- [x] T009 [P] [CT] Rewrite the roots `api/data-plane/openapi.yaml` (add tags `lab`, `quotas`, `secrets`, `swarm`; describe the gateway-token claims per research R-19; Brain and Lab in the description, CR-04/CR-06) and `api/ingest/openapi.yaml` (tags `hints`, `lookups`; `dataplane.ingest` permission). Verify: `npx -w api redocly lint api/data-plane/openapi.yaml api/ingest/openapi.yaml` (empty paths allowed).
- [x] T010 [P] [CT] Edit `docs/roadmap/p7-delivery.md` §3.2 data-plane row: "artifacts, memory, board, sessions, Brain (documents, versions, revert, quarantine, recall), Lab reads, quota usage, secrets (write), codec" (CR-06); and in §4.3 add to the QA rows the commitments of plan.md §Commitments (QA-3 axe scan and browser matrix; QA-5 7-day wait and timing run) (analyze E4). Verify: `python scripts/check_file_size.py --full`.

**Checkpoint**: roots, conventions, oracle and core schemas fixed; domain files exist empty.

## Phase 3: Toolchain (before any contract content)

### Lint rules (R-01)

- [x] T011 [INF] Write failing fixture tests `api/redocly/tests/rules.test.mjs` (`node --test`) with one good and one bad mini-document per rule under `api/redocly/tests/fixtures/<rule>/{good,bad}.yaml`: `permission-required`, `operation-id-shape`, `content-class`, `example-per-response`, `open-enum`, `capability-404`, `starts-work-idempotency`, `editable-if-match`, `person-only`, `mode-union`, `public-explicit`. Add `"test": "node --test redocly/tests"` to `api/package.json`. Verify: `npm -w api test` fails (plugin missing).
- [x] T012 [INF] Implement `api/redocly/plugins/kroker.js` with the eleven rules (research R-01; class A allowed only in the data-plane document; `content-class` exempts strings with `format`, `enum` or `pattern`). Verify: `npm -w api test` green.
- [x] T013 [INF] Harden `api/redocly.yaml`: load the plugin; per-document `apis:` entries for control-plane, data-plane, ingest; all `kroker/*` rules `error`. Verify: `npx -w api redocly lint` passes on the empty-path roots from Phase 2.

### Python checks (R-05, R-09, R-11, R-13, R-21)

- [x] T014 [P] [INF] Test first: `tests/contracts/test_bundle.py` (fixture multi-file document → one bundled document; unresolved ref → error). Then `scripts/contracts/bundle.py` (runs `redocly bundle` into `build/contracts/<plane>.yaml`). Verify: `pytest tests/contracts/test_bundle.py -q`.
- [x] T015 [P] [INF] Test first: `tests/contracts/test_validate_examples.py` with fixtures under `tests/contracts/fixtures/examples/` — valid example passes; wrong type fails; response class with no example fails; example file naming no operation fails. Then `scripts/contracts/validate_examples.py` (R-05, `jsonschema` 2020-12). Verify: `pytest tests/contracts/test_validate_examples.py -q`.
- [x] T016 [P] [INF] Test first: `tests/contracts/test_scenarios.py` — an unknown `AS-…` id fails; an API-facing spec id with neither example nor exemption fails; exemption without reason fails. Then `scripts/contracts/scenarios.py` (reads `AS-<area>-<nn>` ids from `.specify/specs/027-p7-console/spec*.md`; API-facing areas, listed positively: EXIT1–4, ID, DEC, SH, HOME, CHT, WRK, RUN, RD, RT, CLI, PAR, FAC, AUT, CON, GW, BRN, SWM, LAB, HYB; non-API: PLT) and `api/examples/scenario-exemptions.yaml` (initially `AS-PLT-*`, `AS-HYB-05/06`, `AS-PAR-02` (a CI scenario) with reasons) (CR-07). Verify: `pytest tests/contracts/test_scenarios.py -q`.
- [x] T017 [P] [INF] Test first: `tests/contracts/test_permissions.py` — an operation whose `x-kroker-permission` is not in the oracle fails; an unused oracle permission fails; role list or order differing from the spec fails; one cell differing from the matrix table in `spec-identity.md` fails (the check parses that table; `self`, `public`, `dataplane.ingest` are pseudo-permissions). Then `scripts/contracts/permissions.py` (reads the bundled documents, agent-gateway tools and `api/permissions.yaml`, R-11). Verify: `pytest tests/contracts/test_permissions.py -q`.
- [x] T018 [P] [INF] Test first: `tests/contracts/test_agent_roles.py` (R-13) over fixture role tables — a tool with `x-kroker-zone: system` fails; a denylisted name fails; a sixth role fails; a role whose tools differ from FR-GW-002 (which now lists `board.read` and `board.release`) fails. The same test then runs on the real `api/agent-gateway/` (skipped while `roles.yaml` is absent, failing once it exists and is wrong). Verify: `pytest tests/contracts/test_agent_roles.py -q`.
- [x] T019 [P] [INF] Test first: `tests/contracts/test_parity.py` — the list of today's routes (17 dashboard routes in `src/sdlc/dashboard/api.py` and `read_routes.py`, 12 board routes in `src/sdlc/board/api.py`, the operator `/chat`) is extracted by AST; each must appear exactly once as an `x-kroker-parity` value across the bundled documents (R-21, CR-10). Then `scripts/contracts/parity.py`. Verify: `pytest tests/contracts/test_parity.py -q` (fails until Phases 5 and 6 land; marked `xfail(strict=True)` until T077 removes the mark).

### Codegen and drift (R-02, R-03, R-04)

- [x] T020 [INF] Test first: `tests/contracts/test_codegen.py` — generating from a fixture document produces a pydantic v2 module that imports and validates an example; a second run produces identical bytes. Exclude `src/kroker_api/` from ruff (`extend-exclude` in `[tool.ruff]` of `pyproject.toml`); keep it under `mypy src` (generated pydantic must type-check). Then `scripts/contracts/codegen.py python` (datamodel-code-generator → `src/kroker_api/<plane>/<domain>.py`, plus `src/kroker_api/__init__.py` with a "generated — do not edit" header; agent-gateway tools from JSON Schema input). Verify: `pytest tests/contracts/test_codegen.py -q`.
- [x] T021 [INF] `scripts/contracts/codegen.py ts`: `openapi-typescript` → `interfaces/dashboard/frontend/src/api/generated/{control-plane,data-plane}/schema.d.ts` and an `openapi-fetch` client factory `client.ts` per plane. Add a vitest `src/api/generated/client.test.ts` that type-checks a call. Verify: `npm -w interfaces/dashboard/frontend run typecheck`.
- [x] T022 [INF] Test first: `tests/contracts/test_gen_msw.py` — for a fixture document + examples, the generator emits one handler per operation, `ok` by default, `x-kroker-example` selects a case, an unknown case answers 501 with the case list. Exclude `interfaces/dashboard/frontend/src/api/generated/` from `scripts/check_raw_colours.py` (with a case in its test). Then `scripts/contracts/gen_msw.py` → `interfaces/dashboard/frontend/src/api/generated/msw/handlers.ts` and the vitest `coverage.test.ts` (every operation through the generated client against MSW returns 2xx from its example) (R-04). Verify: `pytest tests/contracts/test_gen_msw.py -q && npm -w interfaces/dashboard/frontend test -- src/api/generated`.
- [x] T023 [INF] Drift step in `scripts/contracts/codegen.py check`: regenerate Python, TypeScript and MSW, then `git diff --exit-code` on the generated paths. Test first: a deliberately edited generated file in a temp copy must fail the step. Verify: `pytest tests/contracts/test_codegen.py -q -k drift`.

### Diff, harness, boundaries, Enterprise job (R-06, R-07, R-08, R-10, R-12)

- [x] T024 [P] [INF] `scripts/contracts/oasdiff.py`: download `oasdiff` by pinned version + SHA-256 into `.cache/oasdiff/`; `report` mode before the `api-v1.0.0` tag exists, `breaking` (fail) after; test first, `tests/contracts/test_oasdiff.py`, on a fixture pair with one breaking change (checksum mismatch → error, never skip). Verify: `pytest tests/contracts/test_oasdiff.py -q`.
- [x] T025 [INF] (after T024: it runs the binary T024 pins) Test first: `tests/contracts/test_diff_emitted.py` — identical fixture pair passes, one-field drift fails, under `tests/contracts/fixtures/emitted/`. Then `scripts/contracts/diff_emitted.py <emitted> <plane>` (R-07). Verify: `pytest tests/contracts/test_diff_emitted.py -q`.
- [x] T026 [P] [INF] `tests/schemathesis/stub_server.py` (stdlib HTTP server serving the bundled examples per operation and case) and `tests/schemathesis/test_schemathesis.py` (marker `contract`; base URL from `KROKER_CONTRACT_BASE_URL`, default = the stub started by a fixture; checks `response_schema_conformance`, `status_code_conformance`; stateful links on). Verify: `pytest -m contract tests/schemathesis -q` on a fixture document.
- [x] T027 [P] [INF] Test first: `tests/contracts/test_import_boundaries.py` runs `lint-imports` against a temp copy with one violating import per contract and expects failure. Then `.importlinter` (R-10): contracts `kroker_api` must not import `sdlc`; `sdlc` must not import `kroker_api`; `sdlc.contracts` must not import `sdlc.workflows`, `sdlc.activities`, `sdlc.stages`, `sdlc.harness`; the control-plane → content-modules contract written out commented with "enabled in BE-4 when kroker_server exists". Verify: `lint-imports`.
- [x] T028 [P] [INF] Test first: `tests/test_check_core_without_ee.py` — on a temp repo, a core module importing `ee` makes the check fail. Then `scripts/check_core_without_ee.py` (copy `git ls-files` to a temp dir, delete `ee/`, run `python -m pytest -q`) (R-12). Verify: `pytest tests/test_check_core_without_ee.py -q && python scripts/check_core_without_ee.py`.

### One entry point, CI (R-09, R-24)

- [x] T029 [INF] Test first: `tests/contracts/test_check_contracts.py` — the wrapper runs the steps in the R-09 order, stops at the first failure with the step's name, and `--only a,b` runs just those. Verify: `pytest tests/contracts/test_check_contracts.py -q` fails (wrapper missing) — it passes with T030.
- [x] T030 [INF] `scripts/check_contracts.py`: `npm ci -w api` → lint → bundle → examples → scenarios → permissions → agent roles → engine-contract drift (T038) → parity → codegen check → oasdiff; `--only` flag. Verify: `pytest tests/contracts/test_check_contracts.py -q && python scripts/check_contracts.py --only lint,bundle,examples,scenarios,permissions,roles,codegen,oasdiff` (the `engine` step joins with T038 and `parity` with T077; the full run is T078).
- [x] T031 [INF] CI and verify (R-24): in `.github/workflows/ci.yml` add job `contracts` (setup Python 3.13 + Node from `.nvmrc`, `uv sync --frozen --extra dev`, one `run: python scripts/check_contracts.py`), job `core-without-ee` (`run: python scripts/check_core_without_ee.py`), and a `run: uv run --no-sync lint-imports` step in `test`; in `scripts/verify.py` add gates `imports` (after `mypy`), `contracts` (after `ui`), `core-without-ee` (last). Verify: `pytest tests/test_verify.py -q && python scripts/verify.py`.

**Checkpoint**: every check exists, is tested on fixtures, and passes on the (still empty) contract set. Contract content may start.

## Phase 4: Engine contracts, data model, queue map

- [x] T032 [P] [CT] [US1] Test first: `tests/contracts/test_ids.py` — `dec_` encode/decode round trip for stable workflow ids and pending keys; a pending key with the separator is refused; a forged id decodes to a well-formed but unauthorised address (no secret). Then `src/sdlc/contracts/__init__.py`, `src/sdlc/contracts/ids.py` (CR-02). Verify: `pytest tests/contracts/test_ids.py -q && lint-imports`.
- [x] T033 [P] [CT] [US1] `src/sdlc/contracts/answers.py` (`AnswerResult`: `won | late`, winner principal) and `signals.py` (`Decide` with decision version and channel, `Steer`, `Cancel`, `PullTask`, `PushTask`, `ReleaseTask`, `Claim`, `Release`, `Evidence` with commit and fencing value, `Revoke`, `BrainVersionReverted`) with `tests/contracts/test_signals.py` written first (round trip, required fields, fencing value monotonic type) (CR-03, CR-21). Verify: `pytest tests/contracts/test_signals.py -q`.
- [x] T034 [P] [CT] [US1] `src/sdlc/contracts/starts.py` per contracts/data-plane-ingest-gateway.md §Engine contracts (`GraphStart` … `AutomationStart`; graph and agent config **by value with sha**; `rerun_of`) with `tests/contracts/test_starts.py` written first (a start without `project_id` is invalid, FR-ID-016; a swarm start without criteria is invalid, FR-SWM-001) and `tests/contracts/test_starts_chaos.py` for the refusals (task-text amendment of T034 itself, 2026-11-27: the refusals split into the directory's `_chaos.py` file because one honest file would pass 800 lines). Verify: `pytest tests/contracts/test_starts.py tests/contracts/test_starts_chaos.py -q`.
- [x] T035 [P] [CT] [US4] `src/sdlc/contracts/queries.py` (`PendingDecisions`, `SwarmState`) with `tests/contracts/test_queries.py` and `tests/contracts/test_queries_chaos.py` (test first). Verify: `pytest tests/contracts/test_queries.py tests/contracts/test_queries_chaos.py -q && lint-imports`.
- [x] T036 [P] [CT] [US1] `src/sdlc/contracts/hints.py` (`EventHint` union, ids only — a field holding free text is a test failure) with `tests/contracts/test_hints.py` and `tests/contracts/test_hints_chaos.py`, and `src/sdlc/contracts/published.py` (`PublishedMessage`, `ProposedCard`, `PublishedProposal`: text ≤ 4,000 characters, references instead of content; FR-CHT-012, FR-DEC-045) with `tests/contracts/test_published.py` and `tests/contracts/test_published_chaos.py` (a 4,001-character text and a raw diff field are invalid) — tests first. Verify: `pytest tests/contracts/test_hints.py tests/contracts/test_hints_chaos.py tests/contracts/test_published.py tests/contracts/test_published_chaos.py -q && lint-imports`.
- [x] T037 [P] [CT] [US5] `src/sdlc/contracts/search_attributes.py` (concept §13.1 names, types, set-when; `KrokerTitle` flagged self-hosted only, FR-HYB-004) with `tests/contracts/test_search_attributes.py` and `tests/contracts/test_search_attributes_chaos.py` (test first). Verify: `pytest tests/contracts/test_search_attributes.py tests/contracts/test_search_attributes_chaos.py -q`.
- [x] T038 [CT] [US1] Drift test `tests/contracts/test_hint_drift.py`: the JSON Schema of `sdlc.contracts.hints.EventHint` equals `core.yaml#/EventHint` (and the ingest hints body), and each `sdlc.contracts.published` model equals its ingest `published_*` request body; wire into `check_contracts.py` step "engine-contract drift". Verify: `cc --only engine`.
- [x] T039 [P] [CT] [US5] `docs/data-model/control.sql` per data-model.md §Control store; every column line ends `-- class:<B|C|D>`; `company_id` on every table. Test first, `tests/data_model/test_annotations.py` (fast): every column tagged, no class A, every table has `company_id`. Verify: `pytest tests/data_model/test_annotations.py -q`.
- [x] T040 [P] [CT] [US4] `docs/data-model/data.sql` (schemas `agent`, `system`, `secrets`, data-model.md) and `docs/data-model/roles.sql` (five DB roles and grants); test first in its own file `tests/data_model/test_annotations_data.py` (every column tagged; system and secrets tables written by no agent role in `roles.sql`). Verify: `pytest tests/data_model/test_annotations_data.py -q`.
- [x] T041 [CT] [US4] `tests/data_model/test_ddl.py` (marker `docker`, pinned Postgres image): apply `roles.sql`, `control.sql`, `data.sql`; assert `kroker_agent` INSERT/UPDATE on `system.*` and `secrets.*` is denied, `kroker_gateway` can write only `agent.brain_*`, `audit_entry` has no UPDATE/DELETE grant (AS-PLT-08, FR-ID-070). Verify: `pytest -m docker tests/data_model -q`.
- [x] T042 [P] [CT] [US4] `docs/data-model/zones.md` (zone map: table / bucket / queue → zone, writers, enforced by) and `docs/data-model/README.md` (what is frozen here and how each file is checked). Verify: `python scripts/check_file_size.py --full`.
- [x] T043 [CT] [US4] `docs/data-model/queues.md`: every `@activity.defn` in `src/` → one of the eight classes (ADR-9 amendment), plus P7's planned activities marked `planned`; test first, `tests/contracts/test_queue_map.py` (AST walk; each activity exactly once; evaluator classes hold Lab activities only; R-17) and `tests/contracts/test_queue_map_chaos.py` for the refusals (task-text amendment of T043 itself, 2026-11-28: the refusals split into the directory's `_chaos.py` file because one honest file would pass 900 lines). Verify: `pytest tests/contracts/test_queue_map.py tests/contracts/test_queue_map_chaos.py -q`.
- [x] T044 [CT] [US5] Cross-check test `tests/contracts/test_class_b_columns.py`: every `class:B` column in `control.sql` corresponds to a field marked `x-kroker-content-class: B` in the bundled control-plane contract (runs once Phase 5 lands; `xfail(strict=True)` until T077). Verify: `pytest tests/contracts/test_class_b_columns.py -q` (reports xfail until T077).

## Phase 5: Control-plane domains (`api/control-plane/paths/*.yaml`, schemas, examples)

Each task writes the path file, its schemas under
`api/control-plane/components/schemas/<domain>/`, and examples under
`api/examples/control-plane/<domain>/` (one per response class and per
`x-kroker-scenario` the inventory row names). Verify for each:
`cc --only lint,bundle,examples,scenarios,permissions`.

- [x] T045 [P] [CT] [US1] `identity.yaml`: the 10 rows of contracts/control-plane.md §identity; PAT schema with project scope, expiry, opt-in decision scope (CR-19); `identity_mintGatewayToken` with the R-19 claims (CR-05); preferences (CR-15). Examples for AS-ID-01, 03, 04, 05, 12, 13, 14. Verify: `cc --only lint,bundle,examples,scenarios,permissions`; `pytest tests/contracts/test_identity.py tests/contracts/test_identity_documents.py tests/contracts/test_identity_chaos.py -q` (task-text amendment of T045 itself, 2026-11-29: the tests are three files - `tests/contracts/test_identity.py`, `tests/contracts/test_identity_documents.py` (the split the ruling of 2332 ordered) and `tests/contracts/test_identity_chaos.py` (the refusals)).
- [x] T046 [P] [CT] [US1] `projects.yaml`: 13 rows; `Member`, `Invite` (`mbr_`, `inv_`, CR-22), `Deciders` with `DecisionKind` (CR-25) and 422 for Viewer or a role lacking the answer permission (FR-ID-022). Examples for AS-ID-02, 07, 08, 09, 10, 11. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [x] T047 [P] [CT] [US1] `capabilities.yaml` + `audit.yaml`: capabilities, licence upload, plane health (CR-17); `AuditEntry` with principal, channel, policy diff (CR-19), no write operation. Examples for AS-ID-15, 16, 17, 18, 20, 21. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [x] T048 [CT] [US1] `decisions.yaml` (decisions): list (tabs), get, answer — `x-kroker-principal: person`, request names `decision_version`, 200 `AnswerResult`, 409 `decision_stale`, 403 codes `not_a_person` / `automation_context` / `not_in_mapped_role`; `x-kroker-parity` for `/inbox`, `/runs/{run_id}/answer`, `/runs/{run_id}/decide` (CR-02, CR-03, CR-25). Examples for AS-EXIT1-03, 04, 07, AS-DEC-01…12 (each kind's card at least once). Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [x] T049 [CT] [US1] `decisions.yaml` (proposals): list, get, measure, apply, dismiss; `prp_` (CR-11). Examples for AS-DEC-13, 14, 15. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [x] T050 [CT] [US1] `work.yaml` (runs): list (filters, `x-kroker-parity` `/runs`, `/fleet/summary`), counters, start (chain | swarm discriminated, `rerun_of`, `x-kroker-starts-work`), get (mode union, swarm fields FR-SWM-037), graph (+ parity `graph`, `graph_state`), run decisions (CR-01, CR-10). Examples for AS-EXIT1-02, 06, AS-WRK-01…07 (07: project + source + mode filter, M4 exit), AS-EXIT4-01, AS-SWM-01 (422 `roster_family_uncovered`). Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [x] T051 [CT] [US1] `work.yaml` (actions): steer (whole run or one swarm agent), cancel (CR-08); pull, push, release with lock expiry (CR-09). Examples for AS-RUN-02, 03, 05, 06, 07, AS-CLI-01. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [x] T052 [P] [CT] [US1] `chat.yaml`: 10 rows; card confirm 409 `card_already_confirmed`, card cancel, participants, visibility (CR-16); message text `maxLength: 4000` with `x-kroker-content-class: B` (FR-CHT-012); paths as in the skeleton (CR-24); `chat_postMessage` parity `/chat` (CR-10). Examples for AS-EXIT1-01, 02, AS-CHT-01…05, AS-HOME-01. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [ ] T053 [P] [CT] [US1] `events.yaml`: SSE stream, `Last-Event-ID`, `x-kroker-events: EventHint`, parity `/events`. Examples for AS-RT-01, 02. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [ ] T054 [CT] [US2] `factory.yaml` (pipelines): list, create, get (simple-view mapping), draft get/patch/delete (`If-Match`), measure (measurement = benchmark run id, CR-12), get measurement, publish (`measurement_id` or `unmeasured`), versions, set live. Examples for AS-EXIT2-01…04, AS-FAC-01…04. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [ ] T055 [CT] [US2] `factory.yaml` (parity and benchmarks): `/graphs/catalog`, `/graphs/shipped`, parse, serialize, validate, save, get by sha, `/compare`, `/interfaces` (each `x-kroker-parity`, CR-10); `/benchmarks` start and score, authorised as the caller, run executed as the Kroker principal (CR-08; spec-review ruling b). Examples for AS-FAC-05, AS-CLI-01 (benchmark). Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [ ] T056 [CT] [US2] `agents.yaml` (definitions): list, create, get, effective config with source per field, draft by scope, measure, versions, set live, publish, dry-run (CR-12). Examples for AS-FAC-09…12, 16. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [ ] T057 [CT] [US2] `agents.yaml` (harnesses and builder): harness list and install; builder sessions start, post message, get (CR-18). Examples for AS-FAC-06, 13, 14, 15. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [ ] T058 [P] [CT] [US2] `lab.yaml` (writes only, R-20): rules draft get/patch, publish; experiment → draft (CR-04). Examples for AS-EXIT2-06, AS-BRN-05. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [ ] T059 [P] [CT] [US3] `automations.yaml`: 10 rows; `enabled` and `go-live` split; go-live refuses without a bound connection (422) (FR-AUT-007). Examples for AS-EXIT3-01…03, AS-AUT-01…04. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [ ] T060 [P] [CT] [US3] `connections.yaml`: 15 rows; connection review payload (scopes, egress host); model providers carry a secret reference only (FR-CON-011). Examples for AS-CON-01…04, AS-FAC-10. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [ ] T061 [P] [CT] [US4] `agent-access.yaml` (renamed, CR-23): agent connections (create returns the command and the role's tools), revoke, quota settings (usage is data plane, CR-14), Brain space settings. Examples for AS-GW-01, 04, AS-EXIT4-02, AS-SH-04. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [ ] T062 [P] [CT] [US1] `metrics.yaml`: KPIs, closed runs, run time, by source, chain vs swarm, decision waits (CR-13). Examples for AS-RD-02, 03. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.

## Phase 6: Data plane and ingest

Verify for each: `cc --only lint,bundle,examples,scenarios,permissions`.

- [ ] T063 [CT] [US1] `api/data-plane/openapi.yaml` artifacts, memory/recall, board (parity: 12 board routes incl. the two person writes, CR-10, CR-21), sessions SSE, swarm activity, with schemas in `api/data-plane/components/schemas/<tag>/` (and path items in `api/data-plane/paths/<tag>.yaml` if the root would pass 1000 lines, R-23) and examples under `api/examples/data-plane/{artifacts,memory,board,sessions,swarm}/`. Examples for AS-RD-01, AS-RUN-02, AS-SWM-02, 07. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [ ] T064 [CT] [US4] Data-plane Brain: 10 operations (CR-06), version author principal, revert idempotent on target version, quarantine decisions; examples for AS-BRN-01…07, AS-SWM-04. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [ ] T065 [CT] [US2] Data-plane Lab reads (CR-04): experiments, experiment, islands, case sets (hidden: counts and refresh date only), rules, health (CR-13), finalists; the `hidden` sentinel for agent principals; examples for AS-LAB-01…06, AS-EXIT2-05. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [ ] T066 [CT] [US4] Data-plane quotas usage (CR-14), secrets write (write-only value), codec decode/encode (FR-HYB-003/004); examples for AS-GW-05, AS-CON-04, AS-HYB-04. Verify: `cc --only lint,bundle,examples,scenarios,permissions`.
- [ ] T067 [CT] [US5] `api/ingest/openapi.yaml`: hints (body = `EventHint` batch), heartbeat (CR-17), audit, the three `published_*` writes — messages, proposed cards, proposals (text ≤ 4,000, refusing class-A fields; FR-CHT-012, FR-DEC-045, FR-PLT-003; analyze E5) — and the six lookups incl. `lookups_getAgentSession` (per-call revocation and current rights, FR-GW-006, CR-21); examples under `api/examples/ingest/`. Verify additionally: `cc --only engine`.

## Phase 7: Agent gateway

- [ ] T068 [P] [CT] [US4] `api/agent-gateway/tools/` board tools: `board.read`, `board.claim` (returns fencing value and lease expiry), `board.release`, `board.evidence` (fencing value + commit), `board.create_task` (CR-21); every tool documents `wait`, `role_locked`, `session_revoked`, `stale_fence`. Verify: `pytest tests/contracts/test_agent_roles.py -q` (tools part).
- [ ] T069 [P] [CT] [US4] In `api/agent-gateway/tools/`, tools `brain.read` (read logged), `brain.write` (space-scoped; may return `quarantined`), `repo.write` (own branch), `tests.run`, `sandbox.run`, `review.comment`, `metrics.read`, `activity.read`, `archive.read`. `board.read` output per contracts/data-plane-ingest-gateway.md (no evidence bodies). Verify: `pytest tests/contracts/test_agent_roles.py -q && cc --only permissions`.
- [ ] T070 [P] [CT] [US2] In `api/agent-gateway/tools/`, tools `lab.propose`, `lab.submit` (gate refusal costs no quota), `lab.compare` (`self_review` refusal, PR-6, FR-GW-012), `lab.flag` (proposal only). Verify: `pytest tests/contracts/test_agent_roles.py -q && cc --only permissions`.
- [ ] T071 [CT] [US4] `api/agent-gateway/roles.yaml`: five roles per FR-GW-002 (incl. `board.read`, `board.release`; R-18), with Brain-space write scopes; `api/agent-gateway/injection-rules.yaml` (R-25: named rules with patterns, one flagging and one passing example each) with `tests/contracts/test_injection_rules.py` (reference matcher over every example); a test `tests/contracts/test_agent_access_examples.py` that the tools listed in `agentAccess_createConnection` examples equal `roles.yaml` for that role (F6); update `api/agent-gateway/README.md` (fencing, `wait`, declared model family, injection rules). Verify: `pytest tests/contracts/test_agent_roles.py tests/contracts/test_injection_rules.py -q && cc --only permissions`.

## Phase 8: Freeze

- [ ] T072 [CT] Fill every remaining response-class and scenario gap reported by `cc --only examples,scenarios`; every exemption in `api/examples/scenario-exemptions.yaml` has a reason. Verify: `cc --only examples,scenarios`.
- [ ] T073 [CT] Declare OpenAPI `links` for the stateful chains (projects → members; runs start → get → steer/cancel; chat thread → message → card confirm; pipeline draft → measure → publish; automation create → go-live; connection create → bindings) and run the schemathesis self-test on the real set. Verify: `pytest -m contract tests/schemathesis -q`.
- [ ] T074 [INF] Generate (the orchestrator commits): `python scripts/contracts/codegen.py python ts msw`; `src/kroker_api/` and `interfaces/dashboard/frontend/src/api/generated/` ready for the orchestrator to commit. Verify: `cc --only codegen && npm -w interfaces/dashboard/frontend test -- src/api/generated && mypy src`.
- [ ] T075 [CT] Contract-review closure: in `contract-review.md` add an "Outcome" column naming the task and file that closed each CR-01…CR-25. Verify: `python -c "import re,sys;t=open('.specify/specs/027-p7-console/contract-review.md').read();rows=re.findall(r'^\| CR-\d\d .*$',t,re.M);sys.exit(0 if len(rows)==25 and all(r.rstrip().split('|')[-2].strip() for r in rows) else 1)"`.
- [ ] T076 [CT] Versions: every document `info.version: 1.0.0`; `api/CHANGELOG.md` with the 1.0.0 entry (documents, operation counts, tools, engine-contract modules, data-model files). Verify: `cc`.
- [ ] T077 [CT] Remove the `xfail` marks of T019 and T044; both tests green. Verify: `pytest tests/contracts -q`.
- [ ] T078 [INF] Whole set: `python scripts/check_contracts.py && python scripts/verify.py && pytest -m docker tests/data_model -q && pytest -m contract tests/schemathesis -q` all green; record the run (date, commit) in `gate2-signoff.md`. Verify: the four commands exit 0.
- [ ] T079 [INF] Write `.specify/specs/027-p7-console/gate2-signoff.md`: the gate-2 readiness list (plan §Gate-2 readiness), one sign-off line per track owner (BE, FE, QA) and the owner, each "enough to build my track alone: yes / no, with gaps". Verify: `python scripts/check_file_size.py --full` and the file lists every item of plan.md §Gate-2 readiness.
- [ ] T080 [INF] Handoff note in `gate2-signoff.md`: after the owner signs, the orchestrator tags `api-v1.0.0` (oasdiff switches to `breaking`), and the BE-4 follow-ups recorded in this phase (uncomment the control-plane import-linter contract; test `ROLE_PERMISSIONS` = `api/permissions.yaml`; test `pools.py` = `docs/data-model/queues.md`; wire `diff_emitted.py` to the server's emitted document), plus every row of plan.md §Commitments handed to the track task files. Verify: every row of plan.md §Commitments appears in `gate2-signoff.md` (orchestrator reads before signing).

---

## Dependencies and parallelism

- Phase 1 → Phase 2 → Phase 3 → (Phases 4, 5, 6, 7 in parallel) → Phase 8.
- In Phase 3: T011 → T012 → T013; T014…T019 in parallel; T020 → T021 → T022 → T023; T024…T028 in parallel; T029 → T030 → T031 last.
- Phase 4 needs T030 for `cc --only engine`; T038 needs T036 and T007; T041 needs T039, T040; T044 needs Phase 5.
- Phase 5: T048 → T049 (same file), T050 → T051 (same file), T054 → T055, T056 → T057; all other Phase-5 tasks parallel. T050 needs T034 (start shapes), T053 needs T036.
- Phase 6: T063…T066 share one file — sequential; T067 parallel to them, needs T036.
- Phase 7: T068 → T071; T069, T070 parallel.

## CR → task map

| CR | Tasks | CR | Tasks | CR | Tasks |
|---|---|---|---|---|---|
| CR-01 | T008, T050 | CR-10 | T008, T019, T048, T050, T052, T055, T063 | CR-19 | T045, T047 |
| CR-02 | T005, T007, T032, T048 | CR-11 | T008, T049, T067 | CR-20 | T005, T008 |
| CR-03 | T033, T048 | CR-12 | T054, T056 | CR-21 | T033, T063, T067, T068 |
| CR-04 | T005, T008, T009, T058, T065 | CR-13 | T008, T062, T065 | CR-22 | T005, T046 |
| CR-05 | T008, T045 | CR-14 | T061, T066, T067 | CR-23 | T005, T008, T061 |
| CR-06 | T009, T010, T064 | CR-15 | T008, T045 | CR-24 | T052 |
| CR-07 | T005, T016 | CR-16 | T052 | CR-25 | T007, T046, T048 |
| CR-08 | T008, T051, T055 | CR-17 | T008, T047, T067 | | |
| CR-09 | T051 | CR-18 | T008, T057 | | |

## Story view (independent test criteria and parallel examples)

Phases are cut by **workstream**, not by story, because the orchestrator's
ordering rule puts the whole toolchain before any contract file; story
labels on contract tasks give the story view. A story's contract slice is
done when its tasks are checked and its verify line passes.

| Story | Tasks | Independent test of the contract slice |
|---|---|---|
| US1 daily loop (exit part 1, P1) | T032–T034, T036, T045–T053, T062, T063 | `cc --only lint,bundle,examples,scenarios,permissions` green and every AS-EXIT1-*, AS-ID-*, AS-DEC-*, AS-WRK-*, AS-CHT-*, AS-RT-*, AS-RD-* id has an example |
| US2 factory and Lab (exit part 2, P2) | T054–T058, T065, T070 | same command; every AS-EXIT2-*, AS-FAC-*, AS-LAB-* id has an example; `pytest tests/contracts/test_agent_roles.py -q` |
| US3 automations and reach (exit part 3, P2) | T059, T060 | same command; every AS-EXIT3-*, AS-AUT-*, AS-CON-* id has an example |
| US4 gateway and swarm (exit part 4, P1) | T035, T040, T041, T061, T064, T066, T068, T069, T071 | same command plus `pytest -m docker tests/data_model -q`; every AS-EXIT4-*, AS-GW-*, AS-BRN-*, AS-SWM-* id has an example or exemption |
| US5 hybrid (P3) | T037, T039, T044, T067 | `cc --only engine` and `pytest tests/data_model/test_annotations.py tests/contracts/test_class_b_columns.py -q` |

Parallel examples once Phase 3 is green:

- One author per control-plane file: T045, T046, T047, T052, T053, T058,
  T059, T060, T061, T062 together; T048→T049, T050→T051, T054→T055,
  T056→T057 as four sequential pairs beside them.
- Engine contracts T032–T037 together; data model T039, T040, T042, T043
  together.
- Agent-gateway tools T069, T070 together, then T071.

## Implementation strategy

1. **Toolchain first (Phases 1–3).** Nothing of the contract set is written
   until every check exists, is tested on fixtures and is wired into CI.
2. **Exit-path slices next.** US1 and US4 (exit parts 1 and 4, both P1)
   before US2, US3, US5, when authors are scarce; with several authors all
   run in parallel, since contract files do not depend on each other beyond
   the listed pairs.
3. **Freeze together (Phase 8).** No slice freezes alone: gate 2 freezes
   the whole set at 1.0.0 (constitution, Programme delivery).
