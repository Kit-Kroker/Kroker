# Gate-2 Sign-off

## Whole-set verification run

- **Date:** 2026-12-12 (`10:19:55`–`11:33:46` `+01:00`)
- **Tested commit:** `8cd24c865fbf114db93496c52ca5e57e23e7545d` (`8cd24c865f`, `fix(tests): T078 whole-set fixes` on branch `main`, clean working tree before and after the run). T078's closing commit adds only this file and ticks `.specify/specs/027-p7-console/tasks.md:165`.
- **Node runtime:** `v22.24.0` (`npm 10.9.9`), installed durably on `PATH` from the official Node.js Linux x64 release tarball (`node-v22.24.0-linux-x64.tar.xz`, SHA-256 verified against upstream `SHASUMS256.txt`) at `~/.local/node-v22.24.0` and linked via `~/.local/node` (backing `~/.local/bin/{node,npm,npx}`). This satisfies the `eval` extra's documented `Node >= 22.22` (`^22.22.2 || ^24.15.0 || >=26`) prerequisite for `promptfoo` (`0.127.0`).
- **Pre-run fixes landed in `8cd24c865f`:**
  - `tests/test_bench_ids.py`: scoped `os.environ.get` monkeypatch with `monkeypatch.context()` so pytest/logfire teardown reads (`CI`, `PY_COLORS`) survive.
  - `tests/durability/fixtures/priced_usage_pre_e74.json` and `tests/replay/fixtures/architect_provider_requests_pre_migration.json`: refreshed frozen durability fixtures against current provider usage accounting and additive `pydantic-ai` SDK metadata.
  - `scripts/check_ui.py` and `tests/test_check_ui.py`: skipped `--with-deps` for `playwright install chromium` on non-root Linux outside CI when stdin is non-interactive or Chromium is already cached, with regression tests.

### Command results

All four T078 commands executed sequentially against a clean checkout of `8cd24c865f` with `.venv/bin` first on `PATH` and exited `0`:

| # | Command | Exit | Elapsed | Summary |
|---|---|---:|---:|---|
| 1 | `python scripts/check_contracts.py` | `0` | `82.5s` | `check contracts ok: 11 of 11 steps` (`install`, `lint` [0 errors, 21 warnings], `bundle`, `examples`, `scenarios`, `permissions`, `roles`, `engine`, `parity`, `codegen` [54 Python / 5 TS / 2 MSW, 0 drift], `oasdiff` [report mode, 0 breaking changes]) |
| 2 | `python scripts/verify.py` | `0` | `3398.3s` | `all gates pass` (11/11 gates; see breakdown below) |
| 3 | `pytest -m docker tests/data_model -q` | `0` | `37.4s` | `25 passed`, `0 failed` |
| 4 | `pytest -m contract tests/schemathesis -q` | `0` | `912.4s` | `22 passed`, `192 subtests passed`, `2 skipped` (live-only without `KROKER_CONTRACT_BASE_URL`), `0 failed` |

### `python scripts/verify.py` gate breakdown (11/11 pass)

| Gate | Outcome |
|---|---|
| `ruff` | `All checks passed!` |
| `ruff-format` | `2429 files already formatted` |
| `file-size` | `scripts/check_file_size.py --full` exited `0` |
| `mypy` | `Success: no issues found in 529 source files` |
| `imports` | `Contracts: 3 kept, 0 broken.` |
| `pytest` | `10849 passed`, `17 skipped`, `0 failed` (includes `tests/test_bench_ids.py` and `tests/test_promptfoo_contract.py` on Node `v22.24.0` / `promptfoo 0.127.0`) |
| `pytest-temporal` | `265 passed`, `22 skipped`, `1 xfail`, `0 failed` (includes all 3 `tests/durability/` parity tests) |
| `ui` | All 11 sub-steps passed (`vitest-dashboard` 54 files / `1513 passed`, `playwright-browser` ok, `vitest-ui` 35 files / `187 passed`, `playwright` `143 passed`) |
| `contracts` | `check contracts ok: 11 of 11 steps` (0 codegen drift, 0 breaking changes) |
| `mcp` | All 5 sub-steps passed (`cargo-fmt`, `cargo-clippy`, `cargo-test` `30 passed`, `cargo-build-release`, `parity` `23 passed`) |
| `core-without-ee` | `10848 passed`, `18 skipped`, `0 failed` (`pytest exited with status 0` without `ee/`) |

## Gate-2 readiness

All six items of `.specify/specs/027-p7-console/plan.md` §Gate-2 readiness, audited against `97603f645d` (T078 closing commit) and its recorded all-green whole-set verification run on `8cd24c865f`:

1. [x] `python scripts/check_contracts.py` green; `python scripts/verify.py` green including the new gates.
   - Verified in the T078 whole-set run on `8cd24c865f` (recorded above): `python scripts/check_contracts.py` exited `0` (`82.5s`, `11/11` steps, `0` codegen drift, `0` breaking changes) and `python scripts/verify.py` exited `0` (`3398.3s`, `11/11` gates: `all gates pass`).
   - Freeze-review reverse parity check (`scripts/verify.py` vs `.github/workflows/ci.yml`): all `11/11` default-tier gates have a matching CI line (`test`: 7 gates, `ui`: 1, `contracts`: 1, `mcp`: 1, `core-without-ee`: 1).
2. [x] Every inventory row exists as an operation or tool; every CR row above is closed; every old route mapped once (parity check).
   - Inventory vs live contracts (`97603f645d`): exact 1-to-1 match across all `187/187` operations (`141` control-plane + `34` data-plane + `12` ingest; `0` missing, `0` extra) and all `18/18` agent-gateway tools (`0` missing, `0` extra), alongside the `8` engine-contract modules inventoried in `data-plane-ingest-gateway.md`.
   - Contract review (`.specify/specs/027-p7-console/contract-review.md`): `25/25` rows (`CR-01`–`CR-25`) carry a non-empty `Outcome` (closed in T075).
   - Route parity (`python -m scripts.contracts.parity`): exited `0` — `parity ok: 32 of today's routes, each carried exactly once`.
3. [x] Codegen produces both sides with no diff; MSW coverage test green.
   - `src/kroker_api/` (`54` generated Python DTO modules) and `interfaces/dashboard/frontend/src/api/generated/` (`7` generated TypeScript & MSW files, including `msw/handlers.ts` and `msw/coverage.test.ts`) produce `0` diff under `check_contracts.py` (`codegen` step).
   - `vitest-dashboard` inside `verify.py` (`ui` gate) passed `54` test files / `1513` tests including `src/api/generated/msw/coverage.test.ts`.
4. [x] DDL grant test green on Postgres; queue map covers every activity.
   - `pytest -m docker tests/data_model -q` exited `0` (`37.4s`, `25 passed`, `0 failed`) against PostgreSQL, verifying `control.sql`, `data.sql`, and `roles.sql` grants.
   - `docs/data-model/queues.md` maps all `100` registered `@activity.defn` names across `8` queue classes (plus `1` planned P7 activity row); all `46` queue-map contract tests (`tests/contracts/test_queue_map.py`: `17`, `tests/contracts/test_queue_map_chaos.py`: `29`) pass inside `pytest`.
5. [x] `api/CHANGELOG.md` 1.0.0; every document at 1.0.0.
   - `api/CHANGELOG.md` (`76` lines) carries the `1.0.0` Gate-2 Freeze entry.
   - All three OpenAPI documents (`api/control-plane/openapi.yaml`, `api/data-plane/openapi.yaml`, `api/ingest/openapi.yaml`) declare `info.version: 1.0.0`.
   - `api/agent-gateway/injection-rules.yaml` declares `version: 1.0.0`.
   - *Factual note (frozen as-is in T076):* `api/agent-gateway/roles.yaml` carries schema integer `version: 1`, and the `18` tool YAML files under `api/agent-gateway/tools/*.yaml` carry no `version` field.
6. [x] Each track owner (BE, FE, QA) signs `gate2-signoff.md`: the set is enough to build their track alone.
   - All four signatures recorded 2026-12-13 (owner approved all tracks — see sign-off lines below).

## Track-owner and owner sign-off

Each signer records whether the frozen contract set is sufficient to build their track independently before Gate 2 closes:

- **BE track owner** — enough to build my track alone: **yes** | Signature / Date: `Maxim (owner approval, all tracks)` / 2026-12-13 | Gaps: `none`
- **FE track owner** — enough to build my track alone: **yes** | Signature / Date: `Maxim (owner approval, all tracks)` / 2026-12-13 | Gaps: `none`
- **QA track owner** — enough to build my track alone: **yes** | Signature / Date: `Maxim (owner approval, all tracks)` / 2026-12-13 | Gaps: `none`
- **Owner** *(Gate-2 freeze / `api-v1.0.0` tag approval)* — enough to build my track alone: **yes** | Signature / Date: `Maxim` / 2026-12-13 | Gaps: `none`

## Freeze-review carries, deviations, and task-text amendments

Record-only summary of all Phase 3–8 carries addressed to T079 (audited at `97603f645d`; zero code, CI, or schema changes made in T079 so the all-green `8cd24c865f` whole-set record above remains intact).

### PRE-PUSH DISPOSITION ITEMS (RESOLVED AT T080 IN PRE-PUSH CI-FIX COMMIT `a6a02dc488`)

1. **`F-T31-1` (CI `test` job lacks Node / `npm ci`) — RESOLVED IN `a6a02dc488`:** `.github/workflows/ci.yml` (`test` job) now runs `actions/setup-node@v7` (reading `interfaces/dashboard/frontend/.nvmrc`) and `npm ci` before `ruff`/`pytest` so `tests/contracts/*` in the default pytest tier have `node_modules/` on CI; all existing steps and sibling jobs are unchanged. *Caveat:* CI itself runs on GitHub's runners post-push — the owner observes the first run.
2. **`F-T31-6` (`.nvmrc` pinned to Node `20` vs Node `22` / `>=22.22.2`) — RESOLVED IN `a6a02dc488`:** `interfaces/dashboard/frontend/.nvmrc` updated `20` -> `22` (consumed by `ui`, `contracts`, and `test` CI jobs), eliminating Node 20's Redocly deprecation banner (`tests/contracts/test_parity.py`, `F-T77-4`) and matching the `eval` extra's `promptfoo 0.127.0` requirement (`Node >= 22.22.2`, verified locally on `v22.24.0`). *Caveat:* CI itself runs on GitHub's runners post-push — the owner observes the first run.

### Open owner / orchestrator carries (non-blocking for Gate-2 sign-off)

- **`T033` + `F-T67-b` (`Principal` schema alignment & drift-test candidate):** `src/sdlc/contracts/principals.py` notes a JSON-Schema drift test against `api/control-plane/components/schemas/core/core.yaml#/Principal` as a T079 candidate; T067 measured `0` dangling references and `8` structural/JSON-Schema differences (`#`, `$.additionalProperties`, `$.properties.agent_session`, `$.properties.display_name.pattern`, `$.properties.id.pattern`, `$.properties.kind.enum`, `$.properties.kind.pattern`, `$.properties.kind.x-open-enum`). Recorded for owner disposition (splitting `tests/contracts/test_signals.py` [893 lines] was explicitly dropped from T079 at T033 close-out).
- **`F-T43-15` (`docs/data-model/README.md` hardcoded test-count wording):** `docs/data-model/README.md:58-76` states literal expected pass/deselected counts (`40 passed`, `34 passed`, `25 passed, 74 deselected`) in three prose sentences; accurate at `97603f645d`, recorded as a non-blocking wording carry for the owner.
- **Phase 3 Ruling 6 (`npm audit` — not a gate):** `14` pre-Phase-2 lockfile audit findings remain an owner triage item (not a CI gate).
- **`T077` (`F-T77-4` — `tests/contracts/test_parity.py` Node-20 line-count sensitivity):** Passes cleanly on Node `v22.24.0` (`58/58` tests green); linked to `F-T31-6` above.

### Closed / verified Phase 3–8 carries, task-text amendments, and recorded deviations

- **Phase 3 Ruling 1 (`F7` & `F-T31-2` — task-text amendment):** `.github/workflows/ci.yml` (`core-without-ee` job) installs with a bare `npm ci` at repository root across all workspaces; both guards (`tests/test_verify.py`, `tests/test_check_ui.py`) exempt exactly `npm ci`.
- **Phase 3 Ruling 2 (`F-T31-3` — `contracts` CI job colour):** Was red from T031 until `scenarios`, `permissions`, and `codegen` landed behind `scripts/check_contracts.py`; measured **GREEN** at `97603f645d` (`11/11` steps, `rc=0`, `82.5s`, `0` drift, `0` breaking changes).
- **Phase 3 Ruling 3 (`F-T31-4` — CI run lines):** Both CI run lines invoke `uv run --no-sync python` where the task text wrote `python`.
- **Phase 3 Ruling 4 (`F-T31-5` — `PYTEST_ADDOPTS`):** `scripts/verify.py` sets no `PYTEST_ADDOPTS`; the caller controls it.
- **Phase 3 Ruling 5 (reverse parity check):** Verified once at freeze review — all `11/11` gates in `scripts/verify.py` (`ruff`, `ruff-format`, `file-size`, `mypy`, `imports`, `pytest`, `pytest-temporal`, `ui`, `contracts`, `mcp`, `core-without-ee`) have a matching CI line in `.github/workflows/ci.yml` (`pytest-temporal` runs with `continue-on-error: true`); the automated parity test stays one-directional.
- **Phase 3 Ruling 7 (wrapper test file ceiling watch):** `tests/contracts/test_check_contracts.py` is `976 / 1000` lines at `97603f645d` (sibling `tests/contracts/test_check_contracts_ascii.py` is `104` lines); split by concern before crossing `980` lines if edited further. `python scripts/check_file_size.py --full` exits `0`.
- **Phase 3 Ruling 8 (ASCII help text):** Resolved without a task tick in `7f25bccc5fbc4b2e17ebfc578ce1cc3cea95fa04` (`7f25bccc5f`, 2026-11-27, `fix(contracts): make the wrapper's help text ASCII (rulings 7 and 8)`).
- **`T032` (`F-T32-1` — `.importlinter` scope):** Live `sdlc-contracts-does-not-import-engine-runtime` omits `sdlc.activities` because that module does not yet exist in the tree (import-linter refuses any contract naming a missing sub-module; `tests/contracts/test_import_boundaries.py::test_h17` pins adding it when `sdlc.activities` is created).
- **`T040` (`T040-COMMITTED-PROOF-OPEN` — process deviation on record):** Commit `f977fdc3f8c1f7eb148a4880eb3c36f4e733656f` (`f977fdc3f8`, 2026-11-28) was committed before its passing proof ran; the operative gap was closed by `proof-2` (`17/17` checks passing at `f977fdc3f8`), and the process deviation remains recorded here.
- **`T044` & `B-1` (channel observation — `qa-happy` self-start):** On 2026-11-28 (~19:55), the `qa-happy` seat briefly entered `working` state without an implementer prompt (and recurred once in `B-1`); verified zero file or tree modifications before and after; ruled a channel fact requiring no corrective action.
- **`T067` (record-run timeout lesson):** An executor-imposed 40-minute shell timeout terminated `gates-1` with `SIGTERM` (exit `143`) mid-run; closed cleanly on `gates-3` (`89/89` checks) and established the standing operational rule that full verification record runs are exempt from the 40-minute clock bound.

## Post-sign-off handoff note

### 1. Tagging `api-v1.0.0` and post-freeze change control

- **Sign-off before tag:** Track owners (BE, FE, QA) and the owner sign `gate2-signoff.md` above (closing Gate-2 readiness item 6). The `api-v1.0.0` git tag is **not** created before the owner signs (only `v0.0.1` exists at T080 close-out).
- **Orchestrator tag action:** After the owner signs, the orchestrator creates and pushes the `api-v1.0.0` tag on the signed freeze commit.
- **`oasdiff` switches to `breaking` mode:** Once `refs/tags/api-v1.0.0` exists, `scripts/contracts/oasdiff.py` (`mode()`) automatically switches from `report` mode to `breaking` mode and fails (`exit 1`) on any breaking OpenAPI change against `api-v1.0.0` across `control-plane`, `data-plane`, and `ingest`. CI's `contracts` job already checks out with `fetch-depth: 0` (`.github/workflows/ci.yml:129-131`) so the tag reaches CI runners.
- **Change control after Gate 2:** Any post-freeze contract change requires a written change request per `docs/roadmap/p7-delivery.md` (reason, diff, sign-off from all three track owners, version bump, and `api/CHANGELOG.md` entry).
- **Pre-push CI-fix record (`a6a02dc488`) & caveat:** Commit `a6a02dc488` (`fix(ci): add Node 22 and npm ci to test job and bump .nvmrc to 22 (F-T31-1, F-T31-6)`) resolved both open CI blockers before push (verified locally: YAML parse, `pytest tests/test_verify.py tests/test_check_ui.py` `30` passed, `python scripts/check_file_size.py --full` exited `0`). **Caveat:** CI itself runs on GitHub's runners post-push — the owner observes the first run.

### 2. Phase-2 follow-ups recorded for BE-4 (and BE-2)

The four server/engine enforcement follow-ups recorded in Phase 2 (`tasks.md:167`) to wire once the Phase-3 runtime packages exist:

1. **Uncomment the control-plane import-linter contract (`BE-4`, `FR-PLT-005`):** In `.importlinter:58-69`, uncomment `[importlinter:contract:control-plane-does-not-import-content-modules]` (`kroker_server` forbidden from importing `sdlc.artifacts`, `sdlc.memory`, `sdlc.board`, `sdlc.harness`) and add `kroker_server` to `root_packages` when `kroker_server` exists. Also add `sdlc.activities` to `[importlinter:contract:sdlc-contracts-does-not-import-engine-runtime]` the day that package exists (pinned by `tests/contracts/test_import_boundaries.py::test_h17`, `F-T32-1`).
2. **Test `ROLE_PERMISSIONS` = `api/permissions.yaml` (`BE-4`, `FR-ID-031`, `FR-PLT-005`, `R-11`):** Assert equality between the server's runtime `ROLE_PERMISSIONS` mapping and the frozen oracle `api/permissions.yaml` (`37` permissions, `3` pseudo-permissions, `7` roles).
3. **Test `pools.py` = `docs/data-model/queues.md` (`BE-2` in `plan.md` §Commitments; grouped with the Phase-2 follow-ups in `tasks.md:167`; `FR-PLT-030`, constitution IV):** Assert equality between `pools.py` and the frozen queue map `docs/data-model/queues.md` (`100` registered `@activity.defn` names across `8` queue classes, plus `1` planned P7 activity row).
4. **Wire `scripts/contracts/diff_emitted.py` to the server's emitted document (`BE-4`, `R-07`):** Run `python scripts/contracts/diff_emitted.py <emitted> <plane>` (`control-plane`, `data-plane`, `ingest`) against each server's emitted OpenAPI document in tests/CI. Carry two Phase-2 T024/T025 notes into BE-4: (a) the emitted document is compared as given against the bundled contract (bundle-form sensitivity); (b) private-CA environment variables are ignored where `trust_env = False` applies (open point E).

### 3. Commitments handed to the track task files (`plan.md` §Commitments)

Every row of `.specify/specs/027-p7-console/plan.md` §Commitments (`13` rows, verbatim) handed to the Phase-3 track task files:

| Track | Commitment | Spec source |
|---|---|---|
| QA-3 | axe accessibility scan per screen (WCAG 2.2 AA, keyboard, focus) | NFR-P7-12 |
| QA-3 | browser matrix (Chrome, Edge, Firefox on Windows and Linux; + Safari on macOS) | NFR-P7-13 |
| QA-3 | steer one agent and the whole swarm | FR-SWM-018 |
| QA-4 | secret canary through prompts, history, memory, Brain, logs | NFR-P7-05, FR-GW-005, FR-BRN-021 |
| QA-4 | evaluator sandbox has no network | FR-LAB-005, FR-PLT-024 |
| QA-5 | 7-day wait on a decision with a time-skipped engine | NFR-P7-01 |
| QA-5 | timing run for list/detail p95 and start acknowledgement | NFR-P7-15 |
| QA-5 | upgrade with a failed migration; old-queue drain; split-plane RLS and mTLS; long swarm | NFR-P7-10, FR-PLT-031, FR-HYB-002/006, FR-SWM-019 |
| QA-6 | reconstruction of every artifact, decision, retry and cost item | NFR-P7-04 |
| BE | CLI benchmark start audited with the person, run executed as the Kroker principal | FR-CLI-001/003 (spec-review ruling b) |
| BE-2 | `pools.py` tested equal to `docs/data-model/queues.md` (until then the map is checked against `@activity.defn` names only) | FR-PLT-030, constitution IV |
| BE-4 | `ROLE_PERMISSIONS` tested equal to `api/permissions.yaml`; control-plane import-linter contract enabled | FR-ID-031, FR-PLT-005 |
| BE / FE | every `Test(BE)` and `Component(FE)` row of `traceability.md` | traceability.md |

*(Reference count at freeze: `.specify/specs/027-p7-console/traceability.md` holds `26` `Test(BE)` rows and `32` `Component(FE)` rows.)*
