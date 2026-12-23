import { describe, it, expect, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import Heatmap from '@kroker/ui/components/heatmap/Heatmap.vue'
import CompareView from './CompareView.vue'
import { CANONICAL_STAGES } from './compare.adapter'

// T1902 RED: the Compare screen (v14 §5.4; FR-FAC-021, FR-X-018;
// P:2177-2230). The arms are a grid of rows — arm over version, the SC
// composite with its bar, cost absent — the rework section carries the
// source note and the ui Heatmap with 18 blank stage columns, and the
// contract's edges below it.

const server = useMswServer()

beforeEach(() => {
  setActivePinia(createPinia())
})

describe('CompareView', () => {
  it('the head reads the screen and the composite formula with the weights', async () => {
    const w = mount(CompareView)
    await flushPromises()

    expect(w.find('[data-testid="compare-view"]').exists()).toBe(true)
    expect(w.get('h1').text()).toBe('Compare')
    const desc = w.get('[data-testid="cmp-desc"]').text()
    expect(desc).toContain(
      'The benchmark varies the arm and the graph on the same cases. SC composite = 0.6 quality + 0.2 cost + 0.2 speed (benchmarks/config.yaml).',
    )
    expect(desc).toContain('0.6')
    expect(desc).toContain('0.2')
  })

  it('the arms are a grid: arm over version, the SC bar, cost unmeasured, the best marked', async () => {
    const w = mount(CompareView)
    await flushPromises()

    const table = w.get('[data-testid="cmp-arms-table"]')
    expect(table.text()).toContain('Arm')
    expect(table.text()).toContain('SC')
    expect(table.text()).toContain('$/case')
    expect(table.element.tagName).not.toBe('TABLE')

    const rows = w.findAll('[data-testid="cmp-row"]')
    expect(rows).toHaveLength(2)
    expect(rows[0].attributes('data-key')).toBe('standard:ver_1c4b9e0a2d7f53a6')
    expect(rows[0].attributes('data-best')).toBe('true')
    expect(rows[0].text()).toContain('standard')
    expect(rows[0].text()).toContain('ver_1c4b9e0a2d7f53a6')
    expect(rows[0].get('[data-testid="cmp-sc"]').text()).toContain('0.87')
    // the scored cell carries its 4px bar; the cost cell stays unmeasured
    expect(rows[0].get('[data-testid="cmp-sc"]').element.firstElementChild).not.toBeNull()
    expect(rows[0].get('[data-testid="cmp-cost"]').text()).toBe('not measured')

    expect(rows[1].attributes('data-best')).toBe('false')
    expect(rows[1].get('[data-testid="cmp-sc"]').text()).toContain('0.81')
  })

  it('an arm the composite does not name is not measured, with no bar and no best', async () => {
    server.use(
      http.get('*/api/v1/compare', () =>
        HttpResponse.json({
          arms: [{ graph: 'standard', version: 'ver_z' }],
          weights: { quality: 0.6, cost: 0.2, speed: 0.2 },
          rework_heatmap: [],
        }),
      ),
    )
    const w = mount(CompareView)
    await flushPromises()
    const row = w.get('[data-testid="cmp-row"]')
    expect(row.attributes('data-best')).toBe('false')
    const sc = row.get('[data-testid="cmp-sc"]')
    expect(sc.text()).toBe('not measured')
    expect(sc.element.firstElementChild).toBeNull()
  })

  it('the rework section cites its source, blanks the heat, and lists the edges', async () => {
    const w = mount(CompareView)
    await flushPromises()

    expect(w.text()).toContain('Rework by canonical_stage')
    expect(w.text()).toContain('benchmarks/heatmap.py · E-36 · attribution E-77')
    expect(w.text()).toContain(
      'Share of cases with FAIL, ESCALATED or REVISED on that stage. A revise round counts as rework.',
    )
    expect(w.get('[data-testid="cmp-heat-note"]').text()).toBe(
      'Per-stage shares are not in the compare read yet. The rework edges it records are listed below.',
    )

    const heat = w.findComponent(Heatmap)
    expect(heat.exists()).toBe(true)
    expect(heat.props('columns')).toEqual(CANONICAL_STAGES)
    const heatRows = heat.props('rows') as Array<{
      name: string
      cells: Array<{ state: string }>
    }>
    expect(heatRows.map((r) => r.name)).toEqual([
      'standard · ver_1c4b9e0a2d7f53a6',
      'standard · draft',
    ])
    expect(heatRows[0].cells).toHaveLength(18)
    expect(heatRows[0].cells.every((c) => c.state === 'blank')).toBe(true)

    const edges = w.findAll('[data-testid="cmp-edge"]')
    expect(edges).toHaveLength(2)
    expect(edges[0].text()).toContain('plan')
    expect(edges[0].text()).toContain('→')
    expect(edges[0].text()).toContain('plan-check')
    expect(edges[0].text()).toContain('2 reworks')
    expect(edges[1].text()).toContain('1 rework')
    expect(edges[1].text()).not.toContain('1 reworks')
  })

  it('no rework edges show the empty line', async () => {
    server.use(
      http.get('*/api/v1/compare', () =>
        HttpResponse.json({
          arms: [{ graph: 'standard', version: 'ver_a' }],
          weights: { quality: 0.6, cost: 0.2, speed: 0.2 },
          composite: { ver_a: 0.5 },
          rework_heatmap: [],
        }),
      ),
    )
    const w = mount(CompareView)
    await flushPromises()
    expect(w.get('[data-testid="cmp-heat-empty"]').text()).toBe('No rework edges recorded.')
  })

  it('no arms measured yet', async () => {
    server.use(
      http.get('*/api/v1/compare', () =>
        HttpResponse.json({
          arms: [],
          weights: { quality: 0.6, cost: 0.2, speed: 0.2 },
          rework_heatmap: [],
        }),
      ),
    )
    const w = mount(CompareView)
    await flushPromises()
    expect(w.get('[data-testid="cmp-empty"]').text()).toBe('No arms measured yet.')
  })

  it('a failed compare read says so', async () => {
    server.use(
      http.get('*/api/v1/compare', () => HttpResponse.json({ detail: 'down' }, { status: 500 })),
    )
    const w = mount(CompareView)
    await flushPromises()
    expect(w.get('[data-testid="cmp-error"]').text()).toBe(
      'compare read failed — retry in a moment',
    )
  })
})
