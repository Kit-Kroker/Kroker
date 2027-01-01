# Kroker API & Contracts Changelog

All notable changes to the Kroker P7 contract set (`api/`, `src/sdlc/contracts/`,
and `docs/data-model/`) are recorded here (spec 027, R-22).

After Gate 2 sign-off, the orchestrator tags `api-v1.0.0` and `oasdiff` enforces
no breaking changes against that tag; subsequent contract changes land by change
request with a new version entry here and regenerated artifacts.

## 1.1.0 — 2026-12-14

Additive change-request release on the `1.x` line (no OpenAPI breaking changes
against `api-v1.0.0`). T102 opens `1.1.0` with the data-model changes of
CR-P3-01; T424 extends `1.1.0` with the HTTP changes of CR-P3-02; T201 adds the
queue-map rows of CR-P3-03.

### HTTP (CR-P3-14, landed after T412)

Signed 2026-12-31. Additive.

- The 403 of `projects_updateProject` admits `scope_missing` beside `csrf_rejected`, with an
  example of each. The server's answer is unchanged: it already refused a member without
  `project.update` with `scope_missing`.

### HTTP (CR-P3-15)

Signed 2026-12-31; the contract landed in `720db588` and the
gateway's serving on 2027-01-01. Three edits on `api/data-plane`; the chip rename is a breaking finding the
gate tolerates by name under the CR (§2 option A): the query `kind` loses the three-space
`Codebase   map`.

- The artifact kind is spelled `Codebase map` (one space, FR-RD-001) in the kind query and in
  both artifact schemas.
- The status line names a third form, "published · ‹time›", for a version nothing gated.
- `artifacts_getArtifact` and `artifacts_getArtifactContent` declare `500` with the new
  `Problem500InternalError`, and `ProblemCode` registers `internal_error`.
- The gateway serves and filters the one-space chip (a recorded row under either spelling serves
  `Codebase map`; the three-space query is 422) and declares the 500 it already answers.

### Data model (CR-P3-13, option 1, landed by T426)

Signed 2026-12-30. No OpenAPI document changes.

- **Data store (`docs/data-model/data.sql`)**: `system.board_artifact_version` gains `title`,
  `kind`, `approved_by`, `soft_score` and `decided_at`. Migration
  `kroker_migrate/versions/data/0002_artifact_meta.sql`.
- **Engine**: the publish step records them, and also publishes the codebase map, research brief,
  pull request and run report, behind the patch `artifact-chips`. Replay goldens re-baselined:
  each gains one to three `publish_artifact_version` activities and nothing else; five
  pre-change histories are frozen under `tests/replay/fixtures/pre_artifact_chips/`.
- Versions nothing gated are listed with the third status form, `published · ‹time›`
  (CR-P3-15): the publish stamps their decision time, the gateway's rule is that time.

### Engine contracts (CR-P3-05)

Signed 2026-12-31. A chain or swarm start requires `company_id` and may name a `repository`
(`url`, `base_branch`). With one the run is brownfield, its url a network address with no
password, and every host clones it under `/srv/repos/p7/` (§3a). `KrokerCompanyId` is set at
start.

### HTTP (CR-P3-04, landed by T407)

Signed 2026-12-31. `identity_bootstrapOwner` needs a signed-in person: it was public and could not
know who to make the Owner. It takes the session cookie and its CSRF token, declares `401`, and
its `403` admits `csrf_rejected`. `oasdiff` reports this as removed anonymous access; the gate
tolerates that one finding by name (§4(i)): nothing had ever served the operation.

### HTTP (CR-P3-06)

Signed 2026-12-31. Additive.

- `ProblemCode` gains `engine_unavailable`, and 16 control-plane operations built on the engine
  declare `503` with it: `work_listRuns`, `work_getRun`, `work_getRunCounters`, `work_getRunGraph`,
  `work_listRunDecisions`, `work_startRun`, `work_steerRun`, `work_cancelRun`, `work_pullTask`,
  `work_pushTask`, `work_releaseTask`, `decisions_listDecisions`, `decisions_getDecision`,
  `decisions_answerDecision`, `chat_confirmCard`, `automations_runNow`.

### Data model (CR-P3-11, landed by T418)

Signed 2026-12-31. No OpenAPI document changes and no generated client moves.

- **Control store**: new table `secret_ref` (class D), granted to `kroker_control`: 37 tables.
  Migration `kroker_migrate/versions/control/0004_secret_ref.sql`. Its writers are T711 and T712.

### HTTP (CR-P3-10, landed after T413)

Signed 2026-12-31. Additive.

- Each mapping of `Deciders` gains a required `held`. `DecidersPatch` keeps `decision_kind` and
  `role` alone, now declared in its own file.

### HTTP (CR-P3-09, landed by T412)

Signed 2026-12-31. Additive.

- `Member` gains a required `etag`: the `If-Match` of `projects_changeMemberRole`, served by
  `projects_listMembers`. Clients regenerated.

### Data model (CR-P3-08, landed by T412)

Signed 2026-12-31. No OpenAPI document changes and no generated client moves.

- **Control store (`docs/data-model/control.sql`)**: `project` gains `settings`. Migration
  `kroker_migrate/versions/control/0003_project_settings.sql`.

### Data model (CR-P3-07, landed by T410)

Signed 2026-12-31. No OpenAPI document changes and no generated client moves.

- **Control store (`docs/data-model/control.sql`)**: `pat` gains `name` and `created_at`.
  Migration `kroker_migrate/versions/control/0002_pat_name.sql`; version 1 is frozen from here on.

### Data model (CR-P3-01, landed by T102)

Signed 2026-12-14 (BE, FE, QA — all parts approved: `a1 a2 a3 a4`, `b`, `c1 c2 c3`,
`d`, `e`, `f1 f2`). No OpenAPI document changes and no generated client moves.

- **Database roles (`docs/data-model/roles.sql`)**: 5 → 6 roles (adds `kroker_harness`,
  INSERT-only on `agent.session_event` for sandbox workers); adds `kroker_system`
  INSERT/UPDATE on `agent.board_task` and INSERT on `agent.task_claim` (`kroker-light`
  board writes), `kroker_gateway` INSERT/UPDATE on `agent.task_claim`, UPDATE on
  `agent.board_task`, and ALL on `gateway.*` (never writing `system`), and
  `kroker_control` ALL on `sign_in_session` and `sign_in_request`.
- **Control store (`docs/data-model/control.sql`)**: 34 → 36 tables and 216 → 236
  tagged column lines (class B 10, class C 114, class D 112; zero class A). Adds
  five columns and two state CHECKs (`definition_change`, `metrics`,
  `applied_version`, `dismissed_by`, `dismissed_at`) to `proposal`, plus
  `sign_in_session` and `sign_in_request`.
- **Data store (`docs/data-model/data.sql`)**: 22 → 35 tables across 3 → 4 schemas
  (`agent` 12, `system` 21, `secrets` 1, `gateway` 1) and 125 → 217 tagged column
  lines (class A 210, class D 7 on `gateway.idempotency_key`). Adds 12 `system.*`
  tables for chain board, capability registry, finding dispositions and gate
  calibration, `board_task_id_shape` CHECK (`<project>:<plan_version>:<task>`) on
  `agent.board_task`, and `gateway.idempotency_key`.
- **Zone map & docs (`docs/data-model/zones.md`, `docs/data-model/README.md`,
  `.specify/specs/027-p7-console/data-model.md`)**: updated to 71 tables, 6 roles,
  30 schema-usage cells, and 11 grant profiles.

### Data model (CR-P3-03, landed by T201)

Signed 2026-12-23 (BE, FE, QA — all parts approved: `a b c d e f`). No OpenAPI
document changes and no generated client moves.

- **Queue map (`docs/data-model/queues.md`)**: six `planned` rows for the sandbox
  tier of BE-2, all `kroker-sandbox`: `sandbox_create`, `sandbox_attach`,
  `sandbox_checkpoint`, `sandbox_restore`, `sandbox_stop` (T209, T210) and
  `cleanup_stale_branches` (T211). The live table is unchanged (100 registered
  names; the eight classes and their counts are unchanged too); each planned row
  cites the line of the request that names it. A row leaves for the live table
  on the day its activity is built.
- **Queue map (`docs/data-model/queues.md`)**: `sandbox_create`, `sandbox_attach` and
  `sandbox_stop` leave the planned table for the live table, in `kroker-sandbox` (027 T209: the
  sandbox activities of a coding task, registered on the worker). The live table holds 103
  registered names, and the class's count is 31; `sandbox_checkpoint`, `sandbox_restore` and
  `cleanup_stale_branches` stay planned (T210, T211). Line anchors and counts were moved by the
  crew's script.

### HTTP (CR-P3-02, landed by T424)

Signed 2026-12-14 (BE, FE, QA — all parts approved: `a`, `b`, `c-3`, `d`, `e1 e2 e3`,
`f`, `g`). All three documents move to `info.version: 1.1.0`.

- **Operations**: ingest 12 → 15 (12 → 15 paths): `lookups_getJwks`, `lookups_listProjects`,
  `published_postProjectProposal`; `published_postProposal` is deprecated. Data plane 34 → 35
  (32 → 33 paths): `hooks_receiveWebhook` with the `webhookSignature` scheme. In all 187 → 191
  operations and 151 → 155 paths.
- **Permissions**: 3 → 4 pseudo-permissions (`webhook.signature`).
- **Schemas**: `trigger.kind` gains `webhook` with `WebhookTrigger`; a person sets only `open`
  through `board_updateTaskAsPerson` (descriptions and a 422 example; the enum is unchanged).
- **Conventions**: the two probes, `GET /healthz` and `GET /readyz`, are the only routes
  outside the documents.
- **Gate**: `scripts/contracts/oasdiff.py` does not count the growth of an enum marked
  `x-open-enum: true` on a response as breaking.
- **Examples**: 926 → 941.

## 1.0.0 — 2026-12-13 (Gate 2 Freeze)

Initial frozen contract baseline for the P7 Console & Hybrid platform. Every
OpenAPI document is frozen at `info.version: 1.0.0`.

### OpenAPI documents & operation counts (3 documents, 151 paths, 187 operations)

| Document | `info.version` | Paths | Operations | Domains / tags (operations) |
|---|---:|---:|---:|---|
| `api/control-plane/openapi.yaml` | `1.0.0` | 107 | 141 | `agent-access` (9), `agents` (17), `audit` (1), `automations` (10), `capabilities` (3), `chat` (10), `connections` (15), `decisions` (8), `events` (1), `factory` (23), `identity` (10), `lab` (4), `metrics` (6), `projects` (13), `work` (11) |
| `api/data-plane/openapi.yaml` | `1.0.0` | 32 | 34 | `artifacts` (3), `board` (7), `brain` (10), `codec` (2), `lab` (7), `memory` (1), `quotas` (1), `secrets` (1), `sessions` (1), `swarm` (1) |
| `api/ingest/openapi.yaml` | `1.0.0` | 12 | 12 | `hints` (3), `lookups` (6), `published` (3) |
| **Total** | — | **151** | **187** | **28 tags across 3 planes** |

Supporting contract governance & validation files under `api/`:

- `api/CONVENTIONS.md` — naming, content classes, id prefixes, security, and split rules.
- `api/permissions.yaml` — permission oracle (7 roles, 37 permissions, 3 pseudo-permissions).
- `api/redocly.yaml` & `api/redocly/plugins/kroker.js` — Redocly config and 11 custom `kroker/*` lint rules.
- `api/examples/` — 926 validated response examples (751 control-plane, 123 data-plane, 52 ingest) and `api/examples/scenario-exemptions.yaml` (29 reasoned exemption entries; 162 scenarios, 152 API-facing: 28 exempt, 124 with examples, 0 uncovered).

### Agent-gateway tools & policies (`api/agent-gateway/`, 18 tools)

| Group | Count | Tools (`api/agent-gateway/tools/<name>.yaml`) |
|---|---:|---|
| Board | 5 | `board.read`, `board.claim`, `board.release`, `board.evidence`, `board.create_task` |
| Brain | 2 | `brain.read`, `brain.write` |
| Repo, execution, review & telemetry | 7 | `repo.write`, `tests.run`, `sandbox.run`, `review.comment`, `metrics.read`, `activity.read`, `archive.read` |
| Lab | 4 | `lab.propose`, `lab.submit`, `lab.compare`, `lab.flag` |
| **Total** | **18** | All 18 tool schemas carry zone, role, quota, permission, refusal, input, and output definitions |

Gateway configuration & policy documents:

- `api/agent-gateway/roles.yaml` — 5 agent roles (`researcher`, `builder`, `reviewer`, `auditor`, `coordinator`) with tool grants and Brain-space write scopes (schema `version: 1`).
- `api/agent-gateway/injection-rules.yaml` — versioned Brain prompt-injection filter rule set (`version: 1.0.0`, 5 named rules, 26 regex patterns with flagging and passing examples).
- `api/agent-gateway/README.md` — fencing values, `wait` semantics, declared model family, and injection-filter rules.

### Engine-contract modules (`src/sdlc/contracts/`, 10 modules)

| Module | Contents |
|---|---|
| `src/sdlc/contracts/__init__.py` | Engine-contract package boundary (isolated from engine runtime) |
| `src/sdlc/contracts/answers.py` | `AnswerResult` (`won` / `late`, winner principal; CR-03) |
| `src/sdlc/contracts/hints.py` | `EventHint` discriminated union (8 event variants; drift-checked against `core.yaml#/EventHint` and `hints_postHints`) |
| `src/sdlc/contracts/ids.py` | `dec_` codec for workflow id + pending key (CR-02) |
| `src/sdlc/contracts/principals.py` | `Principal`, `OnBehalfOf`, `AgentSessionRef` (CR-03, CR-21) |
| `src/sdlc/contracts/published.py` | `PublishedMessage`, `ProposedCard`, `PublishedProposal`, `CardAction` (drift-checked against ingest `published_*` bodies) |
| `src/sdlc/contracts/queries.py` | `PendingDecisions`, `SwarmState` (and `OfferedAnswer`, `SwarmUsage`, `CriterionState`, `RosterSession`, `TaskState`) |
| `src/sdlc/contracts/search_attributes.py` | `SearchAttribute`, `SearchAttributes` (13 Temporal run search attributes) |
| `src/sdlc/contracts/signals.py` | 11 workflow signals (`Decide`, `Steer`, `Cancel`, `Claim`, `Release`, `Evidence`, `PullTask`, `PushTask`, `ReleaseTask`, `Revoke`, `BrainVersionReverted`) |
| `src/sdlc/contracts/starts.py` | Workflow start payloads (`GraphStart`, `SwarmStart`, `AgentSessionStart`, `AssistantTurnStart`, `AutomationStart`, `BrainRevertRequestStart`, `LabStart`, `MeasurementStart`, plus `Start`, `PinnedDocument`, `RosterEntry`, `SwarmBounds`) |

### Data-model files (`docs/data-model/`, 6 files)

| File | Contents |
|---|---|
| `docs/data-model/README.md` | Frozen scope, class-annotation invariants, and verification commands |
| `docs/data-model/control.sql` | Control-store DDL: 34 tables in `public` (`company_id` on every table; 216 tagged columns: 10 class B, 111 class C, 95 class D; zero class A) |
| `docs/data-model/data.sql` | Data-store DDL: 22 tables across `agent` (12), `system` (9), and `secrets` (1) schemas (125 class-A columns) |
| `docs/data-model/roles.sql` | 5 PostgreSQL roles (`kroker_control`, `kroker_agent`, `kroker_gateway`, `kroker_system`, `kroker_secrets`) and grant matrix |
| `docs/data-model/zones.md` | Zone map: every table, bucket, and queue mapped to zone, writers, readers, and enforcement |
| `docs/data-model/queues.md` | Activity → queue class map across 8 queue classes (100 registered `@activity.defn` names across 125 definitions, plus planned P7 activities) |

### Generated contract artifacts (61 files, committed at T074)

- `src/kroker_api/` — 54 generated Pydantic v2 DTO modules (`control_plane`, `data_plane`, `ingest`, `agent_gateway`).
- `interfaces/dashboard/frontend/src/api/generated/` — 7 generated TypeScript & MSW files (`control-plane/{schema.d.ts,client.ts}`, `data-plane/{schema.d.ts,client.ts}`, `client.test.ts`, `msw/{handlers.ts,coverage.test.ts}`).
