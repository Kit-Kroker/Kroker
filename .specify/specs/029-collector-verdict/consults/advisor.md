# Advisor answer: 029 collector verdict, D1 to D6

Paths are under `src/sdlc/` unless said otherwise. I ran a copy of the prototype from my own scratchpad.
It reproduces SC-002 (35 failed, 35 passed, 37 with no test).

## Fix these first (found by running the prototype)

| # | Finding | Effect | Fix |
| --- | --- | --- | --- |
| A | The scanner finds no runner in `uv run pytest`, `poetry run pytest`, `coverage run -m pytest`, `python -X dev -m pytest`, `PYTHONPATH=$(pwd) pytest`, `time -p pytest`, `case`, a called shell function, `2>&1 pytest`, after `$((1<<2))` or `(( 1 << 2 ))`, or after `<<< word` on an earlier line | **Red tests read "no contract test"** and the attempt continues | D1 |
| B | A runner that passes, followed by a hang (`pytest && sleep 30`), reads failed | Breaks FR-005 | Judge a command with a runner from the recorder log only; drop the `code != -1` condition |
| C | pytest exit 5 ("no tests ran") reads failed | Breaks FR-010 and the spec's edge case; today it passes (`stages/qa/activities.py:458`) | Keep the existing rule, applied to the runner's recorded exit and that command's output |
| D | `no_contract_test` with `tests_passed=False` still blocks merge (`stages/merge/step.py:93`) | Breaks FR-006 on about half of contracts | D3 |
| E | The same `False` reaches the judges in the report JSON | The judge may raise "tests failed", which fails the attempt (`stages/code/step.py:749`) | D4 |

None of the forms in A occurs in the 72 recorded contracts (I searched for wrapper forms and SC-002 passes), but they come from one case and one model.

## D1. Getting the runner's exit

**Recommend the recorder**, with four additions.

Reason: it is the only option that covers unittest, `go test` and a venv path, and it keeps `;`, `||` and pipes from hiding an exit.

1. **Run the recorder with `-I`.** The test environment puts the worktree and `src/` on `PYTHONPATH` (`stages/qa/venv_cache.py:149-153`). Without `-I`, a produced `subprocess.py` or `sitecustomize.py` loads inside the recorder. The child runner still inherits the environment.
2. **Recognise common wrappers** and insert the recorder before the wrapper: `uv|poetry|pdm|hatch|pipenv run`, `coverage run ... -m`, interpreter flags with arguments (`-X`, `-W`), and `$(...)` inside an assignment. The gate 1 ruling on "unknown wrapper scripts" does not cover these.
3. **Add a tripwire for what the scanner still misses.** If nothing was instrumented but an unquoted runner word remains (outside comments and heredoc bodies, in a segment not led by `echo`, `grep`, `pip`, `uv add`, `ls`, `cat`, `test`, `which`), mark the command unattributed: non-zero exit means **failed**, zero means **no contract test**, never passed. `sh -c` or `bash -c` holding a runner gets the same treatment.
4. **Keep "every instrumented position must start".** It catches `pytest a; false && pytest b`. It also fails `pytest || pytest --lf` and `if/else` runners; accept that and put the reason in the report.

Hazards:
- FR-001 says "exactly as the contract states it". The prefix changes the text. Record the original text, and have the spec say the meaning, not the bytes, is preserved. This needs an owner note, since gate 1 approved the wording.
- The tripwire is a heuristic. A false hit restores today's behaviour for that one command.
- `os._exit(0)` in a test module reads passed. The spec already accepts tampering.
- Windows: the shell is `cmd.exe` and `\` paths are not matched (`.venv\Scripts\python -m pytest` gives 0). Either state POSIX only, or make every command strict on Windows.

Rejected: the pytest plugin, PATH shims and JUnit, for the reasons in the brief.

## D2. Known runners and unsupported stacks

**Recommend:** keep the runner patterns as adapter data, but match the **union of all adapters**, not only the detected one. `detect()` returns the first marker hit (`toolchain/adapters.py:661`), so a repository with `pyproject.toml` and Go code would otherwise miss `go test`.

Use **strict mode** (every command must succeed, FR-007) when either:
- `detect()` returns `None`, or
- the contract invokes a known foreign runner: `npm|yarn|pnpm test`, `vitest`, `jest`, `cargo test`, `mvn test`, `gradle test`.

Reason: without the second rule, a Python-marked repository running `npm test` reads "no contract test" with red tests.

Do not list `make test` as foreign; it is a wrapper script, and gate 1 ruled those probes.

Quoted runner in `bash -c`: unattributed (D1.3). Do not parse inside the quotes.

The brief lists tox and nox, but the prototype's pattern omits them (`tox` gives 0). Add them or drop them from the plan.

Hazards: a mixed Python and Node contract goes strict, so a faulty probe can mask again there. A Python task that failed to create a marker file also goes strict.

## D3. Report shape

**Recommend the proposal**: keep `tests_passed: bool`, add `tests_outcome` and `commands` with `SkipJsonSchema`.

Reason: `bool | None` changes the QA agent's output schema and every consumer's truthiness. A second class splits the stored shape.

"Fails closed" is wrong for `no_contract_test`, because FR-006 requires these not to block. Every gate must move to `tests_failed`, not only the task loop:
- `stages/code/step.py:749`, and the qa record outcome just after the code record (`qa_raw.tests_passed and not qa.issues`)
- `stages/code/attempt_failure.py:88`
- `_fix_loop_issues` in `stages/qa/step.py`
- `stages/merge/step.py:93`: `r.qa is not None and not r.qa.tests_failed`
- `stages/analyze/step.py:169`: print the outcome

Add a validator so bool and outcome cannot contradict (`passed` iff `True`), and derive the outcome when it is absent.

Hazards: merge can pass with no per-task deterministic evidence (accepted at gate 1; the integration run remains). `commands` travels in every `TaskResult`, so cap output per command and in total.

## D4. What the judges receive

**Recommend one rendering method**, used at `stages/qa/step.py:199` and `stages/review/step.py:78` (the latter also feeds the adversary).

For `no_contract_test`, **omit `tests_passed`** and say "no contract test ran; this is not a test failure". Label probes "diagnostic, did not decide the verdict". Keep probe text out of `issues`, `failing_tests` and `stopped_early`; take those three from contract test output only. In retry text, put test evidence first and probes last, with their own cap, because `issues` is cut from the front.

The salt bump does nothing that I can see: I found no caller of qa's `prompt_digest`, and both sites call `ctx.run_role`, not the memoised path. Harmless; do not rely on it.

Hazard: only a fleet run shows whether the label stops the judge repeating probe failures. FR-006 is met for the verdict but not guaranteed for the attempt.

## D5. Time limits

**Recommend:** one budget of `timeout_s` for contract tests, a second for probes, **and a per-probe cap of `timeout_s / 2`** (300 s). One hung probe then leaves half the probe budget for a later `pip install`. I have no measured probe durations, so the number is a judgement.

A command with both setup and a runner counts against the contract budget.

Process handling matters more than the number:
- **Send output to a temporary file, not a pipe.** With `sleep 6 & true`, a pipe read waits for the background process and times out although the shell exited.
- **After every command, `os.killpg(proc.pid, SIGKILL)` directly.** `kill_process_tree` calls `getpgid` and returns early once the shell is reaped (`process.py:55-56`), so it leaves the server running.
- Do not reuse `_bounded_shell`: on timeout it discards the output (`process.py:118`).

Heartbeat between commands, guarded by `activity.in_activity()` because tests call the function directly. The 60 minute heartbeat limit is in effect the whole activity's limit, including provisioning and lint.

Hazard: a `setsid` daemon still escapes the group.

## D6. Where the code goes, and replay

**Recommend the proposed layout.** `toolchain/record_exit.py` must run as a script by path. `code/step.py` has 990 lines: swap the join for `commands=` and keep new logic in `attempt_failure.py`.

**No patch marker.** The workflow schedules the same commands in the same order, and old histories return old reports that derive to the same decisions.

Keep sending `test_cmd` beside `commands`. If a new workflow worker reaches an old harness worker, a missing `test_cmd` silently runs the default `pytest -q` instead of the contract. Deploy harness workers first.

## Not verified

- The replay tier and the repository's tests: not run.
- Whether an old worker ignores an unknown `QAInput` field.
- Windows behaviour, and `go test` or tox exit codes through the recorder.
- Fixes A to C are not implemented or tested.
- The evidence for shapes 2 to 5, as the spec already notes.
