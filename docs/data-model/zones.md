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
the control store's 34 tables - the default schema `public`, as `control.sql`
and `roles.sql` write them - and `schema.name` for the data store's 22, as
`data.sql` writes them. A bucket's and a queue's key is its bare name.

A table row's Zone cell is one of four values. `control plane` marks the
control store. `agent` and `system` are the concept's two zones, both in the
data plane (`.specify/assessments/production-console/concept.md:199-200`).
`unzoned` marks the one table that the design gives a writer and no zone.

Writers and Readers name database roles in backticks, comma-separated, in one
order: `kroker_control`, `kroker_agent`, `kroker_gateway`, `kroker_system`,
`kroker_secrets`. A writer holds INSERT, UPDATE, DELETE or TRUNCATE on the
table. A reader holds SELECT and no write privilege. `none` stands where no
role qualifies. Both columns are what the function `expected` of
`tests/data_model/test_ddl.py` returns - the matrix that file's rows hold the
database to on the pinned image.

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
| `Agent zone` | data plane | agent sessions through the agent gateway; people - the DB roles `kroker_agent` and `kroker_gateway` | Brain documents; claims, leases and evidence on the board; advisory task status; sandboxes and their branches; experiment code and hypotheses; drafts | built: `roles.sql:55-57`, `roles.sql:60-68`; `test_h12`, `test_c05`; design: the gateway's per-role tool set and quotas (`.specify/assessments/production-console/concept.md:204`) |
| `System zone` | data plane | workflows and system activities; the evaluators; people where the decision is theirs (through the API, as a signal) - the DB role `kroker_system` | verified status and verdicts on tasks and criteria; gate verdicts and run outcomes (Temporal); the Lab registry, its transitions and metrics; case sets, the hidden set and its generators; lab rules | built: `roles.sql:71-75`; `test_h13`, `test_c11`; design: separate buckets, separate task queues and credentials; no gateway tool writes here (`.specify/assessments/production-console/concept.md:205`) |

## Apart from the zones

Two things the map holds stand outside the concept's two zones.

The control store is the control plane's
(`.specify/specs/027-p7-console/data-model.md:13`). Its 34 tables carry
`control plane` in the Zone column, and the four database roles of the data
plane hold no privilege on any of them.

`secrets.secret` carries `unzoned`. The design gives the schema `secrets` a
writer and no zone (`.specify/specs/027-p7-console/data-model.md:87`), and the
concept names two zones and no third
(`.specify/assessments/production-console/concept.md:202-205`); the map says
the design names none rather than invent one.

Content class is the other axis
(`.specify/assessments/production-console/concept.md:180-195`), and it cuts
across the zones. In `control.sql` the column tags count 0 of class A, 10 of
class B, 111 of class C and 95 of class D over 216 column lines; in `data.sql`
all 125 column lines are class A.

## Schema usage

Usage of a schema is held apart from privileges on its tables. The twenty cells
below are the twenty lines that `test_c07_the_schema_privileges_are_the_measured_twenty`
holds.

| Schema | kroker_control | kroker_agent | kroker_gateway | kroker_system | kroker_secrets |
|---|---|---|---|---|---|
| `public` | usage | usage | usage | usage | usage |
| `agent` | none | usage | usage | usage | none |
| `system` | none | none | usage | usage | none |
| `secrets` | none | none | none | none | usage |

No role holds CREATE on any schema: no line of `roles.sql` grants it (its
statements are grants of USAGE and of table privileges, and two REVOKEs), and
`test_c10_no_kroker_role_creates_a_table_in_a_schema` holds that on the image.

## Grant profiles

Eight distinct grant rows stand among the 56 tables - 33 + 1 + 6 + 1 + 4 + 1 +
9 + 1. A profile is one of them, named here so that the tables can be read by
their grants; every table a Tables cell names is held to the five privilege
cells of its row.

| Profile | kroker_control | kroker_agent | kroker_gateway | kroker_system | kroker_secrets | Tables |
|---|---|---|---|---|---|---|
| `control` | all seven | none | none | none | none | `company`, `person`, `membership`, `invite`, `pat`, `person_preference`, `bootstrap_link`, `project`, `project_repository`, `deciders`, `chat_thread`, `chat_participant`, `chat_message`, `chat_card`, `definition`, `definition_version`, `definition_draft`, `live_pointer`, `proposal`, `automation`, `connection`, `binding`, `agent_access_grant`, `model_source`, `model_routing`, `budget`, `agent_connection`, `quota_setting`, `brain_space_setting`, `licence`, `event_hint`, `idempotency_key`, `data_plane_heartbeat` |
| `audit` | SELECT, INSERT | none | none | none | none | `audit_entry` |
| `board` | none | SELECT, INSERT, UPDATE | SELECT | SELECT | none | `agent.board_task`, `agent.task_evidence`, `agent.task_advisory_status`, `agent.quota_counter`, `agent.session_event`, `agent.lab_proposal` |
| `claim` | none | SELECT, INSERT, UPDATE | SELECT | SELECT, UPDATE | none | `agent.task_claim` |
| `brain` | none | SELECT, INSERT, UPDATE | SELECT, INSERT, UPDATE | SELECT | none | `agent.brain_space`, `agent.brain_document`, `agent.brain_version`, `agent.brain_quarantine` |
| `read-log` | none | INSERT | SELECT, INSERT, UPDATE | SELECT | none | `agent.brain_read_log` |
| `verdict` | none | none | SELECT | all seven | none | `system.task_verdict`, `system.criterion_verdict`, `system.swarm_history`, `system.lab_experiment`, `system.lab_transition`, `system.lab_metric`, `system.lab_flag`, `system.lab_case_set`, `system.lab_rules_version` |
| `secret` | none | none | none | none | all seven | `secrets.secret` |

## Tables

The 56 tables are the `CREATE TABLE` lines of `control.sql` (34) and `data.sql`
(22), in the files' order.

### Control store (control.sql)

The writer of every control table is `kroker_control` (`roles.sql:17-50` grant
it, table by table), and no other role holds a privilege on any of them. The
proof, once for all 34: `test_h13_the_matrix_of_kroker_control_system_and_secrets_is_the_designs`
holds the matrix, and `test_c11_the_zones_read_apart` holds that the control
reads neither `agent` nor `system`.

| Table | Zone | Writers | Readers | Enforced by |
|---|---|---|---|---|
| `company` | control plane | `kroker_control` | none | built: `roles.sql:17` |
| `person` | control plane | `kroker_control` | none | built: `roles.sql:18` |
| `membership` | control plane | `kroker_control` | none | built: `roles.sql:19` |
| `invite` | control plane | `kroker_control` | none | built: `roles.sql:20` |
| `pat` | control plane | `kroker_control` | none | built: `roles.sql:21` |
| `person_preference` | control plane | `kroker_control` | none | built: `roles.sql:22` |
| `bootstrap_link` | control plane | `kroker_control` | none | built: `roles.sql:23` |
| `project` | control plane | `kroker_control` | none | built: `roles.sql:24` |
| `project_repository` | control plane | `kroker_control` | none | built: `roles.sql:25` |
| `deciders` | control plane | `kroker_control` | none | built: `roles.sql:26` |
| `chat_thread` | control plane | `kroker_control` | none | built: `roles.sql:27` |
| `chat_participant` | control plane | `kroker_control` | none | built: `roles.sql:28` |
| `chat_message` | control plane | `kroker_control` | none | built: `roles.sql:29` |
| `chat_card` | control plane | `kroker_control` | none | built: `roles.sql:30` |
| `definition` | control plane | `kroker_control` | none | built: `roles.sql:31` |
| `definition_version` | control plane | `kroker_control` | none | built: `roles.sql:32` |
| `definition_draft` | control plane | `kroker_control` | none | built: `roles.sql:33` |
| `live_pointer` | control plane | `kroker_control` | none | built: `roles.sql:34` |
| `proposal` | control plane | `kroker_control` | none | built: `roles.sql:35` |
| `automation` | control plane | `kroker_control` | none | built: `roles.sql:36` |
| `connection` | control plane | `kroker_control` | none | built: `roles.sql:37` |
| `binding` | control plane | `kroker_control` | none | built: `roles.sql:38` |
| `agent_access_grant` | control plane | `kroker_control` | none | built: `roles.sql:39` |
| `model_source` | control plane | `kroker_control` | none | built: `roles.sql:40` |
| `model_routing` | control plane | `kroker_control` | none | built: `roles.sql:41` |
| `budget` | control plane | `kroker_control` | none | built: `roles.sql:42` |
| `agent_connection` | control plane | `kroker_control` | none | built: `roles.sql:43` |
| `quota_setting` | control plane | `kroker_control` | none | built: `roles.sql:44` |
| `brain_space_setting` | control plane | `kroker_control` | none | built: `roles.sql:45` |
| `licence` | control plane | `kroker_control` | none | built: `roles.sql:46` |
| `audit_entry` | control plane | `kroker_control` | none | built: `roles.sql:47`, `roles.sql:51` |
| `event_hint` | control plane | `kroker_control` | none | built: `roles.sql:48` |
| `idempotency_key` | control plane | `kroker_control` | none | built: `roles.sql:49` |
| `data_plane_heartbeat` | control plane | `kroker_control` | none | built: `roles.sql:50` |

`audit_entry` is append-only (FR-ID-070): `roles.sql:47` grants and
`roles.sql:51` revokes UPDATE, DELETE, TRUNCATE, REFERENCES and TRIGGER,
leaving INSERT and SELECT. `test_h10_audit_entry_is_append_only_for_kroker_control`
and `test_h11_audit_entry_holds_no_update_or_delete_grant_for_any_role` hold
it.

`definition_version` is immutable by the design
(`.specify/specs/027-p7-console/data-model.md:32`). No grant holds that:
`roles.sql:32` gives `kroker_control` all seven privileges on the table, and no
line of `roles.sql` revokes any of them - the file holds two REVOKE lines,
`roles.sql:51` and `roles.sql:57`, both on other tables. The comment at
`control.sql:179` says otherwise: "immutable: no update or delete grant
(T040's roles.sql)".

### Agent zone (data.sql)

The design names the writers
(`.specify/specs/027-p7-console/data-model.md:56`): `kroker_agent` through the
agent gateway, and `kroker_gateway` for people's Brain writes. The grants stand
in three blocks of `roles.sql`. The agent's block, `roles.sql:55-57`: USAGE on
`agent`, SELECT, INSERT and UPDATE on all its tables, and the REVOKE that
leaves `agent.brain_read_log` INSERT only. The gateway's block,
`roles.sql:60-68`: SELECT on `agent` and `system`, INSERT and UPDATE on the
five `brain_*` tables. The system's block, `roles.sql:71-75`: SELECT on
`agent`, and UPDATE on `agent.task_claim` - which makes `kroker_system` a
writer of that one table. The proof: `test_h04`, `test_h05` and `test_h06`
(the agent refused on `system` and `secrets`), `test_h07`, `test_h08`,
`test_h09`, `test_h12_the_matrix_of_kroker_agent_and_kroker_gateway_is_the_designs`,
and `test_c05_the_agents_denial_is_the_schemas`.

| Table | Zone | Writers | Readers | Enforced by |
|---|---|---|---|---|
| `agent.board_task` | agent | `kroker_agent` | `kroker_gateway`, `kroker_system` | built: `roles.sql:55-57`, `roles.sql:60-68`, `roles.sql:71-75` |
| `agent.task_claim` | agent | `kroker_agent`, `kroker_system` | `kroker_gateway` | built: `roles.sql:55-57`, `roles.sql:60-68`, `roles.sql:71-75` |
| `agent.task_evidence` | agent | `kroker_agent` | `kroker_gateway`, `kroker_system` | built: `roles.sql:55-57`, `roles.sql:60-68`, `roles.sql:71-75` |
| `agent.task_advisory_status` | agent | `kroker_agent` | `kroker_gateway`, `kroker_system` | built: `roles.sql:55-57`, `roles.sql:60-68`, `roles.sql:71-75` |
| `agent.brain_space` | agent | `kroker_agent`, `kroker_gateway` | `kroker_system` | built: `roles.sql:55-57`, `roles.sql:60-68`, `roles.sql:71-75` |
| `agent.brain_document` | agent | `kroker_agent`, `kroker_gateway` | `kroker_system` | built: `roles.sql:55-57`, `roles.sql:60-68`, `roles.sql:71-75` |
| `agent.brain_version` | agent | `kroker_agent`, `kroker_gateway` | `kroker_system` | built: `roles.sql:55-57`, `roles.sql:60-68`, `roles.sql:71-75` |
| `agent.brain_quarantine` | agent | `kroker_agent`, `kroker_gateway` | `kroker_system` | built: `roles.sql:55-57`, `roles.sql:60-68`, `roles.sql:71-75` |
| `agent.brain_read_log` | agent | `kroker_agent`, `kroker_gateway` | `kroker_system` | built: `roles.sql:55-57`, `roles.sql:60-68`, `roles.sql:71-75` |
| `agent.quota_counter` | agent | `kroker_agent` | `kroker_gateway`, `kroker_system` | built: `roles.sql:55-57`, `roles.sql:60-68`, `roles.sql:71-75` |
| `agent.session_event` | agent | `kroker_agent` | `kroker_gateway`, `kroker_system` | built: `roles.sql:55-57`, `roles.sql:60-68`, `roles.sql:71-75` |
| `agent.lab_proposal` | agent | `kroker_agent` | `kroker_gateway`, `kroker_system` | built: `roles.sql:55-57`, `roles.sql:60-68`, `roles.sql:71-75` |

### System zone (data.sql)

The writer is `kroker_system` alone
(`.specify/specs/027-p7-console/data-model.md:73`): `roles.sql:71` gives its
USAGE on `system`, and `roles.sql:73` gives all privileges on the schema's
tables. `kroker_gateway` reads (`roles.sql:61`, `roles.sql:63`). The proof:
`test_h09_kroker_gateway_writes_no_other_table_of_agent_or_system`,
`test_h13`, `test_c11`.

| Table | Zone | Writers | Readers | Enforced by |
|---|---|---|---|---|
| `system.task_verdict` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:61`, `roles.sql:63`, `roles.sql:71`, `roles.sql:73` |
| `system.criterion_verdict` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:61`, `roles.sql:63`, `roles.sql:71`, `roles.sql:73` |
| `system.swarm_history` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:61`, `roles.sql:63`, `roles.sql:71`, `roles.sql:73` |
| `system.lab_experiment` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:61`, `roles.sql:63`, `roles.sql:71`, `roles.sql:73` |
| `system.lab_transition` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:61`, `roles.sql:63`, `roles.sql:71`, `roles.sql:73` |
| `system.lab_metric` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:61`, `roles.sql:63`, `roles.sql:71`, `roles.sql:73` |
| `system.lab_flag` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:61`, `roles.sql:63`, `roles.sql:71`, `roles.sql:73` |
| `system.lab_case_set` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:61`, `roles.sql:63`, `roles.sql:71`, `roles.sql:73` |
| `system.lab_rules_version` | system | `kroker_system` | `kroker_gateway` | built: `roles.sql:61`, `roles.sql:63`, `roles.sql:71`, `roles.sql:73` |

### Secrets (data.sql)

The writer is `kroker_secrets` alone
(`.specify/specs/027-p7-console/data-model.md:87`): `roles.sql:78-79`. The
proof: `test_h04`, `test_h05` and `test_h06` (the agent refused on `secrets`),
`test_h13`, `test_c05`.

| Table | Zone | Writers | Readers | Enforced by |
|---|---|---|---|---|
| `secrets.secret` | unzoned | `kroker_secrets` | none | built: `roles.sql:78-79` |

## Buckets

The six buckets are the design's
(`.specify/specs/027-p7-console/data-model.md:97-102`). None is in the tree:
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
| `artifacts` | agent-adjacent (class A) | workers write; gateway reads for browsers | design: the design's row (`.specify/specs/027-p7-console/data-model.md:97`) names the readers and the writers alone |
| `payloads` | — | workflow payload offload (all clients) | design: the design's row (`.specify/specs/027-p7-console/data-model.md:98`) names the readers and the writers alone |
| `sessions` | agent | session snapshots at checkpoints | design: the design's row (`.specify/specs/027-p7-console/data-model.md:99`) names the readers and the writers alone |
| `brain-bodies` | agent | Brain version bodies (content-addressed) | design: the design's row (`.specify/specs/027-p7-console/data-model.md:100`) names the readers and the writers alone |
| `lab-cases` | system | evaluator only; sandboxes and agent gateway have no credential (FR-PLT-012) | design: zone `system` (`.specify/specs/027-p7-console/data-model.md:101`); "evaluator only; sandboxes and agent gateway have no credential (FR-PLT-012)"; the zones' rule, "separate buckets" (`.specify/assessments/production-console/concept.md:205`, `:217-220`) |
| `lab-hidden` | system | hidden evaluator only (FR-LAB-006) | design: zone `system` (`.specify/specs/027-p7-console/data-model.md:102`); "hidden evaluator only (FR-LAB-006)"; the zones' rule, "separate buckets" (`.specify/assessments/production-console/concept.md:205`, `:217-220`) |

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
