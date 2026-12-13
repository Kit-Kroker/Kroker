import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { createKrokerClients } from '../api/clients'
import { useMswServer } from '../api/msw.node'
import { useShellStore } from './shell.store'

const server = useMswServer()
const liveFetch: typeof fetch = (i, init) => globalThis.fetch(i, init)

describe('useShellStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('loads counters, live agents online, and scoped chat threads', async () => {
    server.use(
      http.get('https://kroker.test/api/v1/agent-connections', () =>
        HttpResponse.json({
          items: [
            {
              id: 'ses_1',
              avatar: 'CC',
              client: 'claude_code',
              internal: false,
              on_behalf_of: 'usr_1',
              project: { id: 'prj_billing_01', name: 'Billing' },
              created_at: '2026-12-07T09:00:00Z',
              role: 'builder',
              model_family: 'claude',
              family_verified: false,
              tools: ['board.read'],
              state: 'live',
            },
            {
              id: 'ses_2',
              avatar: 'CX',
              client: 'codex_cli',
              internal: false,
              on_behalf_of: 'usr_2',
              project: { id: 'prj_search_01', name: 'Search' },
              created_at: '2026-12-07T09:00:00Z',
              role: 'reviewer',
              model_family: 'gpt',
              family_verified: false,
              tools: ['board.read'],
              state: 'live',
            },
          ],
          page: { next_cursor: null },
        }),
      ),
    )

    const { controlPlane } = createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
    })
    const shell = useShellStore()

    await shell.refresh(['prj_billing_01', 'prj_search_01'], null, controlPlane)
    expect(shell.inboxForMeCount).toBe(2)
    expect(shell.workInFlightCount).toBe(9)
    expect(shell.agentsOnlineCount).toBe(2)
    expect(shell.threads.length).toBeGreaterThanOrEqual(1)

    await shell.refresh(['prj_billing_01', 'prj_search_01'], 'prj_billing_01', controlPlane)
    expect(shell.agentsOnlineCount).toBe(1)
  })

  it('ignores hints outside the active selected project', async () => {
    const { controlPlane } = createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
    })
    const getSpy = vi.spyOn(controlPlane, 'GET')
    const shell = useShellStore()

    const ignored = await shell.handleHint(
      { type: 'run.started', sequence: 1, project_id: 'prj_search_01', run_id: 'run-9' },
      ['prj_billing_01', 'prj_search_01'],
      'prj_billing_01',
      controlPlane,
    )
    expect(ignored).toBe(false)
    expect(getSpy).not.toHaveBeenCalled()

    const applied = await shell.handleHint(
      { type: 'run.started', sequence: 2, project_id: 'prj_billing_01', run_id: 'run-10' },
      ['prj_billing_01', 'prj_search_01'],
      'prj_billing_01',
      controlPlane,
    )
    expect(applied).toBe(true)
    expect(getSpy).toHaveBeenCalled()
  })
})
