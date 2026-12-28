# Reviewer brief: 030 plan, pass 1

Judge `plan.md` (with `research.md`, `data-model.md`, `quickstart.md`, `consults/`) against `spec.md`, whose gate 1 rulings are fixed, and against
the card `.workspace/tasks/2026-12-27-store-clarify-qa-in-memory.md`. Write the checklist to `checklists/plan.md` in this feature folder, in the style of
`.specify/specs/029-collector-verdict/checklists/plan.md`. End it with a verdict line, `approve` or `fixes-needed`, and list each finding as blocker,
major or minor with file:line. Read-only on everything else. Do not commit. Start no paid run.

Check in particular:

1. Every FR and SC maps to a design step and a proof. Every departure from the approved spec is in the gate 2 table (G1 to G9), none hidden.
2. The tables in `data-model.md` are complete. No run disappears, and no failed run counts as 0.
3. The storage fix: only a person's answers are stored; no path returns another repository's answers, including a run without a `repo_url`;
   with memory off, nothing changes. Check the claims about `question_host.py`, `hindsight_client.py`, `fake.py` and `project_key`.
4. Replay: the marker condition, the frozen anchor recorded before the change, and the claim that only one pinned memo key changes.
5. The round: the gate policy, the calibration ledger's isolation (`src/sdlc/calibration/labels.py`, `src/sdlc/board/schema.py`), order, stops, cost.
6. Every consult finding is adopted or rejected with a reason.
7. The claims about files and tests are true in the tree. No source file, test or document that must change is missing.
8. The Constitution Check is honest, principles III, IV and V in particular.
