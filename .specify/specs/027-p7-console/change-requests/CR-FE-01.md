# CR draft — contract gaps found by the shell (T1401)

Additive, for the next minor of the control-plane contract. Number and file
it in `specs/027-p7-console/change-requests/`.

1. **No "For me" count** (FR-SH-001). `RunCounters.needs_me` counts runs, not
   decisions. The console pages `GET /decisions?tab=for_me` (limit 100) on
   every shell refresh to count them. Ask: a count on `DecisionList`, or a
   counter next to `RunCounters`.
2. **A chat with no run has no state** (FR-SH-003). `Thread` says nothing about
   a proposed card waiting for the caller's confirmation, so such a chat can
   carry no "you" badge. Ask: `needs_me` on `Thread`.
3. **A chat's status needs a join** (FR-SH-003/004). `Thread` has only
   `run_id`; the console reads `GET /runs` and then each run not on the first
   page. Ask: a run summary (outcome, needs_me, waiting_on, mode, source,
   ended_at) on `Thread`.
4. **"Scheduled" has no value** (v14 §1.1 puts scheduled chats under Today).
   The outcome set is running, queued, completed, failed, rejected,
   escalated.
