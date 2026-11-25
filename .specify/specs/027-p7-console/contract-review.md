# 027-p7-console — Review of the pre-crew contract skeleton

Part of the P7 specification ([`spec.md`](spec.md)). The orchestrator
committed `api/CONVENTIONS.md` and `api/control-plane/openapi.yaml` in
87331539, before the crew existed. The brief treats them as a hypothesis.
This file checks them against concept.md §11.1–§11.2 (which win over the
skeleton, per CONVENTIONS "Authoritative sources") and against this spec,
and lists every deviation as an **open contract question** for the
contract authors and the owner. Nothing here edits the skeleton.

**Ruling (owner, spec gate, 2026-11-24):** CR-01…CR-25 are all in scope as
the contract worklist, each recommendation accepted. CR-04 approved: Lab
reads move to the data-plane contract. CR-06 approved: the one-line scope
edit of `docs/roadmap/p7-delivery.md` §3.2 is part of the work. Ownership
per item: `plan.md` §CR ownership.

Legend — impact: **high** = a contract shape every track builds on;
**medium** = an operation or field set missing; **low** = naming.

## Agreements (no action)

- OpenAPI 3.1, `x-kroker-events` for SSE, base paths, problem+json, cursor
  pagination, `Idempotency-Key`, `ETag`/`If-Match`, `operationId` pattern,
  one tag, `security`, `x-kroker-permission`, open enums, capability `404`,
  `mode` discriminated union, `x-kroker-content-class: B` — all match
  concept §11.2 and the binding answers.
- Seven roles, five agent permission roles, three principal kinds,
  person-only decision endpoints, project-scoped lists — match P7-OQ-4,
  P7-OQ-10, concept §10.
- Session cookie and PAT bearer schemes — match concept §10.1–§10.2.
- `/capabilities` under `/api/v1` — matches concept §11.2 (v14 §16.4 wrote
  `/api/capabilities`; reconciled in spec.md).

## Deviations and gaps

| # | Impact | Skeleton | Concept / spec | Question and recommendation |
|---|---|---|---|---|
| CR-01 | **high** | `/work-items/{work_item_id}` **and** `/runs/{run_id}` | CONVENTIONS: "never mint a second run id"; concept §9: work-item fields are run search attributes, no table; spec OQ-S2, FR-WRK-001 | One resource, one id (the run's stable workflow id). Drop `/work-items/*`, or keep it only as a read-only view of `/runs` with the same ids. A re-run is a new run with a `rerun_of` link; triage holds are runs waiting on a decision (FR-WRK-015). (advisor A2) |
| CR-02 | **high** | `/decisions/{decision_id}`; no `dec_` in the prefix list | concept §9 and §18.2: a decision is (run, pending key) in the run, never copied | Add `dec_`: an opaque id that deterministically encodes (stable workflow id, pending key) — not the engine's per-attempt run id, so continue-as-new does not break chat cards. Fix the encoding and the pending-key character set; add a round-trip contract test. The id is an address, not a secret: authorization is checked on every call. (advisor A3) |
| CR-03 | **high** | answer operation shape not yet written | FR-DEC-006, FR-DEC-007 | The answer request MUST name the decision version; a closed or superseded decision → `409` with a stable code (`decision_stale`). The response MUST say `won` or `late` with the winning principal (synchronous; no optimistic success). |
| CR-04 | **high** | `/lab/case-sets`, `/lab/experiments`, `/lab/finalists` in the **control-plane** contract | concept §9: the Lab registry, transitions, metrics, case sets are in the **data plane** (system zone); concept §6.2: the control plane never connects into the data plane | Move Lab reads to the data-plane gateway contract (the browser reads them through channel C), or state how the control plane obtains them without a connection into the data plane. Finalist approval stays a control-plane decision (`lab.finalists`). |
| CR-05 | **high** | no operation that mints the browser's gateway token | concept §10.5, §16: "asks the API for a gateway token before content reads" | Add a control-plane operation that mints the short-lived gateway token for the caller's projects (and spaces, for Brain). Without it no class-A screen can be built. |
| CR-06 | **high** | data-plane scope "artifacts, memory, board, sessions" (p7-delivery §3.2) | spec-agents.md FR-BRN-003: people read and write Brain in the browser; Brain is data plane | Add Brain documents, versions, revert (single and by session), quarantine decisions, recall, and Lab reads (CR-04) to `api/data-plane/openapi.yaml`'s scope. **Needs a one-line change to p7-delivery §3.2** (outside this spec). (advisor A4) |
| CR-07 | **high** | `x-kroker-scenario` not tied to an id scheme | CONVENTIONS rule 4 | Use this spec's acceptance ids (`AS-EXIT1-01`, `AS-DEC-04`, …) as `x-kroker-scenario` values, so QA-1 maps examples to scenarios mechanically. |
| CR-08 | medium | no steer, cancel, re-run on runs; no benchmark start/score | P7-OQ-7: start, list, answer, steer, cancel, benchmark start/score are CLI commands → operations; FR-CLI-001, FR-RUN-011 | Add `/runs/{run_id}/steer`, `/runs/{run_id}/cancel`, `/runs/{run_id}/rerun` (or a start with `rerun_of`), and benchmark start / score operations. |
| CR-09 | medium | no pull / push / release | FR-RUN-020…022 (E-101, off the exit path) | Add task-level pull, push, release operations with lock expiry. |
| CR-10 | medium | none of today's graph routes (`/graphs/catalog`, `/graphs/parse`, `/graphs/serialize`, `/graphs/validate`, `POST /graphs`, `/graphs/{sha}`, `/graphs/shipped`), `/compare`, `/interfaces`, `/fleet/summary`, `/inbox`, `/runs/{id}/answer`, `/runs/{id}/decide` placed | decision.md M0: today's 17 dashboard routes, the board routes and `/chat` get parity operations; FR-PAR-001 | Place each with `x-kroker-parity`; graph routes under `factory`, compare/interfaces under `factory` or `metrics`, board routes in the data-plane contract. A root-path change is needed (the root lists no `/graphs`). |
| CR-11 | medium | no proposals | FR-DEC-040…044 (FR-1513) | Add list, measure, apply, dismiss for proposals; add a prefix (`prp_`). |
| CR-12 | medium | `/pipelines/{id}/measurements` + `/measurements/{id}` | concept §18.3: `POST /pipelines/{id}/draft/measure`; a measurement is a benchmark run | Either shape works; recommend the measurement id **is** the benchmark run id (no new prefix), started from the draft. `factory.measured` and Publish converge on one publish operation, idempotent per measurement (FR-DEC-014). |
| CR-13 | medium | metrics: `/metrics/runs`, `/metrics/decisions` only | FR-RD-010…014, v14 §12 | Add the KPI tiles, closed runs per week, where run time goes, by source, chain vs swarm; Lab health comes from the data plane (CR-04). |
| CR-14 | medium | quotas only as settings | FR-GW-020 "Used today"; concept §9: counters live in the data plane | Settings stay control plane (class C); usage is read from the data-plane gateway. |
| CR-15 | medium | no per-user state | concept §6.1 "per-user state (theme, pins)"; FR-ID-050 | Add per-person preferences (theme, pinned chats). |
| CR-16 | medium | chat: no participants, visibility, pin, card cancel | FR-CHT-005, FR-CHT-008, FR-CHT-009 | Add them; card confirm returns `409` `card_already_confirmed` with the confirming person (FR-CHT-004, skeptic S1). |
| CR-17 | medium | no licence key entry, no data-plane health | FR-ID-042, FR-ID-061 | Add licence upload (company Owner) and a health read for Where data lives (data-plane heartbeat via ingest). |
| CR-18 | medium | agent builder conversation not represented | FR-BLD-001…005 | The builder is a model-backed agent (data plane, like the chat assistant); add operations to start a builder session and post to it, writing only draft fields. |
| CR-19 | medium | PAT schema undefined | FR-ID-033: explicit project scope, expiry, opt-in decision-answer scope | Encode scopes in the PAT schema; audit rows carry the channel (FR-ID-070). |
| CR-20 | medium | cookie scheme omits CSRF | concept §10.1: CSRF token on writes | Document the CSRF header on every unsafe method of the cookie scheme. |
| CR-21 | medium | agent-session claims carry no fencing value | FR-GW-007, FR-SWM-008 (skeptic S2, S4) | Agent-gateway tool schemas: `board.claim` returns a fencing value; `board.evidence` takes it and an exact commit; stale values are refused. |
| CR-22 | low | prefix list lacks member, invite, proposal, decision, experiment (generic `lab_`) | CONVENTIONS ids | Add `mbr_`, `inv_`, `prp_`, `dec_`; consider `exp_` instead of generic `lab_`. |
| CR-23 | low | tag `gateway` for agent connections, quotas, Brain settings | three things are called "gateway" (data-plane gateway, agent gateway, this tag) | Rename the tag (e.g. `agent-access`) to keep the vocabulary unambiguous. |
| CR-24 | low | chat paths `/chat/threads/...` | concept §18.1 diagram: `/chats/{id}/messages`, `/cards/{id}/confirm` | The diagram is illustrative; the skeleton's shape is fine. Recommend keeping the skeleton. |
| CR-25 | low | decision kinds not enumerated | spec-decisions.md §Catalogue | The open enum's known values are the catalogue's kinds (wire spelling decided by the contract). |

## Notes for contract authors

- Every operation that the spec says refuses agent principals (decision
  answer, system-zone writes, card confirm, role or grant changes) MUST
  document that refusal and its problem `code`.
- Automation-context refusals (FR-ID-034) need a distinguishable `code`, so
  tests can tell "not a person" from "automation context" from "not in the
  mapped role".
- Swarm list fields (FR-SWM-037) sit in the `swarm` branch of the `mode`
  union.
