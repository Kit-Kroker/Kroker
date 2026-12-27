# Skeptic brief: 028 calibration cold start, locked decisions under pressure

Read-only consult. Do not edit source, do not commit. Write your answer to
`.specify/specs/028-calibration-cold-start/consults/skeptic.md`, then say you are done.

Read `spec.md` in this feature folder and `src/sdlc/calibration/*.py`, `src/sdlc/stages/retro/step.py`,
`src/sdlc/workflows/graph_nodes/{gate,postplan}.py`, `src/sdlc/observability/summary.py`.

The owner has approved these. Try to break them with a concrete scenario or a path:line, and separate a real defect from a preference:

- **L1.** A person-approved gate is scored by the same outcome label as an automatic approval. Can a bucket become `calibrated` in a
  way that should not permit an automatic approval?
- **L2.** A person's rejection or send-back is recorded as outcome 0.0. What about low confidence (0.10 with 0.0 counts as agreement),
  repeated send-backs in one run, and rejections for reasons unrelated to quality?
- **L3.** HARD gates gather evidence but always ask. What happens at the moment a project switches to SOFT?
- **L4.** `plan_check` passes the author model on. Does anything downstream, or any in-flight run, depend on it being absent?
- **L5.** The four constants stay. Does the wider sample population make any of them unsafe, rather than merely strict?
- **L6.** Merge still never earns trust, with no rule naming it. Does scoring refusals open a path that samples merge, `task:*`,
  `budget`, `deploy` or `clarify` gates?

Also attack the evidence table: re-derive any number you doubt from `/home/maksim/work/kroker-fleet-runs-027` (read-only).
For each: verdict (holds / breaks / holds with a condition), evidence, and the smallest change that fixes a break.
