# Zones: the zone map

This map answers, for every table, bucket and queue of the data model, three
questions: which zone holds it, who writes it, and what enforces that. Its
sources are the DDL of this directory ([`control.sql`](control.sql),
[`data.sql`](data.sql), [`roles.sql`](roles.sql)), the design that the DDL is
the input of (`.specify/specs/027-p7-console/data-model.md`), and the concept's
trust zones (`.specify/assessments/production-console/concept.md:197-229`).
What is frozen in this directory, and how each file is checked, is on
[README.md](README.md).

## How to read this map

A row's key is its first cell, a name in backticks. A table's key is bare for
the control store's 36 tables - the default schema `public`, as `control.sql`
and `roles.sql` write them - and `schema.name` for the data store's 35, as
`data.sql` writes them. A bucket's and a queue's key is its bare name.

A table row's Zone cell is one of four values. `control plane` marks the
control store. `agent` and `system` are the concept's two zones, both in the
data plane (`.specify/assessments/production-console/concept.md:199-200`).
`unzoned` marks the two tables (`secrets.secret` and `gateway.idempotency_key`)
that the design gives a writer and no zone.

Writers and Readers name database roles in backticks, comma-separated, in one
order: `kroker_control`, `kroker_agent`, `kroker_gateway`, `kroker_system`,
`kroker_secrets`, `kroker_harness`. A writer holds INSERT, UPDATE, DELETE or
TRUNCATE on the table. A reader holds SELECT and no write privilege. `none`
stands where no role qualifies. Both columns are what the function `expected`
of `tests/data_model/test_ddl.py` returns - the matrix that file's rows hold
the database to on the pinned image.

An Enforced by cell holds one or two parts, and each begins with its marker.
`built:` means the tree holds the assignment: the part cites a
`roles.sql:<line>` anchor, a row of `tests/data_model/test_ddl.py`, or both.
`design:` means the design assigns it and this map cites nothing in the tree
that holds it. No bucket row and no queue row holds a `built:` part.

A privilege cell is `all seven`, `none`, or a list in the order SELECT, INSERT,
UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER.

## The two zones

The two rows are the concept's
(`.specify/assessments/production-console/concept.md:202-205`). Both zones sit
in the data plane.

| Zone | Plane | Writers | Holds | Enforced by |
|---|---|---|---|---|
| `Agent zone` | data plane | agent sessions through the agent gateway; people; workflow board writes; sandbox session-event writers - the DB roles `kroker_agent`, `kroker_gateway`, `kroker_system` and `kroker_harness` | Brain documents; claims, leases and evidence on the board; advisory task status; sandboxes and their branches; experiment code and hypotheses; drafts | built: `roles.sql:58-60`, `roles.sql:63-75`, `roles.sql:82-89`, `roles.sql:96-97`; `test_h12`, `test_c05`; design: the gateway's per-role tool set and quotas (`.specify/assessments/production-console/concept.md:204`) |
| `System zone` | data plane | workflows and system activities; the evaluators; people where the decision is theirs (through the API, as a signal) - the DB role `kroker_system` | verified status and verdicts on tasks and criteria; chain board, capability, disposition and calibration state; gate verdicts and run outcomes (Temporal); the Lab registry, its transitions and metrics; case sets, the hidden set and its generators; lab rules | built: `roles.sql:81-83`; `test_h13`, `test_c11`; design: separate buckets, separate task queues and credentials; no gateway tool writes here (`.specify/assessments/production-console/concept.md:205`) |

## Apart from the zones

Three things the map holds stand outside the concept's two zones.

The control store is the control plane's
(`.specify/specs/027-p7-console/data-model.md:13`). Its 36 tables carry
`control plane` in the Zone column, and the five database roles of the data
plane hold no privilege on any of them.

`secrets.secret` carries `unzoned`. The design gives the schema `secrets` a
writer and no zone (`.specify/specs/027-p7-console/data-model.md:101`), and the
concept names two zones and no third
(`.specify/assessments/production-console/concept.md:202-205`); the map says
the design names none rather than invent one.

`gateway.idempotency_key` likewise carries `unzoned`
(`.specify/specs/027-p7-console/data-model.md:107`): it is the data-plane
gateway's own operational ledger (class D), written and read by
`kroker_gateway` alone.

Content class is the other axis
(`.specify/assessments/production-console/concept.md:180-195`), and it cuts
across the zones. In `control.sql` the column tags count 0 of class A, 10 of
class B, 114 of class C and 112 of class D over 236 column lines; in `data.sql`
the 217 column lines count 210 of class A and 7 of class D
(`gateway.idempotency_key`).

## Schema usage

Usage of a schema is held apart from privileges on its tables. The thirty cells
below are the thirty lines (14 `usage`, 16 `none`) that
`test_c07_the_schema_privileges_are_the_measured_thirty` holds.

| Schema | kroker_control | kroker_agent | kroker_gateway | kroker_system | kroker_secrets | kroker_harness |
|---|---|---|---|---|---|---|
| `public` | usage | usage | usage | usage | usage | usage |
| `agent` | none | usage | usage | usage | none | usage |
| `system` | none | none | usage | usage | none | none |
| `secrets` | none | none | none | none | usage | none |
| `gateway` | none | none | usage | none | none | none |

No role holds CREATE on any schema: no line of `roles.sql` grants it (its
statements are grants of USAGE and of table privileges, and two REVOKEs), and
`test_c10_no_kroker_role_creates_a_table_in_a_schema` holds that on the image.

## Grant profiles

Eleven distinct grant rows stand among the 71 tables - 35 + 1 + 1 + 4 + 1 + 1 +
4 + 1 + 21 + 1 + 1. A profile is one of them, named here so that the tables can
be read by their grants; every table a Tables cell names is held to the six
privilege cells of its row.

| Profile | kroker_control | kroker_agent | kroker_gateway | kroker_system | kroker_secrets | kroker_harness | Tables |
|---|---|---|---|---|---|---|---|
| `control` | all seven | none | none | none | none | none | `company`, `person`, `membership`, `invite`, `pat`, `person_preference`, `bootstrap_link`, `project`, `project_repository`, `deciders`, `chat_thread`, `chat_participant`, `chat_message`, `chat_card`, `definition`, `definition_version`, `definition_draft`, `live_pointer`, `proposal`, `automation`, `connection`, `binding`, `agent_access_grant`, `model_source`, `model_routing`, `budget`, `agent_connection`, `quota_setting`, `brain_space_setting`, `licence`, `event_hint`, `idempotency_key`, `data_plane_heartbeat`, `sign_in_session`, `sign_in_request` |
| `audit` | SELECT, INSERT | none | none | none | none | none | `audit_entry` |
| `board-task` | none | SELECT, INSERT, UPDATE | SELECT, UPDATE | SELECT, INSERT, UPDATE | none | none | `agent.board_task` |
| `board` | none | SELECT, INSERT, UPDATE | SELECT | SELECT | none | none | `agent.task_evidence`, `agent.task_advisory_status`, `agent.quota_counter`, `agent.lab_proposal` |
| `claim` | none | SELECT, INSERT, UPDATE | SELECT, INSERT, UPDATE | SELECT, INSERT, UPDATE | none | none | `agent.task_claim` |
| `session-event` | none | SELECT, INSERT, UPDATE | SELECT | SELECT | none | INSERT | `agent.session_event` |
| `brain` | none | SELECT, INSERT, UPDATE | SELECT, INSERT, UPDATE | SELECT | none | none | `agent.brain_space`, `agent.brain_document`, `agent.brain_version`, `agent.brain_quarantine` |
| `read-log` | none | INSERT | SELECT, INSERT, UPDATE | SELECT | none | none | `agent.brain_read_log` |
| `verdict` | none | none | SELECT | all seven | none | none | `system.task_verdict`, `system.criterion_verdict`, `system.swarm_history`, `system.lab_experiment`, `system.lab_transition`, `system.lab_metric`, `system.lab_flag`, `system.lab_case_set`, `system.lab_rules_version`, `system.task_state`, `system.board_artifact`, `system.board_artifact_version`, `system.board_event`, `system.chain_evidence`, `system.capability_registry`, `system.capability_identity`, `system.capability_event`, `system.finding_disposition_registry`, `system.finding_disposition`, `system.finding_disposition_event`, `system.gate_calibration` |
| `secret` | none | none | none | none | all seven | none | `secrets.secret` |
| `idempotency` | none | none | all seven | none | none | none | `gateway.idempotency_key` |

## Tables

The 71 tables are the `CREATE TABLE` lines of `control.sql` (36) and `data.sql`
(35), in the files' order.

### Control store (control.sql)

The writer of every control table is `kroker_control` (`roles.sql:18-53` grant
it, table by table), and no other role holds a privilege on any of them. The
proof, once for all 36: `test_h13_the_matrix_of_kroker_control_system_and_secrets_is_the_designs`
holds the matrix, and `test_c11_the_zones_read_apart` holds that the control
reads neither `agent`, `system` nor `gateway`.

| Table | Zone | Writers | Readers | Enforced by |
|---|---|---|---|---|
| `company` | control plane | `kroker_control` | none | built: `roles.sql:18` |
| `person` | control plane | `kroker_control` | none | built: `roles.sql:19` |
| `membership` | control plane | `kroker_control` | none | built: `roles.sql:20` |
| `invite` | control plane | `kroker_control` | none | built: `roles.sql:21` |
| `pat` | control plane | `kroker_control` | none | built: `roles.sql:22` |
| `person_preference` | control plane | `kroker_control` | none | built: `roles.sql:23` |
| `bootstrap_link` | control plane | `kroker_control` | none | built: `roles.sql:24` |
| `project` | control plane | `kroker_control` | none | built: `roles.sql:25` |
| `project_repository` | control plane | `kroker_control` | none | built: `roles.sql:26` |
| `deciders` | control plane | `kroker_control` | none | built: `roles.sql:27` |
| `chat_thread` | control plane | `kroker_control` | none | built: `roles.sql:28` |
| `chat_participant` | control plane | `kroker_control` | none | built: `roles.sql:29` |
| `chat_message` | control plane | `kroker_control` | none | built: `roles.sql:30` |
| `chat_card` | control plane | `kroker_control` | none | built: `roles.sql:31` |
| `definition` | control plane | `kroker_control` | none | built: `roles.sql:32` |
| `definition_version` | control plane | `kroker_control` | none | built: `roles.sql:33` |
| `definition_draft` | control plane | `kroker_control` | none | built: `roles.sql:34` |
| `live_pointer` | control plane | `kroker_control` | none | built: `roles.sql:35` |
| `proposal` | control plane | `kroker_control` | none | built: `roles.sql:36` |
| `automation` | control plane | `kroker_control` | none | built: `roles.sql:37` |
| `connection` | control plane | `kroker_control` | none | built: `roles.sql:38` |
| `binding` | control plane | `kroker_control` | none | built: `roles.sql:39` |
| `agent_access_grant` | control plane | `kroker_control` | none | built: `roles.sql:40` |
| `model_source` | control plane | `kroker_control` | none | built: `roles.sql:41` |
| `model_routing` | control plane | `kroker_control` | none | built: `roles.sql:42` |
| `budget` | control plane | `kroker_control` | none | built: `roles.sql:43` |
| `agent_connection` | control plane | `kroker_control` | none | built: `roles.sql:44` |
| `quota_setting` | control plane | `kroker_control` | none | built: `roles.sql:45` |
| `brain_space_setting` | control plane | `kroker_control` | none | built: `roles.sql:46` |
| `licence` | control plane | `kroker_control` | none | built: `roles.sql:47` |
| `audit_entry` | control plane | `kroker_control` | none | built: `roles.sql:48`, `roles.sql:54` |
| `event_hint` | control plane | `kroker_control` | none | built: `roles.sql:49` |
| `idempotency_key` | control plane | `kroker_control` | none | built: `roles.sql:50` |
| `data_plane_heartbeat` | control plane | `kroker_control` | none | built: `roles.sql:51` |
| `sign_in_session` | control plane | `kroker_control` | none | built: `roles.sql:52` |
| `sign_in_request` | control plane | `kroker_control` | none | built: `roles.sql:53` |

`audit_entry` is append-only (FR-ID-070): `roles.sql:48` grants and
`roles.sql:54` revokes UPDATE, DELETE, TRUNCATE, REFERENCES and TRIGGER,
leaving INSERT and SELECT. `test_h10_audit_entry_is_append_only_for_kroker_control`
and `test_h11_audit_entry_holds_no_update_or_delete_grant_for_any_role` hold
it.

`definition_version` is immutable by the design
(`.specify/specs/027-p7-console/data-model.md:32`). No grant holds that:
`roles.sql:33` gives `kroker_control` all seven privileges on the table, and no
line of `roles.sql` revokes any of them - the file holds two REVOKE lines,
`roles.sql:54` and `roles.sql:60`, both on other tables. The comment at
`control.sql:179` says otherwise: "immutable: no update or delete grant
(T040's roles.sql)".

### Agent zone (data.sql)

The design names the writers
(`.specify/specs/027-p7-console/data-model.md:58`): `kroker_agent` through the
agent gateway, `kroker_gateway` for people's Brain writes and the two person
board writes, `kroker_system` for the workflow's board rows, and
`kroker_harness` for harness session events. The grants stand in four blocks of
`roles.sql`. The agent's block, `roles.sql:58-60`: USAGE on `agent`, SELECT,
INSERT and UPDATE on all its tables, and the REVOKE that leaves
`agent.brain_read_log` INSERT only. The gateway's block, `roles.sql:63-75`:
SELECT on `agent` and `system`, INSERT and UPDATE on the five `brain_*` tables
and `agent.task_claim`, and UPDATE on `agent.board_task`. The system's block,
`roles.sql:81-89`: SELECT on `agent`, INSERT and UPDATE on `agent.board_task`,
and INSERT and UPDATE on `agent.task_claim`. The harness's block,
`roles.sql:96-97`: USAGE on `agent` and INSERT alone on `agent.session_event`.
The proof: `test_h04`, `test_h05` and `test_h06` (the agent refused on `system`,
`secrets` and `gateway`), `test_h07`, `test_h08`, `test_h09`,
`test_h12_the_matrix_of_kroker_agent_and_kroker_gateway_is_the_designs`,
`test_h16`, `test_h17`, `test_c05_the_agents_denial_is_the_schemas`, and
`test_c15`.

| Table | Zone | Writers | Readers | Enforced by |
|---|---|---|---|---|
| `agent.board_task` | agent | `kroker_agent`, `kroker_gateway`, `kroker_system` | none | built: `roles.sql:58-60`, `roles.sql:63-75`, `roles.sql:81-89` |
| `agent.task_claim` | agent | `kroker_agent`, `kroker_gateway`, `kroker_system` | none | built: `roles.sql:58-60`, `roles.sql:63-75`, `roles.sql:81-89` |
| `agent.task_evidence` | agent | `kroker_agent` | `kroker_gateway`, `kroker_system` | built: `roles.sql:58-60`, `roles.sql:63-75`, `roles.sql:81-89` |
| `agent.task_advisory_status` | agent | `kroker_agent` | `kroker_gateway`, `kroker_system` | built: `roles.sql:58-60`, `roles.sql:63-75`, `roles.sql:81-89` |
| `agent.brain_space` | agent | `kroker_agent`, `kroker_gateway` | `kroker_system` | built: `roles.sql:58-60`, `roles.sql:63-75`, `roles.sql:81-89` |
| `agent.brain_document` | agent | `kroker_agent`, `kroker_gateway` | `kroker_system` | built: `roles.sql:58-60`, `roles.sql:63-75`, `roles.sql:81-89` |
| `agent.brain_version` | agent | `kroker_agent`, `kroker_gateway` | `kroker_system` | built: `roles.sql:58-60`, `roles.sql:63-75`, `roles.sql:81-89` |
| `agent.brain_quarantine` | agent | `kroker_agent`, `kroker_gateway` | `kroker_system` | built: `roles.sql:58-60`, `roles.sql:63-75`, `roles.sql:81-89` |
| `agent.brain_read_log` | agent | `kroker_agent`, `kroker_gateway` | `kroker_system` | built: `roles.sql:58-60`, `roles.sql:63-75`, `roles.sql:81-89` |
| `agent.quota_counter` | agent | `kroker_agent` | `kroker_gateway`, `kroker_system` | built: `roles.sql:58-60`, `roles.sql:63-75`, `roles.sql:81-89` |
| `agent.session_event` | agent | `kroker_agent`, `kroker_harness` | `kroker_gateway`, `kroker_system` | built: `roles.sql:58-60`, `roles.sql:63-75`, `roles.sql:81-89`, `roles.sql:96-97` |
| `agent.lab_proposal` | agent | `kroker_agent` | `kroker_gateway`, `kroker_system` | built: `roles.sql:58-60`, `roles.sql:63-75`, `roles.sql:81-89` |

### System zone (data.sql)

The writer is `kroker_system` alone
(`.specify/specs/027-p7-console/data-model.md:75`): `roles.sql:81` gives its
USAGE on `system`, and `roles.sql:83` gives all privileges on the schema's
tables. `kroker_gateway` reads (`roles.sql:64`, `roles.sql:66`). The proof:
`test_h09_kroker_gateway_writes_no_other_table_of_agent_or_system`,
`test_h13`, `test_h15`, `test_c11`, `test_c14`.

| Table | Zone | Writers | Readers | Enforced by |
|---|---|---|---|---|
| `system.task_verdict` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.criterion_verdict` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.swarm_history` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.lab_experiment` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.lab_transition` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.lab_metric` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.lab_flag` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.lab_case_set` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.lab_rules_version` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.task_state` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.board_artifact` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.board_artifact_version` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.board_event` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.chain_evidence` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.capability_registry` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.capability_identity` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.capability_event` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.finding_disposition_registry` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.finding_disposition` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.finding_disposition_event` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |
| `system.gate_calibration` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:64`, `roles.sql:66`, `roles.sql:81`, `roles.sql:83` |

### Secrets (data.sql)

The writer is `kroker_secrets` alone
(`.specify/specs/027-p7-console/data-model.md:101`): `roles.sql:92-93`. The
proof: `test_h04`, `test_h05` and `test_h06` (the agent refused on `secrets`),
`test_h13`, `test_c05`.

| Table | Zone | Writers | Readers | Enforced by |
|---|---|---|---|---|
| `secrets.secret` | unzoned | `kroker_secrets` | none | built: `roles.sql:92-93` |

### Gateway (data.sql)

The writer is `kroker_gateway` alone
(`.specify/specs/027-p7-console/data-model.md:107`): `roles.sql:77-78`. The
proof: `test_h04`, `test_h05`, `test_h06`, `test_h12`, `test_h18`, `test_c11`,
`test_c16`.

| Table | Zone | Writers | Readers | Enforced by |
|---|---|---|---|---|
| `gateway.idempotency_key` | unzoned | `kroker_gateway` | none | built: `roles.sql:77-78` |

## Buckets

The six buckets are the design's
(`.specify/specs/027-p7-console/data-model.md:120-125`). None is in the tree:
the names `brain-bodies`, `lab-cases` and `lab-hidden` occur in no tracked file
outside the specification, the historical records (`docs/superpowers/`), the
vendored data (`benchmarks/` and the fixture schemas) and this map; of the
other three the map says only that they are the design's names - `artifacts`,
`payloads` and `sessions` are common words. No object-store bucket of the
design is named in `src/*.py`: `brain-bodies`, `lab-cases` and `lab-hidden`
occur in none of its files, and `artifacts`, `payloads` and `sessions` appear
there only as common words.

| Bucket | Zone | Writers | Enforced by |
|---|---|---|---|
| `artifacts` | agent-adjacent (class A) | workers write; gateway reads for browsers | design: the design's row (`.specify/specs/027-p7-console/data-model.md:120`) names the readers and the writers alone |
| `payloads` | — | workflow payload offload (all clients) | design: the design's row (`.specify/specs/027-p7-console/data-model.md:121`) names the readers and the writers alone |
| `sessions` | agent | session snapshots at checkpoints | design: the design's row (`.specify/specs/027-p7-console/data-model.md:122`) names the readers and the writers alone |
| `brain-bodies` | agent | Brain version bodies (content-addressed) | design: the design's row (`.specify/specs/027-p7-console/data-model.md:123`) names the readers and the writers alone |
| `lab-cases` | system | evaluator only; sandboxes and agent gateway have no credential (FR-PLT-012) | design: zone `system` (`.specify/specs/027-p7-console/data-model.md:124`); "evaluator only; sandboxes and agent gateway have no credential (FR-PLT-012)"; the zones' rule, "separate buckets" (`.specify/assessments/production-console/concept.md:205`, `:217-220`) |
| `lab-hidden` | system | hidden evaluator only (FR-LAB-006) | design: zone `system` (`.specify/specs/027-p7-console/data-model.md:125`); "hidden evaluator only (FR-LAB-006)"; the zones' rule, "separate buckets" (`.specify/assessments/production-console/concept.md:205`, `:217-220`) |

## Queues

The eight queues are the concept's
(`.specify/assessments/production-console/concept.md:975-982`); the Polled by
column is the concept's worker process (`:1004-1008`, `:1020-1024`). None is in
the tree: no queue of the eight names is in `src/*.py`. Today's queues are
`ai-sdlc` (`src/sdlc/task_queue.py`) and `ai-sdlc-harness`
(`src/sdlc/pools.py:38`). `src/` holds 130 `@activity.defn` lines, 125 of
them decorators; the activity to class map is [queues.md](queues.md), held
to the tree by `tests/contracts/test_queue_map.py` and its refusals in
`tests/contracts/test_queue_map_chaos.py`.

The concept states one rule for writing to a system-zone queue: "Agent gateway
and sandbox credentials cannot schedule on `kroker-eval` or `kroker-hidden`;
only `kroker-orchestrator` workflows do", enforced by "Temporal authorization
on the namespace (mTLS identities per worker deployment)" in `prod`
(`.specify/assessments/production-console/concept.md:1030-1034`). That is
design; nothing in the tree holds it.

| Queue | Zone | Runs | Polled by | Enforced by |
|---|---|---|---|---|
| `kroker-orchestrator` | system | workflows only: Graph, Crew, Triage, Tidy-up, Assessment, Benchmark, Deployment, Maintenance, Swarm, AgentSession, AssistantTurn, Lab | `worker-core` | design: the concept's worker credentials for this queue - "Temporal only" (`.specify/assessments/production-console/concept.md:975`) |
| `kroker-light` | system | light I/O: event hints to ingest, notifications, store and board writes, control-plane lookups | `worker-core` | design: the concept's worker credentials for this queue - "ingest token, data DB (`kroker_system`)" (`.specify/assessments/production-console/concept.md:976`) |
| `kroker-llm` | agent | tool-less LLM role calls: critics, summaries, the chat assistant's turn | `worker-core` | design: the concept's worker credentials for this queue - "model keys" (`.specify/assessments/production-console/concept.md:977`) |
| `kroker-repo-read` | agent | ReAct roles with read-only, commit-pinned repo tools | `worker-repo-read` | design: the concept's worker credentials for this queue - "model keys, read-only git" (`.specify/assessments/production-console/concept.md:978`) |
| `kroker-sandbox` | boundary | today's harness class: sandbox launch, harness CLIs, tests, lint, scans, PRs, deploys, verification of swarm evidence | `worker-sandbox` | design: the concept's worker credentials for this queue - "container runtime, per-task git credentials" (`.specify/assessments/production-console/concept.md:979`) |
| `kroker-memory` | agent | recall, retain, reflect, Brain → Hindsight ingestion | `worker-core` | design: the concept's worker credentials for this queue - "Hindsight" (`.specify/assessments/production-console/concept.md:980`) |
| `kroker-eval` | system | Lab evaluator: anti-gaming gates, dev and validation runs, scoring | `worker-eval` | design: the concept's worker credentials for this queue - "registry, case-set bucket, its own runtime" (`.specify/assessments/production-console/concept.md:981`); agent gateway and sandbox credentials cannot schedule here - Temporal authorization on the namespace in `prod` (`.specify/assessments/production-console/concept.md:1030-1034`) |
| `kroker-hidden` | system | hidden evaluator | `worker-hidden` | design: the concept's worker credentials for this queue - "hidden-set bucket, held by nothing else" (`.specify/assessments/production-console/concept.md:982`); agent gateway and sandbox credentials cannot schedule here - Temporal authorization on the namespace in `prod` (`.specify/assessments/production-console/concept.md:1030-1034`) |

## What nothing holds yet

Three parts of this map carry a `design:` part alone, and a reader of the tree
finds none of them:

- the six buckets: no object-store bucket is named in `src/*.py`;
- the eight queues: today's queues are `ai-sdlc` and `ai-sdlc-harness`;
- the activity to class map in code: the map is in the tree
  ([queues.md](queues.md)) and nothing routes by it.

A fourth is in the tree and held by no check: the immutability of
`definition_version`, which the design states and no grant enforces (under
Control store above).
