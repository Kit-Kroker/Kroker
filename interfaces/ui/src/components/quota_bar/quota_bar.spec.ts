import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import QuotaBar from './QuotaBar.vue'

describe('QuotaBar', () => {
  it('renders label, formatted usage, and progressbar ARIA attributes', () => {
    // clause: QUOTA_BAR-1
    const w = mount(QuotaBar, {
      props: { label: 'Brain growth', used: 250, limit: 500, unit: 'MB' },
    })
    expect(w.find('.label').text()).toBe('Brain growth')
    expect(w.find('.usage').text()).toBe('250 / 500 MB')
    const bar = w.find('[role="progressbar"]')
    expect(bar.attributes('aria-valuenow')).toBe('250')
    expect(bar.attributes('aria-valuemin')).toBe('0')
    expect(bar.attributes('aria-valuemax')).toBe('500')
    expect(w.find('.fill').attributes('style')).toContain('width: 50%')
  })

  it('applies normal class below warnAt threshold', () => {
    // clause: QUOTA_BAR-2
    const w = mount(QuotaBar, { props: { label: 'Claims', used: 1, limit: 3 } })
    expect(w.classes()).toContain('cmp-quota-bar-normal')
  })

  it('applies warn class at and above warnAt threshold', () => {
    // clause: QUOTA_BAR-3
    const w80 = mount(QuotaBar, { props: { label: 'Storage', used: 400, limit: 500 } })
    expect(w80.classes()).toContain('cmp-quota-bar-warn')

    const w85 = mount(QuotaBar, {
      props: { label: 'Swarm claims', used: 26, limit: 30, warnAt: 0.85 },
    })
    expect(w85.classes()).toContain('cmp-quota-bar-warn')
  })

  it('handles exceeded quotas and zero limits without NaN', () => {
    // clause: QUOTA_BAR-4
    const over = mount(QuotaBar, { props: { label: 'Runs', used: 7, limit: 6 } })
    expect(over.classes()).toContain('cmp-quota-bar-exceeded')
    expect(over.find('.fill').attributes('style')).toContain('width: 100%')

    const zero = mount(QuotaBar, { props: { label: 'Runs', used: 0, limit: 0 } })
    expect(zero.classes()).toContain('cmp-quota-bar-normal')
    expect(zero.find('.fill').attributes('style')).toContain('width: 0%')

    const zeroOver = mount(QuotaBar, { props: { label: 'Runs', used: 2, limit: 0 } })
    expect(zeroOver.classes()).toContain('cmp-quota-bar-exceeded')
    expect(zeroOver.find('.fill').attributes('style')).toContain('width: 100%')
  })
})
