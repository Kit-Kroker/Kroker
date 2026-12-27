import { describe, expect, it } from 'vitest'
import { ageSince } from './age'

// T1601 RED: the Inbox row age (FR-DEC-020; v14 §3). Boundaries pinned in
// paragraph 1 of the task, with an explicit now — no wall clock.

const NOW = Date.parse('2026-01-15T12:00:00Z')

const ageAt = (seconds: number): string =>
  ageSince(new Date(NOW - seconds * 1000).toISOString(), NOW)

describe('ageSince', () => {
  it('returns an empty string when the date does not parse', () => {
    expect(ageSince('not a date', NOW)).toBe('')
  })

  it.each([
    [59, 'now'],
    [60, '1m'],
    [3599, '59m'],
    [3600, '1h'],
    [86399, '23h'],
    [86400, '1d'],
  ])('%is since now reads %s', (seconds, expected) => {
    expect(ageAt(seconds)).toBe(expected)
  })
})
