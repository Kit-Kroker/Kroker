# Skeptic consult: 029 collector verdict — locked decisions under pressure

Read-only review of `.specify/specs/029-collector-verdict/spec.md`, the `qa`/`code`/`merge`/`analyze`/`toolchain` slices, the scratchpad prototype (`/tmp/claude-1000/s/290971850181/scratchpad/m/{runners,record_exit,collect,sc002,edges}.py`), and the read-only 026/027 evidence trees. Every prototype break and process-cleanup break below was executed against the prototype and `sdlc.process` using `/home/maksim/work/Kroker/.venv/bin/python`.

## Summary table

| Target | Verdict | Highest-impact break |
| --- | --- | --- |
| **L1** (runner exit only; prototype scan) | **Breaks** | Multiple valid invocations return `pos=[]` → failing tests read as `no_contract_test` or **`passed`** beside a green runner; pytest exit 5 reads as `failed`; `<<'END-PY'` heredoc gets corrupted; Windows `.cmd` + `os.killpg` break |
| **L2** (`no_contract_test` non-blocking) | **Breaks** | `tests_passed: bool` creates an FR-006 / 7-consumer conflict; brownfield repos, disappearing markers (`_merge_evidence_all_green`), and mixed stacks can ship with zero test evidence for new code |
| **L3** (separate commands) | **Holds with a condition** | 0/72 recorded contracts break; plausible monorepo/env contracts (`cd`, `export`, `source`) pass today and fail after; `agents/planner/instructions.md` only mandates self-contained *installs*, not cwd/env |
| **L4** (probes never change verdict) | **Breaks** | Recorded contracts (`026-smoke1 T7[1]`, `027-5772d9 T-09[1]`) run `ruff check ... && pytest` in one command; `kill_process_tree()` leaves background servers alive after `proc.communicate()` (verified live) |
| **L5** (judges see failed probes) | **Breaks** | QA failed 31/31 and reviewer failed 22/31 in 027; QA wrote `"Non-blocking"` and `"All 75 tests pass"` into `qa.issues` (`not qa.issues` still failed the task). With `instructions.md` unchanged, shapes 2/4/5 and `smoke-1 T3` / `readtime-07` only move failure from `tests` to `qa`/`review` |
| **L6** (unsupported stacks keep strict rule) | **Breaks** | `detect()` is root-only and Python-first: in a mixed Python+Node repo (**including Kroker itself**), a failing `npm test` becomes `no_contract_test` and ships past both QA and merge |
| **L7** (compat & replay) | **Holds with a condition** | Wire compat works both ways (`extra='ignore'`), *provided* 4 conditions hold: keep `test_cmd` populated for rolling deploys, keep `tests_outcome=None` replay-safe, guard `QAReport`'s dual use (`qa_analyst_agent` + 2 MB wire guard), and bump `prompt_digest()` |
| **Evidence table** | **Holds with corrections** | Core counts (72, 92, 37/35, 5, 31/11, 18/6) verify; row 7 (`smoke-1 T3 a1`), row 3 ("no failed test"), and row 6 (omitting 22/31 reviewer rejections) overstate or mislead |

---

## L1. Verdict from the runner's own exit (prototype attack)

**Verdict: Breaks** (real defects, all reproduced live against `/tmp/claude-1000/s/290971850181/scratchpad/m/{runners,record_exit,collect}.py`).

### Real defects

1. **Failing tests read as `no_contract_test` — and as `passed` whenever paired with a passing runner.**
   Any runner invocation missed by `runners.py:scan()` (`pos=[]`) is treated as a probe. Alone it produces `no_contract_test`; alongside a passing test command (or `&&`-chained after one in the same command), `collect.py:24` returns **`passed`**:

   | Concrete command (where `test_bad.py` fails, `test_ok.py` passes) | Prototype `pos` | Prototype verdict | Root cause (`runners.py`) |
   | --- | --- | --- | --- |
   | `pytest test_bad.py # check --help` | `[[]]` | `no_contract_test` | `:7,34-35` `tail` does not stop at `#` comments; `NOTRUN` matches `--help` in the comment |
   | `pytest test_bad.py -k "not --help"` | `[[]]` | `no_contract_test` | `:7,34-35` `NOTRUN` scans raw text inside quotes |
   | `"/path/python" -m pytest test_bad.py` or `".venv/bin/pytest" test_bad.py` | `[[]]` | `no_contract_test` | `:3-4` `[^\s;&|()<>'"]` rejects quoted paths (even though `qa/activities.py` quotes `py_exe`) |
   | `PYTHONPATH=$(pwd) python -m pytest test_bad.py` | `[[]]` | `no_contract_test` | `:31` `'$(' not in m.group(0)` drops assignment prefix, flips `start=False` |
   | `python -W ignore -m pytest test_bad.py` (or `-X utf8`, `-P`) | `[[]]` | `no_contract_test` | `:3` `PY` only allows `-(?:3(?:\.\d+)?\|[IEsSuBOq]+)` |
   | `env -u FOO python -m pytest test_bad.py` (or `env -i PATH=...`) | `[[]]` | `no_contract_test` | `:6` `PREFIX` matches `env`, then `-u` flips `start=False` |
   | `timeout -k 5 10 python -m pytest test_bad.py` | `[[]]` | `no_contract_test` | `:6` `timeout(?:\s+-\S+)*\s+[\d.]+` eats `-k 5` as flag+duration, leaving `10` to flip `start=False` |
   | `case x in x) python -m pytest test_bad.py;; esac` | `[[]]` | `no_contract_test` | `:29` `)` sets `start=False` unconditionally |
   | `out="$(python -m pytest test_bad.py)"` | `[[]]` | `no_contract_test` | `:39-42` double-quote loop skips `$(...)` without scanning inside |
   | `python -m \` + newline + ` pytest test_bad.py` | `[[]]` | `no_contract_test` | `:4` `\s+` does not skip `\\\n` line continuations |
   | `uv run pytest test_bad.py` / `poetry run pytest` | `[[]]` | `no_contract_test` | Not in `PREFIX`/`RUN` (despite `uv` being used in Kroker itself) |
   | `[f'{P} -m pytest test_ok.py', f'"{P}" -m pytest test_bad.py']` | `[[0], []]` | **`passed`** | Command 1 passes; command 2 missed → probe |
   | `f'{P} -m pytest test_ok.py && PYTHONPATH=$(pwd) {P} -m pytest test_bad.py'` | `[[0]]` | **`passed`** | Runner 1 passes; runner 2 missed → trailing diagnostic |
   | `[f'{P} -m pytest test_ok.py', f'{P} -m pytest test_bad.py # --help']` | `[[0], []]` | **`passed`** | Runner 2 dropped by comment-matched `NOTRUN` |

2. **FR-010 violation: pytest exit 5 ("no tests ran") reads as `failed`.**
   `collect.py:21` requires `all(l[2]=='0' ...)`. Running `python -m pytest test_empty.py` exits `5` with `"no tests ran"` → prototype returned **`failed`** (`codes=[5]`), breaking `qa/activities.py:458-459` and FR-010.

3. **False fail on conditional/fallback runners.**
   `python -m pytest test_ok.py || python -m pytest test_ok.py` (or `if [ -d tests ]; then pytest tests/; else pytest .; fi`): `scan()` returns `[0, 93]`; only position 0 runs; `collect.py:21` requires every scanned position to appear in `L` → **`failed`** even though the executed test passed.

4. **Heredoc body corruption on valid POSIX delimiters.**
   `runners.py:8` (`HD = r"<<(-?)\s*(['\"]?)(\w+)\2"`) only matches `\w+` delimiters. On `python - <<'END-PY'\npytest = 1\nprint(pytest)\nEND-PY` and `python - <<\PY\npytest = 1\n...`, `scan()` fails to skip the heredoc body, matches `pytest` inside Python source (`pos=[[55, 72]]`), and `instrument()` injects `record_exit.py` into Python code → `SyntaxError` (`verdict=failed`).

5. **SIGPIPE false fail when piped to a short-reading consumer.**
   `python -m pytest -vv test_ok.py | head -n 1`: `head` closes stdout early, `pytest` exits `-13` (`SIGPIPE`), `record_exit.py:10` logs `0 exit -13` → **`failed`** despite shell exit 0.

6. **Windows incompatibility in wrapper and kill path.**
   Workers run on Windows (`src/sdlc/process.py:8`, `src/sdlc/toolchain/adapters.py:424`). `record_exit.py:7` calls `subprocess.call(argv)` directly without `shutil.which(argv[0])`, which raises `FileNotFoundError` on `.cmd`/`.bat` shims (the exact CreateProcess defect documented at `src/sdlc/stages/merge/activities.py:217-220`). `collect.py:11-13` calls POSIX-only `os.killpg`.

### Smallest change that fixes L1

- **Scanner (`runners.py`)**:
  - Parse heredoc delimiters per POSIX (`<<-?\s*(?:\\?[^\s;&|<>()]+|'[^']+'|"[^"]+")`) and strip quotes/leading `\` when matching the terminator.
  - Normalize `\\\n` before matching (or skip `\\\n` inside `PY`/`RUN`); allow double/single-quoted executable paths in `RUN`/`PY`; allow `-W <arg>`, `-X <arg>`, `-P` on `PY`; allow flags on `env` (`-(?:i|0)` and `-(?:u|C|S)\s+\S+`), `-k <dur>`/`-s <sig>` on `timeout`, and `uv run(?:\s+--?\S+)*` / `poetry run` as prefixes.
  - Allow `$(...)` inside `ASSIGN` values and scan inside `$(...)` within double quotes `"..."`; track `case ... in` so `)` in a pattern arm sets `start=True`.
  - For `NOTRUN`: tokenize `tail` respecting quotes and stopping at `#` comments or bare `--`; only check runner flags (never strings inside `-k "..."`, comments, or post-`--` args), and scope `-list` to `go test` only.
- **Exit evaluation (`collect.py` + `record_exit.py`)**:
  - Pass the runner kind (`pytest` / `unittest` / `go_test`) to `record_exit.py` (or record stdout/stderr check): treat exit `5` + `"no tests ran"` as pass for `pytest` runners only (preserving FR-010 and `qa/activities.py:458`).
  - Handle conditional branches (`if`/`else`, `||`) without breaking US2.3 ("setup fails so runner never starts"): require at least one runner position in the command to have started AND every started runner to have exited 0 (or 5+"no tests ran" for pytest) — and fail when `len(started) == 0` (setup failed before any runner started) or `len(started) != len(exited)` (crash/timeout mid-runner).
  - Resolve `argv[0]` via `shutil.which` in `record_exit.py` for Windows `.cmd` shims, and keep process-group cleanup in `sdlc.process` (see L4).

*(Preference, not a defect: `bash -c "pytest ..."` is inherently opaque to static shell scanning; documenting it alongside unknown wrapper scripts in Gate 1 Q2 is sufficient.)*

---

## L2. `no_contract_test` does not fail the attempt or block merge

**Verdict: Breaks** (two real defects: a schema/consumer contradiction across 7 call sites, and concrete paths that ship with zero test evidence where today's code stopped the run).

### Complete trace of `tests_passed` consumers

| Location | Current logic | Failure if `tests_passed=True` on `no_contract_test` | Failure if `tests_passed=False` on `no_contract_test` (unupdated) |
| --- | --- | --- | --- |
| `src/sdlc/stages/code/step.py:749` | `task_passed = bool(qa_raw.tests_passed and not qa.issues and not drift.found and lint_ok)` | Violates FR-006 ("MUST NOT be recorded as a pass") | Fails every probe-only task (violates FR-006) |
| `src/sdlc/stages/code/step.py:805` | `BenchmarkOutcome.PASS if qa_raw.tests_passed and not qa.issues else FAIL` | Records QA pass on no test | Records QA fail on clean probe-only task |
| `src/sdlc/stages/code/step.py:894-897` | Logs `qa_raw.tests_passed` on no-feedback abandon | Misleading log | Misleading log |
| `src/sdlc/stages/code/attempt_failure.py:88` | `"tests": not qa_raw.tests_passed` | Clean on pass, but hides `no_contract_test` | Stamps `checks=["tests"]` even on a passing probe-only task (`attempt_failure` runs unconditionally at `code/step.py:760`) |
| `src/sdlc/stages/qa/step.py:88` | `if not qa_raw.tests_passed:` adds `"test command failed:"` to retry prompt | Never triggers | Injects bogus `"test command failed"` into retry prompt when task failed for review/lint |
| `src/sdlc/stages/merge/step.py:93` (`_merge_evidence_all_green`) | `bool(results) and all(r.qa is not None and r.qa.tests_passed for r in results)` (called at `:397` when `ichecks.toolchain is None`) | **Treats `no_contract_test` as green merge evidence** | Blocks merge when fallback runs |
| `src/sdlc/stages/analyze/step.py:169` | `f"- {r.task_id}: tests_passed={r.qa.tests_passed if r.qa else 'n/a'}"` | Lies to Analyst LLM (`tests_passed=True` when no test ran) | Lies to Analyst LLM (`tests_passed=False`) |
| `src/sdlc/stages/qa/step.py:194` & `src/sdlc/stages/review/step.py:71` | `qa_raw.model_dump_json(exclude={"lint"})` | Sends `"tests_passed":true` to QA, reviewer, and adversary | Sends `"tests_passed":false` to QA, reviewer, and adversary |
| `benchmarks/cases/cat-cafe-monitoring/vetoes-qa.yaml:5-10` | `not_both` veto: `tests_passed == true` + non-empty `issues`/`failing_tests` | Applies to LLM `qa` output (not `qa_raw`), unaffected unless LLM echoes `no_contract_test` | Unaffected for `qa_raw` |

### Can a run ship with no test evidence that today's code would have stopped?

**Yes — three concrete ways:**

1. **Brownfield repo with existing passing tests + probe-only feature tasks.**
   In 027, `358791 T3` and `358791 T11` had **probe-only contracts** (`no_contract_test`) and their probes caught real `AssertionError` bugs in the implementation. On a brownfield Python repo whose base test suite already passes, L2 allows probe-only tasks with failing probes past the task tests gate. If QA/reviewer accept the diff (treating probes as non-blocking diagnostics), the task merges. At merge time, `scoped_tests` (`src/sdlc/stages/merge/scoping.py:124-198`) runs the existing suite → 0 failures → `build_integration_green` **passes**. Today's code deterministically blocked `T3` and `T11`; under L2, the untested, probe-failing feature can ship.
2. **Fallback to `_merge_evidence_all_green` (`merge/step.py:86-93, 397`) when `detect(integration_wt)` is `None`.**
   If task 1 ran in a worktree with a root Python marker (producing `no_contract_test` with failing probes) and a later task removed/moved that root marker (or a mixed-stack repo loses its root marker before merge), `run_integration_checks` returns `toolchain=None` (`merge/activities.py:135`). `merge/step.py:397` then calls `_merge_evidence_all_green(results_list)`. If `no_contract_test` sets `tests_passed=True` or `_merge_evidence_all_green` accepts `no_contract_test` unconditionally, **a run where every task has `no_contract_test` ships with zero test evidence**, violating SC-5 (`merge/step.py:87-91`) — whereas today's code stopped it on the failing probes, and `scoped_tests` on a greenfield Python repo with 0 tests fails closed (`scoping.py:98-99`: `"head test run collected no tests"`).
3. **Mixed-stack Python+Node repo (see L6):** a failing `npm test` becomes `no_contract_test`, passes task QA, and `scoped_tests` at merge runs only `pytest`.

### Smallest change that fixes L2

- **Schema & consumers**: Set `tests_passed=False` when `tests_outcome == "no_contract_test"` (honoring FR-006 "MUST NOT be recorded as a pass"). Add pure properties on `QAReport` in `src/sdlc/stages/qa/models.py` (no cross-stage calls):
  - `effective_outcome -> Literal["passed", "failed", "no_contract_test"]` (defaults to `"passed" if self.tests_passed else "failed"` when `tests_outcome is None`, keeping pre-029 reports intact).
  - `tests_failed -> bool` (`self.effective_outcome == "failed"`).
  Update all 7 consumers (`code/step.py:749,805,894`, `code/attempt_failure.py:88`, `qa/step.py:88`, `analyze/step.py:169` to render `tests_outcome=...`, `merge/step.py:93`) to read `effective_outcome` / `tests_failed` instead of raw `tests_passed`.
- **Merge fallback (`merge/step.py:86-93`)**: Change `_merge_evidence_all_green` so a single `no_contract_test` task does not block merge *only when* no task has `tests_failed` **and at least one task has `effective_outcome == "passed"`** (`any(r.qa.effective_outcome == "passed" ...)`). If *every* task is `no_contract_test` and no toolchain adapter ran a merge suite, fail closed — matching `scoped_tests` (`scoping.py:98-99`).

---

## L3. Commands run separately

**Verdict: Holds with a condition.**

### Evidence

- **Recorded 72 contracts (026 smoke-1 + 027 8 plans)**: **0 of 72** pass today and fail from separation.
  - Cross-command shell-variable reuse: `0/72`.
  - Cross-command `cd` reliance: `0/72` (all 4 unwrapped `cd` commands — `5772d9 T-07[1]`, `264986 readtime-07[1]`, `8bc4bd T-005[1]`, `8bc4bd T-006[1]` — were bugs leaking cwd into later commands).
  - Cross-command `pip install` on disk (`027-432162 T1`, `027-e3bc19 T-01`, `027-264986 readtime-02`): still work because commands run sequentially in the same worktree/venv.
- **Plausible unrecorded contracts that pass today (`&&`-joined) and fail after L3**:
  1. Monorepo/subdir cwd carry-over: `["cd backend", "pytest tests/"]` or `["cd web", "npm test"]` (today `&&` keeps `cwd=backend`; after L3 command 2 resets to task root and fails).
  2. Shell-state/activation carry-over: `["source .venv/bin/activate", "pytest"]`, `["export DATABASE_URL=sqlite:///:memory:", "pytest"]`, `[". .env.test", "go test ./..."]`.
  3. Non-exported shell variable carry-over: `["TMP=$(mktemp -d)", "pytest --basetemp=$TMP"]`.
  4. **Existing test assumption**: `tests/test_stack_contract.py:78` tests `["npm install", "npm test"]` joined via `_contract_shell_cmd`; while `npm install` writes `node_modules/` to disk, under FR-001 ("A command that fails MUST NOT stop the later ones") a failed `npm install` now still executes `npm test` instead of short-circuiting.
- **Fact-check on `spec.md:127`**: `spec.md` claims *"the planner is already told to make every command self-contained."* Checking `agents/planner/instructions.md:1`, the actual prompt says *"each command MUST be self-contained, installing its own dependencies first (e.g. 'npm install && npm test'), never assuming a prior install step already ran"* — it mentions dependency installs, **not** `cd` or `export`/`source` isolation.

### Smallest change (condition for L3 to hold)

- Document in `src/sdlc/stages/qa/qa.md` (and on the next planner-prompt revision in `agents/planner/instructions.md`) that each entry in `test_commands` runs in its own shell from the task root with no shared `cd`, `export`, or `source` state.
- Ensure unsupported-stack fallback (FR-007) also runs commands separately with bounded per-command timeouts so a broken earlier install command cannot stall later commands indefinitely.

---

## L4. Probes never change the verdict

**Verdict: Breaks** (three concrete defects — two verified against recorded contracts and existing code).

### Real defects

1. **Pre-runner checks in the SAME command (`ruff check && pytest`) already exist in recorded contracts.**
   Under the plan's rule ("everything before the runner in the same command is its setup"), any failure before the runner stops the runner from starting → US2.3 / FR-004 marks the **tests verdict failed**. Three recorded contracts put a linter or compiler check *before* `pytest` in the same command:
   - `026-smoke1 T7[1]`: `python3 -m venv .venv-ci && ... && .venv-ci/bin/ruff check app.py tests/ && .venv-ci/bin/python -m pytest tests/ -q`
   - `027-5772d9 T-09[1]`: `python3 -m pip install -r requirements.txt -r requirements-dev.txt && ruff check readtime tests examples && python3 -m pytest tests/ -q && sh ./examples/demo.sh`
   - `027-358791 T12[1]`: `python -m pip install --quiet -e ".[dev]" && python -m compileall -q readtime examples tests && python -m pytest tests/ -q && python examples/demo.py && ...`
   A single `ruff` finding in `T7[1]` or `T-09[1]` therefore produces a failing **tests** verdict, contradicting FR-005 ("A probe MUST NOT change the tests verdict") and `src/sdlc/stages/qa/AGENTS.md:38` ("Never let lint touch `tests_passed`").

2. **Leaked background server survives `kill_process_tree()` — verified live.**
   Recorded contract `026-smoke1 T6[1]` launches a background server: `(PORT=8123 TODO_DB=/tmp/t6.db nohup .venv-ci/bin/python -m app >/tmp/t6.log 2>&1 & echo $! > /tmp/t6.pid); ...`.
   - **POSIX defect (`src/sdlc/process.py:48-51`)**: After `await proc.communicate()` finishes on a probe that exited 0 (`nohup sleep 99 >/dev/null 2>&1 & true`), `proc.pid` has already been reaped. Calling `kill_process_tree(proc)` executes `os.getpgid(proc.pid)` → raises `ProcessLookupError` → **returns immediately without calling `os.killpg(proc.pid, signal.SIGKILL)`**. Executed live on Linux: `sleep 99` **survived** `kill_process_tree(proc)`.
   - **Windows defect (`src/sdlc/process.py:67-68`)**: `_kill_windows` explicitly returns early `if proc.returncode is not None: return`, so a background server left by a zero-exit probe is never terminated on Windows either.
   - **Inherited stdout hang**: If a background child does not redirect stdout (`sleep 6 & true`, as in `edges.py:21`), `proc.communicate()` blocks waiting for EOF until the full command timeout even though the shell exited immediately.

3. **Hanging and file-mutating probes.**
   - **Timeout starvation (FR-011)**: `QAInput.timeout_s` defaults to `600` (`qa/activities.py:51`). Giving every probe `timeout_s=600` lets 5 hanging probes burn 50 minutes (blowing FR-011); sharing one 600s pool without reserving test time lets an early hanging probe starve a later contract test (violating Edge Case 1: *"It must not use up the contract test's time"*).
   - **Destructive probes**: Recorded contracts `027-5772d9 T-07[2]` and `027-264986 readtime-06[4]` run `mv samples samples.bak; ...; mv samples.bak samples`. If killed on timeout mid-probe, `samples/` is left renamed to `samples.bak` for subsequent contract tests and for the merge gate.

### Smallest change that fixes L4

- **Pre-runner linters (Defect 1)**: Either (a) detect top-level `&&`-chained known linter segments (`ruff`, `flake8`, `mypy`, `go vet`) before the runner and execute them without gating the runner (recording their exit as a probe diagnostic), **or** (b) explicitly amend FR-005/US2.3 to document that a linter placed *before* the runner inside the same command string is treated as setup and remains a known exception (`026-smoke1 T7[1]`, `027-5772d9 T-09[1]`). Don't leave the spec contradicting the implementation.
- **Process cleanup (Defect 2)**: In `src/sdlc/process.py`, add a `kill_session_group(pid: int)` helper (or fix `_kill_posix`): when `start_new_session=True`, the PGID equals `proc.pid` even after `proc` is reaped, so on `ProcessLookupError` from `os.getpgid(pid)`, still call `os.killpg(pid, signal.SIGKILL)` (after checking `pid not in (os.getpgrp(), os.getpid())`). Drain stdout via a reader task and `await asyncio.wait_for(proc.wait(), timeout=...)`, then kill the group before finishing the read (the pattern already prototyped in `scratchpad/m/pyd.py:11-18`). On Windows, document the Job-Object requirement (or attach a Windows Job Object with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`) if Windows workers remain supported.
- **Timeout partitioning (Defect 3)**: Separate probe and test budgets — cap each probe at `min(60, timeout_s // 4)` (or `probe_timeout_s = 60`) with a total probe budget (e.g. `180s`), and keep the full `timeout_s` reserved for contract tests. For destructive probes, accept the Edge Case trade-off for in-order mutations, but send `SIGTERM` with a short grace (e.g. 2s) before `SIGKILL` on probe timeout so cleanup traps can run, and note timed-out probes prominently so dirty-worktree effects are visible.

---

## L5. Judges see failed probes labelled as diagnostics

**Verdict: Breaks** (this is the single largest threat to the real goal of 029 — releasing the 026/027 false escalations).

### Evidence

- **31/31** failed 027 attempts had `'qa'` in `failure.checks`, and **22/31** also had `'review'` in `failure.checks`.
- The recorded runs prove that **even when the QA judge explicitly recognizes a failed probe as a harness artifact or non-blocking, it still populates `QAReport.issues` — and `src/sdlc/stages/code/step.py:749` fails the attempt on `not qa.issues`**:
  - `026-smoke1 T3 a0` (73 tests passed): `qa` wrote `"Contract verdict: all nine assertions satisfied. Pytest itself ran green (73 passed in 1.57s)..."` into `qa.issues` → failed `not qa.issues`; `reviewer` also rejected (`high`) citing the failed probe.
  - `026-smoke1 T3 a2` (75 tests passed): `qa` wrote `"All 75 tests pass (1.61s), covering every frozen contract assertion..."` into `qa.issues` → failed `not qa.issues`; `reviewer` rejected (`high`) citing the failed probe.
  - `027-8bc4bd T-005 a0` (77 tests passed): `qa` wrote `"Non-blocking: the final captured step, pip install -r requirements.txt, failed..."` into `qa.issues` → failed; `reviewer` rejected (`high`).
  - `027-8bc4bd T-005 a1` (77 tests passed): `qa` wrote `"Non-blocking anomaly: ..."` into `qa.issues` → failed; `reviewer` rejected (`critical`).
  - `027-8bc4bd T-006 a0`: `qa` wrote `"Non-blocking harness artifact, NOT a contract failure: ..."` into `qa.issues` → failed.
  - `027-432162 T5 a0`: `qa` wrote `"Static validation of the diff found all six contract assertions satisfied..."` into `qa.issues` → failed.
  - `027-264986 readtime-07 a2` (116 tests passed): `qa` put `"Assertion 1 ... MET — 116 passed ... | Assertion 2 ... FAILED"` into `qa.issues`; `reviewer` rejected all 3 attempts (`a0`–`a2`) citing the failed probe.
- **Effect on the five shapes**:
  - **Shape 1 (`smoke-1 T1`)**: released — because L3 fixes the heredoc join, so the probe succeeds and no failed probe exists.
  - **Shapes 2, 4, 5** (and `smoke-1 T3`, `027 readtime-07`, `027 358791 T1 a1–a2`): the probe **still fails** and is still sent to `qa` (`src/sdlc/stages/qa/prompts.py:19`), `reviewer` (`src/sdlc/stages/review/step.py:124`), and `adversary` (`src/sdlc/stages/review/step.py:210`).
  - Gate 1 Q4 keeps `agents/qa/instructions.md:1` and `agents/reviewer/instructions.md:1` unchanged — neither file explains that diagnostic probes are non-gating or warns against putting `"MET"`/`"Non-blocking"` notes in `qa.issues`.
  - **Result**: on shapes 2, 4, 5 (and 027's non-join probe failures), 029 changes `failure.checks` from `['tests', 'qa', 'review']` to `['qa', 'review']` or `['qa']` — **it moves the failure instead of releasing the task.** SC-001 passes only because SC-001 checks `qa_raw`'s verdict, not `task_passed`.

### Smallest change that fixes L5

- Without editing `agents/*/instructions.md` (respecting Gate 1 Q4's no-prompt-eval constraint), add explicit framing directly in the prompt builders (`src/sdlc/stages/qa/prompts.py:15-26` and `src/sdlc/stages/review/prompts.py:15-39`, bumping `prompt_digest()` in both files):
  - Separate the JSON into `Test verdict` (only contract test outcome + failing tests) and a clearly fenced `Diagnostic probes (non-gating — may contain contract script or environment errors)`.
  - Include a 2-line rule right above the diagnostic block: *"Do NOT populate `issues` (or `critical`/`high` review findings) solely because a diagnostic probe errored, and leave `issues` empty (`[]`) if the diff satisfies every assertion — never write 'MET' or 'Non-blocking' notes into `issues`."*
- Add a unit test pinning that framing in `qa_prompt` / `reviewer_prompt` / `adversary_prompt`, and note explicitly in the plan that a live `prompt_eval` / smoke check on shape 2 + `smoke-1 T3` is needed to confirm the model actually stops populating `qa.issues` before expecting SC-1 to move.

---

## L6. Unsupported stacks keep the strict rule (`detect()` edge cases)

**Verdict: Breaks** (concrete silent false-pass on mixed-stack repos, including Kroker itself).

### Concrete failure cases of `detect(worktree)` (`src/sdlc/toolchain/adapters.py:625-668`)

`detect()` checks **only root-level files** in fixed dictionary order (`PYTHON` markers `pyproject.toml`, `requirements.txt`, `setup.py`, `setup.cfg` before `GO` marker `go.mod`).

1. **Mixed Python + Node/TS/Rust repo (Kroker itself has root `pyproject.toml` + `interfaces/dashboard/package.json`)**:
   - A TypeScript task has `test_commands=["npm test"]` (or `["npx vitest run"]`) and the tests **fail**.
   - `detect(worktree)` sees root `pyproject.toml` → returns `PythonToolchain` (supported stack!).
   - The collector scans `["npm test"]` for Python runners → finds none → emits **`no_contract_test`** → **failing `npm test` does NOT fail the attempt**.
   - At merge time, `run_integration_checks` (`merge/activities.py:133`) ALSO detects `PythonToolchain` and runs only `pytest` — **the failing frontend test ships past both QA and merge!**
2. **Mixed Python + Go repo (root has both `pyproject.toml`/`requirements.txt` and `go.mod`)**:
   - `TOOLCHAINS` dict order (`adapters.py:625-628`) always returns `PythonToolchain`.
   - If scanning is scoped only to the single detected adapter's runners, `go test ./...` is missed → **`no_contract_test`** → **failing Go tests do NOT fail the attempt.**
3. **Wrong-stack implementation (`stack_mismatch` case, `tests/test_stack_contract.py`)**:
   - Contract specifies `stack="TypeScript/Node.js"`, `test_commands=["npm test"]`. The agent erroneously writes `requirements.txt`.
   - `detect(worktree)` returns `PythonToolchain`, so `npm test` becomes `no_contract_test` instead of failing under the strict rule.
4. **Empty worktree / first task of a greenfield run / subdirectory monorepo**:
   - On task 1 of a greenfield Python run before `pyproject.toml`/`requirements.txt` exists (or empty diff like `026-smoke1 T1 a0`, `027-358791 T1 a0`), or any monorepo with `backend/pyproject.toml`, `detect(worktree)` returns `None` → strict rule applies (a broken probe fails green `pytest`, AND `_ensure_python_env` is skipped at `qa/activities.py:414`).

### Smallest change that fixes L6

- **Detect ALL matching adapters, not just the first** (`detect_all(worktree)`), and pass `stack: str = ""` (from `contract.stack`, optional on `QAInput`) into `run_test_suite`.
- **Fail closed to strict mode on unsupported-stack signals**: even when `PythonToolchain`/`GoToolchain` matches a root marker, fall back to the strict rule (every command must exit 0) whenever:
  1. `contract.stack` explicitly names an unsupported stack (e.g. TypeScript/Node/JavaScript/Rust/Java/Ruby) without naming Python/Go, **or**
  2. any command in `test_commands` invokes a recognizable unsupported runner (`npm test`, `npm run test`, `pnpm test`, `yarn test`, `vitest`, `jest`, `cargo test`, `mvn test`, `gradle test`, `dotnet test`) and no supported runner matched.
- On mixed Python+Go repos, scan against the union of all adapters whose markers exist in the worktree (so `go test` is still recognized when `pyproject.toml` is present).
- On a markerless greenfield worktree where `contract.stack` names Python/Go (or `pytest`/`unittest`/`go test` is explicitly present in `test_commands`), recognize the known runner instead of silently falling back to strict mode.

---

## L7. Backwards compatibility, runs in flight, and replay corpus

**Verdict: Holds with a condition** (4 concrete invariants must be kept).

### Verified baseline

- Executed live against `sdlc.converter.sdlc_data_converter`:
  - Old `QAInput` decoding a new payload with extra `test_commands`: **succeeds** (`extra='ignore'`).
  - New `QAInput` (with defaulted `test_commands: list[str] | None = None`) decoding an old payload without `test_commands`: **succeeds**.
- Audited all 13 `run_test_suite` scheduled/completed events across `tests/replay/fixtures/pre028/` and `tests/replay/histories/`: all carry pre-029 `QAInput` (no `test_commands`) and pre-029 `QAReport` (`tests_passed` only, no `tests_outcome` or `commands`).

### 4 conditions required for L7 to hold

1. **Rolling deploy across two worker pools (024)**: Keep populating `QAInput.test_cmd = _contract_shell_cmd(cmds, DEFAULT_TEST_CMD)` alongside the new `test_commands: list[str] | None = None`. If a new orchestrator leaves `test_cmd` at its default `"pytest -q --maxfail=25"`, an un-upgraded harness worker (which ignores `test_commands`) will silently run `pytest` on Go/Node/custom contracts. On the activity side: if `inp.test_commands is None` (old orchestrator in flight), run `[inp.test_cmd]`; if `inp.test_commands == []`, run `[DEFAULT_TEST_CMD]` (preserving Edge Case 7).
2. **Temporal replay determinism**:
   - All per-command execution stays inside the single `run_test_suite` activity — never split into N workflow-level activities or add `workflow.patched()` unless command sequences change.
   - `QAReport.tests_outcome` MUST default to `None` and map `None` via `tests_passed` (`True -> "passed"`, `False -> "failed"`), NEVER to `"no_contract_test"`, or in-flight failing histories would flip branch on replay (`NondeterminismError`).
3. **`QAReport` dual use (`qa_analyst_agent` + benchmark judge + 2 MB wire guard)**:
   - `agents/qa/agent.py:18` sets `output_type=QAReport`. Every new collector-only field (`tests_outcome`, `commands`/`probes`) MUST be annotated `SkipJsonSchema[...]` (so the LLM's `final_result` tool schema is unchanged) and excluded from `qa.model_dump_json()` sent to `ctx.judge` at `src/sdlc/stages/code/step.py:789` (where `rubric-qa.md` grades only the original fields).
   - Tightly bound per-command output stored on `QAReport` (FR-008) — e.g. ≤1500 chars per command and ≤32 KB total per `QAReport` — because `TaskResult.qa` accumulates across all tasks in `GraphWorkflow` and is dumped wholesale into `merge_verdict_prompt` (`src/sdlc/stages/merge/step.py:567`), risking the 2 MB `sdlc_data_converter` wire guard (`src/sdlc/converter.py`).
   - Add a `@model_validator` enforcing `tests_outcome == "passed" => tests_passed is True` and `tests_outcome in ("failed", "no_contract_test") => tests_passed is False`, while allowing `tests_outcome is None` for pre-029 reports.
4. **Memoization cache invalidation**: Bump `b"qa_prompt_v1"` (`src/sdlc/stages/qa/prompts.py:34`) and `b"review_prompt_v1"` (`src/sdlc/stages/review/prompts.py:62`) when changing how probe diagnostics are formatted, or `content_key` will serve stale pre-029 judge memos.

---

## Evidence table audit

Re-derived from `/home/maksim/work/kroker-fleet-runs-027` and `/home/maksim/work/Kroker/docs/evidence/r026`:

| Claim in `spec.md` | Re-derived value | Verdict & correction |
| --- | --- | --- |
| 72 contracts (smoke-1 + 8 plans of 027); 92 code attempts across 7 scored runs | 7 (`026-smoke1`) + 65 (`432162`:7, `b884e8`:8, `e3bc19`:7, `5772d9`:9, `264986`:8, `8bc4bd`:7, `358791`:12, `689c9e`:7) = **72**; 7 scored jsonls = 9+10+14+15+13+22+9 = **92** (run 4 `5772d9` quarantined unscored per `fleet-report.md:10`) | **Holds.** |
| Heredoc join affects 5 of 72 contracts | **5/72**: `026-smoke1 T1[1]`, `027-e3bc19 T-02[0]`, `T-04[0]`, `027-264986 readtime-01[2]`, `027-358791 T12[0]` | **Holds.** |
| Leaked `cd` failed 2 tasks (one with 77 tests passing) | **2 failed tasks** (`027-8bc4bd T-005` 77 passed, `T-006`); **4/72 contracts** actually have the unwrapped-`cd` hazard (`5772d9 T-07[1]` and `264986 readtime-07[1]` also leak `cd /tmp`) | **Holds** (note 4/72 at risk, 2 realized). |
| 31 attempts on 11 tasks failed on tests; 18 on 6 tasks from join; "no recorded summary of the 31 shows the test runner reporting a failed test" | **31/11** and **18/6** (`e3bc19 T-02, T-04`, `264986 readtime-01`, `358791 T12`, `8bc4bd T-005, T-006`) verify. **However**, 9 of the 11 tasks had **no pytest runner in their contract at all**: 6 of the 31 attempts (`358791 T3` a0–a2, `T11` a0–a2) were real `AssertionError`s in the contract's *only* executable checks (inline Python probes), and 3 (`264986 readtime-07`) failed `assert 'site-packages' in readtime.__file__` (likely shadowed by `_ensure_python_env`'s `PYTHONPATH=<worktree>`). | **Holds with a caveat** — phrasing obscures that 6/31 were real assertion failures in probe-only contracts. |
| `5772d9 T-07` `;` masks an earlier failure | Confirmed: `(cmd[0] && cmd[1] && mv samples samples.bak); python3 examples/demo.py; rc=$?; mv samples.bak samples; test $rc -eq 0` exits 0 when `cmd[0]` fails. Same pattern also exists in `264986 readtime-06[4]`. | **Holds.** |
| 37 of 72 have no contract test | **37/72** (`026-smoke1`: 2/7; `027`: 35/65 = 54%) | **Holds.** |
| "In all 31 attempts the judge did [raise an issue]" | **31/31** had `'qa'` in `failure.checks`, AND **22/31** also had `'review'` in `failure.checks` | **Incomplete** — omitting the 22/31 reviewer rejections understates L5's impact. |
| "Probes sometimes find real defects — T1 a0 lacked a file and T3 a1 broke a route rule" | `T1 a0` holds (empty diff). **`T3 a1` is misleading**: `026-smoke1 T3[1]` is mathematically self-contradictory (`assert ('/todos', ('GET', 'POST')) in paths` AND `assert len(todo) == 5` cannot both hold in FastAPI). `T3 a0` passed 73 tests with 5 valid routes; the impossible probe *caused* the dev to try 2 grouped routes on `a1`. | **Breaks (replace example)** — cite `027-358791 T11 a0–a1` (inline parity probe caught real `Result.__repr__` bug) instead of `smoke-1 T3 a1`. |

---

## Repo constraints to enforce in T304

1. **1000-line ceiling (`scripts/check_file_size.py`)**:
   - `src/sdlc/stages/code/step.py` is currently **990 lines** (only 10 lines of headroom; not in `.file-size-baseline.json`). Keep any `code`-stage verdict/input helpers in `src/sdlc/stages/code/attempt_failure.py` (119 lines) so `code/step.py` stays strictly ≤1000 lines.
   - `src/sdlc/stages/qa/activities.py` is **775 lines**. Put the shell scanner, command runner/instrumentation, and verdict aggregation in a dedicated module under `src/sdlc/stages/qa/` (e.g. `collector.py` / `runners.py`), not inline in `activities.py`.
2. **Cross-stage call ban (`AGENTS.md`)**:
   - Expose verdict semantics (`effective_outcome`, `tests_failed`) as pure properties on `QAReport` (`src/sdlc/stages/qa/models.py`), not as new cross-stage helper calls from `merge/step.py` or `analyze/step.py` into `qa/step.py`.
   - Keep `qa/models.py` pure (Pydantic only, no `temporalio`/I/O); follow ADR-24 ordering (evidence fields before status fields) on any new command-result sub-model.
3. **Artifact & duplicate-helper boundary**:
   - Alongside `qa.md`, `qa/AGENTS.md`, and `tests/test_stack_contract.py` (FR-014), check the duplicate `_contract_shell_cmd` in `src/sdlc/workflows/task_host.py:96` (which `tests/test_stack_contract.py:6` imports) so tests and production code do not diverge.
