# Clarify Stage

The clarify stage resolves ambiguities in an incoming feature idea before architecture
and planning. It consumes an `IdeaBrief`, relevant past memories, and an optional
`CodebaseMap` (for brownfield mode). It runs a clarification agent or fans out across
specialist dimension probes (E-85), presents open questions to the human if gates are
active (or uses suggested answers if unattended), judges quality, and outputs a
validated `ClarifiedRequirements` artifact.

The caller (the pipeline workflow) owns the orchestrator workflow lifecycle,
board publishing (`_board_publish`), the stage-artifact memory retention
(`_retain`), and budget checks (`_check_budget`). The stage owns agent prompt
assembly, probe fan-out and merge, question resolution interaction, quality
judging, benchmark recording, and - since 030 - the storing of the answers a
person gave (CLARIFY-1.8), which is the step's own last command sequence, not
the workflow's `_retain`.

## Requirements

### CLARIFY-1.1

The clarify step receives a `StageContext` protocol and required collaborators as keyword
arguments, and never receives the workflow instance or accesses unexported orchestrator
state directly. [FR-101]

### CLARIFY-1.2

The clarify step emits a schema-validated `ClarifiedRequirements` artifact containing
functional requirements, non-functional requirements, out of scope boundaries, and open
questions. [FR-101]

### CLARIFY-1.3

When open questions exist and the clarify gate is not OFF, questions are surfaced to the
user via `ctx.ask_and_wait`. When the gate is OFF, suggested answers are adopted automatically
and reported. Narrowing accepted with the slice: a client signaling `answer_question` before
the unattended branch runs is no longer surfaced as `answered_by="human"` — the step cannot
read workflow question state by design (spec A §3.2). [FR-102]

### CLARIFY-1.4

When `clarify_probes_enabled` is set, the stage fans out specialist probes across live
dimensions, isolates probe failures so single probe errors degrade gracefully, and merges
questions within the configured `clarify_question_cap`. [E-85]

### CLARIFY-1.5

The memoization key incorporates `prompt_digest(cfg)` salt and extra probe/map terms when
probes are enabled, ensuring cache invalidation on prompt or map changes while maintaining
strict flag-off byte-identity. [E-85]

### CLARIFY-1.6

The memo key's recall slot is the run's memory watermark, extended with the stage's recall snapshot hash when memory is on. [FR-402, 021]

### CLARIFY-1.7

Evidence-path discard (023): when `_evidence_paths_enabled()` (patch `023-clarify-evidence-paths` — a wire name recorded in histories, never renamed; False outside a workflow, because the check's only action is a real activity call) AND the mode is BROWNFIELD AND a `repo_path` is set, the fan-out collects the path-like tokens of every question's evidence (route + probes, via `sdlc.validators.path_like_tokens`) and settles them against the repo in ONE batched `paths_exist` activity call (1-minute start-to-close, single attempt, sorted token list pinning the command input). `merge_clarification` then DISCARDs — never recorded on `dropped`, which means "material but lost the cap" — grounded-dimension questions whose evidence cites a missing path: grounded speculation by another route. Flag-off, greenfield, seeded and single-mode runs leave `missing_paths` empty, the tokenizer is never consulted, and the merge is byte-identical to pre-023. [FR-205, E-85]

### CLARIFY-1.8

Storing answers (030, patch `030-clarify-answers` — a wire name recorded in histories, never renamed): AFTER `ctx.record`, the step stores ONE memory item per clarify question a person answered, together and in question order, tagged with the repository key (`memory/repo_key.py` — the cleaned address hashed to 12 hex, so no credential or URL rides a tag). Nothing is stored when memory is off, the gate was off, an answer is empty, or the run names no repository — the clarifier's own suggestion is never a person's answer (G1). "A person's answer" means an answer submitted through the `answer_question` signal, as collected in the map `ask_and_wait` returned; the signal does not carry who sent it. The sends are gathered with `return_exceptions`: one failing or slow item stops neither the others nor the run. [G1, G2]

### CLARIFY-1.9

Recalling answers (030): when memory is on, the step's recall filters by kind and repository — `stage=clarify`, `kind=clarification`, `repo=<key>` — and the per-kind rule (`memory/models.py`, the one definition) keeps up to 40 items, newest first, asked for as `world`/`experience` facts. Without a repository key the recall asks for `kind=stage_summary` only, as before, so the `stage:clarify` tag alone can never leak another project's answers. With memory off nothing is recalled and the prompt is byte-identical to pre-030. [G2, R3, R4]

## Failure modes

- **Model failure or timeout in single mode**: Handled by bounded retry policy or surfaces as workflow failure.
- **Probe failure in fan-out mode**: Bounded retry; on exhaustion or timeout, the failing dimension is dropped from results without failing sibling probes or the overall stage.
- **Evidence citing a missing path (brownfield fan-out, patch 023)**: The question is discarded at merge (CLARIFY-1.7) — never a stage failure; the `paths_exist` activity runs with a single attempt and a missing path is a finding, not an error.
- **Gate timeout**: When `ask_and_wait` reaches timeout, raises gate timeout error per workflow gate policy.
- **Unattended execution**: When gate policy is OFF, suggested answers are used to ensure the pipeline proceeds without blocking.
