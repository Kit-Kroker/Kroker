import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ChainOptions from './ChainOptions.vue'

// T1703 RED: the chain options inside the New work item modal — the spending
// limit group and the gates block in its empty state (v14 §4.2; FR-WRK-011;
// P:2467-2478). Props: budget (number | null); emits update:budget.

const mountOptions = (budget: number | null = null) => mount(ChainOptions, { props: { budget } })

describe('ChainOptions', () => {
  it('No limit is pressed by default and no note shows', () => {
    const w = mountOptions()
    expect(w.get('[data-testid="new-work-budget-none"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="new-work-budget-10"]').attributes('aria-pressed')).toBe('false')
    expect(w.get('[data-testid="new-work-budget-20"]').attributes('aria-pressed')).toBe('false')
    expect(w.find('[data-testid="new-work-budget-note"]').exists()).toBe(false)
    w.unmount()
  })

  it('pressing $10 emits 10 and shows the pause note', async () => {
    const w = mountOptions()
    await w.get('[data-testid="new-work-budget-10"]').trigger('click')
    expect(w.emitted('update:budget')).toEqual([[10]])
    expect(w.get('[data-testid="new-work-budget-note"]').text()).toBe(
      'The run pauses and asks before going over $10.',
    )
    expect(w.get('[data-testid="new-work-budget-10"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="new-work-budget-none"]').attributes('aria-pressed')).toBe('false')
    w.unmount()
  })

  it('pressing $20 emits 20', async () => {
    const w = mountOptions()
    await w.get('[data-testid="new-work-budget-20"]').trigger('click')
    expect(w.emitted('update:budget')).toEqual([[20]])
    w.unmount()
  })

  it('back to No limit emits null and hides the note', async () => {
    const w = mountOptions(10)
    expect(w.get('[data-testid="new-work-budget-note"]').text()).toBe(
      'The run pauses and asks before going over $10.',
    )
    await w.get('[data-testid="new-work-budget-none"]').trigger('click')
    expect(w.emitted('update:budget')).toEqual([[null]])
    expect(w.find('[data-testid="new-work-budget-note"]').exists()).toBe(false)
    w.unmount()
  })

  it('the gates block reads its heading and its one line, with no tile inside', () => {
    const w = mountOptions()
    const gates = w.get('[data-testid="new-work-gates"]')
    expect(w.get('[data-testid="new-work-gates-title"]').text()).toBe('Where it stops for people')
    expect(w.get('[data-testid="new-work-gates-empty"]').text()).toBe(
      'The gate settings for this pipeline are not available here.',
    )
    expect(gates.findAll('select'), 'no tile').toHaveLength(0)
    expect(gates.find('[data-testid^="gate-policy-"]').exists()).toBe(false)
    w.unmount()
  })
})
