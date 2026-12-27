# Quickstart: checking the calibration cold start

Run from the worktree root with the project's environment active. Use a separate `--basetemp` for each session that runs beside another.

**1. The rule**: from an empty ledger to the first automatic approval, and every case that must still ask.

```bash
pytest tests/calibration tests/test_soft_gate_auto_approval.py tests/test_calibration_run.py -q
```

Expected: green. `test_cold_start.py` shows that sample 19 still asks and sample 20 approves.

**2. Replay**: runs recorded before the change.

```bash
pytest tests/replay -m "temporal or not temporal" -q
```

Expected: green, including the two pre-028 anchors. To see that the anchors work, remove the `workflow.patched` condition in `src/sdlc/stages/retro/step.py`: they must fail with a nondeterminism error. Restore it afterwards.

**3. The operator's view**

```bash
sdlc calibration --db <board file> --threshold 0.80
```

Expected: `recorded` counts every sample, and `n` counts those at or above the threshold.

**4. Both ledger backends** (needs Docker)

```bash
pytest tests/platform/test_ledger_backends.py -m "docker or not docker" -q
```

**5. The plan author and the frozen wire fixture**

```bash
pytest tests/graph_workflow/test_postplan_handlers.py tests/durability/test_wire_neutrality.py -m "temporal or not temporal" -q
```

During the re-capture, run `python scripts/check_golden_rebaseline.py` before committing. It must name exactly the nine scenarios in research R3, each for `commands` only.
