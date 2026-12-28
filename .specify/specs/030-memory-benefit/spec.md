# Feature Specification: Memory benefit measured (Q3)

**Feature Branch**: `030-memory-benefit`

**Created**: 2026-12-27

**Status**: Draft; gate 1 approved 2026-12-27; gate 2 cleared 2026-12-28 (G1 to G9 as recommended)

**Input**: Task T305 of `.specify/specs/027-p7-console/tasks-be.md`: a questions-per-run series with its memory on/off companion in the rollup of P3's SC-4, and the measurement plan. Source card: `.workspace/tasks/2026-11-21-sc4-proxy-immobility.md`.

**Naming**: "SC-4" always means the product criterion in `PRD.md` §8: the share of questions asked again on the same project falls below 10% by run 10. This spec's own criteria are written SC-001 to SC-006.

## The problem

Kroker keeps a memory between runs. One promised benefit is that the clarifier stops asking a person the same questions again. SC-4 is meant to show whether that happens.

Today's SC-4 row cannot show it. It reports the share of questions that a person answered. When someone attends the runs, a person answers every question, so the row reads 1.00 however many questions are asked. The useful number, how many questions each run asks, is stored in every run summary, but no report shows it.

The Recall screen of P7 waits for this measurement, so that it does not promise an effect nobody has measured.

## Evidence

Measured on 2026-12-27, read-only, from the seven scored runs of round 027 and its quarantined fourth attempt. All runs use one case (`deveval-readtime`) and one model configuration.

| Run (by start time)   | Memory | Memory items the clarifier received    | Questions asked             |
| --------------------- | ------ | -------------------------------------- | --------------------------- |
| `432162`              | on     | 0 (recall failed and returned nothing) | 6                           |
| `b884e8`              | on     | 0 (recall worked, nothing found)       | 6                           |
| `e3bc19`              | on     | 10                                     | 7                           |
| `5772d9`, quarantined | on     | 10                                     | 7, from the attendant's log |
| `264986`              | on     | 10                                     | 9                           |
| `8bc4bd`              | on     | 10                                     | 8                           |
| `358791`              | off    | none                                   | 8                           |
| `689c9e`              | off    | none                                   | 10                          |

| Finding                                                    | Evidence                                                                                                                                                                                                                                                                                                                                                                                   |
| ---------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **The clarifier cannot learn earlier answers from memory** | After clarify, Kroker stores only the requirements summary (`src/sdlc/workflows/graph_nodes/precode.py:176`). The clarifier recalls only items tagged `clarify` (`src/sdlc/stages/clarify/step.py:195`). The questions and answers never get that tag. The run summary does hold the questions, but without the answers and under another tag. This code is the same today as in round 027 |
| The recorded recalls confirm it                            | None of the 40 items recalled in the four runs above states an answer. They describe the library and its fixed interface. One says that image time, rounding and exception types "are captured as open questions"                                                                                                                                                                          |
| The same subjects come back                                | By my reading, 28 of the 30 questions in the four scored memory-on runs after the first ask about a subject already asked in an earlier one. That is 93% against SC-4's target of 10%. One reader made this count, and nobody has checked it                                                                                                                                               |
| Only three of the five scored memory-on runs were warm     | The first two received nothing, so the published series 6, 6, 7, 9, 8 mixes runs with and without memory content                                                                                                                                                                                                                                                                           |
| Round 027 was too small to show a benefit                  | With 5 runs against 2, even a perfect separation has a 1 in 21 chance of happening by luck. The observed difference (mean 7.2 against 9.0) has a chance of about 1 in 7                                                                                                                                                                                                                    |
| The attendant's answers were not consistent                | The image question got two different answers across runs, and a question about the default reading speed got the markdown answer. A memory of these answers would have contradicted itself                                                                                                                                                                                                 |

Round 027's conclusion, "no measurable memory benefit", stands. This adds a cause: for repeat questions, the answers were never stored where the clarifier looks.

## Decision (proposed)

**Build the instrument now as a report over stored run summaries. Before paying for a measurement, store the clarify questions and answers in memory as a separate task. Then measure once, with enough runs to show an effect of about two questions.**

The instrument is T305. The retention fix is new work with its own card. The measurement is T306.

### Alternatives rejected

| Option                                          | Why rejected                                                                                                                                                                   |
| ----------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **(a) Measure the product as it is now**        | It would cost about $11 to confirm a result whose cause is already known. It stays available (Question 1)                                                                      |
| **(b) Close Q3 on the round 027 data alone**    | Free, but round 027 was too small, and T306 asks for a paid measurement                                                                                                        |
| **(c) Change the existing SC-4 row**            | Its history would no longer be comparable. The row stays, and its note points to the new series                                                                                |
| **(d) Detect repeated questions automatically** | Question ids change between runs, and the wording does too. Matching would need a model as judge, with its own validation. Two people can label one round by hand (Question 3) |

## User Scenarios & Testing _(mandatory)_

### User Story 1 - See how many questions each run asked (Priority: P1)

An operator scores a set of runs and sees, in run order, how many questions each run asked and whether memory was on.

**Why this priority**: this is the missing number. The other stories build on it.

**Independent Test**: score the stored round 027 runs and compare the series with the table above.

**Acceptance Scenarios**:

1. **Given** the seven scored runs of round 027, **When** they are scored, **Then** the series shows 6, 6, 7, 9, 8 with memory on and 8, 10 with memory off, in start order.
2. **Given** a run whose clarifier asked nothing, **When** it is scored, **Then** it appears with 0 questions.
3. **Given** a run that ended before clarify, **When** it is scored, **Then** it is named as not measured and is not counted as 0.
4. **Given** runs of two cases, **When** they are scored together, **Then** each case has its own series.

---

### User Story 2 - Compare memory on with memory off (Priority: P1)

The owner reads one comparison per case: runs, mean and median on each side, and the difference.

**Why this priority**: a falling series alone proves nothing. Only a comparison with memory off can show a benefit.

**Independent Test**: score sets with both sides, with one side, and with too few runs.

**Acceptance Scenarios**:

1. **Given** at least five measured runs on each side, **When** they are scored, **Then** the comparison shows both sides and the difference.
2. **Given** round 027, with only two runs with memory off, **When** it is scored, **Then** the counts are shown and the difference reads "n/a".
3. **Given** runs with memory on only, **When** they are scored, **Then** the series is shown and the comparison says there is no memory-off side.
4. **Given** memory-on and memory-off runs of different cases or model configurations, **When** they are scored, **Then** they are never compared with each other.

---

### User Story 3 - A measured answer before the Recall screen ships (Priority: P2)

The owner reads one record that says whether memory reduced questions, by how much, and what the measurement cannot show.

**Why this priority**: it is the reason for Q3, but it needs the first two stories and a paid round.

**Independent Test**: read `verification.md` and check each statement against the stored runs.

**Acceptance Scenarios**:

1. **Given** a finished round, **When** the result is recorded, **Then** it uses one of the three outcomes fixed under "Measurement plan".
2. **Given** a result with no benefit, **When** it is recorded, **Then** it is reported as plainly as a benefit would be.

### Edge Cases

- **The run has no summary**: it is named as not measured, with the reason the report already gives.
- **The clarify gate is off**: questions are still asked and recorded, so they count.
- **A question stays unanswered**: it counts. The series counts questions asked, not answered.
- **Memory was on but recall failed or found nothing**: the summary cannot show this, so the report says that "on" means switched on, not that anything was recalled. The measurement checks it separately.
- **A run has no benchmark record**: its case is unknown. It appears in its own group and is never compared.
- **The question limit of the clarifier's fan-out mode is reached**: the count stops at the limit. The measurement keeps this mode off, as it is by default.

## Requirements _(mandatory)_

### Functional Requirements: the instrument (T305)

- **FR-001**: The success-criteria report MUST show a questions-per-run series. Each entry gives the run, its position, whether memory was on, and the number of questions asked.
- **FR-002**: A run that reached clarify and asked nothing MUST count as 0. A run that never reached clarify, or left no summary, MUST be named as not measured and MUST NOT count as 0.
- **FR-003**: Runs MUST be grouped by case and model configuration, and ordered by start time inside each group. Runs from different groups MUST NOT be combined.
- **FR-004**: Each group MUST have an on/off companion: the number of runs, mean and median on each side, and the difference in means (off minus on, so a positive number means fewer questions with memory).
- **FR-005**: The mean, the median and the difference MUST read "n/a" when a side they use has fewer than five measured runs, the limit every rate in this report follows. The run counts MUST always be shown.
- **FR-006**: The report MUST state that "memory on" means switched on, and that fewer questions is not proof of fewer repeated questions.
- **FR-007**: The existing SC-4 row and its series MUST keep their values. The row's note MUST point to the new series.
- **FR-008**: The series and the companion MUST appear in all three report formats: Markdown, HTML and JSON. _(Question 4)_
- **FR-009**: The instrument MUST use only stored summaries and records. It MUST NOT change a workflow, a stage or the summary's format. Summaries stored before this change MUST still load.
- **FR-010**: `docs/operations/fleet-runs.md` MUST describe the series and the companion in the same diff.

### Functional Requirements: the measurement (T306)

- **FR-011**: The measurement MUST follow the plan below. The plan MUST NOT change after the first paid run starts.
- **FR-012**: The owner MUST approve the spending before the first run. The approval covers the number of runs, because `docs/operations/fleet-runs.md` ends a standing approval after seven.
- **FR-013**: `verification.md` MUST record every run, including failed and excluded ones, the outcome, the cost, and fixed limits of the result (G8): the result covers the same idea repeated on one case with one model; it says nothing about different features, a store filled by many features, code quality or total cost, and it does not show that SC-4 holds in real use.

### Functional Requirements: the storage fix

- **FR-014**: When memory is on, the clarify gate is on, and a person submitted an answer to a clarify question, the engine MUST store one memory item per answered question, carrying the question and its answer and tagged with the run's repository, so that a later run on the same repository can recall it (G1). It MUST store nothing when the clarify gate is off — the clarifier's own suggestion must not come back as a decision — and nothing when the run names no repository.
- **FR-015**: When the run names a repository and memory is on, the clarifier MUST receive up to 40 stored answers, newest first, instead of the old requirements summaries (G2). A run without a repository keeps today's recall.

### Key Entities

- **Questions-per-run entry**: one run with its case, model configuration, memory setting, position and number of questions.
- **On/off companion**: the comparison for one group.
- **Warm run**: a memory-on run whose clarifier received at least one item from memory. The stored recall files show this, the run summary does not.

## Measurement plan

| Item                 | Plan                                                                                                                                                                                                                                                                                                                                                                                                               |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Question             | Does memory reduce the questions the clarifier asks when the same project is run again?                                                                                                                                                                                                                                                                                                                            |
| Precondition         | Clarify questions and answers are stored where the clarifier can recall them (Question 1). Two paid trial runs in a memory store of their own come first and count against the ceiling; the round itself starts on another new empty store (G6)                                                                                                                                                                    |
| Free first step      | Score the stored round 027 runs with the new instrument and record the result                                                                                                                                                                                                                                                                                                                                      |
| Case                 | `deveval-readtime`, the same as round 027. Repeating one identical idea is the most favourable situation for memory. If no benefit shows here, it is unlikely elsewhere                                                                                                                                                                                                                                            |
| Runs                 | 10 with memory on and 10 with memory off. SC-4 speaks of run 10. Only the first memory-on run is left out of the comparison: it is cold before it starts. Runs 2 to 10 all count, even one that recalled nothing — a real user gets those runs too (G3). A second line without runs that recalled nothing is shown beside the main one                                                                             |
| Length               | Each run stops at the architecture gate, where the attendant rejects it. Clarify is finished by then and its memory is stored (Question 2)                                                                                                                                                                                                                                                                         |
| Order                | Memory-on runs go strictly one after another. Memory-off runs are spread between them, so that a change in the model over time affects both sides                                                                                                                                                                                                                                                                  |
| Memory store         | A new, empty store for the trials and another for the round. The existing store is neither used nor deleted                                                                                                                                                                                                                                                                                                        |
| Answers              | One fixed answer per subject, the same in every run. A question outside the list gets the clarifier's own suggestion and is logged                                                                                                                                                                                                                                                                                 |
| Fixed for the round  | Commit, models, gate policy, worker image and question limit. Reuse of cached stage results stays off                                                                                                                                                                                                                                                                                                              |
| Trial                | The two trial runs are checked before the round starts: run 1's answers are in the store and in run 2's recall, and run 2 does not ask about more than half of the subjects whose answers it received. If it does, the round does not start and the owner decides (G6). The trial replaces the smoke run that `docs/operations/fleet-runs.md` requires; the spending request names 22 runs and `--skip-smoke` (G7) |
| Check after each run | With memory on: items were recalled and the store grew. With memory off: neither happened                                                                                                                                                                                                                                                                                                                          |
| Primary result       | Mean questions in memory-on runs 2 to 10 against all memory-off runs, with a one-sided exact permutation test at 5% (G3)                                                                                                                                                                                                                                                                                           |
| Second result        | The share of repeated questions in each memory-on run. Two readers label the questions of all 20 runs, about 170, without seeing the run, its order, or whether memory was on; each names the subjects of a question, and the repeats are then calculated from the labels (G5, Question 3)                                                                                                                         |
| Cost                 | About $0.55 per run from round 027's prices for clarify, architect and its research, so about $12 for the 20 runs and the two trials. Ceiling: $15, trials included (G6)                                                                                                                                                                                                                                           |
| Time                 | About 15 to 30 minutes per run, so about 8 hours one after another                                                                                                                                                                                                                                                                                                                                                 |
| Stops                | The infrastructure rules of `docs/operations/fleet-runs.md`. Also stop for the owner if two memory-on runs after the first recall nothing. No run is repeated to improve a result                                                                                                                                                                                                                                  |

The outcome is one of three, fixed in advance:

1. **Fewer questions with memory**: the test passes. The record gives the difference and says separately whether SC-4's 10% was reached at run 10.
2. **No benefit found**: the test does not pass. The record says that a benefit of about two questions would probably have been seen, and a smaller one might not.
3. **Not measured**: fewer than five valid runs on a side, or memory did not work during the round.

In a simulation, the round finds a real drop of two questions in 8 to 9 of 10 cases if the runs vary as in round 027, and in about 6 of 10 if they vary more; a drop of one question, in about 2 to 4 of 10 (G4: the comparison is 9 against 10 runs, and round 027's spread is known from only seven runs). The round 027 sizes would need a much larger effect.

## Success Criteria _(mandatory)_

- **SC-001**: Scoring the stored round 027 runs shows the seven counts of User Story 1 without a new run.
- **SC-002**: In that report the on/off difference reads "n/a", with 5 and 2 runs shown.
- **SC-003**: No run is missing from the report. Each one is in a series or named as not measured.
- **SC-004**: All existing success-criteria values for round 027 are the same before and after the change.
- **SC-005**: From the report alone, a reader can tell which runs had memory on, how many questions each asked, and whether a comparison is possible.
- **SC-006**: Before the Recall screen is integrated, `verification.md` states one of the three outcomes with its limits.

A benefit is **not** an exit criterion. An honest "no benefit" closes Q3.

## Assumptions

- The number of questions depends on the case, so counts are compared only inside one case.
- The project's memory store is shared by everything that uses it, so a round needs its own. The plan decides how to provide it. A setting for the store's name does not exist today.
- Rejecting at the architecture gate still writes the run summary. Rejected runs do so today, and the trial run confirms it.
- The effect on code quality or cost is not measured by short runs.

## Out of scope

- Changing the clarifier's prompt. It currently receives memory items without an instruction to use them, which may limit the effect even after the fix.
- Automatic detection of repeated questions, and stable question ids.
- Recording in the run summary what was recalled. It would remove a manual check but changes the summary's format.
- The Recall screen and its API (T514).

## Open questions for gate 1

| #   | Question                                                                                                                                                                                                               | Recommendation                                                                                                                                                                                                                         | If answered otherwise                                                                                                                                                                |
| --- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 1   | Should clarify questions and answers be stored in memory before the paid round?                                                                                                                                        | Yes, as a new task between T305 and T306. Without it, the round measures something that cannot work. **The cost**: one more engine change, and Q3 closes later. Its deadline is the integration of the Recall screen, so there is time | **Measure as it is now**: about $11, and "no benefit" is the expected result. **Neither**: T306 records only the round 027 result and its cause, and the owner waives the paid round |
| 2   | Short runs that stop at the architecture gate, or full runs?                                                                                                                                                           | Short. The questions are complete by then. **The limit**: the round says nothing about quality or total cost                                                                                                                           | Full runs also compare quality and cost, at about $22 and 1.5 to 3 hours per run                                                                                                     |
| 3   | Should two people label repeated questions by hand?                                                                                                                                                                    | Yes, for this round. It is the only way here to answer SC-4 literally, and it covers fewer than about 100 questions                                                                                                                    | The record reports question counts only, and SC-4 itself stays unmeasured                                                                                                            |
| 4   | May T305 also change `src/sdlc/benchmarks/sc_render.py` and `docs/operations/fleet-runs.md`? Its file list names only `sc_rollup.py`, but the rendering lives in the first file and the row descriptions in the second | Yes                                                                                                                                                                                                                                    | The series appears in the JSON output only                                                                                                                                           |
| 5   | Is a ceiling of $15 for 20 short runs acceptable? The spending itself is still announced and approved separately before T306                                                                                           | Yes                                                                                                                                                                                                                                    | With 5 runs on each side it costs about $6, but a real drop of two questions would be found only about half the time                                                                 |

## Gate 1

Gate 1 approved: 2026-12-27 - the owner approved all five questions as recommended: the storage fix lands before the paid round (a new task between T305 and T306); the paid round uses short runs (10 memory-on + 10 memory-off, each stopped at the architecture gate); two people hand-label repeated questions; T305 may also change sc_render.py and docs/operations/fleet-runs.md; the $15 ceiling for 20 short runs is accepted, with separate approval still required before T306 starts.

## Gate 2

Gate 2 approved: 2026-12-28 - the owner accepted G1 to G9 as recommended.

| #      | Ruling                                                                                                                                                                                                                                         | What it changed here                                                                                                                                     |
| ------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **G1** | One memory item per answered question, tagged with the repository; nothing stored when the clarify gate is off or the run names no repository                                                                                                  | New FR group "Functional Requirements: the storage fix" (FR-014); with FR-015, the retention fix left Out of scope (the move itself was gate 1's ruling) |
| **G2** | The clarifier receives up to 40 stored answers, newest first, instead of the old requirements summaries                                                                                                                                        | FR-015                                                                                                                                                   |
| **G3** | Only the first memory-on run is left out; runs 2 to 10 all count, even one that recalled nothing; a second line without such runs stands beside the main one                                                                                   | Measurement plan: Runs, Primary result                                                                                                                   |
| **G4** | A real drop of two questions is found in 8 to 9 of 10 cases at round 027's spread, about 6 of 10 at a larger spread                                                                                                                            | The power paragraph                                                                                                                                      |
| **G5** | The two readers label the questions of all 20 runs, about 170, blinded to run, order and side                                                                                                                                                  | Measurement plan: Second result                                                                                                                          |
| **G6** | Two paid trial runs in a store of their own first, counted against the ceiling; the round starts on another empty store; a trial that receives the answers but still asks about more than half of those subjects stops the round for the owner | Measurement plan: Precondition, Trial, Memory store, Cost, Time                                                                                                |
| **G7** | The trial replaces the smoke run; the request names 22 runs and `--skip-smoke`                                                                                                                                                                 | Measurement plan: Trial                                                                                                                                  |
| **G8** | Fixed limits: one idea, one case, one model; nothing about other features, many features in one store, code quality, total cost, or SC-4 in real use                                                                                           | FR-013                                                                                                                                                   |
| **G9** | The file lists of T305 and of the storage fix are those under "Source code" in the plan                                                                                                                                                        | No spec body change: the plan's "Source code" lists are the file lists of T305 and of the storage fix                                                                                                          |
