# P7-OQ-12 — Temporal priority and fairness keys (measurement)

*Run 2026-11-24, P7 phase 1. No model calls, $0.*

## Setup

- Server: `temporalio/temporal@sha256:003508da…` = CLI 1.10.0, **Server
  1.32.2**, UI 2.56.1. This is the image `latest` resolved to on the host;
  `docker-compose.yml` is pinned to the same digest.
- SDK: `temporalio` 1.31.0 (`temporalio.common.Priority(priority_key,
  fairness_key, fairness_weight)`).
- Two throwaway dev servers on ports 17233 and 17234, removed afterwards;
  the running stack on 7233 was not touched.
- Probe: `p7-oq12-probe.py` (this folder). A workflows-only worker first
  turns every workflow into a scheduled activity, so the queue holds a pure
  activity backlog; then one worker with a single activity slot drains it
  and the dispatch order is recorded.
  - **Fairness:** 60 workflows with `fairness_key="A"`, then 12 with
    `fairness_key="B"`. Fair dispatch gives B about half the slots until B
    is empty; FIFO leaves B behind all of A.
  - **Priority:** 30 workflows at `priority_key=5`, then 10 at
    `priority_key=1`. Correct dispatch runs all ten priority-1 tasks first.
- Server variants: default dynamic config, or fairness on
  (`matching.useNewMatcher`, `matching.enableFairness`,
  `matching.enableMigration` = true, as the 1.30.1 release notes require);
  each with the default 4 task-queue partitions, then with 1 partition.

## Results

Dispatch order (`A`/`B`, `h` = priority 1, `l` = priority 5):

| Server | Partitions | Fairness order | B in first 24 (ideal 12) | B last at (FIFO 71) | Priority order | Last `h` at (ideal 9) |
|---|---|---|---|---|---|---|
| default | 4 | `AAAAAAAAABAAAAAAAAAAAAAAAAAB…BBAABB` | 1 | 71 | `hhhhhhhlllhhhlll…` | 12 |
| fairness on | 4 | `ABBBAAAABBABAABAAAABBBAA…` | 10 | 37 | `hhhhlllhlllhlllhhlll…` | 22 |
| default, rep 1 | 1 | `A×58 BBABABBBBBBBBB` | 0 | 71 | `h×10 l×30` | 9 |
| default, rep 2 | 1 | `A×55 BAAAABBBBBBBBBBB` | 0 | 71 | `h×10 l×30` | 9 |
| fairness on, rep 1 | 1 | `ABBAABABABABABBAABBAABBA A…` | 12 | 22 | `h×10 l×30` | 9 |
| fairness on, rep 2 | 1 | `ABABABABABBAABBAABBAABAB A…` | 12 | 23 | `h×10 l×30` | 9 |

## Reading

1. **Priority keys work on 1.32.2 with no configuration.** With one
   partition, all priority-1 tasks ran first in both servers and both
   repetitions.
2. **Fairness keys work on 1.32.2 once opted in.** With the three dynamic
   configs on, project B got exactly its fair share (12 of the first 24
   dispatches) and finished at position 22–23 instead of 71. Without them
   the queue is FIFO.
3. **Both are per partition.** With the default 4 partitions, ordering is
   approximate: the default server leaked a few B tasks early and inverted
   some priorities; the fairness-on server gave B 10 of 24 instead of 12
   and scattered priority-1 tasks to position 22. At real load a partition
   holds its own backlog and the effect evens out; at low volume it is
   statistical, not strict.
4. **Status.** The 1.30.1 release notes call fairness Public Preview;
   Temporal's blog has since called priority and fairness generally
   available without naming a server version. On 1.32.2 fairness is still
   off unless enabled by dynamic config.

## Decision against the accepted rule

The rule was: use them if they work and are generally available on the
pinned version, otherwise quotas and bounds only.

- **They work** on the pinned 1.32.2 (results 1 and 2).
- **Availability:** usable, behind an opt-in. Proposed reading: adopt.
  - `fairness_key` is the **project id**, set by Kroker when it starts work,
    with the three dynamic configs on in the compose `prod` profile.
  - `priority_key` is used internally only: system work, such as event
    hints and merge-gate verification, runs ahead of agent work.
  - Gateway quotas and swarm bounds stay the first line of defence, because
    ordering is per partition (result 3).
- **Contract:** neither key is a public API field in P7; the fairness key
  is derived from the project, never chosen by a caller.

The opt-in and the "Public Preview → GA" status made this a judgement
call, not a mechanical application of the rule. **Owner's sign-off
(2026-11-24): adopted as proposed.**
