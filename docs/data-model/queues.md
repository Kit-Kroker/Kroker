# Queues: the activity → queue class map

## How to read this map

This map gives every activity definition under `src/` exactly one of the eight
queue classes of ADR-9's amendment (`docs/adr.md:101-114`). It is the queue
map R-17 asks for (`.specify/specs/027-p7-console/research.md:210-216`): one
row per activity, and the activities P7 adds marked `planned`. The eight
classes are the zone map's queue table ([zones.md](zones.md)); their Zone and
Runs cells are copied from it, and the test refuses a difference.

An activity is a function under `src/` decorated with `@activity.defn`, bare
or a call. The walk that builds the live table reads the code by AST, never by
a text search. `src/` holds 136 lines with that text and 131 of them are
decorators; the 131 definitions carry 106 names, because 25 names are defined
twice: in the module that owns the activity and as a fake of the same name in
`src/sdlc/demo/fakes.py`.

A row's key is the registered name, the name Temporal schedules the activity
by: the `name=` keyword of the decorator's call when the call carries one,
else the function's name. The live table holds one row per name, in byte
order. Its `Defined in` cell cites every definition carrying the name at the
line of its `def`, a fake last.

The `Class` cell is bare and names one of the eight. The `By` cell names the
authority that gives the row its class: `built:` cites the line of
`src/sdlc/pools.py` holding the name in `HARNESS_ACTIVITIES` (`:49-84`);
`design:` cites a line of ADR-9's amendment holding the class name. A class's
`Activities` cell counts the live rows of that class.

The class of a live row follows five rules, the first that matches:

- (a) The name is in `HARNESS_ACTIVITIES` (`src/sdlc/pools.py:54-94`):
  `kroker-sandbox` (31 rows), today's harness class renamed
  (`docs/adr.md:105-106`).

- (b) The definition is under `src/sdlc/memory/`: `kroker-memory` (5 rows),
  "recall, retain, reflect, Brain ingestion" (`docs/adr.md:106-107`).

- (c) The definition is one of the LLM role calls: `kroker-llm` (6 rows),
  "tool-less LLM role calls" (`docs/adr.md:104-105`). The 6 are
  `draft_constitution`, `draft_requirements`, `judge_artifact`,
  `plan_research`, `research_subquestion` and `synthesize_brief`. The rule is
  read by code: a role call is a definition whose body, or the body of a
  function of the same module that it names at any depth, loads a name its
  module imports from `pydantic_ai` or `sdlc.agents`. Each of the six reaches
  the model through another function of its module.

- (d) The definition is under `src/sdlc/lab/`, the package the concept names
  for the Lab's "registry, gates, evaluator and hidden-evaluator activities"
  (`.specify/assessments/production-console/concept.md:746`): `kroker-eval` or
  `kroker-hidden`. No row: the tree holds no such package.

- (e) Every other name: `kroker-light` (61 rows), "event hints, notifications,
  store and board writes, control-plane lookups" (`docs/adr.md:103-104`).

`tests/contracts/test_queue_map.py` holds the map to the tree: every
definition's registered name has one row and every row's key is a registered
name, every Class cell is one of the eight, every anchor resolves, the Zone
and Runs cells equal the zone map's, and the `built:` rows are exactly
`HARNESS_ACTIVITIES`. `tests/contracts/test_queue_map_chaos.py` holds the
refusals, each on a copy of this map, never on the tree's file.

## The eight classes

| Class | Zone | Runs | Activities |
| --- | --- | --- | --- |
| `kroker-orchestrator` | system | workflows only: Graph, Crew, Triage, Tidy-up, Assessment, Benchmark, Deployment, Maintenance, Swarm, AgentSession, AssistantTurn, Lab | 0 |
| `kroker-light` | system | light I/O: event hints to ingest, notifications, store and board writes, control-plane lookups | 61 |
| `kroker-llm` | agent | tool-less LLM role calls: critics, summaries, the chat assistant's turn | 6 |
| `kroker-repo-read` | agent | ReAct roles with read-only, commit-pinned repo tools | 0 |
| `kroker-sandbox` | boundary | today's harness class: sandbox launch, harness CLIs, tests, lint, scans, PRs, deploys, verification of swarm evidence | 34 |
| `kroker-memory` | agent | recall, retain, reflect, Brain → Hindsight ingestion | 5 |
| `kroker-eval` | system | Lab evaluator: anti-gaming gates, dev and validation runs, scoring | 0 |
| `kroker-hidden` | system | hidden evaluator | 0 |

`kroker-orchestrator` holds workflows only (`docs/adr.md:102-103`): 10 classes
under `src/` carry a `workflow.defn` decorator, and no activity row is in it.
`kroker-repo-read` is for ReAct roles (`docs/adr.md:105`); a role's own
activities are the `agent__*` names described under What the table does not
hold, and none of the 106 names is one, so it holds no row. `kroker-eval` and
`kroker-hidden` hold Lab activities only, which the test reads as definitions
under `src/sdlc/lab/`
(`.specify/assessments/production-console/concept.md:746`); the tree holds no
such package, so both hold no row.

## Activities

One row per registered name, 106 rows, in byte order.

| Activity | Defined in | Class | By |
| --- | --- | --- | --- |
| `apply_session_retention` | `src/sdlc/artifacts/retention.py:35`, `src/sdlc/demo/fakes.py:225` | kroker-light | design: docs/adr.md:103 |
| `assess_risk` | `src/sdlc/assessment/activities.py:810` | kroker-light | design: docs/adr.md:103 |
| `assessment_resolve_tree` | `src/sdlc/assessment/activities.py:118` | kroker-light | design: docs/adr.md:103 |
| `attach_task_evidence` | `src/sdlc/board/activities.py:119`, `src/sdlc/demo/fakes.py:254` | kroker-light | design: docs/adr.md:103 |
| `build_trace_inventory` | `src/sdlc/stages/analyze/activities.py:148`, `src/sdlc/demo/fakes.py:291` | kroker-light | design: docs/adr.md:103 |
| `build_verification_branch` | `src/sdlc/vcs/integration.py:470` | kroker-sandbox | built: src/sdlc/pools.py:70 |
| `cache_get` | `src/sdlc/memoization/activities.py:19` | kroker-light | design: docs/adr.md:103 |
| `cache_put` | `src/sdlc/memoization/activities.py:30` | kroker-light | design: docs/adr.md:103 |
| `calibration_verdict` | `src/sdlc/calibration/activities.py:59` | kroker-light | design: docs/adr.md:103 |
| `capture_watermark` | `src/sdlc/memory/activities.py:158` | kroker-memory | design: docs/adr.md:106 |
| `check_brownfield_delta` | `src/sdlc/stages/context/activities.py:92`, `src/sdlc/demo/fakes.py:137` | kroker-light | design: docs/adr.md:103 |
| `check_test_drift` | `src/sdlc/vcs/git.py:276` | kroker-sandbox | built: src/sdlc/pools.py:77 |
| `checkpoint_round` | `src/sdlc/crew/activities.py:432` | kroker-sandbox | built: src/sdlc/pools.py:76 |
| `classify_repo` | `src/sdlc/stages/context/activities.py:28`, `src/sdlc/demo/fakes.py:130` | kroker-light | design: docs/adr.md:103 |
| `cleanup_run_worktrees` | `src/sdlc/vcs/worktree.py:376` | kroker-sandbox | built: src/sdlc/pools.py:73 |
| `cleanup_stale_branches` | `src/sdlc/vcs/integration.py:319` | kroker-sandbox | built: src/sdlc/pools.py:74 |
| `create_worktree` | `src/sdlc/vcs/worktree.py:279`, `src/sdlc/demo/fakes.py:152` | kroker-sandbox | built: src/sdlc/pools.py:67 |
| `deploy_apply` | `src/sdlc/stages/deploy/activities.py:115`, `src/sdlc/demo/fakes.py:274` | kroker-sandbox | built: src/sdlc/pools.py:93 |
| `deploy_current_version` | `src/sdlc/stages/deploy/activities.py:95`, `src/sdlc/demo/fakes.py:269` | kroker-light | design: docs/adr.md:103 |
| `deploy_rollback` | `src/sdlc/stages/deploy/activities.py:242`, `src/sdlc/demo/fakes.py:286` | kroker-sandbox | built: src/sdlc/pools.py:94 |
| `discover_context` | `src/sdlc/assessment/activities.py:501` | kroker-light | design: docs/adr.md:103 |
| `discover_finalize` | `src/sdlc/assessment/activities.py:684` | kroker-light | design: docs/adr.md:103 |
| `discover_lock` | `src/sdlc/assessment/activities.py:595` | kroker-light | design: docs/adr.md:103 |
| `discover_memo_load` | `src/sdlc/assessment/activities.py:544` | kroker-light | design: docs/adr.md:103 |
| `discover_memo_store` | `src/sdlc/assessment/activities.py:564` | kroker-light | design: docs/adr.md:103 |
| `draft_constitution` | `src/sdlc/stages/constitution/stage.py:218` | kroker-llm | design: docs/adr.md:104 |
| `draft_requirements` | `src/sdlc/stages/requirements/stage.py:226` | kroker-llm | design: docs/adr.md:104 |
| `evaluate_gate` | `src/sdlc/stages/merge/activities.py:303` | kroker-light | design: docs/adr.md:103 |
| `export_run_artifacts` | `src/sdlc/observability/activities.py:26` | kroker-light | design: docs/adr.md:103 |
| `finalize_benchmark_report` | `src/sdlc/benchmarks/report.py:385` | kroker-light | design: docs/adr.md:103 |
| `get_task_diff` | `src/sdlc/vcs/git.py:145`, `src/sdlc/demo/fakes.py:175` | kroker-sandbox | built: src/sdlc/pools.py:81 |
| `grade_oracle` | `src/sdlc/benchmarks/oracle.py:308` | kroker-sandbox | built: src/sdlc/pools.py:85 |
| `is_ancestor` | `src/sdlc/vcs/integration.py:632` | kroker-sandbox | built: src/sdlc/pools.py:83 |
| `judge_artifact` | `src/sdlc/benchmarks/judge.py:316` | kroker-llm | design: docs/adr.md:104 |
| `load_blueprint` | `src/sdlc/assessment/activities.py:781` | kroker-light | design: docs/adr.md:103 |
| `load_case_assets` | `src/sdlc/benchmarks/judge.py:329` | kroker-light | design: docs/adr.md:103 |
| `load_crew` | `src/sdlc/crew/activities.py:526` | kroker-light | design: docs/adr.md:103 |
| `load_diff` | `src/sdlc/artifacts/read.py:86` | kroker-light | design: docs/adr.md:103 |
| `load_dispositions` | `src/sdlc/assessment/activities.py:918` | kroker-light | design: docs/adr.md:103 |
| `load_drift_globs` | `src/sdlc/stages/code/activities.py:140` | kroker-light | design: docs/adr.md:103 |
| `load_session` | `src/sdlc/artifacts/read.py:66` | kroker-light | design: docs/adr.md:103 |
| `measure_code_axis` | `src/sdlc/benchmarks/axis.py:199` | kroker-sandbox | built: src/sdlc/pools.py:78 |
| `measure_coverage` | `src/sdlc/stages/merge/activities.py:110`, `src/sdlc/demo/fakes.py:208` | kroker-sandbox | built: src/sdlc/pools.py:90 |
| `merge_into_integration` | `src/sdlc/vcs/integration.py:446`, `src/sdlc/demo/fakes.py:203` | kroker-sandbox | built: src/sdlc/pools.py:68 |
| `notify` | `src/sdlc/notify/activities.py:31`, `src/sdlc/demo/fakes.py:262` | kroker-light | design: docs/adr.md:103 |
| `open_pull_request` | `src/sdlc/stages/merge/activities.py:294`, `src/sdlc/demo/fakes.py:220` | kroker-sandbox | built: src/sdlc/pools.py:92 |
| `paths_exist` | `src/sdlc/validators/activities.py:18` | kroker-light | design: docs/adr.md:103 |
| `plan_research` | `src/sdlc/stages/research/stage.py:154` | kroker-llm | design: docs/adr.md:104 |
| `prepare_base_worktree` | `src/sdlc/vcs/integration.py:624`, `src/sdlc/demo/fakes.py:147` | kroker-sandbox | built: src/sdlc/pools.py:71 |
| `prepare_crew` | `src/sdlc/crew/activities.py:63` | kroker-sandbox | built: src/sdlc/pools.py:75 |
| `price_usage` | `src/sdlc/pricing.py:56` | kroker-light | design: docs/adr.md:103 |
| `probe_repair_child` | `src/sdlc/maintenance/activities.py:67` | kroker-light | design: docs/adr.md:103 |
| `promote_org_learnings` | `src/sdlc/memory/activities.py:188` | kroker-memory | design: docs/adr.md:106 |
| `publish_artifact_version` | `src/sdlc/board/activities.py:71`, `src/sdlc/demo/fakes.py:235` | kroker-light | design: docs/adr.md:103 |
| `read_committed_bytes` | `src/sdlc/vcs/git.py:302` | kroker-sandbox | built: src/sdlc/pools.py:82 |
| `read_dead_attempt_usage` | `src/sdlc/stages/research/stage.py:407` | kroker-light | design: docs/adr.md:103 |
| `read_round` | `src/sdlc/crew/activities.py:135` | kroker-sandbox | built: src/sdlc/pools.py:80 |
| `recall_snapshot` | `src/sdlc/memory/activities.py:97` | kroker-memory | design: docs/adr.md:106 |
| `record_benchmark` | `src/sdlc/benchmarks/recorder.py:123` | kroker-light | design: docs/adr.md:103 |
| `record_calibration_samples` | `src/sdlc/calibration/activities.py:50` | kroker-light | design: docs/adr.md:103 |
| `reflect` | `src/sdlc/memory/activities.py:172` | kroker-memory | design: docs/adr.md:106 |
| `remove_verification_tree` | `src/sdlc/vcs/integration.py:649` | kroker-sandbox | built: src/sdlc/pools.py:72 |
| `research_subquestion` | `src/sdlc/stages/research/stage.py:399` | kroker-llm | design: docs/adr.md:104 |
| `resolve_provenance` | `src/sdlc/benchmarks/provenance.py:91` | kroker-light | design: docs/adr.md:103 |
| `retain` | `src/sdlc/memory/activities.py:141` | kroker-memory | design: docs/adr.md:106 |
| `risk_memo_load` | `src/sdlc/assessment/activities.py:847` | kroker-light | design: docs/adr.md:103 |
| `risk_memo_store` | `src/sdlc/assessment/activities.py:859` | kroker-light | design: docs/adr.md:103 |
| `run_coding_task` | `src/sdlc/stages/code/activities.py:171`, `src/sdlc/demo/fakes.py:161` | kroker-sandbox | built: src/sdlc/pools.py:57 |
| `run_crew_turn` | `src/sdlc/crew/activities.py:282` | kroker-sandbox | built: src/sdlc/pools.py:58 |
| `run_integration_checks` | `src/sdlc/stages/merge/activities.py:195`, `src/sdlc/demo/fakes.py:213` | kroker-sandbox | built: src/sdlc/pools.py:91 |
| `run_lint` | `src/sdlc/stages/qa/activities.py:572`, `src/sdlc/demo/fakes.py:193` | kroker-sandbox | built: src/sdlc/pools.py:88 |
| `run_test_suite` | `src/sdlc/stages/qa/activities.py:415`, `src/sdlc/demo/fakes.py:188` | kroker-sandbox | built: src/sdlc/pools.py:87 |
| `sandbox_attach` | `src/sdlc/sandbox/activities.py:52` | kroker-sandbox | built: src/sdlc/pools.py:61 |
| `sandbox_checkpoint` | `src/sdlc/sandbox/activities.py:67` | kroker-sandbox | built: src/sdlc/pools.py:62 |
| `sandbox_create` | `src/sdlc/sandbox/activities.py:44` | kroker-sandbox | built: src/sdlc/pools.py:63 |
| `sandbox_restore` | `src/sdlc/sandbox/activities.py:73` | kroker-sandbox | built: src/sdlc/pools.py:64 |
| `sandbox_stop` | `src/sdlc/sandbox/activities.py:60` | kroker-sandbox | built: src/sdlc/pools.py:65 |
| `scan_ci` | `src/sdlc/assessment/activities.py:459` | kroker-light | design: docs/adr.md:103 |
| `scan_config_infra` | `src/sdlc/assessment/activities.py:365` | kroker-light | design: docs/adr.md:103 |
| `scan_coverage` | `src/sdlc/assessment/activities.py:423` | kroker-light | design: docs/adr.md:103 |
| `scan_entrypoints` | `src/sdlc/assessment/activities.py:314` | kroker-light | design: docs/adr.md:103 |
| `scan_frontend` | `src/sdlc/assessment/activities.py:330` | kroker-light | design: docs/adr.md:103 |
| `scan_packages` | `src/sdlc/assessment/activities.py:270` | kroker-light | design: docs/adr.md:103 |
| `scan_schema` | `src/sdlc/assessment/activities.py:291` | kroker-light | design: docs/adr.md:103 |
| `scan_security_static` | `src/sdlc/assessment/activities.py:349` | kroker-light | design: docs/adr.md:103 |
| `scan_sensitivity` | `src/sdlc/assessment/activities.py:386` | kroker-light | design: docs/adr.md:103 |
| `scan_testability` | `src/sdlc/assessment/activities.py:443` | kroker-light | design: docs/adr.md:103 |
| `scan_tests_inventory` | `src/sdlc/assessment/activities.py:405` | kroker-light | design: docs/adr.md:103 |
| `scoped_security_scan` | `src/sdlc/stages/qa/activities.py:728`, `src/sdlc/demo/fakes.py:198` | kroker-sandbox | built: src/sdlc/pools.py:89 |
| `set_task_authoritative` | `src/sdlc/board/activities.py:101`, `src/sdlc/demo/fakes.py:249` | kroker-light | design: docs/adr.md:103 |
| `setup_integration_branch` | `src/sdlc/vcs/integration.py:346`, `src/sdlc/demo/fakes.py:142` | kroker-sandbox | built: src/sdlc/pools.py:69 |
| `smoke_check` | `src/sdlc/stages/deploy/activities.py:185`, `src/sdlc/demo/fakes.py:279` | kroker-sandbox | built: src/sdlc/pools.py:95 |
| `summarize_cell` | `src/sdlc/benchmarks/cell.py:58` | kroker-light | design: docs/adr.md:103 |
| `sync_plan_tasks` | `src/sdlc/board/activities.py:90`, `src/sdlc/demo/fakes.py:244` | kroker-light | design: docs/adr.md:103 |
| `synthesize_brief` | `src/sdlc/stages/research/stage.py:523` | kroker-llm | design: docs/adr.md:104 |
| `triage_baseline` | `src/sdlc/triage/activities.py:109` | kroker-light | design: docs/adr.md:103 |
| `triage_build_probe` | `src/sdlc/triage/activities.py:417` | kroker-sandbox | built: src/sdlc/pools.py:86 |
| `triage_dependencies` | `src/sdlc/triage/activities.py:217` | kroker-light | design: docs/adr.md:103 |
| `triage_misconfig` | `src/sdlc/triage/activities.py:347` | kroker-light | design: docs/adr.md:103 |
| `triage_outliers` | `src/sdlc/triage/activities.py:374` | kroker-light | design: docs/adr.md:103 |
| `triage_resolve_commit` | `src/sdlc/triage/activities.py:65` | kroker-light | design: docs/adr.md:103 |
| `triage_scaffold` | `src/sdlc/triage/activities.py:310` | kroker-light | design: docs/adr.md:103 |
| `triage_secrets` | `src/sdlc/triage/activities.py:131` | kroker-light | design: docs/adr.md:103 |
| `verify_brief_activity` | `src/sdlc/stages/research/verify.py:124` | kroker-light | design: docs/adr.md:103 |
| `verify_discover_refs` | `src/sdlc/assessment/activities.py:756` | kroker-light | design: docs/adr.md:103 |
| `verify_risk_refs` | `src/sdlc/assessment/activities.py:883` | kroker-light | design: docs/adr.md:103 |

## Planned activities

| Activity | Class | Named at | Status |
| --- | --- | --- | --- |
| `publish_event` | kroker-light | `.specify/assessments/production-console/concept.md:832` | planned |

A planned row stands for an activity that a document of record names by
identifier and that no definition carries. The concept names one:
`publish_event`, a participant of the sequence diagram of §13.3 Real-time
(`.specify/assessments/production-console/concept.md:827`), beside the
workflow and the Ingest API (`:832`). Its class is `kroker-light`, whose Runs
cell names "event hints to ingest" (`:976`).

A change request names six more, all `kroker-sandbox` (027 T201;
`.specify/specs/027-p7-console/change-requests/CR-P3-03.md:32-37`): the
sandbox tier of BE-2, `sandbox_create`, `sandbox_attach`,
`sandbox_checkpoint`, `sandbox_restore`, `sandbox_stop` and
`cleanup_stale_branches`. The three track owners signed it on 2026-12-23
(`:85-87`). A planned row takes its class from that class's Runs cell, not
from the five rules above: the rules read the tree, and a planned name is
not in it. Each `Named at` cites the line of the request that holds its
name, and `tests/contracts/test_queue_map.py` holds each of them to its
class, and to that line while the row is planned. A row leaves for the
live table on the day its activity is built (T209, T210, T211): three left
on 2026-12-26, when 027 T209 built `sandbox_create`, `sandbox_attach` and
`sandbox_stop`, and two when T210 built `sandbox_checkpoint` and
`sandbox_restore`, and T211 built `cleanup_stale_branches`: none of the six is left.

The kinds the concept names without an identifier get no row, among them the
Lab's "registry, gates, evaluator and hidden-evaluator activities" (`:746`),
which belong to the package `src/sdlc/lab/`: a row needs a name, and this map
invents none. The map freezes at gate 2 with the programme's other contracts
(`.specify/memory/constitution.md:205`).

## What the table does not hold

The roles' own activities. The worker registers 226 activity names
(`get_worker_activities()`, `src/sdlc/worker.py:162`); 103 of them are the
definitions' and stand in the live table, and the other 123 are
`agent__<role>__<kind>` names built at boot for 19 roles. No `@activity.defn`
line defines them. By last segment they are `model_cancel_suspended_response`
19, `model_compact_messages` 19, `model_request` 19, `model_request_stream`
19, `call_tool` 22, `validate_args` 22, `deep_search` 1, `get_page` 1,
`web_search` 1. By ADR-9 they take their class from `RoleSpec`
(`docs/adr.md:112-113`); the tree carries that as `RoleConfig.queue_class`, by
way of `roles.AGENT_ROLE` (027 T202).

The workflows. 10 classes under `src/` carry a `workflow.defn` decorator;
`kroker-orchestrator` is theirs (`docs/adr.md:102-103`).

## What is built

Two task queues are in the tree: `ai-sdlc` (`src/sdlc/task_queue.py:10`) and
`ai-sdlc-harness` (`src/sdlc/pools.py:42`), and `kroker-light` since 027 T112
(`src/sdlc/pools.py:87`). The harness pool is routed only when
`KROKER_HARNESS_QUEUE` is set; unset or blank means a single pool with routing
off (`src/sdlc/pools.py:518-540`).

The class authority is `pools.py`, and since 027 T202 it holds all eight
classes (`src/sdlc/pools.py:160-307`): a literal set for each class that has
names (`LIGHT_ACTIVITIES` 61, `LLM_ACTIVITIES` 6, `HARNESS_ACTIVITIES` 31, the
sandbox class under its 024 name, and `MEMORY_ACTIVITIES` 5), and an empty set
for `kroker-repo-read`, `kroker-eval` and `kroker-hidden` until their
activities exist. This table and `pools.py` are tested equal, name by name
(`tests/contracts/test_pools_equal_queue_map.py`). A role's own activities
take their class from the role's spec (`RoleConfig.queue_class`: the
registry's `defaults:` block, or the role's own `agent.yaml`). The worker
refuses to boot while an activity it registers has no class
(`src/sdlc/worker.py:343`). The `By` cells keep their history: `built:` still
cites the sandbox class's lines, the first class the tree held.

Since 027 T203 `pools.py` also holds the boot plans of the five worker
processes and the drain (`src/sdlc/pools.py:711-982`): `core` polls
`kroker-orchestrator`, `kroker-light`, `kroker-llm` and `kroker-memory`, and
`repo-read`, `sandbox`, `eval` and `hidden` their own class; a process keeps the
old queues served until the last run that can reach them closes.
`KROKER_WORKER_PROCESS` names the process to boot; unset, the worker boots on the
pool topology of 024 (`worker.main` reads the one `pools.boot_from_env`).

Nothing routes by this table. The queue map freezes the activity to class
mapping only (`.specify/specs/027-p7-console/plan.md:98`).

## Where the rules come from

- R-17, the queue map: `.specify/specs/027-p7-console/research.md:210-216`.

- ADR-9, two worker pools by capability (`docs/adr.md:94`), and its amendment
  of eight task queues (`docs/adr.md:101-114`), which makes `pools.py` the
  single authority (`docs/adr.md:112-113`).

- The constitution: every activity has exactly one queue class, defined in one
  authority (`.specify/memory/constitution.md:96-97`); the map freezes at gate
  2 (`:205`).

- The concept, `.specify/assessments/production-console/concept.md`: §14.4,
  task queues and worker processes (`:960-1050`); the package `src/sdlc/lab/`
  (`:746`); `publish_event` (`:832`).

- The plan, `.specify/specs/027-p7-console/plan.md`: this file (`:150`); the
  directory of the fast tests (`:163`); "queue map covers every activity"
  (`:243`); BE-2 (`:266`).

- The tree's class authority today: `src/sdlc/pools.py:3-25` (the rule of the
  harness class), `:49-84` (the sandbox class's set) and `:160-307` (the eight
  classes).

- The documentation rules (`docs/documentation-rules.md:159-167`), and the
  rule that a document changes in the commit of the code it describes
  (`:102-111`).
