# Research: Memory benefit measured (Q3)

Sources: this checkout, the stored round 027 files, and the two consults ([advisor](consults/advisor.md), [skeptic](consults/skeptic.md)). Paths are under `src/sdlc/` unless said otherwise.

## R1. Storing the answers

**Decision**: one item per answered question, with the new kind `clarification` and the tags `stage:clarify` and `repo:<key>`.

**Why**: only a separate kind lets the recall ask for answers and leave out summaries. One item per question keeps each answer with its question when Hindsight extracts facts.

**Rejected**: adding the answers to the existing summary text. It needs no patch marker, but nothing could separate answers from summaries. One combined item: facts cut from a long list can lose their question.

## R2. Whose answers, and where this is decided

**Decision**: in `stages/clarify/step.py`, from the dict that `ask_and_wait` returns.

**Why**: `workflows/question_host.py:83-87` fills that dict from submitted answers only. With the gate off this code does not run, so nothing is stored and no extra rule is needed.

**Rejected**: a new `answered_by` field on `OpenQuestion`. The requirements go into the architect's prompt as JSON, so the field would change prompts and cache keys even with memory off. Comparing the answer with the suggestion: a person may accept the suggestion.

## R3. Which project an answer belongs to

**Decision**: a hash of the run's `repo_url`.

**Why**: `project_key` looks right but is `"default"` in all seven scored round 027 summaries, and nothing sets it for a feature run (`core/models.py:377`). The owner already decided on one store per repository (OQ-11), so the same key fits the later T610. The address was the same in all seven runs.

**No address**: store nothing, and recall today's summaries only. The recall must then also name the kind `stage_summary`. Otherwise the tag `stage:clarify` alone would match the answers of every project.

**Rejected**: `case_id or project_key`, the skeptic's proposal. It would work for the benchmark but leave real projects under `"default"`.

## R4. Getting the answers back

**Decision**: keep 40 items for this kind and ten for all others. Ask Hindsight for the types `world` and `experience` only. Order newest first.

**Why**: round 027's store holds 18 raw facts and 19 derived observations from five clarify summaries. With eight answers per run, ten places are full after one or two runs, and the round would measure the limit. Observations repeat the facts they come from. The `types` field is in the vendored API schema (`tests/fixtures/hindsight-openapi.json`), but its effect was not tried.

**The number 40** is an estimate: about 40 average facts fit in the existing 4096-token request. The trial checks it.

**Rejected**: a second recall beside the first. It costs about 40 seconds per run for text that has shown no value.

## R5. Replay

**Decision**: marker `030-clarify-answers`, taken only when memory is on, a repository is known and at least one answer exists.

**Why**: storing adds commands. Existing recorded histories either run with memory off or stop before the answers, so none of them changes. That also means none of them proves the marker works. A history with memory on and answered questions is therefore recorded **before** the code changes and kept as a frozen anchor.

The narrower recall filter needs no marker: Temporal does not compare an activity's input on replay. It does change the clarify cache key when memory is on. One pinned key in `tests/replay/test_graph_golden.py` changes for this reason, and existing cached clarify results are computed once more.

## R6. The instrument

**Decision**: group by case, arm and clarifier model.

**Why the model**: this case's arms set `dev`, `test` and `devops` only. Two runs with different clarifiers could otherwise share a group, which FR-003 forbids.

| Consult finding | Answer |
| --- | --- |
| The memory-on mean includes the cold first run, the round's result does not | Kept, and the note says so. The report cannot know which runs were cold |
| Runs before and after the storage fix share a group | The group lists its commits and flags more than one |
| A failed clarify could count as 0 | A run without questions counts only if its clarify stage passed |
| A changed store or fan-out mode cannot be seen | Stated in `fleet-runs.md`. The summary does not record either |
| Show the difference in medians and the number of zero-question runs | Not added. Both medians and every run are already visible |
| `memory_retains` could show whether memory worked | Not used. It is 0 in every round 027 run, because the event comes after the summary is built |

## R7. The comparison

**Decision**: memory-on runs 2 to 10 against all ten memory-off runs. One-sided exact permutation test on the means, at 5%.

**Why run 1 only**: it is known to be cold before it starts. Any later exclusion depends on what happened in the run.

**Shared history**: the skeptic warns that memory-on runs are not independent. If memory has no effect at all, the store's content does not matter and the test is valid. If the content does matter, the result belongs to this one history. This is recorded as a limit, not corrected.

**Also reported, without a test**: the mean of memory-on runs 6 to 10, and the trend over runs 1 to 10.

**Chance of finding a real drop** (500 simulated rounds each, 9 against 10):

| Spread between runs | Drop of 1 | Drop of 2 |
| --- | --- | --- |
| 1.35 (round 027, within each side) | 42% | 88% |
| 1.5 (round 027, all runs) | 32% | 81% |
| 2.0 (still possible with so few runs) | 23% | 64% |

## R8. Running the round

| Point | Decision | Reason |
| --- | --- | --- |
| Gate policy | `hard` | Since 028 a SOFT gate can approve itself, and the run would continue into paid coding |
| End of a run | The attendant sends REJECT at architecture | `workflows/graph.py:209` then still writes the summary. REVISE would start another round |
| Order | ON 3, OFF 5, ON 5, OFF 5, ON 2 | Both sides are spread over the round with four switches. Each switch restarts the workers |
| Switching memory | In an override file for the two workers, only when no run is open | The setting is read when a benchmark starts (`benchmarks/workflow.py:335`) |
| Trial | Two runs in a store of their own. The round then gets another new volume, and the workers are restarted, because they remember which banks exist (`memory/hindsight_client.py:37`). No volume is deleted | Trial data in the round's store would make its first run warm, and G3 leaves that run out because it is cold |
| Memory store | A second Hindsight container, new volumes, own port, image pinned by id, never pulled | The compose file pulls `latest` each time, which broke round 027. A tenant name does not work: the server accepts only `default` |
| Calibration ledger | In the round's own runs directory. The workers write `runs/board.sqlite3` below `/app`, and `KROKER_RUNS_BIND` places `/app/runs` there; `SDLC_BOARD_DB` must stay unset. Checked after the first trial run: the new samples are in the round's file and not in the shared one | A person's rejection is scored 0.0 (`calibration/labels.py`). The attendant's rejections are not judgements |
| Clean tree | Checked by hand and in the records | `--skip-smoke` also skips this check |
| Answers | A new map, one answer per subject, checked against the case text and tested on the 54 stored round 027 questions before the freeze | In round 027, 15 of 54 questions matched nothing. One answer said 200 words per minute, but the case says 265 |

**After every memory-on run, before the next start**: no extraction is pending, the count of failed ones has not grown, and every answer of this run is in the store. From run 2 on, the recall worked and returned answers. A missing answer stops the sequence for the owner.

## R9. Labelling

**Decision**: fix a list of about 12 subjects from round 027. Export all questions in random order with neutral ids. Each reader marks one or more subjects per question, alone. Agreement is reported as Cohen's kappa per subject. The readers settle differences before the order and side are revealed.

A repeat is then calculated in two ways, because many questions cover several subjects:

- **strict**: every subject of the question was already answered in an earlier run of the same side
- **broad**: at least one was

SC-4's 10% counts as reached only if the **broad** share in memory-on run 10 is below 10%. The share for runs 6 to 10 stands beside it, because one run has few questions.

## R10. A lower count for a bad reason

Fewer questions can also mean broader questions, or a needed question that a wrong answer silenced. The record therefore also shows, without extra cost:

- subjects per run and the average question length
- for memory-on runs 8 to 10: each subject that was not asked, and whether the stored requirements contain the right answer for it

If questions got broader or an answer is missing, the record says so next to the main result.

## R11. Cost

| Item | Estimate |
| --- | --- |
| 20 runs at $0.55 (round 027: $0.45 to $0.69) | $11.00 |
| 2 trial runs | $1.10 |
| Left of $15 for lost runs and variation | $2.90 |

This case has no rubric, so no judge is paid. If the next run could pass $15, the round stops. With at least five valid memory-on runs after the first and five memory-off runs, the result is still evaluated, and the record says the round was cut short. Otherwise the outcome is "not measured".

## Not verified

- How well Hindsight keeps a question and its answer together, and whether 40 items arrive.
- Whether eight extractions per run hit the provider's rate limit.
- Whether the clarifier uses the answers.

The trial answers all three. If extraction damages the answers, Hindsight's `verbatim` or `chunks` mode is a possible fallback (advisor, D1). It needs a bank setting that Kroker does not write, so the owner would decide.
