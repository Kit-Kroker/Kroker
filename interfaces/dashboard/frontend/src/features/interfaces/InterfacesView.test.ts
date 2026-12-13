import { describe, it, expect, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useMswServer } from '../../api/msw.node'
import InterfacesView from './InterfacesView.vue'

useMswServer()

const RouterLinkStub = {
  props: ['to'],
  template: '<a :href="to" data-testid="stub-link"><slot /></a>',
}

beforeEach(() => {
  setActivePinia(createPinia())
})

describe('InterfacesView', () => {
  it('renders the secondary view notice and interfaces list from GET /interfaces', async () => {
    const w = mount(InterfacesView, {
      global: { stubs: { RouterLink: RouterLinkStub } },
    })
    await flushPromises()

    expect(w.find('[data-testid="if-view"]').exists()).toBe(true)
    expect(w.find('[data-testid="if-superseded-notice"]').text()).toContain('harnesses')
    const rows = w.findAll('[data-testid="if-row"]')
    expect(rows).toHaveLength(1)
    expect(rows[0].text()).toContain('graph-events')
    expect(rows[0].text()).toContain('websocket')
  })
})
