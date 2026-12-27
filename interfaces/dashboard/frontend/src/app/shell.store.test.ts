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
    // T1401: the for-me count comes from /decisions (the generated ok case
    // holds one decision), not from counters.needs_me.
    expect(shell.inboxForMeCount).toBe(1)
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

// T1401 (FR-SH-003/004/008): the shell reads its own data — the for-me
// count from /decisions, the runs the sidebar chats reference, the live
// swarms — and protects that state against failures, resets, and races.
describe('shell data (T1401)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  const decision = (id: string) => ({ id, state: 'open' })
  const runCard = (id: string, over: Record<string, unknown> = {}) => ({
    id,
    project: { id: 'prj_p1', name: 'One' },
    mode: 'chain',
    source: 'linear',
    outcome: 'running',
    external_reference: null,
    title: `run ${id}`,
    where: [],
    graph_sha: null,
    graph_name: null,
    started_by: { id: 'usr_1', kind: 'person', display_name: 'Ann' },
    started_at: '2026-12-16T10:00:00Z',
    ended_at: null,
    elapsed_s: 0,
    cost_usd: null,
    budget_usd: null,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
    ...over,
  })
  const client = () =>
    createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
    }).controlPlane.controlPlane

  it('counts for-me decisions across cursor pages, scoped to the selection', async () => {
    const decisionsCalls: string[] = []
    server.use(
      http.get('*/api/v1/decisions', ({ request }) => {
        const url = new URL(request.url)
        decisionsCalls.push(url.search)
        if (!url.searchParams.get('cursor')) {
          return HttpResponse.json({
            items: [decision('d1'), decision('d2')],
            next_cursor: 'cursor-2',
          })
        }
        return HttpResponse.json({ items: [decision('d3')], next_cursor: null })
      }),
    )

    const shell = useShellStore()
    await shell.refresh(['prj_p1', 'prj_p2'], 'prj_p2', client())

    expect(shell.inboxForMeCount, 'two pages of for-me decisions').toBe(3)
    for (const search of decisionsCalls) {
      expect(search, 'every page asks for the for-me tab at limit 100').toContain('tab=for_me')
      expect(search, 'every page asks for limit 100').toContain('limit=100')
      expect(search, 'the selected project scopes the read').toContain('project=prj_p2')
    }
  })

  it('holds the runs the threads reference and the live swarms', async () => {
    server.use(
      http.get('*/api/v1/runs', ({ request }) => {
        const url = new URL(request.url)
        if (url.searchParams.get('mode') === 'swarm') {
          return HttpResponse.json({
            items: [
              runCard('run_swarm_1', { mode: 'swarm' }),
              runCard('run_swarm_2', { mode: 'swarm' }),
            ],
            next_cursor: null,
          })
        }
        return HttpResponse.json({
          items: [runCard('run_1'), runCard('run_2')],
          next_cursor: null,
        })
      }),
      http.get('*/api/v1/chat/threads', () =>
        HttpResponse.json({
          items: [
            {
              id: 't1',
              project_id: 'prj_p1',
              visibility: 'project',
              pinned: false,
              participants: [],
              run_id: 'run_2',
              created_at: '2026-12-16T10:00:00Z',
              last_message_at: null,
            },
            {
              id: 't2',
              project_id: 'prj_p1',
              visibility: 'project',
              pinned: false,
              participants: [],
              run_id: 'run_missing',
              created_at: '2026-12-16T10:00:00Z',
              last_message_at: null,
            },
          ],
          page_info: { next_cursor: null },
        }),
      ),
    )

    const shell = useShellStore()
    await shell.refresh(['prj_p1'], null, client())

    expect(Object.keys(shell.runs).sort()).toEqual(['run_1', 'run_2', 'run_missing'])
    expect(shell.runs.run_1.id).toBe('run_1')
    // run_2 was already on the page; run_missing came from the per-thread read
    expect(shell.liveSwarmIds).toEqual(['run_swarm_1', 'run_swarm_2'])
  })

  it('a failed read keeps the previous value of what it feeds', async () => {
    let decisionsFail = false
    server.use(
      http.get('*/api/v1/decisions', () => {
        if (decisionsFail) return HttpResponse.json({ message: 'boom' }, { status: 500 })
        return HttpResponse.json({
          items: [decision('d1')],
          next_cursor: null,
        })
      }),
    )

    const shell = useShellStore()
    await shell.refresh(['prj_p1'], null, client())
    expect(shell.inboxForMeCount).toBe(1)

    decisionsFail = true
    await shell.refresh(['prj_p1'], null, client())
    expect(shell.inboxForMeCount, 'a failed read keeps the previous count').toBe(1)
  })

  it('with no projects everything resets', async () => {
    server.use(
      http.get('*/api/v1/runs', () =>
        HttpResponse.json({
          items: [runCard('run_1'), runCard('run_swarm_1', { mode: 'swarm' })],
          next_cursor: null,
        }),
      ),
    )
    const shell = useShellStore()
    await shell.refresh(['prj_p1'], null, client())
    expect(shell.inboxForMeCount).toBeGreaterThan(0)

    await shell.refresh([], null, client())
    expect(shell.inboxForMeCount).toBe(0)
    expect(shell.workInFlightCount).toBe(0)
    expect(shell.agentsOnlineCount).toBe(0)
    expect(shell.threads).toEqual([])
    expect(shell.runs).toEqual({})
    expect(shell.liveSwarmIds).toEqual([])
  })

  it('a slower older refresh must not overwrite a newer one', async () => {
    let calls = 0
    const delays: number[] = [300, 0]
    server.use(
      http.get('*/api/v1/decisions', async ({ request }) => {
        const scope = new URL(request.url).searchParams.get('project') ?? 'all'
        const delay = delays[Math.min(calls, delays.length - 1)]
        calls += 1
        await new Promise((resolve) => setTimeout(resolve, delay))
        return HttpResponse.json({
          items:
            scope === 'all'
              ? [decision('d-all-1'), decision('d-all-2'), decision('d-all-3')]
              : [decision('d-p2')],
          next_cursor: null,
        })
      }),
    )

    const shell = useShellStore()
    const older = shell.refresh(['prj_p1', 'prj_p2'], null, client())
    const newer = shell.refresh(['prj_p1', 'prj_p2'], 'prj_p2', client())
    await Promise.all([older, newer])

    expect(shell.inboxForMeCount, 'the newer, project-scoped refresh wins').toBe(1)
  })
})

// T1402 (FR-SH-002): the tenant name the switcher shows.
describe('company (T1402)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  const client = () =>
    createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
    }).controlPlane

  it('loadCompany reads the company name', async () => {
    server.use(http.get('*/api/v1/company', () => HttpResponse.json({ id: 'cmp_1', name: 'Acme' })))
    const shell = useShellStore()
    expect(shell.companyName).toBe('')
    await shell.loadCompany(client())
    expect(shell.companyName).toBe('Acme')
  })

  it('a failed company read keeps the empty default', async () => {
    server.use(
      http.get('*/api/v1/company', () => HttpResponse.json({ message: 'boom' }, { status: 500 })),
    )
    const shell = useShellStore()
    await shell.loadCompany(client())
    expect(shell.companyName).toBe('')
  })

  it('a successful read survives a later failure', async () => {
    let fail = false
    server.use(
      http.get('*/api/v1/company', () => {
        if (fail) return HttpResponse.json({ message: 'boom' }, { status: 500 })
        return HttpResponse.json({ id: 'cmp_1', name: 'Acme' })
      }),
    )
    const shell = useShellStore()
    await shell.loadCompany(client())
    fail = true
    await shell.loadCompany(client())
    expect(shell.companyName).toBe('Acme')
  })
})
