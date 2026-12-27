# Reviewer brief: 028 plan, pass 1

Judge `plan.md` (with `research.md`, `data-model.md`, `quickstart.md`, `consults/`) against `spec.md`, whose gate 1 rulings are fixed.
Write the checklist to `checklists/plan.md` in this feature folder, in the style of
`.specify/specs/026-p4-exit-refleet/checklists/plan.md`. End it with a verdict line: `approve` or `fixes-needed`, and list each finding
as blocker, major or minor with file:line. Read-only on everything else. Do not commit. FEATURE_DIR is
`.specify/specs/028-calibration-cold-start`.

Check in particular:

1. Every FR and SC maps to a design step and a proof. Every departure from the approved spec is in the gate 2 table (G1 to G5), none hidden.
2. The scoring table in `data-model.md` is complete, ordered safely and consistent with `src/sdlc/calibration/labels.py`.
3. R2's claim that no fallback to the old rule is needed: no earlier run could have recorded a sample.
4. R4's choice of one attempt over the advisor's transaction.
5. The claims about files and tests are true in the tree. No source file that must change is missing from the list.
6. The Constitution Check is honest.
