# Data model: Memory benefit measured (Q3)

## 1. The report (T305)

New fields on `SCRollup`. All have defaults, so stored reports still load. `rates` and `sc4_series` keep their shape.

| Model | Field | Meaning |
|---|---|---|
| `QuestionPoint` | `run_id` | |
| | `position` | 1, 2, 3 … within its own side of the group, by start time |
| | `memory_enabled` | the run's setting, not proof that anything was recalled |
| | `questions` | number of entries in `RunSummary.clarifications`, answered or not |
| `QuestionSide` | `n` | measured runs |
| | `mean`, `median` | `None` when `n` is below `MIN_RUNS` (5) |
| `QuestionGroup` | `case_id`, `arm` | from the run's benchmark records, else `"unknown"` |
| | `clarify_model` | from the run's `clarify` record, else the summary's `clarify` role, else `"unknown"` |
| | `points` | both sides together, by start time |
| | `on`, `off` | the two sides |
| | `difference` | `off.mean - on.mean`; `None` when either mean is `None` or `case_id` is unknown |
| | `commits`, `commit_flag` | the distinct commits of these runs; the flag names a mixed or unknown set |
| `UnmeasuredRun` | `run_id`, `case_id`, `reason` | |
| `SCRollup` | `question_groups` | sorted by case, arm, model |
| | `questions_unmeasured` | |

**Is a run measured?** The first matching row wins.

| # | Condition | Result |
|---|---|---|
| 1 | No summary | unmeasured, with the terminal class the report already uses |
| 2 | At least one question | measured |
| 3 | A `clarify` stage line with outcome `pass` | measured, 0 questions |
| 4 | Anything else | unmeasured, "ended before clarify finished" |

**What a reader sees when there is no difference**: "no memory-off runs", "no memory-on runs", "n/a: fewer than 5 runs on a side", or "case unknown, not compared".

**Fixed text beside the comparison**: "on" means memory was switched on; the first memory-on run usually has nothing to recall and is included; fewer questions is not proof of fewer repeated questions.

## 2. The stored answer (storage fix)

| Part | Value |
|---|---|
| Kind | `clarification` (new `MemoryKind`) |
| Bank | `cfg.memory.project_bank`, as today |
| Text | `Project decision, given as an answer on <YYYY-MM-DD HH:MM> UTC, for "<title>". Question: <question> Answer: <answer>` |
| Metadata | `stage=clarify`, `repo=<key>`, `run_id`, `question_id` |

`repo` joins `TAG_PROMOTED_KEYS`. `run_id` and `question_id` stay metadata only. The time comes from `workflow.now()`. It also makes the text unique, so a repeated answer counts as new.

**When is an item stored?** All must hold: memory is on; the clarify gate was on and an answer was submitted; that answer is not empty; the run has a `repo_url`; the marker `030-clarify-answers` is taken. The marker is asked for last.

"A person's answer" in the plan means an answer submitted through the question signal. That includes an accepted suggestion and, in the round, the attendant script. The signal does not carry the sender.

**Repository key**: the first 12 hex characters of the SHA-256 of the cleaned address. Cleaning removes the user and password, a trailing `/` and `.git`, and lower-cases the host. A local path is only stripped of the trailing `/` and `.git`. An empty address gives no key. An SSH and an HTTPS address of one repository give two keys, so answers are missed but never mixed.

## 3. The clarifier's recall

| Run | Filters | Items kept | Order | Types |
|---|---|---|---|---|
| Has a repository key | `stage=clarify`, `kind=clarification`, `repo=<key>` | 40 | newest first | `world`, `experience` |
| Has none | `stage=clarify`, `kind=stage_summary` | 10 | as today | as today |
| Memory off | no recall, as today | | | |

The limit, order and types depend on the filter's `kind` and are defined once in `memory/models.py`. Every other recall is unchanged. The watermark rule still applies: an item stored after a run started is not seen by that run.

The prompt block "Relevant memory:" and all `instructions.md` files are unchanged.
