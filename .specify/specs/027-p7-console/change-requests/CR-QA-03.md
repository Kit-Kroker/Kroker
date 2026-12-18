# CR-QA-03 (DRAFT — QA track, 2026-12-17): decisions_answerDecision has no scope-missing-403 example

**Status**: draft, for owner sign-off (contracts frozen at `api-v1.0.0`; example changes are
owner-gated — `docs/roadmap/p7-delivery.md` §6).
**Raised by**: QA-3 Q312 (CLI flows), reviewer hardening pass.
**Requester**: QA implementer seat, on behalf of the QA track.

## The gap

`decisions_answerDecision` declares a 403 for a token without the decision-answer scope
(AS-ID-13's refusal), but `api/examples/control-plane/decisions/` holds no
`scope-missing-403` example for it. The stub cannot serve the case, so the matrix's
scope-refusal demonstration (Q203's stub leg and Q312's AS-ID-13 leg at T517) has no answer to
request — the refusal is declared but never exemplified.

## Why it matters

AS-ID-13 (a token without the decision-answer scope is refused for scope) is proven on the stub
by requesting the declared refusal case. Without the example, the CLI leg (T517) cannot bind the
refusal to an answer the contract itself serves — the same shape of gap as CR-QA-01.

## The ask

Add `decisions_answerDecision.scope-missing-403.yaml` (403 body per the problem schema, naming
the missing scope), or document why the scope refusal is carried by another response the example
set already serves.

## Interim encoding

Q312's AS-ID-13 test asserts the refusal through the proxy-mapped problem-403 case; where the
example set cannot serve it, the failure names the gap (recorded in Q904's waiting state). Tracked
alongside CR-QA-01 (idempotency examples) and CR-QA-02 (persona examples).

## Sign-offs

- [ ] Owner
- [ ] Contracts track (BE)
- [ ] QA track
