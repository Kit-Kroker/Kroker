# spec (fixture)

A stand-in for the real spec, citing scenario ids the way the real one does:
a bold definition, a range, an area wildcard, a table cell, a cross-reference.

## User stories

1. **AS-EXIT1-01** — **Given** a chain run, **When** it ends, **Then** it is
   `completed`.
2. **AS-EXIT1-02** — **Given** a swarm run, **When** it ends, **Then** every
   agent session is closed.
3. **AS-ID-01** — **Given** Dana signs in, **Then** she sees Home.
4. **AS-PAR-02** — **Given** a change that breaks a contract rule, **When**
   CI runs, **Then** the matching contract gate fails the change.

## Coverage map

| Clause | Scenarios |
|---|---|
| §18.1 work started from chat | AS-EXIT1-01…02, AS-CHT-* (spec-work.md) |
| §18.4 a person signs in | AS-ID-01 (AS-PLT-01 is the restart case) |
