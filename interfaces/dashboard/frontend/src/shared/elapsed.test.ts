import { describe, expect, it } from 'vitest'
import { elapsedLabel } from './elapsed'

// T1701 RED: the Work card footer's elapsed (v14 §4.1; P:1797). No zero
// padding: 5400 reads '1h 30m', 93600 reads '26h 0m'.

describe('elapsedLabel', () => {
  it.each([
    [0, '0s'],
    [59, '59s'],
    [60, '1m'],
    [90, '1m'],
    [3599, '59m'],
    [3600, '1h 0m'],
    [5400, '1h 30m'],
    [93600, '26h 0m'],
  ])('%is renders %s', (seconds, expected) => {
    expect(elapsedLabel(seconds)).toBe(expected)
  })
})
