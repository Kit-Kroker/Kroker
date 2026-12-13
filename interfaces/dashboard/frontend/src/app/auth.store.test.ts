import { beforeEach, describe, expect, it } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { createKrokerClients, getGatewayToken, setGatewayToken } from '../api/clients'
import { useMswServer } from '../api/msw.node'
import { useAuthStore } from './auth.store'

const server = useMswServer()
const liveFetch: typeof fetch = (i, init) => globalThis.fetch(i, init)

describe('useAuthStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    setGatewayToken(null)
  })

  it('loads /me, projects, and preferences on 200', async () => {
    const { controlPlane } = createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
    })
    const auth = useAuthStore()
    await auth.loadMe(controlPlane)

    expect(auth.status).toBe('authenticated')
    expect(auth.isAuthenticated).toBe(true)
    expect(auth.canJudge).toBe(true)
    expect(auth.principal?.display_name).toBe('Ann Martin')
    expect(auth.projects).toHaveLength(2)
    expect(auth.preferences?.theme).toBe('dark')
  })

  it('transitions to unauthenticated on 401 without leaking project data', async () => {
    const { controlPlane } = createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
      exampleHeader: () => '401',
    })
    const auth = useAuthStore()
    await auth.loadMe(controlPlane)

    expect(auth.status).toBe('unauthenticated')
    expect(auth.isAuthenticated).toBe(false)
    expect(auth.projects).toEqual([])
  })

  it('enforces project membership when switching projects', async () => {
    const { controlPlane } = createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
    })
    const auth = useAuthStore()
    await auth.loadMe(controlPlane)

    auth.selectProject('prj_billing_01')
    expect(auth.selectedProjectId).toBe('prj_billing_01')

    auth.selectProject('prj_not_a_member')
    expect(auth.selectedProjectId).toBe('prj_billing_01')

    auth.selectProject(null)
    expect(auth.selectedProjectId).toBeNull()
  })

  it('applies optimistic preference update and rolls back on 412 error', async () => {
    const { controlPlane } = createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
    })
    const auth = useAuthStore()
    await auth.loadMe(controlPlane)
    expect(auth.preferences?.theme).toBe('dark')

    const ok = await auth.updatePreferences({ theme: 'light' }, controlPlane)
    expect(ok).toBe(true)
    expect(auth.preferences?.theme).toBe('light')

    server.use(
      http.patch('https://kroker.test/api/v1/me/preferences', () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Stale', status: 412, code: 'stale_if_match' },
          { status: 412 },
        ),
      ),
    )

    const failed = await auth.updatePreferences({ theme: 'dark' }, controlPlane)
    expect(failed).toBe(false)
    expect(auth.preferences?.theme).toBe('light')
  })

  it('mints gateway token and clears auth + gateway token on logout', async () => {
    const { controlPlane } = createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
    })
    const auth = useAuthStore()
    await auth.loadMe(controlPlane)

    const token = await auth.mintGatewayToken(controlPlane)
    expect(token).toBeTruthy()
    expect(getGatewayToken()).toBe(token)

    await auth.logout(controlPlane)
    expect(auth.status).toBe('unauthenticated')
    expect(auth.me).toBeNull()
    expect(getGatewayToken()).toBeNull()
  })

  it('sets canJudge false for agent_session principals (rule 15)', async () => {
    server.use(
      http.get('https://kroker.test/api/v1/me', () =>
        HttpResponse.json({
          principal: {
            id: 'ses_bld_1',
            kind: 'agent_session',
            display_name: 'builder-1',
            agent_session: {
              role: 'builder',
              on_behalf_of: { type: 'project', id: 'prj_billing_01' },
            },
          },
          projects: [
            {
              project: { id: 'prj_billing_01', name: 'Billing' },
              description: 'Billing',
              role: 'developer',
            },
          ],
          preferences: { theme: 'dark', pinned_threads: [] },
        }),
      ),
    )
    const { controlPlane } = createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
    })
    const auth = useAuthStore()
    await auth.loadMe(controlPlane)

    expect(auth.isAgentPrincipal).toBe(true)
    expect(auth.canJudge).toBe(false)
    expect(auth.canStartWork).toBe(false)
  })
})
