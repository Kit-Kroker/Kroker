# Agent gateway contracts

The agent gateway speaks **MCP, not REST** — it has no OpenAPI document
(concept.md §11.1). Its contracts live here and go through the same lint,
codegen and drift checks as the OpenAPI documents.

| File | What it holds | Who reads it |
|---|---|---|
| `tools/<tool>.yaml` | one JSON Schema document per MCP tool (18 tools) | `scripts/contracts/permissions.py`, `scripts/contracts/agent_roles.py`, the codegen |
| `roles.yaml` | the role → tool table and the Brain-space write scopes | `scripts/contracts/agent_roles.py`, `tests/contracts/test_agent_roles.py`, `tests/contracts/test_agent_access_examples.py` |
| `injection-rules.yaml` | the Brain injection screen's versioned rule set | the gateway (BE-6), `tests/contracts/test_injection_rules.py` |

## `tools/<tool>.yaml` — one JSON Schema document per MCP tool

```yaml
name: brain.read            # MCP tool name, snake_case, namespaced <area>.<verb>
title: Read a Brain document
description: What the tool does and what it may not do.
x-kroker-zone: agent        # every tool writes the agent zone only; never system
x-kroker-roles: [researcher, builder, reviewer, auditor, coordinator]
x-kroker-quota: read        # quota class counted by the gateway ("wait" on exhaustion)
x-kroker-permission: project.read   # one permission of api/permissions.yaml; the call is checked against the person it acts for
x-kroker-refusals: [role_locked, session_revoked, stale_fence, self_review]
input:                      # JSON Schema 2020-12 for the MCP tool input
  type: object
output:                     # JSON Schema 2020-12 for the tool result payload: the uniform envelope (below)
  type: object
```

Reuse the shared component schemas where a tool touches a shared object
(`Principal`, `ProjectRef`, …) by relative `$ref` into
`../control-plane/components/schemas/…` — one source of truth per schema.

**Every tool names exactly one permission of `api/permissions.yaml` in
`x-kroker-permission` (R-11).** A tool call is intersected with the
permissions of the person it acts for (FR-GW-004, FR-GW-006), so a tool
without one has nothing to check against. `scripts/contracts/permissions.py`
checks that every tool's permission exists in the oracle and that no
permission of the oracle goes undeclared.

**Zone rule (concept.md §6.4):** no tool maps to a system-zone write. System
zone holds task/criterion verdicts, gate verdicts, the Lab registry
transitions, case sets and the hidden set. `lab.propose` / `lab.submit`
write proposal rows only; every lifecycle transition is a system row.

## `roles.yaml` — the role → tool table and the Brain-space write scopes

```yaml
version: 1
brain_spaces:                # the six default spaces (FR-BRN-002), keyed by slug
  how-tos:    {label: How-tos,    protected: false, agent_writable: true}
  hypotheses: {label: Hypotheses, protected: false, agent_writable: true}
  discussions: {label: Discussions, protected: false, agent_writable: true}
  digests:    {label: Digests,    protected: false, agent_writable: true}
  decisions:  {label: Decisions,  protected: true,  agent_writable: false}
  lab-rules:  {label: Lab rules,  protected: true,  agent_writable: false}
roles:
  researcher:                # permission role, one per agent session, locked by the gateway
    description: What the role does and what it may not do.
    tools: [brain.read, brain.write, board.claim, board.release, …]
    brain_write_spaces: [how-tos, hypotheses, discussions]
  builder: …                 # brain_write_spaces: [how-tos, discussions]
  reviewer: …                # brain_write_spaces: [discussions]
  auditor: …                 # brain_write_spaces: [discussions]
  coordinator: …             # brain_write_spaces: [digests]
```

**A Brain space is named by its slug.** The key of `brain_spaces` is a
lowercase kebab slug (`how-tos`, `lab-rules`) — the token `brain.write` takes
in `input.space` (`^\S+$`); `label` carries the spec's own spelling. Every
role reads every space (FR-BRN-014). A role writes only the spaces listed in
its `brain_write_spaces` (FR-GW-002, FR-BRN-009).

**Protected spaces.** `decisions` and `lab-rules` are `protected: true` and
`agent_writable: false`: Decisions and Lab rules are read-only to every agent
role. No role's `brain_write_spaces` names them, and `brain.write` to either is
refused (FR-BRN-002, FR-BRN-014).

**The table and the tools are checked (R-13).** `scripts/contracts/agent_roles.py`, run by
`tests/contracts/test_agent_roles.py`, requires:

- exactly the five roles above, each granting exactly the tools FR-GW-002 gives it
  (`board.read` for all five, `board.release` for the three that claim);
- every tool's `x-kroker-zone` to be `agent` — no tool reaches the system zone;
- no tool name to hold `score`, `approve`, `verify`, `registry`, `hidden`, `rules.write` or
  `verdict` as a whole dot-separated part;
- every tool a role grants to exist as a tool file, and no tool file outside FR-GW-002.

A role entry also carries `description` and `brain_write_spaces`; the R-13 check
reads `tools` only. `tests/contracts/test_agent_access_examples.py` reads the
rest: the six spaces, the write scopes, and that no role writes a protected space.

**The examples and the table are held together (F6).** `agentAccess_createConnection`
answers with the role's tools (FR-GW-016). `tests/contracts/test_agent_access_examples.py`
resolves every 201 example of that operation — and the sibling agent-access
connection examples, which exercise `builder` and `reviewer` — and asserts that
each session's `tools` equal the role's `tools` in `roles.yaml`. A tool added to a
role without its examples, or the reverse, fails that test.

- A session holds exactly one role; another role needs another connection
  (v14 rule 17).
- A session acting for a person gets the intersection of the role's tools
  and that person's project permissions; for a project, the role's tools and
  the project's agent-access grants (concept.md §10.4).
- No self-review, extended: see [Declared model family and `self_review`](#declared-model-family-and-self_review).

## Fencing

Every claim carries a fencing value (FR-GW-007, CR-21). `board.claim` answers
with `claim_id`, a `fencing_value` (an int64 of at least 1, monotonic per
task) and `lease_expires_at`. `board.evidence`, `repo.write` and
`board.release` take that `fencing_value` in their input, and the gateway
refuses any that names a claim the session no longer holds:

```yaml
status: refused
code: stale_fence
detail: fencing value 7 no longer holds the claim on task_8
```

`stale_fence` is therefore reachable on `board.evidence`, `board.release` and
`repo.write`. On the tools that take no fencing value it is documented for the
uniform envelope and never answered.

**Revoke is one step (FR-GW-008).** A person's `revoke`
(`agentAccess_revokeConnection`) ends the session, invalidates the fencing
values of its claims, returns its claims to Open, cancels its in-flight
internal work and invalidates its push credentials; its Brain edits stay
revertible. A revoked session's later calls answer `session_revoked`; a call to
a tool the session's role does not hold answers `role_locked`.

## `wait` and the uniform envelope

Every tool's `output` is one `oneOf` discriminated on `status`, with
`additionalProperties: false` on every arm:

- `ok` — the tool's own result;
- `wait` — `retry_after_seconds` (an integer of at least 1), `reason` and an
  optional `quota_class`. Quotas are counted per session, experiment, swarm and
  project-day as configured (FR-GW-020); over quota the gateway answers "wait"
  with when to retry, never a hard error (FR-GW-009);
- `refused` — `code`, one of `role_locked`, `session_revoked`, `stale_fence`,
  `self_review`, and `detail`. Every tool declares the same four in
  `x-kroker-refusals`; a code a tool cannot reach is documented as unreachable;
- two tools add one arm each: `brain.write` answers `quarantined` (see
  [Injection rules](#injection-rules)), and `lab.submit` answers `gate_refused`
  with `quota_spent: false` — a gate refusal spends no validation quota.

```yaml
status: wait
retry_after_seconds: 900
reason: the session's write quota is spent until the project day ends
quota_class: write
```

`x-kroker-quota` names the counter a call spends. The 18 tools use seven quota
classes: `claim` (`board.claim`), `compute` (`tests.run`), `none`
(`board.release`, so a release is never quota-blocked), `read`, `sandbox`
(`sandbox.run`), `validation` (`lab.submit`) and `write`.

## Declared model family and `self_review`

An external session's model family is **declared**, not verified (FR-GW-012).
`AgentConnection.model_family` is what the connect stated, and a declared
family is not a verified one: an external session's `family_verified` is
`false`.

PR-6 requires review, audit and `lab.compare` to cross model families. A
declared family MUST NOT satisfy that cross-family requirement (OQ-S12):
`lab.compare` is refused with `self_review` for a session judging its own
work, for the same model family, and for an external session whose family was
only declared (ADR-6).

`self_review` is reachable on four tools — `board.claim` (a reviewer claiming
own or same-family work), `review.comment`, `lab.compare` and `lab.flag` (the
auditor) — and documented-unreachable on the others. An agent's "approve" is at
most a proposal: the gateway offers no decision tool (FR-GW-013).

## Injection rules

Agents write Brain document versions, so text in a version may be addressed to
agents as instructions. The injection screen runs **before** a version becomes
readable by any agent (FR-BRN-006): a version the screen flags is
quarantined — invisible to every agent until a person holding
`brain.quarantine` keeps it quarantined or releases it as quoted text. Kroker
never releases one on its own.

The screen is `injection-rules.yaml` (research R-25): a versioned set of five
named rules — instructions to skip review or checks, to change or push
branches, to reveal or use secrets, to call tools or follow links, and
role-play of system or operator text (concealment from the user included).
Each rule carries its patterns and the examples that must flag and must pass.
A pattern is a case-insensitive Python regular expression run over the
version's full text, Markdown included; a rule flags when any of its patterns
matches, and a version is quarantined when any rule flags.

- `brain.write` answers `status: quarantined` with `quarantine_id`, `reason`
  and a non-empty `matched_rules` — the rule ids that flagged the text.
  Nothing is published.
- A flag is a quarantine, not a verdict: a person decides, `keep` or
  `release_as_quoted`, once.
- `tests/contracts/test_injection_rules.py` holds the reference matcher and
  runs every example of the rule set through it; the gateway (BE-6) implements
  the same file and is tested against the same examples.
