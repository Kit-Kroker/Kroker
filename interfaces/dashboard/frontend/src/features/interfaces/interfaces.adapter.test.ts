import { describe, expect, it } from 'vitest'
import type { components } from '../../api/generated/control-plane/schema'
import { matrixFrom } from './interfaces.adapter'

// T1902 RED: the Interfaces screen's read (v14 §5.4; FR-HRN-001, FR-X-018).
// matrixFrom(harnesses) shapes the catalog into the ui CheckMatrix's
// columns/rows/facts: the four controls of FR-HRN-001, the rule layers, the
// install ground, and a refusal fact per harness that is neither installed
// nor a registry entry.

type Harness = components['schemas']['Harness']

const harness = (overrides: Partial<Harness> & { name: string }): Harness =>
  ({
    id: `har_${overrides.name}`,
    detail: { version: '1.0.0', pinned: true, rule_layers: ['native rules'] },
    limits_access: true,
    asks_a_person: true,
    session_visible: true,
    counts_cost: true,
    status: 'installed',
    used_by: [],
    benchmark: { adapter: true, verified_case: true },
    ...overrides,
  }) as Harness

const CATALOG: Harness[] = [
  harness({ name: 'Claude Code' }),
  harness({
    name: 'OpenCode',
    detail: { version: '0.6.2', pinned: false, rule_layers: [] },
    limits_access: false,
  }),
  harness({
    name: 'pyai',
    detail: { version: '0.3.0', pinned: false, rule_layers: ['native rules'] },
    status: 'registry',
  }),
  harness({
    name: 'Cursor',
    detail: { version: '0.48.5', pinned: false, rule_layers: ['no access rules'] },
    limits_access: false,
    asks_a_person: false,
    status: 'Refused under strict containment',
  }),
]

describe('matrixFrom', () => {
  it('the columns are the four FR-HRN-001 controls, the rule layers and the install', () => {
    const { columns } = matrixFrom(CATALOG)
    expect(columns).toEqual([
      { key: 'layers', name: 'Rule layers', ref: 'FR-HRN-001' },
      { key: 'access', name: 'Limits access', ref: 'FR-HRN-001' },
      { key: 'asks', name: 'Asks a person', ref: 'FR-HRN-001' },
      { key: 'session', name: 'Session visible', ref: 'FR-HRN-001' },
      { key: 'cost', name: 'Counts cost', ref: 'FR-HRN-001' },
      { key: 'install', name: 'Installed', ref: 'adapter · benchmark case' },
    ])
  })

  it('rows read the harness name, its pinning and the four controls', () => {
    const { rows } = matrixFrom(CATALOG)
    expect(rows).toHaveLength(4)
    expect(rows[0]).toMatchObject({
      harness: 'Claude Code',
      sub: '1.0.0 · pinned',
      planned: false,
    })
    expect(rows[1].sub).toBe('0.6.2 · not pinned')
    const yes = { state: 'yes', text: 'yes' }
    expect(rows[0].cells[1]).toEqual(yes)
    expect(rows[0].cells[2]).toEqual(yes)
    expect(rows[0].cells[3]).toEqual(yes)
    expect(rows[0].cells[4]).toEqual(yes)
    // the refused control reads no
    expect(rows[1].cells[1]).toEqual({ state: 'no', text: 'no' })
  })

  it('the rule-layer cell joins the layers, or says none', () => {
    const { rows } = matrixFrom(CATALOG)
    expect(rows[0].cells[0]).toEqual({
      state: 'yes',
      text: 'native rules',
    })
    expect(rows[1].cells[0]).toEqual({ state: 'no', text: 'none' })
    const layered = harness({
      name: 'Deep',
      detail: {
        version: '2.0.0',
        pinned: true,
        rule_layers: ['native rules', 'hook rules', 'company rules'],
      },
    })
    expect(matrixFrom([layered]).rows[0].cells[0].text).toBe(
      'native rules + hook rules + company rules',
    )
  })

  it('a registry entry is the planned row and its install cell is not measured', () => {
    const { rows } = matrixFrom(CATALOG)
    expect(rows[2].planned).toBe(true)
    expect(rows[2].cells[5]).toEqual({ state: 'not_measured', text: 'registry' })
    expect(rows[0].cells[5]).toEqual({ state: 'yes', text: 'installed' })
  })

  it('a refused status lands in the install cell and a fact carries it', () => {
    const { rows, facts } = matrixFrom(CATALOG)
    expect(rows[3].cells[5]).toEqual({
      state: 'no',
      text: 'Refused under strict containment',
    })
    expect(facts).toEqual([
      { who: 'Cursor', severity: 'error', text: 'Refused under strict containment' },
    ])
  })

  it('installed and registry entries raise no facts; an empty catalog is empty', () => {
    expect(matrixFrom(CATALOG.slice(0, 3)).facts).toEqual([])
    const empty = matrixFrom([])
    expect(empty.rows).toEqual([])
    expect(empty.facts).toEqual([])
    expect(empty.columns).toHaveLength(6)
  })
})
