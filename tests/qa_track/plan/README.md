# The QA scenario map

`scenario_map.yaml` says which test proves each acceptance scenario, at which level, owned by which QA seat, in which
task. It is checked by `python -m tests.qa_track.plan.check_map tests/qa_track/plan/scenario_map.yaml`. Its source of truth
is `tasks-qa.md` in `.specify/specs/027-p7-console/` (§Scenario map, §Requirement rows, §Milestone exits). If the two
disagree, the task file wins and the map is wrong.

## Sections

- `scenarios`: one key per acceptance scenario (`AS-…`). The keys equal the `N. **AS-…**` lines of the spec files, each once.
  Current count: 162 (contract 5, e2e 84, cli 6, adversarial 20, operations 17, exit 30).
- `requirements`: one key per row of the requirement table in `tasks-qa.md` (19 rows). Each row lists the Q-tasks that
  prove it.
- `milestones`: `M0` to `M10`, one row each, listing the Q-tasks that prove that milestone's exit in `decision.md` §19.

## Scenario fields

| Field | Allowed values | Meaning |
|---|---|---|
| `test` | pytest node id `path::test_name`; `qa/e2e/specs/<file>.pw.ts › <AS-ID>`; or `python -m tests.…` | The planned test that proves the scenario. A `python -m` command is used for a check that must run as its own session (Q206, ID-19). |
| `level` | `contract`, `e2e`, `cli`, `adversarial`, `operations`, `exit` | The QA level, as the tasks file's table names it. |
| `owner` | `qa-plan`, `qa-contract`, `qa-e2e`, `qa-adversarial`, `qa-ops` | The QA seat that executes the task (§Who executes). |
| `task` | a Q-id of `tasks-qa.md` | The task that owns the scenario. |
| `target` | `stub`, `msw`, `stack`, `ci`, or a list of them | Where the test runs. |
| `unblocked_by` | `none`, `FE merge`, or comma-separated T-ids from `tasks-be.md` | What must land on `main` before the test can run. |

Every scenario has exactly one row. A test is named after its scenario id, so `pytest -k AS-PLT-07` finds it.
QA-3 rows follow the same rule with one `test()` per id.

### Target qualifiers

The source table writes some targets with a topology qualifier: `stack (two hosts)`, `stack (time-skipped)` and
`stack (split)`. The map records these as plain `stack`. The checker accepts exactly `stub`, `msw`, `stack` and `ci`, so the
qualifier is not machine-checked. It lives in the task text and in the test file names (`test_two_hosts.py`,
`test_time_skip.py`, `test_split_plane.py`).

### Browser and records splits (Q601–Q605)

Each exit task has a browser half (a Playwright spec under `qa/e2e/specs/exit/`) and a records half (a pytest module
under `tests/qa_track/exit/`). Each scenario sits in one half, by whether it is a person's flow in the browser or a
check of records, audit entries or the API:

| Task | Browser flows (`.pw.ts`) | Records (`_records.py`) |
|---|---|---|
| Q601 (exit 1) | EXIT1-01 to 06 | EXIT1-07, 08 |
| Q602 (exit 2) | EXIT2-01, 02, 03, 04, 06 | EXIT2-05 |
| Q603 (exit 3) | EXIT3-01, 03 | EXIT3-02 |
| Q604 (exit 4) | EXIT4-01, 04, 05 | EXIT4-02, 03, 06 |
| Q605 (hybrid) | HYB-04 | HYB-01, 02, 03 |

Q508 puts AS-RT-01 and 02 in `qa/e2e/specs/stack/realtime.pw.ts`. Q509 puts AS-HYB-06 (titles decoded, no title sort) in
`qa/e2e/specs/stack/hybrid.pw.ts` and AS-HYB-05 (network C to D, outbound only) in `test_split_plane.py`.

### Milestone rows and Q606

Q606 has per-milestone `unblocked_by` values. Each of its scenarios takes the value of the milestone whose exit clause it
proves: AS-PAR-01 and AS-ID-19 are M0 (`T521`); AS-PLT-10 is M3 (`T218, T219`).

## Strict mode

- Default (no `--strict`): the checker checks the shape of each row and the rules listed below. It does not require the
  cited tests to exist. A map written before its tests is valid. The test names are planned names.
- `--strict`: every cited pytest node id must collect, and every `.pw.ts` title must exist. Q901 runs strict as the track gate.
  Before Q901 the strict run is expected to fail on unwritten tests. That failure is correct, not a map defect.

The checker's rules: (1) scenario keys equal the spec ids, each once; (2) each row has the fields above with allowed values,
and `unblocked_by` T-ids exist in `tasks-be.md`; (3) every traceability row that names `QA-n` has a requirement row;
(4) every milestone M0 to M10 has a row; (5) `--strict` also resolves the cited tests.

## How a row changes

A scenario moves from one task to another only by an edit of `tasks-qa.md`'s §Scenario map and this map in **one diff**.
Changing one without the other fails the review: the two must agree in the same commit. The same holds for a requirement row
(§Requirement rows) and a milestone row (§Milestone exits). A test that disagrees with the contract is a change request, never
an edited expectation, and the map does not change to match a failing test.

Do not edit the map to make the checker pass. If a rule fails, the map or the task file is wrong. Fix whichever is wrong and
say which in the same diff.
