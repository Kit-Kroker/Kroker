# CR-QA-02 (DRAFT — QA track, 2026-12-17): MSW persona identity examples are missing, and Ann's

# example contradicts AS-ID-02

**Status**: draft, for owner sign-off (contracts frozen at `api-v1.0.0`; example changes are
owner-gated — `docs/roadmap/p7-delivery.md` §6).
**Raised by**: QA-3 Q301 (Playwright scaffold), chaos hardening pass.
**Requester**: QA implementer seat, on behalf of the QA track.

## Gap 1 — six personas cannot sign in on MSW

tasks-qa.md §Personas: "On MSW a persona is the `identity_getMe` case of the scenario." The
example index holds exactly one `identity_getMe` case — Ann's `ok`
(`api/examples/control-plane/identity/identity_getMe.ok.yaml`). Olga, Tess, Pat, Dana, Vic and Ben
have none, so the MSW console cannot sign them in and **every persona-bearing MSW leg of QA-3
(Q302–Q311, Q314) is unrunnable** until examples exist.

**The ask**: `identity_getMe` example cases per persona — at minimum one per distinct role and
membership shape the personas need (Owner Olga; Tech lead Tess; Product owner Pat; Developer Dana
in Billing; Viewer Vic; Ben in Search only), each steering-able as an `x-kroker-example` case of
`identity_getMe` (e.g. `identity_getMe.olga.yaml`, …), or whichever mechanism the owner prefers
that lets MSW answer per-persona.

## Gap 2 — Ann's example contradicts AS-ID-02

AS-ID-02: "Ann is a member of Billing only and Ben of Search only." The `identity_getMe` ok
example gives Ann a **Search** membership (role developer) in addition to Billing. The persona
data follows the spec; the example (or the spec) must change — the owner decides which is
authoritative.

## Interim encoding

`qa/e2e/specs/config/personas.pw.ts` carries both findings as
`test.fail()`-marked change-request tests? — no: they are encoded as failing assertions marked
with the QA-2 discipline (`xfail`-equivalent for Playwright: `test.fixme` with the CR reference),
so the suite stays explicit about the gap and flips to real assertions when the owner signs.
QA-3's harness leg (Q301) is unaffected: it runs as Ann.

## Sign-offs

- [ ] Owner
- [ ] Contracts track (BE)
- [ ] QA track
- [ ] FE track (the MSW layer consumes the examples)
