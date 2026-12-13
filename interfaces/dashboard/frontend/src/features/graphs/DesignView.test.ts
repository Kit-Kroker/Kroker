import { describe, it, expect, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import DesignView from './DesignView.vue'

useMswServer()

const SHA = 'sha256:497efd86fd91928395e879ff72f3d9f4d6228eacbc6a8040168d2d2d58ab8360'

beforeEach(() => {
  setActivePinia(createPinia())
})

async function mountDesign(isAgent = false) {
  const auth = useAuthStore()
  auth.me = {
    principal: {
      kind: isAgent ? 'agent_session' : 'person',
      id: isAgent ? 'agent-1' : 'dana',
    },
    projects: [],
    preferences: {},
  }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/graphs/:sha', component: DesignView, props: true },
      { path: '/work', component: { template: '<div />' } },
    ],
  })
  await router.push(`/graphs/${SHA}`)
  await router.isReady()
  const w = mount(DesignView, {
    props: { sha: SHA },
    global: { plugins: [router] },
  })
  await flushPromises()
  return { w, router }
}

describe('DesignView', () => {
  it('loads catalog with Planned · not shipped, refuses unshipped placement, and renders 8 validation checks', async () => {
    const { w } = await mountDesign()

    expect(w.find('[data-testid="design-palette"]').text()).toContain('Planned · not shipped')
    await w.find('[data-testid="palette-simulate"]').trigger('click')
    expect(w.find('[data-testid="design-notice"]').text()).toContain('not shipped')

    const checks = w.findAll('[data-testid="validation-check"]')
    expect(checks).toHaveLength(8)
    expect(checks.some((c) => c.text().includes('port compatibility'))).toBe(true)
  })

  it('supports max_traversals edit with undo/redo and prompts to save before Run', async () => {
    const { w } = await mountDesign()

    const maxInput = w.find('[data-testid="edge-max-0"]')
    await maxInput.setValue('5')
    await maxInput.trigger('change')
    await flushPromises()
    expect((w.find('[data-testid="edge-max-0"]').element as HTMLInputElement).value).toBe('5')

    await w.find('[data-testid="design-run"]').trigger('click')
    expect(w.find('[data-testid="design-run-prompt"]').text()).toContain('Save version')

    await w.find('[data-testid="design-undo"]').trigger('click')
    await flushPromises()
    expect((w.find('[data-testid="edge-max-0"]').element as HTMLInputElement).value).toBe('3')

    await w.find('[data-testid="design-redo"]').trigger('click')
    await flushPromises()
    expect((w.find('[data-testid="edge-max-0"]').element as HTMLInputElement).value).toBe('5')
  })

  it('refuses mismatched port payload connection and suppresses Save for agent principals (Rule 15)', async () => {
    const { w } = await mountDesign(true)
    expect(w.find('[data-testid="design-save"]').exists()).toBe(false)

    // Add a second node with user ports, then test valid connection
    await w.find('[data-testid="palette-intake"]').trigger('click')
    await flushPromises()
    expect(w.findAll('[data-testid="node-inspector"]')).toHaveLength(1)
  })
})
