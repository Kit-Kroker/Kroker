# Reviewer brief: 029 tasks, pass 1

Judge `tasks.md` against `plan.md`, `spec.md`, `data-model.md` and `research.md` in `.specify/specs/029-collector-verdict`.
Write the checklist to `checklists/tasks.md` there, in the style of `.specify/specs/028-calibration-cold-start/checklists/tasks.md`.
End it with a verdict line, `approve` or `fixes-needed`, and list findings as blocker, major or minor with file:line.
Read-only on everything else. Do not commit.

Check in particular:

1. Every FR, SC, design step and gate 2 row has a task. Your ten plan findings are resolved in the plan or in a task.
2. Each "must fail now" test really fails at that point in the order for the stated reason, and each "must pass now" test really passes.
   T004 joins `commands` on purpose until T008.
3. No intermediate state is unsafe or cannot be integrated. Red tests between phases are named.
4. T002's fixtures can be built from the named sources, and T014 can be carried out as written within its limit.
5. File paths, commands and `After` edges are right, and [P] tasks share no files.
