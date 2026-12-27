import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ValidationPanel from './ValidationPanel.vue'

// T1806 RED: the validation panel (v14 §5.3; FR-FAC-020, FR-X-018;
// P:644-668). The panel reads the validation answer and the document's
// counts: one row per check with its mark, name, one-line ref, result and
// the reason only when the check carries one; no synthetic rows while the
// answer is pending.

type Check = {
  name: string
  passed: boolean
  reason?: string
}

const COUNTS = { nodes: 4, edges: 4, gates: 2, loops: 1 }

const mountPanel = (checks: Check[] | null, counts = COUNTS) =>
  mount(ValidationPanel, { props: { checks, counts } })

describe('ValidationPanel', () => {
  it('the head reads the answer: checking, valid, one error, many', () => {
    expect(mountPanel(null).get('[data-testid="validation-head"]').text()).toBe('Checking…')
    expect(
      mountPanel([
        { name: 'reachability', passed: true },
        { name: 'gate shape', passed: true },
      ])
        .get('[data-testid="validation-head"]')
        .text(),
    ).toBe('Graph valid')
    expect(
      mountPanel([
        { name: 'reachability', passed: true },
        { name: 'gate shape', passed: false, reason: 'the gate has no reject port' },
      ])
        .get('[data-testid="validation-head"]')
        .text(),
    ).toBe('1 error blocks this graph')
    expect(
      mountPanel([
        { name: 'reachability', passed: false, reason: 'r' },
        { name: 'gate shape', passed: false, reason: 'g' },
        { name: 'role models', passed: false, reason: 'm' },
      ])
        .get('[data-testid="validation-head"]')
        .text(),
    ).toBe('3 errors block this graph')
  })

  it('the counts line reads the document with its singulars', () => {
    expect(mountPanel([], COUNTS).get('[data-testid="validation-counts"]').text()).toBe(
      '4 nodes · 4 edges · 2 gate nodes · 1 bounded loop',
    )
    expect(
      mountPanel([], { nodes: 1, edges: 1, gates: 1, loops: 0 })
        .get('[data-testid="validation-counts"]')
        .text(),
    ).toBe('1 node · 1 edge · 1 gate node · 0 bounded loops')
    expect(mountPanel([], COUNTS).text()).toContain('graph/validate.py')
  })

  it('one row per check with mark, name, ref, result and the reason only on failure', () => {
    const w = mountPanel([
      { name: 'reachability', passed: true },
      { name: 'port compatibility', passed: false, reason: 'the payloads do not meet' },
      { name: 'required in-ports', passed: true },
    ])
    const rows = w.findAll('[data-testid="validation-check"]')
    expect(rows.map((r) => r.attributes('data-key'))).toEqual([
      'reachability',
      'port compatibility',
      'required in-ports',
    ])
    expect(rows.map((r) => r.attributes('data-passed'))).toEqual(['true', 'false', 'true'])

    const mark = (i: number) => rows[i].get('[data-testid="validation-mark"]').text()
    expect(mark(0)).toBe('✓')
    expect(mark(1)).toBe('✕')

    const name = (i: number) => rows[i].get('[data-testid="validation-name"]').text()
    expect(name(0)).toBe('Reachability')
    expect(name(1)).toBe('Port compatibility')
    expect(name(2)).toBe('Required in-ports')

    for (const row of rows) {
      const ref = row.get('[data-testid="validation-ref"]').text()
      expect(ref.trim().length, 'the ref says something in one line').toBeGreaterThan(0)
    }

    const result = (i: number) => rows[i].get('[data-testid="validation-result"]').text()
    expect(result(0)).toBe('pass')
    expect(result(1)).toBe('fail')

    expect(rows[1].get('[data-testid="validation-reason"]').text()).toBe('the payloads do not meet')
    expect(rows[0].find('[data-testid="validation-reason"]').exists()).toBe(false)
  })

  it('a pending answer shows no rows (FR-X-018)', () => {
    const w = mountPanel(null)
    expect(w.findAll('[data-testid="validation-check"]')).toHaveLength(0)
  })

  it('the note about drop-time checks closes the panel', () => {
    const w = mountPanel([])
    expect(w.get('[data-testid="validation-note"]').exists()).toBe(true)
  })
})
