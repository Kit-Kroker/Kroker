import { describe, expect, it } from 'vitest'
import { resolveOpenEnum } from './openEnum'

describe('resolveOpenEnum', () => {
  const DECISION_LABELS = {
    'gate.plan': 'Plan gate',
    'lab.finalists': 'Approve finalists',
  } as const

  it('resolves known values with their mapped label', () => {
    expect(resolveOpenEnum('gate.plan', DECISION_LABELS)).toEqual({
      label: 'Plan gate',
      known: true,
    })
  })

  it('renders unknown values raw without failing', () => {
    expect(resolveOpenEnum('custom.security_hold', DECISION_LABELS)).toEqual({
      label: 'custom.security_hold',
      known: false,
    })
  })

  it('does not treat Object.prototype keys as known enum values', () => {
    expect(resolveOpenEnum('toString', DECISION_LABELS)).toEqual({
      label: 'toString',
      known: false,
    })
  })
})
