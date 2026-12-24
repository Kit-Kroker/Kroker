import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { components } from '../../api/generated/control-plane/schema'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import P7InboxView from './P7InboxView.vue'

type Decision = components['schemas']['Decision']
type Proposal = components['schemas']['Proposal']

const server = useMswServer()

const ANN = { id: 'usr_ann_01', kind: 'person' as const, display_name: 'Ann Martin' }
const DANA = { id: 'usr_dana_01', kind: 'person' as const, display_name: 'Dana Reed' }

function makeDecision(overrides: Partial<Decision> = {}): Decision {
  return {
    id: 'dec_01',
    version: 1,
    kind: 'gate.plan',
    label: 'Review',
    run_id: 'run_01',
    project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
    work_item: 'WI-10',
    routed_role: 'tech_lead',
    waiting_on: [{ id: 'usr_tess', kind: 'person', display_name: 'Tess' }],
    title: 'Approve billing retry plan',
    lead: 'Plan is ready for tech lead review.',
    facts: [{ zone: 'system', text: '3 tasks planned' }],
    answers: [
      { id: 'approve', label: 'Approve', requires_text: false },
      { id: 'revise', label: 'Revise with guidance', requires_text: true },
    ],
    chat: 'cht_01',
    also_sent_to: [],
    technical: {
      type: 'decision.opened',
      run: 'run_01',
      node: 'plan',
      schema: 'EventHint',
      raw: {},
      policy_text: 'Tech lead decides gate.plan',
    },
    state: 'open',
    opened_at: '2026-12-13T10:00:00Z',
    no_answer_deadline: null,
    answered: null,
    ...overrides,
  }
}

function makeProposal(overrides: Partial<Proposal> = {}): Proposal {
  return {
    id: 'prp_01',
    project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
    definition_change: 'chg_01',
    now: 'Planner skips dependency check.',
    proposed: 'Add dependency check before task split.',
    why: 'Reduces rework on multi-file tasks.',
    state: 'not_measured',
    verdict: null,
    metrics: [],
    measurement_run_id: null,
    applied_version: null,
    dismissed_by: null,
    ...overrides,
  }
}

function mountInbox(principalKind: 'person' | 'agent_session' = 'person') {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal: {
      id: principalKind === 'person' ? 'usr_tess' : 'agt_01',
      kind: principalKind,
      display_name: principalKind === 'person' ? 'Tess' : 'Agent',
    },
    projects: [
      {
        project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
        description: 'Billing service',
        role: 'tech_lead',
      },
    ],
    preferences: { theme: 'dark', pinned_threads: [] },
  }

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/inbox', component: P7InboxView },
      { path: '/chat/:id', component: { template: '<div />' } },
    ],
  })

  return mount(P7InboxView, {
    global: { plugins: [pinia, router] },
  })
}

describe('P7InboxView', () => {
  it('loads For me decisions, switches tabs, and answers with won/late/409 handling', async () => {
    const tabsSeen = new Set<string>()
    server.use(
      http.get('*/api/v1/decisions', ({ request }) => {
        const tab = new URL(request.url).searchParams.get('tab')
        if (tab) tabsSeen.add(tab)
        const shown = tab
        return HttpResponse.json({
          items: [
            makeDecision({
              id: shown === 'my_projects' ? 'dec_02' : 'dec_01',
              title: shown === 'my_projects' ? 'Project decision' : 'Approve billing retry plan',
            }),
          ],
          next_cursor: null,
        })
      }),
      http.get('*/api/v1/proposals', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.post('*/api/v1/decisions/dec_01/answer', () =>
        HttpResponse.json({
          result: 'late',
          winner: {
            principal: { id: 'usr_pat', kind: 'person', display_name: 'Pat' },
            channel: 'console',
            outcome: 'approve',
            text: null,
            decided_at: '2026-12-13T10:01:00Z',
          },
        }),
      ),
      http.post('*/api/v1/decisions/dec_02/answer', () =>
        HttpResponse.json(
          {
            type: 'about:blank',
            title: 'Conflict',
            status: 409,
            code: 'decision_stale',
            detail: 'Decision already closed.',
          },
          { status: 409 },
        ),
      ),
    )

    const wrapper = mountInbox('person')
    await flushPromises()

    expect(tabsSeen.has('for_me'), 'the first load reads for_me').toBe(true)
    expect(wrapper.get('[data-testid="decision-title"]').text()).toBe('Approve billing retry plan')

    await wrapper.get('[data-testid="decision-answer-approve"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="decision-late-notice"]').text()).toContain(
      'Already decided by Pat · approve',
    )

    await wrapper.get('[data-testid="segment-my_projects"]').trigger('click')
    await flushPromises()
    expect(tabsSeen.has('my_projects'), 'the switch reads my_projects').toBe(true)
    expect(wrapper.get('[data-testid="decision-title"]').text()).toBe('Project decision')

    await wrapper.get('[data-testid="decision-answer-approve"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="decision-error-banner"]').text()).toContain(
      'Decision already closed.',
    )

    // the second switch back to For me
    await wrapper.get('[data-testid="segment-for_me"]').trigger('click')
    await flushPromises()
    expect(tabsSeen.has('for_me'), 'the second switch reads for_me').toBe(true)
  })

  it('renders proposals and enforces Measure before Apply', async () => {
    server.use(
      http.get('*/api/v1/decisions', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.get('*/api/v1/proposals', () =>
        HttpResponse.json({
          items: [
            makeProposal({ id: 'prp_01', state: 'not_measured' }),
            makeProposal({
              id: 'prp_02',
              state: 'measured',
              verdict: 'helped',
              metrics: [{ metric: 'pass_rate', before: 0.72, after: 0.89 }],
            }),
          ],
          next_cursor: null,
        }),
      ),
      http.post('*/api/v1/proposals/prp_01/measure', () =>
        HttpResponse.json(makeProposal({ id: 'prp_01', state: 'measuring' })),
      ),
      http.post('*/api/v1/proposals/prp_02/apply', () =>
        HttpResponse.json(
          makeProposal({ id: 'prp_02', state: 'applied', applied_version: 'ver_02' }),
        ),
      ),
    )

    const wrapper = mountInbox('person')
    await flushPromises()

    // T1603: Now reads by its card-field row (the first of Now/Proposed/Why)
    const fields = wrapper.findAll('[data-testid="card-field"]')
    expect(fields[0].text()).toContain('Now')
    expect(fields[0].text()).toContain('Planner skips dependency check.')
    // FR-DEC-043: Apply is never offered for a proposal that is not measured
    expect(wrapper.find('[data-testid="proposal-apply-btn"]').exists()).toBe(false)
    await wrapper.get('[data-testid="proposal-measure-btn"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="inbox-proposal-row-prp_01"]').text()).toContain('Measuring…')

    await wrapper.get('[data-testid="inbox-proposal-row-prp_02"]').trigger('click')
    await flushPromises()
    // the measured metrics read by their card-field rows
    const metricRows = wrapper
      .findAll('[data-testid="card-field"]')
      .filter((f) => f.text().includes('measured · pass_rate'))
    expect(metricRows).toHaveLength(1)
    expect(metricRows[0].text()).toContain('0.72')
    expect(metricRows[0].text()).toContain('0.89')
    await wrapper.get('[data-testid="proposal-apply-btn"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="inbox-proposal-row-prp_02"]').text()).toContain(
      'Applied · ver_02',
    )
  })

  // T1601 RED: the rebuilt list pane (v14 §3; P:2022-2052; FR-DEC-002,
  // FR-DEC-030, FR-DEC-031, FR-DEC-040).
  describe('the inbox list pane', () => {
    const NOW = Date.parse('2026-01-15T12:00:00Z')
    const ago = (seconds: number) => new Date(NOW - seconds * 1000).toISOString()

    function decisionsFor(tab: string | null): Decision[] {
      if (tab === 'my_projects') {
        return [
          makeDecision({
            id: 'dec_mp_waited',
            work_item: null,
            waiting_on: [ANN, DANA],
            opened_at: ago(3600),
          }),
          makeDecision({
            id: 'dec_mp_nobody',
            work_item: 'WI-77',
            waiting_on: [],
            routed_role: 'tech_lead',
            opened_at: ago(90),
          }),
        ]
      }
      return [
        makeDecision({ id: 'dec_fm_1', opened_at: ago(95) }),
        makeDecision({
          id: 'dec_fm_2',
          work_item: null,
          opened_at: ago(59),
          label: 'Question',
          title: 'Which currency do credit notes use?',
        }),
      ]
    }

    function seedLists(): { forMe: number; myProjects: number } {
      const seen = { forMe: 0, myProjects: 0 }
      server.use(
        http.get('*/api/v1/decisions', ({ request }) => {
          const tab = new URL(request.url).searchParams.get('tab') ?? 'for_me'
          if (tab === 'my_projects') seen.myProjects += 1
          else seen.forMe += 1
          return HttpResponse.json({
            items: decisionsFor(tab),
            next_cursor: null,
          })
        }),
      )
      return seen
    }

    it('loads both lists on every load and the tabs show their counts', async () => {
      const seen = seedLists()
      const w = mountInbox('person')
      // seed AFTER mountInbox: the fresh pinia must hold the shell count
      useShellStore().inboxForMeCount = 3
      await flushPromises()

      // both lists were requested, not just the active tab's
      expect(seen.forMe).toBeGreaterThan(0)
      expect(seen.myProjects).toBeGreaterThan(0)

      const forMe = w.get('[data-testid="segment-for_me"]')
      expect(forMe.text()).toContain('For me')
      // the For me count is the shell store's inboxForMeCount
      expect(forMe.get('.count').text()).toBe('3')
      const myProjects = w.get('[data-testid="segment-my_projects"]')
      expect(myProjects.text()).toContain('My projects')
      // the My projects count is the number of rows that list loaded
      expect(myProjects.get('.count').text()).toBe('2')
      w.unmount()
    })

    it('a row shows the kind pill, a non-empty age, the title and the where line', async () => {
      seedLists()
      const w = mountInbox('person')
      await flushPromises()

      const row = w.get('[data-testid="inbox-decision-row-dec_fm_1"]')
      expect(row.get('[data-testid="inbox-row-kind"]').text()).toBe('Review')
      const age = row.get('[data-testid="inbox-row-age"]').text()
      expect(age).toMatch(/^(now|\d+[mhd])$/)
      expect(age.length).toBeGreaterThan(0)
      expect(row.get('[data-testid="inbox-row-title"]').text()).toBe('Approve billing retry plan')
      // work_item present: the where line names the work item
      expect(row.get('[data-testid="inbox-row-where"]').text()).toBe('Billing · WI-10')
      w.unmount()

      // work_item null: the where line falls back to the run id
      const runRow = w.get('[data-testid="inbox-decision-row-dec_fm_2"]')
      expect(runRow.get('[data-testid="inbox-row-where"]').text()).toBe('Billing · run_01')
      w.unmount()
    })

    it('only My projects rows carry the waiting part', async () => {
      seedLists()
      const w = mountInbox('person')
      await flushPromises()

      // switch to My projects: rows end with the waiting part
      await w.get('[data-testid="segment-my_projects"]').trigger('click')
      await flushPromises()
      const waited = w.get('[data-testid="inbox-decision-row-dec_mp_waited"]')
      expect(waited.get('[data-testid="inbox-row-where"]').text()).toBe(
        'Billing · run_01 · waiting on Ann Martin, Dana Reed',
      )
      const nobody = w.get('[data-testid="inbox-decision-row-dec_mp_nobody"]')
      expect(nobody.get('[data-testid="inbox-row-where"]').text()).toBe(
        'Billing · WI-77 · no one holds tech_lead',
      )

      // back to For me: no row carries the waiting part
      await w.get('[data-testid="segment-for_me"]').trigger('click')
      await flushPromises()
      const fm = w.get('[data-testid="inbox-decision-row-dec_fm_1"]')
      expect(fm.get('[data-testid="inbox-row-where"]').text()).not.toContain('waiting on')
      expect(fm.find('[data-testid="inbox-row-waiting"]').exists()).toBe(false)
      w.unmount()
    })

    it('the empty box reads the same sentence on both tabs', async () => {
      server.use(
        http.get('*/api/v1/decisions', () => HttpResponse.json({ items: [], next_cursor: null })),
      )
      const w = mountInbox('person')
      await flushPromises()
      expect(w.get('[data-testid="inbox-decisions-empty"]').text()).toBe('Nothing waiting on you.')

      await w.get('[data-testid="segment-my_projects"]').trigger('click')
      await flushPromises()
      expect(w.get('[data-testid="inbox-decisions-empty"]').text()).toBe('Nothing waiting on you.')
      expect(w.get('[data-testid="inbox-decisions-empty"]').text()).not.toContain(
        'No open decisions',
      )
      w.unmount()
    })

    it('the selected row carries is-selected', async () => {
      seedLists()
      const w = mountInbox('person')
      await flushPromises()
      const rows = w.findAll('[data-testid^="inbox-decision-row-"]')
      expect(rows[0].classes()).toContain('is-selected')
      expect(rows[1].classes()).not.toContain('is-selected')

      await rows[1].trigger('click')
      await flushPromises()
      expect(rows[1].classes()).toContain('is-selected')
      expect(rows[0].classes()).not.toContain('is-selected')
      w.unmount()
    })
  })

  it('the proposals section renders only when there are proposals, with note, title and state', async () => {
    server.use(
      http.get('*/api/v1/decisions', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.get('*/api/v1/proposals', () => HttpResponse.json({ items: [], next_cursor: null })),
    )
    const w = mountInbox('person')
    await flushPromises()
    expect(w.find('[data-testid="inbox-proposals-section"]').exists()).toBe(false)
    w.unmount()

    const withProposal = mountInbox('person')
    server.use(
      http.get('*/api/v1/proposals', () =>
        HttpResponse.json({ items: [makeProposal()], next_cursor: null }),
      ),
    )
    const w2 = mountInbox('person')
    await flushPromises()
    expect(w2.get('[data-testid="inbox-proposals-section"]').exists()).toBe(true)
    expect(w2.get('[data-testid="inbox-proposals-note"]').text()).toBe(
      'ideas to improve the factory · nothing changes until you apply',
    )
    expect(w2.get('[data-testid="inbox-proposal-row-prp_01"]').text()).toContain(
      'Add dependency check before task split.',
    )
    expect(w2.get('[data-testid="inbox-row-state"]').text()).toContain('Not measured yet')
    w2.unmount()
  })

  it('hides answer and proposal actions for agent principals (rule 15)', async () => {
    server.use(
      http.get('*/api/v1/decisions', () =>
        HttpResponse.json({ items: [makeDecision()], next_cursor: null }),
      ),
      http.get('*/api/v1/proposals', () =>
        HttpResponse.json({ items: [makeProposal()], next_cursor: null }),
      ),
    )

    const wrapper = mountInbox('agent_session')
    await flushPromises()

    expect(wrapper.find('[data-testid="decision-controls"]').exists()).toBe(false)
    await wrapper.get('[data-testid="inbox-proposal-row-prp_01"]').trigger('click')
    await flushPromises()
    // T1603: none of the three proposal action hooks render for an agent
    expect(wrapper.find('[data-testid="proposal-measure-btn"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="proposal-apply-btn"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="proposal-dismiss-btn"]').exists()).toBe(false)
  })
})

// T2201 R2: the decision detail names the mode of its run when the shell
// knows it, and nothing when it does not.
describe('P7InboxView mode chips (T2201)', () => {
  it('a decision whose run the shell knows shows the mode chip', async () => {
    const w = mountInbox('person')
    const shell = useShellStore()
    shell.runs = {
      run_01j8k2m3n4: {
        id: 'run_01j8k2m3n4',
        project: { id: 'prj_billing_01', name: 'Billing' },
        mode: 'swarm',
        source: 'console',
        outcome: 'running',
        external_reference: null,
        title: 'Chip run',
        where: [],
        graph_sha: null,
        graph_name: null,
        started_by: { id: 'usr_tess', kind: 'person', display_name: 'Tess' },
        started_at: '2026-01-15T09:00:00Z',
        ended_at: null,
        elapsed_s: 60,
        cost_usd: 0.1,
        budget_usd: null,
        needs_me: false,
        waiting_on: null,
        rerun_of: null,
      },
    } as never
    await flushPromises()
    const chip = w.get('[data-testid="inbox-mode-chip"]')
    expect(chip.text()).toBe('Swarm')
    w.unmount()
  })

  it('a decision whose run the shell does not know shows no chip', async () => {
    const w = mountInbox('person')
    useShellStore().runs = {}
    await flushPromises()
    expect(w.find('[data-testid="inbox-mode-chip"]').exists()).toBe(false)
    w.unmount()
  })
})
