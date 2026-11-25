# Agent gateway contracts

The agent gateway speaks **MCP, not REST** — it has no OpenAPI document
(concept.md §11.1). Its contracts live here and go through the same lint,
codegen and drift checks as the OpenAPI documents.

## `tools/<tool>.yaml` — one JSON Schema document per MCP tool

```yaml
name: brain.read            # MCP tool name, snake_case, namespaced <area>.<verb>
title: Read a Brain document
description: What the tool does and what it may not do.
x-kroker-zone: agent        # every tool writes the agent zone only; never system
x-kroker-roles: [researcher, builder, reviewer, auditor, coordinator]
x-kroker-quota: read        # quota class counted by the gateway ("wait" on exhaustion)
x-kroker-permission: brain.read   # one permission of api/permissions.yaml; the call is checked against the person it acts for
input:                      # JSON Schema 2020-12 for the MCP tool input
  type: object
output:                     # JSON Schema 2020-12 for the tool result payload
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

## `roles.yaml` — the role → tool table (v14 §8.5)

```yaml
roles:
  researcher:      # permission role, one per agent session, locked by the gateway
    tools: [brain.read, board.read, lab.propose, …]
  builder: …
  reviewer: …
  auditor: …
  coordinator: …
```

**The table and the tools are checked (R-13).** `scripts/contracts/agent_roles.py`, run by
`tests/contracts/test_agent_roles.py`, requires:

- exactly the five roles above, each granting exactly the tools FR-GW-002 gives it
  (`board.read` for all five, `board.release` for the three that claim);
- every tool's `x-kroker-zone` to be `agent` — no tool reaches the system zone;
- no tool name to hold `score`, `approve`, `verify`, `registry`, `hidden`, `rules.write` or
  `verdict` as a whole dot-separated part;
- every tool a role grants to exist as a tool file, and no tool file outside FR-GW-002.

A role entry may carry more than `tools` (Brain-space write scopes, for instance); the check
reads `tools` only.

- A session holds exactly one role; another role needs another connection
  (v14 rule 17).
- A session acting for a person gets the intersection of the role's tools
  and that person's project permissions; for a project, the role's tools and
  the project's agent-access grants (concept.md §10.4).
- No self-review, extended: `lab.compare` / review claims are refused for a
  session judging its own work or the same model family (ADR-6, v14 rule 18).
