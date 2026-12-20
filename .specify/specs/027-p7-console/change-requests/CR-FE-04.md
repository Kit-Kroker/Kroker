# CR draft — the chat card carries no label, warning, outcome or keys (T1504)

Additive, for the next minor of the control-plane contract. Number it
CR-FE-04 and file it in `specs/027-p7-console/change-requests/`, same flow
as CR-FE-01 to CR-FE-03.

**What the screen does today.** v14 §2.2 draws a Kroker card in the thread
with a title, key/value rows, Confirm and Cancel, a warning line when the
card needs one, and a status line after the answer. `Card` carries `kind`,
`title?`, `rows: string[]`, `action`, `state: proposed | confirmed |
cancelled`, `confirmed_by` and `confirmed_at`. It carries none of the words
the card shows:

- no confirm label: the console keeps one per kind (Queue run, Create,
  Save, Measure on benchmark, Open), a closed list;
- no key for a row: the console splits a row written "Key: value" and
  leaves the key cell empty otherwise, the same gap as decision facts
  (CR-FE-03);
- no warning: FR-CHT-005 requires a warning line "when the card needs one"
  (the example is queueing work on a graph that is not saved yet), and the
  card cannot know. The console shows none. The earlier build guessed one
  from the kind; that guess is withdrawn;
- no outcome note and no failure: after a confirm the card says only
  "✓ Confirmed by ‹name› · ‹time›", never what the action did ("‹id›
  queued · triage is reading it"), and a confirm that fails has no state on
  the wire: only `cancelled` and `confirmed` exist.

**Asks**
1. An optional `confirm_label` on the card, or a confirmation that the
   per-kind client words are final.
2. An optional `key` on each row, the same shape as the ask on decision
   facts (CR-FE-03).
3. An optional `warning: string | null` on the card, set by the workflow
   when the card needs one (FR-CHT-005).
4. On confirm, an outcome note on the card (`note: string | null`) and a
   `failed` state with its reason, so the thread can show "✓ ‹what
   happened›" or "✕ ‹why›" as v14 draws.

**Until then.** Tests pin the per-kind labels, the "Key: value" split, the
absent warning, and a status line that uses only who confirmed and when.
