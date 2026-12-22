import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import SwarmOptions from './SwarmOptions.vue'

// T1704 RED: the swarm options inside the New work item modal (v14 §4.2,
// the four "(Swarm)" rows; FR-SWM-001; P:2441-2481). Six models bound the
// way ChainOptions binds its budget; every choice emits its update event.

const mountOptions = () =>
  mount(SwarmOptions, {
    props: {
      criteria: [''],
      roster: 'standard' as 'standard' | 'lean' | 'research_heavy',
      budget: 40 as 20 | 40 | 80,
      claims: 30 as 20 | 30 | 60,
      wallClock: 4 as 2 | 4 | 8,
      join: 'internal_only' as 'internal_only' | 'also_connected_agents',
    },
  })

describe('SwarmOptions', () => {
  it('starts with one empty numbered row, the note and the footnote', () => {
    const w = mountOptions()
    expect(w.get('[data-testid="swarm-options"]').exists()).toBe(true)
    expect(w.get('[data-testid="swarm-criteria-title"]').text()).toBe('Acceptance criteria')
    expect(w.get('[data-testid="swarm-criteria-note"]').text()).toBe(
      'The swarm is done when Kroker or a person verifies every one. Agents only say "done".',
    )
    const rows = w.findAll('[data-testid^="swarm-row-"]')
    expect(rows).toHaveLength(1)
    expect(rows[0].attributes('data-testid')).toBe('swarm-row-1')
    expect(rows[0].text()).toContain('1')
    const input = w.get('[data-testid="swarm-criterion-1"]')
    expect((input.element as HTMLInputElement).value).toBe('')
    expect(input.attributes('aria-label')).toBe('Criterion')
    expect(w.get('[data-testid="swarm-remove-1"]').attributes('aria-label')).toBe(
      'Remove criterion',
    )
    expect(w.get('[data-testid="swarm-add-criterion"]').text()).toBe('+ Add a criterion')
    expect(w.get('[data-testid="swarm-foot-note"]').text()).toBe(
      'The swarm stops at the first bound reached. A swarm ends at the same merge gate as a chain.',
    )
    w.unmount()
  })

  it('typing in a row emits the new list', async () => {
    const w = mountOptions()
    await w.get('[data-testid="swarm-criterion-1"]').setValue('Every test passes')
    expect(w.emitted('update:criteria')).toEqual([[['Every test passes']]])
    w.unmount()
  })

  it('"Add a criterion" appends an empty row and the numbers follow', async () => {
    const w = mountOptions()
    await w.get('[data-testid="swarm-criterion-1"]').setValue('First done')
    await w.get('[data-testid="swarm-add-criterion"]').trigger('click')
    const rows = w.findAll('[data-testid^="swarm-row-"]')
    expect(rows).toHaveLength(2)
    expect(rows[0].attributes('data-testid')).toBe('swarm-row-1')
    expect(rows[1].attributes('data-testid')).toBe('swarm-row-2')
    expect(rows[1].text()).toContain('2')
    expect((w.get('[data-testid="swarm-criterion-2"]').element as HTMLInputElement).value).toBe('')
    // typing already emitted once; the add emission is the last one
    const events = w.emitted('update:criteria') ?? []
    expect(events.at(-1)).toEqual([['First done', '']])
    w.unmount()
  })

  it('× removes its row, the numbers follow, and the add button stays', async () => {
    const w = mountOptions()
    await w.get('[data-testid="swarm-add-criterion"]').trigger('click')
    await w.get('[data-testid="swarm-criterion-1"]').setValue('First done')
    await w.get('[data-testid="swarm-remove-1"]').trigger('click')
    // the second row is now the first, keeping its text under number 1
    const rows = w.findAll('[data-testid^="swarm-row-"]')
    expect(rows).toHaveLength(1)
    expect(rows[0].attributes('data-testid')).toBe('swarm-row-1')
    expect(rows[0].text()).toContain('1')
    expect((w.get('[data-testid="swarm-criterion-1"]').element as HTMLInputElement).value).toBe('')
    // even the last row can go; the add button stays
    await w.get('[data-testid="swarm-remove-1"]').trigger('click')
    expect(w.findAll('[data-testid^="swarm-row-"]')).toHaveLength(0)
    expect(w.get('[data-testid="swarm-add-criterion"]').exists()).toBe(true)
    w.unmount()
  })

  it('three roster cards with Standard pressed, each reading its label alone', () => {
    const w = mountOptions()
    const expected: Array<[string, string, boolean]> = [
      ['swarm-roster-standard', 'Standard roster', true],
      ['swarm-roster-lean', 'Lean roster', false],
      ['swarm-roster-research_heavy', 'Research-heavy', false],
    ]
    const cards = w.findAll('[data-testid^="swarm-roster-"]')
    expect(cards.map((card) => card.attributes('data-testid'))).toEqual(
      expected.map(([hook]) => hook),
    )
    // the wire has no template entries here (FR-X-018): the label is all
    for (const [hook, label, pressed] of expected) {
      const card = w.get(`[data-testid="${hook}"]`)
      expect(card.text()).toBe(label)
      expect(card.attributes('aria-pressed')).toBe(String(pressed))
    }
    w.unmount()
  })

  it('pressing Lean emits lean', async () => {
    const w = mountOptions()
    await w.get('[data-testid="swarm-roster-lean"]').trigger('click')
    expect(w.emitted('update:roster')).toEqual([['lean']])
    w.unmount()
  })

  it('the three bound groups with $40, 30 and 4h pressed; the others emit', async () => {
    const w = mountOptions()
    const bounds: Array<[string, string, Array<[string, string, boolean]>]> = [
      [
        'swarm-bound-budget',
        'Budget',
        [
          ['swarm-budget-20', '$20', false],
          ['swarm-budget-40', '$40', true],
          ['swarm-budget-80', '$80', false],
        ],
      ],
      [
        'swarm-bound-claims',
        'Max claims',
        [
          ['swarm-claims-20', '20', false],
          ['swarm-claims-30', '30', true],
          ['swarm-claims-60', '60', false],
        ],
      ],
      [
        'swarm-bound-wall',
        'Wall-clock',
        [
          ['swarm-wall-clock-2', '2h', false],
          ['swarm-wall-clock-4', '4h', true],
          ['swarm-wall-clock-8', '8h', false],
        ],
      ],
    ]
    for (const [group, label, buttons] of bounds) {
      // the label is a sibling outside the segmented box (P:2457)
      const k = group.replace('swarm-bound-', '')
      expect(w.get(`[data-testid="swarm-label-${k}"]`).text()).toBe(label)
      expect(w.get(`[data-testid="${group}"]`).exists()).toBe(true)
      for (const [hook, text, pressed] of buttons) {
        const button = w.get(`[data-testid="${hook}"]`)
        expect(button.text()).toBe(text)
        expect(button.attributes('aria-pressed')).toBe(String(pressed))
      }
    }
    await w.get('[data-testid="swarm-budget-20"]').trigger('click')
    expect(w.emitted('update:budget')).toEqual([[20]])
    await w.get('[data-testid="swarm-claims-60"]').trigger('click')
    expect(w.emitted('update:claims')).toEqual([[60]])
    await w.get('[data-testid="swarm-wall-clock-8"]').trigger('click')
    expect(w.emitted('update:wall-clock')).toEqual([[8]])
    w.unmount()
  })

  it('who may join: internal_only pressed; the other emits also_connected_agents', async () => {
    const w = mountOptions()
    expect(w.get('[data-testid="swarm-join-internal_only"]').text()).toBe('Internal roles only')
    expect(w.get('[data-testid="swarm-join-internal_only"]').attributes('aria-pressed')).toBe(
      'true',
    )
    const other = w.get('[data-testid="swarm-join-also_connected_agents"]')
    expect(other.text()).toBe("Also people's connected agents")
    expect(other.attributes('aria-pressed')).toBe('false')
    await other.trigger('click')
    expect(w.emitted('update:join')).toEqual([['also_connected_agents']])
    w.unmount()
  })

  it('never holds the chain options', () => {
    const w = mountOptions()
    expect(w.find('[data-testid="new-work-budget"]').exists()).toBe(false)
    expect(w.find('[data-testid="new-work-gates"]').exists()).toBe(false)
    w.unmount()
  })
})
