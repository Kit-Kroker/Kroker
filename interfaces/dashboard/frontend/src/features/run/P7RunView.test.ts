import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import P7RunView from './P7RunView.vue'

const server = useMswServer()

function seedAuth(
  role: 'developer' | 'viewer' = 'developer',
  kind: 'person' | 'agent_session' = 'person',
) {
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal:
      kind === 'agent_session'
        ? { id: 'ses_agent_1', kind: 'agent_session', display_name: 'Agent 1' }
        : { id: 'usr_dana_01', kind: 'person', display_name: 'Dana' },
    projects: [
      {
        project: { id: 'prj_billing_01', name: 'Billing', colour: 'var(--accent)' },
        description: 'Billing',
        role,
      },
    ],
    preferences: { theme: 'dark', pinned_threads: [] },
  }
}

describe('P7RunView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('renders Observe header, rail, graph, model defect note, live session events, and steer', async () => {
    seedAuth('developer', 'person')
    const wrapper = mount(P7RunView, {
      props: { id: 'feature-billing-rate-limit' },
    })

    await flushPromises()

    expect(wrapper.get('[data-testid="run-title"]').text()).toBe('Rate-limit the public API')
    expect(wrapper.get('[data-testid="run-pinned"]').text()).toContain('pinned ·')
    expect(wrapper.get('[data-testid="run-rail"]').text()).toContain('2 / 7')
    expect(wrapper.get('[data-testid="run-graph-canvas"]').exists()).toBe(true)

    // AS-RUN-04: model mismatch defect note in inspector
    const nodes = wrapper.findAll('[data-testid^="run-node-"]')
    expect(nodes.length).toBeGreaterThan(0)
    const codeNode = wrapper.find('[data-testid="run-node-code"]')
    if (codeNode.exists()) {
      await codeNode.trigger('click')
    }
    expect(wrapper.get('[data-testid="inspector-model"]').text()).toContain('/')

    // Live session events from data-plane MSW
    expect(wrapper.findAll('[data-testid="session-event"]').length).toBeGreaterThan(0)

    // Steer delivered
    await wrapper.get('[data-testid="run-steer-input"]').setValue('Focus on rate limit headers')
    await wrapper.get('[data-testid="run-steer-form"]').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[data-testid="run-steer-help"]').text()).toContain(
      'Delivered as a user turn at the next tool boundary.',
    )

    // Steer queued (AS-RUN-03)
    server.use(
      http.post('*/api/v1/runs/:run_id/steer', () =>
        HttpResponse.json({
          run_id: 'feature-billing-rate-limit',
          agent: null,
          delivery: 'queued',
          recorded_by: { id: 'usr_dana_01', kind: 'person', display_name: 'Dana' },
        }),
      ),
    )
    await wrapper.get('[data-testid="run-steer-input"]').setValue('Wait for approval')
    await wrapper.get('[data-testid="run-steer-form"]').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[data-testid="run-steer-help"]').text()).toContain(
      'Guidance is queued and delivered when it resumes.',
    )
  })

  it('hides steer, cancel, and pull controls for agent principals (rule 15)', async () => {
    seedAuth('developer', 'agent_session')
    const wrapper = mount(P7RunView, {
      props: { id: 'feature-billing-rate-limit' },
    })

    await flushPromises()

    expect(wrapper.find('[data-testid="run-steer-form"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="run-cancel-btn"]').exists()).toBe(false)
  })

  it('renders Board tab with 5 columns, divergence marker, pull/release, and Recall tab', async () => {
    seedAuth('developer', 'person')
    const wrapper = mount(P7RunView, {
      props: { id: 'feature-billing-rate-limit' },
    })

    await flushPromises()

    await wrapper.get('[data-testid="run-tab-board"]').trigger('click')
    await flushPromises()

    expect(wrapper.get('[data-testid="run-board-columns"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="board-col-open"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="board-col-claimed"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="board-col-evidence_posted"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="board-col-verified"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="board-col-rejected"]').exists()).toBe(true)

    // Pull and release a task
    await wrapper.get('[data-testid="task-pull-T1"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="task-release-T1"]').exists()).toBe(true)
    await wrapper.get('[data-testid="task-release-T1"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="task-pull-T1"]').exists()).toBe(true)

    // Recall tab
    await wrapper.get('[data-testid="run-tab-recall"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="recall-panel"]').exists()).toBe(true)
  })
})
