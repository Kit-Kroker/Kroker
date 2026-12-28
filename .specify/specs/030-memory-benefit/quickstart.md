# Quickstart: checking 030

Run from the worktree root with the project's environment active. `addopts` gives all sessions one temp directory, so add a different `--basetemp` to each session that runs beside another.

**1. The instrument** (T305's Verify line)

```bash
pytest tests/test_benchmark_sc4_series.py tests/test_benchmark_sc_rollup.py -q
```

**2. The stored round 027 runs** (SC-001 to SC-005). Read only. Do not use `benchmark score` here: it would write new reports into the round 027 directory.

```bash
R=/home/maksim/work/kroker-fleet-runs-027 python - <<'PY'
import os
from sdlc.benchmarks.evidence import load_evidence
from sdlc.benchmarks.sc_render import render_sc_rollup_markdown
from sdlc.benchmarks.sc_rollup import build_sc_rollup

r = os.environ["R"]
ev = load_evidence(all_=True, root=f"{r}/benchmarks", export_root_=f"{r}/pipeline")
print(render_sc_rollup_markdown(build_sc_rollup(
    ev.summaries, ev.records, selection_runs=ev.selection_runs,
    no_summary=ev.no_summary, roots=ev.roots, excluded_smoke=ev.excluded_smoke)))
PY
```

Expected: on 6, 6, 7, 9, 8; off 8, 10; the difference reads "n/a". All other rates equal the ones printed before the change.

**3. The storage fix**

```bash
pytest tests/clarify tests/test_memory_fake.py tests/test_memory_repo_key.py tests/test_hindsight_recall.py tests/test_hindsight_retain.py tests/test_hindsight_contract_harness.py -q
pytest tests/graph_workflow/test_clarify_answers_e2e.py -m temporal -q
```

**4. Replay**: runs recorded before the change

```bash
pytest tests/replay tests/durability/test_wire_neutrality.py -m "temporal or not temporal" -q
```

**5. The measurement** is paid and needs the owner's go. The protocol is in research R7 to R11.
