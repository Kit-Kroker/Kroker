# Advisor brief: 029 collector verdict, open design decisions

Read-only consult. Do not edit source, do not commit. Write your answer to
`.specify/specs/029-collector-verdict/consults/advisor.md`, then say you are done.

Read first: `spec.md` in this feature folder (gate 1 is approved, do not reopen its five rulings),
`src/sdlc/stages/qa/{activities,models,step,prompts}.py`, `src/sdlc/stages/code/{step,attempt_failure}.py`,
`src/sdlc/toolchain/adapters.py`, `src/sdlc/process.py`, `src/sdlc/stages/merge/{step,scoping}.py`.
A working prototype (read or run it, do not edit): `/tmp/claude-1000/s/290971850181/scratchpad/m/{runners,record_exit,collect,sc002,edges}.py`.
It recognises a runner in 35 of the 72 recorded contracts, the same 35 a hand count gives.

For each decision: recommend one option, give the reason, name the hazard, cite path:line. Say what you could not verify.

**D1. Getting the runner's own exit out of a compound command** (`setup && pytest && demo.sh`, `{ pytest; rc=$?; ...; }`,
`.venv-ci/bin/python -m pytest`).
- Proposal: a quote- and heredoc-aware scan finds the runner's words at a command position. A small recorder script is inserted
  directly before them (`"<worker python>" record_exit.py LOG N python3 -m pytest ...`). It logs start and real exit and returns the same exit.
  One mechanism serves pytest, unittest (the lice case uses it) and `go test`. The command's text gains this prefix, although FR-001 says "exactly as the contract states it".
- Alternatives: a pytest plugin through `PYTEST_ADDOPTS` and `PYTHONPATH` (no text change, pytest only); PATH shims (miss
  `.venv-ci/bin/python`); JUnit through `PYTEST_ADDOPTS` (pytest only, overwritten by a second run, does not carry the exit code).

**D2. Which words count as a known runner, and when is a stack "unsupported"?**
- Proposal: pytest, py.test, `python -m unittest`, tox, nox, `go test` as adapter data. No adapter detected means every command must succeed (FR-007).
- Question: a Python-marked repository whose contract runs `npm test` would read "no contract test". Should other stacks' well-known
  runners be recognised everywhere? What about a runner quoted inside `bash -c "..."`?

**D3. The report shape.** `QAReport` is also the QA agent's output type (`agents/qa/agent.py`).
- Proposal: keep `tests_passed: bool`. Add `tests_outcome` (passed, failed, no_contract_test; derived from the bool for old reports) and
  `commands` (per-command results), both hidden from the model's schema with `SkipJsonSchema`. `no_contract_test` keeps
  `tests_passed=False`, so a consumer nobody updated fails closed. The task loop reads a new property, `tests_failed`.
- Alternatives: `tests_passed: bool | None`; a separate report class.

**D4. What the judges receive.** Proposal: one method on `QAReport` renders verdict and failed probes separately with a one-line label; `qa_prompt` and the review
stage both use it; `instructions.md` is unchanged; the memo salt `qa_prompt_v1` becomes v2.

**D5. Time limits.** Today one 600 s limit covers the whole chain, and the activity never heartbeats (60 min limit).
- Proposal: contract tests share one budget of `timeout_s`; probes share a second one of the same size. A hung early probe can then starve
  a later setup command such as `pip install`, and the test fails for lack of it. Is a cap per probe better, and how large?

**D6. Where the code goes.** `code/step.py` has 990 of 1000 lines, `qa/activities.py` 775. Proposal: `toolchain/runners.py` (pure scan),
`toolchain/record_exit.py` (recorder), `stages/qa/collector.py` (separate execution and verdict). `QAInput` gains `commands`; an empty list falls back to `test_cmd`.
Is a patch marker needed? The command sequence does not change.
