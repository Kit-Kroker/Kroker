import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { components } from '../../api/generated/control-plane/schema'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import HomeView from './HomeView.vue'

type Decision = components['schemas']['Decision']
type RunCard = components['schemas']['RunCard']

const server = useMswServer()

function makeDecision(): Decision {
  return {
    id: 'dec_01',
    version: 1,
    kind: 'clarify',
    label: 'Question',
    run_id: 'run_01',
    project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
    work_item: null,
    routed_role: 'product_owner',
    waiting_on: [{ id: 'usr_pat', kind: 'person', display_name: 'Pat' }],
    title: 'Confirm invoice retry cadence',
    lead: 'Need backoff schedule.',
    facts: [{ zone: 'system', text: 'Default is 3 retries.' }],
    answers: [{ id: 'answer', label: 'Send answer', requires_text: true }],
    chat: 'cht_01',
    also_sent_to: [],
    technical: {
      type: 'decision.opened',
      run: 'run_01',
      node: 'clarify',
      schema: 'EventHint',
      raw: {},
      policy_text: 'PO decides clarify',
    },
    state: 'open',
    opened_at: '2026-12-13T10:00:00Z',
    no_answer_deadline: null,
    answered: null,
  }
}

function makeSwarmRun(): RunCard {
  return {
    id: 'run_swm_01',
    project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
    mode: 'swarm',
    source: 'console',
    outcome: 'running',
    external_reference: null,
    title: 'Harden webhook verification',
    where: ['build'],
    graph_sha: null,
    graph_name: null,
    started_by: { id: 'usr_pat', kind: 'person', display_name: 'Pat' },
    started_at: '2026-12-13T10:00:00Z',
    ended_at: null,
    elapsed_s: 42,
    cost_usd: 1.5,
    budget_usd: 20,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
    criteria_verified: 2,
    criteria_total: 4,
    claims_used: 3,
    claims_max: 20,
    agents_active: 2,
  }
}

function mountHome() {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal: { id: 'usr_pat', kind: 'person', display_name: 'Pat' },
    projects: [
      {
        project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
        description: 'Billing service',
        role: 'product_owner',
      },
    ],
    preferences: { theme: 'dark', pinned_threads: [] },
  }
  auth.selectedProjectId = 'prj_billing_01'

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/home', component: HomeView },
      { path: '/inbox', component: { template: '<div />' } },
      { path: '/work', component: { template: '<div />' } },
      { path: '/chat/:id?', component: { template: '<div />' } },
      { path: '/runs/:id', component: { template: '<div />' } },
    ],
  })

  const wrapper = mount(HomeView, {
    global: { plugins: [pinia, router] },
  })
  return { wrapper, router, ui: useUiStore() }
}

describe('HomeView', () => {
  it('renders Waiting on you, In progress with ModeChip & swarm summary, and promise line', async () => {
    server.use(
      http.get('*/api/v1/decisions', () =>
        HttpResponse.json({ items: [makeDecision()], next_cursor: null }),
      ),
      http.get('*/api/v1/runs', () =>
        HttpResponse.json({ items: [makeSwarmRun()], next_cursor: null }),
      ),
    )

    const { wrapper } = mountHome()
    await flushPromises()

    expect(wrapper.get('[data-testid="home-greeting"]').text()).toContain('Pat')
    expect(wrapper.get('[data-testid="home-promise"]').text()).toContain(
      'Working in Billing. Nothing starts until you confirm.',
    )
    expect(wrapper.get('[data-testid="home-waiting-section"]').text()).toContain(
      'Confirm invoice retry cadence',
    )
    expect(wrapper.get('[data-testid="home-swarm-summary"]').text()).toContain(
      'criteria 2/4 · 2 agents · claims 3/20',
    )
  })

  it('renders empty states when nothing needs you and nothing is running', async () => {
    server.use(
      http.get('*/api/v1/decisions', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.get('*/api/v1/runs', () => HttpResponse.json({ items: [], next_cursor: null })),
    )

    const { wrapper } = mountHome()
    await flushPromises()

    expect(wrapper.get('[data-testid="home-waiting-empty"]').text()).toBe(
      'Nothing needs you. The factory is working on its own.',
    )
    expect(wrapper.get('[data-testid="home-progress-empty"]').text()).toBe('Nothing running.')
  })

  it('opens a new chat on Chain submit and opens NewWorkModal on Swarm submit without starting a run', async () => {
    let runPosts = 0
    server.use(
      http.get('*/api/v1/decisions', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.get('*/api/v1/runs', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.post('*/api/v1/runs', () => {
        runPosts += 1
        return HttpResponse.json({}, { status: 500 })
      }),
      http.post('*/api/v1/chat/threads', () =>
        HttpResponse.json({
          thread: {
            id: 'cht_new_01',
            project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
            title: 'Add tax exemption',
            visibility: 'project',
            pinned: false,
            participants: [],
            run_id: null,
            created_at: '2026-12-13T10:00:00Z',
            last_message_at: '2026-12-13T10:00:00Z',
          },
          message: {
            id: 'msg_01',
            thread_id: 'cht_new_01',
            kind: 'person',
            principal: { id: 'usr_pat', kind: 'person', display_name: 'Pat' },
            body: 'Add tax exemption',
            created_at: '2026-12-13T10:00:00Z',
            card: null,
            decision: null,
            links: [],
          },
          card: {
            id: 'crd_01',
            kind: 'queue_work',
            state: 'proposed',
            rows: [],
            warning: null,
            confirmed_by: null,
            confirmed_at: null,
            result: null,
          },
        }),
      ),
    )

    const { wrapper, router, ui } = mountHome()
    await flushPromises()

    await wrapper.get('[data-testid="home-composer-input"]').setValue('Add tax exemption')
    await wrapper.get('[data-testid="home-composer"]').trigger('submit')
    await flushPromises()

    expect(router.currentRoute.value.path).toBe('/chat/cht_new_01')
    expect(runPosts).toBe(0)

    await wrapper.get('[data-testid="home-run-pill"]').trigger('click')
    expect(wrapper.find('[data-testid="home-graph-pill"]').exists()).toBe(false)

    await wrapper.get('[data-testid="home-composer-input"]').setValue('Parallelize invoice export')
    await wrapper.get('[data-testid="home-composer"]').trigger('submit')
    await flushPromises()

    expect(ui.newWorkOpen).toBe(true)
    expect(ui.newWorkMode).toBe('swarm')
    expect(ui.newWorkGoal).toBe('Parallelize invoice export')
    expect(runPosts).toBe(0)
  })
})
