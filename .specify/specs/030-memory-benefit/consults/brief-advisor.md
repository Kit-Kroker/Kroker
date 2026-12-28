# Advisor brief: 030 memory benefit, open design decisions

Read-only consult. Do not edit source, do not commit, start no paid run. Write your answer to
`.specify/specs/030-memory-benefit/consults/advisor.md`, then say you are done.

Read first: `spec.md` in this folder (gate 1 is approved, do not reopen its five rulings), the card
`.workspace/tasks/2026-12-27-store-clarify-qa-in-memory.md`, `src/sdlc/workflows/graph_nodes/precode.py:144-180`,
`src/sdlc/stages/clarify/step.py`, `src/sdlc/memory/{models,fake,hindsight_client,activities}.py`,
`src/sdlc/workflows/{memory_host,question_host}.py`, `src/sdlc/benchmarks/{sc_rollup,sc_render,evidence,workflow,smoke}.py`,
`docs/operations/fleet-runs.md`. Round 027 data (read only): `/home/maksim/work/kroker-fleet-runs-027/` and `-evidence/`.

For each decision: recommend one option, give the reason, name the hazard, cite path:line. Say what you could not verify.

**D1. How the answers are stored.** Recall keeps 10 facts (`RECALL_KEEP`), and Hindsight extracts facts from each stored text with a model.
- (a) Add the questions and answers to the text of the existing `clarify:` retain. No new command, so no patch marker.
- (b) One item per answered question, with a new kind `clarification` and the tag `stage:clarify`. New commands, so `workflow.patched`. Proposed.
- (c) One combined second item.

**D2. How the clarifier gets them back.** In 027 the ten recalled items were near-duplicate descriptions of the library, so answers could be crowded out.
- (a) Leave the recall alone.
- (b) Narrow its filter to `stage:clarify` plus `kind:clarification`. Only the activity's input changes, so no patch marker. The stored summaries are then no longer read by clarify. Proposed.
- (c) A second recall next to the first. New command.
- Also: is the query `clarify:{title}` good enough to rank answers, and what happens when more than ten accumulate or two answers disagree?

**D3. Whose answers.** With the clarify gate off, the clarifier's own suggestion becomes the answer. Proposed: store only answers a person gave, so that
a model's guess never comes back as a project decision. `ClarifiedRequirements` does not say who answered; where should that be decided?

**D4. The shared bank.** `MemoryConfig.project_bank` is always `project:default` and nothing sets it, so every project shares one bank. A stored summary of
another project is noise. A stored answer of another project could be taken as a decision. One bank per repository is T610 (BE-6), later than this.
- (a) Accept and document. (b) Tag each answer with the project (`cfg.project_key`, else the idea's `repo_url`) and filter on it; store nothing when neither is known. Proposed.
- (c) Set the bank per project now, which overlaps T610.
- Does (b) work with both backends, and is the key stable between benchmark runs of one case?

**D5. The instrument.** Proposed: pure code in `sc_rollup.py`: per `(case_id, arm)` group (joined from the records by run id) one series and one on/off companion;
new fields on `SCRollup`, `sc4_series` untouched. "Reached clarify" = a `clarify` stage line in the summary or at least one question.
No-summary runs come from `no_summary`. Anything wrong with this, or missing in the five-run floor?

**D6. Running the round.** Proposed: `--gate-policy hard` (since 028 a SOFT gate may approve itself and the run would not stop at architecture); a second Hindsight
container with its own empty volume, image pinned; one paid trial run in place of the fleet manual's smoke stamp (a short run cannot satisfy `check_smoke`);
memory switched by the worker's environment between blocks; attendant and labelling tools outside the repository, as in 027. What breaks?
Check that a rejected architecture gate really ends in a stored summary with its clarify retain done.
