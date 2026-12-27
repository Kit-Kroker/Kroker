# Reviewer brief: 030 tasks, pass 1

Judge `tasks.md` against `plan.md`, `spec.md`, `data-model.md` and `research.md` in `.specify/specs/030-memory-benefit`.
Write the checklist to `checklists/tasks.md` there, in the style of `.specify/specs/029-collector-verdict/checklists/tasks.md`.
End it with `VERDICT: approve` or `VERDICT: fixes-needed`, and list findings as blocker, major or minor with file:line.
Read-only on everything else. No commits, no paid runs.

Check in particular:

1. Every FR, SC, design step and gate 2 row has a task.
2. Each "must fail" test really fails at that point for the stated reason, and T007's anchor can be recorded before the change with the existing harness.
3. No intermediate state is unsafe or cannot be integrated. Red tests between tasks are named, the pinned memo key between T011 and T012 included.
4. Paid work is only in T017 and T018 and cannot start without the owner's go. The stops are complete.
5. File paths, commands and `After` edges are right, and tasks marked as parallel share no files.
