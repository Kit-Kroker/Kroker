# Control-plane operation inventory (`/api/v1`)

Design output of the plan: every operation the control-plane contract must
contain, by domain file, with its permission, the spec requirements and
scenarios it serves, and the contract-review item it closes. The contract
files themselves are written by the tasks (`tasks.md`); this inventory is
their checklist. Permissions are `api/permissions.yaml` names (research
R-11); `self` = any authenticated person on their own data; `public` =
no authentication, marked `x-kroker-public: true` (lint rule
`kroker/public-explicit`). Rows whose "Serves" cell is empty are CRUD
companions (get, update, delete, list) of the cited rows beside them.
Marks: **P** person-only (`x-kroker-principal: person`),
**I** `Idempotency-Key`, **E** `If-Match`/`ETag`, **S** stateful link
source, **par** `x-kroker-parity`.

## `paths/identity.yaml` (tag `identity`)

| operationId | Method, path | Permission | Marks | Serves | CR |
|---|---|---|---|---|---|
| identity_getMe | GET /me | self | | FR-ID-005, AS-ID-03 | |
| identity_updatePreferences | PATCH /me/preferences | self | E | FR-ID-050 (theme, pins) | CR-15 |
| identity_listPats | GET /me/pats | self | | FR-ID-051 | CR-19 |
| identity_createPat | POST /me/pats | self | P, I | FR-ID-033, AS-ID-12/13 (project scope, expiry, opt-in decision scope; secret once) | CR-19 |
| identity_revokePat | DELETE /me/pats/{pat_id} | self | P | AS-ID-14 | CR-19 |
| identity_startLogin | GET /auth/login | public | | FR-ID-001 | |
| identity_completeLogin | GET /auth/callback | public | | FR-ID-001 | |
| identity_logoutSession | POST /auth/logout | self | | AS-ID-04 | |
| identity_bootstrapOwner | POST /bootstrap/owner | self (one-time link) | I | FR-ID-003, AS-ID-05 | CR-P3-04 |
| identity_mintGatewayToken | POST /gateway-tokens | project.read | | concept §10.5, R-19 | CR-05 |

## `paths/projects.yaml` (tag `projects`)

| operationId | Method, path | Permission | Marks | Serves | CR |
|---|---|---|---|---|---|
| projects_getCompany | GET /company | project.read | | FR-ID-010 | |
| projects_updateCompany | PATCH /company | company.update | E | FR-ID-010 | |
| projects_listPeople | GET /people | project.read | | FR-ID-060 | |
| projects_listProjects | GET /projects | project.read | | FR-X-006, AS-ID-02 | |
| projects_createProject | POST /projects | project.create | I, S | AS-ID-07 | |
| projects_getProject | GET /projects/{project_id} | project.read | | | |
| projects_updateProject | PATCH /projects/{project_id} (incl. `settings`: escalation timeout, default 30 min (OQ-S9); budget increment, default $10; swarm idle limit, default 14 days (OQ-S11); gate deadline, minimum 7 days (NFR-P7-01)) | project.update | E | FR-DEC-009, FR-SWM-013 | |
| projects_listMembers | GET /projects/{project_id}/members | project.read | | FR-ID-014 | |
| projects_inviteMember | POST /projects/{project_id}/members | member.manage | P, I, S | AS-ID-08/09 | CR-22 (`inv_`, `mbr_`) |
| projects_changeMemberRole | PATCH /projects/{project_id}/members/{member_id} | member.manage | P, E | FR-ID-013, FR-ID-015 | |
| projects_removeMember | DELETE /projects/{project_id}/members/{member_id} | member.manage | P | FR-ID-013 | |
| projects_getDeciders | GET /projects/{project_id}/deciders | project.read | | FR-ID-020/021/023 | CR-25 |
| projects_updateDeciders | PUT /projects/{project_id}/deciders | deciders.update | P, E | FR-ID-022/024, AS-ID-10/11 | CR-25 |

## `paths/capabilities.yaml` (tag `capabilities`)

| operationId | Method, path | Permission | Marks | Serves | CR |
|---|---|---|---|---|---|
| capabilities_getCapabilities | GET /capabilities | self | | FR-ID-040, AS-ID-15/17 | |
| capabilities_uploadLicense | PUT /license | license.manage | | FR-ID-042, AS-ID-17/18 | CR-17 |
| capabilities_getPlaneHealth | GET /health/planes | project.read | | FR-ID-061 (heartbeat via ingest) | CR-17 |

## `paths/audit.yaml` (tag `audit`)

| operationId | Method, path | Permission | Marks | Serves | CR |
|---|---|---|---|---|---|
| audit_listEntries | GET /audit | audit.read | | FR-ID-070/072, AS-ID-20/21 (no write operation exists) | CR-19 (channel field) |

## `paths/decisions.yaml` (tag `decisions`)

| operationId | Method, path | Permission | Marks | Serves | CR |
|---|---|---|---|---|---|
| decisions_listDecisions | GET /decisions?tab=for_me\|my_projects | project.read | par `/inbox` | FR-DEC-001/002, AS-DEC-01/03 | CR-25 |
| decisions_getDecision | GET /decisions/{decision_id} | project.read | | FR-DEC-020…023, AS-DEC-08 | CR-02 |
| decisions_answerDecision | POST /decisions/{decision_id}/answer | decision.answer | P, I; par `/runs/{run_id}/answer`, `/runs/{run_id}/decide` | FR-DEC-003…012, AS-EXIT1-04/07, AS-DEC-02/04…07 (body names `decision_version`; 409 `decision_stale`; 200 `{result: won\|late, winner}`; 403 `not_a_person`, `automation_context`, `not_in_mapped_role`) | CR-02, CR-03 |
| decisions_listProposals | GET /proposals | project.read | | FR-DEC-040 | CR-11 |
| decisions_getProposal | GET /proposals/{proposal_id} | project.read | | FR-DEC-041 | CR-11 |
| decisions_measureProposal | POST /proposals/{proposal_id}/measure | proposal.measure | I | AS-DEC-13 | CR-11 |
| decisions_applyProposal | POST /proposals/{proposal_id}/apply | proposal.apply | P, I | FR-DEC-043, AS-DEC-14/15 | CR-11 |
| decisions_dismissProposal | POST /proposals/{proposal_id}/dismiss | proposal.apply | P | FR-DEC-043 | CR-11 |

## `paths/work.yaml` (tag `work`) — one resource, `/runs` (CR-01)

| operationId | Method, path | Permission | Marks | Serves | CR |
|---|---|---|---|---|---|
| work_listRuns | GET /runs?project&mode&source&outcome&needs_me | project.read | par `/runs`, `/fleet/summary` | FR-WRK-003…008, AS-WRK-03/04 | CR-01 |
| work_getRunCounters | GET /runs/counters | project.read | | FR-SH-001 badges, FR-WRK-003 counts | |
| work_startRun | POST /runs (chain \| swarm; optional `rerun_of`) | work.start | P, I, S; par `POST /runs` | FR-WRK-001/002/010…015, FR-SWM-001…005, AS-WRK-01/02, AS-EXIT4-01 | CR-01, CR-08 |
| work_getRun | GET /runs/{run_id} (mode union; swarm fields FR-SWM-037) | project.read | par `/runs/{run_id}` | FR-RUN-001, FR-SWM-030…033 | CR-01 |
| work_getRunGraph | GET /runs/{run_id}/graph | project.read | par `/runs/{run_id}/graph`, `/runs/{run_id}/graph_state` | FR-RUN-001/002 | CR-10 |
| work_listRunDecisions | GET /runs/{run_id}/decisions | project.read | | FR-DEC-008, AS-EXIT1-06 | |
| work_steerRun | POST /runs/{run_id}/steer (whole run, or one swarm agent) | work.steer | P, I | FR-RUN-011, FR-SWM-018, AS-RUN-02/03 | CR-08 |
| work_cancelRun | POST /runs/{run_id}/cancel | work.cancel | P, I | AS-CLI-01 | CR-08 |
| work_pullTask | POST /runs/{run_id}/tasks/{task_id}/pull | work.pull | P, I | FR-RUN-020, AS-RUN-05 | CR-09 |
| work_pushTask | POST /runs/{run_id}/tasks/{task_id}/push | work.pull | P, I | FR-RUN-021, AS-RUN-06 | CR-09 |
| work_releaseTask | POST /runs/{run_id}/tasks/{task_id}/release | work.pull | P | FR-RUN-021, AS-RUN-07 | CR-09 |

## `paths/chat.yaml` (tag `chat`) — paths kept as in the skeleton (CR-24)

| operationId | Method, path | Permission | Marks | Serves | CR |
|---|---|---|---|---|---|
| chat_listThreads | GET /chat/threads | project.read | | FR-SH-003, AS-CHT-04 | |
| chat_createThread | POST /chat/threads | chat.post | I, S | FR-HOME-004 | |
| chat_getThread | GET /chat/threads/{thread_id} | project.read | | FR-CHT-001/008 | |
| chat_updateThread | PATCH /chat/threads/{thread_id} (title, visibility) | chat.manage | E | FR-CHT-009 | CR-16 |
| chat_listMessages | GET /chat/threads/{thread_id}/messages | project.read | | FR-CHT-001 | |
| chat_postMessage | POST /chat/threads/{thread_id}/messages | chat.post | I; par `/chat` | AS-EXIT1-01, AS-CHT-05 | CR-10 |
| chat_confirmCard | POST /chat/threads/{thread_id}/cards/{card_id}/confirm | chat.post (+ the card action's permission, documented) | P, I | FR-CHT-003/004, AS-EXIT1-02, AS-CHT-01/03 (409 `card_already_confirmed`) | CR-16 |
| chat_cancelCard | POST /chat/threads/{thread_id}/cards/{card_id}/cancel | chat.post | P | FR-CHT-005, AS-CHT-02 | CR-16 |
| chat_addParticipant | PUT /chat/threads/{thread_id}/participants/{user_id} | chat.manage | | FR-CHT-008 | CR-16 |
| chat_removeParticipant | DELETE /chat/threads/{thread_id}/participants/{user_id} | chat.manage | | FR-CHT-008 | CR-16 |

## `paths/events.yaml` (tag `events`)

| operationId | Method, path | Permission | Marks | Serves | CR |
|---|---|---|---|---|---|
| events_streamHints | GET /events (SSE; `Last-Event-ID`; `x-kroker-events: EventHint`) | project.read | par `/events` | FR-RT-001…004, AS-RT-01/02 | |

## `paths/factory.yaml` (tag `factory`)

| operationId | Method, path | Permission | Marks | Serves | CR |
|---|---|---|---|---|---|
| factory_listPipelines | GET /pipelines | project.read | | FR-FAC-010 | |
| factory_createPipeline | POST /pipelines | pipeline.edit | I, S | FR-FAC-010 | |
| factory_getPipeline | GET /pipelines/{pipeline_id} (simple-view mapping) | project.read | | FR-FAC-011/013, AS-FAC-01 | |
| factory_getPipelineDraft | GET /pipelines/{pipeline_id}/draft | project.read | | FR-FAC-007/008 | |
| factory_updatePipelineDraft | PATCH /pipelines/{pipeline_id}/draft | pipeline.edit | E | FR-FAC-003/014, AS-FAC-02/03 | |
| factory_discardPipelineDraft | DELETE /pipelines/{pipeline_id}/draft | pipeline.edit | E | AS-FAC-02 | |
| factory_measurePipelineDraft | POST /pipelines/{pipeline_id}/draft/measure → measurement = benchmark run id | pipeline.measure | I | FR-FAC-004, AS-EXIT2-02 | CR-12 |
| factory_getMeasurement | GET /measurements/{run_id} | project.read | | FR-FAC-004 | CR-12 |
| factory_publishPipeline | POST /pipelines/{pipeline_id}/publish (`measurement_id` or `unmeasured: true`) | pipeline.publish | P, I | FR-FAC-005, FR-DEC-014, AS-EXIT2-03/04 | CR-12 |
| factory_listPipelineVersions | GET /pipelines/{pipeline_id}/versions | project.read | | FR-FAC-021 | |
| factory_getPipelineVersion | GET /pipelines/{pipeline_id}/versions/{version_id} | project.read | | | |
| factory_setPipelineLive | PUT /pipelines/{pipeline_id}/live | pipeline.publish | P, E | FR-FAC-006, AS-FAC-04 | |
| factory_getGraphCatalog | GET /graphs/catalog | project.read | par `/graphs/catalog` | FR-FAC-021 | CR-10 |
| factory_listShippedGraphs | GET /graphs/shipped | project.read | par `/graphs/shipped` | | CR-10 |
| factory_parseGraph | POST /graphs/parse | project.read | par | FR-FAC-020 | CR-10 |
| factory_serializeGraph | POST /graphs/serialize | project.read | par | FR-FAC-020 | CR-10 |
| factory_validateGraph | POST /graphs/validate | project.read | par | FR-FAC-020, AS-FAC-05 | CR-10 |
| factory_saveGraph | POST /graphs | pipeline.edit | I; par | FR-FAC-020 | CR-10 |
| factory_getGraph | GET /graphs/{sha} | project.read | par | | CR-10 |
| factory_getCompare | GET /compare | project.read | par `/compare` | FR-FAC-021 | CR-10 |
| factory_getInterfaces | GET /interfaces | project.read | par `/interfaces` | FR-FAC-021 | CR-10 |
| factory_startBenchmark | POST /benchmarks (authorised and audited as the caller; the run executes as the Kroker principal) | pipeline.measure | I | FR-CLI-001/003 | CR-08 |
| factory_scoreBenchmark | POST /benchmarks/{run_id}/score (same rule) | pipeline.measure | I | FR-CLI-001/003 | CR-08 |

## `paths/agents.yaml` (tag `agents`)

| operationId | Method, path | Permission | Marks | Serves | CR |
|---|---|---|---|---|---|
| agents_listAgents | GET /agents | project.read | | FR-AGD-001 | |
| agents_createAgent | POST /agents | agent.edit | I, S | FR-BLD-001 (agent mode) | |
| agents_getAgent | GET /agents/{agent_id} | project.read | | FR-AGD-002 | |
| agents_getAgentConfig | GET /agents/{agent_id}/config?project (effective value + source per field) | project.read | | FR-AGD-003/004/007, AS-FAC-09 | |
| agents_getAgentDraft | GET /agents/{agent_id}/draft?scope | project.read | | | |
| agents_updateAgentDraft | PATCH /agents/{agent_id}/draft?scope (company/instance or project override) | agent.edit | E | FR-AGD-005/006, AS-FAC-10/11 | |
| agents_discardAgentDraft | DELETE /agents/{agent_id}/draft?scope | agent.edit | E | | |
| agents_measureAgentDraft | POST /agents/{agent_id}/draft/measure | agent.measure | I | FR-AGD-008 | CR-12 |
| agents_listAgentVersions | GET /agents/{agent_id}/versions | project.read | | | |
| agents_setAgentLive | PUT /agents/{agent_id}/live | agent.publish | P, E | FR-AGD-008 | |
| agents_publishAgent | POST /agents/{agent_id}/publish | agent.publish | P, I | FR-AGD-008, FR-DEC-014 | |
| agents_dryRunAgent | POST /agents/{agent_id}/dry-run | agent.edit | I | FR-BLD-005, AS-FAC-16 | |
| agents_listHarnesses | GET /harnesses (installed + registry) | project.read | | FR-HRN-001/003, AS-FAC-13 | |
| agents_installHarness | POST /harnesses/{harness_id}/install | harness.install | P, I | FR-HRN-003, AS-FAC-14 | |
| agents_startBuilderSession | POST /builder/sessions (mode step\|agent\|automation) | agent.edit | I, S | FR-BLD-001…004, AS-FAC-06/15 | CR-18 |
| agents_postBuilderMessage | POST /builder/sessions/{session_id}/messages | agent.edit | I | FR-BLD-003 | CR-18 |
| agents_getBuilderSession | GET /builder/sessions/{session_id} (draft fields) | project.read | | FR-BLD-001 | CR-18 |

## `paths/lab.yaml` (tag `lab`) — writes only (CR-04, research R-20)

| operationId | Method, path | Permission | Marks | Serves | CR |
|---|---|---|---|---|---|
| lab_getRulesDraft | GET /lab/rules/draft | lab.rules.edit | | FR-LAB-013 | CR-04 |
| lab_updateRulesDraft | PATCH /lab/rules/draft | lab.rules.edit | P, E | FR-LAB-013, AS-BRN-05 | CR-04 |
| lab_publishRules | POST /lab/rules/publish | lab.rules.edit | P, I | FR-LAB-013 | CR-04 |
| lab_createDraftFromExperiment | POST /lab/experiments/{experiment_id}/draft | pipeline.edit (agent experiments also check agent.edit; documented) | P, I | FR-LAB-008, AS-EXIT2-06 | CR-04 |

The root's `/lab/case-sets`, `/lab/experiments`, `/lab/experiments/{id}`,
`/lab/finalists` entries are **removed** from the control-plane root and
re-created as data-plane reads (data-plane inventory).

## `paths/automations.yaml` (tag `automations`)

| operationId | Method, path | Permission | Marks | Serves | CR |
|---|---|---|---|---|---|
| automations_listAutomations | GET /automations | project.read | | FR-AUT-004 | |
| automations_listTemplates | GET /automation-templates | project.read | | FR-AUT-004, AS-AUT-01 | |
| automations_createAutomation | POST /automations (starts in shadow) | automation.edit | I, S | FR-AUT-001/002, AS-EXIT3-01 | |
| automations_getAutomation | GET /automations/{automation_id} | project.read | | | |
| automations_updateAutomation | PATCH /automations/{automation_id} | automation.edit | E | | |
| automations_deleteAutomation | DELETE /automations/{automation_id} | automation.edit | | | |
| automations_setEnabled | PUT /automations/{automation_id}/enabled | automation.edit | E | FR-AUT-005, AS-AUT-03 | |
| automations_goLive | POST /automations/{automation_id}/go-live | automation.golive | P, I | FR-AUT-007, AS-EXIT3-03, AS-AUT-02 | |
| automations_listAutomationRuns | GET /automations/{automation_id}/runs | project.read | | FR-AUT-004 | |
| automations_runNow | POST /automations/{automation_id}/runs | automation.run | I | AS-AUT-04 | |

The skeleton's `/automations/{id}/state` is split into `enabled` and
`go-live` (two permissions).

## `paths/connections.yaml` (tag `connections`)

| operationId | Method, path | Permission | Marks | Serves | CR |
|---|---|---|---|---|---|
| connections_listConnections | GET /connections | project.read | | FR-CON-002 | |
| connections_createConnection | POST /connections (returns the review: scopes, egress host) | connection.manage | P, I, S | FR-CON-003, AS-CON-01 | |
| connections_getConnection | GET /connections/{connection_id} | project.read | | | |
| connections_updateConnection | PATCH /connections/{connection_id} | connection.manage | P, E | | |
| connections_deleteConnection | DELETE /connections/{connection_id} | connection.manage | P | | |
| connections_getBindings | GET /projects/{project_id}/bindings | project.read | | FR-CON-004 | |
| connections_updateBindings | PUT /projects/{project_id}/bindings | connection.bind | P, E | AS-CON-02 | |
| connections_getAgentAccess | GET /projects/{project_id}/agent-access | project.read | | FR-CON-005 | |
| connections_updateAgentAccess | PUT /projects/{project_id}/agent-access | access.edit | P, E | AS-CON-03 | |
| connections_listModels | GET /models (sources, masked credential refs) | project.read | | FR-CON-010 | |
| connections_addModelProvider | POST /models/providers (reference only; the value goes to the data plane) | connection.manage | P, I | FR-CON-011, AS-CON-04 | |
| connections_getRouting | GET /models/routing?project | project.read | | FR-CON-012 | |
| connections_updateRouting | PUT /models/routing?project | access.edit | P, E | FR-CON-012, AS-FAC-10 | |
| connections_getBudgets | GET /budgets | project.read | | FR-CON-013 | |
| connections_updateBudgets | PUT /budgets | budget.edit | P, E | FR-CON-013 | |

## `paths/agent-access.yaml` (tag `agent-access`, renamed from `gateway`, CR-23)

| operationId | Method, path | Permission | Marks | Serves | CR |
|---|---|---|---|---|---|
| agentAccess_listConnections | GET /agent-connections | project.read | | FR-GW-015, AS-SH-04 | |
| agentAccess_createConnection | POST /agent-connections (client, on_behalf_of, role) | agentsession.create | P, I, S | FR-GW-016, AS-GW-01, AS-EXIT4-02 | |
| agentAccess_getConnection | GET /agent-connections/{session_id} | project.read | | FR-GW-015 | |
| agentAccess_revokeConnection | DELETE /agent-connections/{session_id} | agentsession.revoke | P | FR-GW-008, AS-GW-04 | |
| agentAccess_getQuotas | GET /projects/{project_id}/quotas (settings; usage is data plane) | project.read | | FR-GW-020 | CR-14 |
| agentAccess_updateQuotas | PUT /projects/{project_id}/quotas | access.edit | P, E | FR-GW-020 | CR-14 |
| agentAccess_listBrainSpaces | GET /brain/spaces?project | project.read | | FR-BRN-014 | |
| agentAccess_getBrainSpace | GET /brain/spaces/{space_id} | project.read | | | |
| agentAccess_updateBrainSpace | PUT /brain/spaces/{space_id} (role × read/write, quota) | access.edit | P, E | FR-BRN-014, AS-BRN-05 | |

## `paths/metrics.yaml` (tag `metrics`)

| operationId | Method, path | Permission | Marks | Serves | CR |
|---|---|---|---|---|---|
| metrics_getKpis | GET /metrics/kpis?period&project | project.read | | FR-RD-011, AS-RD-02/03 | CR-13 |
| metrics_getClosedRunsPerWeek | GET /metrics/closed-runs | project.read | | FR-RD-010 | CR-13 |
| metrics_getRunTime | GET /metrics/run-time | project.read | | FR-RD-010 | CR-13 |
| metrics_getBySource | GET /metrics/by-source | project.read | | FR-RD-010/014 | CR-13 |
| metrics_getChainVsSwarm | GET /metrics/chain-vs-swarm | project.read | | FR-RD-012 | CR-13 |
| metrics_getDecisionWaits | GET /metrics/decisions | project.read | | FR-RD-011 | CR-13 |

The skeleton's `/metrics/runs` is replaced by the operations above; Lab
health is a data-plane read.

## Shared schemas (orchestrator-owned `core/`)

Additions the domains need before they can be written: `DecisionRef`
(`dec_` id + version), `Channel` enum (browser, token, chat_confirm,
notification, automation, gateway — open), `ContentClass`, `RunMode`,
`EventHint` (the SSE/ingest union, mirrored from `sdlc.contracts.hints`),
`Money`, `Period`; `Principal` gains `channel` on audit rows only (a field
of `AuditEntry`, not of `Principal`). Problem codes registered in
`core.yaml`: `not_a_person`, `automation_context`, `not_in_mapped_role`,
`decision_stale`, `card_already_confirmed`, `capability_off`,
`stale_if_match`, `idempotency_mismatch`, `roster_family_uncovered`,
`scope_missing`, `quota_wait`.
