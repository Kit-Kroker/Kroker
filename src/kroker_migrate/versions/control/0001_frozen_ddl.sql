-- Kroker's control store (T039): the tables of the design's "Control store" section, in its order
-- (.specify/specs/027-p7-console/data-model.md). Every column line ends `-- class:<B|C|D>`;
-- tests/data_model/test_annotations.py reads them. `company_id` is the first column of every
-- table. Roles and grants are T040's roles.sql; the apply on Postgres is T041's test.
-- A reference to a table defined EARLIER in this file is a FOREIGN KEY line. One to a table
-- defined LATER is named in a comment above its table: these lines allow no ALTER TABLE.
-- company_id itself is no foreign key: company's key is (company_id, id) and its row is one
-- per install; every reference to another table is a composite key WITH company_id.

-- one row per install (FR-ID-010).
CREATE TABLE company (
    company_id text NOT NULL, -- class:D
    id text NOT NULL, -- class:D
    name text NOT NULL, -- class:D
    licence_ref text, -- class:D
    PRIMARY KEY (company_id, id)
);

CREATE TABLE person (
    company_id text NOT NULL, -- class:D
    id text NOT NULL, -- class:D
    oidc_subject text NOT NULL, -- class:D
    email text NOT NULL, -- class:D
    display_name text NOT NULL, -- class:D
    title text, -- class:D
    PRIMARY KEY (company_id, id),
    UNIQUE (company_id, oidc_subject)
);

-- one role per person per project is the UNIQUE line. At least one company Owner at all
-- times (FR-ID-012/013) is not a constraint a table can hold.
-- references project, defined below.
CREATE TABLE membership (
    company_id text NOT NULL, -- class:D
    id text NOT NULL, -- class:D
    person text NOT NULL, -- class:D
    project text NOT NULL, -- class:D
    role text NOT NULL, -- class:D
    PRIMARY KEY (company_id, id),
    UNIQUE (company_id, person, project),
    FOREIGN KEY (company_id, person) REFERENCES person (company_id, id)
);

-- references project, defined below.
CREATE TABLE invite (
    company_id text NOT NULL, -- class:D
    id text NOT NULL, -- class:D
    project text NOT NULL, -- class:D
    role text NOT NULL, -- class:D
    email text NOT NULL, -- class:D
    expires_at timestamptz NOT NULL, -- class:D
    accepted_at timestamptz, -- class:D
    PRIMARY KEY (company_id, id)
);
CREATE INDEX invite_email_idx ON invite (company_id, project, email);

-- only the token's hash is stored; decision scope starts false (FR-ID-033).
CREATE TABLE pat (
    company_id text NOT NULL, -- class:D
    id text NOT NULL, -- class:D
    person text NOT NULL, -- class:D
    token_hash text NOT NULL, -- class:D
    project_scope text[] NOT NULL DEFAULT '{}', -- class:D
    decision_scope boolean NOT NULL DEFAULT false, -- class:D
    expires_at timestamptz, -- class:D
    revoked_at timestamptz, -- class:D
    last_used_at timestamptz, -- class:D
    PRIMARY KEY (company_id, id),
    FOREIGN KEY (company_id, person) REFERENCES person (company_id, id)
);

-- (FR-ID-050).
CREATE TABLE person_preference (
    company_id text NOT NULL, -- class:D
    person text NOT NULL, -- class:D
    theme text NOT NULL, -- class:D
    pinned_threads text[] NOT NULL DEFAULT '{}', -- class:D
    PRIMARY KEY (company_id, person, theme),
    FOREIGN KEY (company_id, person) REFERENCES person (company_id, id)
);

-- single use (FR-ID-003) is the service's check, not a constraint here.
CREATE TABLE bootstrap_link (
    company_id text NOT NULL, -- class:D
    token_hash text NOT NULL, -- class:D
    used_at timestamptz, -- class:D
    PRIMARY KEY (company_id, token_hash)
);

CREATE TABLE project (
    company_id text NOT NULL, -- class:C
    id text NOT NULL, -- class:C
    name text NOT NULL, -- class:B
    goal text, -- class:B
    description text, -- class:B
    colour text, -- class:C
    PRIMARY KEY (company_id, id)
);

CREATE TABLE project_repository (
    company_id text NOT NULL, -- class:C
    project text NOT NULL, -- class:C
    repository text NOT NULL, -- class:C
    PRIMARY KEY (company_id, project, repository),
    FOREIGN KEY (company_id, project) REFERENCES project (company_id, id)
);

-- never a Viewer: the role holds the answer permission (FR-ID-022).
CREATE TABLE deciders (
    company_id text NOT NULL, -- class:C
    project text NOT NULL, -- class:C
    decision_kind text NOT NULL, -- class:C
    role text NOT NULL, -- class:C
    PRIMARY KEY (company_id, project, decision_kind, role),
    FOREIGN KEY (company_id, project) REFERENCES project (company_id, id)
);

-- (FR-CHT-001/009).
CREATE TABLE chat_thread (
    company_id text NOT NULL, -- class:C
    id text NOT NULL, -- class:C
    project text NOT NULL, -- class:C
    run_id text, -- class:C
    visibility text NOT NULL, -- class:C
    title text NOT NULL, -- class:B
    PRIMARY KEY (company_id, id),
    FOREIGN KEY (company_id, project) REFERENCES project (company_id, id)
);

CREATE TABLE chat_participant (
    company_id text NOT NULL, -- class:D
    thread text NOT NULL, -- class:D
    person text NOT NULL, -- class:D
    PRIMARY KEY (company_id, thread, person),
    FOREIGN KEY (company_id, thread) REFERENCES chat_thread (company_id, id),
    FOREIGN KEY (company_id, person) REFERENCES person (company_id, id)
);

CREATE TABLE chat_message (
    company_id text NOT NULL, -- class:D
    id text NOT NULL, -- class:D
    thread text NOT NULL, -- class:D
    kind text NOT NULL, -- class:D
    principal text NOT NULL, -- class:D
    channel text NOT NULL, -- class:D
    created_at timestamptz NOT NULL, -- class:D
    text text NOT NULL, -- class:B
    PRIMARY KEY (company_id, id),
    FOREIGN KEY (company_id, thread) REFERENCES chat_thread (company_id, id)
);

-- proposed, then confirmed once and bound to payload_hash (FR-CHT-004).
CREATE TABLE chat_card (
    company_id text NOT NULL, -- class:C
    id text NOT NULL, -- class:C
    thread text NOT NULL, -- class:C
    kind text NOT NULL, -- class:C
    payload_hash text NOT NULL, -- class:C
    state text NOT NULL, -- class:C
    confirmed_by text, -- class:C
    confirmed_at timestamptz, -- class:C
    action text, -- class:C
    rows jsonb NOT NULL, -- class:B
    PRIMARY KEY (company_id, id),
    CHECK (state IN ('proposed', 'confirmed', 'cancelled')),
    FOREIGN KEY (company_id, thread) REFERENCES chat_thread (company_id, id)
);

CREATE TABLE definition (
    company_id text NOT NULL, -- class:C
    id text NOT NULL, -- class:C
    kind text NOT NULL, -- class:C
    name text NOT NULL, -- class:C
    scope text NOT NULL, -- class:C
    PRIMARY KEY (company_id, id),
    CHECK (kind IN ('pipeline', 'agent'))
);

-- immutable: no update or delete grant (T040's roles.sql).
CREATE TABLE definition_version (
    company_id text NOT NULL, -- class:C
    id text NOT NULL, -- class:C
    definition text NOT NULL, -- class:C
    scope text NOT NULL, -- class:C
    content_sha text NOT NULL, -- class:C
    body jsonb NOT NULL, -- class:C
    saved_by text NOT NULL, -- class:C
    created_at timestamptz NOT NULL, -- class:C
    PRIMARY KEY (company_id, id),
    CHECK (scope IN ('instance', 'project')),
    FOREIGN KEY (company_id, definition) REFERENCES definition (company_id, id)
);

-- at most one per definition and scope (FR-FAC-001): the primary key holds it.
CREATE TABLE definition_draft (
    company_id text NOT NULL, -- class:C
    definition text NOT NULL, -- class:C
    scope text NOT NULL, -- class:C
    base_version text, -- class:C
    changes jsonb NOT NULL, -- class:C
    etag text NOT NULL, -- class:C
    PRIMARY KEY (company_id, definition, scope),
    FOREIGN KEY (company_id, definition) REFERENCES definition (company_id, id)
);

-- (FR-FAC-005/006).
CREATE TABLE live_pointer (
    company_id text NOT NULL, -- class:C
    definition text NOT NULL, -- class:C
    scope text NOT NULL, -- class:C
    version text NOT NULL, -- class:C
    moved_by text NOT NULL, -- class:C
    moved_at timestamptz NOT NULL, -- class:C
    PRIMARY KEY (company_id, definition, scope),
    FOREIGN KEY (company_id, definition) REFERENCES definition (company_id, id),
    FOREIGN KEY (company_id, version) REFERENCES definition_version (company_id, id)
);

-- one change per proposal (FR-DEC-042).
CREATE TABLE proposal (
    company_id text NOT NULL, -- class:C
    id text NOT NULL, -- class:C
    project text NOT NULL, -- class:C
    definition text NOT NULL, -- class:C
    measurement_run_id text, -- class:C
    state text NOT NULL, -- class:C
    verdict text, -- class:C
    now jsonb, -- class:B
    proposed jsonb, -- class:B
    why text, -- class:B
    definition_change text NOT NULL, -- class:C
    metrics jsonb NOT NULL DEFAULT '[]', -- class:C
    applied_version text, -- class:C
    dismissed_by text, -- class:D
    dismissed_at timestamptz, -- class:D
    PRIMARY KEY (company_id, id),
    FOREIGN KEY (company_id, project) REFERENCES project (company_id, id),
    FOREIGN KEY (company_id, definition) REFERENCES definition (company_id, id),
    FOREIGN KEY (company_id, applied_version) REFERENCES definition_version (company_id, id),
    FOREIGN KEY (company_id, dismissed_by) REFERENCES person (company_id, id),
    CONSTRAINT proposal_applied CHECK ((state = 'applied') = (applied_version IS NOT NULL)),
    CONSTRAINT proposal_dismissed CHECK ((state = 'dismissed') = (dismissed_by IS NOT NULL))
);

-- an automation starts in shadow (FR-AUT-001).
CREATE TABLE automation (
    company_id text NOT NULL, -- class:C
    id text NOT NULL, -- class:C
    project text NOT NULL, -- class:C
    name text NOT NULL, -- class:B
    trigger jsonb NOT NULL, -- class:C
    action jsonb NOT NULL, -- class:C
    run_as text NOT NULL, -- class:C
    budget_owner text, -- class:C
    mode text NOT NULL DEFAULT 'shadow', -- class:C
    enabled boolean NOT NULL DEFAULT true, -- class:C
    PRIMARY KEY (company_id, id),
    CHECK (mode IN ('shadow', 'live')),
    FOREIGN KEY (company_id, project) REFERENCES project (company_id, id)
);

-- owners connect (FR-CON-001).
CREATE TABLE connection (
    company_id text NOT NULL, -- class:C
    id text NOT NULL, -- class:C
    kind text NOT NULL, -- class:C
    scopes text[] NOT NULL DEFAULT '{}', -- class:C
    egress_host text NOT NULL, -- class:C
    secret_ref text NOT NULL, -- class:C
    status text NOT NULL, -- class:C
    connected_by text NOT NULL, -- class:C
    PRIMARY KEY (company_id, id),
    FOREIGN KEY (company_id, connected_by) REFERENCES person (company_id, id)
);

-- leads bind.
CREATE TABLE binding (
    company_id text NOT NULL, -- class:C
    project text NOT NULL, -- class:C
    connection text NOT NULL, -- class:C
    resource text NOT NULL, -- class:C
    PRIMARY KEY (company_id, project, connection, resource),
    FOREIGN KEY (company_id, project) REFERENCES project (company_id, id),
    FOREIGN KEY (company_id, connection) REFERENCES connection (company_id, id)
);

-- (FR-CON-005).
CREATE TABLE agent_access_grant (
    company_id text NOT NULL, -- class:C
    project text NOT NULL, -- class:C
    agent_role text NOT NULL, -- class:C
    tool text NOT NULL, -- class:C
    level text NOT NULL, -- class:C
    PRIMARY KEY (company_id, project, agent_role, tool),
    CHECK (level IN ('none', 'read', 'write', 'test', 'comment')),
    FOREIGN KEY (company_id, project) REFERENCES project (company_id, id)
);

-- the secret's value is never here (FR-CON-011).
CREATE TABLE model_source (
    company_id text NOT NULL, -- class:C
    id text NOT NULL, -- class:C
    kind text NOT NULL, -- class:C
    secret_ref text, -- class:C
    models text[] NOT NULL DEFAULT '{}', -- class:C
    data_terms text, -- class:C
    PRIMARY KEY (company_id, id)
);

-- ADR-6 is checked at write, not by a constraint here.
CREATE TABLE model_routing (
    company_id text NOT NULL, -- class:C
    project text NOT NULL, -- class:C
    role text NOT NULL, -- class:C
    model text NOT NULL, -- class:C
    source text NOT NULL, -- class:C
    fallback text, -- class:C
    PRIMARY KEY (company_id, project, role, model),
    FOREIGN KEY (company_id, project) REFERENCES project (company_id, id),
    FOREIGN KEY (company_id, source) REFERENCES model_source (company_id, id)
);

-- A project's budget names its project; the company's own budget names none, by an empty
-- project. The design's key fields name no project.
CREATE TABLE budget (
    company_id text NOT NULL, -- class:C
    scope text NOT NULL, -- class:C
    project text NOT NULL DEFAULT '', -- class:C
    month date NOT NULL, -- class:C
    cap numeric NOT NULL, -- class:C
    PRIMARY KEY (company_id, scope, project, month),
    CHECK (scope IN ('company', 'project')),
    CHECK ((scope = 'company') = (project = ''))
);

-- the role never changes (FR-GW-001/012). on_behalf_of names a person or a project - an id,
-- not one of two values: no CHECK can hold a reference to either.
CREATE TABLE agent_connection (
    company_id text NOT NULL, -- class:D
    id text NOT NULL, -- class:D
    project text NOT NULL, -- class:D
    client text NOT NULL, -- class:D
    internal text NOT NULL, -- class:D
    role text NOT NULL, -- class:D
    model_family text NOT NULL, -- class:D
    family_verified boolean NOT NULL DEFAULT false, -- class:D
    on_behalf_of text NOT NULL, -- class:D
    token_hash text NOT NULL, -- class:D
    state text NOT NULL, -- class:D
    revoked_at timestamptz, -- class:D
    PRIMARY KEY (company_id, id),
    FOREIGN KEY (company_id, project) REFERENCES project (company_id, id)
);

-- the defaults are FR-GW-020's.
CREATE TABLE quota_setting (
    company_id text NOT NULL, -- class:C
    project text NOT NULL, -- class:C
    scope text NOT NULL, -- class:C
    "limit" integer NOT NULL, -- class:C
    value numeric NOT NULL, -- class:C
    PRIMARY KEY (company_id, project, scope, "limit"),
    FOREIGN KEY (company_id, project) REFERENCES project (company_id, id)
);

-- Lab rules are read-only for every role (FR-BRN-014).
CREATE TABLE brain_space_setting (
    company_id text NOT NULL, -- class:C
    id text NOT NULL, -- class:C
    project text NOT NULL, -- class:C
    name text NOT NULL, -- class:C
    protected boolean NOT NULL DEFAULT false, -- class:C
    cap_mb integer, -- class:C
    role_permissions jsonb NOT NULL, -- class:C
    PRIMARY KEY (company_id, id),
    FOREIGN KEY (company_id, project) REFERENCES project (company_id, id)
);

-- (FR-ID-042).
CREATE TABLE licence (
    company_id text NOT NULL, -- class:D
    file bytea NOT NULL, -- class:D
    seats integer NOT NULL, -- class:D
    projects integer, -- class:D
    expires_at timestamptz NOT NULL, -- class:D
    grace_until timestamptz, -- class:D
    PRIMARY KEY (company_id, expires_at)
);

-- append-only: no update or delete grant (FR-ID-070/071).
CREATE TABLE audit_entry (
    company_id text NOT NULL, -- class:D
    id bigint GENERATED ALWAYS AS IDENTITY, -- class:D
    principal text NOT NULL, -- class:D
    principal_kind text NOT NULL, -- class:D
    agent_role text, -- class:D
    on_behalf_of text, -- class:D
    channel text NOT NULL, -- class:D
    action text NOT NULL, -- class:D
    object text NOT NULL, -- class:D
    project text, -- class:D
    at timestamptz NOT NULL, -- class:D
    policy_diff jsonb, -- class:D
    PRIMARY KEY (company_id, id),
    FOREIGN KEY (company_id, project) REFERENCES project (company_id, id)
);
CREATE INDEX audit_entry_at_idx ON audit_entry (company_id, at);

-- a short retention window (FR-RT-003).
CREATE TABLE event_hint (
    company_id text NOT NULL, -- class:D
    seq bigint GENERATED ALWAYS AS IDENTITY, -- class:D
    project text NOT NULL, -- class:D
    type text NOT NULL, -- class:D
    run_id text NOT NULL, -- class:D
    ids text[] NOT NULL DEFAULT '{}', -- class:D
    at timestamptz NOT NULL, -- class:D
    PRIMARY KEY (company_id, seq),
    FOREIGN KEY (company_id, project) REFERENCES project (company_id, id)
);
CREATE INDEX event_hint_at_idx ON event_hint (company_id, at);

-- reuse with another body is a 409, by the service.
CREATE TABLE idempotency_key (
    company_id text NOT NULL, -- class:D
    key text NOT NULL, -- class:D
    principal text NOT NULL, -- class:D
    operation text NOT NULL, -- class:D
    body_hash text NOT NULL, -- class:D
    response_ref text NOT NULL, -- class:D
    PRIMARY KEY (company_id, principal, operation, key)
);

-- (FR-ID-061).
CREATE TABLE data_plane_heartbeat (
    company_id text NOT NULL, -- class:D
    at timestamptz NOT NULL, -- class:D
    version text NOT NULL, -- class:D
    health jsonb NOT NULL, -- class:D
    PRIMARY KEY (company_id, at)
);

-- a person's sign-in session (FR-ID-001, AS-ID-04): the cookie's value is stored as its hash
-- alone, as a pat's is. A session is live while its row stands unrevoked, so a logout or a
-- revocation takes effect at once, on every replica. The CSRF token of every unsafe write is
-- checked against csrf_hash.
CREATE TABLE sign_in_session (
    company_id text NOT NULL, -- class:D
    token_hash text NOT NULL, -- class:D
    person text NOT NULL, -- class:D
    csrf_hash text NOT NULL, -- class:D
    created_at timestamptz NOT NULL, -- class:D
    expires_at timestamptz NOT NULL, -- class:D
    revoked_at timestamptz, -- class:D
    last_seen_at timestamptz, -- class:D
    PRIMARY KEY (company_id, token_hash),
    FOREIGN KEY (company_id, person) REFERENCES person (company_id, id)
);
CREATE INDEX sign_in_session_person_idx ON sign_in_session (company_id, person);

-- a sign-in begun and not yet finished (identity_startLogin to identity_completeLogin): the
-- PKCE verifier and the nonce the callback checks, keyed by the state's hash. Single use and
-- short lived: the service's check.
CREATE TABLE sign_in_request (
    company_id text NOT NULL, -- class:D
    state_hash text NOT NULL, -- class:D
    code_verifier text NOT NULL, -- class:D
    nonce text NOT NULL, -- class:D
    return_to text, -- class:D
    created_at timestamptz NOT NULL, -- class:D
    expires_at timestamptz NOT NULL, -- class:D
    PRIMARY KEY (company_id, state_hash)
);
-- Kroker's database roles (T040): the six roles of the design's "Database roles" section, in its
-- order (.specify/specs/027-p7-console/data-model.md), and their grants, row by row.
-- tests/data_model/test_annotations_data.py reads this file by a LINE grammar
-- (tests/data_model/annotations.py): every statement on ONE line, upper-case keywords, ending `;`.
-- Applied AFTER control.sql and data.sql, in one pass: a grant names objects that must exist.
-- The roles are NOLOGIN - who may SET ROLE is deployment's - and no role is made a member of
-- another. Nothing is granted to PUBLIC. The control tables stand bare, in the default schema.

CREATE ROLE kroker_control NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE kroker_agent NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE kroker_gateway NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE kroker_system NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE kroker_secrets NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE kroker_harness NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;

-- kroker_control: every control table, by name - a table added later has no grant until a line
-- here gives it one. audit_entry is append-only (FR-ID-070): the REVOKE leaves INSERT and SELECT.
GRANT ALL PRIVILEGES ON TABLE company TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE person TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE membership TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE invite TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE pat TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE person_preference TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE bootstrap_link TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE project TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE project_repository TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE deciders TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE chat_thread TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE chat_participant TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE chat_message TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE chat_card TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE definition TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE definition_version TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE definition_draft TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE live_pointer TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE proposal TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE automation TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE connection TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE binding TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE agent_access_grant TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE model_source TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE model_routing TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE budget TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE agent_connection TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE quota_setting TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE brain_space_setting TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE licence TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE audit_entry TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE event_hint TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE idempotency_key TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE data_plane_heartbeat TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE sign_in_session TO kroker_control;
GRANT ALL PRIVILEGES ON TABLE sign_in_request TO kroker_control;
REVOKE UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON TABLE audit_entry FROM kroker_control;
