import { afterEach, describe, expect, it } from 'vitest'
import { http, HttpResponse } from 'msw'
import { createKrokerClients, getGatewayToken, readCookie, setGatewayToken } from './clients'
import { useMswServer } from './msw.node'

const server = useMswServer()

const liveFetch: typeof fetch = (input, init) => globalThis.fetch(input, init)

describe('generated Kroker API clients', () => {
  afterEach(() => {
    setGatewayToken(null)
  })

  it('fetches typed /me from the generated control-plane MSW handler', async () => {
    const { controlPlane } = createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
    })

    const { data, response } = await controlPlane.GET('/me')
    expect(response.status).toBe(200)
    expect(data?.principal.id).toBe('usr_ann_01')
    expect(data?.principal.display_name).toBe('Ann Martin')
  })

  it('fetches typed /board/projects from the generated data-plane MSW handler', async () => {
    const { dataPlane } = createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
    })

    const { data, response } = await dataPlane.GET('/board/projects')
    expect(response.status).toBe(200)
    expect(Array.isArray(data?.items)).toBe(true)
  })

  it('attaches X-CSRF-Token on unsafe control-plane writes and omits it on GET', async () => {
    let seenGetCsrf: string | null = 'unset'
    let seenPatchCsrf: string | null = 'unset'

    server.use(
      http.get('https://kroker.test/api/v1/me', ({ request }) => {
        seenGetCsrf = request.headers.get('x-csrf-token')
        return HttpResponse.json({
          principal: { id: 'usr_1', kind: 'person', display_name: 'Ada' },
          projects: [],
          preferences: { theme: 'dark', pinned_threads: [] },
        })
      }),
      http.patch('https://kroker.test/api/v1/me/preferences', ({ request }) => {
        seenPatchCsrf = request.headers.get('x-csrf-token')
        return HttpResponse.json({ theme: 'light', pinned_threads: [] })
      }),
    )

    const { controlPlane } = createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
      getCsrfToken: () => 'csrf-secret-token',
    })

    await controlPlane.GET('/me')
    expect(seenGetCsrf).toBeNull()

    const { response } = await controlPlane.PATCH('/me/preferences', {
      params: { header: { 'If-Match': '"etag-1"' } },
      body: { theme: 'light' },
    })
    expect(response.status).toBe(200)
    expect(seenPatchCsrf).toBe('csrf-secret-token')
  })

  it('attaches Bearer gateway token to data-plane requests when set', async () => {
    let seenAuth: string | null = null

    server.use(
      http.get('https://kroker.test/data/v1/board/projects', ({ request }) => {
        seenAuth = request.headers.get('authorization')
        return HttpResponse.json({ items: [] })
      }),
    )

    setGatewayToken('gw-jwt-123')
    expect(getGatewayToken()).toBe('gw-jwt-123')

    const { dataPlane } = createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
    })

    const { response } = await dataPlane.GET('/board/projects')
    expect(response.status).toBe(200)
    expect(seenAuth).toBe('Bearer gw-jwt-123')
  })

  it('forwards x-kroker-example header to select MSW error examples', async () => {
    const { controlPlane } = createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
      exampleHeader: () => '401',
    })

    const { error, response } = await controlPlane.GET('/me')
    expect(response.status).toBe(401)
    expect(error?.code).toBe('unauthenticated')
  })

  it('parses cookies safely', () => {
    expect(readCookie('kroker_csrf', 'other=1; kroker_csrf=abc%2B123; z=2')).toBe('abc+123')
    expect(readCookie('missing', 'other=1')).toBeNull()
    expect(readCookie('kroker_csrf', '')).toBeNull()
  })
})
