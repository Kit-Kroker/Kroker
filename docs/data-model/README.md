# The data model

`docs/data-model/` holds the data model's DDL and its two maps. This page says
what is frozen in the directory, how each file in it is checked, how to run
those checks, how a file changes, what no check reads, and where the rules
come from. The maps are [zones.md](zones.md), the zone map, and
[queues.md](queues.md), the activity to queue class map.

## What is frozen here

The constitution makes the data model a contract. At gate 2 it freezes with
its zones and DB roles, among all the programme's contracts
(`.specify/memory/constitution.md:200-206`), and after that gate it changes
only by a change request (`:223-224`).

What the directory fixes is the design's to say
(`.specify/specs/027-p7-console/data-model.md:9-11`): which tables exist,
where, their class and zone, their writers, and their invariants. The DDL
carries three of those invariants in a form a test can count. Every
control-store row carries `company_id` (`data-model.md:11`). No class-A column
exists in the control store (`:54`): of its 236 column lines, 10 are class B,
114 are class C and 112 are class D. The ten class-B columns are `project.name`,
`project.goal`, `project.description`, `chat_thread.title`,
`chat_message.text`, `chat_card.rows`, `proposal.now`, `proposal.proposed`,
`proposal.why` and `automation.name`. Of the data store's 217 column lines,
210 are class A and 7 are class D (`gateway.idempotency_key`).

The directory is living documentation: a document in it moves with the design
and the DDL it describes, in one commit (`docs/documentation-rules.md:102-111`).

## The files and what checks each

| File          | Holds                                                                                                                                                    | Checked by                                                                                                                                                           | Rows           | Needs                                                                                                                                                                |
| ------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `control.sql` | the control store: 36 tables in the default schema `public`                                                                                              | `pytest tests/data_model/test_annotations.py -q`, `pytest tests/contracts/test_class_b_columns.py -q`, and with the other two `pytest -m docker tests/data_model -q` | 40, 22, and 37 | nothing beyond the repository for the fast test - a line grammar on the standard library (`tests/data_model/annotations.py`); the docker test needs `docker` on PATH |
| `data.sql`    | the data store: the schemas `agent`, `system`, `secrets` and `gateway`, and 35 tables                                                                    | `pytest tests/data_model/test_annotations_data.py -q`, and with the other two `pytest -m docker tests/data_model -q`                                                 | 35, and 37     | the same                                                                                                                                                             |
| `roles.sql`   | the six database roles and their grants                                                                                                                  | `pytest tests/data_model/test_annotations_data.py -q`, and with the other two `pytest -m docker tests/data_model -q`                                                 | 35, and 37     | the same                                                                                                                                                             |
| `zones.md`    | the zone map: every table, bucket and queue with its zone, its writers and what enforces the assignment                                                  | `python scripts/check_file_size.py --full`                                                                                                                           | -              | nothing - the ceiling alone                                                                                                                                          |
| `queues.md`   | the queue map: every activity definition under `src/` with one of the eight queue classes, and one activity the concept names that no definition carries | `pytest tests/contracts/test_queue_map.py tests/contracts/test_queue_map_chaos.py -q`                                                                                | 66             | nothing beyond the repository - a walk and a reader on the standard library, and the leaf `sdlc.pools` (`src/sdlc/pools.py:23`)                                      |
| `README.md`   | this page                                                                                                                                                | `python scripts/check_file_size.py --full`                                                                                                                           | -              | the ceiling alone                                                                                                                                                    |

The docker test reads the three SQL files together. It is
`tests/data_model/test_ddl.py`, marked `docker`, and it has two files: itself
and `tests/data_model/conftest.py`. Its fixture `pg` (`conftest.py:116`)
starts one disposable container per module, of the image `postgres:16.16`
(`:22`), run with `--rm` (`:124`) and `POSTGRES_HOST_AUTH_METHOD=trust`
(`:128`). The three files are mounted read-only at `/ddl`
(`{DDL_DIR}:/ddl:ro`, `:130`) and applied in one pass, in the order of
`FILES` (`:23`) - `control.sql`, `data.sql`, `roles.sql` - with
`ON_ERROR_STOP=1` (`:76`); the fixture waits for the server to be ready, up
to 30 tries (`:25`). Without `docker` on PATH the file is skipped
(`tests/data_model/test_ddl.py:19`).

## How to run the checks

Six commands, each run from the repository's root.

The first fast test reads `control.sql` by a line grammar and reports
`40 passed`:

```
pytest tests/data_model/test_annotations.py -q
```

The second reads `data.sql` and `roles.sql` the same way and reports
`35 passed`:

```
pytest tests/data_model/test_annotations_data.py -q
```

The docker test applies the three files to the container and reports
`37 passed, 75 deselected`:

```
pytest -m docker tests/data_model -q
```

The ceiling counts lines against the repository's limit of 1000 per file; it
prints nothing and exits 0:

```
python scripts/check_file_size.py --full
```

The fifth walks every activity definition under `src/`, reads `queues.md`
against the tree and puts each refusal on a copy of it; its 66 rows pass:

```
pytest tests/contracts/test_queue_map.py tests/contracts/test_queue_map_chaos.py -q
```

The sixth reads `control.sql` through the first test's reader and the control
plane's documents under `api/control-plane/`, and checks that every class-B
column has a field marked `x-kroker-content-class: B` there; its 22 rows report
`22 passed`:

```
pytest tests/contracts/test_class_b_columns.py -q
```

## How a file changes here

The design changes first, then the DDL, then the rows that hold it - in one
commit (`docs/documentation-rules.md:102-111`). A grant names objects that
must exist, so `roles.sql` is applied after the other two (`roles.sql:5`);
the docker test's fixture applies them in that order
(`tests/data_model/conftest.py:23`). After gate 2, a change to the data model
goes by a change request (`.specify/memory/constitution.md:223-224`).

## What no check reads

No test reads the content of `zones.md`: the ceiling counts its lines and
nothing more. Its rows for buckets and queues are the design's,
and nothing in the tree holds those buckets or queues
([zones.md](zones.md)). `queues.md` is the exception: its test reads the
map row by row against the tree, as `How to run the checks` says above.
One grant differs from the design's word:
`definition_version` is immutable by the design
(`.specify/specs/027-p7-console/data-model.md:32`), and `roles.sql:33` gives
`kroker_control` all seven privileges on it. No check reads the design's word;
the matrix holds the grant as it stands.

## Where the rules come from

- The design, `.specify/specs/027-p7-console/data-model.md`: the control
  store (`:13-54`), the data store (`:56-114`), the object-store buckets
  (`:116-125`), the database roles (`:127-138`).
- The concept, `.specify/assessments/production-console/concept.md`: §6.3,
  content classes (`:180-195`); §6.4, trust zones (`:197-229`); §9, data
  ownership (`:511`); §14.4, task queues and worker processes (`:960-1050`).
- ADR-9, two worker pools by capability, and its amendment of eight task
  queues (`docs/adr.md:94`, `:101`).
- The research: R-16, the data model as DDL
  (`.specify/specs/027-p7-console/research.md:197`); R-17, the queue map
  (`:210`).
- The constitution: gate 2's freeze
  (`.specify/memory/constitution.md:200-206`) and the change request after
  it (`:223-224`).
