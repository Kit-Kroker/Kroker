import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import NewWorkModal from './NewWorkModal.vue'

const server = useMswServer()

function setupStores() {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
    projects: [
      {
        project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
        description: 'Billing',
        role: 'tech_lead',
      },
    ],
    preferences: { theme: 'dark', pinned_threads: [] },
  }
  auth.selectedProjectId = 'prj_billing_01'
  const ui = useUiStore()
  return { pinia, ui }
}

describe('NewWorkModal', () => {
  it('validates blank goal without calling POST /runs (AS-WRK-02)', async () => {
    let posted = 0
    server.use(
      http.post('*/api/v1/runs', () => {
        posted += 1
        return HttpResponse.json({}, { status: 500 })
      }),
    )

    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: '   ' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })

    await wrapper.get('.modal-form').trigger('submit')
    expect(wrapper.get('[data-testid="new-work-goal-error"]').text()).toBe(
      'Describe the work to queue it.',
    )
    expect(posted).toBe(0)
  })

  it('submits chain run with default-research and $10 budget (AS-WRK-01)', async () => {
    let bodySeen: Record<string, unknown> | null = null
    server.use(
      http.post('*/api/v1/runs', async ({ request }) => {
        bodySeen = (await request.json()) as Record<string, unknown>
        return HttpResponse.json({
          id: 'run_new_01',
          project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
          mode: 'chain',
          source: 'console',
          outcome: 'queued',
          external_reference: null,
          title: 'Add tax invoice PDF',
          where: ['research'],
          graph_sha: null,
          graph_name: 'default-research',
          started_by: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
          started_at: '2026-12-13T10:00:00Z',
          ended_at: null,
          elapsed_s: 0,
          cost_usd: null,
          budget_usd: 10,
          needs_me: false,
          waiting_on: null,
          rerun_of: null,
          goal: 'Add tax invoice PDF',
          pipeline: 'default-research',
          gate_overrides: [],
          nodes: [],
        })
      }),
    )

    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: 'Add tax invoice PDF' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })

    await wrapper.get('[data-testid="new-work-mode-default-research"]').trigger('click')
    await wrapper.get('[data-testid="new-work-budget-10"]').trigger('click')
    await wrapper.get('.modal-form').trigger('submit')
    await flushPromises()

    expect(bodySeen).toMatchObject({
      project: 'prj_billing_01',
      mode: 'chain',
      pipeline: 'default-research',
      budget_usd: 10,
      source: 'console',
    })
    expect(ui.newWorkOpen).toBe(false)
    expect(wrapper.emitted('created')).toHaveLength(1)
  })

  it('submits swarm run and surfaces 422 roster_family_uncovered inline', async () => {
    server.use(
      http.post('*/api/v1/runs', () =>
        HttpResponse.json(
          {
            type: 'about:blank',
            title: 'Unprocessable',
            status: 422,
            code: 'roster_family_uncovered',
            detail: 'No agent covers family qa.',
          },
          { status: 422 },
        ),
      ),
    )

    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'swarm', goal: 'Refactor auth middleware' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })

    expect(wrapper.get('[data-testid="new-work-submit"]').text()).toBe('Start swarm')
    await wrapper.get('.modal-form').trigger('submit')
    await flushPromises()

    expect(wrapper.get('[data-testid="new-work-submit-error"]').text()).toContain(
      'No agent covers family qa.',
    )
  })
})
