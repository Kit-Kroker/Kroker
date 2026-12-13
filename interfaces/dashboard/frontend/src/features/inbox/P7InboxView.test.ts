import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { components } from '../../api/generated/control-plane/schema'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import P7InboxView from './P7InboxView.vue'

type Decision = components['schemas']['Decision']
type Proposal = components['schemas']['Proposal']

const server = useMswServer()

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
    let tabSeen: string | null = null
    server.use(
      http.get('*/api/v1/decisions', ({ request }) => {
        tabSeen = new URL(request.url).searchParams.get('tab')
        return HttpResponse.json({
          items: [
            makeDecision({
              id: tabSeen === 'my_projects' ? 'dec_02' : 'dec_01',
              title: tabSeen === 'my_projects' ? 'Project decision' : 'Approve billing retry plan',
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

    expect(tabSeen).toBe('for_me')
    expect(wrapper.get('[data-testid="decision-title"]').text()).toBe('Approve billing retry plan')

    await wrapper.get('[data-testid="decision-answer-approve"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="decision-late-notice"]').text()).toContain(
      'Already decided by Pat · approve',
    )

    await wrapper.get('[data-testid="inbox-tab-my-projects"]').trigger('click')
    await flushPromises()
    expect(tabSeen).toBe('my_projects')
    expect(wrapper.get('[data-testid="decision-title"]').text()).toBe('Project decision')

    await wrapper.get('[data-testid="decision-answer-approve"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="decision-error-banner"]').text()).toContain(
      'Decision already closed.',
    )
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

    expect(wrapper.get('[data-testid="proposal-now"]').text()).toBe(
      'Planner skips dependency check.',
    )
    expect(wrapper.find('[data-testid="proposal-apply-btn"]').exists()).toBe(false)
    await wrapper.get('[data-testid="proposal-measure-btn"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="inbox-proposal-row-prp_01"]').text()).toContain('Measuring…')

    await wrapper.get('[data-testid="inbox-proposal-row-prp_02"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="proposal-metrics"]').text()).toContain('pass_rate')
    await wrapper.get('[data-testid="proposal-apply-btn"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="inbox-proposal-row-prp_02"]').text()).toContain(
      'Applied · ver_02',
    )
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
    expect(wrapper.find('[data-testid="proposal-actions"]').exists()).toBe(false)
  })
})
