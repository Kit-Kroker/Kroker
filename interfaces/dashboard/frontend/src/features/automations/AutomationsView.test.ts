import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import AutomationsView from './AutomationsView.vue'

// T1904 RED: the automations screen (v14 §11; FR-AUT-004..007, AS-AUT-01..04,
// FR-X-018; P:1977-2021). Templates to start from, Yours as a table —
// switch, name with its trigger, Then, Runs as, Last run with its runs
// panel, Run now — and the three From Kroker cards. A principal who cannot
// judge reads; one who can judges.

const server = useMswServer()

const RouterLinkStub = {
  props: ['to'],
  template: '<a :data-testid="$attrs[\'data-testid\']" :href="to"><slot /></a>',
}

beforeEach(() => {
  setActivePinia(createPinia())
})

async function seed(kind: 'person' | 'agent' = 'person') {
  server.use(
    http.get('*/me', () =>
      HttpResponse.json({
        principal: {
          id: kind === 'agent' ? 'ses_agent' : 'usr_dana',
          kind: kind === 'agent' ? 'agent_session' : 'person',
          display_name: kind === 'agent' ? 'Agent' : 'Dana',
        },
        projects: [{ project: { id: 'prj_billing', name: 'Billing' }, role: 'developer' }],
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
  )
  const auth = useAuthStore()
  await auth.loadMe()
}

const rowsOf = (w: ReturnType<typeof mount>) => w.findAll('[data-testid^="automation-row-"]')

describe('AutomationsView', () => {
  it('the head names the screen, the lede, and keeps the builder button off without a builder', async () => {
    await seed()
    const w = mount(AutomationsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()

    expect(w.get('[data-testid="automations-view"]').exists()).toBe(true)
    expect(w.get('h1').text()).toBe('Automations')
    expect(w.get('[data-testid="automations-lede"]').text()).toBe(
      'Agents that start on their own: on an event or a schedule. Each one runs as someone and on someone’s budget.',
    )
    const fresh = w.get('[data-testid="new-automation"]')
    expect((fresh.element as HTMLButtonElement).disabled).toBe(true)
  })

  it('the templates read name and trigger, and a judge can start from one', async () => {
    await seed()
    const posts: Array<{ key: string | null; body: unknown }> = []
    server.use(
      http.post('*/api/v1/automations', async ({ request }) => {
        posts.push({
          key: request.headers.get('Idempotency-Key'),
          body: await request.json(),
        })
        return HttpResponse.json(
          {
            id: 'aut_new',
            name: 'Triage new Sentry issues',
            trigger: { kind: 'tracker', tracker: 'sentry' },
            action: { kind: 'pipeline', pipeline: 'def_issue_triage' },
            run_as: 'kroker',
            budget_owner: 'usr_dana',
            mode: 'shadow',
            enabled: true,
            etag: '"new-1"',
          },
          { status: 201 },
        )
      }),
    )
    const w = mount(AutomationsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()

    expect(w.get('[data-testid="automation-templates"]').text()).toContain('Start from a template')
    const cards = w.findAll('[data-testid^="tpl-"]')
    expect(cards).toHaveLength(4)
    expect(cards[0].attributes('data-testid')).toBe('tpl-Triage new Sentry issues')
    expect(cards[0].text()).toContain('Triage new Sentry issues')
    expect(cards[0].text()).toContain('Sentry issue')
    expect(cards[1].text()).toContain('Every night')
    expect(cards[0].attributes('title')).toContain('Files each new Sentry issue')

    await cards[0].trigger('click')
    await flushPromises()
    expect(posts).toHaveLength(1)
    expect(posts[0].key).toBeTruthy()
    expect(posts[0].body).toMatchObject({ name: 'Triage new Sentry issues' })
  })

  it('Yours is a table: the head line and one row per automation', async () => {
    await seed()
    const w = mount(AutomationsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()

    const yours = w.get('[data-testid="automations-yours"]')
    const head = yours.get('[data-testid="automations-yours-head"]')
    expect(head.text()).toContain('Automation')
    expect(head.text()).toContain('Then')
    expect(head.text()).toContain('Runs as')
    expect(head.text()).toContain('Last run')

    const rows = rowsOf(w)
    expect(rows.map((r) => r.attributes('data-testid'))).toEqual([
      'automation-row-aut_issue_triage',
      'automation-row-aut_retro_digest',
    ])

    const triage = rows[0]
    const toggle = triage.get('[data-testid="toggle-aut_issue_triage"]')
    expect(toggle.attributes('role')).toBe('switch')
    expect(toggle.attributes('aria-checked')).toBe('true')
    expect(toggle.attributes('aria-label')).toBe('issues labelled kroker → triage picks the graph')
    expect(triage.text()).toContain('issues labelled kroker → triage picks the graph')
    expect(triage.get('[data-testid="mode-aut_issue_triage"]').text()).toBe('shadow')
    expect(triage.get('[data-testid="trigger-aut_issue_triage"]').text()).toBe(
      '⏵ GitHub label · mention',
    )
    expect(triage.find('[data-testid="golive-aut_issue_triage"]').exists()).toBe(true)
    expect(triage.get('[data-testid="then-aut_issue_triage"]').text()).toBe(
      'pipeline def_issue_triage',
    )
    expect(triage.get('[data-testid="runas-aut_issue_triage"]').text()).toContain('Kroker service')
    expect(triage.get('[data-testid="runas-aut_issue_triage"]').text()).toContain('budget usr_olga')
    const lastrun = triage.get('[data-testid="lastrun-aut_issue_triage"]')
    expect(lastrun.text()).toBe('completed · $0.42')
    expect(lastrun.attributes('aria-expanded')).toBe('false')
    expect(triage.get('[data-testid="runnow-aut_issue_triage"]').text()).toBe('Run now')
    expect(triage.classes()).not.toContain('is-off')

    const retro = rows[1]
    expect(retro.get('[data-testid="trigger-aut_retro_digest"]').text()).toBe('⏵ Every night')
    expect(retro.find('[data-testid="mode-aut_retro_digest"]').exists()).toBe(false) // live
    expect(retro.find('[data-testid="golive-aut_retro_digest"]').exists()).toBe(false) // not shadow
    expect(retro.get('[data-testid="runas-aut_retro_digest"]').text()).toContain('budget usr_tess')
    expect(retro.classes()).toContain('is-off') // the switch is off
  })

  it('the last run opens the runs panel; a failed read leaves not recorded on that row only', async () => {
    await seed()
    server.use(
      http.get('*/api/v1/automations/aut_retro_digest/runs', () =>
        HttpResponse.json({ detail: 'down' }, { status: 500 }),
      ),
    )
    const w = mount(AutomationsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()

    const rows = rowsOf(w)
    expect(rows[0].get('[data-testid="lastrun-aut_issue_triage"]').text()).toBe('completed · $0.42')
    // the failed read leaves its own row untouched
    expect(rows[1].get('[data-testid="lastrun-aut_retro_digest"]').text()).toBe('not recorded')

    await rows[0].get('[data-testid="lastrun-aut_issue_triage"]').trigger('click')
    await flushPromises()
    const panel = rows[0].get('[data-testid="runs-aut_issue_triage"]')
    expect(panel.text()).toContain('run_01j9v7k2m3n4')
    expect(panel.text()).toContain('issues labelled kroker → triage picks the graph')
    expect(panel.text()).toContain('completed')
    expect(
      rows[0].get('[data-testid="lastrun-aut_issue_triage"]').attributes('aria-expanded'),
    ).toBe('true')

    server.use(
      http.get('*/api/v1/automations/aut_issue_triage/runs', () =>
        HttpResponse.json({ items: [], page: { next_cursor: null } }),
      ),
    )
    const empty = mount(AutomationsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()
    await empty.get('[data-testid="lastrun-aut_issue_triage"]').trigger('click')
    await flushPromises()
    expect(empty.get('[data-testid="runs-aut_issue_triage"]').text()).toContain(
      'No runs recorded yet.',
    )
    empty.unmount()
  })

  it('the switch flips the enabled patch; refusals toast, 412 re-reads', async () => {
    await seed()
    let ifMatch: string | null = null
    let body: unknown = null
    let listReads = 0
    server.use(
      http.get('*/api/v1/automations', () => {
        listReads += 1
        return HttpResponse.json({
          items: [
            {
              id: 'aut_issue_triage',
              name: 'issues labelled kroker → triage picks the graph',
              trigger: { kind: 'tracker', tracker: 'github' },
              action: { kind: 'pipeline', pipeline: 'def_issue_triage' },
              run_as: 'kroker',
              budget_owner: 'usr_olga',
              mode: 'shadow',
              enabled: true,
              etag: '"issue-triage-1"',
            },
          ],
          page: { next_cursor: null },
        })
      }),
      http.put('*/api/v1/automations/aut_issue_triage/enabled', async ({ request }) => {
        ifMatch = request.headers.get('If-Match')
        body = await request.json()
        return HttpResponse.json({
          id: 'aut_issue_triage',
          name: 'issues labelled kroker → triage picks the graph',
          trigger: { kind: 'tracker', tracker: 'github' },
          action: { kind: 'pipeline', pipeline: 'def_issue_triage' },
          run_as: 'kroker',
          budget_owner: 'usr_olga',
          mode: 'shadow',
          enabled: false,
          etag: '"issue-triage-2"',
        })
      }),
    )
    const w = mount(AutomationsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()
    const readsAfterLoad = listReads

    await w.get('[data-testid="toggle-aut_issue_triage"]').trigger('click')
    await flushPromises()
    expect(ifMatch).toBe('"issue-triage-1"')
    expect(body).toEqual({ enabled: false })

    server.use(
      http.put('*/api/v1/automations/aut_issue_triage/enabled', () =>
        HttpResponse.json({ detail: 'no' }, { status: 500 }),
      ),
    )
    const ui = useUiStore()
    await w.get('[data-testid="toggle-aut_issue_triage"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Could not switch the automation')

    server.use(
      http.put('*/api/v1/automations/aut_issue_triage/enabled', () =>
        HttpResponse.json({ detail: 'stale' }, { status: 412 }),
      ),
    )
    await w.get('[data-testid="toggle-aut_issue_triage"]').trigger('click')
    await flushPromises()
    expect(listReads).toBeGreaterThan(readsAfterLoad) // the list re-read
  })

  it('Run now queues a run and the row reads it; a refusal toasts', async () => {
    await seed()
    const ui = useUiStore()
    const w = mount(AutomationsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()

    await w.get('[data-testid="runnow-aut_issue_triage"]').trigger('click')
    await flushPromises()
    // the returned card is newer than the listed run: the label follows it
    expect(w.get('[data-testid="lastrun-aut_issue_triage"]').text()).toBe('queued')

    server.use(
      http.post('*/api/v1/automations/aut_issue_triage/runs', () =>
        HttpResponse.json({ detail: 'quota wait' }, { status: 429 }),
      ),
    )
    await w.get('[data-testid="runnow-aut_issue_triage"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Could not start the run')
  })

  it('a write that never reaches the server still says it failed', async () => {
    await seed()
    server.use(
      http.post('*/api/v1/automations/aut_issue_triage/runs', () => HttpResponse.error()),
      http.put('*/api/v1/automations/aut_issue_triage/enabled', () => HttpResponse.error()),
      http.post('*/api/v1/automations/aut_issue_triage/go-live', () => HttpResponse.error()),
      http.post('*/api/v1/automations', () => HttpResponse.error()),
    )
    const ui = useUiStore()
    const w = mount(AutomationsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()

    for (const [testid, message] of [
      ['runnow-aut_issue_triage', 'Could not start the run'],
      ['toggle-aut_issue_triage', 'Could not switch the automation'],
      ['golive-aut_issue_triage', 'Could not make the automation live'],
      ['tpl-Triage new Sentry issues', 'Could not create automation'],
    ]) {
      await w.get(`[data-testid="${testid}"]`).trigger('click')
      await flushPromises()
      expect(ui.toasts.at(-1)?.msg).toBe(message)
    }
  })

  it('a refused go-live shows its error on the row', async () => {
    await seed()
    server.use(
      http.post('*/api/v1/automations/aut_issue_triage/go-live', () =>
        HttpResponse.json(
          { detail: 'No bound connection for github on this project.' },
          { status: 422 },
        ),
      ),
    )
    const w = mount(AutomationsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()
    await w.get('[data-testid="golive-aut_issue_triage"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="golive-err-aut_issue_triage"]').text()).toContain(
      'No bound connection for github',
    )
  })

  it('run-as reads Me for the caller and the id for anyone else', async () => {
    await seed()
    server.use(
      http.get('*/api/v1/automations', () =>
        HttpResponse.json({
          items: [
            {
              id: 'aut_mine',
              name: 'mine',
              trigger: { kind: 'schedule', schedule: 'Every Monday' },
              action: { kind: 'pipeline', pipeline: 'def_x' },
              run_as: 'usr_dana',
              budget_owner: 'usr_dana',
              mode: 'live',
              enabled: true,
              etag: '"m1"',
            },
            {
              id: 'aut_olga',
              name: 'olga’s',
              trigger: { kind: 'schedule', schedule: 'Every Monday' },
              action: { kind: 'agent', agent: 'agt_1' },
              run_as: 'usr_olga',
              budget_owner: 'usr_olga',
              mode: 'live',
              enabled: true,
              etag: '"m2"',
            },
          ],
          page: { next_cursor: null },
        }),
      ),
    )
    const w = mount(AutomationsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()
    expect(w.get('[data-testid="runas-aut_mine"]').text()).toContain('Me')
    expect(w.get('[data-testid="then-aut_olga"]').text()).toBe('agent agt_1 · live')
    expect(w.get('[data-testid="runas-aut_olga"]').text()).toContain('usr_olga')
  })

  it('From Kroker links the three managed automations', async () => {
    await seed()
    const w = mount(AutomationsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()

    const section = w.get('[data-testid="automations-from-kroker"]')
    expect(section.text()).toContain('From Kroker')
    const triage = section.get('[data-testid="kroker-card-kroker_triage"]')
    expect(triage.attributes('href')).toBe('/factory')
    expect(triage.text()).toContain('Triage')
    expect(triage.text()).toContain('Reads every new item and picks a route before intake.')
    const retro = section.get('[data-testid="kroker-card-kroker_retro"]')
    expect(retro.attributes('href')).toBe('/inbox')
    expect(retro.text()).toContain(
      'Scores each closed run and feeds improvement proposals into Inbox.',
    )
    const reflect = section.get('[data-testid="kroker-card-kroker_reflect"]')
    expect(reflect.attributes('href')).toBe('/brain')
    expect(reflect.text()).toContain('03:00 UTC: consolidates project memory')
    for (const card of [triage, retro, reflect]) {
      expect(card.text()).toContain('activity not measured')
    }
  })

  it('the reads fail separately: list, templates', async () => {
    await seed()
    server.use(
      http.get('*/api/v1/automations', () =>
        HttpResponse.json({ detail: 'down' }, { status: 500 }),
      ),
    )
    const w = mount(AutomationsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()
    expect(w.get('[data-testid="automations-error"]').text()).toBe(
      'The automations could not be loaded.',
    )
    expect(w.find('[data-testid="automations-empty"]').exists()).toBe(false)
    w.unmount()

    server.use(
      http.get('*/api/v1/automations', () =>
        HttpResponse.json({ items: [], page: { next_cursor: null } }),
      ),
      http.get('*/api/v1/automation-templates', () =>
        HttpResponse.json({ detail: 'down' }, { status: 500 }),
      ),
    )
    const second = mount(AutomationsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()
    expect(second.get('[data-testid="automations-empty"]').text()).toBe(
      'No automations yet. Start from a template.',
    )
    expect(second.get('[data-testid="templates-error"]').text()).toBe(
      'The templates could not be loaded.',
    )
    second.unmount()
  })

  it('an agent principal reads: no switch, no go-live, no run now, no template buttons', async () => {
    await seed('agent')
    const w = mount(AutomationsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()

    expect(w.find('[data-testid="toggle-aut_issue_triage"]').exists()).toBe(false)
    expect(w.find('[data-testid="golive-aut_issue_triage"]').exists()).toBe(false)
    expect(w.find('[data-testid="runnow-aut_issue_triage"]').exists()).toBe(false)
    const cards = w.findAll('[data-testid^="tpl-"]')
    expect(cards).toHaveLength(4)
    for (const card of cards) {
      expect(card.element.tagName).not.toBe('BUTTON')
    }
    // the reads still render
    expect(w.get('[data-testid="lastrun-aut_issue_triage"]').text()).toBe('completed · $0.42')
  })
})

// T2201 R2: each run in an automation's history names its mode.
describe('AutomationsView mode chips (T2201)', () => {
  it('a history run shows its chip', async () => {
    await seed()
    const w = mount(AutomationsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()
    await w.get('[data-testid="lastrun-aut_issue_triage"]').trigger('click')
    await flushPromises()
    const panel = w.get('[data-testid="runs-aut_issue_triage"]')
    const chips = panel.findAll('[data-testid^="history-mode-chip-"]')
    expect(chips.length).toBeGreaterThan(0)
    expect(chips.map((c) => c.text())).toEqual(
      chips.map(() => expect.stringMatching(/Chain|Swarm/)),
    )
    w.unmount()
  })
})
