# 027-p7-console — Data model (design for `docs/data-model/`)

Design input for the DDL tasks (research R-16). Stores and ownership follow
concept.md §9; zones §6.4; content classes §6.3. Runs, decisions and
`GateDecision`s live in the workflow engine and are **never copied** into a
table (ADR-26); the run read model is search attributes
(`sdlc.contracts.search_attributes`).

Column-level detail (types, keys, indexes) is the DDL's; this file fixes
which tables exist, where, their class and zone, their writers, and their
invariants. Every control-store row carries `company_id`.

## Control store (control plane, `docs/data-model/control.sql`, role `kroker_control`)

| Table | Class | Key fields | Invariants (spec) |
|---|---|---|---|
| company | D | id, name, licence_ref | one row per install (FR-ID-010) |
| person | D | usr_ id, oidc_subject, email, display_name, title | |
| membership | D | mbr_ id, person, project, role (open set) | one role per person per project; ≥1 company Owner (FR-ID-012/013) |
| invite | D | inv_ id, project, role, email, expires_at, accepted_at | |
| pat | D | pat_ id, person, token_hash, project_scope[], decision_scope bool, expires_at, revoked_at, last_used_at | hash only; decision scope default false (FR-ID-033) |
| person_preference | D | person, theme, pinned_threads[] | (FR-ID-050) |
| bootstrap_link | D | token_hash, used_at | single use (FR-ID-003) |
| project | B (name, goal, description), C (colour) | prj_ id, … | |
| project_repository | C | project, repository ref | |
| deciders | C | project, decision_kind (open), role | never Viewer; role holds the answer permission (FR-ID-022) |
| chat_thread | B (title), C (visibility) | cht_ id, project, run_id?, visibility | (FR-CHT-001/009) |
| chat_participant | D | thread, person | |
| chat_message | B (text) | msg_ id, thread, kind, principal, channel, created_at | |
| chat_card | B (rows), C (action) | crd_ id, thread, kind, payload_hash, state (proposed\|confirmed\|cancelled), confirmed_by, confirmed_at | proposed → confirmed once, bound to payload_hash (FR-CHT-004) |
| definition | C | def_ id, kind (pipeline\|agent), name, scope | |
| definition_version | C | ver_ id, definition, scope (instance\|project), content_sha, body (content-addressed), saved_by, created_at | immutable |
| definition_draft | C | definition, scope, base_version, changes, etag | ≤1 per definition and scope (FR-FAC-001) |
| live_pointer | C | definition, scope, version, moved_by, moved_at | (FR-FAC-005/006) |
| proposal | B (now, proposed, why), C (state, verdict), D (dismissed_by, dismissed_at) | prp_ id, project, definition, definition_change, measurement_run_id?, state | one change per proposal (FR-DEC-042); applied exactly when `applied_version` is set, dismissed exactly when `dismissed_by` is (FR-DEC-043) |
| automation | B (name), C (trigger, action, run_as, budget_owner, mode shadow\|live, enabled) | aut_ id, project | starts shadow (FR-AUT-001) |
| connection | C | con_ id, kind, scopes, egress_host, secret_ref, status, connected_by | owners connect (FR-CON-001) |
| binding | C | project, connection, resource | leads bind |
| secret_ref | D | ref, kind, masked_credential, set_by, set_at | metadata of a secret only, never its value; written with the reference (FR-CON-011; CR-P3-11) |
| agent_access_grant | C | project, agent_role, tool, level (none\|read\|write\|test\|comment) | (FR-CON-005) |
| model_source | C | id, kind, secret_ref (none for IAM), models[], data_terms | value never here (FR-CON-011) |
| model_routing | C | project, role, model, source, fallback | ADR-6 checked at write |
| budget | C | scope (company\|project), month, cap | |
| agent_connection | D | ses_ id, project, client, internal, role (locked), model_family, family_verified bool, on_behalf_of (person\|project), token_hash, state, revoked_at | role never changes (FR-GW-001/012) |
| quota_setting | C | project, scope, limit, value | defaults FR-GW-020 |
| brain_space_setting | C | spc_ id, project, name, protected, cap_mb, role_permissions | Lab rules read-only for every role (FR-BRN-014) |
| licence | D | file, seats, projects, expires_at, grace_until | (FR-ID-042) |
| audit_entry | D (+ B where an object title is quoted) | id, principal, principal_kind, agent_role?, on_behalf_of?, channel, action, object, project, at, policy_diff | append-only; no update/delete grant (FR-ID-070/071) |
| event_hint | D | seq, project, type, run_id, ids, at | short retention window (FR-RT-003) |
| idempotency_key | D | key, principal, operation, body_hash, response_ref | reuse with another body → 409 |
| data_plane_heartbeat | D | at, version, health | (FR-ID-061) |
| sign_in_session | D | token_hash, person, csrf_hash, expires_at, revoked_at | hash only, as a pat's; a session is live while its row stands unrevoked, so a logout or a revocation takes effect at once (FR-ID-001, AS-ID-04) |
| sign_in_request | D | state_hash, code_verifier, nonce, expires_at | the sign-in's PKCE transaction, one row per state: single use and short lived (FR-ID-001) |

No class-A column exists in this store (FR-PLT-001; AS-HYB-03).

## Data store (data plane, `docs/data-model/data.sql`)

### Schema `agent` — agent zone (writers: `kroker_agent` via the agent gateway; `kroker_gateway` for people's Brain writes and the two person board writes; `kroker_system` for the workflow's board rows; `kroker_harness` for session events)

| Table | Class | Invariants |
|---|---|---|
| board_task | A | task graph (today's board, ADR-21); `id` is `<project>:<plan_version>:<task>` - the project's id, the plan's version and the engine's task id verbatim - so one key serves every project |
| task_claim | A | one live claim per task; fencing value monotonic; lease_expires_at (FR-SWM-006/007, FR-GW-007) |
| task_evidence | A | names claim, fencing value, commit; refused if the fence is stale |
| task_advisory_status | A | "Agent says: done/working" |
| brain_space | A | per project; usage bytes |
| brain_document | A | path, space |
| brain_version | A | doc_ id, ver_ id, author principal, note, diff, body ref (object store), flags, reverted_by; never deleted (FR-BRN-001) |
| brain_quarantine | A | version, passage, reason, decided_by, decision (FR-BRN-006) |
| brain_read_log | A | session, document, version, at (FR-GW-010) |
| quota_counter | A | session/experiment/swarm/project-day, counter, window |
| session_event | A | append-only harness session events (FR-RUN-010) |
| lab_proposal | A | proposals and submissions from `lab.propose` / `lab.submit` / `lab.flag` |

### Schema `system` — system zone (writer: `kroker_system` only)

| Table | Class | Invariants |
|---|---|---|
| task_verdict | A | verified/rejected, verifier principal (Kroker or a person via decision), commit, note, cause (Brain version) (FR-SWM-010/016) |
| criterion_verdict | A | per swarm criterion, verifier principal |
| swarm_history | A | bounds usage, terminal state (FR-SWM-013) |
| lab_experiment | A | registry row (lab_ id, island, parent, author principal, diff ref, hypothesis doc ref) |
| lab_transition | A | append-only lifecycle transitions with writer principal (FR-LAB-002) |
| lab_metric | A | validation, hidden aggregates, gap, cost, latency, code size |
| lab_flag | A | audit flags (from heuristics, or accepted auditor proposals) |
| lab_case_set | A | dev / validation metadata and bucket refs; hidden: counts and refresh date only |
| lab_rules_version | A | versioned rules document (Owner draft → publish) |
| task_state | A | the chain's task on today's six states: the live `status` and the `authoritative_status` apart (ADR-21); `row_version` is the compare-and-swap's; the workflow alone writes it |
| board_artifact | A | a project's typed artifact: the pointer a CURRENT version moves (ADR-21) |
| board_artifact_version | A | one row per published version; (project, key, n) unique; `supersedes` names the version a CURRENT one replaced |
| board_event | A | one row per status move and per published version, with its authority (`authoritative` \| `observational`); the workflow's board activities alone write it |
| chain_evidence | A | the chain's evidence: a run's report about one attempt, with no claim and no commit, so not `agent.task_evidence` |
| capability_registry | A | one registry per project; `next_ordinal` counts from one (E-47a) |
| capability_identity | A | one identity per bounded context and project: its status, fingerprint and lineage |
| capability_event | A | the events that moved an identity |
| finding_disposition_registry | A | one registry per project |
| finding_disposition | A | a person's decision that a finding stands: disposition, approver, reason, time |
| finding_disposition_event | A | the events that moved a disposition |
| gate_calibration | A | one point per gate decision: gate, bucket, confidence and outcome label, by run |

### Schema `secrets` (writer: `kroker_secrets`)

| Table | Class | Invariants |
|---|---|---|
| secret | A | name (`company/<n>` \| `project/<id>/<n>`), envelope-encrypted value, set_by, set_at (FR-PLT-040) |

### Schema `gateway` (writer: `kroker_gateway`)

The gateway's own operational rows, in neither zone: they are not customer content and not a
zone's object, and only the gateway reads or writes them.

| Table | Class | Invariants |
|---|---|---|
| idempotency_key | D | the data plane's idempotency ledger: (principal, operation, key) is the key; reuse with another body, or on another path, → 409; a row expires at `expires_at` |

## Object store buckets

| Bucket | Zone | Readers / writers |
|---|---|---|
| artifacts | agent-adjacent (class A) | workers write; gateway reads for browsers |
| payloads | — | workflow payload offload (all clients) |
| sessions | agent | session snapshots at checkpoints |
| brain-bodies | agent | Brain version bodies (content-addressed) |
| lab-cases | system | evaluator only; sandboxes and agent gateway have no credential (FR-PLT-012) |
| lab-hidden | system | hidden evaluator only (FR-LAB-006) |

## Database roles (`docs/data-model/roles.sql`)

| Role | Store | Grants |
|---|---|---|
| kroker_control | control | all control tables; `audit_entry` INSERT/SELECT only |
| kroker_agent | data | SELECT/INSERT/UPDATE on `agent` (except `brain_read_log` INSERT only); **no** INSERT/UPDATE/DELETE on `system` or `secrets` |
| kroker_gateway | data | SELECT on `agent` and `system`; INSERT/UPDATE on `agent.brain_*` (people's Brain writes); INSERT/UPDATE on `agent.task_claim` and UPDATE on `agent.board_task` (the two person board writes); all on `gateway` (its idempotency ledger); never a write on `system` |
| kroker_system | data | all on `system`; SELECT on `agent`; INSERT/UPDATE on `agent.task_claim` (the chain's claims, lease expiry, revoke); INSERT/UPDATE on `agent.board_task` (the board writes of `kroker-light`) |
| kroker_secrets | data | `secrets` only |
| kroker_harness | data | INSERT on `agent.session_event` alone: the sandbox workers' role |

Grant invariants are tested (`tests/data_model/`, `docker` marker): AS-PLT-08.

## State machines

- **Chat card**: proposed → confirmed \| cancelled (terminal; once).
- **Agent connection**: waiting_first_call → live → ended \| revoked.
- **Automation**: shadow ⇄ (enabled on/off), shadow → live (go-live).
- **Board task**: open → claimed → evidence_posted → verified \| rejected;
  rejected → open (reopened by Kroker); claimed → open (lease expiry,
  revoke).
- **Lab experiment**: proposed → ranked → built → gated \| rejected →
  evaluated → flagged → archived → finalist → approved → scored.
- **Proposal**: not_measured → measuring → measured(verdict) → applied \|
  dismissed.
- **Definition**: version (immutable); draft (mutable, ≤1); live pointer
  moves on publish / make-live.
