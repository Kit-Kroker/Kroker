import { setupServer } from 'msw/node'
import { describe, expect, it } from 'vitest'
import { CONTROL_PLANE_BASE_URL } from './generated/control-plane/client'
import { handlers } from './generated/msw/handlers'
import { scenarioHandlers, type Scenario } from './msw.scenario'

// T1110: the scenario override layer under the fidelity fixtures. The
// generated handlers pick a case by the x-kroker-example request header and
// default to 'ok'; scenarioHandlers(scenario, handlers) prepends overrides
// so a named case replays the generated handler's case, a typed body
// replaces the response, and an unknown case fails loudly instead of
// silently showing ok data. Everything here is black-box through fetch,
// like coverage.test.ts.

const base = `https://kroker.test${CONTROL_PLANE_BASE_URL}`

async function withScenario(
  scenario: Scenario | undefined,
  run: () => Promise<void>,
): Promise<void> {
  const server = setupServer(...scenarioHandlers(scenario, handlers))
  server.listen({ onUnhandledRequest: 'error' })
  try {
    await run()
  } finally {
    server.close()
  }
}

describe('scenarioHandlers', () => {
  it('with no scenario returns the generated handlers untouched', async () => {
    const overridden = scenarioHandlers(undefined, handlers)
    expect(overridden).toHaveLength(handlers.length)
    await withScenario(undefined, async () => {
      const res = await fetch(`${base}/me`)
      expect(res.status).toBe(200)
      const body = (await res.json()) as { principal?: { display_name?: string } }
      expect(body.principal?.display_name).toBe('Ann Martin')
    })
  })

  it('a named case replays the generated handler case', async () => {
    await withScenario({ 'GET /me': { case: 'signed-out-401' } }, async () => {
      const res = await fetch(`${base}/me`)
      expect(res.status).toBe(401)
      const body = (await res.json()) as { code?: string }
      expect(body.code).toBe('unauthenticated')
    })
  })

  it('a typed body replaces the response with status 200 and application/json', async () => {
    const body = { items: [], next_cursor: null }
    await withScenario({ 'GET /decisions': { body } }, async () => {
      const res = await fetch(`${base}/decisions?tab=for_me`)
      expect(res.status).toBe(200)
      expect(res.headers.get('content-type')).toContain('application/json')
      expect(await res.json()).toEqual(body)
    })
  })

  it('a status of 500 or more is served as application/problem+json', async () => {
    const body = { type: 'about:blank', title: 'Boom', status: 500, detail: 'failing on purpose' }
    await withScenario({ 'GET /decisions': { status: 500, body } }, async () => {
      const res = await fetch(`${base}/decisions?tab=for_me`)
      expect(res.status).toBe(500)
      expect(res.headers.get('content-type')).toContain('application/problem+json')
      expect(await res.json()).toEqual(body)
    })
  })

  it('a key with a {param} matches the concrete request path', async () => {
    const body = { id: 'run_abc', title: 'the overridden run' }
    await withScenario({ 'GET /runs/{run_id}': { body } }, async () => {
      const res = await fetch(`${base}/runs/run_abc`)
      expect(res.status).toBe(200)
      expect(await res.json()).toEqual(body)
    })
  })

  it('an unknown case fails loudly instead of falling through to ok data', async () => {
    await withScenario({ 'GET /me': { case: 'no-such-case' } }, async () => {
      const res = await fetch(`${base}/me`)
      expect(res.status).toBeGreaterThanOrEqual(400)
      const text = await res.text()
      expect(text).toContain('no-such-case')
    })
  })

  it('routes without an override still reach the generated handlers', async () => {
    await withScenario({ 'GET /me': { body: { override: true } } }, async () => {
      const overridden = await fetch(`${base}/me`)
      expect(await overridden.json()).toEqual({ override: true })
      const untouched = await fetch(`${base}/projects`)
      expect(untouched.status).toBe(200)
    })
  })
})
