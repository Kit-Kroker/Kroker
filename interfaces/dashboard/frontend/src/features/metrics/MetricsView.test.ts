import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import MetricsView from './MetricsView.vue'

useMswServer()

function makeRouter() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/metrics', component: MetricsView },
      { path: '/lab', component: { template: '<div />' } },
      { path: '/compare', component: { template: '<div />' } },
      { path: '/interfaces', component: { template: '<div />' } },
    ],
  })
  void router.push('/metrics')
  return router
}

describe('MetricsView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('renders KPIs, null median wait as —, Chain vs Swarm, and Return on spend model', async () => {
    const auth = useAuthStore()
    await auth.loadMe()
    const router = makeRouter()
    await router.isReady()

    const wrapper = mount(MetricsView, { global: { plugins: [router] } })
    await flushPromises()

    expect(wrapper.get('[data-testid="kpi-finished_without_person"]').text()).toContain('37')
    expect(wrapper.get('[data-testid="kpi-median_wait_on_you"]').text()).toContain('—')
    expect(wrapper.find('[data-testid="chain-vs-swarm-card"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="return-on-spend-card"]').text()).toContain(
      'a model, not a measurement',
    )

    await wrapper.get('[data-testid="period-7d"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="period-7d"]').classes()).toContain('is-active')
  })
})
