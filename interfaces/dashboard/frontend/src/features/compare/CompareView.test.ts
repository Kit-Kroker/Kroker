import { describe, it, expect, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useMswServer } from '../../api/msw.node'
import CompareView from './CompareView.vue'

useMswServer()

beforeEach(() => {
  setActivePinia(createPinia())
})

describe('CompareView', () => {
  it('renders arms, SC weights, composite scores, and rework heatmap from GET /compare', async () => {
    const w = mount(CompareView)
    await flushPromises()

    expect(w.find('[data-testid="compare-view"]').exists()).toBe(true)
    const desc = w.find('[data-testid="cmp-desc"]').text()
    expect(desc).toContain('0.6')
    expect(desc).toContain('0.2')

    const rows = w.findAll('[data-testid="cmp-row"]')
    expect(rows).toHaveLength(2)
    expect(rows[0].text()).toContain('standard')
    expect(rows[0].text()).toContain('ver_1c4b9e0a2d7f53a6')
    expect(rows[0].text()).toContain('0.87')
    expect(rows[1].text()).toContain('draft')
    expect(rows[1].text()).toContain('0.81')

    const heatRows = w.findAll('[data-testid="cmp-heat-row"]')
    expect(heatRows).toHaveLength(2)
    expect(heatRows[0].text()).toContain('plan')
    expect(heatRows[0].text()).toContain('plan-check')
    expect(heatRows[0].text()).toContain('2')
  })
})
