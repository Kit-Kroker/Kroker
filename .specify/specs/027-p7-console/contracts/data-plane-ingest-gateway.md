# Data-plane, ingest and agent-gateway inventory; engine contracts

Companion to [`control-plane.md`](control-plane.md); same marks and
permission names (research R-11, R-19).

## Data-plane gateway (`/data/v1`, `api/data-plane/openapi.yaml`)

Single document (CONVENTIONS fixed layout), tags as in the skeleton plus
`lab`, `quotas`, `secrets`, `swarm`. Authenticated by the gateway token
minted by `identity_mintGatewayToken` (CR-05); every operation declares
`x-kroker-permission`, checked against the token's per-project role.

| operationId | Method, path | Permission | Marks | Serves | CR |
|---|---|---|---|---|---|
| artifacts_listArtifacts | GET /artifacts?project&kind | project.read | par board `/projects/{p}/artifacts/{key}` | FR-RD-001/002, AS-RD-01 | CR-10 |
| artifacts_getArtifact | GET /artifacts/{artifact_id} | project.read | par `…/artifacts/{key}/versions/{version_id}` | FR-RD-002 | CR-10 |
| artifacts_getArtifactContent | GET /artifacts/{artifact_id}/content (download, markdown) | project.read | par `…/current/markdown`, `…/versions/{v}/markdown` | FR-RD-002 | CR-10 |
| memory_listRecall | GET /recall?project&run | project.read | | FR-BRN-020 [Q3] | |
| board_listProjects | GET /board/projects | project.read | par `/projects`, `/projects/{project}` | parity | CR-10 |
| board_listTasks | GET /runs/{run_id}/board/tasks | project.read | par `/projects/{p}/tasks` | FR-RUN-004, FR-SWM-034 | CR-10 |
| board_getTask | GET /runs/{run_id}/board/tasks/{task_id} | project.read | par `/projects/{p}/tasks/{task_id}` | | CR-10 |
| board_listEvents | GET /runs/{run_id}/board/events | project.read | par `/projects/{p}/events` | | CR-10 |
| board_getStats | GET /runs/{run_id}/board/stats | project.read | par `/projects/{p}/stats` | | CR-10 |
| board_claimTaskAsPerson | POST /runs/{run_id}/board/tasks/{task_id}/claim | work.pull | P, I; par `POST …/claim` | parity (people; agents use `board.claim`) | CR-10, CR-21 |
| board_updateTaskAsPerson | PATCH /runs/{run_id}/board/tasks/{task_id} | work.pull | P, E; par `PATCH …/tasks/{id}` | parity | CR-10 |
| swarm_listActivity | GET /runs/{run_id}/activity | project.read | | FR-SWM-035 | |
| sessions_streamEvents | GET /runs/{run_id}/sessions/{session_id}/events (SSE) | project.read | | FR-RUN-010, AS-RUN-02 | |
| brain_listDocuments | GET /brain/spaces/{space_id}/documents | project.read | | FR-BRN-002 | CR-06 |
| brain_getDocument | GET /brain/documents/{doc_id} | project.read | | FR-BRN-001 | CR-06 |
| brain_updateDocument | PUT /brain/documents/{doc_id} | brain.write | P, E | FR-BRN-003/010, AS-BRN-07 | CR-06 |
| brain_listVersions | GET /brain/documents/{doc_id}/versions?author | project.read | | FR-BRN-001/012 | CR-06 |
| brain_revertVersion | POST /brain/versions/{version_id}/revert | brain.revert | P, I | FR-BRN-004, AS-BRN-01 | CR-06 |
| brain_revertSession | POST /brain/sessions/{session_id}/revert | brain.revert | P, I | FR-BRN-004, AS-BRN-02 | CR-06 |
| brain_requestRevert | POST /brain/versions/{version_id}/revert-request (opens `brain.revert_protected`) | brain.write | P, I | FR-BRN-005, AS-BRN-03 | CR-06 |
| brain_listRecentEdits | GET /brain/edits?project&author | project.read | | FR-BRN-013 | CR-06 |
| brain_listQuarantine | GET /brain/quarantine?project | project.read | | FR-BRN-006, AS-BRN-04 | CR-06 |
| brain_decideQuarantine | POST /brain/quarantine/{item_id} (keep \| release_as_quoted) | brain.quarantine | P, I | FR-BRN-006 | CR-06 |
| lab_listExperiments | GET /lab/experiments?status | project.read | | FR-LAB-010, AS-LAB-01 | CR-04 |
| lab_getExperiment | GET /lab/experiments/{experiment_id} | project.read | | FR-LAB-010, AS-EXIT2-05 | CR-04 |
| lab_listIslands | GET /lab/islands | project.read | | FR-LAB-011 | CR-04 |
| lab_listCaseSets | GET /lab/case-sets (counts only for Hidden) | project.read | | FR-LAB-012, AS-LAB-06 | CR-04 |
| lab_getRules | GET /lab/rules | project.read | | FR-LAB-013 | CR-04 |
| lab_getHealth | GET /lab/health | project.read | | FR-LAB-014, FR-RD-010 | CR-04, CR-13 |
| lab_listFinalists | GET /lab/finalists | project.read | | FR-LAB-001/007 | CR-04 |
| quotas_getUsage | GET /quotas/usage?project | project.read | | FR-GW-020 "Used today" | CR-14 |
| secrets_setSecret | PUT /secrets/{name} (write-only value) | connection.manage | P | FR-CON-011, FR-PLT-040/041, AS-CON-04 | |
| codec_decodePayloads | POST /codec/decode | project.read | | FR-HYB-003/004, AS-HYB-04 | |
| codec_encodePayloads | POST /codec/encode | project.read | | FR-HYB-004 | |
| hooks_receiveWebhook | POST /hooks/{automation_id} (body signature, no token) | webhook.signature | | FR-AUT-003 | CR-P3-02 |

Hidden scores and gaps are served to agent principals as `hidden` (the
schema's explicit sentinel), never omitted silently (AS-LAB-01).

## Ingest (`/ingest/v1`, `api/ingest/openapi.yaml`, tags `hints`, `lookups`, `published`)

Authenticated by the data-plane credential (`dataPlaneToken`); permission
`dataplane.ingest` (one permission, held only by the data-plane principal).

| operationId | Method, path | Serves | CR |
|---|---|---|---|
| hints_postHints | POST /events (batch of `EventHint`, ids only) | FR-RT-001, ADR-31 | |
| hints_postHeartbeat | POST /heartbeat | FR-ID-061 | CR-17 |
| hints_postAudit | POST /audit (people's data-plane writes, no class A) | FR-ID-071 | |
| lookups_getAgentAccess | GET /projects/{project_id}/agent-access | FR-CON-005/006 | |
| lookups_resolveSecretRef | GET /secret-refs/{ref} (metadata, never value) | FR-CON-011 | |
| lookups_getRunAs | GET /automations/{automation_id}/run-as | FR-AUT-002 | |
| lookups_getAgentSession | GET /agent-sessions/{session_id} (state, role, on-behalf-of current rights) — called per tool call | FR-GW-006 | CR-21 |
| lookups_getBrainSpacePermissions | GET /projects/{project_id}/brain-spaces | FR-BRN-009/014 | |
| lookups_getQuotaSettings | GET /projects/{project_id}/quotas | FR-GW-009 | CR-14 |
| published_postMessage | POST /chat/threads/{thread_id}/messages (kind `kroker` \| `agent`, principal, text ≤ 4,000 characters `x-kroker-content-class: B`, artifact references) | FR-CHT-012, FR-PLT-003, AS-EXIT1-01 | |
| published_postCard | POST /chat/threads/{thread_id}/cards (typed action, rows ≤ 4,000 characters each, payload hash) | FR-CHT-002, FR-CHT-004, concept §18.1 | |
| published_postProposal | POST /proposals — **deprecated** since 1.1.0: names no project, answers 422 | FR-DEC-045, FR-PLT-003 | CR-11 |
| published_postProjectProposal | POST /projects/{project_id}/proposals (now, proposed, why ≤ 4,000 each; definition change by reference) | FR-DEC-042/045, FR-PLT-003 | CR-P3-02 |
| lookups_getJwks | GET /jwks (the gateway token's public keys) | ADR-30, FR-PLT-003 | CR-P3-02 |
| lookups_listProjects | GET /projects (project refs by id, `ids` in the query) | FR-ID-005 | CR-P3-02 |

## Agent gateway (`api/agent-gateway/`)

One `tools/<tool>.yaml` per tool (format: `api/agent-gateway/README.md`);
every tool `x-kroker-zone: agent`; `roles.yaml` = FR-GW-002 + `board.read`
(R-18).

| Tool | Roles | Input essentials | Output essentials | Serves | CR |
|---|---|---|---|---|---|
| brain.read | all | doc path or id, version? | text, version (read logged) | FR-GW-010 | |
| brain.write | researcher (How-tos, Hypotheses, Discussions), builder (How-tos, Discussions), reviewer, auditor (Discussions), coordinator (Digests) | doc, base version, text | new version or `quarantined` | FR-BRN-006/009 | |
| board.read | all | run, filter | task id, title, status, criterion ref, claimant, lease expiry, claimable flag (only roles that claim get `true`); never evidence bodies | concept §14.2 | |
| board.claim | researcher, builder, reviewer (review tasks) | task | claim id, **fencing value**, lease expiry | FR-SWM-006/007, FR-GW-007 | CR-21 |
| board.release | researcher, builder, reviewer | task, fencing value | ok | FR-SWM-006 | CR-21 |
| board.evidence | researcher, builder | task, fencing value, **commit**, summary | accepted | FR-SWM-008 | CR-21 |
| board.create_task | coordinator | title, criterion ref | task id | FR-GW-002 | |
| repo.write | builder | own branch, commit | pushed commit | FR-GW-002 | |
| tests.run | builder | commit, selector | result summary | FR-GW-002 | |
| sandbox.run | researcher, builder | script tier, code | output | FR-PLT-022 | |
| review.comment | reviewer | target, comment | ok | FR-GW-002 | |
| lab.propose | researcher | island, parent, hypothesis doc | proposal id | FR-LAB-003 | |
| lab.submit | researcher | proposal, commit | submission id or gate refusal | FR-LAB-003/004 | |
| lab.compare | reviewer (not own, not same family) | two experiments | comparison (advisory) | PR-6 | |
| lab.flag | auditor | experiment, reason | flag proposal id | FR-LAB-003 | |
| metrics.read | auditor | scope | aggregates (no hidden) | FR-GW-002 | |
| activity.read | auditor | run | activity | FR-GW-002 | |
| archive.read | researcher, coordinator | island | experiments (no hidden) | FR-GW-002 | |

Every tool documents the `wait` result (quota, FR-GW-009) and the refusals
`role_locked`, `session_revoked`, `stale_fence`, `self_review`.

## Engine contracts (`src/sdlc/contracts/`, research R-15)

| Module | Contents | Serves |
|---|---|---|
| `starts.py` | `GraphStart` (project, mode=chain, source, external_ref, title, starting principal, channel, graph by value + sha, pinned agent config + overrides by sha, budget, gate overrides, `rerun_of`), `SwarmStart` (goal, criteria, roster entries (role, agent def, model family), bounds, join policy, shadow flag), `AgentSessionStart`, `AssistantTurnStart`, `MeasurementStart`, `LabStart`, `BrainRevertRequestStart`, `AutomationStart` | FR-WRK-002, FR-SWM-001…005, FR-FAC-002/004 |
| `signals.py` | `Decide` (decision version, outcome, guidance, principal, channel), `Steer`, `Claim`, `Release`, `Evidence` (commit, fencing value), `Revoke`, `BrainVersionReverted`, `Cancel`, `PullTask`, `PushTask`, `ReleaseTask` | FR-DEC-006/007, FR-SWM-*, FR-RUN-011/020 |
| `queries.py` | `PendingDecisions` (lead, facts, answers, version), `SwarmState` (bounds, usage, criteria, roster, tasks) | FR-DEC-020, FR-SWM-030…037 |
| `hints.py` | `EventHint` union: run.started, run.outcome_changed, decision.opened, decision.closed, card.proposed, message.posted, swarm.counters_changed, session.state_changed (open) | FR-RT-001 |
| `search_attributes.py` | concept §13.1 attributes (name, type, set when; `KrokerTitle` self-hosted only) | ADR-31, FR-HYB-004 |
| `ids.py` | `dec_` codec (stable workflow id + pending key), pending-key charset | CR-02 |
| `answers.py` | `AnswerResult` (won \| late, winner) — the synchronous answer reply | FR-DEC-006, CR-03 |
| `published.py` | `PublishedMessage`, `ProposedCard`, `PublishedProposal` — the bodies of the three ingest `published_*` writes (text bounds, references instead of content) | FR-CHT-012, FR-DEC-045, FR-PLT-003 |
