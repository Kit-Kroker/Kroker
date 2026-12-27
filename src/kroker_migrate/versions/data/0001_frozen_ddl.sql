-- Kroker's data store (T040): the tables of the design's "Data store" section, in its order
-- (.specify/specs/027-p7-console/data-model.md), in the schemas `agent`, `system`, `secrets` and `gateway`.
-- Every column line ends `-- class:A` - the one table of the `gateway` schema, an operational
-- ledger, ends `-- class:D`; tests/data_model/test_annotations_data.py reads them by a
-- line grammar (tests/data_model/annotations.py). Each constraint stands on ONE line. Roles and
-- grants are roles.sql; the apply on Postgres is T041's test.
-- A reference to a table defined EARLIER in this file is a FOREIGN KEY line. One to a table
-- defined LATER, or to a table of ANOTHER zone, is named in a comment above its table: the zones
-- stay physically separate (ADR-32), and these lines allow no ALTER TABLE.
-- No tenant column is this store's rule (the control store's `company_id` names itself alone);
-- where a row's prose names a project, a `project` column is written.

CREATE SCHEMA agent;

-- today's board (ADR-21). The id is one key for every project, so it carries the task's own key:
-- <project>:<plan_version>:<task> - the project's id, the plan's version and the engine's task id
-- verbatim, as today's board keys a task (src/sdlc/board/schema.py:50). The first two parts hold
-- no colon, so the id splits at its first two.
CREATE TABLE agent.board_task (
    id text PRIMARY KEY, -- class:A
    graph jsonb NOT NULL, -- class:A
    CONSTRAINT board_task_id_shape CHECK (id ~ '^[^:[:space:]]+:[0-9]+:[^[:space:]]+$')
);

-- one live claim per task is the partial UNIQUE index below. The fencing value is monotonic per
-- task (FR-SWM-007): a rule the writer holds, not a constraint.
CREATE TABLE agent.task_claim (
    id text PRIMARY KEY, -- class:A
    task_id text NOT NULL, -- class:A
    claimer text NOT NULL, -- class:A
    fencing_value bigint NOT NULL, -- class:A
    lease_expires_at timestamptz NOT NULL, -- class:A
    released_at timestamptz, -- class:A
    FOREIGN KEY (task_id) REFERENCES agent.board_task (id)
);
CREATE UNIQUE INDEX task_claim_live_idx ON agent.task_claim (task_id) WHERE released_at IS NULL;
CREATE INDEX task_claim_lease_idx ON agent.task_claim (lease_expires_at);

-- refused if the fence is stale (FR-SWM-007): the writer's rule, not a constraint's.
CREATE TABLE agent.task_evidence (
    id text PRIMARY KEY, -- class:A
    claim_id text NOT NULL, -- class:A
    fencing_value bigint NOT NULL, -- class:A
    commit text NOT NULL, -- class:A
    FOREIGN KEY (claim_id) REFERENCES agent.task_claim (id)
);
CREATE INDEX task_evidence_claim_idx ON agent.task_evidence (claim_id);

-- "Agent says: done/working": an advisory, one row per task.
CREATE TABLE agent.task_advisory_status (
    task_id text PRIMARY KEY, -- class:A
    status text NOT NULL, -- class:A
    said_by text NOT NULL, -- class:A
    said_at timestamptz NOT NULL, -- class:A
    FOREIGN KEY (task_id) REFERENCES agent.board_task (id),
    CONSTRAINT task_advisory_status_status CHECK (status IN ('working', 'done'))
);

-- per project.
CREATE TABLE agent.brain_space (
    id text PRIMARY KEY, -- class:A
    project text NOT NULL, -- class:A
    name text NOT NULL, -- class:A
    usage_bytes bigint NOT NULL DEFAULT 0, -- class:A
    CONSTRAINT brain_space_project_name UNIQUE (project, name)
);

CREATE TABLE agent.brain_document (
    id text PRIMARY KEY, -- class:A
    space text NOT NULL, -- class:A
    path text NOT NULL, -- class:A
    CONSTRAINT brain_document_space_path UNIQUE (space, path),
    FOREIGN KEY (space) REFERENCES agent.brain_space (id)
);
CREATE INDEX brain_document_space_idx ON agent.brain_document (space);

-- never deleted (FR-BRN-001): a rule no constraint can hold; the writer's.
CREATE TABLE agent.brain_version (
    id text PRIMARY KEY, -- class:A
    document_id text NOT NULL, -- class:A
    author text NOT NULL, -- class:A
    note text NOT NULL, -- class:A
    diff text, -- class:A
    body_ref text NOT NULL, -- class:A
    flags text[] NOT NULL DEFAULT '{}', -- class:A
    reverted_by text, -- class:A
    created_at timestamptz NOT NULL, -- class:A
    FOREIGN KEY (document_id) REFERENCES agent.brain_document (id)
);
CREATE INDEX brain_version_document_idx ON agent.brain_version (document_id, created_at);

-- a quarantine is decided once: decided_by and decision are set together (FR-BRN-006).
CREATE TABLE agent.brain_quarantine (
    id text PRIMARY KEY, -- class:A
    version_id text NOT NULL, -- class:A
    passage text NOT NULL, -- class:A
    reason text NOT NULL, -- class:A
    decided_by text, -- class:A
    decision text, -- class:A
    FOREIGN KEY (version_id) REFERENCES agent.brain_version (id),
    CONSTRAINT brain_quarantine_decided CHECK ((decided_by IS NULL) = (decision IS NULL))
);
CREATE INDEX brain_quarantine_version_idx ON agent.brain_quarantine (version_id);

-- append-only (FR-GW-010): a rule no constraint can hold; roles.sql leaves kroker_agent INSERT alone.
CREATE TABLE agent.brain_read_log (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- class:A
    session text NOT NULL, -- class:A
    document_id text NOT NULL, -- class:A
    version_id text NOT NULL, -- class:A
    at timestamptz NOT NULL, -- class:A
    FOREIGN KEY (document_id) REFERENCES agent.brain_document (id),
    FOREIGN KEY (version_id) REFERENCES agent.brain_version (id)
);
CREATE INDEX brain_read_log_session_idx ON agent.brain_read_log (session, at);

-- one counter per scope (a session, an experiment, a swarm or a project-day: its window is the
-- day), per counter name and window: exactly one scope is set, and the UNIQUE line holds the rest.
CREATE TABLE agent.quota_counter (
    id text PRIMARY KEY, -- class:A
    session text, -- class:A
    experiment text, -- class:A
    swarm text, -- class:A
    project text, -- class:A
    "window" timestamptz NOT NULL, -- class:A
    counter text NOT NULL, -- class:A
    value bigint NOT NULL DEFAULT 0, -- class:A
    CONSTRAINT quota_counter_one_scope CHECK ((session IS NOT NULL)::int + (experiment IS NOT NULL)::int + (swarm IS NOT NULL)::int + (project IS NOT NULL)::int = 1),
    CONSTRAINT quota_counter_one UNIQUE NULLS NOT DISTINCT (session, experiment, swarm, project, "window", counter)
);

-- append-only harness session events (FR-RUN-010): a rule no constraint can hold; the writer's.
CREATE TABLE agent.session_event (
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- class:A
    session text NOT NULL, -- class:A
    at timestamptz NOT NULL, -- class:A
    type text NOT NULL, -- class:A
    payload jsonb NOT NULL -- class:A
);
CREATE INDEX session_event_session_idx ON agent.session_event (session, seq);

-- experiment names a system.lab_experiment row, a table of another zone: no constraint across.
CREATE TABLE agent.lab_proposal (
    id text PRIMARY KEY, -- class:A
    kind text NOT NULL, -- class:A
    experiment text NOT NULL, -- class:A
    author text NOT NULL, -- class:A
    body jsonb NOT NULL, -- class:A
    created_at timestamptz NOT NULL, -- class:A
    CONSTRAINT lab_proposal_kind CHECK (kind IN ('proposal', 'submission', 'flag'))
);
CREATE INDEX lab_proposal_experiment_idx ON agent.lab_proposal (experiment);

CREATE SCHEMA system;

-- task_id and cause (a Brain version) name agent tables, of another zone: no constraint across.
CREATE TABLE system.task_verdict (
    id text PRIMARY KEY, -- class:A
    task_id text NOT NULL, -- class:A
    verdict text NOT NULL, -- class:A
    verifier text NOT NULL, -- class:A
    commit text NOT NULL, -- class:A
    note text, -- class:A
    cause text, -- class:A
    decided_at timestamptz NOT NULL, -- class:A
    CONSTRAINT task_verdict_verdict CHECK (verdict IN ('verified', 'rejected'))
);
CREATE INDEX task_verdict_task_idx ON system.task_verdict (task_id);

CREATE TABLE system.criterion_verdict (
    id text PRIMARY KEY, -- class:A
    swarm text NOT NULL, -- class:A
    criterion text NOT NULL, -- class:A
    verdict text NOT NULL, -- class:A
    verifier text NOT NULL, -- class:A
    decided_at timestamptz NOT NULL, -- class:A
    CONSTRAINT criterion_verdict_one UNIQUE (swarm, criterion)
);

-- one terminal row per swarm is the UNIQUE line (FR-SWM-013).
CREATE TABLE system.swarm_history (
    id text PRIMARY KEY, -- class:A
    swarm text NOT NULL, -- class:A
    bounds jsonb NOT NULL, -- class:A
    "usage" jsonb NOT NULL, -- class:A
    terminal_state text NOT NULL, -- class:A
    ended_at timestamptz NOT NULL, -- class:A
    CONSTRAINT swarm_history_one_terminal UNIQUE (swarm)
);

CREATE TABLE system.lab_experiment (
    id text PRIMARY KEY, -- class:A
    island text NOT NULL, -- class:A
    parent text, -- class:A
    author text NOT NULL, -- class:A
    diff_ref text NOT NULL, -- class:A
    hypothesis_ref text NOT NULL, -- class:A
    FOREIGN KEY (parent) REFERENCES system.lab_experiment (id)
);
CREATE INDEX lab_experiment_parent_idx ON system.lab_experiment (parent);

-- append-only lifecycle transitions (FR-LAB-002): a rule no constraint can hold; the writer's.
CREATE TABLE system.lab_transition (
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- class:A
    experiment text NOT NULL, -- class:A
    from_state text NOT NULL, -- class:A
    to_state text NOT NULL, -- class:A
    writer text NOT NULL, -- class:A
    at timestamptz NOT NULL, -- class:A
    FOREIGN KEY (experiment) REFERENCES system.lab_experiment (id)
);
CREATE INDEX lab_transition_experiment_idx ON system.lab_transition (experiment, seq);

-- validation and hidden are the aggregates of their case sets; gap, cost, latency and code size
-- are the measures (FR-GW-020's budget reads cost).
CREATE TABLE system.lab_metric (
    id text PRIMARY KEY, -- class:A
    experiment text NOT NULL, -- class:A
    validation jsonb, -- class:A
    hidden jsonb, -- class:A
    gap numeric, -- class:A
    cost numeric, -- class:A
    latency_ms integer, -- class:A
    code_size integer, -- class:A
    FOREIGN KEY (experiment) REFERENCES system.lab_experiment (id)
);
CREATE INDEX lab_metric_experiment_idx ON system.lab_metric (experiment);

-- source is where a flag came from: the heuristics, or an accepted auditor proposal.
CREATE TABLE system.lab_flag (
    id text PRIMARY KEY, -- class:A
    experiment text NOT NULL, -- class:A
    source text NOT NULL, -- class:A
    kind text NOT NULL, -- class:A
    detail text NOT NULL, -- class:A
    raised_by text, -- class:A
    raised_at timestamptz NOT NULL, -- class:A
    CONSTRAINT lab_flag_source CHECK (source IN ('heuristic', 'proposal')),
    FOREIGN KEY (experiment) REFERENCES system.lab_experiment (id)
);
CREATE INDEX lab_flag_experiment_idx ON system.lab_flag (experiment);

-- the hidden cases are never described here: their count and refresh date alone (FR-LAB-006).
CREATE TABLE system.lab_case_set (
    id text PRIMARY KEY, -- class:A
    dev_bucket text NOT NULL, -- class:A
    validation_bucket text NOT NULL, -- class:A
    metadata jsonb NOT NULL, -- class:A
    hidden_count integer NOT NULL, -- class:A
    hidden_refreshed_on date NOT NULL -- class:A
);

-- Owner draft to publish (FR-LAB-014): one row per version; a published version carries its time.
CREATE TABLE system.lab_rules_version (
    id text PRIMARY KEY, -- class:A
    version integer NOT NULL, -- class:A
    document jsonb NOT NULL, -- class:A
    state text NOT NULL, -- class:A
    authored_by text NOT NULL, -- class:A
    published_at timestamptz, -- class:A
    CONSTRAINT lab_rules_version_version UNIQUE (version),
    CONSTRAINT lab_rules_version_state CHECK (state IN ('draft', 'published')),
    CONSTRAINT lab_rules_version_published CHECK ((state = 'published') = (published_at IS NOT NULL))
);

-- The chain's board, today's board (ADR-21): rows the workflow writes, which had no home above.
-- The swarm's live state stays in `agent` (claims, evidence, advisory status) and its verdicts in
-- system.task_verdict. No agent writes a table of this block.

-- the live status and the authoritative status, apart (ADR-21: that split is the whole design),
-- on today's six states; task_verdict holds the swarm's two. task_id names agent.board_task, a
-- table of another zone: no constraint across.
CREATE TABLE system.task_state (
    task_id text PRIMARY KEY, -- class:A
    project text NOT NULL, -- class:A
    plan_version integer NOT NULL, -- class:A
    run_id text NOT NULL, -- class:A
    status text NOT NULL, -- class:A
    authoritative_status text NOT NULL, -- class:A
    row_version bigint NOT NULL DEFAULT 1, -- class:A
    fix_attempts integer NOT NULL DEFAULT 0, -- class:A
    error text, -- class:A
    branch text, -- class:A
    updated_at timestamptz NOT NULL, -- class:A
    CONSTRAINT task_state_status CHECK (status IN ('pending', 'in_progress', 'done', 'failed', 'blocked', 'quarantined')),
    CONSTRAINT task_state_authoritative CHECK (authoritative_status IN ('pending', 'in_progress', 'done', 'failed', 'blocked', 'quarantined'))
);
CREATE INDEX task_state_project_idx ON system.task_state (project, authoritative_status);

-- a project's typed artifact: the pointer a CURRENT version moves.
CREATE TABLE system.board_artifact (
    project text NOT NULL, -- class:A
    key text NOT NULL, -- class:A
    current_version bigint, -- class:A
    status text NOT NULL, -- class:A
    PRIMARY KEY (project, key)
);

-- one row per published version: n counts a key's versions from one, and supersedes names the
-- version a CURRENT one replaced.
CREATE TABLE system.board_artifact_version (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- class:A
    project text NOT NULL, -- class:A
    key text NOT NULL, -- class:A
    n integer NOT NULL, -- class:A
    run_id text NOT NULL, -- class:A
    sha256 text NOT NULL, -- class:A
    uri text NOT NULL, -- class:A
    supersedes bigint, -- class:A
    created_at timestamptz NOT NULL, -- class:A
    CONSTRAINT board_artifact_version_one UNIQUE (project, key, n)
);

-- one row per status move and per published version: who moved it, with which authority, between
-- which statuses.
CREATE TABLE system.board_event (
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- class:A
    project text NOT NULL, -- class:A
    subject text NOT NULL, -- class:A
    actor text NOT NULL, -- class:A
    authority text NOT NULL, -- class:A
    from_status text, -- class:A
    to_status text, -- class:A
    at timestamptz NOT NULL, -- class:A
    detail text NOT NULL DEFAULT '', -- class:A
    CONSTRAINT board_event_authority CHECK (authority IN ('authoritative', 'observational'))
);
CREATE INDEX board_event_project_idx ON system.board_event (project, seq);

-- the chain's evidence: a run's immutable observation about one attempt (a qa, review or deep
-- review report), with no claim and no commit - so not agent.task_evidence, which names both.
CREATE TABLE system.chain_evidence (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- class:A
    project text NOT NULL, -- class:A
    plan_version integer NOT NULL, -- class:A
    task_id text NOT NULL, -- class:A
    run_id text NOT NULL, -- class:A
    kind text NOT NULL, -- class:A
    sha256 text NOT NULL, -- class:A
    uri text NOT NULL, -- class:A
    created_at timestamptz NOT NULL -- class:A
);

-- the capability registry (E-47a): one registry per project, one identity per bounded context,
-- and the events that moved an identity.
CREATE TABLE system.capability_registry (
    project text PRIMARY KEY, -- class:A
    registry_version integer NOT NULL DEFAULT 0, -- class:A
    next_ordinal integer NOT NULL DEFAULT 1 -- class:A
);
CREATE TABLE system.capability_identity (
    project text NOT NULL, -- class:A
    bc_id text NOT NULL, -- class:A
    first_seen_run text NOT NULL, -- class:A
    status text NOT NULL, -- class:A
    retired_reason text, -- class:A
    merged_into text, -- class:A
    derived_from text, -- class:A
    fingerprint text NOT NULL, -- class:A
    updated_at timestamptz NOT NULL, -- class:A
    PRIMARY KEY (project, bc_id)
);
CREATE TABLE system.capability_event (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- class:A
    project text NOT NULL, -- class:A
    bc_id text NOT NULL, -- class:A
    actor text NOT NULL, -- class:A
    operation text NOT NULL, -- class:A
    detail text NOT NULL DEFAULT '', -- class:A
    created_at timestamptz NOT NULL -- class:A
);

-- the finding dispositions: a person's decision that a finding stands, per project, and the events.
CREATE TABLE system.finding_disposition_registry (
    project text PRIMARY KEY, -- class:A
    registry_version integer NOT NULL DEFAULT 0 -- class:A
);
CREATE TABLE system.finding_disposition (
    project text NOT NULL, -- class:A
    kind text NOT NULL, -- class:A
    key text NOT NULL, -- class:A
    disposition text NOT NULL, -- class:A
    approved_by text NOT NULL, -- class:A
    reason text NOT NULL, -- class:A
    decided_at timestamptz NOT NULL, -- class:A
    PRIMARY KEY (project, kind, key)
);
CREATE TABLE system.finding_disposition_event (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- class:A
    project text NOT NULL, -- class:A
    kind text NOT NULL, -- class:A
    key text NOT NULL, -- class:A
    actor text NOT NULL, -- class:A
    operation text NOT NULL, -- class:A
    detail text NOT NULL DEFAULT '', -- class:A
    created_at timestamptz NOT NULL -- class:A
);

-- one calibration point per gate decision: the gate's confidence and the outcome it was labelled
-- with, by run.
CREATE TABLE system.gate_calibration (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- class:A
    gate text NOT NULL, -- class:A
    bucket_key text NOT NULL, -- class:A
    confidence double precision NOT NULL, -- class:A
    outcome_label double precision NOT NULL, -- class:A
    run_id text NOT NULL, -- class:A
    recorded_at timestamptz NOT NULL -- class:A
);
CREATE INDEX gate_calibration_bucket_idx ON system.gate_calibration (gate, bucket_key, id);

CREATE SCHEMA secrets;

-- the two shapes of a name (FR-PLT-040) are the CHECK; the value is the envelope, never the key.
CREATE TABLE secrets.secret (
    name text PRIMARY KEY, -- class:A
    value bytea NOT NULL, -- class:A
    set_by text NOT NULL, -- class:A
    set_at timestamptz NOT NULL, -- class:A
    CONSTRAINT secret_name_shape CHECK (name ~ '^company/[a-z0-9][a-z0-9_-]*$' OR name ~ '^project/[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_-]*$')
);

CREATE SCHEMA gateway;

-- the data plane's own idempotency ledger: the control store's idempotency_key without its tenant
-- column (no tenant column is this store's rule), for the gateway's writes that take an
-- Idempotency-Key. Reuse with another body, or on another path, is a 409, by the gateway.
CREATE TABLE gateway.idempotency_key (
    principal text NOT NULL, -- class:D
    operation text NOT NULL, -- class:D
    key text NOT NULL, -- class:D
    body_hash text NOT NULL, -- class:D
    response_ref text NOT NULL, -- class:D
    created_at timestamptz NOT NULL, -- class:D
    expires_at timestamptz NOT NULL, -- class:D
    PRIMARY KEY (principal, operation, key)
);
CREATE INDEX idempotency_key_expiry_idx ON gateway.idempotency_key (expires_at);

-- kroker_agent: reads and writes the agent zone, and nothing of `system` or `secrets` (AS-PLT-08,
-- ADR-32). brain_read_log is INSERT only (FR-GW-010).
GRANT USAGE ON SCHEMA agent TO kroker_agent;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA agent TO kroker_agent;
REVOKE SELECT, UPDATE ON TABLE agent.brain_read_log FROM kroker_agent;

-- kroker_gateway: reads `agent` and `system`; writes people's Brain tables alone.
GRANT USAGE ON SCHEMA agent TO kroker_gateway;
GRANT USAGE ON SCHEMA system TO kroker_gateway;
GRANT SELECT ON ALL TABLES IN SCHEMA agent TO kroker_gateway;
GRANT SELECT ON ALL TABLES IN SCHEMA system TO kroker_gateway;
GRANT INSERT, UPDATE ON TABLE agent.brain_space TO kroker_gateway;
GRANT INSERT, UPDATE ON TABLE agent.brain_document TO kroker_gateway;
GRANT INSERT, UPDATE ON TABLE agent.brain_version TO kroker_gateway;
GRANT INSERT, UPDATE ON TABLE agent.brain_quarantine TO kroker_gateway;
GRANT INSERT, UPDATE ON TABLE agent.brain_read_log TO kroker_gateway;
-- the two person writes on the board (board_claimTaskAsPerson, board_updateTaskAsPerson): a claim
-- row, its release, and a task's title. The gateway still writes no `system` table.
GRANT INSERT, UPDATE ON TABLE agent.task_claim TO kroker_gateway;
GRANT UPDATE ON TABLE agent.board_task TO kroker_gateway;
-- its own idempotency ledger.
GRANT USAGE ON SCHEMA gateway TO kroker_gateway;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA gateway TO kroker_gateway;

-- kroker_system: the sole writer of the system zone; reads `agent`; ends and revokes claims.
GRANT USAGE ON SCHEMA system TO kroker_system;
GRANT USAGE ON SCHEMA agent TO kroker_system;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA system TO kroker_system;
GRANT SELECT ON ALL TABLES IN SCHEMA agent TO kroker_system;
GRANT UPDATE ON TABLE agent.task_claim TO kroker_system;
-- the board writes that run on kroker-light (zones.md, its queue row): the task graph's rows and
-- the chain's claims.
GRANT INSERT, UPDATE ON TABLE agent.board_task TO kroker_system;
GRANT INSERT ON TABLE agent.task_claim TO kroker_system;

-- kroker_secrets: `secrets` alone.
GRANT USAGE ON SCHEMA secrets TO kroker_secrets;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA secrets TO kroker_secrets;

-- kroker_harness: the sandbox workers alone; appends harness session events and does nothing else.
GRANT USAGE ON SCHEMA agent TO kroker_harness;
GRANT INSERT ON TABLE agent.session_event TO kroker_harness;
