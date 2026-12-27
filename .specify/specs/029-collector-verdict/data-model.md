# Data model: Collector verdict from the contract test (Q2)

No database or API shape changes. All fields below live on engine models.

## Kinds of command

| Kind | When | Its result |
|---|---|---|
| `test` | A known runner stands where the shell would execute it | the recorded exit codes of its runners |
| `whole` | A runner is visible but cannot be attached to, or it belongs to another stack, or no stack was detected | the exit code of the whole command, as today |
| `probe` | Everything else | never counts |

**Known runners** (`test`): `pytest`, `py.test`, `tox`, `nox`, `go test`, and `python -m` with `pytest`, `unittest`, `tox` or `nox`. They are recognised:

- by name, by path, or by quoted path, with interpreter options such as `-X dev` and `-W ignore`;
- after `!`, `if`, `then`, `do`, `{`, `(`, variable assignments (also with `$(…)`), redirections, and `time`, `env`, `timeout`, `nohup`, `exec`, `command`, `nice` with their options;
- through `uv run`, `poetry run`, `pdm run`, `hatch run`, `pipenv run` and `coverage run -m`; the recorder goes before the outer program;
- inside `$(…)`, also within double quotes, and in a `case` branch.

**Not a runner**: `--collect-only`, `--co`, `--version`, `--help`, `--fixtures`, `--markers` and `go test -list` used as options (not inside quotes, a comment, or after `--`); words inside quotes, comments or heredoc bodies; arguments of programs such as `pip`, `grep` and `echo`.

**Visible but not attachable** (`whole`): a runner inside `bash -c "…"` or `sh -c`; a runner as an argument of an unknown program; other stacks' runners: `npm`, `pnpm`, `yarn` or `bun test`, `vitest`, `jest`, `mocha`, `node --test`, `cargo test`, Maven and Gradle `test`, `verify` or `check`, `dotnet test`, `rspec`, `phpunit`.

When no stack is detected, every command is `whole`. A `whole` command uses the contract tests' time budget.

## Result of one command

First match wins.

| Kind | Condition | Outcome |
|---|---|---|
| any | no time left in its budget | `not_run` |
| `test` | a runner in the command never started | `failed`: the setup before it failed, or the time ran out |
| `test` | a runner started but logged no exit | `failed`, or `timed_out` when the limit stopped it |
| `test` | every runner exited 0, or exited 5 with "no tests ran" in the output | `passed`, whatever the rest of the command did |
| `test` | otherwise | `failed` |
| `whole`, `probe` | stopped at its limit | `timed_out` |
| `whole`, `probe` | exit 0, or for `whole` exit 5 with "no tests ran" | `passed` |
| `whole`, `probe` | otherwise | `failed` |

## Tests outcome

| Commands of kind `test` or `whole` | `tests_outcome` | `tests_passed` | `tests_failed` |
|---|---|---|---|
| all `passed` | `passed` | true | false |
| any other outcome | `failed` | false | true |
| none exist | `no_contract_test` | false | false |

Rules:

- A validator refuses an outcome that contradicts `tests_passed`.
- A report without an outcome derives `passed` or `failed` from `tests_passed`.
- `issues`, `failing_tests` and `stopped_early` come only from commands of kind `test` and `whole`.

## `CommandResult`

| Field | Meaning |
|---|---|
| `command` | the text from the contract, without the recorder, at most 500 characters |
| `kind` | `test`, `whole` or `probe` |
| `runner_exits` | the recorded exit codes; empty for the other kinds |
| `exit_code` | exit code of the whole command; none when stopped or not run |
| `output` | the end of the output: 1500 characters when something in it failed, otherwise 300. At most 16,000 for the whole report |
| `outcome` | as in the table above |

A **failed diagnostic** is a probe that did not pass, or a `test` command that passed and still ended with a non-zero exit code or a stop.

## `QAInput`

| Field | Meaning |
|---|---|
| `commands` | new; the contract's commands in order. Empty means: treat `test_cmd` as one command |
| `test_cmd` | unchanged; still filled with the joined commands, for older workers |

## Who reads the outcome

| Reader | Today | After |
|---|---|---|
| Attempt passes (`code/step.py`), log line | `tests_passed` | not `tests_failed`; the log prints the outcome |
| Benchmark QA record (`code/step.py`) | `pass` when tests passed and no issues | `pass` when not `tests_failed` and no issues (plan G9) |
| Failure cause (`attempt_failure.py`) | not `tests_passed` | `tests_failed` |
| Retry text (`qa/step.py`) | not `tests_passed` | `tests_failed`; failed diagnostics come last, with their own limit, and only when there is other feedback |
| Merge without a detected stack (`merge/step.py`) | all passed | none failed and at least one passed |
| Analyst summary (`analyze/step.py`) | `tests_passed=…` | the same text, or `tests=no_contract_test` |
| QA judge, reviewer, adversary | the report as JSON | see below |
| Swarm verification (T617, later) | - | `passed` verifies; `no_contract_test` opens `swarm.checks_undecided` |

## Evidence for the judges

- **No failed diagnostic, and a contract test exists**: exactly today's JSON.
- **No contract test**: `tests_passed` is left out, and the text says: "No contract test ran. This is not a test failure."
- **Failed diagnostics, or no contract test**: a separate block follows, headed "Diagnostic probes. They did not decide the tests verdict and may be faulty themselves." It lists each failed diagnostic with its output and the number of probes that passed, and ends with this rule (plan G4):

  > A failed probe is not by itself an issue. Report an issue only when the diff fails a contract assertion; otherwise report none.
