// generated — do not edit
// source: api/control-plane, api/data-plane — regenerate with `python -m scripts.contracts.codegen ts`
import { describe, expect, expectTypeOf, it } from 'vitest'
import type { Client } from 'openapi-fetch'
import type { paths as controlPlanePaths } from './control-plane/schema'
import { CONTROL_PLANE_BASE_URL, createControlPlaneClient } from './control-plane/client'
import type { paths as dataPlanePaths } from './data-plane/schema'
import { DATA_PLANE_BASE_URL, createDataPlaneClient } from './data-plane/client'

/** Where a call goes: the stand-in's origin, the base without its last slash
 * (openapi-fetch strips it too) and the path, as the URL parser writes them. */
function where(base: string, path: string): string {
  return new URL(`http://kroker.test${base.replace(/\/$/, '')}${path}`).pathname
}

/** A `fetch` standing in for the server: it answers 200 `{}` and keeps where each call went. */
function server(): { fetch: (request: Request) => Promise<Response>; sent: string[] } {
  const sent: string[] = []
  const fetch = async (request: Request) => {
    sent.push(new URL(request.url).pathname)
    return new Response('{}', { status: 200, headers: { 'content-type': 'application/json' } })
  }
  return { fetch, sent }
}

describe('the generated clients', () => {
  it('are bound to the contract', () => {
    expectTypeOf(createControlPlaneClient()).toEqualTypeOf<Client<controlPlanePaths>>()
    expectTypeOf(createDataPlaneClient()).toEqualTypeOf<Client<dataPlanePaths>>()
  })

  it('refuse a call the contract does not define', () => {
    const refused = (): void => {
      // @ts-expect-error — the contract defines no such operation
      createControlPlaneClient().GET('/not-in-the-contract')
      // @ts-expect-error — the contract defines no such operation
      createDataPlaneClient().GET('/not-in-the-contract')
    }
    expectTypeOf(refused).toBeFunction()
  })

  it('type-checks a call to GET /agent-connections', async () => {
    const { fetch, sent } = server()
    const client = createControlPlaneClient({ baseUrl: `http://kroker.test${CONTROL_PLANE_BASE_URL}`, fetch })
    const { response } = await client.GET('/agent-connections')
    expect(response.status).toBe(200)
    // The base is spelled out here, so a wrong constant in the client shows.
    expect(sent).toEqual([where('/api/v1', '/agent-connections')])
  })

  it('type-checks a call to GET /board/projects', async () => {
    const { fetch, sent } = server()
    const client = createDataPlaneClient({ baseUrl: `http://kroker.test${DATA_PLANE_BASE_URL}`, fetch })
    const { response } = await client.GET('/board/projects')
    expect(response.status).toBe(200)
    // The base is spelled out here, so a wrong constant in the client shows.
    expect(sent).toEqual([where('/data/v1', '/board/projects')])
  })
})
