# Skeptic brief: 029 collector verdict, locked decisions under pressure

Read-only consult. Do not edit source, do not commit. Write your answer to
`.specify/specs/029-collector-verdict/consults/skeptic.md`, then say you are done.

Read `spec.md` in this feature folder, `src/sdlc/stages/qa/{activities,models,step}.py`, `src/sdlc/stages/code/{step,attempt_failure}.py`,
`src/sdlc/stages/merge/{step,scoping}.py`, `src/sdlc/stages/analyze/step.py`, `src/sdlc/toolchain/adapters.py`.
A working prototype (read or run it, do not edit): `/tmp/claude-1000/s/290971850181/scratchpad/m/{runners,record_exit,collect,sc002,edges}.py`.

The owner has approved these. Try to break them with a concrete command or a path:line, and separate a real defect from a preference:

- **L1.** The verdict comes only from the runner's own exit. Find a contract command where failing tests read as passed, or as "no contract test". Attack the prototype's scan directly.
- **L2.** A contract with no contract test does not fail the attempt and does not block the merge. Follow `no_contract_test` through every consumer of
  `tests_passed`, including `_merge_evidence_all_green` (used only when no toolchain is detected). Can a run ship with no test evidence that today's code would have stopped?
- **L3.** Commands run separately. Which recorded or plausible contract passes today and fails after this change?
- **L4.** Probes never change the verdict. What about a probe that hangs, deletes files, leaves a server on a port, or sits before the test in the same command
  (`ruff check && pytest`)? The plan intends to treat everything before the runner in the same command as its setup.
- **L5.** Judges see failed probes labelled as diagnostics. The task still fails if the QA judge raises any issue. Does the fix release the five shapes at all, or only move the failure?
- **L6.** Unsupported stacks keep the strict rule. When does adapter detection give the wrong answer (empty worktree, mixed stack, first task of a greenfield run)?
- **L7.** Old reports, runs in flight and the replay corpus keep working when `QAReport` and `QAInput` gain fields.

Also attack the evidence table: re-derive any number you doubt from `/home/maksim/work/kroker-fleet-runs-027` and
`/home/maksim/work/Kroker/docs/evidence/r026` (both read-only).
For each: verdict (holds / breaks / holds with a condition), evidence, and the smallest change that fixes a break.
