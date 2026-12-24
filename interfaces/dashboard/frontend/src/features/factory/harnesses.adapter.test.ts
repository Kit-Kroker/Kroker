import { describe, expect, it } from 'vitest'
import type { components } from '../../api/generated/control-plane/schema'
import { detailLine, listed, registry, statusView, usedBy } from './harnesses.adapter'

// T2104 RED: the harness reads (v14 §9; FR-HRN-001..003, FR-X-018). The
// detail line, the installed/registry split, the status view and the used-by
// count.

type Harness = components['schemas']['Harness']

const harness = (over: Partial<Harness> & { id: string; name: string }): Harness =>
  ({
    detail: { version: '1.0.0', pinned: false, rule_layers: [] },
    limits_access: true,
    asks_a_person: true,
    session_visible: true,
    counts_cost: true,
    status: 'installed',
    used_by: [],
    benchmark: { adapter: true, verified_case: true },
    ...over,
  }) as Harness

const CLAUDE = harness({
  id: 'hrn_claude',
  name: 'Claude Code',
  detail: { version: '2.1.218', pinned: true, rule_layers: ['native rules', 'hook rules'] },
  used_by: ['agt_1'],
})
const OPENCODE = harness({
  id: 'hrn_opencode',
  name: 'OpenCode',
  detail: { version: '1.18.4', pinned: false, rule_layers: ['native rules'] },
  limits_access: false,
  asks_a_person: false,
  used_by: ['agt_2', 'agt_3', 'agt_4'],
})
const CURSOR = harness({
  id: 'hrn_cursor',
  name: 'Cursor',
  detail: { version: '0.5.1', pinned: false, rule_layers: [] },
  limits_access: false,
  asks_a_person: false,
  counts_cost: false,
  status: 'Refused under strict containment',
})
const CODEX = harness({ id: 'hrn_codex', name: 'Codex CLI', status: 'registry' })
const GEMINI = harness({ id: 'hrn_gemini', name: 'Gemini CLI', status: 'registry' })

describe('detailLine', () => {
  it('reads version, pinning and the joined rule layers', () => {
    expect(detailLine(CLAUDE)).toBe('Harness · 2.1.218 pinned · native rules + hook rules')
    expect(detailLine(OPENCODE)).toBe('Harness · 1.18.4 not pinned · native rules')
  })

  it('drops the layers part with its separator when none are served', () => {
    expect(detailLine(CURSOR)).toBe('Harness · 0.5.1 not pinned')
    expect(detailLine(CODEX)).toBe('Harness · 1.0.0 not pinned')
  })
})

describe('listed and registry', () => {
  const all = [CLAUDE, CODEX, OPENCODE, GEMINI, CURSOR]

  it('listed keeps the non-registry rows with installed first, otherwise served order', () => {
    expect(listed(all).map((h) => h.id)).toEqual(['hrn_claude', 'hrn_opencode', 'hrn_cursor'])
    const refusedFirst = [CURSOR, CODEX, CLAUDE]
    expect(listed(refusedFirst).map((h) => h.id)).toEqual(['hrn_claude', 'hrn_cursor'])
  })

  it('registry keeps only the registry rows in served order', () => {
    expect(registry(all).map((h) => h.id)).toEqual(['hrn_codex', 'hrn_gemini'])
    expect(registry([CLAUDE, OPENCODE])).toEqual([])
  })
})

describe('statusView', () => {
  it('installed reads Ready', () => {
    expect(statusView('installed')).toEqual({ text: 'Ready', tone: 'ready' })
  })

  it('a refusal reads itself regardless of case', () => {
    expect(statusView('Refused under strict containment')).toEqual({
      text: 'Refused under strict containment',
      tone: 'refused',
    })
    expect(statusView('refused by policy')).toEqual({
      text: 'refused by policy',
      tone: 'refused',
    })
    expect(statusView('REFUSED by the proxy')).toEqual({
      text: 'REFUSED by the proxy',
      tone: 'refused',
    })
  })

  it('anything else reads itself as other', () => {
    expect(statusView('planned')).toEqual({ text: 'planned', tone: 'other' })
    expect(statusView('benchmark missing')).toEqual({
      text: 'benchmark missing',
      tone: 'other',
    })
  })
})

describe('usedBy', () => {
  it('the empty list reads the dash; otherwise the count', () => {
    expect(usedBy([])).toBe('—')
    expect(usedBy(['agt_1'])).toBe('1')
    expect(usedBy(['agt_1', 'agt_2', 'agt_3'])).toBe('3')
  })
})
