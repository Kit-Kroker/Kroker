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
GRANT ALL PRIVILEGES ON TABLE secret_ref TO kroker_control;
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
