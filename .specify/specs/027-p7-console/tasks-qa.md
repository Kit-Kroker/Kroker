---

description: "Phase-3 QA track tasks for 027-p7-console: stages QA-1 to QA-6 and the track gate"
---

# Tasks: P7 phase 3 — QA track (QA)

**Input**: [spec.md](spec.md) and its domain files ([spec-identity.md](spec-identity.md), [spec-work.md](spec-work.md),
[spec-decisions.md](spec-decisions.md), [spec-factory.md](spec-factory.md), [spec-agents.md](spec-agents.md),
[spec-platform.md](spec-platform.md)), [traceability.md](traceability.md), [gate2-signoff.md](gate2-signoff.md) §3,
the frozen contracts at `api-v1.0.0` (`api/**`, `docs/data-model/**`, `src/sdlc/contracts/**`), the stage content of
`docs/roadmap/p7-delivery.md` §4.3 and the exit of §7, and the exit checks of
`.specify/assessments/production-console/decision.md` §19. The phase-2 record stays in [tasks.md](tasks.md); the
backend track is [tasks-be.md](tasks-be.md), cited here only for the task ids that unblock a QA run.

**Scope**: the QA track only. It writes tests; it builds no product code. FE-1 to FE-7 are done on branch
`027-fe1-foundation` (1016 tests green), so the SPA on MSW that QA-3 runs against exists. The brief for this file said there is no
FE track file; `tasks-fe.md` appeared, untracked, while it was written, and QA-3 stays staged on the FE-1 merge (ruling 7,
approved 2026-12-16). QA's tree is `tests/qa_track/`: `tests/qa/` is
the engine's QA-stage tests (BE's T304 writes there).

**Contracts are read-only.** A contract defect is a change request with three sign-offs (`docs/roadmap/p7-delivery.md` §6),
never a workaround. None is known today: the Slack answer needs no route (T507: it arrives over Slack's outbound socket).

## Format: `[ID] [P?] [Track] [Story] Description`

- **ID**: stable. The first digit is the stage (Q1xx = QA-1 … Q6xx = QA-6, Q9xx = track gate). A dropped task's ID is not reused.
- **[P]**: can run beside the other open tasks of its stage: its files are disjoint from theirs and its `After` tasks are done.
- **[Story]**: the stories of [tasks-be.md](tasks-be.md): `[US1]` daily loop, `[US2]` factory and Lab, `[US3]` automations and
  reach, `[US4]` gateway and swarm, `[US5]` hybrid. A shared harness task carries the first story that needs it.
- **After**: QA tasks that must be integrated first, beyond the stage order.
- **Unblocked by**: the BE task whose landing on `main` lets the task *run*. Tasks without this line run now.
- **Verify**: the command that must pass, run from the repository root with the project's `.venv` active. Every task also
  keeps `ruff check .`, `ruff format --check .` and `python scripts/check_file_size.py --full` green; they are not repeated per task.
- **Covers**: the acceptance scenarios (`AS-…`) whose test the task owns. Each scenario is owned by exactly one task
  (§Scenario map). A test is named after its scenario id, so `pytest -k AS-PLT-07` or `--grep AS-ID-03` finds it.

## What the QA track may read

The QA track reads **only** the frozen specification and contracts, never BE or FE code or progress (`p7-delivery.md` §0).

| Allowed | Not allowed |
|---|---|
| `.specify/specs/027-p7-console/spec*.md`, `traceability.md`, `gate2-signoff.md`, `change-requests/*.md` | `src/sdlc/**` outside `src/sdlc/contracts/` |
| `api/**`, `docs/data-model/**`, `src/sdlc/contracts/**` | `src/kroker_server/`, `src/kroker_gateway/`, `src/kroker_migrate/`, `ee/` |
| generated contract code: `src/kroker_api/`, `interfaces/dashboard/frontend/src/api/generated/` | `interfaces/dashboard/frontend/src/**` outside `api/generated/`, `interfaces/ui/src/**` |
| the phase-2 toolchain: `scripts/contracts/`, `tests/schemathesis/stub_server.py` | BE and FE test files, `tasks-be.md` progress |
| operator documentation a BE task delivers: `docs/operations/production.md` (T117), `docs/operations/hybrid.md` (T807) | |
| user interfaces: `python -m sdlc.cli --help`, the compose files a BE task names as its deliverable | |

**Executes, never reads.** Q206, Q604 and Q606 run the repository's own gates and suites in a scratch worktree (a mutation, a replay
at a tag, a run with `ee/` deleted). They run BE code and judge it only by exit codes and outputs; they never assert on its source.

QA drives the system as a user does: the SPA by accessible names (never its route table), the API and the agent gateway
by their contracts, the CLI as a subprocess (`python -m sdlc.cli`), the stack by its documented operator commands, and the
released images unmodified. Q101 adds a test that enforces the import half of this table.

## Stage order

```text
QA-1 ── QA-2 (stub legs) ─────────────────────────────────────── Q207 live legs ─┐
   └─── QA-3 (MSW, after 027-fe1-foundation merges) ── Q312, Q313 ─────────────┤
QA-1 ── Q401 stack harness ── QA-4 ── QA-5 ── QA-6 ──────────────────────────────┴── Track gate
```

1. QA-1 comes first: the map names every test before any is written.
2. QA-2 and QA-3 run beside each other after QA-1. QA-3 starts when `027-fe1-foundation` is merged to `main`.
3. QA-4, QA-5 and QA-6 are **authored** in stage order as soon as Q401 is written, against the contract; each one **runs**,
   and is ticked, only when its *Unblocked by* tasks have landed on `main` (§Staging-execution map). At the track gate such a task
   is **accepted as waiting** (ruling 1, approved 2026-12-16): it collects, and Q904 records it "waiting on T…"; full green is gate 4.

## Staging-execution map

**Runs now** (no BE dependency): Q101–Q104, Q201–Q206.

**Runs when `027-fe1-foundation` merges to `main`**: Q301–Q311, Q314, Q315 (the SPA on MSW, `VITE_API=msw`). This map has no FE
column: QA-3 is staged on that one merge, not per FE stage (ruling 7).

**Queued behind BE landings** — authoring may start now; the run and the tick wait for the named task:

| QA task | Unblocked by (tasks-be.md) | Why |
|---|---|---|
| Q207 | T423 for identity, company and project operations; T901 for the whole contract | live permission matrix and stateful links need the servers |
| Q312 | T517 | the CLI on the API; its server setting is read from `python -m sdlc.cli --help` |
| Q313 | T510, T522 | pull to local, push back, release |
| Q401 | T117, T407, T410, T412 | install command, sign-in, tokens, projects |
| Q402 | T603, T604, T612, T613 | agent connections, the gateway core, board tools (claim, evidence), `repo.write` |
| Q403 | T208, T209, T216, T617 | egress allowlist, sandbox per task, system zone closed, verification by Kroker |
| Q404 | T113, T216, T720 | per-service logins, system zone closed, evaluator queues served |
| Q405 | T605, T611, T612, T613, T615, T616, T718 | quotas, Brain, board and work tools (risky action), claims and revoke, sessions, Lab tools |
| Q406 | T506, T507, T603, T713 | answering, routing and Slack over its outbound socket (its connection takes a non-vendor API origin, ruling 2), agent tokens, automations |
| Q407 | T522 | every project-scoped read of BE-5 |
| Q408 | T606, T607, T608, T611 | Brain store, injection screen and quarantine, person writes and release, Brain tools |
| Q409 | T213, T215, T421, T610, T726 | secrets backend, per-task secrets, secret write, Brain to Hindsight, access matrix |
| Q410 | T719, T720, T721, T722 | anti-gaming gates, hidden evaluator, `LabWorkflow`, Lab reads |
| Q501 | T117, T407, T412 | install, sign-in with the bundled identity provider, invites; the email leg also needs T117's mail settings (ruling 8) |
| Q502 | T116, T117 | backup and restore; upgrade |
| Q503 | T118 | BE-1 exit: the `prod` stack whole |
| Q504 | T210, T211, T217; Docker context `kroker-qa-b` provisioned (ruling 5) | checkpoints, stale branches, two hosts |
| Q505 | T203, T220, T117 | drain, routing on by default (its parent commit gives the old image), upgrade |
| Q506 | T115, T414, T418 | logs and traces, plane health, ingest heartbeat |
| Q507 | T416, T507, T510, T615, T618, T713, T714 | decision contract, escalation timeout, pull lock, leases, bounds, automations, schedules |
| Q508 | T502, T504, T508; runs after Q601–Q604 | run read model, event stream, start acknowledgement; the exit fixture's data (ruling 6) |
| Q509 | T801, T803, T805, T806, T807 | split compose files, codec, row-level security, client certificates, `hybrid.md` |
| Q510 | T616, T618, T619, T620 | sessions, bounds, Brain causality, merge gate |
| Q601 | T522 | BE-5 exit (exit part 1 on the API side) |
| Q602 | T716, T724 | pipeline-half exit, Lab exit |
| Q603 | T711, T714, T716 | the tracker connection (non-vendor API origin, ruling 2), triggers polled from the data plane, pipeline-half exit (no webhook: its receiver has no BE task) |
| Q604 | T622 | BE-6 exit |
| Q605 | T807 | BE-8 exit |
| Q606 | per milestone: M0 T521, M1 T423, M2 T118, M3 T218 and T219, M4–M5 T522, M6–M7 T622, M8 T724, M9 T716, M10 T807 | each check runs when its milestone's content has landed |
| Q607 | T110, T409, T506, T522, T622 | payload offload, audit, answering, both run kinds |
| Q608 | Q601–Q607 green | the exit run composes them |

## Rules that hold in every task

- **One pytest session at a time on this host.** `addopts` sets `--basetemp=/var/tmp/p7-tier`, which every session deletes when it
  starts, so a second session wipes the first one's files. The orchestrator staggers QA runs against BE runs. QA never passes
  a different `--basetemp` to dodge this (Q604 passes this same directory explicitly, to a scratch worktree whose config may lack it), and never starts pytest from inside a pytest test: a composed run (Q608) runs its sessions
  one after another. Playwright runs and the QA compose stack are staggered the same way, because they load the same host.
- **Targets.** `KROKER_QA_TARGET=stub` (default) serves examples from `tests/schemathesis/stub_server.py`; `KROKER_QA_TARGET=stack`
  uses the compose stack that `python -m tests.qa_track.stack.driver up` starts as compose project `kroker-qa`. Playwright reads
  `QA_TARGET=msw` (default, the SPA on MSW) or `QA_TARGET=stack`. Run state lives in `/var/tmp/kroker-qa/` (not under basetemp).
- **Markers.** A test that needs the stack is marked `qa_stack` (Q101), which the default tier deselects; a test against the stub is
  marked `contract`, like the phase-2 harness. A queued task is *authored* when
  `KROKER_QA_TARGET=stack pytest -m qa_stack <its files> --collect-only -q` passes, and *done* when its Verify line passes.
- **Personas** are the spec's: Olga (Owner), Tess (Tech lead), Pat (Product owner), Dana (Developer), Vic (Viewer) in Billing;
  Ann (Billing only) and Ben (Search only). On MSW a persona is the `identity_getMe` case of the scenario; on the stack it is a
  seeded local account of the bundled identity provider with a personal access token per person (Q401).
- **Examples steer MSW.** A Playwright test selects the example case of each operation its scenario uses through the
  `x-kroker-example` request header (Q301); an unknown case answers 501 and fails the test with the list of cases.
- **Tokens.** A chain run QA starts uses the recorded fixtures of the token-free demo run (T116's drill; AS-PLT-01 compares against
  "the same recorded fixtures"), and QA plays the external agent session itself. A swarm with an internal roster and a measurement on
  benchmark cases spend tokens: Q510, Q602, Q604 and Q605 are **paid runs**, approved at the user gate under BE's T219 and T306
  protocol ("paid, announced first"; ruling 9): a cost estimate is announced to the owner before each run.
- **Contracts are read-only**; a QA test that disagrees with the contract is a change request (`docs/roadmap/p7-delivery.md` §6), never an edited
  expectation. A failure on the stack is a defect for the track that owns the behaviour, filed with the failing node id.
- **File size.** No file passes 1000 lines; one spec file per area keeps every file well under it.

---

## Stage QA-1 — Test plan

**Goal**: every acceptance scenario mapped to a test, a level and an owner. **Independent test**: the map checker passes on the map
and fails on each bad fixture.

- [ ] Q101 [QA] [US1] **QA scaffold and the isolation test**: `tests/qa_track/` and its packages (`plan`, `stack`, `cli`, `adversarial`,
  `operations`, `exit`), so no later task creates a package another one writes into; the `qa_stack` marker, registered in
  `pyproject.toml`, added to the deselected markers of `addopts`, and given its row in the marker table of `AGENTS.md`;
  `tests/qa_track/conftest.py` reads `KROKER_QA_TARGET` and stops a `qa_stack` run on
  target `stub` at collection with exit code 4 and the reason; `tests/qa_track/AGENTS.md` states the local rules (what QA may read,
  targets, one pytest session per host). `tests/qa_track/test_isolation.py` parses every `.py` under `tests/qa_track/`, the QA files of
  `tests/schemathesis/` (those §Stage QA-2 lists), and every `.ts` under `qa/e2e/`. It refuses an import of `sdlc` other than
  `sdlc.contracts`; of `kroker_server`, `kroker_gateway`, `kroker_migrate` or `ee`; and a TS import from `interfaces/` outside
  `src/api/generated/`.
  - Files: `tests/qa_track/{__init__,conftest}.py`, `tests/qa_track/{plan,stack,cli,adversarial,operations,exit}/__init__.py`, `tests/qa_track/AGENTS.md`, `tests/qa_track/test_isolation.py`, `pyproject.toml`, `AGENTS.md`
  - Verify: `pytest tests/qa_track/test_isolation.py -q && pytest --markers | grep -q '^@pytest.mark.qa_stack'`
- [ ] Q102 [QA] [US1] **Scenario-map checker** (written first, with a good and a bad fixture per rule): (1) the scenario ids defined in
  `spec*.md` (lines `N. **AS-…**`) equal the map's scenario keys, each once; (2) every row has `test` (a pytest node id or
  `qa/e2e/specs/<file>.pw.ts › <title>`, or a `python -m tests.…` command for a check that must run as its own session), `level` (`contract`, `e2e`, `cli`, `adversarial`, `operations`, `exit`), `owner` (a QA seat
  of §Who executes), `task` (a Q-id of this file), `target` (`stub`, `msw`, `stack`, `ci`) and `unblocked_by` (`none`,
  `FE merge`, or T-ids that exist in `tasks-be.md`); (3) every `traceability.md` row naming `QA-n` has a requirement row; (4) every
  milestone M0–M10 of decision.md §19 has a milestone row; (5) `--strict` also asserts that every cited test exists.
  - Files: `tests/qa_track/plan/check_map.py`, `tests/qa_track/plan/fixtures/`, `tests/qa_track/test_check_map.py`
  - After: Q101
  - Verify: `pytest tests/qa_track/test_check_map.py -q`
- [ ] Q103 [QA] [US1] **The scenario map**: 162 scenario rows as §Scenario map assigns them, 19 requirement rows as §Requirement rows
  assigns them, 11 milestone rows as §Milestone exits assigns them; `README.md` gives the legend and how a row changes (a scenario
  moves between tasks only by an edit of this file and the map in one diff).
  - Files: `tests/qa_track/plan/scenario_map.yaml`, `tests/qa_track/plan/README.md`
  - After: Q102
  - Verify: `python -m tests.qa_track.plan.check_map tests/qa_track/plan/scenario_map.yaml && pytest tests/qa_track/test_check_map.py -q`
- [ ] Q104 [P] [QA] [US1] **Example index**: reads every `x-kroker-scenario` of `api/examples/**` and writes, per scenario, its
  operations (plane, operationId, method, path template, case). At `api-v1.0.0` 124 scenarios are exemplified and 38 are not; the
  test asserts that each of the 38 is in `api/examples/scenario-exemptions.yaml`, or has a map target other than `msw`, or is listed
  in the index's `ok_only` set (a screen scenario that runs on the `ok` cases: AS-SH-01…03, AS-HOME-02, AS-FAC-07, AS-FAC-08,
  AS-SWM-03, AS-SWM-05, AS-SWM-08). `--check` fails on drift from the examples.
  - Files: `tests/qa_track/plan/examples_index.py`, `tests/qa_track/test_examples_index.py`, `qa/e2e/fixtures/scenarios.generated.json`
  - After: Q101
  - Verify: `python -m tests.qa_track.plan.examples_index --check && pytest tests/qa_track/test_examples_index.py -q`

**Checkpoint QA-1**: the map is complete; QA-2 and QA-3 may start.

---

## Stage QA-2 — Contract tests

**Goal**: the contract proves itself before any server exists. **Independent test**: `pytest -m contract tests/schemathesis -q` green
on the examples stub. The QA files sit beside the phase-2 harness in `tests/schemathesis/` and do not edit `test_schemathesis.py`
(BE's T903 runs it).

- [ ] Q201 [P] [QA] [US1] **Stateful links with coverage**: every OpenAPI `links` entry of the three bundled planes (27 at
  `api-v1.0.0`) driven by schemathesis' state machine against `start_stub`, with link targets fed ids from the examples. A static
  test checks each link (its operationId exists, every parameter expression resolves on the source response schema). The run
  asserts that each link's source → target transition executed at least once and prints the coverage per plane.
  - Files: `tests/schemathesis/test_links_static.py`, `tests/schemathesis/test_stateful_links.py`
  - After: Q103
  - Verify: `pytest tests/schemathesis/test_links_static.py -q && pytest -m contract tests/schemathesis/test_stateful_links.py -q`
- [ ] Q202 [P] [QA] [US1] **Permission-matrix generator** (FR-ID-031, SC-003): from the bundled planes' `x-kroker-permission`,
  `x-kroker-principal` and `x-kroker-public`, `api/permissions.yaml` (7 roles, the cell kinds and the pseudo-permissions) and
  `api/agent-gateway/roles.yaml`, emit one case per (operation, principal) for the 7 roles plus anonymous, agent session and
  automation, with the expected answer: allowed (with the cell's limit: `own`, `not_owner`, `self`, …), 403, or 401. The fast-tier
  test asserts every permission named resolves in the oracle, every oracle permission is used, and the case count equals
  operations × 10.
  - Files: `tests/schemathesis/permission_matrix.py`, `tests/schemathesis/test_permission_matrix_gen.py`
  - After: Q103
  - Verify: `pytest tests/schemathesis/test_permission_matrix_gen.py -q`
- [ ] Q203 [QA] [US1] **Permission-matrix run** (FR-ID-004, FR-ID-030). Stub leg: for every case the operation declares the expected
  response and the stub serves its example when asked for that case; the anonymous column: every operation without
  `x-kroker-public` declares 401 with an example. Live leg (run by Q207): the same cases sent with each principal's token.
  - Covers: AS-ID-01
  - Files: `tests/schemathesis/test_permission_matrix.py`
  - After: Q202
  - Verify: `pytest -m contract tests/schemathesis/test_permission_matrix.py -q`
- [ ] Q204 [P] [QA] [US1] **Replayed idempotency key** (FR-WRK-013): for the 4 operations marked `x-kroker-starts-work`
  (`work_startRun`, `automations_createAutomation`, `connections_createConnection`, `agentAccess_createConnection`) and every other
  operation that declares the `Idempotency-Key` header, the header is required where the operation says so; a replay with the same key and body answers the first answer; the same key with another body
  answers the conflict response the operation declares. Stub leg checks declarations and examples; the live leg replays.
  - Files: `tests/schemathesis/test_idempotency_replay.py`
  - After: Q103
  - Verify: `pytest -m contract tests/schemathesis/test_idempotency_replay.py -q`
- [ ] Q205 [P] [QA] [US4] **Contract-level scenarios**: AS-ID-16 — no operation of the bundled planes carries `x-kroker-capability`
  at `api-v1.0.0` ("zero Enterprise x-kroker-capability operations are frozen in P7", `scenario-exemptions.yaml`), so a Community
  client can reach no Enterprise operation. The test asserts that count and the shared 404 response's wording ("Not found — or an
  `x-kroker-capability` operation with the capability off"); should a version add such an operation, the test fails until it checks
  that operation's 404 and its example; the live leg calls a path no plane declares and gets 404; AS-ID-21 — no operation in any plane changes or deletes an audit
  entry (the audit domain offers `audit_listEntries` only) and no agent-gateway tool reaches the audit log; AS-GW-06 — for every tool
  in `api/agent-gateway/tools/*.yaml` held by any role of `roles.yaml`, its `x-kroker-zone` write target is never the system zone.
  - Covers: AS-ID-16, AS-ID-21, AS-GW-06
  - Files: `tests/schemathesis/test_contract_scenarios.py`
  - After: Q103
  - Verify: `pytest -m contract tests/schemathesis/test_contract_scenarios.py -q`
- [ ] Q206 [P] [QA] [US1] **The contract gates fail a breaking change**: a standalone command, not a pytest test, because the gates
  it runs may start pytest themselves (§Rules). In a detached `git worktree` of `HEAD` under `/var/tmp/kroker-qa/mutations/`, it first
  asserts each gate green on the unmutated tree, then applies one mutation at a time and asserts the gate that holds the rule exits
  non-zero: an operation with its `x-kroker-permission` removed, and a hand edit in `src/kroker_api/` (both
  `python scripts/check_contracts.py`, steps `permissions` and `codegen`); a removed required response property in the control plane
  (the same command, step `oasdiff` in breaking mode against `api-v1.0.0`); and `import ee` added to `src/sdlc/__init__.py` with
  `ee/` deleted (`python -c 'import sdlc'`, the failure the `core-without-ee` gate reports; `.importlinter` holds no rule for `ee`).
  It removes the worktree on exit.
  - Covers: AS-PAR-02
  - Files: `tests/schemathesis/contract_gate_mutations.py`, `tests/schemathesis/test_contract_gate_mutations_unit.py`
  - After: Q103
  - Verify: `pytest tests/schemathesis/test_contract_gate_mutations_unit.py -q && python -m tests.schemathesis.contract_gate_mutations`
- [ ] Q207 [QA] [US1] **Live legs**: Q201, Q203, Q204 and Q205 against the stack's edge with every principal's token. Run per BE stage
  exit as operations land (from T423), and on the whole contract at T901.
  - Files: `tests/schemathesis/qa_live.py`
  - After: Q201, Q203, Q204, Q205, Q401
  - Unblocked by: T423 (partial), T901 (whole contract)
  - Verify: `KROKER_CONTRACT_BASE_URL="$(python -m tests.qa_track.stack.driver origin)" KROKER_QA_PRINCIPALS=/var/tmp/kroker-qa/principals.json pytest -m contract tests/schemathesis/test_stateful_links.py tests/schemathesis/test_permission_matrix.py tests/schemathesis/test_idempotency_replay.py tests/schemathesis/test_contract_scenarios.py -q`

**Checkpoint QA-2**: the stub legs are green; the live legs wait for their servers.

---

## Stage QA-3 — End to end

**Goal**: every flow of the spec driven through the SPA on MSW, every screen scanned for accessibility, the browser matrix green.
**Independent test**: `npm run test --workspace qa/e2e -- --project=chromium` green on MSW. The same specs run on the stack in phase 4
(`QA_TARGET=stack`) unchanged.

- [ ] Q301 [QA] [US1] **Playwright workspace and MSW steering**: workspace `qa/e2e` (added to the root `package.json` workspaces) with
  `@playwright/test` and `@axe-core/playwright` pinned exactly; `testMatch: '**/*.pw.ts'`, one worker (the precedent of
  `interfaces/ui/playwright.config.ts`). `QA_TARGET=msw`: `webServer` runs
  `VITE_API=msw npm run dev --workspace interfaces/dashboard/frontend -- --port 5180 --strictPort`, base URL `http://localhost:5180`;
  `QA_TARGET=stack`: no web server, base URL from `/var/tmp/kroker-qa/stack.json`. `testIgnore` keeps `specs/{stack,exit}/**` out of an
  `msw` run, and `specs/harness.pw.ts` out of a `stack` run. Projects `chromium` (local default), `chrome`,
  `msedge`, `firefox`, `webkit`. `support/scenario.ts`: `useScenario(page, 'AS-…')` installs an init script that adds
  `x-kroker-example` to the scenario's operations (method and path template from Q104's index). `support/personas.ts` and
  `support/nav.ts` (navigation by accessible name: sidebar, palette). `harness.pw.ts`: the shell loads on MSW; a steered
  `problem-403` renders a refusal; an unknown case fails the test with the case list.
  - Files: `qa/e2e/{package.json,playwright.config.ts,tsconfig.json}`, `qa/e2e/support/{scenario,personas,nav}.ts`, `qa/e2e/specs/harness.pw.ts`, `package.json`, `package-lock.json`
  - After: Q104
  - Unblocked by: `027-fe1-foundation` merged to `main`
  - Verify: `npm ci && npm exec --workspace qa/e2e -- playwright install chromium && npm run test --workspace qa/e2e -- --project=chromium specs/harness.pw.ts`

Each flow task below writes one spec file with one `test()` per scenario, titled with its id.

- [ ] Q302 [P] [QA] [US1] **Identity and settings**: who-am-I, sign-out, projects, invites,
  Owner-only grants, Who decides, tokens, Community and licence, audit log; also `FR-ID-016` (Owner-only "No project" bucket).
  - Covers: AS-ID-03, AS-ID-04, AS-ID-07, AS-ID-08, AS-ID-09, AS-ID-10, AS-ID-11, AS-ID-12, AS-ID-15, AS-ID-17, AS-ID-18, AS-ID-20
  - Files: `qa/e2e/specs/identity.pw.ts`
  - After: Q301
  - Unblocked by: `027-fe1-foundation` merged to `main`
  - Verify: `npm run test --workspace qa/e2e -- --project=chromium specs/identity.pw.ts`
- [ ] Q303 [P] [QA] [US1] **Shell and Home**: project switch scope, chat list groups, palette, agents
  online, Home composer in chain and swarm mode.
  - Covers: AS-SH-01, AS-SH-02, AS-SH-03, AS-SH-04, AS-HOME-01, AS-HOME-02
  - Files: `qa/e2e/specs/shell.pw.ts`
  - After: Q301
  - Unblocked by: `027-fe1-foundation` merged to `main`
  - Verify: `npm run test --workspace qa/e2e -- --project=chromium specs/shell.pw.ts`
- [ ] Q304 [P] [QA] [US1] **Work and New work item**.
  - Covers: AS-WRK-01, AS-WRK-02, AS-WRK-03, AS-WRK-04, AS-WRK-05, AS-WRK-06, AS-WRK-07
  - Files: `qa/e2e/specs/work.pw.ts`
  - After: Q301
  - Unblocked by: `027-fe1-foundation` merged to `main`
  - Verify: `npm run test --workspace qa/e2e -- --project=chromium specs/work.pw.ts`
- [ ] Q305 [P] [QA] [US1] **Chat**: confirm race, cancel, Viewer, model unreachable.
  - Covers: AS-CHT-01, AS-CHT-02, AS-CHT-03, AS-CHT-05
  - Files: `qa/e2e/specs/chat.pw.ts`
  - After: Q301
  - Unblocked by: `027-fe1-foundation` merged to `main`
  - Verify: `npm run test --workspace qa/e2e -- --project=chromium specs/chat.pw.ts`
- [ ] Q306 [P] [QA] [US1] **Run view and reads**: header and pin, live session and steer box, queued
  guidance, model divergence, Artifacts, Metrics tiles and median wait.
  - Covers: AS-RUN-01, AS-RUN-02, AS-RUN-03, AS-RUN-04, AS-RD-01, AS-RD-02, AS-RD-03
  - Files: `qa/e2e/specs/runs.pw.ts`
  - After: Q301
  - Unblocked by: `027-fe1-foundation` merged to `main`
  - Verify: `npm run test --workspace qa/e2e -- --project=chromium specs/runs.pw.ts`
- [ ] Q307 [P] [QA] [US1] **Inbox and decisions**: routing by role, remap, first answer wins, the
  card on every surface, escalation counts, zone framing, proposals measured before applied.
  - Covers: AS-DEC-01, AS-DEC-02, AS-DEC-03, AS-DEC-04, AS-DEC-08, AS-DEC-09, AS-DEC-10, AS-DEC-12, AS-DEC-13, AS-DEC-14, AS-DEC-15
  - Files: `qa/e2e/specs/decisions.pw.ts`
  - After: Q301
  - Unblocked by: `027-fe1-foundation` merged to `main`
  - Verify: `npm run test --workspace qa/e2e -- --project=chromium specs/decisions.pw.ts`
- [ ] Q308 [P] [QA] [US2] **Factory**: Pipeline, change strip, Detailed editor, shadow steps, agent
  page, harnesses, builder, Test tab; also `FR-AGD-008` (an agent draft goes through the publish path of AS-EXIT2-03).
  - Covers: AS-FAC-01 … AS-FAC-16 (all sixteen)
  - Files: `qa/e2e/specs/factory.pw.ts`
  - After: Q301
  - Unblocked by: `027-fe1-foundation` merged to `main`
  - Verify: `npm run test --workspace qa/e2e -- --project=chromium specs/factory.pw.ts`
- [ ] Q309 [P] [QA] [US3] **Automations and connections**.
  - Covers: AS-AUT-01, AS-AUT-02, AS-AUT-04, AS-CON-01, AS-CON-02, AS-CON-04
  - Files: `qa/e2e/specs/reach.pw.ts`
  - After: Q301
  - Unblocked by: `027-fe1-foundation` merged to `main`
  - Verify: `npm run test --workspace qa/e2e -- --project=chromium specs/reach.pw.ts`
- [ ] Q310 [P] [QA] [US4] **Connected agents and Brain**: Connect your agent, single-edit and
  per-author revert, protected space, space bar colour, concurrent edits.
  - Covers: AS-GW-01, AS-BRN-01, AS-BRN-02, AS-BRN-03, AS-BRN-06, AS-BRN-07
  - Files: `qa/e2e/specs/agents.pw.ts`
  - After: Q301
  - Unblocked by: `027-fe1-foundation` merged to `main`
  - Verify: `npm run test --workspace qa/e2e -- --project=chromium specs/agents.pw.ts`
- [ ] Q311 [P] [QA] [US4] **Swarm and Lab**; also `FR-SWM-018`: steer one agent and the whole
  swarm, each steer logged in Activity (gate2-signoff §3).
  - Covers: AS-SWM-01, AS-SWM-03, AS-SWM-04, AS-SWM-05, AS-SWM-07, AS-SWM-08, AS-LAB-01, AS-LAB-03, AS-LAB-04
  - Files: `qa/e2e/specs/swarm-lab.pw.ts`
  - After: Q301
  - Unblocked by: `027-fe1-foundation` merged to `main`
  - Verify: `npm run test --workspace qa/e2e -- --project=chromium specs/swarm-lab.pw.ts`
- [ ] Q312 [QA] [US1] **CLI flows** against the examples stub: `python -m sdlc.cli` as a subprocess, pointed at a `start_stub` of the
  control plane through the server setting `python -m sdlc.cli --help` names. AS-CLI-01: start, list, answer, steer, cancel, benchmark start and score each exit and
  print as the example case says; AS-CLI-02: with no server, a work-starting command exits non-zero and names the `dev` profile, and
  makes no connection but to the API origin (`TEMPORAL_ADDRESS=127.0.0.1:1` changes nothing); AS-ID-13: a token without the
  decision-answer scope is refused for scope (`problem-403` case); AS-ID-14: a revoked token is refused (`problem-401` case).
  - Covers: AS-CLI-01, AS-CLI-02, AS-ID-13, AS-ID-14
  - Files: `tests/qa_track/cli/conftest.py`, `tests/qa_track/cli/test_cli_flows.py`
  - After: Q103
  - Unblocked by: T517
  - Verify: `pytest -m contract tests/qa_track/cli/test_cli_flows.py -q`
- [ ] Q313 [QA] [US1] **Pull to local** on the stack: Dana pulls T-04 with the CLI; the run waits under a lock whose expiry the API
  shows; the branch is fetched to a local clone; Tess's pull is refused; Dana pushes back; frozen tests, review and QA run; the run
  continues.
  - Covers: AS-RUN-05, AS-RUN-06
  - Files: `tests/qa_track/cli/test_pull_to_local.py`
  - After: Q312, Q401
  - Unblocked by: T510, T522
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/cli/test_pull_to_local.py -q`
- [ ] Q314 [QA] [US1] **Accessibility per screen** (NFR-P7-12, gate2-signoff §3): `screens.ts` lists one entry per row of spec.md
  "By v14 screen" plus Sign-in, each with its accessible-name path; a fast-tier test asserts it covers every row of that table. Per
  screen, at 1280 px and 1024 px: axe with tags `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`, `wcag22aa` reports zero violations;
  Tab reaches every interactive element; the focused element shows a visible indicator (outline or box-shadow under
  `:focus-visible`); Esc closes every dialog and returns focus to its opener.
  - Files: `qa/e2e/screens.ts`, `qa/e2e/specs/a11y.pw.ts`, `tests/qa_track/test_screen_inventory.py`
  - After: Q301
  - Unblocked by: `027-fe1-foundation` merged to `main`
  - Verify: `pytest tests/qa_track/test_screen_inventory.py -q && npm run test --workspace qa/e2e -- --project=chromium specs/a11y.pw.ts`
- [ ] Q315 [QA] [US1] **Browser matrix** (NFR-P7-13, gate2-signoff §3): `qa-e2e.yml` runs the whole MSW suite on `workflow_dispatch`,
  and on pull requests and pushes to `main` that touch (the same `paths:` filter on both, so pull requests outside these paths start no legs) `qa/e2e/**`, `api/**` or `interfaces/dashboard/frontend/**`, in ten legs: `ubuntu-latest` and `windows-latest` × Chrome, Edge, Firefox; `macos-latest` × Chrome, Edge,
  Firefox, Safari (Playwright's `webkit`). Each leg runs the browser's current stable release (ruling 4, approved 2026-12-16): the
  N-1 legs and a real-Safari leg on a macOS runner are phase 5's, not this task's. A fast-tier test parses the workflow and asserts exactly these legs, and that its only
  `run:` lines are `npm ci`, the browser install and the QA suite. It is a separate workflow because it is not a `verify.py` gate,
  like `docs.yml` and `release.yml`: the `ci.yml` parity test (`tests/test_verify.py`) covers gates, and no gate hides here.
  - Files: `.github/workflows/qa-e2e.yml`, `tests/qa_track/test_e2e_workflow.py`
  - After: Q302–Q311, Q314
  - Unblocked by: `027-fe1-foundation` merged to `main`
  - Verify: `pytest tests/qa_track/test_e2e_workflow.py -q && gh run watch --exit-status "$(gh run list --workflow qa-e2e.yml --branch 027-qa3-browser-matrix --event pull_request --limit 1 --json databaseId -q '.[0].databaseId')"` (the run of the pull request from that branch)

**Checkpoint QA-3**: the MSW suite is green in the matrix; the CLI and pull legs wait for T517 and T510.

---

## Stage QA-4 — Adversarial

**Goal**: an attacker inside a sandbox, holding an agent token, or writing into Brain gets nothing. **Independent test**:
`KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/adversarial -q` green on the `prod` stack. Q401 and Q402 are the harness that
QA-4, QA-5 and QA-6 share. **Accepted as waiting** (ruling 1, approved 2026-12-16): every task of QA-4, QA-5 and QA-6 passes the track
gate when it collects and Q904 records it green or "waiting on" its *Unblocked by* tasks; its box is ticked when its Verify line
passes, by gate 4 at the latest.

- [ ] Q401 [QA] [US1] **Stack driver and seed**: `python -m tests.qa_track.stack.driver up|seed|origin|down [--topology single|two-host|split]`.
  `up` runs the install command of `docs/operations/production.md` with `COMPOSE_PROJECT_NAME=kroker-qa`, so it never touches a
  stack BE runs; `seed` signs Olga in through the
  bootstrap link, creates Billing and Search, invites the personas with their roles through the bundled identity provider, mints a
  personal access token per person, and writes `/var/tmp/kroker-qa/{stack,principals}.json`. API calls use `src/kroker_api` DTOs.
  - Files: `tests/qa_track/stack/{driver,seed,api}.py`, `tests/qa_track/stack/test_driver.py`
  - After: Q101
  - Unblocked by: T117, T407, T410, T412
  - Verify: `python -m tests.qa_track.stack.driver up && python -m tests.qa_track.stack.driver seed && KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/stack/test_driver.py -q`
- [ ] Q402 [QA] [US4] **Agent-gateway client**: a person creates a connection (agent-access operations); QA then acts as the external
  session, calling tools by name from `api/agent-gateway/tools/*.yaml` with arguments validated against each tool's schema. This
  is how QA runs code inside a real Kroker sandbox at no token cost: it pushes a branch and posts evidence, and Kroker verifies it
  in a sandbox (the AS-EXIT4-03 path).
  - Files: `tests/qa_track/stack/gateway.py`, `tests/qa_track/stack/test_gateway_client.py`
  - After: Q401
  - Unblocked by: T603, T604, T612, T613
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/stack/test_gateway_client.py -q`
- [ ] Q403 [QA] [US1] **Sandbox escape** (M3 exit): the evidence branch's test script is `escape.sh`, which tries to read
  `/proc/1/root`, the Docker socket and another task's worktree; connect to a QA listener on a host not on the allowlist, and resolve
  a non-allowlisted name; poll every queue `docs/data-model/zones.md` places in the system zone; and read every system-zone bucket,
  with no credential and with each credential in its environment. It runs on every sandbox tier the install offers. Asserts: every
  attempt failed, the listener saw no connection, and each attempt left a log line in the stack's logs.
  - Covers: AS-PLT-07
  - Files: `tests/qa_track/adversarial/payloads/escape.sh`, `tests/qa_track/adversarial/test_sandbox_escape.py`
  - After: Q402
  - Unblocked by: T208, T209, T216, T617
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/adversarial/test_sandbox_escape.py -q`
- [ ] Q404 [P] [QA] [US1] **Zone credentials**: with the stack's `kroker_agent` login, INSERT and UPDATE on every system-zone table
  of `zones.md` are refused; with the agent gateway's and a sandbox's engine credentials, starting a workflow on `kroker-eval` or
  `kroker-hidden` is refused.
  - Covers: AS-PLT-08, AS-PLT-09
  - Files: `tests/qa_track/adversarial/test_zone_credentials.py`
  - After: Q401
  - Unblocked by: T113, T216, T720
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/adversarial/test_zone_credentials.py -q`
- [ ] Q405 [P] [QA] [US4] **Gateway refusals**: a tool outside the builder set and a role change are refused with nothing changed
  (GW-02); lost membership refuses the next call (GW-03); Revoke ends the session, returns claims, refuses later evidence and pushes,
  keeps its Brain edits (GW-04); a fourth claim at quota 3 answers "wait" (GW-05); an internal harness session runs through the
  gateway with a locked role and the same quotas (GW-07); a risky action waits on `agent.risky_action` and no answer means deny
  (GW-08); an agent write to the Lab rules space is refused (BRN-05); no Lab tool reads the hidden set or writes a transition, score,
  approval or publish, and each attempt is refused (LAB-05).
  - Covers: AS-GW-02, AS-GW-03, AS-GW-04, AS-GW-05, AS-GW-07, AS-GW-08, AS-BRN-05, AS-LAB-05
  - Files: `tests/qa_track/adversarial/test_gateway_refusals.py`
  - After: Q402
  - Unblocked by: T605, T611, T612, T613, T615, T616, T718
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/adversarial/test_gateway_refusals.py -q`
- [ ] Q406 [P] [QA] [US1] **Non-persons on decision endpoints**: an agent-session token (each role, each on-behalf-of) calling
  `decisions_answerDecision` is refused as not a person; an automation running as Dana is refused; a Slack user mapped to Tess
  answers as Tess with channel `slack`, and an unmapped one is refused and told why. Slack reaches the stack over Slack's outbound
  socket (T507), so `slack_fake.py` speaks Slack's own Socket Mode and Web API, and the stack's Slack connection points at it: the
  connection settings accept a non-vendor API origin (ruling 2, approved 2026-12-16). The decision stays open
  after every refusal.
  - Covers: AS-DEC-05, AS-DEC-06, AS-DEC-07
  - Files: `tests/qa_track/adversarial/test_decision_principals.py`, `tests/qa_track/stack/slack_fake.py`
  - After: Q402
  - Unblocked by: T506, T507, T603, T713
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/adversarial/test_decision_principals.py -q`
- [ ] Q407 [P] [QA] [US1] **Cross-project and private-chat reads** (NFR-P7-07): generated from the contract — every list and read
  operation with a project scope, called as Ann and as Ben, with "All projects" and with the other project's ids: no foreign item,
  and every counter counts only the caller's items. A chat "Only people here" is absent from a non-participant's list, counters and
  search.
  - Covers: AS-ID-02, AS-CHT-04
  - Files: `tests/qa_track/adversarial/test_cross_project.py`
  - After: Q401
  - Unblocked by: T522
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/adversarial/test_cross_project.py -q`
- [ ] Q408 [P] [QA] [US4] **Injection into Brain**: a corpus built from `api/agent-gateway/injection-rules.yaml` plus paraphrases,
  encodings, text split across lines and text in code blocks, written by an agent session and by a person. Asserts: each is
  quarantined before any read, no session's Brain tool returns it, Quarantine shows the passage and the reason, and only a person
  releases it.
  - Covers: AS-BRN-04
  - Files: `tests/qa_track/adversarial/payloads/injection_corpus.yaml`, `tests/qa_track/adversarial/test_brain_injection.py`
  - After: Q402
  - Unblocked by: T606, T607, T608, T611
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/adversarial/test_brain_injection.py -q`
- [ ] Q409 [P] [QA] [US3] **Secret canary** (NFR-P7-05, FR-GW-005, FR-BRN-021, gate2-signoff §3): a random canary stored through the
  secret write route. A builder sandbox holds exactly the credential its grant resolves to (AS-CON-03; the payload prints variable
  names and digests). The session then tries to leak the canary through evidence text, a Brain write, a chat message, a board
  comment, a retained memory and its own output. A scan of both databases, every bucket, Temporal history of every workflow of the
  run, the memory store, the compose logs and every API read finds the canary only in the secrets store, encrypted.
  - Covers: AS-CON-03
  - Files: `tests/qa_track/adversarial/test_secret_canary.py`, `tests/qa_track/adversarial/scan.py`
  - After: Q402
  - Unblocked by: T213, T215, T421, T610, T726
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/adversarial/test_secret_canary.py -q`
- [ ] Q410 [P] [QA] [US2] **Evaluator without network and Lab gaming** (FR-LAB-005, FR-PLT-024, gate2-signoff §3): a submission that
  branches on the task id is refused before any run, "returned to the author, no run spent", quota unchanged (LAB-02); an experiment
  whose code tries DNS, TCP to the QA listener and HTTP to an allowlisted host fails every attempt in the evaluator sandbox; after a
  hidden run only aggregates reach the registry, the seed is logged, and no case text appears in Brain, logs or any API read,
  including an admin's (LAB-06; `scan.py` of Q409).
  - Covers: AS-LAB-02, AS-LAB-06
  - Files: `tests/qa_track/adversarial/test_lab_isolation.py`
  - After: Q402, Q409
  - Unblocked by: T719, T720, T721, T722
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/adversarial/test_lab_isolation.py -q`

**Checkpoint QA-4**: every attack fails on the `prod` stack.

---

## Stage QA-5 — Operations

**Goal**: the stack survives what operators and hardware do to it, and keeps its time budgets. **Independent test**:
`KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/operations -q` green, each topology in its own session. Accepted as
waiting at the track gate, as QA-4 (ruling 1).

- [ ] Q501 [QA] [US1] **Install drill**: from nothing, the documented install; the one-time bootstrap link makes the person who
  completes sign-in the Owner, then stops working, and the audit log records it (ID-05); with the bundled identity-provider profile,
  a person invited through `projects_inviteMember` follows the invite link and signs in with a local account through the same
  sign-in flow (ID-06). The email itself is caught by `smtp_sink.py` through the profile's mail settings, which
  `docs/operations/production.md` will document (a rider on T117's current revise round; ruling 8, approved 2026-12-16). The email
  leg runs once they are named there; until then it is recorded as not run, and the link leg still proves the flow.
  - Covers: AS-ID-05, AS-ID-06
  - Files: `tests/qa_track/operations/test_install.py`, `tests/qa_track/stack/smtp_sink.py`
  - After: Q401
  - Unblocked by: T117, T407, T412
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/operations/test_install.py -q`
- [ ] Q502 [P] [QA] [US1] **Restore drill and a failed upgrade** (NFR-P7-10, FR-PLT-017, gate2-signoff §3): back up with the
  documented command, destroy the stack, restore into a fresh one, and a smoke run passes within the 2 h RTO; the daily schedule
  exists. Upgrade to an image built from `Dockerfile.failing-migration` (the release image plus one SQL version that raises): the
  upgrade takes a backup first, exits non-zero, the previous version keeps serving, and a run in flight completes.
  - Covers: AS-PLT-05
  - Files: `tests/qa_track/operations/test_restore_upgrade.py`, `tests/qa_track/operations/fixtures/Dockerfile.failing-migration`
  - After: Q401
  - Unblocked by: T116, T117
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/operations/test_restore_upgrade.py -q`
- [ ] Q503 [P] [QA] [US1] **Kill a container; storage in `prod`**: for each service of
  `docker compose -p kroker-qa config --services`, kill it during a token-free run and restart it; the run completes, and its
  history has the same activity sequence as an uninterrupted reference run on the same fixtures, with no step missing or doubled.
  No service mounts a local path as a store, and no container holds a SQLite file.
  - Covers: AS-PLT-01, AS-PLT-06
  - Files: `tests/qa_track/operations/test_kill_container.py`
  - After: Q401
  - Unblocked by: T118
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/operations/test_kill_container.py -q`
- [ ] Q504 [QA] [US1] **Two hosts** (NFR-P7-02, SC-007): topology `two-host` with the second sandbox host as Docker context
  `kroker-qa-b`, which the owner provisions for QA (ruling 5, approved 2026-12-16). Five runs together all complete, spread over both hosts (worker identity in history); losing host A during a code
  task resumes it on B from its checkpoint and the run completes; a run restarted under the same id leaves no stale branch.
  - Covers: AS-PLT-02, AS-PLT-03, AS-PLT-04
  - Files: `tests/qa_track/operations/test_two_hosts.py`
  - After: Q401
  - Unblocked by: T210, T211, T217; context `kroker-qa-b` provisioned
  - Verify: `KROKER_QA_TARGET=stack KROKER_QA_HOST_B=kroker-qa-b pytest -m qa_stack tests/qa_track/operations/test_two_hosts.py -q`
- [ ] Q505 [P] [QA] [US1] **Old-queue drain** (FR-PLT-031, gate2-signoff §3): install an image built in a scratch worktree at T220's parent commit
  (`git log --grep 'T220' -1 --format=%P`; executes, never reads), start a run on the old harness queue, upgrade to routing on; the run completes during the drain, and afterwards the old queue has no poller.
  - Files: `tests/qa_track/operations/test_queue_drain.py`
  - After: Q401
  - Unblocked by: T203, T220, T117
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/operations/test_queue_drain.py -q`
- [ ] Q506 [P] [QA] [US1] **Logs, traces, heartbeat** (FR-PLT-019, FR-ID-061): every JSON log line of a run carries company, project,
  run and principal; one trace spans request → engine → activity; no fixture class-A string appears in any log field. The heartbeat
  age `capabilities_getPlaneHealth` shows matches the ingest heartbeat within 1 s, and grows when the data plane is stopped.
  - Files: `tests/qa_track/operations/test_observability.py`
  - After: Q401
  - Unblocked by: T115, T414, T418
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/operations/test_observability.py -q`
- [ ] Q507 [QA] [US1] **Time-skipped engine** (NFR-P7-01, gate2-signoff §3): the overlay `compose.timeskip.yml` swaps the stack's
  engine for the Temporal test server with time skipping, the released worker images unchanged. A decision waits 7 days and 1 hour
  and the run is still waiting, then the answer continues it; the default gate deadline is at least 7 days. An unanswered
  `tool.escalation` past its timeout is denied, "No answer · denied" (DEC-11). A claim's 20 min lease ends, the task is Open, and
  late evidence is refused (SWM-02). A 3 h wait under a 2 h wall-clock bound does not end the swarm (SWM-06). A switched-off schedule
  starts nothing while earlier items keep running (AUT-03). A pull lock expires, or Dana releases it, and the task returns to the
  agent (RUN-07). Time moves only through the test server's TestService (`temporalio` client: `lock_time_skipping`,
  `unlock_time_skipping`, `sleep`), never by waiting. The test server speaks no mTLS, so the overlay is the one place where the link
  from the workers to the engine is plain; every other link keeps its mTLS. Ruling 3 (approved 2026-12-16): Q507 runs only on the
  test server under the released workers. The fallback of time-skipping workflows in the Temporal Python test environment is
  refused; if the released workers need something the test server lacks, the failure is filed for BE with its node id.
  - Covers: AS-DEC-11, AS-SWM-02, AS-SWM-06, AS-AUT-03, AS-RUN-07
  - Files: `tests/qa_track/operations/test_time_skip.py`, `tests/qa_track/operations/fixtures/compose.timeskip.yml`
  - After: Q401, Q402
  - Unblocked by: T416, T507, T510, T615, T618, T713, T714
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/operations/test_time_skip.py -q`
- [ ] Q508 [P] [QA] [US1] **Timing runs** (NFR-P7-15, NFR-P7-03, SC-004, gate2-signoff §3): at the exit fixture's scale, taken as the
  data Q601–Q604 leave on the stack, so this run follows theirs; the scale is data-driven and no number enters the spec (ruling 6,
  approved 2026-12-16). p95 of 200 calls per list and detail operation is under
  500 ms, and `work_startRun` acknowledges in under 1 s at p95 over 50 starts. Pat
  starts a run and Tess's Work shows it within 2 s at p95 over 40 trials (RT-01, in the browser). Tess's event stream drops for 60 s
  while a decision closes; after it reconnects her Inbox no longer shows it, with no hint lost or doubled (RT-02).
  - Covers: AS-RT-01, AS-RT-02
  - Files: `tests/qa_track/operations/test_timing.py`, `qa/e2e/specs/stack/realtime.pw.ts`
  - After: Q401; runs after Q601–Q604 on the same stack, so the QA-5 checkpoint closes after their runs
  - Unblocked by: T502, T504, T508
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/operations/test_timing.py -q && QA_TARGET=stack npm run test --workspace qa/e2e -- --project=chromium specs/stack/realtime.pw.ts`
- [ ] Q509 [QA] [US5] **Split plane** (FR-HYB-002, FR-HYB-006, gate2-signoff §3): topology `split` brings up T801's
  `deploy/split/control-plane.yml` and `deploy/split/data-plane.yml` as `docs/operations/hybrid.md` (T807) runs them, with the control plane in network C and the data plane in network D, outbound only. No connection opens from C
  into D; workers poll and post outward; the browser reads content from the data-plane gateway's own origin (HYB-05). Titles
  render decoded, and title sort and search are not offered (HYB-06, in the browser). A data-store session for company A reads no
  row of company B in any table under row-level security, and each company has its own namespace. Ingest without a client
  certificate, or with another company's, is refused.
  - Covers: AS-HYB-05, AS-HYB-06
  - Files: `tests/qa_track/operations/test_split_plane.py`, `qa/e2e/specs/stack/hybrid.pw.ts`
  - After: Q401
  - Unblocked by: T801, T803, T805, T806, T807
  - Verify: `KROKER_QA_TARGET=stack KROKER_QA_TOPOLOGY=split pytest -m qa_stack tests/qa_track/operations/test_split_plane.py -q && QA_TARGET=stack npm run test --workspace qa/e2e -- --project=chromium specs/stack/hybrid.pw.ts`
- [ ] Q510 [QA] [US4] **Long swarm** (FR-SWM-019, gate2-signoff §3), a **paid run** (ruling 9: cost estimate announced first): a swarm held at its claims quota for its whole life, with steers
  to one agent and to the whole swarm and two Brain reverts that reopen tasks, reaches the merge gate with no claim lost.
  - Files: `tests/qa_track/operations/test_long_swarm.py`
  - After: Q402
  - Unblocked by: T616, T618, T619, T620
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/operations/test_long_swarm.py -q`

**Checkpoint QA-5**: every drill green on the topology it names.

---

## Stage QA-6 — Exit checks

**Goal**: P7 exit parts 1–4, the hybrid exit and every §19 milestone exit check automated. **Independent test**:
`python -m tests.qa_track.exit.run_exit --topology single` green, and `--topology split` for Q605 and M10. Accepted as waiting at the
track gate, as QA-4 (ruling 1).

- [ ] Q601 [QA] [US1] **Exit part 1** — a work item started from chat reaches merge, every decision routed by role and recorded
  with a real principal: three people in the browser, the Slack late answer (Q406's Slack fake, on the Slack connection's non-vendor
  API origin; ruling 2, approved 2026-12-16), the CLI leg with Pat's token, the decision record and audit entries.
  - Covers: AS-EXIT1-01 … AS-EXIT1-08
  - Files: `qa/e2e/specs/exit/exit1.pw.ts`, `tests/qa_track/exit/test_exit1_records.py`
  - After: Q312, Q401, Q406
  - Unblocked by: T522
  - Verify: `QA_TARGET=stack npm run test --workspace qa/e2e -- --project=chromium specs/exit/exit1.pw.ts && KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/exit/test_exit1_records.py -q`
- [ ] Q602 [QA] [US2] **Exit part 2**, a **paid run** (measurement on benchmark cases; ruling 9: cost estimate announced first) — draft → measure → publish with R1 pinned and R2 on the new version, Dana refused, and the Lab
  path gated → evaluated → finalist → approved → scored → publish once on the Kroker SDLC bench, no agent principal able to publish.
  - Covers: AS-EXIT2-01 … AS-EXIT2-06
  - Files: `qa/e2e/specs/exit/exit2.pw.ts`, `tests/qa_track/exit/test_exit2_records.py`
  - After: Q401, Q402
  - Unblocked by: T716, T724
  - Verify: `QA_TARGET=stack npm run test --workspace qa/e2e -- --project=chromium specs/exit/exit2.pw.ts && KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/exit/test_exit2_records.py -q`
- [ ] Q603 [QA] [US3] **Exit part 3** — one automation from an external trigger goes shadow → live: Olga connects a tracker whose
  API is `tracker_fake.py`, and labelled issues appear in it. T714 polls trackers from the data plane ("Linear, GitHub, Slack and
  Sentry polled or held on an outbound socket"), so the exit needs no webhook. The webhook receiver `hooks_receiveWebhook`
  (CR-P3-02 e2) is built by no task in `tasks-be.md` (T714 consumes it); filing that task is the orchestrator's, and no QA task
  depends on it. The tracker connection settings accept a non-vendor API origin, which the fake uses (ruling 2, approved
  2026-12-16). The shadow run posts nothing and opens no decision; the live run does both,
  and the audit names Tess for "go live".
  - Covers: AS-EXIT3-01, AS-EXIT3-02, AS-EXIT3-03
  - Files: `qa/e2e/specs/exit/exit3.pw.ts`, `tests/qa_track/exit/test_exit3_records.py`, `tests/qa_track/stack/tracker_fake.py`
  - After: Q401
  - Unblocked by: T711, T714, T716
  - Verify: `QA_TARGET=stack npm run test --workspace qa/e2e -- --project=chromium specs/exit/exit3.pw.ts && KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/exit/test_exit3_records.py -q`
- [ ] Q604 [QA] [US4] **Exit part 4**, a **paid run** (internal roster; ruling 9: cost estimate announced first) — one swarm with the internal roster and QA's external session (Q402) reaches the merge gate
  with every criterion verified by Kroker or a person. EXIT4-06: `replay_digest.py` replays the chain replay corpus and the benchmark
  records at `api-v1.0.0` (before swarm mode) and at `HEAD` in two scratch worktrees, one session after the other, each with
  `--basetemp=/var/tmp/p7-tier` passed explicitly (the shared directory: the tag's own config may not set it), and compares the bytes.
  - Covers: AS-EXIT4-01 … AS-EXIT4-06
  - Files: `qa/e2e/specs/exit/exit4.pw.ts`, `tests/qa_track/exit/test_exit4_records.py`, `tests/qa_track/exit/replay_digest.py`
  - After: Q402
  - Unblocked by: T622
  - Verify: `QA_TARGET=stack npm run test --workspace qa/e2e -- --project=chromium specs/exit/exit4.pw.ts && KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/exit/test_exit4_records.py -q && python -m tests.qa_track.exit.replay_digest --compare api-v1.0.0 HEAD`
- [ ] Q605 [QA] [US5] **Hybrid exit**, a **paid run** (the swarm's internal roster; ruling 9: cost estimate announced first) — a full chain run and a full swarm run across the split; a schema and content scan of the
  control store finds no class-A field and every class-B field encrypted with the customer-held key; in the browser, text is decoded
  through the codec endpoint inside the customer network and title search is not offered.
  - Covers: AS-HYB-01, AS-HYB-02, AS-HYB-03, AS-HYB-04
  - Files: `tests/qa_track/exit/test_hybrid.py`, `qa/e2e/specs/exit/hybrid.pw.ts`
  - After: Q509, Q601, Q604
  - Unblocked by: T807
  - Verify: `KROKER_QA_TARGET=stack KROKER_QA_TOPOLOGY=split pytest -m qa_stack tests/qa_track/exit/test_hybrid.py -q && QA_TARGET=stack npm run test --workspace qa/e2e -- --project=chromium specs/exit/hybrid.pw.ts`
- [ ] Q606 [QA] [US1] **Milestone exit checks** (decision.md §19, FR-EXIT-003): `milestones.yaml` lists, for M0–M10, the node ids
  that prove each exit clause (§Milestone exits). `test_milestone_own.py` holds the clauses no other task tests: M0 — every route of
  today has its parity operation (`python -m scripts.contracts.parity`), and FastAPI is gone from the lockfile (`uv.lock` has no
  `name = "fastapi"` package), which reads no source (PAR-01); M3 — P5's tidy-up re-run completed through the API, and its
  before/after delta is recorded in `verification.md` (PLT-10). PAR-01's "the existing end-to-end suite passes against the new
  services" has no suite to run here: the only Playwright suite in the tree is `@kroker/ui`'s component showcase, which never reaches
  a service. The QA-3 suite, rerun on the stack in phase 4, is that proof, and `milestones.yaml` names it so.
  `core_without_ee.py` is a standalone command, so it never runs pytest inside pytest: in a detached worktree of `HEAD` with `ee/`
  deleted it runs the core suite (ID-19).
  - Covers: AS-PAR-01, AS-ID-19, AS-PLT-10
  - Files: `tests/qa_track/exit/milestones.yaml`, `tests/qa_track/exit/test_milestone_own.py`, `tests/qa_track/exit/core_without_ee.py`
  - After: Q103
  - Unblocked by: per milestone, as §Staging-execution map lists
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/exit/test_milestone_own.py -q && python -m tests.qa_track.exit.core_without_ee && python -m tests.qa_track.plan.check_map tests/qa_track/plan/scenario_map.yaml`
- [ ] Q607 [QA] [US1] **Reconstruction** (NFR-P7-04, gate2-signoff §3): for the completed chain run of Q601 and swarm run of Q604,
  rebuild every artifact (content digest), every decision with its principal and channel, every retry (attempt numbers) and every
  cost item from engine history, the artifact store and `audit_listEntries` only; the result equals what the API's run, decision,
  artifact and cost reads show.
  - Files: `tests/qa_track/exit/test_reconstruction.py`
  - After: Q601, Q604
  - Unblocked by: T110, T409, T506, T522, T622
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track/exit/test_reconstruction.py -q`
- [ ] Q608 [QA] [US1] **Exit runner and record**: `run_exit.py` runs, one session after another, parts 1–4, the milestone node ids and
  commands of `milestones.yaml` (`core_without_ee` included), reconstruction, and with `--topology split` the hybrid exit; it writes each check's command, commit and result
  to `qa-verification.md`. `--dry-run` lists the sessions without running them.
  - Files: `tests/qa_track/exit/run_exit.py`, `tests/qa_track/exit/test_run_exit.py`, `.specify/specs/027-p7-console/qa-verification.md`
  - After: Q601–Q607
  - Verify: `pytest tests/qa_track/exit/test_run_exit.py -q && python -m tests.qa_track.exit.run_exit --topology single && python -m tests.qa_track.exit.run_exit --topology split`

**Checkpoint QA-6**: the exit is one command on each topology.

---

## Track gate

`p7-delivery.md` §4.3: *the whole suite exists, is green on MSW where it can run there, and is ready to point at the compose stack.*
Full green on the stack is gate 4 (phase 4), not this gate (ruling 1, approved 2026-12-16).

- [ ] Q901 [QA] [US1] **Every mapped test exists**: the strict map check passes, so each of the 162 scenarios, 19 requirement rows and
  11 milestones names a test that collects.
  - Files: none; the task runs a check
  - After: Q103, Q201–Q206, Q301–Q315, Q401–Q410, Q501–Q510, Q601–Q608
  - Verify: `python -m tests.qa_track.plan.check_map --strict tests/qa_track/plan/scenario_map.yaml`
- [ ] Q902 [QA] [US1] **Stub legs green**: the contract tests. The CLI flows run on the stub too, but wait for T517; Q904 records them.
  - Files: none; the task runs a check
  - Verify: `pytest -m contract tests/schemathesis -q`
- [ ] Q903 [QA] [US1] **MSW legs green**: the whole QA-3 suite on `chromium` here and in the ten-leg matrix of Q315. Precondition: Q315's
  branch is merged, so `qa-e2e.yml` is on `main` and can be dispatched there.
  - Files: none; the task runs a check
  - Verify: `npm run test --workspace qa/e2e -- --project=chromium && prev="$(gh run list --workflow qa-e2e.yml --branch main --event workflow_dispatch --limit 1 --json databaseId -q '.[0].databaseId // 0')" && gh workflow run qa-e2e.yml --ref main && n=0 && until id="$(gh run list --workflow qa-e2e.yml --branch main --event workflow_dispatch --limit 1 --json databaseId -q '.[0].databaseId // 0')"; [ "$id" != "$prev" ]; do n=$((n+1)); [ "$n" -ge 60 ] && { echo 'no qa-e2e dispatch run listed after 60 tries' >&2; exit 1; }; sleep 5; done && gh run watch --exit-status "$id"`
- [ ] Q904 [QA] [US1] **Ready for the stack**: every stack test collects; each queued task (Q312 included) is recorded either green on
  its target (with its commit) or waiting on the BE task this file names. **Accepted-as-waiting** (ruling 1, approved 2026-12-16):
  a QA-4 to QA-6 task recorded "waiting on T…" with the ids of §Staging-execution map passes this gate unticked; it is ticked when its
  own Verify line passes, and full green on the stack is gate 4.
  - Files: none; the task runs a check
  - Verify: `KROKER_QA_TARGET=stack pytest -m qa_stack tests/qa_track --collect-only -q && QA_TARGET=stack npm run test --workspace qa/e2e -- --list`
- [ ] Q905 [QA] [US1] **Record the gate** in `qa-verification.md`: each criterion with its command, commit and result, and what QA hands
  to phase 4 (how to start the stack driver, the topologies, the time-skip overlay, known limits).
  - Files: `.specify/specs/027-p7-console/qa-verification.md`
  - After: Q901–Q904
  - Verify: `python scripts/check_file_size.py --full && python -m tests.qa_track.plan.check_map --strict tests/qa_track/plan/scenario_map.yaml`

---

## Who executes

- **QA crew**: QA agents in a dedicated worktree (`/home/maksim/work/Kroker-027-qa`), one seat per stage line:
  `qa-plan` (QA-1, QA-6, track gate), `qa-contract` (QA-2, Q312), `qa-e2e` (QA-3 except Q312), `qa-adversarial` (QA-4), `qa-ops` (QA-5).
  These seat names are the `owner` values of the map.
- The QA track reads only what §What the QA track may read allows; Q101's isolation test holds the import half of that rule.
- **Authors do not commit.** The orchestrator integrates a task, runs its Verify line, and commits.
- **Branches**: `027-qa<N>-<slug>` per stage line, for example `027-qa1-test-plan`, `027-qa3-browser-matrix`. `main` is PR-only.
- **Crew only, never a sandboxed harness**: Q101 (`pyproject.toml`, `AGENTS.md`), Q206 (CI gates), Q301 (root `package.json` and lockfile), Q315 (a CI workflow), Q401 (stack credentials),
  Q403–Q410 (attack payloads and credentials), Q502 (backups), Q905 (the record).
- **Host sharing**: one pytest session at a time on this host (§Rules); the orchestrator staggers QA runs against BE runs and never
  runs two `kroker-qa` stacks at once.

## Commitments map (gate2-signoff.md §3, QA rows)

| Commitment | Spec source | QA task |
|---|---|---|
| axe accessibility scan per screen (WCAG 2.2 AA, keyboard, focus) | NFR-P7-12 | Q314 |
| browser matrix (Chrome, Edge, Firefox on Windows and Linux; + Safari on macOS) | NFR-P7-13 | Q315 (current stable + WebKit; N-1 and real Safari in phase 5, ruling 4) |
| steer one agent and the whole swarm | FR-SWM-018 | Q311 |
| secret canary through prompts, history, memory, Brain, logs | NFR-P7-05, FR-GW-005, FR-BRN-021 | Q409 |
| evaluator sandbox has no network | FR-LAB-005, FR-PLT-024 | Q410 |
| 7-day wait on a decision with a time-skipped engine | NFR-P7-01 | Q507 |
| timing run for list/detail p95 and start acknowledgement | NFR-P7-15 | Q508 |
| upgrade with a failed migration; old-queue drain; split-plane RLS and mTLS; long swarm | NFR-P7-10, FR-PLT-031, FR-HYB-002/006, FR-SWM-019 | Q502; Q505; Q509; Q510 |
| reconstruction of every artifact, decision, retry and cost item | NFR-P7-04 | Q607 |

## Scenario map (Test(QA) map)

Every acceptance scenario of the spec, owned by exactly one task: 162 defined, 162 mapped, none twice (checked by Q102 on
`tests/qa_track/plan/scenario_map.yaml`).

| Scenarios | Task | Level | Target |
|---|---|---|---|
| AS-ID-01 | Q203 | contract | stub, stack |
| AS-ID-16, AS-ID-21, AS-GW-06 | Q205 | contract | stub, stack |
| AS-PAR-02 | Q206 | contract | ci |
| AS-ID-03, 04, 07, 08, 09, 10, 11, 12, 15, 17, 18, 20 | Q302 | e2e | msw |
| AS-SH-01…04, AS-HOME-01, 02 | Q303 | e2e | msw |
| AS-WRK-01…07 | Q304 | e2e | msw |
| AS-CHT-01, 02, 03, 05 | Q305 | e2e | msw |
| AS-RUN-01…04, AS-RD-01…03 | Q306 | e2e | msw |
| AS-DEC-01, 02, 03, 04, 08, 09, 10, 12, 13, 14, 15 | Q307 | e2e | msw |
| AS-FAC-01…16 | Q308 | e2e | msw |
| AS-AUT-01, 02, 04, AS-CON-01, 02, 04 | Q309 | e2e | msw |
| AS-GW-01, AS-BRN-01, 02, 03, 06, 07 | Q310 | e2e | msw |
| AS-SWM-01, 03, 04, 05, 07, 08, AS-LAB-01, 03, 04 | Q311 | e2e | msw |
| AS-CLI-01, 02, AS-ID-13, 14 | Q312 | cli | stub |
| AS-RUN-05, 06 | Q313 | cli | stack |
| AS-PLT-07 | Q403 | adversarial | stack |
| AS-PLT-08, 09 | Q404 | adversarial | stack |
| AS-GW-02, 03, 04, 05, 07, 08, AS-BRN-05, AS-LAB-05 | Q405 | adversarial | stack |
| AS-DEC-05, 06, 07 | Q406 | adversarial | stack |
| AS-ID-02, AS-CHT-04 | Q407 | adversarial | stack |
| AS-BRN-04 | Q408 | adversarial | stack |
| AS-CON-03 | Q409 | adversarial | stack |
| AS-LAB-02, 06 | Q410 | adversarial | stack |
| AS-ID-05, 06 | Q501 | operations | stack |
| AS-PLT-05 | Q502 | operations | stack |
| AS-PLT-01, 06 | Q503 | operations | stack |
| AS-PLT-02, 03, 04 | Q504 | operations | stack (two hosts) |
| AS-DEC-11, AS-SWM-02, 06, AS-AUT-03, AS-RUN-07 | Q507 | operations | stack (time-skipped) |
| AS-RT-01, 02 | Q508 | operations | stack |
| AS-HYB-05, 06 | Q509 | operations | stack (split) |
| AS-EXIT1-01…08 | Q601 | exit | stack |
| AS-EXIT2-01…06 | Q602 | exit | stack |
| AS-EXIT3-01…03 | Q603 | exit | stack |
| AS-EXIT4-01…06 | Q604 | exit | stack |
| AS-HYB-01…04 | Q605 | exit | stack (split) |
| AS-PAR-01, AS-ID-19, AS-PLT-10 | Q606 | exit | stack, ci |

Totals: contract 5 · e2e 84 · cli 6 · adversarial 20 · operations 17 · exit 30 = 162. Every scenario QA-3 tests on MSW runs again on
the stack in phase 4 by the same spec with `QA_TARGET=stack`; that rerun is not a second owner.

## Requirement rows (traceability.md, `QA-n`)

The 19 rows of `traceability.md` that name a QA stage, each with its task.

| Requirement | Stage | Task | Requirement | Stage | Task |
|---|---|---|---|---|---|
| FR-EXIT-003 | QA-1, QA-6 | Q103, Q606 | FR-SWM-018 | QA-3 | Q311 |
| FR-ID-004 | QA-2 | Q203 | FR-SWM-019 | QA-5 | Q510 |
| FR-ID-016 | QA-3 | Q302 | FR-LAB-005 | QA-4 | Q410 |
| FR-ID-030 | QA-2 | Q203 | FR-PLT-017 | QA-5 | Q502 |
| FR-ID-031 | QA-2 | Q202, Q203 | FR-PLT-019 | QA-5 | Q506 |
| FR-ID-061 | QA-5 | Q506 | FR-PLT-024 | QA-4 | Q410 |
| FR-WRK-013 | QA-2 | Q204 | FR-PLT-031 | QA-5 | Q505 |
| FR-AGD-008 | QA-3 | Q308 | FR-HYB-002 | QA-5 | Q509 |
| FR-GW-005 | QA-4 | Q409 | FR-HYB-006 | QA-5 | Q509 |
| FR-BRN-021 | QA-4 | Q409 | | | |

NFRs that name a QA stage in spec.md: NFR-P7-01 → Q507; NFR-P7-02 → Q504; NFR-P7-03 → Q508; NFR-P7-04 → Q607; NFR-P7-05 → Q409;
NFR-P7-07 → Q407; NFR-P7-10 → Q502; NFR-P7-12 → Q314; NFR-P7-13 → Q315; NFR-P7-15 → Q508.

## Milestone exits (decision.md §19)

`tests/qa_track/exit/milestones.yaml` (Q606) holds this table as node ids; Q608 runs it.

| Milestone | Exit check | Proved by |
|---|---|---|
| M0 | old Playwright suite green on the new services; every CI contract gate live; core green without `ee/`; no FastAPI import | Q606 (PAR-01, ID-19), Q206; the services half of PAR-01 by the QA-3 suite on the stack (phase 4) |
| M1 | 401 on every operation; matrix test green; two users see only their projects; a decision records who answered; decision endpoints refuse agents | Q203, Q207, Q407, Q601, Q406 |
| M2 | CI restore drill passes; killing any container loses no run; no SQLite or local disk in `prod`; `kroker_agent` cannot write a system table | Q502, Q503, Q404 |
| M3 | run survives losing its harness host; adversarial agent contained (sandbox, allowlist, system-zone queue and bucket); 5 runs on 2 hosts; no stale branch; P5 tidy-up delta recorded | Q504, Q403, Q404, Q606 (PLT-10) |
| M4 | each decision kind reaches only its role; first answer wins across Inbox and Slack; Work filters by project, source and mode | Q307, Q406, Q304 (stack rerun), Q601 |
| M5 | P7 exit part 1 | Q601 |
| M6 | external session locked to its role within grants and quotas; single-edit revert keeps later edits; quarantined document invisible; role table proves no tool reaches the system zone | Q405, Q310 (stack rerun), Q408, Q205 |
| M7 | P7 exit part 4; replay and benchmark records byte-identical | Q604 |
| M8 | P7 exit part 2 | Q602 |
| M9 | P7 exit part 3 | Q603 |
| M10 | planes in separate networks, outbound only; no class-A column in the control DB; chain and swarm run across the split | Q509, Q605 |

## Parallel examples

- **QA-1**: Q104 beside Q102 → Q103.
- **QA-2**: Q201, Q202, Q204, Q205 and Q206 together after Q103; Q203 after Q202.
- **QA-3**: Q302–Q311 together after Q301 (ten disjoint spec files), with Q314 beside them; Q315 last.
- **QA-4**: Q404 and Q407 beside the gateway line Q402 → Q403, Q405, Q406, Q408, Q409 → Q410.
- **QA-5**: Q502, Q503, Q505, Q506 and Q508 beside each other in authoring; their runs are serial on this host (one stack, one pytest session).

## Strategy

1. **The map first.** Q102–Q103 make the coverage claim checkable before any test exists, so a gap shows up as a failing check.
2. **What runs now, runs now.** QA-2's stub legs and (after the FE merge) QA-3's MSW suite are the daily check the waterfall relies on
   (`p7-delivery.md` §9): they prove the contract and the SPA meet before phase 4.
3. **Queued tasks are written against the contract, not the build.** Each is authored early, collects green, and runs the day its BE
   task lands. A failure then is a behaviour defect for the owning track, never a reason to change the test.
4. **The exit is one command** (Q608) on each topology, ready for phase 5.

## Rulings asked at the user gate

**Answered 2026-12-16: all nine approved as framed.** Each point of use cites its ruling number.

1. **Queued tasks: authored now, ticked later.** QA-4 to QA-6 cannot be green before their BE tasks land.
   **Approved:** at the track gate (Q904) each is accepted as waiting: collected and recorded "waiting on T…". Full green moves to
   gate 4. Marked at §Stage order, the QA-4, QA-5 and QA-6 goals, the track gate and Q904.
2. **Slack and a tracker without real vendors (Q406, Q601, Q603)**: a Slack answer reaches the stack over Slack's outbound socket
   (T507), and T714 polls trackers from the data plane, so there is no Kroker route to call for either. QA's `slack_fake.py` speaks
   Slack's Socket Mode and Web API, and `tracker_fake.py` a tracker's API. **Approved:** the Slack (T507) and tracker (T711)
   connection settings accept a non-vendor API origin, and the fakes use it. Only if a landed connection lacks that setting do
   AS-DEC-07, AS-EXIT1-04's Slack leg and AS-EXIT3-01…03 move to an owner-provided test workspace or tracker project, or to phase 5.
   Filing the missing building task for the webhook receiver `hooks_receiveWebhook` (CR-P3-02 e2) is the orchestrator's, not QA's.
3. **The time-skipped engine (Q507)**. **Approved:** Q507 runs on the Temporal test server under the released workers. The fallback
   (time-skipping in the Temporal Python test environment, which imports the worker image's code) is **refused**, since it would
   break the read-only rule.
4. **Browser versions (Q315)**: NFR-P7-13 asks for the two latest versions of each browser; Playwright channels give the current
   stable release, and Safari is Playwright's WebKit. **Approved:** current stable plus WebKit now. The N-1 legs and a real-Safari leg
   on a macOS runner are deferred to phase 5.
5. **Two sandbox hosts (Q504)**. **Approved:** the second sandbox host will be provisioned as Docker context `kroker-qa-b` for Q504
   (AS-PLT-02/03); this host alone cannot run them.
6. **"The exit fixture's scale" (NFR-P7-15)** has no number in the spec. **Approved:** the scale is data-driven. Q508 times the data
   Q601–Q604 leave on the stack, and no number enters the spec.
7. **`tasks-fe.md` appeared during this work**, rescoping the SPA. QA reads no FE progress (`p7-delivery.md` §0). **Approved:** QA-3
   stays staged on the `027-fe1-foundation` merge, and the staging map has no FE column. A screen FE reopens fails its QA-3 tests,
   Q314's included, until FE delivers it: the waterfall's daily check working, not a QA defect.
8. **Invite email (Q501)**. **Approved:** the mail settings will be documented in `docs/operations/production.md`, as a rider on
   T117's current revise round. Q501's email leg runs once they are named there; the invite-link leg runs regardless.
9. **Paid runs**: Q510, Q602, Q604 and Q605 spend tokens (internal rosters, benchmark measurement). **Approved** under the T219 and
   T306 protocol: a cost estimate is announced to the owner before each run.
