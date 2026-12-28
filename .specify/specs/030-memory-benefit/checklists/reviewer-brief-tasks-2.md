# Reviewer brief: 030 tasks, pass 2

Re-check only your eight pass 1 findings against the updated `tasks.md` and the plan's "Source code" list, and look for anything the fixes broke.
On finding 1: T007 does not use `test_capture_graph.py`. That test captures everything in `SCENARIOS`, and each entry needs a golden file, which the
storage fix would change. T007 follows `research_retain.py` / `test_research_retain_replay.py` instead (own switch, no golden). Say whether that holds.
Append a "Pass 2" section to `checklists/tasks.md` that ends with `VERDICT: approve` or `VERDICT: fixes-needed`. Read-only elsewhere. No commits, no paid runs.
