# CR-QA-01 (DRAFT — QA track, 2026-12-17): idempotency-declaring operations lack serving examples

**Status**: draft, for owner sign-off (contracts are frozen at `api-v1.0.0`; adding examples is an
owner-gated contract change — `docs/roadmap/p7-delivery.md` §6).
**Raised by**: QA-2 Q204 (replayed idempotency key), chaos hardening pass.
**Requester**: QA implementer seat, on behalf of the QA track.

## The gap

Two operations declare the `Idempotency-Key` header and a 409 conflict response, but
`api/examples/**` holds no `idempotency-mismatch-409` example for them, so the examples stub cannot
serve their conflict case:

- `identity_bootstrapOwner`
- `identity_createPat`

Every other `Idempotency-Key` taker of the bundled planes carries the example (41 operations
pinned by `tests/schemathesis/test_idempotency_replay.py`).

## Why it matters

Q204's stub leg proves each key-taking operation's replay behaviour by requesting the declared
conflict case from the stub. For these two operations the stub answers 501 (unknown case) where
the contract declares a conflict — the replay proof cannot run for them. The matrix (Q203) is
unaffected (the gap is example-serving, not permission semantics).

## The ask (owner's choice)

1. Add `identity_bootstrapOwner.idempotency-mismatch-409.yaml` and
   `identity_createPat.idempotency-mismatch-409.yaml` (409 bodies per
   `components/schemas`' conflict problem), or
2. drop the `Idempotency-Key` declaration from the two operations if replay is genuinely not
   intended for them.

## Interim encoding

`tests/schemathesis/test_idempotency_replay.py` carries the change-request test as
`xfail(strict=False, reason="CR-QA-01: ...")` — it runs, fails against today's frozen contract,
and flips to a real passing assertion the day the owner signs and the examples land. QA-2's green
checkpoint stays green with the gap explicitly recorded (FR-X-018 data-gaps discipline).

## Sign-offs

- [ ] Owner
- [ ] Contracts track (BE)
- [ ] QA track
