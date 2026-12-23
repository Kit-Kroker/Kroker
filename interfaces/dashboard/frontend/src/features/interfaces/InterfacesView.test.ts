import { describe, it, expect, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import CheckMatrix from '@kroker/ui/components/check_matrix/CheckMatrix.vue'
import InterfacesView from './InterfacesView.vue'

// T1902 RED: the Interfaces screen (v14 §5.4; FR-HRN-001, FR-X-018;
// P:2231-2246). The lede names the developer slot; the superseded notice
// links to Factory → Harnesses; the ui CheckMatrix reads GET /harnesses
// with the lead 'Harness'; the graph interfaces list below; the two reads
// fail independently.

const server = useMswServer()

beforeEach(() => {
  setActivePinia(createPinia())
})

const RouterLinkStub = {
  props: ['to'],
  template: '<a :href="to" data-testid="if-harnesses-link"><slot /></a>',
}

const HARNESS_OK = {
  items: [
    {
      id: 'har_claude',
      name: 'Claude Code',
      detail: { version: '2.1.218', pinned: true, rule_layers: ['native rules', 'hook rules'] },
      limits_access: true,
      asks_a_person: true,
      session_visible: true,
      counts_cost: true,
      status: 'installed',
      used_by: [],
      benchmark: { adapter: true, verified_case: true },
    },
    {
      id: 'har_pyai',
      name: 'pyai',
      detail: { version: '0.3.0', pinned: false, rule_layers: ['native rules'] },
      limits_access: true,
      asks_a_person: true,
      session_visible: true,
      counts_cost: true,
      status: 'registry',
      used_by: [],
      benchmark: { adapter: false, verified_case: false },
    },
    {
      id: 'har_cursor',
      name: 'Cursor',
      detail: { version: '0.48.5', pinned: false, rule_layers: [] },
      limits_access: false,
      asks_a_person: false,
      session_visible: true,
      counts_cost: false,
      status: 'Refused under strict containment',
      used_by: [],
      benchmark: { adapter: true, verified_case: true },
    },
  ],
  next_cursor: null,
}

describe('InterfacesView', () => {
  it('the head, the lede and the superseded notice carry the harnesses link', async () => {
    const w = mount(InterfacesView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()

    expect(w.find('[data-testid="if-view"]').exists()).toBe(true)
    expect(w.get('h1').text()).toBe('Interfaces')
    expect(w.find('[data-testid="if-view"]').text()).toContain(
      'Who can fill the developer slot (PipelineConfig.roles.dev), and what Kroker controls on each harness in the catalog.',
    )
    const notice = w.get('[data-testid="if-superseded-notice"]')
    expect(notice.text()).toContain(
      'Superseded by harnesses: Factory → Harnesses installs and pins them.',
    )
    const link = notice.get('[data-testid="if-harnesses-link"]')
    expect(link.attributes('href')).toContain('/factory?tab=harnesses')
  })

  it('the matrix reads the harness catalog with the lead Harness', async () => {
    server.use(http.get('*/api/v1/harnesses', () => HttpResponse.json(HARNESS_OK)))
    const w = mount(InterfacesView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()

    const matrix = w.findComponent(CheckMatrix)
    expect(matrix.exists()).toBe(true)
    expect(matrix.props('lead')).toBe('Harness')
    expect(matrix.props('columns')).toHaveLength(6)
    const rows = matrix.props('rows') as Array<{ harness: string; planned: boolean }>
    expect(rows.map((r) => r.harness)).toEqual(['Claude Code', 'pyai', 'Cursor'])
    expect(rows[1].planned).toBe(true)
    expect(matrix.props('facts')).toEqual([
      { who: 'Cursor', severity: 'error', text: 'Refused under strict containment' },
    ])
  })

  it('the two reads fail independently', async () => {
    server.use(
      http.get('*/api/v1/harnesses', () => HttpResponse.json({ detail: 'down' }, { status: 500 })),
    )
    const w = mount(InterfacesView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()
    expect(w.get('[data-testid="if-harness-error"]').text()).toBe(
      'The harness catalog could not be loaded.',
    )
    // the interfaces read still landed
    expect(w.findAll('[data-testid="if-row"]')).toHaveLength(1)
    w.unmount()

    server.use(
      http.get('*/api/v1/harnesses', () => HttpResponse.json(HARNESS_OK)),
      http.get('*/api/v1/interfaces', () => HttpResponse.json({ detail: 'down' }, { status: 500 })),
    )
    const second = mount(InterfacesView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()
    expect(second.get('[data-testid="if-error"]').text()).toBe(
      'interfaces read failed — retry in a moment',
    )
    // the matrix still rendered
    expect(second.findComponent(CheckMatrix).exists()).toBe(true)
    second.unmount()
  })

  it('an empty harness catalog says so', async () => {
    server.use(
      http.get('*/api/v1/harnesses', () => HttpResponse.json({ items: [], next_cursor: null })),
    )
    const w = mount(InterfacesView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()
    expect(w.get('[data-testid="if-harness-empty"]').text()).toBe('No harnesses in the catalog.')
  })

  it('the graph interfaces list name and kind', async () => {
    const w = mount(InterfacesView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()
    const rows = w.findAll('[data-testid="if-row"]')
    expect(rows).toHaveLength(1)
    expect(rows[0].text()).toContain('graph-events')
    expect(rows[0].text()).toContain('websocket')
  })
})
