# Reviewer brief: 029 plan, pass 1

Judge `plan.md` (with `research.md`, `data-model.md`, `quickstart.md`, `consults/`) against `spec.md`, whose gate 1 rulings are fixed.
Write the checklist to `checklists/plan.md` in this feature folder, in the style of
`.specify/specs/028-calibration-cold-start/checklists/plan.md`. End it with a verdict line: `approve` or `fixes-needed`, and list each finding
as blocker, major or minor with file:line. Read-only on everything else. Do not commit. FEATURE_DIR is
`.specify/specs/029-collector-verdict`.

The second prototype of the recogniser is `/tmp/claude-1000/s/290971850181/scratchpad/m/runners2.py`, its checks are in `t2.py` beside it, and the
execution prototype is `collect.py` with `sc002.py` and `edges.py` (these three use the first recogniser). Run them if useful; do not edit them.

Check in particular:

1. Every FR and SC maps to a design step and a proof. Every departure from the approved spec is in the gate 2 table (G1 to G8), none hidden.
2. The tables in `data-model.md` are complete, and no row lets failing tests read as passed or as "no contract test" beyond what G2 and gate 1 allow.
3. Every reader of `tests_passed` is covered, and no reader treats "no contract test" wrongly. Check G6 against `src/sdlc/stages/merge/{step,activities,scoping}.py`.
4. Replay and mixed versions (research R7): no patch marker is needed.
5. Every consult finding is adopted or rejected with a reason.
6. The claims about files and tests are true in the tree. No source file, test or clause that must change is missing.
7. The Constitution Check is honest, principle III in particular.
