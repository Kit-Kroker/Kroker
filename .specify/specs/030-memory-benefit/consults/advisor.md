# Advisor answer: 030 memory benefit, design decisions

2026-12-28. Read-only consult: no source edits, no commits, no paid runs. Sources: this checkout, the stored round 027
files, and GET requests to the running Hindsight container (image `kroker/hindsight:r027`, API 1.2.2), which still holds
the 027 bank. Gate 1's rulings are taken as fixed.

## Summary

| # | Recommendation | Against the proposal |
| --- | --- | --- |
| D1 | (b) One item per answered question, behind `workflow.patched`, written concurrently | Accepted, two additions |
| D2 | (b) Narrow the filter, **and** keep more than ten facts, **and** leave out Hindsight's "observations" | (b) alone is not enough |
| D3 | Decide in `clarify/step.py`, from the dict `ask_and_wait` returns, and store there | Fills the open point |
| D4 | (b) Tag with the **repository**, not `project_key` | The proposed key does not work |
| D5 | Accepted. Add the clarify model to the group, and show commits per group | Two gaps |
| D6 | Accepted with changes. The largest: one trial run from an empty store proves nothing | Several breaks |

**Three things to settle before planning goes on:**

1. **`project_key` is never empty.** It defaults to `"default"` (`src/sdlc/core/models.py:377`), and all seven scored 027
   summaries carry that value. "`project_key`, else `repo_url`" would tag every project `default`: the shared-bank problem
   again, but looking solved (D4).
2. **Ten slots are too few even with the narrow filter.** One run asks 6 to 10 questions. Hindsight stores facts and also
   derived observations, so the second or third run already has more candidates than slots (D2).
3. **A stored item can be lost silently.** Retain is accepted first and extracted later. Three extractions failed on rate
   limits (HTTP 429) during 027, and run `432162` left no clarify fact in the bank at all. One item per question makes
   about eight more extraction calls per run (D1, D6).

## D1. How the answers are stored

**Recommend (b)**: new kind `clarification`, tag `stage:clarify`, behind `workflow.patched`.

**Why**
- (a) keeps the kind `stage_summary` (`src/sdlc/workflows/graph_nodes/precode.py:174`), so no filter can separate answers
  from summaries. That rules out D2 (b). Saving a patch marker is not worth it.
- (c) makes one command instead of eight, but Hindsight splits the text into facts anyway. A fact cut from a long list can
  lose its question. Metadata such as the question id is also only possible per item.

**Text.** Make each item readable alone, because recall returns only the text (`src/sdlc/memory/hindsight_client.py:235`):

> Project decision, answered by a person on 2026-12-28 14:05 UTC, for "<title>". Question: <question> Answer: <answer>

Take the time from `workflow.now()`. State the decision only. "Do not ask this again" would be a prompt change, which the
spec puts out of scope.

**Hazards**
- **A repeated answer is not refreshed.** The document id and operation id come from bank, kind and text only
  (`hindsight_client.py:88`, `:211`). The API schema says a repeated operation id creates no new work. If the answers go
  A, B, A, then B looks newest. The time in the text prevents this.
- **A slow store can hold up clarify.** `_retain` waits up to 120 s, five times (`src/sdlc/workflows/memory_host.py:37`).
  Eight in sequence could take over an hour. Start them together with `asyncio.gather`, in question order, so that the
  worst case stays that of one item.
- **Failure is invisible.** `_retain` swallows errors, and `async: true` returns before extraction. The run cannot report
  a lost answer. D6 has the outside check.
- Skip empty answers. The existing `scrub` covers the new text, but only as best effort.

**Alternative to note in the plan:** Hindsight has extraction modes `verbatim` and `chunks`, and an item can name a
strategy. That would keep the wording exact, but it needs bank configuration, which Kroker does not write today. Consider
it only if the trial shows that extraction damages the answers.

## D2. How the clarifier gets them back

**Recommend (b) plus two changes.** Filter on `stage:clarify`, `kind:clarification` and the repository tag. For this kind
only, keep 40 facts instead of 10, and request the types `world` and `experience` only.

**Why ten is not enough.** Clarify items in the 027 bank today:

| | Count |
| --- | --- |
| Clarify summaries stored | 5 |
| Raw facts from them | 18 (3.6 each) |
| Observations derived from them | 19 |

Observations carry the same tags, so a tag filter does not remove them. Four of the ten items recalled by run `e3bc19`
restate one interface contract. With about eight answers per run, one run gives at least eight facts plus observations.
By run 10 there are 70 or more facts for ten slots. Recall would then leave out whole subjects, and the round would
measure the slot limit instead of memory.

**How**
- Put the per-kind limit in one shared place. Both backends cut at ten separately today: `hindsight_client.py:101` and
  `src/sdlc/memory/fake.py:61`. Without the same change in the fake, tests will not show the real behaviour.
- `RECALL_TOKEN_BUDGET` is 4096 (`hindsight_client.py:107`). Raw facts in the bank average 393 characters, so about 40 fit,
  by a rough four characters per token. Keep the budget at first and check the count in the trial.
- `_filter_tags` already accepts `kind`. No patch marker is needed, because only the activity's input changes.

**The query.** `clarify:{title}` ranks badly: for a benchmark the title is only the case id
(`src/sdlc/benchmarks/workflow.py:330`), which says nothing about images or rounding. With the narrow filter and 40 slots
nearly everything fits, so ranking matters less. Leave the query alone for this round. If the description is added later,
check first whether Hindsight limits query length. I did not verify that.

**Conflicts.** Do not resolve them by rule. Return the facts newest first by `mentioned_at`, with the date in the text, so
the clarifier sees both answers and which is later. Sort inside the client, before the cut.

**Hazards**
- Clarify no longer sees the stored summaries. For 027 this loses little: none of the recalled items held an answer.
- The filters are part of the recall hash, which is part of the memo key (`src/sdlc/stages/clarify/step.py:297`). Expect a
  change in the memory-on golden test (`tests/replay/test_graph_golden.py:113`).
- Fan-out probes never receive recall, only the router does (`step.py:264-268`). Keep that mode off for the round.
- `tests/test_hindsight_recall.py:137` pins the limit of ten. It should stay true for every other kind.

**Rejected:** (a) lets summaries crowd out answers. (c) costs a second recall per run, measured at about 42 s in October,
for text that has shown no value.

## D3. Whose answers

**Recommend: store only a person's answers. Decide it in `src/sdlc/stages/clarify/step.py`, after line 328, from the local
`answers` dict.**

**Why there**
- That dict holds only submitted answers. `ask_and_wait` fills it from `_question_answers` alone
  (`src/sdlc/workflows/question_host.py:83-87`), so its "suggested" branch cannot be reached.
- With the gate off, that branch never runs, so nothing is stored. No extra rule is needed.
- Remember the answered questions there, and store them at the end of the step, after `ctx.record`. The clarify stage then
  owns both writing and reading this kind.

**Do not add `answered_by` to `OpenQuestion`.** The requirements JSON goes into the architect's input
(`src/sdlc/stages/architecture/step.py:68`), the judge and the board. A new field would change those bytes even with memory
off, which touches prompts, memo keys and golden files.

**Do not read `_question_answers` from `clarify_node`.** It works, but adds a cross-host reader that
`src/sdlc/workflows/AGENTS.md` must then list.

**Hazards**
- "A person" really means "someone sent the answer signal". The attendant counts, and so does a person who accepts the
  suggestion. Say so in the clause.
- The comment at the end of `step.py` says retain runs in `clarify_node`. It stays true for the summary only. Update it
  and `clarify.md` in the same diff.

## D4. The shared bank

**Recommend (b), keyed on the repository**: tag `repo:<short hash>` of the normalised `repo_url`.

**Why not `project_key`**
- It is never empty, as above. I found no code that sets it for a feature run. `src/sdlc/cli.py:907` sets the assessment
  input's own field.
- The owner already ruled for banks per repository (OQ-11, 2026-11-24, `docs/roadmap/console.md`). The same key keeps this
  tag consistent with T610.

**Normalising.** Remove any user name and password, a trailing `/` and `.git`, and lower-case the host. Then hash, because
a URL can contain a credential, and the note at `hindsight_client.py:74-78` keeps URLs out of tags.

**Your two questions**
- **Both backends?** Yes. The fake compares metadata by equality. Hindsight needs `repo` added to `TAG_PROMOTED_KEYS`
  (`hindsight_client.py:79`), otherwise `_filter_tags` raises and recall returns an empty, degraded snapshot. I found no
  existing retain that uses the metadata key `repo`, so no other item changes its tags.
- **Stable between runs?** Yes for this case: `/srv/scratch-repos/deveval-readtime` in all seven scored 027 summaries.

**When `repo_url` is missing**, store nothing and use today's recall filter plus `kind:stage_summary`. Recalling
`kind:clarification` without the tag would return every project's answers.

**Hazards**
- A local path is not an identity. Two projects at one path share answers, and a moved repository loses them. An SSH and
  an HTTPS address may also count as two. Document this until T610.
- Old summaries stay mixed between projects. Narrowing the clarify recall removes them from clarify only.

**Rejected:** (a) can present another project's answer as a decision. (c) duplicates T610 and needs a migration.

## D5. The instrument

**The design is right.** The clarify stage line is reliable: `STAGE_ENDED` is emitted for every run, benchmark or not
(`src/sdlc/workflows/benchmark_host.py:104`). A run that fails inside clarify leaves no summary
(`src/sdlc/workflows/graph.py:206`), so it appears under `no_summary`, not as 0.

**Change or add**
1. **Add the clarify model to the group key.** The arm sets only the roles it lists. For this case those are `dev`, `test`
   and `devops`, not `clarify`. Two runs with different clarifier models would share a group, against FR-003. The model is
   in `summary.roles`; all seven scored 027 runs used `zai:glm-5.3`.
2. **Show the commits of each group, and flag more than one.** Runs before and after the storage fix share case, arm and
   model. Scoring them together would average two different memory mechanisms. Today's commit flag covers the whole rollup
   only. A flag stays inside the approved spec; turning the difference into "n/a" would need the owner.
3. **Give each run its position on its own side.** SC-4 speaks of run 10 with memory, not the tenth run overall.
4. **Name the cold run in the note.** The companion's memory-on mean includes run 1, and the plan's primary result does
   not. The two numbers will differ, so the report must say why.
5. **List no-summary runs once, by case.** `NoSummaryRun` has no arm and no memory setting, so it cannot join a side.
6. **A run no record vouches for** gets its own group, never a comparison.

**The floor.** Use `MIN_RUNS` (5), per side. It is enough for a display limit, but five against five is not a test. The
exact permutation test belongs in the 030 record, not in the rollup.

**Do not use `memory_retains`.** It is 0 in every 027 summary, because the event is emitted after the summary is built
(`src/sdlc/stages/retro/step.py`).

## D6. Running the round

### The path you asked about

**A rejected architecture gate does leave a stored summary.** `_retro` runs for every outcome except a stored failure
(`src/sdlc/workflows/graph.py:209`), and `tests/retro/test_retro_stage.py:136` covers this rejection. The clarify retain
calls have returned before the architect starts.

**But "returned" means accepted, not extracted.** Nothing in Kroker waits for extraction. The retro step's `reflect` does
not help: its activity stops after 30 s (`src/sdlc/stages/retro/step.py:37`), while the client polls for up to 540 s.

A rejection also runs the architecture `finish` (`src/sdlc/workflows/graph_nodes/gate.py`), so each run pays for one more
judge call and stores an architect summary. Clarify's filter excludes that summary.

### What breaks

| Risk | What to do |
| --- | --- |
| **One trial from an empty store recalls nothing**, but the plan expects it to show an earlier answer | Do two short trial runs, or put one answer in directly and then do one run. Two test the whole path |
| **The trial fills the round's store**, which must be empty | Delete only the trial's own new volume. Restart the worker too, because it remembers created banks (`hindsight_client.py:37`) |
| **027's attendant approves every gate** | The new one must send `REJECT` at architecture. `REVISE` starts another round |
| **027's answer map is unsafe to reuse** | See below |
| **`--skip-smoke` also skips the dirty-tree check** (`src/sdlc/benchmarks/cli.py:316-322`) | Check `git status --short` by hand, and `tree_dirty` on the records. The fleet manual also requires a fresh owner go for the flag, so name it in the T306 request |
| **Changing `.env` can recreate Hindsight too**, because both services read it | Set the switch in an override file's `environment:`, for `worker` and `worker-harness`. Recreate only those, with `--no-deps` |
| **The memory setting is read when the benchmark workflow starts a cell** (`benchmarks/workflow.py:335`) | Switch only when no run is open. Check `memory_enabled` in each summary |
| **The compose file pulls `hindsight:latest` every time**, which broke 027 | Pin by image id (`sha256:34ffcd7ab1e0…`) with `pull_policy: never`. Use another host port, since 8888 and 9999 are taken |

**The answer map.** I ran 027's matcher over the stored questions, without any model call. 15 of 54 matched nothing and
got the clarifier's own suggestion, which can differ between runs. The first rule, "reading time", catches both image
questions and an HTML question, and its answer says "200 WPM default" although the case fixes 265. Stored, such answers
could raise the number of questions. Write one answer per subject, check each against the case text, and test the matcher
on these 54 questions before the freeze.

**Order.** Use blocks of ON, OFF, OFF, ON. Both sides then share any drift, with about ten restarts instead of nineteen.

### Check after every memory-on run, before the next starts

1. No pending or processing retain operation in the new store.
2. The failed-operation count has not grown. In 027 the round went on after such failures.
3. For this run's id, a clarification fact exists for every answered question (`GET .../memories/list` shows metadata).
4. From the second run on: the clarify recall is not degraded and contains answers.

A run whose answers were lost is still a valid run, but the next one is less warm. Decide before the freeze whether that
is a stop. I suggest a stop for the owner, because it is an infrastructure failure.

### Cost

Clarify, architect and research cost $0.45 to $0.69 per run in 027, mean $0.55, so 20 runs come to about $11 and two
trials add about $1.10. That leaves under $3 of the $15 for judge calls and Hindsight's own model, which I could not
price. Ask whether the trials count against the ceiling.

## Suggested order

1. T305, the instrument. It depends on none of the storage decisions.
2. The storage task: D3 and D1 (write), D4 (tag), D2 (read). One diff, because a half gives no benefit.
3. A free test with the fake backend: an answer from run 1 is in run 2's clarify prompt, another repository's answer is
   not, and a gate-off run stores nothing.
4. The two trial runs, after the owner's go. Then freeze, then the round.

## What I could not verify

- **How well Hindsight extracts a question with its answer.** Only the trial shows it. The API has a `dry-run-extract`
  call, which I did not use because it may call a paid model.
- **Why run `432162` left no clarify facts.** Hindsight was in a crash loop from 23:06, minutes after that retain, which
  fits, but I found no direct proof.
- **Whether excluding observations works as the schema says.** I read the `types` field but sent no recall request.
- **The rate limit of Hindsight's model account.** Eight more extractions per run may cause more 429 errors.
- **Whether a Temporal schedule still writes to the old bank.** 027's own check of this failed with an error.
- **The effect itself.** The clarifier gets the items under "Relevant memory:" with no instruction to use them. It may ask
  again even with every answer in front of it. Outcome 2 stays possible after a correct fix.

**Seen in passing, not part of 030:** the plan stage recalled 0 items in every memory-on 027 run. It filters on
`stage:plan`, and its only such item reads "plan: N tasks" (`src/sdlc/stages/plan/step.py:218`). This may deserve a card.
