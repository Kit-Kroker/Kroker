# Idea Intake: Production console — team product on a production platform

- **Slug**: production-console
- **Created**: 2026-11-22
- **Source**: owner conversation (pasted text and voice-transcribed messages), `docs/reference/kroker-ui-spec-v13.md`, `docs/reference/kroker-ui-spec-v14.md` (local), owner research note on agent swarms and AI R&D labs (pasted)
- **Type**: new-capability

## Idea (as captured)

> «Нужно доводить все до production ready, step by step, делать майлстоуны,
> тестироваться и идти шаг за шагом… Конечная цель… описана в V13.»

> «Мы будем придерживаться API First разработки… сначала в Open API YAML
> будем описывать схемы, и потом в параллель делать бэкэнды, фронтенды,
> тесты.»

> «…у нас есть требования к сварму агентов, что они будут работать не
> цепочка, а как сварм через company brain. Это тоже нужно учесть в
> архитектуре и заложить сразу.»

(Owner's words, 2026-11-22. In English: take Kroker to production readiness
milestone by milestone toward the v13 feature set; develop API-first from
OpenAPI YAML with backend, frontend and tests in parallel; design the swarm
and the company brain in from the start.)

## Restated

Turn Kroker from a single-user, localhost PoC into a self-hosted product a
company's team works in — the v13/v14 console — on an architecture that can
later run hybrid, built contract-first in tested milestones.

## Origin & Context

- **Raised by**: the owner.
- **Trigger**: the roadmap re-plan around the v13 team console (P7, PRD
  v1.3, merged 2026-11-22) and the v14 console design that followed the same
  day.

## First-Glance Unknowns

Resolved in conversation on 2026-11-22 (answers recorded in `decision.md`):
deployment model (self-hosted, hybrid-ready); HTTP stack (django-modern-rest,
FastAPI rejected by the owner); whether P3–P6 must close first (no; rescoped
into P7 and an engine-quality track); worker and queue topology; sandbox
technology; whether the swarm gates P7's exit (yes). Still open: §22.
