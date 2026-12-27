# Reviewer brief: 028 tasks, pass 1

Judge `tasks.md` against `plan.md`, `spec.md`, `data-model.md` and `research.md` in `.specify/specs/028-calibration-cold-start`.
Write the checklist to `checklists/tasks.md` there, in the style of `.specify/specs/026-p4-exit-refleet/checklists/tasks.md`.
End it with a verdict line, `approve` or `fixes-needed`, and list findings as blocker, major or minor with file:line.
Read-only on everything else. Do not commit.

Check in particular:

1. Every FR, SC, design step and gate 2 row has a task. Your nine plan findings are resolved in the plan or in a task.
2. Each "must fail now" test really fails at that point in the order, and each "must pass now" test really passes.
3. No intermediate state is unsafe or cannot be integrated. Red tests between phases are named.
4. T009's proof, the nine re-captured scenarios (T015) and the wire regeneration (T016) can be carried out as written.
5. File paths, commands and `After` edges are right, and [P] tasks share no files.
