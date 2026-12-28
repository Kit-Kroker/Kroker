# CR draft — the decision wire carries no fact keys and no answer effects (T1602)

Additive, for the next minor of the control-plane contract. Number it
CR-FE-03 and file it in `specs/027-p7-console/change-requests/`, same flow
as CR-FE-01 and CR-FE-02.

**What the screen does today.** v14 §3 draws every decision detail as a
130px key/value facts grid with one outcome line per button ("Allow once —
the deferred call runs in the same session"). `Decision` carries
`facts: { zone, text }[]` and `answers: { id, label, requires_text }[]`: no
key and no effect. The console therefore (1) splits a fact's text on the
first "Key: value" (key of at most 40 characters, no colon) and leaves the
key cell empty for any other text, and (2) carries the effects in a client
table keyed by kind and exact label
(`dashboard/frontend/src/shared/decisionCopy.ts`).

The table misses every label that differs from v14's wording. The
contract's own examples publish `swarm.checks_undecided` as "Verify the
criterion" / "Send back as a task" where v14 says "Not part of the
contract" / "Keep the old order"; "Approve x-118 only" has a variable part.
Those buttons show no effect line at all (FR-X-018: absent, never
invented), which is correct today and is still a person deciding without
the consequence in view.

**Asks**

1. An optional `key` on each fact: the grid's left cell. Absent keeps the
   text in the value cell alone.
2. An optional `effect` on each answer: the consequence in plain words as
   the catalogue defines it, bound to the answer id so it survives a label
   change.
3. `answered.outcome` is the answer id. The console shows the answer's
   label when the closed decision still lists its answers, and the raw id
   otherwise. Ask: keep `answers` on a closed decision, or add the label to
   `AnswerRecord`.
4. `routed_role` is a role id and "No one holds ‹role›" prints it raw
   (`tech_lead`). Ask: a role display name, or confirm that the client maps
   the seven ids.

**Until then.** Tests pin the "Key: value" split, the nine kinds' exact
copy, and that an untabbed label shows no effect and no title.
