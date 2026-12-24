# CR: rules sweep (T2201)

`interfaces/ui/fidelity/rules.pw.ts` walks every route and checks the v14
business rules. Judgement calls and what the sweep does not cover.

## Changed to satisfy a rule

- The mode label now shows in the chain run header, the chat header, the Inbox
  decision detail, artifact rows and an automation's run history, and carries a
  test hook in the swarm header. The v14 prototype draws it only on Home, Work
  and the swarm view; spec 14 asks for it wherever a run appears. A run whose
  mode the console does not know gets no label.
- The run inspector's jump to a tool escalation reads "waiting for a person"
  for a principal that cannot judge, not "approve or deny".
- Settings, My agents: the planned company sign-in sentence is hidden in
  Community (spec 16.4).

## Accepted readings

- An Inbox list row and the run view's decision links only open a decision, so
  their words ("Approve finalists") are not judging controls.
- "Waiting on you" as a section title names who Home's rows wait on.

## Open, not changed

- Person avatars in the chat timeline and in Settings People/Members are
  rounded squares (the prototype's message avatar, asserted by
  `chat-thread.pw.ts`), while spec 0 says people are round. The sweep checks
  the shared `PrincipalAvatar` only. Needs a design call.
- The contract's `Agent` has no shadow mode, so the agent list cannot mark a
  shadow agent. Shadow marks are checked on pipeline steps and automations.
- The dashboard reads one page of runs for its labels; an artifact or decision
  of an older run shows no label.
