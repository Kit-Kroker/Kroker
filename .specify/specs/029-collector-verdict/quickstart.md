# Quickstart: checking the collector verdict

Run from the worktree root with the project's environment active. Use a separate `--basetemp` for each session that runs beside another.

**1. The verdict** (T304's Verify line, plus the recogniser)

```bash
pytest tests/qa tests/test_toolchain_runners.py tests/test_toolchain_junit.py tests/test_toolchain_scoped_contract.py -q
```

Expected: green. `tests/qa/test_collector_verdict.py` covers the five shapes, the leaked directory, the hidden failure and the 72 recorded contracts.

**2. The readers of the verdict**

```bash
pytest tests/code tests/merge tests/analyze tests/review tests/test_attempt_failure.py tests/test_fix_loop_feedback.py tests/test_stack_contract.py tests/contracts/test_queue_map.py -q
```

**3. The slow tier of the QA stage**, which T304's Verify line does not run

```bash
pytest tests/qa -m slow -q
```

**4. Replay and the wire fixture**: runs recorded before the change

```bash
pytest tests/replay tests/durability/test_wire_neutrality.py -m "temporal or not temporal" -q
```

Expected: green with no fixture changed.

**5. By hand**: a folder with a `requirements.txt`, a passing test and the commands `pytest -q` and `false`. Expected: outcome `passed` with one failed diagnostic. Make the test fail and replace `false` with `true`. Expected: `failed`.

**6. The judges** (paid; only if plan G5 is approved)

```bash
SDLC_LIVE_TESTS=1 pytest tests/qa/test_judge_probe_live.py -m live -q -s
```

Expected: a table with, per case and judge, how often an issue was raised with and without the new rule. The numbers go to `verification.md`; there is no pass mark.
