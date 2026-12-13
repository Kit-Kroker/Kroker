import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import ArtifactsView from './ArtifactsView.vue'

const pushMock = vi.fn()
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: pushMock }),
}))

useMswServer()

function seedAuth() {
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal: { id: 'usr_pat_01', kind: 'person', display_name: 'Pat' },
    projects: [
      {
        project: { id: 'prj_billing_01', name: 'Billing', colour: 'var(--accent)' },
        description: 'Billing',
        role: 'developer',
      },
    ],
    preferences: { theme: 'dark', pinned_threads: [] },
  }
}

describe('ArtifactsView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    pushMock.mockReset()
  })

  it('lists artifacts, filters by Plan chip, opens detail, and navigates to graph/chat', async () => {
    seedAuth()
    const wrapper = mount(ArtifactsView)
    await flushPromises()

    await wrapper.get('[data-testid="artifact-chip-plan"]').trigger('click')
    await flushPromises()

    const rows = wrapper.findAll('[data-testid^="artifact-row-"]')
    expect(rows).toHaveLength(2)
    expect(rows[0].text()).toContain('Implementation plan - billing exports')
    expect(rows[0].text()).toContain('auto-approved · SOFT 0.86')

    await rows[0].trigger('click')
    await flushPromises()

    expect(wrapper.get('[data-testid="artifact-detail-title"]').text()).toBe(
      'Implementation plan - billing exports',
    )
    expect(wrapper.get('[data-testid="artifact-detail-body"]').text()).toContain(
      'T1 Write the billing export job',
    )

    await wrapper.get('[data-testid="artifact-show-graph"]').trigger('click')
    expect(pushMock).toHaveBeenCalledWith('/runs/run-7')

    await wrapper.get('[data-testid="artifact-open-chat"]').trigger('click')
    expect(pushMock).toHaveBeenCalledWith('/chat')
  })
})
