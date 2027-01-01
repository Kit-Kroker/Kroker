---

description: "Phase-3 backend track tasks for 027-p7-console: stages BE-1 to BE-8 and the track gate"
---

# Tasks: P7 phase 3 — backend track (BE)

**Input**: [spec.md](spec.md) and its domain files, [plan.md](plan.md), [research.md](research.md),
[traceability.md](traceability.md), [gate2-signoff.md](gate2-signoff.md), the frozen contracts (`api/**` at
`api-v1.0.0`, `docs/data-model/**`, `src/sdlc/contracts/**`), and the stage order of
`docs/roadmap/p7-delivery.md` §4.1. The phase-2 record stays in [tasks.md](tasks.md) (T001–T080).

**Scope**: the BE track only. It reads the frozen spec and contracts, never the FE or QA track's code or progress.

**Tests**: required (constitution VII). Every task writes its failing tests first and lands with them green.
The contract checks stay green at every task boundary.

**Contracts are read-only.** A contract defect is a change request with three sign-offs
(`docs/roadmap/p7-delivery.md` §6), never a workaround. The defects known today are in T101 and T119.

## Format: `[ID] [P?] [Track] [Story] Description`

- **ID**: stable. The first digit is the stage (T1xx = BE-1 … T8xx = BE-8, T9xx = track gate). A dropped task's ID is not reused.
- **[P]**: can run beside the other open tasks of its stage: its files are disjoint from theirs and its `After` tasks are done.
- **[Story]**: `[US1]` daily loop, `[US2]` factory and Lab, `[US3]` automations and reach, `[US4]` gateway and swarm,
  `[US5]` hybrid. A shared platform task carries the first story that needs it.
- **After**: tasks that must be integrated first, beyond the stage order below.
- **Verify**: the command that must pass, run from the repository root with the project's `.venv` active.
  `cc` = `python scripts/check_contracts.py`; `sv` = `python scripts/verify.py`. Every task also keeps
  `cc`, `ruff check .`, `mypy src` and `lint-imports` green; they are not repeated per task.
- `<plane>_*` style names such as `identity_*` mean every operation of that tag in the bundled contract.

## Stage order

```text
BE-1 ──┬── BE-2 ───────────────┬── BE-6 ── BE-7 (Lab half) ──┬── BE-8 ── Track gate
       └── BE-4 ── BE-5 ───────┴── BE-7 (pipeline half) ─────┘
BE-3:  Q1 before BE-5 starts · Q2 before BE-5 closes · Q3 before the Recall screen is integrated
```

1. BE-1 comes before everything. BE-2 and BE-4 run beside each other after it.
2. BE-3 has no slot of its own, only the three deadlines above.
3. BE-5 starts after BE-4 and Q1. BE-6 starts after BE-2 and BE-4.
4. BE-7's pipeline half starts after BE-5, its Lab half after BE-6. BE-8 is last, then the track gate.

Single tasks also wait on a task of a stage that runs beside theirs. These are all such edges:

| Task | Waits for | Why |
|---|---|---|
| T421 (BE-4) | T213 (BE-2) | the secret route writes to `SecretsBackend`; T213 needs BE-1 only, so take it first |
| T503, T509, T511 (BE-5) | T210, T214 (BE-2) | live events come from the sandbox session; hints and published text use the ingest client |
| T609, T613, T614, T621 (BE-6) | T502, T506, T508, T515 (BE-5) | Brain reverts, risky actions, swarm starts and swarm reads use the decision and run services |
| T617 (BE-6) | T304 (BE-3) | verification needs Q2's verdict |
| T708, T726 (BE-7) | T206, T215 (BE-2) | the dry run uses the `script` tier; the access matrix uses the sandbox environment |
| T723 (BE-7, Lab) | T725 (BE-7, pipeline) | a scored experiment becomes an agent or pipeline draft |

## Rules that hold in every task

- **Queue map.** `tests/contracts/test_queue_map.py` pins every activity in `docs/data-model/queues.md` to its `path:line`.
  *Maintenance*, done in the same commit by crew: re-anchoring lines and counts (T103), and moving a `planned` row to live when its
  activity is built. *Change request*: a new or renamed activity, a changed class, a new rule. Each stage that adds activities
  therefore opens with one request that adds its `planned` rows (T201, T501, T601, T701, T727). A planned row cites a git-tracked line that
  holds the exact activity name (`h16`), so each request names every activity and is committed before its rows land.
- **Adding an activity** touches three files beyond the task's list: its class in `src/sdlc/pools.py` (`HARNESS_ACTIVITIES` for the
  sandbox class), its registration in `src/sdlc/worker.py`, and its row in `docs/data-model/queues.md`. The three move together (`h15`, T202).
- **Replay.** A workflow change is patch-gated where history differs, and `pytest tests/replay -m "temporal or not temporal" -q`
  stays green. Read `src/sdlc/workflows/AGENTS.md` and `tests/replay/AGENTS.md` first.
- **Boundaries.** `sdlc` imports no `kroker_*` package and no Django, and from T521 on no web framework at all. `kroker_server` never imports `sdlc.artifacts`,
  `sdlc.memory`, `sdlc.board` or `sdlc.harness`. Nothing outside `ee/` imports `ee/`.
- **Emitted contract.** From T404 on, an operation leaves `tests/conformance/pending_operations.yaml` in the commit that
  implements it. That file only shrinks, and it is empty at the track gate.
- **Shared files.** These change with many tasks, also across stages that run beside each other: `pending_operations.yaml`, `queues.md`,
  `pools.py`, `worker.py`, `.importlinter` with its test, `Dockerfile`, `docker-compose.prod.yml`, `pyproject.toml` and `uv.lock`. Each task adds its own entries;
  the orchestrator integrates one task at a time and settles them, so they do not count against `[P]`. A task that adds a package pins it.
- **Living documents.** A task that changes a stage's behaviour updates that stage's `<stage>.md` clauses in the same diff (constitution VIII).
- **Nothing new on FastAPI** (`decision.md:146`) until T521 deletes it.
- **Paid runs** (T219, T306) are announced to the owner with a cost estimate, and wait for a yes before they start.
- **File size.** No file passes 1000 lines. `tests/contracts/test_check_contracts.py` is at 976: new cases go in a new file.

---

## Stage BE-1 — Platform (M2)

**Goal**: production storage, a durable engine, one install command. **Independent test**: the `prod` stack starts from nothing,
survives the loss of any one container mid-run, keeps no state on a local disk, and restores from its backup.

- [ ] T101 [BE] [US1] **File change request CR-P3-01, the stores**, in `.specify/specs/027-p7-console/change-requests/CR-P3-01.md`: reason, full diff and target version 1.1.0 (additive). Each part is decided separately by the three track owners:
  (a) **Tables with no frozen home** for today's SQLite data (`src/sdlc/board/schema.py:11-151`): board artifact and version, board event, authoritative task status (six states; `system.task_verdict` allows two), chain evidence (no claim or commit), capability registry, identity and event, finding disposition, its registry and event, gate calibration. Proposed zone `system`, since agents must not write them. `project` is not copied: `control.sql` owns it.
  (b) **Board ids**: `agent.board_task.id` is one global key, today's key is project + plan version + task; fix the id format.
  (c) **Grants**: `kroker_system` INSERT, UPDATE on `agent.board_task` and INSERT on `agent.task_claim` (board writes run on `kroker-light`, whose login is `kroker_system`); `kroker_gateway` INSERT on `agent.task_claim`, UPDATE on `agent.board_task` (for `board_claimTaskAsPerson`, `board_updateTaskAsPerson`); the writer of `agent.session_event` for sandbox workers.
  (d) **Idempotency in the data store**: five data-plane operations require `Idempotency-Key` (`board_claimTaskAsPerson`, `brain_revertVersion`, `brain_revertSession`, `brain_requestRevert`, `brain_decideQuarantine`), but only `control.sql` has an `idempotency_key` table, which the gateway may not reach.
  (e) **`proposal` columns**: `Proposal.yaml` requires `definition_change`, `metrics`, `applied_version` and `dismissed_by` on the wire; `control.sql` has none of them.
  (f) **Sign-in sessions**: no control-store table holds them; needed so that logout and revocation take effect at once.
  - Files: `.specify/specs/027-p7-console/change-requests/CR-P3-01.md`
  - Verify: `test "$(grep -cE '^Signed \((BE|FE|QA)\): .+' .specify/specs/027-p7-console/change-requests/CR-P3-01.md)" = 3`
- [ ] T102 [BE] [US1] **Land the signed parts of CR-P3-01**: the DDL, the grants, the zone map, the version entry and the tests that pin them. A refused part is recorded in the request with the owners' alternative, and the tasks that name it are amended before they start.
  - Files: `docs/data-model/{data,control,roles}.sql`, `docs/data-model/zones.md`, `docs/data-model/README.md`, `.specify/specs/027-p7-console/data-model.md`, `api/CHANGELOG.md`, `tests/data_model/`, `tests/contracts/test_class_b_columns.py`
  - After: T101
  - Verify: `cc && pytest tests/data_model tests/contracts -q && pytest -m docker tests/data_model -q`
- [ ] T103 [P] [BE] [US1] **Queue-map re-anchor script**: rewrites both kinds of anchor in `queues.md`, `Defined in` and `built: src/sdlc/pools.py:<line>`, and the class counts, from the AST walk; refuses, with a named error, to add a row, remove a row or change a Class cell. Also make `h16` accept an empty Planned table (heading and header kept) with its chaos twin.
  - Files: `scripts/contracts/reanchor_queue_map.py`, `tests/contracts/test_reanchor_queue_map.py`, `tests/contracts/test_queue_map.py`, `tests/contracts/test_queue_map_chaos.py`
  - Verify: `pytest tests/contracts/test_reanchor_queue_map.py tests/contracts/test_queue_map.py tests/contracts/test_queue_map_chaos.py -q`
- [ ] T104 [BE] [US1] **Migration runner** `src/kroker_migrate/`: a one-shot job (psycopg only: no engine, no Django) that applies numbered SQL per database with a ledger, one transaction per version and an advisory lock. It also creates the Temporal and Hindsight databases. A second run changes nothing, and a failed version leaves the previous one. Version 1 is the frozen DDL, with `roles.sql` split per database; a test proves the packaged SQL equals `docs/data-model/*.sql`. Login users are created at install, each a member of exactly one role; a real agent login is refused on a system table (AS-PLT-08).
  - Files: `src/kroker_migrate/{__init__,__main__,runner}.py`, `src/kroker_migrate/versions/{control,data}/`, `deploy/postgres/logins.sh`, `pyproject.toml`, `uv.lock`, `.importlinter`, `tests/platform/test_migrate.py`, `tests/contracts/test_import_boundaries.py`
  - After: T102
  - Verify: `pytest tests/platform/test_migrate.py -q && pytest -m docker tests/platform/test_migrate.py -q && lint-imports && pytest tests/contracts/test_import_boundaries.py -q`
- [ ] T105 [BE] [US1] **Data-store access**: `src/sdlc/storage/postgres.py`, one pool per database role read from `KROKER_DATA_DSN_<ROLE>`, opened only inside activities and services; a worker that asks for a role it was not given fails at boot.
  - Files: `src/sdlc/storage/{__init__,postgres}.py`, `tests/platform/test_storage_postgres.py`
  - After: T104
  - Verify: `pytest tests/platform/test_storage_postgres.py -q && pytest -m docker tests/platform/test_storage_postgres.py -q`
- [ ] T106 [BE] [US1] **Board store on Postgres** behind today's `BoardStore` interface: same transitions, same optimistic concurrency; SQLite stays as the `dev` backend. One shared test suite runs on both backends.
  - Files: `src/sdlc/board/{store,schema,activities}.py`, `src/sdlc/board/postgres.py`, `tests/platform/test_board_backends.py`
  - After: T102, T105
  - Verify: `pytest tests/test_board_schema.py tests/test_board_tasks.py tests/test_board_activities.py tests/platform/test_board_backends.py -q && pytest -m docker tests/platform/test_board_backends.py -q`
- [ ] T107 [P] [BE] [US1] **Capability, disposition and calibration stores on Postgres**, same pattern as T106.
  - Files: `src/sdlc/capability/store.py`, `src/sdlc/dispositions/store.py`, `src/sdlc/calibration/store.py`, `tests/platform/test_ledger_backends.py`
  - After: T102, T105
  - Verify: `pytest tests/test_capability_store.py tests/test_dispositions_store.py tests/test_calibration_run.py tests/platform/test_ledger_backends.py -q && pytest -m docker tests/platform/test_ledger_backends.py -q`
- [ ] T108 [P] [BE] [US1] **S3 artifact store** behind the `ArtifactStore` protocol, with a `get` that every reader uses in place of `ref_to_path`; the six buckets of `zones.md` are created on RustFS 1.0.7 (SeaweedFS 4.57 fallback) by `deploy/rustfs/init.sh`, each with its own policy.
  - Files: `src/sdlc/artifacts/{store,read,capture,retention}.py`, `src/sdlc/artifacts/s3.py`, `deploy/rustfs/init.sh`, `tests/platform/test_artifact_backends.py`, `tests/platform/test_artifact_s3_docker.py`, `pyproject.toml`, `uv.lock`
  - Verify: `pytest tests/test_artifact_store.py tests/test_read_committed_bytes.py tests/test_session_retention.py tests/platform/test_artifact_backends.py -q && pytest -m docker tests/platform/test_artifact_s3_docker.py -q`
- [ ] T109 [BE] [US1] **Remaining local-disk state to the object store**: memo cache, run exports, benchmark records. Content and file names stay byte-identical; only the backend moves.
  - Files: `src/sdlc/memoization/cache.py`, `src/sdlc/observability/export.py`, `src/sdlc/runs_paths.py`, `src/sdlc/benchmarks/`, `tests/platform/test_runs_backend.py`
  - After: T108
  - Verify: `pytest tests/test_memoization_cache.py tests/test_observability_export.py tests/test_benchmark_recorder.py tests/test_runs_paths.py tests/platform/test_runs_backend.py -q`
- [ ] T110 [BE] [US1] **Temporal payload offload**: payloads above a size threshold go to the `payloads` bucket through a codec on every client and worker; smaller payloads stay byte-identical, so stored histories still replay.
  - Files: `src/sdlc/converter.py`, `src/sdlc/storage/payload_offload.py`, `tests/platform/test_payload_offload.py`
  - After: T105, T108
  - Verify: `pytest tests/platform/test_payload_offload.py tests/test_scan_payloads.py -q && pytest tests/replay -m "temporal or not temporal" -q`
- [ ] T111 [P] [BE] [US1] **Temporal on Postgres** with advanced visibility: pinned server (1.32.2), its own databases, and a setup job that registers the 13 attributes of `SEARCH_ATTRIBUTES`.
  - Files: `docker-compose.prod.yml`, `deploy/temporal/{dynamicconfig.yaml,setup.sh,register_search_attributes.py}`, `tests/platform/test_temporal_setup.py`
  - Verify: `pytest tests/platform/test_temporal_setup.py -q && pytest -m docker tests/platform/test_temporal_setup.py -q`
- [ ] T112 [BE] [US1] **Split `kroker-light` out of the core queue**: the 61 light activities of `queues.md` route to it for new runs; `worker-core` polls both queues; running workflows finish where they started. The call sites are the ones `tests/test_pools_call_sites.py` walks.
  - Files: `src/sdlc/pools.py`, `src/sdlc/worker.py`, the light call sites under `src/sdlc/{workflows,stages}/`, `docs/data-model/queues.md` (anchors only), `tests/test_pools_light.py`
  - After: T103
  - Verify: `pytest tests/test_pools.py tests/test_pools_light.py tests/test_pools_call_sites.py tests/contracts/test_queue_map.py -q && pytest tests/replay -m "temporal or not temporal" -q`
- [ ] T113 [BE] [US1] **Compose `prod` profile**: Postgres, RustFS 1.0.7, Temporal, Hindsight on Postgres (not its local data directory), the migrate job and the workers with per-service credentials, healthchecks, restart policies and mutual TLS between services; certificates from `deploy/pki/issue.sh`. The test: no service mounts a local path as a store, and no two services share a login. `docker-compose.yml` stays the `dev` profile.
  - Files: `docker-compose.prod.yml`, `deploy/pki/issue.sh`, `.env.prod.example`, `Dockerfile`, `tests/platform/test_compose_prod.py`
  - After: T104, T108, T111
  - Verify: `docker compose -f docker-compose.prod.yml config -q && pytest tests/platform/test_compose_prod.py -q`
- [ ] T114 [P] [BE] [US1] **Edge proxy with TLS** (Caddy, pinned): one origin for the SPA, `/api/v1`, `/ingest/v1`, the data-plane gateway and the agent gateway; plain HTTP redirects to HTTPS.
  - Files: `deploy/edge/Caddyfile`, `tests/platform/test_edge_routes.py`, `docker-compose.prod.yml`
  - Verify: `pytest tests/platform/test_edge_routes.py -q && pytest -m docker tests/platform/test_edge_routes.py -q`
- [ ] T115 [P] [BE] [US1] **Structured logs and traces** (FR-PLT-019): JSON logs with company, project, run and principal; an OpenTelemetry context carried from a request through Temporal headers into activities; a Prometheus endpoint per worker. No class-A text in a log field.
  - Files: `src/sdlc/observability/{logging,tracing}.py`, `src/sdlc/worker.py`, `tests/platform/test_log_fields.py`, `pyproject.toml`, `uv.lock`
  - After: T112
  - Verify: `pytest tests/platform/test_log_fields.py tests/test_logfire_setup.py -q && pytest tests/replay -m "temporal or not temporal" -q`
- [ ] T116 [BE] [US1] **Backup and restore**: scripts cover every database (control, data, Temporal, Hindsight), the object store and the encrypted secrets; a daily schedule; a CI job restores the last backup into a fresh stack and runs the token-free demo run (FR-PLT-018, SC-008). Its gate sits after `mcp` and before `core-without-ee` in `verify.py`; without Docker it reports a skip on a workstation and fails in CI.
  - Files: `deploy/scripts/{backup,restore,drill}.sh`, `.github/workflows/ci.yml`, `scripts/check_restore.py`, `scripts/verify.py`, `tests/test_verify.py`, `tests/platform/test_backup_scripts.py`
  - After: T113
  - Verify: `python scripts/check_restore.py && pytest tests/test_verify.py tests/platform/test_backup_scripts.py -q`
- [ ] T117 [BE] [US1] **One install and one upgrade command** (FR-PLT-017, NFR-P7-10): `upgrade.sh` backs up, pulls, migrates, restarts, and leaves the previous version running if a migration fails. `docs/operations/production.md` documents both, with the three profiles.
  - Files: `deploy/scripts/{install,upgrade}.sh`, `docs/operations/production.md`, `tests/platform/test_upgrade.py`
  - After: T116
  - Verify: `pytest -m docker tests/platform/test_upgrade.py -q`
- [ ] T119 [P] [BE] [US1] **File change request CR-P3-02, the HTTP gaps**, apart from CR-P3-01 so that it never holds up the stores. Same form, same version line, parts decided separately:
  (a) **JWKS**: one read in `api/ingest/openapi.yaml` (tag `lookups`, permission `dataplane.ingest`) for the key set that `GatewayToken` names.
  (b) **Probes**: the exemption of liveness and readiness probes from the contract, recorded in `api/CONVENTIONS.md`.
  (c) **`PublishedProposal.project`**: the stored proposal needs a project, and the published body has no field for one; also in `src/sdlc/contracts/published.py`.
  (d) **Project names on the gateway**: `board_listProjects` returns a name, but the gateway token carries ids and roles only.
  (e) **Webhook trigger** (FR-AUT-003): the contract has no receiving operation and no field for its signing secret. Needed by T714 only.
  (f) **Meaning of `TaskPatch.status = verified`** set by a person: a verdict is a system-zone write (FR-SWM-010), which the gateway's login may not make.
  - Files: `.specify/specs/027-p7-console/change-requests/CR-P3-02.md`
  - Verify: `test "$(grep -cE '^Signed \((BE|FE|QA)\): .+' .specify/specs/027-p7-console/change-requests/CR-P3-02.md)" = 3`
- [ ] T118 [BE] [US1] **Stage exit**: on the `prod` stack, kill each container in turn during a token-free run; the run ends `completed` with no step missing or doubled (AS-PLT-01). Inspect storage: no SQLite file, no local-disk store (AS-PLT-06).
  - Files: `tests/platform/test_exit_be1.py`
  - After: T101–T117
  - Verify: `pytest -m docker tests/platform -q && sv`

**Checkpoint BE-1**: BE-2 and BE-4 may start.

---

## Stage BE-2 — Execution (M3)

**Goal**: every code task in its own sandbox, on any host, with only its own secrets. **Independent test**: five runs on two hosts
complete while one host is lost, and an agent inside a sandbox can reach nothing it was not given.

- [ ] T201 [BE] [US1] **Change request CR-P3-03: BE-2's `planned` queue rows** (sandbox create, attach, checkpoint, restore, stop, and the branch clean-up), each with a class that fits that class's Runs cell. Land it once signed.
  - Files: `.specify/specs/027-p7-console/change-requests/CR-P3-03.md`, `docs/data-model/queues.md`, `api/CHANGELOG.md`
  - After: T118
  - Verify: `pytest tests/contracts/test_queue_map.py tests/contracts/test_queue_map_chaos.py -q && cc`
- [ ] T202 [BE] [US1] **`pools.py` is the one authority for eight queue classes** (FR-PLT-030, gate2-signoff §2 item 3): a class for every activity name, an LLM role's class from its `RoleSpec`, an unknown name refused at boot. `HARNESS_ACTIVITIES` stays the literal set of the sandbox class. Test: `pools.py` equals `queues.md`, name by name.
  - Files: `src/sdlc/pools.py`, `src/sdlc/agents/loader.py`, `agents/registry.yaml`, `tests/contracts/test_pools_equal_queue_map.py`, `docs/data-model/queues.md` (anchors only)
  - After: T118
  - Verify: `pytest tests/contracts/test_pools_equal_queue_map.py tests/contracts/test_queue_map.py tests/test_pools_classification.py -q`
- [ ] T203 [BE] [US1] **Boot plans and drain** (FR-PLT-031): worker processes for `core`, `repo-read`, `sandbox`, `eval` and `hidden`; workers keep polling `ai-sdlc` and `ai-sdlc-harness` until the last run started there closes; the doctor reports runs left per old queue.
  - Files: `src/sdlc/{pools,task_queue,worker}.py`, `src/sdlc/doctor/checks.py`, `docker-compose.pools.yml`, `docs/operations/worker-pools.md`, `tests/test_pools_drain.py`
  - After: T202
  - Verify: `pytest tests/test_pools_drain.py tests/test_pools.py tests/test_doctor_pools.py -q`
- [ ] T220 [BE] [US1] **Routing on by default**: every call site schedules on its activity's class and new runs start on the new queues. `worker-core` still polls `kroker-llm` and `kroker-memory` itself until T602. The call sites are the ones `tests/test_pools_call_sites.py` walks, and its walk now refuses an unrouted one.
  - Files: `src/sdlc/workflows/`, `src/sdlc/stages/`, `src/sdlc/benchmarks/workflow.py`, `tests/test_pools_call_sites.py`, `tests/test_pools_routing.py`
  - After: T203
  - Verify: `pytest tests/test_pools_call_sites.py -q && pytest -m "temporal or not temporal" tests/test_pools_routing.py tests/replay -q`
- [ ] T204 [P] [BE] [US1] **Fairness and priority** (FR-PLT-032): the project id as fairness key, system work ahead of agent work, set in one start helper; the three `matching.*` flags on in `prod`. Neither value appears in any contract.
  - Files: `src/sdlc/fairness.py`, `deploy/temporal/dynamicconfig.yaml`, `tests/platform/test_fairness.py`
  - After: T220
  - Verify: `pytest tests/platform/test_fairness.py -q && pytest -m docker tests/platform/test_fairness.py -q`
- [ ] T205 [BE] [US1] **`SandboxRuntime` protocol, `container` and `process` tiers** (FR-PLT-022): `runsc` when present, otherwise rootless with the seccomp profile; read-only root, no capabilities, limits on CPU, memory, processes and disk. Test(BE) row: the `prod` profile refuses the `process` tier at boot.
  - Files: `src/sdlc/sandbox/{__init__,runtime,container,process,policy}.py`, `deploy/sandbox/seccomp.json`, `Dockerfile` (target `sandbox`), `tests/sandbox/test_container_tier.py`, `tests/sandbox/test_prod_refuses_process.py`
  - After: T201
  - Verify: `pytest tests/sandbox -q && pytest -m docker tests/sandbox/test_container_tier.py -q`
- [ ] T206 [P] [BE] [US2] **`script` tier** on Monty (pinned) for agent-written orchestration code and the builder's dry run: no filesystem, network or environment unless handed in.
  - Files: `src/sdlc/sandbox/script.py`, `pyproject.toml`, `uv.lock`, `tests/sandbox/test_script_tier.py`
  - After: T205
  - Verify: `pytest tests/sandbox/test_script_tier.py -q`
- [ ] T207 [P] [BE] [US2] **`container-nested` (Sysbox) and `microvm` (Kata) adapters**: chosen only when the host offers them; a missing runtime is a named refusal, never a silent weaker tier.
  - Files: `src/sdlc/sandbox/{nested,microvm}.py`, `src/sdlc/doctor/checks.py`, `tests/sandbox/test_strong_tiers.py`
  - After: T203, T205
  - Verify: `pytest tests/sandbox/test_strong_tiers.py tests/doctor -q`
- [ ] T208 [P] [BE] [US1] **Egress allowlist** (FR-PLT-023): sandboxes sit on an internal network whose only exit is a proxy that allows the model API, the git host and the package mirror, and logs each refusal. Evaluation sandboxes get no network at all (FR-PLT-024).
  - Files: `deploy/sandbox/egress/`, `src/sdlc/sandbox/policy.py`, `tests/sandbox/test_egress.py`, `docker-compose.prod.yml`
  - After: T205
  - Verify: `pytest -m docker tests/sandbox/test_egress.py -q`
- [ ] T209 [BE] [US1] **One sandbox per code task** (FR-PLT-020): a deterministic id from run and task; the harness activity creates, attaches or re-creates it; the harness CLI, toolchain, worktree and containment hook run inside it.
  - Files: `src/sdlc/sandbox/activities.py`, `src/sdlc/harness/{base,claude_code,opencode,cursor,hook}.py`, `src/sdlc/stages/code/activities.py`, `src/sdlc/vcs/worktree.py`, `src/sdlc/worker.py`, `tests/sandbox/test_task_sandbox.py`
  - After: T205, T220
  - Verify: `pytest tests/sandbox/test_task_sandbox.py tests/code tests/test_containment_hook.py -q && pytest -m docker tests/sandbox/test_task_sandbox.py -q && pytest tests/replay -m "temporal or not temporal" -q`
- [x] T210 [BE] [US1] **Checkpoints and session snapshots** (FR-PLT-021; raw session events are compacted at checkpoints, NFR-P7-11): at each checkpoint push a deterministic branch and store the harness session in the `sessions` bucket; a lost host's sandbox is re-created elsewhere from both. A failed checkpoint push is an error in the run, not a log line.
  - Files: `src/sdlc/sandbox/checkpoint.py`, `src/sdlc/harness/session.py`, `src/sdlc/crew/activities.py`, `tests/sandbox/test_checkpoint_restore.py`
  - After: T209, T108
  - Verify: `pytest tests/sandbox/test_checkpoint_restore.py tests/test_crew_checkpoint.py -q && pytest -m docker tests/sandbox/test_checkpoint_restore.py -q`
- [x] T211 [P] [BE] [US1] **A restart under the same id leaves no stale branch** (FR-PLT-026, AS-PLT-04; card `2026-09-12-restart-same-workflow-id-keeps-stale-branches`).
  - Files: `src/sdlc/vcs/{integration,janitor}.py`, `tests/platform/test_restart_same_id.py`
  - After: T210
  - Verify: `pytest tests/platform/test_restart_same_id.py tests/test_integration_activities.py tests/test_janitor_lock.py -q`
- [x] T212 [P] [BE] [US1] **The three absorbed P5 defects** (FR-PLT-028): a fix run completes without a GitHub origin; `safe.directory` holds on clone; the build probe clones across devices.
  - Files: `src/sdlc/stages/merge/activities.py`, `src/sdlc/workflows/tidyup.py`, `src/sdlc/triage/signals/build_probe.py`, `Dockerfile`, `tests/platform/test_p5_clone_defects.py`
  - After: T205, T220
  - Verify: `pytest -m "temporal or not temporal" tests/platform/test_p5_clone_defects.py tests/test_tidyup_workflow.py tests/test_open_pull_request.py -q`
- [x] T213 [P] [BE] [US3] **`SecretsBackend`** (FR-PLT-040): envelope encryption with the install's key, names `company/<name>` and `project/<id>/<name>`, rotation, and the admin command `sdlc secrets set` that reads the value from stdin. Only logins in the `kroker_secrets` role can read the table.
  - Files: `src/sdlc/secrets/{__init__,backend,cli}.py`, `src/sdlc/cli.py`, `tests/platform/test_secrets_backend.py`
  - After: T118
  - Verify: `pytest tests/platform/test_secrets_backend.py -q && pytest -m docker tests/platform/test_secrets_backend.py -q`
- [x] T214 [P] [BE] [US1] **Ingest client** in the engine: `lookups_*` and `hints_*` calls with the data-plane token, retries and timeouts, on `sdlc.contracts` models only (`sdlc` may not import `kroker_api`). `published_*` joins it in T511, after T424 has changed that body. Tested against the examples stub of the frozen document.
  - Files: `src/sdlc/ingest/{__init__,client}.py`, `tests/platform/test_ingest_client.py`
  - After: T118
  - Verify: `pytest tests/platform/test_ingest_client.py -q && lint-imports`
- [x] T215 [BE] [US3] **A sandbox gets exactly its task's secrets** (FR-CON-006): resolve `lookups_getAgentAccess` and `lookups_resolveSecretRef`, then build an allowlisted environment; nothing of the worker's own environment passes, the SSH agent socket included.
  - Files: `src/sdlc/sandbox/environment.py`, `src/sdlc/process.py`, `tests/sandbox/test_environment.py`
  - After: T209, T213, T214
  - Verify: `pytest tests/sandbox/test_environment.py tests/test_env_allowlist.py -q && pytest -m docker tests/sandbox/test_environment.py -q`
- [x] T216 [BE] [US4] **Close the system zone** (FR-PLT-012, FR-PLT-034; AS-PLT-07, AS-PLT-09): a custom Temporal authorizer, built into the pinned server image, maps each client certificate to the namespaces, calls and task queues it may use; only orchestrator workers may schedule on `kroker-eval` and `kroker-hidden`. Bucket policies and networks keep sandboxes out of `lab-cases` and `lab-hidden`.
  - Files: `deploy/temporal/authorizer/`, `docker-compose.prod.yml`, `deploy/rustfs/policies/`, `tests/platform/test_system_zone_closed.py`
  - After: T113, T203
  - Verify: `pytest -m docker tests/platform/test_system_zone_closed.py -q`
- [x] T221 [BE] [US1] **Every sandbox activity re-makes what it needs from `origin`** (FR-PLT-021, FR-PLT-033; ADR-29 "no activity needs a particular worker"): no sandbox-class activity assumes the host that ran the one before it. The integration and task branches are pushed at each step that moves them and fetched on demand, and a missing clone, worktree or branch is re-made: `setup_integration_branch`, `create_worktree`, the QA and measure activities, `merge_into_integration` and `open_pull_request` each work on a host B that has never seen the run. A branch that moved on `origin` is never overwritten blindly. Under `prod` and `idp` a repository without an `origin` is a non-retryable error (as T210's checkpoint); `dev` is unchanged. No shared volume and no host affinity. Workflow histories recorded before the change still replay. (Ruled 2026-12-29: option 1 of the T217 card.)
  - As landed (ruled option A, 2026-12-30): each sandbox host keeps its own base clone at the run's `repo_path`; the origin URL recorded at setup and a checkout source on the activity inputs re-make the rest. Crew turns, assessment, triage and deploy activities are not re-made; coverage files do not travel.
  - Files: `src/sdlc/vcs/`, `src/sdlc/stages/{code,qa,merge}/activities.py`, `src/sdlc/sandbox/checkpoint.py`, `docs/operations/worker-pools.md`, `tests/platform/test_stateless_activities.py`
  - After: T210, T211, T215
  - Verify: `pytest tests/platform/test_stateless_activities.py tests/platform/test_restart_same_id.py tests/qa tests/test_vcs_activities.py tests/replay -q`
- [x] T217 [BE] [US1] **Harness workers on two hosts** (FR-PLT-033; AS-PLT-02, AS-PLT-03): an overlay that adds a second sandbox host with its own cap and no other configuration; five runs spread over both; losing one host loses no run.
  - As landed (2026-12-30): proven with five probe runs of the git activities on the `prod` stack, one host killed mid-way. Not proven here: a host lost in the middle of a coding turn (there is no token-free harness); T210's tests are what cover AS-PLT-02's resume. The first prod host also got a default cap of 2.
  - Files: `docker-compose.hosts.yml`, `docs/operations/worker-pools.md`, `tests/platform/test_two_hosts.py`
  - After: T210, T215, T221
  - Verify: `pytest -m docker tests/platform/test_two_hosts.py -q`
- [ ] T218 [BE] [US1] **Stage exit**: the whole sandbox and platform tier green on the `prod` stack.
  - Files: `tests/platform/test_exit_be2.py`
  - After: T201–T217, T220, T221
  - Verify: `pytest -m docker tests/platform tests/sandbox -q && sv`
- [ ] T219 [BE] [US1] **Re-run P5's tidy-up demonstration** (AS-PLT-10; paid, announced first) on a repository without a GitHub origin; record run ids and the before/after delta in `.specify/specs/027-p7-console/verification.md`.
  - Files: `.specify/specs/027-p7-console/verification.md`
  - After: T212, T218
  - Verify: `grep -q "AS-PLT-10" .specify/specs/027-p7-console/verification.md`

**Checkpoint BE-2**: BE-6 may start once BE-4 is also closed.

---

## Stage BE-3 — Engine quality (Q1–Q3)

Each item changes how Kroker trusts a result, so each is single-track work with its own spec, gates and branch
(`028-calibration-cold-start`, `029-collector-verdict`, `030-memory-benefit`). The tasks here hold the deadlines.

- [ ] T301 [P] [BE] [US1] **Q1 spec** for the calibration cold start: choose between a seed path, a burn-in rule and the documented status quo (card `2026-11-21-calibration-cold-start-deadlock`). The owner approves it at gate 1.
  - Files: `.specify/specs/028-calibration-cold-start/spec.md`
  - After: T118
  - Verify: `grep -qE '^Gate 1 approved: .+' .specify/specs/028-calibration-cold-start/spec.md`
- [ ] T302 [BE] [US1] **Q1 built**: from an empty ledger a SOFT gate can earn its first automatic approval by the approved rule, and an unearned one still asks. **Closes before any BE-5 task starts.**
  - Files: `src/sdlc/calibration/{decision,verdict,labels,store}.py`, `src/sdlc/stages/retro/step.py`, `tests/calibration/test_cold_start.py`
  - After: T107, T301
  - Verify: `pytest tests/calibration tests/test_soft_gate_auto_approval.py tests/test_calibration_run.py -q && pytest tests/replay -m "temporal or not temporal" -q`
- [ ] T303 [P] [BE] [US1] **Q2 spec**: the tests verdict comes from the contract test's own exit, and probes are diagnostics (card `2026-11-19-validator-artifacts-mask-green-tests`).
  - Files: `.specify/specs/029-collector-verdict/spec.md`
  - After: T118
  - Verify: `grep -qE '^Gate 1 approved: .+' .specify/specs/029-collector-verdict/spec.md`
- [ ] T304 [BE] [US1] **Q2 built**, failing first on the five recorded shapes. **Closes before T522 closes BE-5, and before T617.**
  - Files: `src/sdlc/stages/qa/activities.py`, `src/sdlc/toolchain/`, `tests/qa/test_collector_verdict.py`, `tests/qa/fixtures/`
  - After: T303
  - Verify: `pytest tests/qa tests/test_toolchain_junit.py tests/test_toolchain_scoped_contract.py -q`
- [ ] T305 [P] [BE] [US4] **Q3 spec and instrument**: a questions-per-run series with its on/off companion in the rollup of P3's SC-4 (`docs/roadmap/console.md`, not this spec's SC-004) (card `2026-11-21-sc4-proxy-immobility`), and the measurement plan.
  - Files: `.specify/specs/030-memory-benefit/`, `src/sdlc/benchmarks/sc_rollup.py`, `tests/test_benchmark_sc4_series.py`
  - After: T118
  - Verify: `pytest tests/test_benchmark_sc4_series.py tests/test_benchmark_sc_rollup.py -q`
- [ ] T306 [BE] [US4] **Q3 measured** (paid, announced first): the on/off result and its limits recorded, whatever it shows. **Closes before the Recall screen is integrated in phase 4.**
  - Files: `.specify/specs/030-memory-benefit/verification.md`
  - After: T305
  - Verify: `test -s .specify/specs/030-memory-benefit/verification.md`

---

## Stage BE-4 — API services (M0, M1)

**Goal**: the two services stand on the frozen contract, and every caller is somebody. **Independent test**: every implemented
operation refuses an anonymous caller, obeys the permission oracle, and answers as the contract says.

- [x] T424 [BE] [US1] **Land the signed parts of CR-P3-02**: edit the documents, regenerate both clients and the mocks, add the version entry, and note the JWKS read in ADR-30. A part still undecided blocks only the task that names it.
  - Files: `api/ingest/openapi.yaml`, `api/data-plane/`, `api/control-plane/`, `api/examples/`, `api/CONVENTIONS.md`, `api/CHANGELOG.md`, `docs/adr.md`, `src/sdlc/contracts/published.py`, `src/kroker_api/`, `interfaces/dashboard/frontend/src/api/generated/`, `tests/contracts/`, `docs/data-model/{roles.sql,zones.md}` (only if part (f) grants a write)
  - After: T118, T119
  - Verify: `cc && pytest tests/contracts -q && pytest tests/data_model -q`
- [x] T401 [BE] [US1] **`kroker_server` skeleton**: Django and `django-modern-rest==0.17.0`, pinned exactly in a `server` extra that `dev` includes, so CI's install line stays as it is; settings for `dev`, `prod` and `idp`; controllers bound to the generated DTOs of `kroker_api`; response validation on in dev and tests. Enable the staged import contract in the same commit (gate2-signoff §2 item 1): uncomment `control-plane-does-not-import-content-modules` and add `kroker_server` to `root_packages`, since `test_h05` fails as soon as the package exists. Every route outside the contract is in one allowlist: the two probes, GET only, no detail in the body.
  - Files: `src/kroker_server/{__init__,asgi,urls,probes}.py`, `src/kroker_server/settings/`, `src/kroker_server/AGENTS.md`, `pyproject.toml`, `uv.lock`, `Dockerfile` (target `server`), `docker-compose.prod.yml`, `tests/kroker_server/test_skeleton.py`, `.importlinter`, `tests/contracts/test_import_boundaries.py`
  - After: T118, T424
  - Verify: `uv sync --frozen --extra dev && pytest tests/kroker_server/test_skeleton.py -q && lint-imports && pytest tests/contracts/test_import_boundaries.py -q`
- [x] T402 [BE] [US1] **Two more import contracts**: `sdlc` imports neither Django nor any `kroker_*` service, and `kroker_gateway` never imports `kroker_server`. `sdlc.activities` joins the engine contract only if that package is ever created (`test_h17`).
  - Files: `.importlinter`, `tests/contracts/test_import_boundaries.py`
  - After: T403
  - Verify: `lint-imports && pytest tests/contracts/test_import_boundaries.py -q`
- [x] T403 [BE] [US1] **`kroker_gateway` skeleton**: the same pinned library without models, stateless, with its own settings, image and probes; problem documents and `ETag` handling of its own. It reads the stores through a login in the `kroker_gateway` role; a second login, in the `kroker_secrets` role, is held by the secret route's module alone (T421).
  - Files: `src/kroker_gateway/{__init__,asgi,urls,settings,probes,http}.py`, `src/kroker_gateway/AGENTS.md`, `Dockerfile` (target `gateway`), `docker-compose.prod.yml`, `tests/kroker_gateway/test_gateway_skeleton.py`
  - After: T401
  - Verify: `pytest tests/kroker_gateway/test_gateway_skeleton.py -q && lint-imports`
- [x] T404 [BE] [US1] **Emitted documents and the ratchet** (gate2-signoff §2 item 4): each server emits its OpenAPI document; `diff_emitted.py` gains an option that leaves out the operations of `pending_operations.yaml`, and brings the emitted document to the bundle's form before comparing. A test fails if an implemented operation is still listed or if the list grows against `main`.
  - Files: `scripts/contracts/diff_emitted.py`, `tests/conformance/{test_emitted.py,test_pending.py,pending_operations.yaml}`, `tests/contracts/test_diff_emitted.py`
  - After: T401, T403
  - Verify: `pytest tests/conformance tests/contracts/test_diff_emitted.py -q`
- [x] T425 [BE] [US1] **Conformance in one command**: `check_conformance.py` runs T404's comparison and schemathesis against the running services, without the pending operations; `--emit <dir>` writes the three documents; `--live <url>` targets a running stack with a minted credential per plane and the stack's own CA. New CI job `conformance`; its gate in `verify.py` follows `contracts`.
  - Files: `scripts/check_conformance.py`, `tests/schemathesis/test_schemathesis.py`, `scripts/verify.py`, `.github/workflows/ci.yml`, `tests/test_verify.py`, `tests/conformance/test_check_conformance.py`
  - After: T404
  - Verify: `python scripts/check_conformance.py && pytest tests/conformance/test_check_conformance.py tests/test_verify.py -q`
- [x] T405 [BE] [US1] **Control-store models**: unmanaged Django models for every table of `control.sql`; a test introspects the migrated database and finds no difference. Every query goes through a manager that requires the company and the caller's projects (FR-X-006, FR-PLT-016).
  - Files: `src/kroker_server/db/{__init__,scoping}.py`, `src/kroker_server/db/models.py` (idempotency key), `src/kroker_server/apps/{identity,projects,chat,factory,decisions,automations,connections,agent_access,capabilities,audit,events,ingest}/models.py`, `tests/kroker_server/test_models_match_ddl.py`, `tests/kroker_server/test_scoping.py`
  - After: T104, T401
  - Verify: `pytest tests/kroker_server/test_scoping.py -q && pytest -m docker tests/kroker_server/test_models_match_ddl.py -q`
- [x] T406 [P] [BE] [US1] **Shared HTTP behaviour**: problem documents with the registered codes, cursor paging, `ETag` and `If-Match` (412 `stale_if_match`), `Idempotency-Key` (same body → same answer, other body → `idempotency_mismatch`).
  - Files: `src/kroker_server/http/{problems,paging,etag,idempotency}.py`, `tests/kroker_server/test_http_behaviour.py`
  - After: T405, T425
  - Verify: `pytest tests/kroker_server/test_http_behaviour.py -q`
- [x] T427 [BE] [US1] **The emitted document is contract-exact from generated metadata** (R-07, ADR-27; ruled 2026-12-30, option A): a server's emitted OpenAPI equals its contract with no relaxing of `diff_emitted.py`, no operation dropped from the comparison, no `api/**` read at runtime and nothing hand-annotated per operation. Codegen commits into `kroker_api` the contract-derived component schemas and the per-operation metadata (`operationId`, tags, summary, description, `x-kroker-*`, security, parameters, request body, response descriptions, examples, headers and media types), drift-checked by `cc`; the emitted document takes its paths, methods, statuses and bound DTO names from the routes, and its text and schemas from that metadata. So **the emitted diff proves routes, statuses and bindings; a generic DTO-against-schema test proves shape** (every DTO's fields, required list and nullability match its component). The same test closes the optional-to-nullable defect of the generated DTOs: an optional non-null field neither accepts nor sends an explicit `null`. Proven on `identity_logoutSession` first.
  - Files: `scripts/contracts/codegen_python.py`, `scripts/contracts/codegen.py`, `src/kroker_api/`, `src/kroker_server/`, `src/kroker_gateway/`, `tests/contracts/test_codegen_metadata.py`, `tests/conformance/test_emitted_exact.py`
  - After: T404, T405, T406
  - Verify: `cc && pytest tests/contracts/test_codegen_metadata.py tests/conformance/test_emitted_exact.py -q`
- [x] T407 [BE] [US1] **Sign-in**: OIDC code flow with PKCE, session, logout, the one-time Owner link, CSRF on every unsafe method, and the development person in `dev` only. Test(BE) row: no token reaches page scripts, and a write without the CSRF header is refused (FR-ID-001). Keycloak in the optional `idp` profile.
  - Part 1 (logic and tests, no routes) landed in 6083c2b0. The `identity_bootstrapOwner` route, its removal from the pending list and its conformance are blocked by the signature of CR-P3-04 alone.
  - Part 2 (2026-12-30): the `startLogin`, `completeLogin` and `logoutSession` routes. A refused code exchange is now 400 `validation_failed`, as the contract lists it (part 1 answered 403). Still open besides the bootstrap: the Keycloak `idp` profile (`deploy/idp/`, compose).
  - Part 3 (2026-12-31, CR-P3-04 applied): `bootstrapOwner`, `python -m kroker_server.bootstrap_link` and `install.sh` showing the link. Not built, and an owner decision (card `2026-12-31-idp-profile-and-bootstrap-page`): the Keycloak `idp` profile. The console has no `/bootstrap` page yet.
  - Decision (2026-12-31, card `2026-12-31-idp-profile-and-bootstrap-page`): `/bootstrap` is built on the FE track now; the Keycloak `idp` profile is a separate BE task; a bootstrap link is one-time, lives 24 hours, and a new link cancels the old one. The current code has no expiry and leaves old links; that is separate follow-up work.
  - Operations: `identity_startLogin`, `identity_completeLogin`, `identity_logoutSession`, `identity_bootstrapOwner`
  - Files: `src/kroker_server/apps/identity/{auth,services,api}.py`, `docker-compose.prod.yml`, `deploy/idp/`, `tests/kroker_server/identity/test_sign_in.py`
  - After: T406, T427
  - Verify: `pytest tests/kroker_server/identity/test_sign_in.py -q && python scripts/check_conformance.py`
- [x] T408 [BE] [US1] **Permissions**: `ROLE_PERMISSIONS` tested equal to `api/permissions.yaml`: 37 permissions, 4 pseudo-permissions, 7 roles (FR-ID-031, gate2-signoff §2 item 2). One guard reads each operation's declared permission; a role change takes effect on the next request; `not_a_person` and `automation_context` refusals.
  - Files: `src/kroker_server/apps/identity/permissions.py`, `src/kroker_server/http/guard.py`, `tests/kroker_server/identity/test_permissions_equal_oracle.py`, `tests/kroker_server/identity/test_guard.py`
  - After: T407
  - Verify: `pytest tests/kroker_server/identity/test_permissions_equal_oracle.py tests/kroker_server/identity/test_guard.py -q`
- [x] T409 [BE] [US1] **Principals and the audit log** (FR-ID-070, FR-ID-072): three principal kinds; every write records principal, channel and policy diff in the same transaction; the table accepts inserts only.
  - As landed (2026-12-30): `audit.services.record` is the one writer and refuses to run outside a transaction; the company Owner reads the whole log, rows with no project included, with no project membership. `patBearer` callers get 401 until T410.
  - Operations: `audit_listEntries`
  - Files: `src/kroker_server/apps/audit/{services,api}.py`, `src/kroker_server/apps/identity/principals.py`, `tests/kroker_server/audit/`
  - After: T408
  - Verify: `pytest tests/kroker_server/audit -q && python scripts/check_conformance.py`
- [x] T410 [BE] [US1] **Me, preferences, personal access tokens**: hashed, scoped to projects, expiring, decision scope off by default. Test(BE) row: theme and pins persist across two sessions (FR-ID-050).
  - Part 1 (2026-12-30): `identity_getMe` and `identity_updatePreferences`. The three PAT operations and bearer sign-in wait on CR-P3-07 (the `pat` table has no `name` or `created_at`). The preferences' ETag is of their content, so a write that changes nothing leaves it as it was.
  - Part 2 (2026-12-31, CR-P3-07 applied): the three token operations and bearer sign-in. A token acts within its project scope and never holds the company-wide Owner row; it may not create tokens; a repeated create re-issues the secret. `GET /me/pats` has no cursor in the contract, so it answers all tokens. AS-ID-13 is proven at the guard until a decision route exists.
  - Operations: `identity_getMe`, `identity_updatePreferences`, `identity_listPats`, `identity_createPat`, `identity_revokePat`
  - Files: `src/kroker_server/apps/identity/{pats,preferences,api}.py`, `tests/kroker_server/identity/test_me_and_pats.py`
  - After: T409
  - Verify: `pytest tests/kroker_server/identity/test_me_and_pats.py -q && python scripts/check_conformance.py`
- [x] T411 [BE] [US1] **Gateway token and gateway authentication**: a 10-minute token with the R-19 claims, signed with a rotating key; the gateway reads the key set through the JWKS lookup of T418 and checks each operation's permission against the claims. Test(BE) row: an expired token is refused (FR-PLT-004).
  - As landed (2026-12-30): the gateway verifies against the key set read through ingest and checks the data-plane rule; it has no route yet (T420, T421, T426). Its prod environment (`KROKER_INGEST_URL`, `KROKER_INGEST_TOKEN`) is not wired: with the server's, before T423.
  - Operations: `identity_mintGatewayToken`
  - Files: `src/kroker_server/apps/identity/gateway_tokens.py`, `src/kroker_gateway/auth.py`, `tests/kroker_server/identity/test_gateway_token.py`, `tests/kroker_gateway/test_auth.py`
  - After: T403, T410, T418
  - Verify: `pytest tests/kroker_server/identity/test_gateway_token.py tests/kroker_gateway/test_auth.py -q && python scripts/check_conformance.py`
- [x] T412 [P] [BE] [US1] **Company, projects, people, members, invites**: one role per person per project; only an Owner grants Owner; the last Owner stays.
  - Part 1 (2026-12-30): company, people, members, invite and remove, project list and read (default settings, by ruling), and invites becoming memberships at a verified sign-in. `createProject` and `updateProject` wait on CR-P3-08, `changeMemberRole` on CR-P3-09. The company Owner also reads the company, its people and its projects without a project row.
  - Part 2 (2026-12-31, CR-P3-08 applied): `createProject` and `updateProject`; settings are stored and served. Nothing in the engine reads them yet. A role refusal on update answers `scope_missing`, declared there by CR-P3-14.
  - Decision (2026-12-31): CR-P3-14 signed, option A — declare the 403 as `csrf_rejected | scope_missing`; applied (contract, codegen and the example; the server's answer is unchanged).
  - Part 3 (2026-12-31, CR-P3-09 applied): `changeMemberRole`. \"The last Owner stays\" is the last company Owner (FR-ID-013); a project's only Owner may be demoted or removed, since the company Owner can always manage its members.
  - Operations: every `projects_*` except the two on deciders
  - Files: `src/kroker_server/apps/projects/{services,api}.py`, `tests/kroker_server/projects/test_projects.py`
  - After: T409
  - Verify: `pytest tests/kroker_server/projects/test_projects.py -q && python scripts/check_conformance.py`
- [x] T413 [BE] [US1] **Who decides**: every decision kind maps to a role that holds the answer permission, never Viewer; changes are audited and apply to open decisions at once. Test(BE) row: a kind whose role nobody holds is flagged (FR-ID-023).
  - As landed (2026-12-30): both operations, with the policy diff audited. The flag of FR-ID-023 is a server function (`deciders.unheld_kinds`); no answer carries it (CR-P3-10). The company Owner reads any project's table but edits it only with a project role. A project that stored nothing shows the catalogue's defaults.
  - 2026-12-31: CR-P3-10 applied; the answers carry `held`, so the flag is on the wire.
  - Operations: `projects_getDeciders`, `projects_updateDeciders`
  - Files: `src/kroker_server/apps/projects/deciders.py`, `tests/kroker_server/projects/test_deciders.py`
  - After: T412
  - Verify: `pytest tests/kroker_server/projects/test_deciders.py -q && python scripts/check_conformance.py`
- [ ] T414 [P] [BE] [US1] **Capabilities, licence, plane health, extension points** (FR-ID-040…044): an offline check of the signed licence file; the registry that `ee/` plugs into, with the Community implementation of each point in core.
  - Part 1 (2026-12-30): `getCapabilities` (every install is Community) and `getPlaneHealth` (stale after 90 s). Open: `uploadLicense` (no licence file format, signature or vendor key is specified anywhere) and the extension-point registry with its Community implementations (FR-ID-044).
  - 2026-12-31: neither open item can be built from what the repo specifies (card `2026-12-31-t414-licence-and-extension-points`).
  - Decision (2026-12-31, same card): the licence is a JSON manifest plus a detached Ed25519 signature; the public key is embedded in the build (not configuration), overridable only in tests; do not create or request a private key. Keep only extension points with a core feature behind them; move each point with no core feature into the task that builds that feature.
  - Operations: every `capabilities_*`
  - Files: `src/kroker_server/apps/capabilities/{services,licence,api}.py`, `src/kroker_server/extensions.py`, `ee/README.md`, `tests/kroker_server/capabilities/`
  - After: T409
  - Verify: `pytest tests/kroker_server/capabilities -q && python scripts/check_core_without_ee.py && python scripts/check_conformance.py`
- [x] T415 [BE] [US1] **Engine start contract** (R-15): `GraphWorkflow` accepts `GraphStart` beside `GraphRunInput`; every workflow sets and updates the search attributes of `SEARCH_ATTRIBUTES`, patch-gated. Runs from before P7 carry no project and stay readable.
  - Files: `src/sdlc/graph/start.py`, `src/sdlc/workflows/{graph,run_host,models}.py`, `src/sdlc/observability/search_attributes.py`, `tests/graph_workflow/test_start_contract.py`
  - After: T118
  - Verify: `pytest -m "temporal or not temporal" tests/graph_workflow/test_start_contract.py tests/replay -q`
- [x] T416 [BE] [US1] **Engine decision contract**: workflows accept the `Decide` signal (principal, channel, decision version) beside `GateDecision`, answer through `AnswerResult`, keep a default gate deadline of at least 7 days (NFR-P7-01), and serve `PendingDecisions`. Old histories replay unchanged.
  - Files: `src/sdlc/workflows/{gates,question_host,run_host}.py`, `src/sdlc/pending.py`, `tests/graph_workflow/test_decide_contract.py`
  - After: T415
  - Verify: `pytest -m "temporal or not temporal" tests/graph_workflow/test_decide_contract.py tests/test_gate_host.py tests/replay -q`
- [x] T417 [BE] [US1] **`run_gateway`**, the only Temporal client of the control plane: start, signal, query, list and count. Test(BE) row: a start without a project is refused (FR-ID-016). A test finds no other Temporal client under `src/kroker_server/`.
  - As landed: a chain start is refused for a project with a bound repository, and no start carries `KrokerCompanyId`, until CR-P3-05 is signed.
  - Files: `src/kroker_server/run_gateway/{__init__,client,starts,signals,queries}.py`, `tests/kroker_server/test_run_gateway.py`
  - After: T401, T416
  - Verify: `pytest tests/kroker_server/test_run_gateway.py -q`
- [x] T418 [P] [BE] [US1] **Ingest service**: the plane token; hints stored with a sequence number and kept 24 hours; heartbeat; audit rows; the eight lookups: the six read from the control store, the JWKS read and the project refs read of CR-P3-02 (a) and (d).
  - Part 1 (2026-12-30): the three hint operations and seven of the eight lookups. `resolveSecretRef` waits on CR-P3-11 (no table records who set a secret or when). The signing keys are PEM files named by `KROKER_SIGNING_KEY_FILES`; with none, a process makes its own.
  - Part 2 (2026-12-31, CR-P3-11 applied): `resolveSecretRef` over the new `secret_ref` table; nothing writes it until T711 and T712.
  - Operations: every `hints_*` and `lookups_*`
  - Files: `src/kroker_server/apps/ingest/{auth,services,api}.py`, `tests/kroker_server/ingest/`
  - After: T409, T424
  - Verify: `pytest tests/kroker_server/ingest -q && python scripts/check_conformance.py`
- [ ] T419 [P] [BE] [US2] **Port the graph and compare routes** (parity): catalog, shipped, parse, serialize, validate, save, get, compare, interfaces, on the pure parts of `sdlc.graph`. The engine code they share moves out of `sdlc.dashboard` unchanged.
  - Blocked (2026-12-30) by CR-P3-12: the contracted shapes cannot carry the engine's graphs, and the shipped, catalog, compare and interfaces code reaches modules the server may not import.
  - Decision (2026-12-31): CR-P3-12 is **not signed**; T419 must not start.
  - Operations: `factory_getGraphCatalog`, `factory_listShippedGraphs`, `factory_parseGraph`, `factory_serializeGraph`, `factory_validateGraph`, `factory_saveGraph`, `factory_getGraph`, `factory_getCompare`, `factory_getInterfaces`
  - Files: `src/kroker_server/apps/factory/{graphs,api}.py`, `src/sdlc/graph/wire.py`, `src/sdlc/dashboard/{graph_wire,catalog_wire,compare_wire,interfaces_wire}.py` (re-exports until T521), `tests/kroker_server/factory/test_graph_routes.py`, `tests/test_graph_wire_validation_edge_cases.py` (imports the new module)
  - After: T409
  - Verify: `pytest tests/kroker_server/factory/test_graph_routes.py tests/test_dashboard_graph_wire.py tests/test_graph_wire_validation_edge_cases.py tests/test_dashboard_compare.py tests/test_dashboard_interfaces.py -q && python scripts/check_conformance.py`
- [x] T420 [P] [BE] [US1] **Port the board routes to the gateway** (parity), scoped to the token's projects, with person claims and patches as CR-P3-01 and CR-P3-02 settled them, and the gateway's own idempotency store.
  - As landed (2026-12-30): all seven operations. A task's column is derived from verdict, evidence and live claim; a person's claim holds a 20-minute lease (FR-SWM-007). Only runs whose project is a `prj_` id are visible. The gateway's prod env still needs the data DSN wired to these routes' ingest URL and token (with T423's wiring).
  - Operations: every `board_*`
  - Files: `src/kroker_gateway/{board,idempotency}.py`, `tests/kroker_gateway/test_board.py`, `tests/kroker_gateway/test_idempotency.py`
  - After: T106, T411
  - Verify: `pytest tests/kroker_gateway/test_board.py tests/kroker_gateway/test_idempotency.py -q && python scripts/check_conformance.py`
- [x] T426 [P] [BE] [US1] **Port the artifact routes to the gateway** (parity): list, detail and content, with the kinds of FR-RD-001.
  - As landed (2026-12-31, CR-P3-13 option 1): the three routes over the recorded metadata. Only gate-approved versions have a status line, so only Spec, Plan and an overridden Pull request are listed; the other chips are published and wait on CR-P3-15.
  - As landed (2027-01-01, CR-P3-15 serving): the gateway's rule is the decision time and the status line gains `published · ‹time›`, so every chip is listed once its publish records one; the engine stamps `decided_at` on a CURRENT publish that carries no approval (`PostgresBoard`), and the codebase map, research brief and run report render as Markdown (`RENDER_VERSION` 2). Only a version with no decision time stays unlisted.
  - Decisions (2026-12-31): CR-P3-15 signed, option A — all three edits ("published · ‹time›", spell `Codebase map`, declare 500 on both artifact reads); contract applied (schemas, examples, generated clients, and the gateway declares the 500 it answers). Gateway artifact store (card `2026-12-31-gateway-object-store-credential`): option A — new read-only RustFS user for the artifact bucket with its password required by `install.sh`; verify the `gateway` extra is in the image and test artifact body serving in prod.
  - As landed (2027-01-01, the credential card): the gateway's prod service reads the artifact bucket with its own read-only login (`kroker_gateway`, s3:GetObject there and nothing else) - the compose service names the workers' S3 settings plus `AWS_CA_BUNDLE`, starts after `rustfs-init`, and `install.sh` requires the gateway's object-store password like the workers' ones. The card's extra question resolved by verification, not addition: there is no `gateway` extra and none is needed - boto3 is a main dependency, so the image carries the S3 client. Body serving is proven against real RustFS in that configuration (`tests/kroker_gateway/test_artifacts_object_store.py`); a wrong password answers 500 `internal_error` naming no store.
  - Operations: every `artifacts_*`
  - Files: `src/kroker_gateway/artifacts.py`, `tests/kroker_gateway/test_artifacts.py`
  - After: T108, T411
  - Verify: `pytest tests/kroker_gateway/test_artifacts.py -q && python scripts/check_conformance.py`
- [x] T421 [P] [BE] [US3] **Secret write route**: the value goes to `SecretsBackend`; the gateway answers with metadata and a masked hint, and posts an audit row through `hints_postAudit`. The control plane's references are written by T711 and T712. The value appears in no answer, log or audit row (FR-CON-011).
  - As landed (2026-12-30): the audit row is posted before the value is stored, so no value is stored unaudited (a store failure can leave an entry for a write that did not happen). Needs `KROKER_DATA_DSN_SECRETS` and `KROKER_SECRETS_KEY` on the gateway: not yet wired in the prod compose.
  - Operations: `secrets_setSecret`
  - Files: `src/kroker_gateway/secrets.py`, `tests/kroker_gateway/test_secrets.py`
  - After: T213, T411, T418
  - Verify: `pytest tests/kroker_gateway/test_secrets.py -q && python scripts/check_conformance.py`
- [x] T422 [P] [BE] [US1] **Freeze today's 32 routes as a fixture**, with a test that the fixture equals what `parity.py` reads from the sources. `parity.py` still reads the sources until T521.
  - Files: `tests/contracts/fixtures/parity_routes.yaml`, `tests/contracts/test_parity_fixture.py`
  - After: T424
  - Verify: `pytest tests/contracts/test_parity_fixture.py tests/contracts/test_parity.py -q && cc --only parity`
- [ ] T423 [BE] [US1] **Stage exit** (M1): an anonymous caller gets 401 on every implemented operation that is not public; two people in different roles each see only their projects; a decision endpoint refuses an agent principal.
  - Written (2026-12-30), not ticked: the anonymous 401 sweep and the two-people isolation pass over what is implemented. No decision endpoint exists yet, so the agent refusal is proven at the guard only; and T407, T410, T412, T414, T418, T419, T426 are still open.
  - 2026-12-31: T407, T410, T412, T418 and T426 are done. Still not ticked: T414 (card `2026-12-31-t414-licence-and-extension-points`) and T419 (CR-P3-12) are open, and no decision endpoint exists.
  - Decision (2026-12-31): CR-P3-12 is **not signed**; T423 must not start.
  - Files: `tests/kroker_server/test_exit_be4.py`
  - After: T401–T422, T424–T426
  - Verify: `pytest tests/kroker_server tests/kroker_gateway tests/conformance -q && sv`

**Checkpoint BE-4**: BE-5 may start once T302 (Q1) is closed.

---

## Stage BE-5 — Product services (M4, M5)

**Goal**: the daily loop on the API. **Independent test**: a work item started from chat reaches merge, with every decision routed
by role and answered by a named person (exit part 1, against the API alone).

- [ ] T501 [BE] [US1] **Change request CR-P3-04: BE-5's `planned` queue rows** (the assistant turn, published messages, cards and proposals, Slack answers, task lock). Land it once signed.
  - Files: `.specify/specs/027-p7-console/change-requests/CR-P3-04.md`, `docs/data-model/queues.md`, `api/CHANGELOG.md`
  - After: T302, T423
  - Verify: `pytest tests/contracts/test_queue_map.py tests/contracts/test_queue_map_chaos.py -q && cc`
- [ ] T502 [BE] [US1] **Run read model** (ADR-31): lists, filters, counters and detail from Temporal visibility plus one query per opened run; no projection table; "unpriced" is never $0 (FR-WRK-001…008).
  - Operations: `work_listRuns`, `work_getRun`, `work_getRunCounters`, `work_getRunGraph`, `work_listRunDecisions`
  - Files: `src/kroker_server/apps/work/{read_model,api}.py`, `tests/kroker_server/work/test_read_model.py`
  - After: T417, T501
  - Verify: `pytest tests/kroker_server/work/test_read_model.py -q && python scripts/check_conformance.py`
- [ ] T503 [BE] [US1] **`publish_event`**: workflows send hints (ids only) on every change FR-RT-001 names, patch-gated; a failed hint never fails a run. The queue row moves from planned to live.
  - Files: `src/sdlc/ingest/activities.py`, `src/sdlc/workflows/{graph,gates,run_host}.py`, `src/sdlc/{pools,worker}.py`, `docs/data-model/queues.md`, `tests/graph_workflow/test_event_hints.py`
  - After: T214, T418, T501
  - Verify: `pytest tests/contracts/test_queue_map.py -q && pytest -m "temporal or not temporal" tests/graph_workflow/test_event_hints.py tests/replay -q`
- [ ] T504 [BE] [US1] **Event stream**: one SSE stream per tab over Postgres `NOTIFY`, resumed from the last sequence seen, filtered by project and by chat visibility (FR-RT-001…003); hints older than 24 hours are gone, so an older gap means a refetch (NFR-P7-11).
  - Operations: `events_streamHints`
  - Files: `src/kroker_server/apps/events/{stream,api}.py`, `tests/kroker_server/events/`
  - After: T503
  - Verify: `pytest tests/kroker_server/events -q && pytest -m docker tests/kroker_server/events -q && python scripts/check_conformance.py`
- [ ] T505 [BE] [US1] **Decision reads**: For me, all and closed tabs; the facts per kind; agent text marked as agent zone. Test(BE) row: the badge equals the For me count (FR-DEC-031).
  - Operations: `decisions_listDecisions`, `decisions_getDecision`
  - Files: `src/kroker_server/apps/decisions/{read,facts,api}.py`, `tests/kroker_server/decisions/test_reads.py`
  - After: T413, T502
  - Verify: `pytest tests/kroker_server/decisions/test_reads.py -q && python scripts/check_conformance.py`
- [ ] T506 [BE] [US1] **Answering**: persons only, the mapped role only, first answer wins in the workflow, the late answer names the winner. Test(BE) row: a stale version gives 409 `decision_stale` (FR-DEC-007). The answer records person, channel, version and role.
  - Operations: `decisions_answerDecision`
  - Files: `src/kroker_server/apps/decisions/answer.py`, `tests/kroker_server/decisions/test_answer.py`, `tests/graph_workflow/test_first_answer_wins.py`
  - After: T505
  - Verify: `pytest tests/kroker_server/decisions/test_answer.py -q && pytest -m "temporal or not temporal" tests/graph_workflow/test_first_answer_wins.py -q && python scripts/check_conformance.py`
- [ ] T507 [BE] [US1] **Routing edges and channels**: Test(BE) row: a decision whose role nobody holds stays open and alerts the Owner (FR-DEC-013). Unanswered tool escalations and risky actions end as deny (FR-DEC-009). Notices go to bound channels; a Slack answer arrives over Slack's outbound socket, so no inbound route is needed, and counts only when its sender maps to a member by email.
  - Files: `src/kroker_server/apps/decisions/routing.py`, `src/sdlc/notify/{notifiers,routes,slack_socket}.py`, `policy/notifications.yaml`, `tests/kroker_server/decisions/test_routing.py`, `tests/test_notify_slack_socket.py`
  - After: T506
  - Verify: `pytest tests/kroker_server/decisions/test_routing.py tests/test_notify_slack_socket.py tests/test_notify_notifiers.py -q`
- [ ] T508 [BE] [US1] **Starting, steering, cancelling**: one start operation for chain and swarm (a swarm start is refused as not yet available until T614); idempotent; re-run link; limits, mode and the gate tiles read from the pipeline (FR-WRK-010…015). Steer lands at the next tool boundary and waits while an escalation is open (FR-RUN-011).
  - Operations: `work_startRun`, `work_steerRun`, `work_cancelRun`
  - Files: `src/kroker_server/apps/work/{start,control,api}.py`, `src/sdlc/workflows/run_host.py`, `tests/kroker_server/work/test_start_steer_cancel.py`, `tests/graph_workflow/test_steer.py`
  - After: T502, T503
  - Verify: `pytest tests/kroker_server/work/test_start_steer_cancel.py -q && pytest -m "temporal or not temporal" tests/graph_workflow/test_steer.py tests/replay -q && python scripts/check_conformance.py`
- [ ] T509 [P] [BE] [US1] **Live session** (E-100): sandbox workers append scrubbed session events to the data store; the gateway tails them over SSE (FR-RUN-010).
  - Operations: `sessions_streamEvents`
  - Files: `src/sdlc/harness/session.py`, `src/kroker_gateway/sessions.py`, `tests/kroker_gateway/test_sessions.py`
  - After: T210, T411, T501
  - Verify: `pytest tests/kroker_gateway/test_sessions.py tests/test_session_capture.py -q && python scripts/check_conformance.py`
- [ ] T510 [P] [BE] [US1] **Pull to local, push back, release** (E-101): a lock with an expiry (default 8 hours), held by one person; push back runs the task's frozen tests, then review and QA; expiry returns the task (FR-RUN-020…022).
  - Operations: `work_pullTask`, `work_pushTask`, `work_releaseTask`
  - Files: `src/kroker_server/apps/work/pull.py`, `src/sdlc/workflows/task_host.py`, `src/sdlc/stages/code/step.py`, `tests/kroker_server/work/test_pull.py`, `tests/graph_workflow/test_pull_lock.py`
  - After: T508
  - Verify: `pytest tests/kroker_server/work/test_pull.py -q && pytest -m "temporal or not temporal" tests/graph_workflow/test_pull_lock.py tests/replay -q && python scripts/check_conformance.py`
- [ ] T511 [BE] [US1] **Published text**: messages, cards and proposals from the data plane. Test(BE) row: ingest refuses a message over 4,000 characters (FR-CHT-012); class-A detail is linked by reference. The engine's ingest client gains the three calls; the proposal call goes to `published_postProjectProposal` (the unscoped path is deprecated, CR-P3-02 c).
  - Operations: every `published_*`
  - Files: `src/kroker_server/apps/ingest/published.py`, `src/sdlc/ingest/activities.py`, `tests/kroker_server/ingest/test_published.py`, `src/sdlc/ingest/client.py`, `tests/platform/test_ingest_client.py`
  - After: T214, T418, T501, T503
  - Verify: `pytest tests/kroker_server/ingest/test_published.py tests/platform/test_ingest_client.py -q && python scripts/check_conformance.py`
- [ ] T512 [BE] [US1] **Chat service**: threads, messages, participants, private threads hidden from lists and counters; a card is confirmed once, as the person who confirms it, against that person's permissions (FR-CHT-001…011).
  - Operations: every `chat_*`
  - Files: `src/kroker_server/apps/chat/{services,cards,api}.py`, `tests/kroker_server/chat/`
  - After: T508, T511
  - Verify: `pytest tests/kroker_server/chat -q && python scripts/check_conformance.py`
- [ ] T513 [BE] [US1] **Assistant turn**: `AssistantTurnWorkflow` runs the model in the data plane with the project's keys; it reads project content and can only propose typed cards, never act (FR-CHT-007).
  - Files: `src/sdlc/workflows/assistant_turn.py`, `agents/assistant/`, `agents/registry.yaml`, `src/sdlc/worker.py`, `tests/assistant/test_turn.py`, `tests/assistant/test_only_proposes.py`
  - After: T512
  - Verify: `pytest -m "temporal or not temporal" tests/assistant -q && pytest tests/contracts/test_queue_map.py -q`
- [ ] T514 [BE] [US4] **Recall read**: which documents and gotchas each step recalled. Test(BE) row: Recall rows per run (FR-BRN-020). The answer claims no benefit; the screen waits for T306.
  - Operations: `memory_listRecall`
  - Files: `src/kroker_gateway/recall.py`, `src/sdlc/memory/activities.py`, `tests/kroker_gateway/test_recall.py`
  - After: T411, T501
  - Verify: `pytest tests/kroker_gateway/test_recall.py tests/test_recall_snapshot_artifact.py -q && python scripts/check_conformance.py`
- [ ] T515 [P] [BE] [US1] **Metrics**, computed from the run read model with the definitions of FR-RD-011; chain vs swarm answers an empty swarm side until T621.
  - Operations: every `metrics_*`
  - Files: `src/kroker_server/apps/metrics/{kpis,api}.py`, `tests/kroker_server/metrics/`
  - After: T502
  - Verify: `pytest tests/kroker_server/metrics -q && python scripts/check_conformance.py`
- [ ] T516 [P] [BE] [US2] **Proposals**: list, read and dismiss; the retro pass publishes one change per proposal, with Now, Proposed and Why (FR-DEC-040…042, 045). Measure and apply arrive with T710.
  - Operations: `decisions_listProposals`, `decisions_getProposal`, `decisions_dismissProposal`
  - Files: `src/kroker_server/apps/decisions/proposals.py`, `src/sdlc/stages/retro/step.py`, `tests/kroker_server/decisions/test_proposals.py`
  - After: T505, T511
  - Verify: `pytest tests/kroker_server/decisions/test_proposals.py tests/retro -q && pytest tests/replay -m "temporal or not temporal" -q && python scripts/check_conformance.py`
- [ ] T517 [BE] [US1] **CLI on the API** (FR-CLI-001): start, list, show, answer, steer, cancel, benchmark start and score, each with a personal access token. Test(BE) row: a benchmark started from the CLI is audited with the person and runs as the Kroker principal (FR-CLI-003). Four internal tools keep reaching the engine directly as the Kroker principal: `tests/replay/`, `src/sdlc/doctor/`, `src/sdlc/benchmarks/corpus.py` with the record tooling, and `scripts/aggregate_benchmarks.py`.
  - Operations: `factory_startBenchmark`, `factory_scoreBenchmark`
  - Files: `src/sdlc/cli.py`, `src/sdlc/cli_api.py`, `src/kroker_server/apps/factory/benchmarks.py`, `tests/test_cli_api.py`, `tests/kroker_server/factory/test_benchmark_audit.py`
  - After: T506, T508
  - Verify: `pytest tests/test_cli_api.py tests/kroker_server/factory/test_benchmark_audit.py -q && python scripts/check_conformance.py`
- [ ] T518 [BE] [US1] **Operator MCP on the API**: the Rust server keeps its verbs and calls the API with a personal access token. Test(BE) row: every MCP verb calls the API client (FR-CLI-002). The rules of `interfaces/mcp/AGENTS.md` that name Python as the owner of the verbs and of the bridge protocol are rewritten for the API. The Python bridge is no longer called; T521 deletes it.
  - Files: `interfaces/mcp/src/{bridge,server,main}.rs`, `interfaces/mcp/{Cargo.toml,Cargo.lock,AGENTS.md,README.md,client-config.example.json}`, `interfaces/mcp/tests/{server.rs,progress.rs,common/mod.rs,fixtures/fake_bridge.py}`, `scripts/check_mcp.py`, `tests/mcp_fake_api.py`, `tests/test_operator_mcp_parity.py`
  - After: T506, T508, T510, T512
  - Verify: `python scripts/check_mcp.py`
- [ ] T519 [BE] [US1] **All 32 parity routes answered by the new services**: one test per route drives the new operation with the recorded input of the old one and compares what both say.
  - Files: `tests/conformance/test_parity_live.py`
  - After: T419, T420, T422, T426, T502, T504, T506, T508, T512
  - Verify: `pytest tests/conformance/test_parity_live.py -q`
- [ ] T520 [BE] [US1] **Amend the delivery plan for the moved deletion**: `p7-delivery.md` §4.1 places "deletion of FastAPI" in BE-4, while `/chat`, runs, decisions and events are ported only in BE-5. Once the owner approves at the user gate of this file, and naming that approval in the commit message, move those words to the BE-5 row and note that the old SPA has no server between T521 and phase 4.
  - Files: `docs/roadmap/p7-delivery.md`
  - After: T501
  - Verify: `grep -qE '^\| BE-5 .*FastAPI' docs/roadmap/p7-delivery.md`
- [ ] T521 [BE] [US1] **Delete FastAPI** (FR-PAR-001): the dashboard, board and chat HTTP apps, the fleet poller, the operator bridge, their entrypoint, tests and dependencies; `parity.py` reads the fixture of T422 instead of the sources. Each deleted test is first matched to the new test that covers the same behaviour; three others move to the API and MCP surfaces and keep their engine assertions, the `--thaw-tests` guard above all. The `sdlc` import contract now also forbids FastAPI, Starlette and uvicorn.
  - Files: `src/sdlc/dashboard/`, `src/sdlc/board/api.py`, `src/sdlc/operator/`, `interfaces/dashboard/api/`, `scripts/contracts/parity.py`, `scripts/dump_{dashboard,read,graph}_fixtures.py`, `scripts/verify.py`, `.importlinter`, `pyproject.toml`, `uv.lock`, `README.md`, `ARCHITECTURE.md`, `AGENTS.md`, `tests/contracts/{test_parity,test_data_plane,test_data_plane_chaos,test_import_boundaries}.py`, `tests/architecture/test_no_fastapi.py`, `tests/graph_workflow/test_cutover_wiring.py`, `tests/test_actor_channel.py`, `tests/test_thaw_plumbing.py`; deleted with their subjects: `tests/test_dashboard_*.py`, `tests/test_operator_*.py` (all but the MCP parity test), `tests/test_board_api_*.py`, `tests/test_chat_mount.py`, `tests/operator_fakes.py`, `tests/mcp_fake_bridge.py`
  - After: T517, T518, T519, T520
  - Verify: `pytest tests/architecture/test_no_fastapi.py tests/contracts/test_parity.py tests/contracts/test_data_plane.py tests/contracts/test_data_plane_chaos.py tests/test_verify.py -q && lint-imports && pytest -q && cc`
- [ ] T522 [BE] [US1] **Stage exit** (exit part 1, API side): a work item started from a chat card reaches merge on recorded fixtures; each decision reaches only its role; the first answer wins between the Inbox and Slack.
  - Files: `tests/platform/test_exit_be5.py`
  - After: T304, T501–T521
  - Verify: `pytest -m docker tests/platform/test_exit_be5.py -q && sv`

**Checkpoint BE-5**: BE-7's pipeline half may start.

---

## Stage BE-6 — Agent layer (M6, M7)

**Goal**: agents act only through the gateway, share one Brain, and work as a swarm that Kroker judges. **Independent test**: a
swarm with an internal roster and one external session reaches the merge gate with every criterion verified by Kroker or a person
(exit part 4, against the API and gateways alone).

- [ ] T601 [BE] [US4] **Change request CR-P3-05: BE-6's `planned` queue rows** (Brain screening and ingestion, swarm verification, claim and verdict writes, session revoke). Land it once signed.
  - Files: `.specify/specs/027-p7-console/change-requests/CR-P3-05.md`, `docs/data-model/queues.md`, `api/CHANGELOG.md`
  - After: T218, T423
  - Verify: `pytest tests/contracts/test_queue_map.py tests/contracts/test_queue_map_chaos.py -q && cc`
- [ ] T602 [BE] [US4] **`kroker-llm`, `kroker-memory` and `kroker-repo-read` as separately served queues**: rate limits per provider, one memory worker beside the Postgres-backed Hindsight of T113, a repo-read worker with read-only git and no other credential.
  - Files: `src/sdlc/{pools,worker}.py`, `docker-compose.prod.yml`, `docs/operations/worker-pools.md`, `tests/platform/test_agent_queues.py`
  - After: T220, T601
  - Verify: `pytest tests/platform/test_agent_queues.py tests/contracts/test_pools_equal_queue_map.py -q`
- [ ] T603 [BE] [US4] **Agent connections**: connect instructions per client, a locked role, on-behalf-of, declared model family, revoke.
  - Operations: `agentAccess_listConnections`, `agentAccess_createConnection`, `agentAccess_getConnection`, `agentAccess_revokeConnection`
  - Files: `src/kroker_server/apps/agent_access/{connections,api}.py`, `tests/kroker_server/agent_access/test_connections.py`
  - After: T601
  - Verify: `pytest tests/kroker_server/agent_access/test_connections.py -q && python scripts/check_conformance.py`
- [ ] T623 [BE] [US4] **Quota settings and Brain-space settings**: the defaults of FR-GW-020; the role × space matrix with its protected spaces.
  - Operations: `agentAccess_getQuotas`, `agentAccess_updateQuotas`, `agentAccess_listBrainSpaces`, `agentAccess_getBrainSpace`, `agentAccess_updateBrainSpace`
  - Files: `src/kroker_server/apps/agent_access/{quotas,brain_spaces,api}.py`, `tests/kroker_server/agent_access/test_settings.py`
  - After: T603
  - Verify: `pytest tests/kroker_server/agent_access/test_settings.py -q && python scripts/check_conformance.py`
- [ ] T604 [BE] [US4] **Agent gateway core** `src/kroker_agent_gateway/` on the MCP Python SDK: session tokens, role lock and the role → tool table read from `api/agent-gateway/roles.yaml`. Revocation, role and the on-behalf-of's rights are checked on every call (FR-GW-001…006). A test proves that no tool declares or reaches the system zone.
  - Files: `src/kroker_agent_gateway/{__init__,server,sessions,guard}.py`, `src/kroker_agent_gateway/tools/__init__.py`, `src/kroker_agent_gateway/AGENTS.md`, `.importlinter`, `pyproject.toml`, `uv.lock`, `Dockerfile` (target `agent-gateway`), `docker-compose.prod.yml`, `tests/contracts/test_import_boundaries.py`, `tests/kroker_agent_gateway/{test_guard,test_tool_table}.py`
  - After: T215, T418, T602, T623
  - Verify: `pytest tests/kroker_agent_gateway -q && lint-imports && pytest tests/contracts/test_import_boundaries.py -q`
- [ ] T605 [BE] [US4] **Quotas that answer "wait"** (FR-GW-009, FR-GW-020): counters per session, experiment, swarm and project-day, reserved atomically; over quota the answer is `quota_wait` with a retry time, never an error.
  - Operations: `quotas_getUsage`
  - Files: `src/kroker_agent_gateway/quotas.py`, `src/kroker_gateway/quotas.py`, `tests/kroker_agent_gateway/test_quotas.py`, `tests/kroker_gateway/test_quotas.py`
  - After: T604
  - Verify: `pytest tests/kroker_agent_gateway/test_quotas.py tests/kroker_gateway/test_quotas.py -q && python scripts/check_conformance.py`
- [ ] T606 [P] [BE] [US4] **Brain store and service** `src/sdlc/brain/`, framework-free: spaces, versions, 3-way merge with two versions on conflict, single-edit and per-session revert, storage caps (FR-BRN-001, 002, 004, 010); history is never deleted, only compacted (NFR-P7-11). Test(BE) row: compaction keeps every version a run references (FR-BRN-011).
  - Files: `src/sdlc/brain/{__init__,models,store,merge,revert,compaction}.py`, `tests/brain/test_service.py`, `tests/brain/test_compaction.py`
  - After: T105, T601
  - Verify: `pytest tests/brain -q && pytest -m docker tests/brain -q`
- [ ] T607 [BE] [US4] **Injection screen and quarantine** (FR-BRN-006, R-25): `injection-rules.yaml` runs before a version is readable by any agent; a flagged version is quarantined until a person decides. The rule set's own passing and flagging examples are the test.
  - Files: `src/sdlc/brain/screen.py`, `tests/brain/test_injection_screen.py`
  - After: T606
  - Verify: `pytest tests/brain/test_injection_screen.py tests/contracts/test_injection_rules.py -q`
- [ ] T608 [BE] [US4] **Brain in the browser**: reads, edits, history, reverts, recent edits, quarantine. Test(BE) rows: a person's write is audited in the control plane (FR-BRN-003), and a person's revert writes a control-plane audit entry without class-A text (FR-ID-071).
  - Operations: every `brain_*` except `brain_requestRevert`
  - Files: `src/kroker_gateway/brain.py`, `tests/kroker_gateway/test_brain.py`
  - After: T411, T418, T607
  - Verify: `pytest tests/kroker_gateway/test_brain.py -q && python scripts/check_conformance.py`
- [ ] T609 [BE] [US4] **Protected-space revert** (R-14): a small workflow holds `brain.revert_protected`; only the Owner's answer performs the revert (FR-BRN-005).
  - Operations: `brain_requestRevert`
  - Files: `src/sdlc/workflows/brain_revert.py`, `src/kroker_gateway/brain.py`, `src/sdlc/worker.py`, `tests/brain/test_revert_request.py`
  - After: T506, T602, T608
  - Verify: `pytest -m "temporal or not temporal" tests/brain/test_revert_request.py -q && python scripts/check_conformance.py`
- [ ] T610 [P] [BE] [US4] **Brain to Hindsight** (P7-OQ-11: one bank per repository): ingestion scrubs secrets first. Test(BE) row: a run's recall snapshot is unchanged after a later Brain edit (FR-BRN-021).
  - Files: `src/sdlc/brain/ingest.py`, `src/sdlc/memory/{activities,scrub}.py`, `src/sdlc/workflows/memory_host.py`, `tests/brain/test_recall_snapshot.py`
  - After: T607
  - Verify: `pytest tests/brain/test_recall_snapshot.py tests/test_memory_scrub.py -q && pytest tests/replay -m "temporal or not temporal" -q`
- [ ] T611 [BE] [US4] **Brain tools**: `brain.read` (writes the read log) and `brain.write` (space permission, daily quota, screen).
  - Files: `src/kroker_agent_gateway/tools/brain.py`, `tests/kroker_agent_gateway/test_brain_tools.py`
  - After: T605, T607
  - Verify: `pytest tests/kroker_agent_gateway/test_brain_tools.py -q`
- [ ] T612 [BE] [US4] **Board tools**: `board.read`, `board.claim`, `board.release`, `board.evidence`, `board.create_task`. One live claim per task; the fencing value is checked on every later call (FR-GW-007).
  - Files: `src/kroker_agent_gateway/tools/board.py`, `tests/kroker_agent_gateway/test_board_tools.py`
  - After: T605
  - Verify: `pytest tests/kroker_agent_gateway/test_board_tools.py -q && pytest -m docker tests/kroker_agent_gateway/test_board_tools.py -q`
- [ ] T613 [BE] [US4] **Work tools**: `repo.write` (own branch only), `tests.run`, `sandbox.run`, `review.comment`, `metrics.read`, `activity.read`, `archive.read`. A risky action opens `agent.risky_action` and waits; no answer means deny (FR-GW-011).
  - Files: `src/kroker_agent_gateway/tools/{repo,execution,reads}.py`, `src/kroker_agent_gateway/risky.py`, `tests/kroker_agent_gateway/test_work_tools.py`
  - After: T506, T605
  - Verify: `pytest tests/kroker_agent_gateway/test_work_tools.py -q`
- [ ] T614 [BE] [US4] **`SwarmWorkflow` start**: goal, criteria, roster, bounds, shadow rosters; a roster whose builder family has no reviewer of another family is refused with `roster_family_uncovered`, when edited and again at start (FR-SWM-001…005). `kroker-orchestrator` serves workflows only.
  - Files: `src/sdlc/workflows/swarm/{__init__,workflow,roster,bounds}.py`, `src/kroker_server/apps/work/start.py`, `src/sdlc/worker.py`, `tests/swarm/test_start.py`
  - After: T508, T602
  - Verify: `pytest -m "temporal or not temporal" tests/swarm/test_start.py -q && python scripts/check_conformance.py`
- [ ] T615 [BE] [US4] **Claims, leases, revoke**: claims and evidence reach the workflow as signals; an expired lease returns the task; evidence posted in time holds it; revoke ends the session, its claims, its work and its push credential in one step (FR-SWM-006, 007, FR-GW-008).
  - Files: `src/sdlc/workflows/swarm/claims.py`, `src/kroker_agent_gateway/revoke.py`, `tests/swarm/test_claims.py`
  - After: T612, T614
  - Verify: `pytest -m "temporal or not temporal" tests/swarm/test_claims.py -q`
- [ ] T616 [BE] [US4] **Agent sessions**: `AgentSessionWorkflow` for internal roster members, continue-as-new included; external sessions use the same tools and quotas; steer lands at the next claim. Kroker's own harness sessions move behind the gateway (FR-GW-001, FR-SWM-018).
  - Files: `src/sdlc/workflows/swarm/session.py`, `src/sdlc/harness/base.py`, `src/sdlc/sandbox/environment.py`, `tests/swarm/test_sessions.py`
  - After: T611, T613, T615
  - Verify: `pytest -m "temporal or not temporal" tests/swarm/test_sessions.py tests/replay -q`
- [ ] T617 [BE] [US4] **Verification by Kroker**: copy the evidence commit to a ref Kroker controls; run the criterion's checks, taken from the base commit, in a fresh sandbox; write the verdict as the system. A diff that touches its own check, or no check that can decide, opens `swarm.checks_undecided` (FR-SWM-008…011).
  - Files: `src/sdlc/workflows/swarm/{verification,activities}.py`, `tests/swarm/test_verification.py`
  - After: T209, T304, T615
  - Verify: `pytest -m "temporal or not temporal" tests/swarm/test_verification.py -q && pytest -m docker tests/swarm/test_verification.py -q`
- [ ] T618 [BE] [US4] **Bounds and reservations** (FR-SWM-013…015). Test(BE) rows: a bound reached during a verification still writes that verdict (FR-SWM-014); concurrent dispatch never exceeds the budget cap (FR-SWM-015). Wall clock stops while only a person is awaited.
  - Files: `src/sdlc/workflows/swarm/bounds.py`, `tests/swarm/test_bounds.py`, `tests/swarm/test_budget_reservation.py`
  - After: T617
  - Verify: `pytest -m "temporal or not temporal" tests/swarm/test_bounds.py tests/swarm/test_budget_reservation.py -q`
- [ ] T619 [BE] [US4] **Brain causality** (FR-SWM-016, 017, FR-BRN-008): a rejection names the flagged version its session had read; reverting it reopens the rejected tasks and re-verifies those built on it, and the merge gate waits.
  - Files: `src/sdlc/workflows/swarm/causality.py`, `src/sdlc/brain/flags.py`, `tests/swarm/test_causality.py`
  - After: T608, T617
  - Verify: `pytest -m "temporal or not temporal" tests/swarm/test_causality.py -q`
- [ ] T620 [BE] [US4] **Combined verification and the merge gate** (FR-SWM-012): all criteria checked again on the integrated candidate, then the chain's own `gate.merge`. A shadow swarm never reaches it (FR-SWM-004).
  - Files: `src/sdlc/workflows/swarm/merge.py`, `tests/swarm/test_merge_gate.py`
  - After: T618, T619
  - Verify: `pytest -m "temporal or not temporal" tests/swarm/test_merge_gate.py -q`
- [ ] T621 [BE] [US4] **Swarm reads**: the swarm half of run lists, detail and counters (FR-SWM-037), the activity feed, the agents-online count, and chain vs swarm in metrics.
  - Operations: `swarm_listActivity`
  - Files: `src/kroker_gateway/swarm.py`, `src/kroker_server/apps/work/swarm.py`, `src/kroker_server/apps/metrics/kpis.py`, `tests/kroker_gateway/test_swarm.py`, `tests/kroker_server/work/test_swarm_reads.py`
  - After: T502, T515, T620
  - Verify: `pytest tests/kroker_gateway/test_swarm.py tests/kroker_server/work/test_swarm_reads.py -q && python scripts/check_conformance.py`
- [ ] T622 [BE] [US4] **Stage exit** (exit part 4, API side): one swarm with an internal roster and one external MCP session reaches the merge gate on recorded fixtures; chain replay and benchmark records are byte-identical to those before swarm mode (FR-SWM-020).
  - Files: `tests/platform/test_exit_be6.py`, `tests/replay/test_chain_unchanged_by_swarm.py`
  - After: T601–T621, T623
  - Verify: `pytest -m docker tests/platform/test_exit_be6.py -q && pytest tests/replay -m "temporal or not temporal" -q && sv`

**Checkpoint BE-6**: BE-7's Lab half may start.

---

## Stage BE-7 — Factory and reach (M8, M9)

**Goal**: pipelines and agents change by draft → measure → publish; outside events start work; the Lab judges experiments agents
cannot game. **Independent test**: one change goes through the whole path, one automation goes shadow → live (exit parts 2 and 3).

### Pipeline half (after BE-5)

- [ ] T701 [BE] [US2] **Change request CR-P3-06: BE-7's `planned` queue rows** (measurement, dry run, builder session, triggers). Land it once signed.
  - Files: `.specify/specs/027-p7-console/change-requests/CR-P3-06.md`, `docs/data-model/queues.md`, `api/CHANGELOG.md`
  - After: T522
  - Verify: `pytest tests/contracts/test_queue_map.py tests/contracts/test_queue_map_chaos.py -q && cc`
- [ ] T702 [BE] [US2] **Definition service** (FR-FAC-001, 002): content-addressed versions, one draft and one live pointer per definition and scope; today's repository files become the seed set; runs receive the definition by value with its sha. The service refuses to change a published version, since no grant does.
  - Files: `src/kroker_server/apps/factory/{definitions,seeds}.py`, `tests/kroker_server/factory/test_definitions.py`
  - After: T522
  - Verify: `pytest tests/kroker_server/factory/test_definitions.py -q`
- [ ] T703 [BE] [US2] **Pipeline operations**: list, create, read, draft edits, versions, make live. Test(BE) row: a stale draft write gives 412 and the current draft (FR-FAC-003). Step removal rules and the change list follow FR-FAC-008 and FR-FAC-014.
  - Operations: `factory_listPipelines`, `factory_createPipeline`, `factory_getPipeline`, `factory_getPipelineDraft`, `factory_updatePipelineDraft`, `factory_discardPipelineDraft`, `factory_listPipelineVersions`, `factory_getPipelineVersion`, `factory_setPipelineLive`
  - Files: `src/kroker_server/apps/factory/pipelines.py`, `tests/kroker_server/factory/test_pipelines.py`
  - After: T702
  - Verify: `pytest tests/kroker_server/factory/test_pipelines.py -q && python scripts/check_conformance.py`
- [ ] T704 [BE] [US2] **Measure and publish** (FR-FAC-004…006, R-14): a benchmark of draft against live on named cases holds `factory.measured`. Test(BE) row: publishing with the button closes the open `factory.measured` decision (FR-DEC-014), tested for pipelines here and for agents in T725. Publishing without a measurement needs the explicit confirmation.
  - Operations: `factory_measurePipelineDraft`, `factory_getMeasurement`, `factory_publishPipeline`
  - Files: `src/sdlc/workflows/measurement.py`, `src/kroker_server/apps/factory/{measure,publish}.py`, `src/sdlc/worker.py`, `tests/kroker_server/factory/test_publish.py`, `tests/graph_workflow/test_measurement.py`
  - After: T506, T701, T703
  - Verify: `pytest tests/kroker_server/factory/test_publish.py -q && pytest -m "temporal or not temporal" tests/graph_workflow/test_measurement.py -q && python scripts/check_conformance.py`
- [ ] T705 [P] [BE] [US2] **Custom, shadow and gated steps** (FR-FAC-012, 030…033): typed custom nodes, configuration-only roles, shadow nodes that record and never route, block, ask or post; gate policy per step. Test(BE) row: one revise past `max_traversals` ends the run escalated (FR-FAC-015).
  - Files: `src/sdlc/graph/{model,node_types,router,validate}.py`, `src/sdlc/workflows/graph_nodes/custom.py`, `agents/custom/`, `tests/graph/test_shadow_nodes.py`, `tests/graph_workflow/test_max_traversals.py`
  - After: T701
  - Verify: `pytest tests/graph -q && pytest -m "temporal or not temporal" tests/graph_workflow/test_max_traversals.py tests/replay -q`
- [ ] T706 [BE] [US2] **Agent definitions and layers** on the service of T702: company → project → agent, with each value's source shown; project overrides are versioned and pinned like definitions (FR-AGD-004, 005).
  - Operations: `agents_listAgents`, `agents_createAgent`, `agents_getAgent`, `agents_getAgentConfig`, `agents_getAgentDraft`, `agents_updateAgentDraft`, `agents_discardAgentDraft`, `agents_listAgentVersions`
  - Files: `src/kroker_server/apps/factory/{agents,layers}.py`, `src/sdlc/agents/loader.py`, `tests/kroker_server/factory/test_agents.py`
  - After: T703
  - Verify: `pytest tests/kroker_server/factory/test_agents.py tests/test_agents_registry.py -q && python scripts/check_conformance.py`
- [ ] T725 [BE] [US2] **Agent rules, measure, publish**: the checks shown before publishing, and prompt changes through the prompt gate (FR-AGD-007, 008). Test(BE) rows: the rule set's refusals (FR-AGD-006), and publishing an agent with the button closes its open `factory.measured` (FR-DEC-014).
  - Operations: `agents_measureAgentDraft`, `agents_publishAgent`, `agents_setAgentLive`
  - Files: `src/kroker_server/apps/factory/{agent_rules,agent_publish}.py`, `tests/kroker_server/factory/test_agent_rules.py`, `tests/kroker_server/factory/test_agent_publish.py`
  - After: T704, T706
  - Verify: `pytest tests/kroker_server/factory/test_agent_rules.py tests/kroker_server/factory/test_agent_publish.py tests/test_prompt_gate.py -q && python scripts/check_conformance.py`
- [ ] T707 [P] [BE] [US2] **Harness catalogue** (E-106, FR-HRN-001…003): real values from each adapter; an entry is selectable only after its install and one verified benchmark case.
  - Operations: `agents_listHarnesses`, `agents_installHarness`
  - Files: `src/kroker_server/apps/factory/harnesses.py`, `src/sdlc/harness/registry.py`, `tests/kroker_server/factory/test_harnesses.py`
  - After: T702
  - Verify: `pytest tests/kroker_server/factory/test_harnesses.py tests/test_harness_adapter_layout.py -q && python scripts/check_conformance.py`
- [ ] T708 [BE] [US2] **Dry run** (FR-BLD-005): replay a draft on the stored inputs of recent runs in the `script` tier; nothing is written and nobody is asked.
  - Operations: `agents_dryRunAgent`
  - Files: `src/sdlc/workflows/dry_run.py`, `src/kroker_server/apps/factory/dry_run.py`, `src/sdlc/worker.py`, `tests/kroker_server/factory/test_dry_run.py`
  - After: T206, T725
  - Verify: `pytest -m "temporal or not temporal" tests/kroker_server/factory/test_dry_run.py -q && python scripts/check_conformance.py`
- [ ] T709 [BE] [US2] **Agent builder** (E-107, FR-BLD-001…004): a model-backed session whose tools write only draft fields; it starts in shadow and never publishes.
  - Operations: `agents_startBuilderSession`, `agents_postBuilderMessage`, `agents_getBuilderSession`
  - Files: `src/sdlc/workflows/builder_session.py`, `agents/builder/`, `agents/registry.yaml`, `src/kroker_server/apps/factory/builder.py`, `src/sdlc/worker.py`, `tests/kroker_server/factory/test_builder.py`
  - After: T705, T708
  - Verify: `pytest -m "temporal or not temporal" tests/kroker_server/factory/test_builder.py -q && python scripts/check_conformance.py`
- [ ] T710 [P] [BE] [US2] **Proposals measured before applied** (FR-DEC-041…043): measure opens the draft's measurement; apply exists only for a measured proposal and goes through publish.
  - Operations: `decisions_measureProposal`, `decisions_applyProposal`
  - Files: `src/kroker_server/apps/decisions/proposals.py`, `tests/kroker_server/decisions/test_proposal_apply.py`
  - After: T516, T725
  - Verify: `pytest tests/kroker_server/decisions/test_proposal_apply.py -q && python scripts/check_conformance.py`
- [ ] T711 [P] [BE] [US3] **Connections, bindings and the access matrix's settings** (FR-CON-001…004): a review before a connection takes effect; bindings per project; the matrix role × tool, with payment providers in test mode only; references to secrets, never values.
  - Operations: `connections_listConnections`, `connections_createConnection`, `connections_getConnection`, `connections_updateConnection`, `connections_deleteConnection`, `connections_getBindings`, `connections_updateBindings`, `connections_getAgentAccess`, `connections_updateAgentAccess`
  - Files: `src/kroker_server/apps/connections/{services,access,api}.py`, `tests/kroker_server/connections/test_connections.py`
  - After: T522
  - Verify: `pytest tests/kroker_server/connections/test_connections.py -q && python scripts/check_conformance.py`
- [ ] T726 [P] [BE] [US3] **The access matrix enforced in every run** (FR-CON-005): containment reads the project's matrix through `lookups_getAgentAccess`; a tool set to none is refused in the sandbox, whatever the harness. The agent gateway's side is T604.
  - Files: `src/sdlc/harness/containment.py`, `src/sdlc/sandbox/environment.py`, `tests/sandbox/test_access_matrix.py`
  - After: T215, T711
  - Verify: `pytest tests/sandbox/test_access_matrix.py tests/test_containment_policy.py tests/test_containment_grants.py -q && pytest -m docker tests/sandbox/test_access_matrix.py -q`
- [ ] T712 [P] [BE] [US3] **Models, routing, budgets** (FR-CON-010…013): sources with masked credentials; routing checked against ADR-6 when chosen. Test(BE) row: a budget gate goes to the Owner (FR-CON-013).
  - Operations: `connections_listModels`, `connections_addModelProvider`, `connections_getRouting`, `connections_updateRouting`, `connections_getBudgets`, `connections_updateBudgets`
  - Files: `src/kroker_server/apps/connections/{models_and_keys,routing,budgets}.py`, `src/sdlc/run_budget.py`, `tests/kroker_server/connections/test_models_and_budgets.py`
  - After: T421, T522
  - Verify: `pytest tests/kroker_server/connections/test_models_and_budgets.py tests/test_run_budget.py -q && python scripts/check_conformance.py`
- [ ] T713 [BE] [US3] **Automations**: trigger, action, run-as and budget owner, always starting in shadow; go live needs the permission, a bound connection and a member who owns the budget; switching off stops new starts only (FR-AUT-001, 002, 004, 005, 007).
  - Operations: every `automations_*`
  - Files: `src/kroker_server/apps/automations/{services,templates,api}.py`, `tests/kroker_server/automations/test_automations.py`
  - After: T702, T712, T726
  - Verify: `pytest tests/kroker_server/automations/test_automations.py -q && python scripts/check_conformance.py`
- [ ] T714 [BE] [US3] **Triggers through `intake.issue`** (FR-AUT-003): schedules as Temporal schedules; Linear, GitHub, Slack and Sentry polled or held on an outbound socket from the data plane; one start per external event. A webhook trigger is built as CR-P3-02 (e) settled it.
  - Files: `src/sdlc/workflows/automation.py`, `src/sdlc/stages/intake/sources.py`, `src/sdlc/schedules/`, `src/sdlc/worker.py`, `tests/automations/test_triggers.py`
  - After: T701, T713
  - Verify: `pytest -m "temporal or not temporal" tests/automations/test_triggers.py tests/intake -q && pytest tests/test_schedule_reconcile.py -q`
- [ ] T715 [BE] [US3] **Managed automations**: Triage, Retro digest and Nightly reflect as views over what runs. Test(BE) row: a person overrides triage's route on one item (FR-AUT-006).
  - Files: `src/kroker_server/apps/automations/managed.py`, `src/sdlc/workflows/triage.py`, `tests/kroker_server/automations/test_managed.py`
  - After: T714
  - Verify: `pytest tests/kroker_server/automations/test_managed.py -q && pytest tests/replay -m "temporal or not temporal" -q`
- [ ] T716 [BE] [US3] **Pipeline-half exit** (exit part 3, API side): one automation from an external trigger goes shadow → live, and its run names the automation and its run-as identity.
  - Files: `tests/platform/test_exit_be7_reach.py`
  - After: T701–T715, T725, T726
  - Verify: `pytest -m docker tests/platform/test_exit_be7_reach.py -q && sv`
### Lab half (after BE-6)

- [ ] T727 [BE] [US2] **Change request CR-P3-08: the Lab's `planned` queue rows** (registry, gates, evaluator, hidden evaluator), apart from T701 so that the Lab waits for BE-6 only. Land it once signed.
  - Files: `.specify/specs/027-p7-console/change-requests/CR-P3-08.md`, `docs/data-model/queues.md`, `api/CHANGELOG.md`
  - After: T622
  - Verify: `pytest tests/contracts/test_queue_map.py tests/contracts/test_queue_map_chaos.py -q && cc`
- [ ] T717 [BE] [US2] **Lab registry and lifecycle** `src/sdlc/lab/` (FR-LAB-002): the system alone writes transitions; the hidden-evaluator module is importable by its own worker only, held by an import contract.
  - Files: `src/sdlc/lab/{__init__,models,registry,lifecycle}.py`, `.importlinter`, `tests/lab/test_lifecycle.py`, `tests/contracts/test_import_boundaries.py`
  - After: T622, T727
  - Verify: `pytest tests/lab/test_lifecycle.py -q && pytest -m docker tests/lab/test_lifecycle.py -q && lint-imports && pytest tests/contracts/test_import_boundaries.py -q`
- [ ] T718 [P] [BE] [US2] **Lab tools**: `lab.propose`, `lab.submit`, `lab.compare` (never one's own or same-family work; a declared family does not count), `lab.flag`. They write proposal rows only (FR-LAB-003, FR-GW-012).
  - Files: `src/kroker_agent_gateway/tools/lab.py`, `tests/kroker_agent_gateway/test_lab_tools.py`
  - After: T717
  - Verify: `pytest tests/kroker_agent_gateway/test_lab_tools.py tests/kroker_agent_gateway/test_tool_table.py -q`
- [ ] T719 [BE] [US2] **Anti-gaming gates and the evaluator** (FR-LAB-004, 005): the gates run first and a refusal spends no quota; dev and validation cases run in a fresh sandbox without network; scoring happens outside it, in `worker-eval` with its own credentials.
  - Files: `src/sdlc/lab/{gates,evaluator,scoring}.py`, `src/sdlc/{pools,worker}.py`, `docker-compose.prod.yml`, `tests/lab/test_gates.py`, `tests/lab/test_evaluator.py`
  - After: T207, T216, T717
  - Verify: `pytest tests/lab/test_gates.py tests/lab/test_evaluator.py tests/contracts/test_queue_map.py -q && pytest -m docker tests/lab/test_evaluator.py -q`
- [ ] T720 [BE] [US2] **Hidden evaluator** (FR-LAB-006, 012): approved finalists only; fresh variants from hidden templates with a logged seed; aggregates only; `worker-hidden` alone holds its bucket. The first hidden set comes from the `deveval-*` cases.
  - Files: `src/sdlc/lab/{hidden,generators}.py`, `src/sdlc/worker.py`, `docker-compose.prod.yml`, `tests/lab/test_hidden.py`
  - After: T719
  - Verify: `pytest tests/lab/test_hidden.py -q && pytest -m docker tests/lab/test_hidden.py -q`
- [ ] T721 [BE] [US2] **`LabWorkflow`** (FR-LAB-007, R-14): islands, parents, audit heuristics that flag, and a daily step that offers at most three finalists through `lab.finalists`.
  - Files: `src/sdlc/workflows/lab.py`, `src/sdlc/lab/{archive,audit}.py`, `src/sdlc/worker.py`, `tests/lab/test_lab_workflow.py`
  - After: T720
  - Verify: `pytest -m "temporal or not temporal" tests/lab/test_lab_workflow.py -q`
- [ ] T722 [P] [BE] [US2] **Lab reads** on the gateway: experiments, islands, case sets, rules, health, finalists; an agent principal sees no hidden data and no control; health is real registry data or empty (FR-LAB-010…014).
  - Operations: `lab_listExperiments`, `lab_getExperiment`, `lab_listIslands`, `lab_listCaseSets`, `lab_getRules`, `lab_getHealth`, `lab_listFinalists`
  - Files: `src/kroker_gateway/lab.py`, `src/sdlc/lab/health.py`, `tests/kroker_gateway/test_lab.py`
  - After: T721
  - Verify: `pytest tests/kroker_gateway/test_lab.py -q && python scripts/check_conformance.py`
- [ ] T723 [P] [BE] [US2] **Lab writes by people**: the rules draft and its publish by the Owner; a scored experiment whose hidden score beats live becomes a draft (FR-LAB-008, 013).
  - Operations: `lab_getRulesDraft`, `lab_updateRulesDraft`, `lab_publishRules`, `lab_createDraftFromExperiment`
  - Files: `src/kroker_server/apps/lab/{rules,drafts,api}.py`, `tests/kroker_server/lab/`
  - After: T721, T725
  - Verify: `pytest tests/kroker_server/lab -q && python scripts/check_conformance.py`
- [ ] T724 [BE] [US2] **Stage exit** (exit part 2, API side): one change goes draft → measure → publish, and one experiment goes gated → evaluated → finalist → approved → scored → draft, on recorded fixtures.
  - Files: `tests/platform/test_exit_be7_factory.py`
  - After: T716–T723, T727
  - Verify: `pytest -m docker tests/platform/test_exit_be7_factory.py -q && sv`

**Checkpoint BE-7**: BE-8 may start.

---

## Stage BE-8 — Hybrid (M10)

**Goal**: the two planes run in two networks with no code change. **Independent test**: a chain run and a swarm run complete across
the split, and nothing in the control network opens a connection into the data network.

- [ ] T801 [BE] [US5] **Split deployment** (FR-HYB-001, 005): one compose file per plane, the data plane with outbound connections only, and own origins for the data-plane gateway and the agent gateway.
  - Files: `deploy/split/{control-plane,data-plane}.yml`, `deploy/edge/{control-plane,data-plane}.Caddyfile`, `src/kroker_gateway/settings.py`, `tests/hybrid/test_split.py`
  - After: T724
  - Verify: `docker compose -f deploy/split/control-plane.yml config -q && docker compose -f deploy/split/data-plane.yml config -q && pytest -m docker tests/hybrid/test_split.py -q`
- [ ] T802 [P] [BE] [US5] **Helm charts**, one per plane, with a Kubernetes `SandboxRuntime` adapter (one pod per task, runtime class per tier, network policies). Needs a pinned `helm` on PATH; a missing one fails the check, it never skips.
  - Files: `deploy/helm/kroker-control-plane/`, `deploy/helm/kroker-data-plane/`, `src/sdlc/sandbox/kubernetes.py`, `tests/hybrid/test_helm.py`, `tests/sandbox/test_kubernetes_tier.py`, `pyproject.toml`, `uv.lock`
  - After: T801
  - Verify: `helm lint deploy/helm/kroker-control-plane deploy/helm/kroker-data-plane && pytest tests/hybrid/test_helm.py tests/sandbox/test_kubernetes_tier.py -q`
- [ ] T803 [BE] [US5] **Payload encryption and the codec endpoint** (FR-HYB-003): payloads are encrypted with the customer's key on every data-plane client; the browser decodes through the gateway; the control plane never holds the key.
  - Operations: `codec_decodePayloads`, `codec_encodePayloads`
  - Files: `src/sdlc/storage/payload_encryption.py`, `src/sdlc/converter.py`, `src/kroker_gateway/codec.py`, `tests/hybrid/test_codec.py`
  - After: T110, T801
  - Verify: `pytest tests/hybrid/test_codec.py -q && pytest tests/replay -m "temporal or not temporal" -q && python scripts/check_conformance.py`
- [ ] T804 [BE] [US5] **Class-B text encrypted at rest in hybrid** (FR-HYB-004): the ten class-B columns hold ciphertext; `KrokerTitle` is not set and the title travels in the encrypted memo; sort and search by title are off.
  - Files: `src/kroker_server/db/class_b.py`, `src/kroker_server/apps/work/read_model.py`, `src/sdlc/observability/search_attributes.py`, `tests/hybrid/test_class_b.py`
  - After: T803
  - Verify: `pytest tests/hybrid/test_class_b.py tests/contracts/test_class_b_columns.py -q`
- [ ] T805 [P] [BE] [US5] **Row-level security on `company_id` and one namespace per company** (FR-HYB-002): the policies arrive as a migration through a change request, since they change the frozen DDL; the server sets the company per transaction and a query without it returns nothing.
  - Files: `.specify/specs/027-p7-console/change-requests/CR-P3-07.md`, `docs/data-model/control.sql`, `api/CHANGELOG.md`, `src/kroker_migrate/versions/control/`, `src/kroker_server/db/company.py`, `src/kroker_server/run_gateway/client.py`, `tests/hybrid/test_rls.py`
  - After: T801
  - Verify: `cc && pytest tests/data_model -q && pytest -m docker tests/hybrid/test_rls.py tests/data_model -q`
- [ ] T806 [P] [BE] [US5] **Client certificate on ingest in hybrid** (FR-HYB-006): a token without the certificate is refused there; self-hosted keeps the token.
  - Files: `src/kroker_server/apps/ingest/auth.py`, `src/sdlc/ingest/client.py`, `deploy/edge/control-plane.Caddyfile`, `tests/hybrid/test_ingest_mtls.py`
  - After: T801
  - Verify: `pytest tests/hybrid/test_ingest_mtls.py -q && pytest -m docker tests/hybrid/test_ingest_mtls.py -q`
- [ ] T807 [BE] [US5] **Stage exit**: a full chain run and a full swarm run complete across the split (AS-HYB-01, 02, 05); a scan of the control database finds no class-A text (AS-HYB-03).
  - Files: `tests/hybrid/test_exit_be8.py`, `docs/operations/hybrid.md`
  - After: T801–T806
  - Verify: `pytest -m docker tests/hybrid -q && sv`

---

## Track gate

- [ ] T901 [BE] [US1] **Nothing is pending**: `pending_operations.yaml` is empty and its option is removed from CI; every operation of the bundled contract and all agent-gateway tools are served.
  - Files: `tests/conformance/pending_operations.yaml`, `scripts/check_conformance.py`, `tests/conformance/test_every_tool_served.py`
  - After: T807
  - Verify: `pytest tests/conformance -q`
- [ ] T902 [BE] [US1] **The emitted documents equal the contract** on all three planes, with no operation left out.
  - Files: `scripts/check_conformance.py`
  - After: T901
  - Verify: `python scripts/check_conformance.py --emit build/emitted && python scripts/contracts/diff_emitted.py build/emitted/control-plane.json control-plane && python scripts/contracts/diff_emitted.py build/emitted/data-plane.json data-plane && python scripts/contracts/diff_emitted.py build/emitted/ingest.json ingest`
- [ ] T903 [BE] [US1] **Schemathesis green on the whole contract** against the running `prod` stack, stateless and stateful.
  - Files: `tests/schemathesis/test_schemathesis.py`
  - After: T902
  - Verify: `python scripts/check_conformance.py --live https://localhost`
- [ ] T904 [BE] [US4] **Unit and replay suites green**, every tier that needs no paid model.
  - Files: `scripts/verify.py`
  - After: T901
  - Verify: `sv && pytest -m docker tests -q && pytest tests/replay tests/durability -m "temporal or not temporal" -q`
- [ ] T905 [BE] [US1] **Core suite green without `ee/`** (SC-010).
  - Files: `scripts/check_core_without_ee.py`
  - After: T904
  - Verify: `python scripts/check_core_without_ee.py`
- [ ] T906 [BE] [US1] **Record the gate**: each criterion with its command, commit and result, plus what BE hands to phase 4 (how to start the stack, seed data, known limits). The root documents say what is now true.
  - Files: `.specify/specs/027-p7-console/verification.md`, `docs/roadmap/p7-delivery.md`, `ARCHITECTURE.md`, `ROADMAP.md`, `AGENTS.md`
  - After: T219, T306, T903, T905
  - Verify: `python scripts/check_file_size.py --full && cc`

---

## Who executes

Two kinds of executor (constitution VIII, [plan.md](plan.md) §Who writes what):

- **Crew**: the orchestrator and the herdr seats it assigns, in the primary checkout.
- **Harness**: a sandboxed coding harness in its own worktree. It MAY take a task whose files are code and tests only.
  It never edits `api/**`, `docs/data-model/**` or anything under `.specify/`.

| Executor | Tasks |
|---|---|
| Crew only: contracts, the data model, the queue map, specs, process documents | T101, T102, T103, T112, T119, T201, T202, T301, T303, T305, T424, T501, T503, T520, T601, T701, T727, T805, T906 |
| Crew only: paid or operator-run | T219, T306 |
| Crew only: CI, gates and import contracts | T104, T116, T401–T404, T425, T518, T521, T604, T717, T901–T905 |
| Crew only: security boundaries and credentials | T108, T113, T114, T117, T205, T208, T213, T215, T216, T407, T408, T411, T414, T418, T421, T719, T720, T726, T801–T804, T806 |
| Crew runs, harness MAY help with code: stage exits | T118, T218, T423, T522, T622, T716, T724, T807 |
| Crew or harness | every other task |

- A harness task that adds or moves an activity names it in its hand-over and leaves `queues.md` alone; crew adds the row and runs T103's script while integrating.
- **Authors do not commit.** The orchestrator integrates, runs the task's Verify line, and commits.
- **Branches**: `027-be<N>-<slug>`, for example `027-be2-sandbox-tiers`. `main` is PR-only. Q1–Q3 use their own feature branches.

## Commitments map (gate2-signoff.md §3)

| Commitment | Track | BE task |
|---|---|---|
| axe accessibility scan per screen | QA-3 | none: QA's own |
| browser matrix | QA-3 | none: QA's own |
| steer one agent and the whole swarm | QA-3 | none: QA's own; the behaviour is T616 |
| secret canary | QA-4 | none: QA's own; the behaviour is T215, T421, T610 |
| evaluator sandbox has no network | QA-4 | none: QA's own; the behaviour is T208, T719 |
| 7-day wait on a decision | QA-5 | none: QA's own; the behaviour is T416 |
| timing run, p95 and start acknowledgement | QA-5 | none: QA's own; the behaviour is T502, T508 |
| upgrade with a failed migration, old-queue drain, split-plane RLS and mTLS, long swarm | QA-5 | none: QA's own; the behaviour is T117, T203, T220, T805, T806, T616 |
| reconstruction of every artifact, decision, retry and cost item | QA-6 | none: QA's own; the behaviour is T409, T506 |
| CLI benchmark start audited with the person, run as the Kroker principal | BE | T517 |
| `pools.py` tested equal to `queues.md` | BE-2 | T202 |
| `ROLE_PERMISSIONS` tested equal to the oracle; control-plane import contract enabled | BE-4 | T408, T401 |
| every `Test(BE)` row, every `Component(FE)` row | BE / FE | the map below; the FE rows are FE's |

The four follow-ups of gate2-signoff.md §2: item 1 → T401, item 2 → T408, item 3 → T202, item 4 → T404 and T425.

## Test(BE) map (traceability.md)

`grep -c "Test(BE)" traceability.md` gives 26, but line 8 is the legend: **25 requirement rows** carry the mark. The 26th
backend-owned row is FR-PLT-030, marked "BE-2" there instead. All 26 are mapped.

| Row | Task | Row | Task |
|---|---|---|---|
| FR-ID-001 | T407 | FR-AGD-006 | T725 |
| FR-ID-016 | T417 | FR-AUT-006 | T715 |
| FR-ID-023 | T413 | FR-CON-013 | T712 |
| FR-ID-050 | T410 | FR-BRN-003 | T608 |
| FR-ID-071 | T608 | FR-BRN-011 | T606 |
| FR-DEC-007 | T506 | FR-BRN-020 | T514 |
| FR-DEC-013 | T507 | FR-BRN-021 | T610 |
| FR-DEC-014 | T704, T725 | FR-SWM-014 | T618 |
| FR-DEC-031 | T505 | FR-SWM-015 | T618 |
| FR-CHT-012 | T511 | FR-PLT-004 | T411 |
| FR-CLI-002 | T518 | FR-PLT-022 | T205 |
| FR-CLI-003 | T517 | FR-PLT-030 | T202 |
| FR-FAC-003 | T703 | FR-FAC-015 | T705 |

## Requirement map (backend half)

Requirements a task names in its own text are not repeated. A screen rule (`FR-SH`, `FR-HOME`, and the display half of the others)
is the FE track's; the row gives the task that serves its data.

| Requirements | Task |
|---|---|
| FR-ID-002, 003, 006 | T407 |
| FR-ID-004, 015, 030, 032, 034 | T408 |
| FR-ID-005, 033 | T410 |
| FR-ID-010…014, 060 | T412 |
| FR-ID-020…022, 024 | T413 |
| FR-ID-061 | T414 |
| FR-ID-035 | T405, T512 |
| FR-ID-011 | T405, T417 |
| FR-ID-051, 052; FR-GW-015…017, 021; FR-BRN-014 | T603, T623 |
| FR-DEC-001, 002, 020…023, 030, 032 | T505 |
| FR-DEC-003…006, 008, 010, 012; FR-RUN-012 | T506 |
| FR-DEC-011 | T507 |
| FR-DEC-015 | T512 |
| FR-DEC-044 (Enterprise) | T414, as an extension point |
| FR-SH-002, 003, 007, 008; FR-HOME-001…004 | T412, T419, T502, T505, T512, T621 |
| FR-RUN-001…004; FR-RD-001, 002 | T420, T426, T502 |
| FR-RD-010, 012…014 | T515 |
| FR-FAC-007, 010, 011, 013, 020, 021 | T419, T703 |
| FR-AGD-001…003 | T706 |
| FR-GW-010; FR-BRN-009 | T611 |
| FR-GW-013; FR-BRN-007 | T604 |
| FR-BRN-012, 013 | T608 |
| FR-SWM-019 | T616 |
| FR-SWM-030…036 | T612, T621 |
| FR-LAB-001, 015 | T719, T722 |
| FR-PLT-001, 005, 006 | T401, T405, T426 |
| FR-PLT-002, 003 | T214, T417, T418 |
| FR-PLT-010, 011, 015, 016 | T104, T106, T108, T405 |
| FR-PLT-025, 027 | T205, T217, T221 |
| FR-PLT-041 | T421 |
| FR-X-004, 005 | T620, T705 (shadow); T614, T712, T725 (model families) |
| FR-X-006, 010 | T405, T409 |
| the other FR-X rules | every task; the console's half is FE's |
| FR-EXIT-001…003 | T522, T622, T716, T724 (parts 1–4); T807 (hybrid); each stage's exit task |

## Story view

| Story | Independent test, API side | Closed by |
|---|---|---|
| US1 daily loop (exit part 1) | a work item started from chat reaches merge, each decision answered by a person in its role | T522 |
| US2 factory and Lab (exit part 2) | one change draft → measure → publish, one experiment through the whole Lab path | T724 |
| US3 automations and reach (exit part 3) | one automation from an external trigger goes shadow → live | T716 |
| US4 gateway and swarm (exit part 4) | one mixed swarm reaches the merge gate with every criterion verified | T622 |
| US5 hybrid | a chain run and a swarm run across the split | T807 |

The exit parts themselves are accepted in phase 4 on the integrated system; these tasks prove the backend's half.

## Parallel examples

- **BE-1**: T103, T108, T111 and T114 together, while CR-P3-01 and CR-P3-02 are being signed; T106 and T107 together once it lands.
- **BE-2 beside BE-4**: T205–T208 (sandbox) while T401–T410 (identity). They meet at T421, which writes to T213's backend.
- **BE-5**: T509, T515 and T516 beside the decision line T505 → T506 → T507.
- **BE-6**: the Brain line T606 → T607 → T608 beside the gateway line T603 → T623 → T604 → T605 → T612.
- **BE-7**: T707, T711 and T712 beside the definition line T702 → T703 → T704 → T725.

## Strategy

1. **Storage and the change requests first.** T101 and T119 are the longest waits of the track, because three owners sign them, so both are filed on day one.
2. **The exit path before the rest.** When hands are few, take US1 and then US4 work first: T509, T510, T707 and T709 are off the exit path.
   They still land before the track gate, since the frozen contract contains their operations.
3. **Each stage ends on a working system**: its exit task and `sv` green, merged to `main` by PR.

## Rulings asked at the user gate

1. **FastAPI deletion moves from BE-4 to the end of BE-5** (T520, T521). BE-4 still ports the graph, compare, board and artifact routes.
   If refused: T521 moves behind T423 with only the HTTP files of the ported routes, and runs, decisions, events and `/chat` have no server until BE-5 ports them.
2. **The old SPA has no server between T521 and phase 4.** This follows from the waterfall and needs only an acknowledgement.
3. **Two change requests need three signatures each.** CR-P3-01 gates the stores (T102, T104–T107, T113) and so the BE-1 exit.
   CR-P3-02 gates BE-4 (T424, T401). Both are filed on day one, and five smaller ones for queue rows follow, one per stage and one for the Lab; CR-P3-07 covers row-level security in BE-8.
