# AGENTS.md — tests/qa_track

Instructions for coding agents working in the P7 QA track. The task list is
`.specify/specs/027-p7-console/tasks-qa.md` (in the primary checkout); the QA
track writes tests only and builds no product code.

## What QA may read

Only the frozen specification and contracts — never BE or FE code or progress
(`p7-delivery.md` §0). `test_isolation.py` enforces the import half of this
table.

| Allowed                                                                                                               | Not allowed                                                                             |
| --------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| `.specify/specs/027-p7-console/spec*.md`, `traceability.md`, `gate2-signoff.md`, `change-requests/*.md`               | `src/sdlc/**` outside `src/sdlc/contracts/`                                             |
| `api/**`, `docs/data-model/**`, `src/sdlc/contracts/**`                                                               | `src/kroker_server/`, `src/kroker_gateway/`, `src/kroker_migrate/`, `ee/`               |
| generated contract code: `src/kroker_api/`, `interfaces/dashboard/frontend/src/api/generated/`                        | `interfaces/dashboard/frontend/src/**` outside `api/generated/`, `interfaces/ui/src/**` |
| the phase-2 toolchain: `scripts/contracts/`, `tests/schemathesis/stub_server.py`                                      | BE and FE test files, other tracks' task progress                                       |
| operator documentation a BE task delivers: `docs/operations/production.md` (T117), `docs/operations/hybrid.md` (T807) |                                                                                         |
| user interfaces: `python -m sdlc.cli --help`, the compose files a BE task names as its deliverable                    |                                                                                         |

Q206, Q604 and Q606 _execute, never read_: they run the repository's own
gates and suites in a scratch worktree and judge them only by exit codes and
outputs, never by their source.

## Targets

- `KROKER_QA_TARGET=stub` (default) serves examples from
  `tests/schemathesis/stub_server.py`.
- `KROKER_QA_TARGET=stack` uses the compose stack that
  `python -m tests.qa_track.stack.driver up` starts as compose project
  `kroker-qa` — never a stack BE runs.
- Playwright reads `QA_TARGET=msw` (default, the SPA on MSW) or
  `QA_TARGET=stack`.
- Run state lives in `/var/tmp/kroker-qa/`, never under the pytest basetemp.

A `qa_stack`-marked run on the stub target stops at collection with exit code
4 and the reason (this directory's `conftest.py`).

## One pytest session at a time on this host

`addopts` sets `--basetemp=/var/tmp/p7-tier`, which every session deletes
when it starts, so a second session wipes the first one's files. Never start
a second session, never pass a different `--basetemp` to dodge this, and
never start pytest from inside a pytest test: a composed run (Q608) runs its
sessions one after another. Playwright runs and the QA compose stack are
staggered the same way, because they load the same host.

## Markers and personas

- A test that needs the stack is marked `qa_stack` (deselected by the
  default fast tier); a test against the stub is marked `contract`, like the
  phase-2 harness.
- Personas are the spec's: Olga (Owner), Tess (Tech lead), Pat (Product
  owner), Dana (Developer), Vic (Viewer) in Billing; Ann (Billing only) and
  Ben (Search only).

## Authors do not commit

QA crew seats author tests; the orchestrator integrates a task, runs its
Verify line, and commits. `main` is PR-only.
