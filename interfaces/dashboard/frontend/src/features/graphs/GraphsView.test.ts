import { describe, it, expect, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, RouterView, type Router } from 'vue-router'
import { useMswServer } from '../../api/msw.node'
import GraphsView from './GraphsView.vue'

useMswServer()

beforeEach(() => {
  setActivePinia(createPinia())
})

const makeRouter = async (): Promise<Router> => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div />' } },
      { path: '/graphs', component: GraphsView },
      { path: '/graphs/:sha', component: { template: '<div data-testid="design-route" />' } },
    ],
  })
  await router.push('/graphs')
  await router.isReady()
  return router
}

describe('GraphsView', () => {
  it('renders shipped graphs, checks, sections (null -> not measured), and definition history', async () => {
    const router = await makeRouter()
    const Host = { components: { RouterView }, template: '<RouterView />' }
    const w = mount(Host, { global: { plugins: [router] } })
    await flushPromises()

    expect(w.find('[data-testid="graphs-view"]').exists()).toBe(true)
    expect(w.find('[data-testid="catalog-name"]').text()).toBe('standard')
    expect(w.find('[data-testid="config-check"]').text()).toContain('reachability')
    const rows = w.findAll('[data-testid="config-row"]')
    expect(rows.some((r) => r.text().includes('steps_covered') && r.text().includes('24'))).toBe(
      true,
    )
    expect(
      rows.some((r) => r.text().includes('steps_simulated') && r.text().includes('not measured')),
    ).toBe(true)
    expect(w.find('[data-testid="definition-history"]').exists()).toBe(true)

    await w.find('button').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toContain('/graphs/sha256:')
  })
})
