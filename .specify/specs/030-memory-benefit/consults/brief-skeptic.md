# Skeptic brief: 030 memory benefit, pressure-test the locked decisions

Read-only consult. Do not edit source, do not commit, start no paid run. Write your answer to
`.specify/specs/030-memory-benefit/consults/skeptic.md`, then say you are done.

Read `spec.md` in this folder. Gate 1 is approved: the aim is not to reopen the rulings but to find where they give a wrong or
misleading result, and the smallest fix. Round 027 data (read only): `/home/maksim/work/kroker-fleet-runs-027/` and `-evidence/`.

Attack these. For each: does it hold, the concrete failure, the smallest fix, evidence with path:line.

1. **The cause.** "The clarifier cannot learn earlier answers from memory", because only the summary is stored under the `clarify` tag
   (`src/sdlc/workflows/graph_nodes/precode.py:172-178`, `src/sdlc/stages/clarify/step.py:195-200`). Is there any other path by which an answer reaches the clarifier?
2. **The primary test.** Warm memory-on runs only, against all memory-off runs, one-sided exact permutation at 5%. Is dropping cold runs after the fact
   legitimate? Are the memory-on runs exchangeable although each one builds on the last? Is 10 against 10 really enough for a drop of two?
3. **Short runs.** Stopping at the architecture gate. Does it change what memory holds for the clarifier? Does anything still depend on later stages?
   Is about $0.55 per run right (027 role costs: clarify, architect, research)? What is missing from the $15 ceiling?
4. **One identical idea ten times.** Would a positive result say anything about real use? What must `verification.md` not claim?
5. **Hand labels.** Two people label repeats. What makes the labels unreliable, and are the readers blind to memory on/off?
6. **Counts as a proxy.** How can the count fall for a bad reason (for example, fewer but broader questions, or a wrong stored answer that silences a needed one)?
   Would the plan notice?
7. **The proposed storage fix.** One memory item per question a person answered, own kind, tagged with the project, and the clarifier's recall narrowed to that kind.
   New commands behind `workflow.patched`. All projects share the bank `project:default` today. What goes wrong?
8. **The instrument.** Zero-question runs count as 0, runs that never reached clarify are "not measured", groups by case and arm, "n/a" below five runs on a side.
   Construct inputs that make it mislead.
