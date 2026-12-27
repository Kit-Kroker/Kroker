# Reviewer brief: 030 plan, pass 2

Re-check only your five pass 1 findings against the updated `plan.md`, `research.md` and `data-model.md`, and look for anything the fixes broke.
On finding 2: the workers' directory is `/app`, so the default `runs/board.sqlite3` lands under `/app/runs`, which `KROKER_RUNS_BIND` mounts; the plan
now names that and a check, instead of `SDLC_BOARD_DB`. Say whether that holds.
Append a "Pass 2" section to `checklists/plan.md` that ends with `VERDICT: approve` or `VERDICT: fixes-needed`. Read-only elsewhere. No commits, no paid runs.
