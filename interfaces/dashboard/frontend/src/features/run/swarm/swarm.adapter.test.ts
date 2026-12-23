import { describe, expect, it } from 'vitest'
import {
  agentCell,
  boundTiles,
  criteriaLine,
  hoursText,
  swarmState,
  verifiedCell,
} from './swarm.adapter'

// T2001 RED: the swarm view's reads (v14 §5.5; FR-SWM-030..032, FR-SWM-036,
// FR-X-011, FR-X-018). Pure: the state banner, the criteria line, the two
// criterion zones, the hours, and the three bound tiles.

describe('swarmState', () => {
  it('reads the known states with their tones', () => {
    expect(swarmState({ state: 'starting', outcome: 'running' } as never)).toEqual({
      label: 'starting',
      tone: 'running',
    })
    expect(swarmState({ state: 'running', outcome: 'running' } as never)).toEqual({
      label: 'running',
      tone: 'running',
    })
    expect(swarmState({ state: 'waiting_on_you', outcome: 'running' } as never)).toEqual({
      label: 'waiting on you',
      tone: 'waiting',
    })
    expect(swarmState({ state: 'paused_on_brain_edit', outcome: 'running' } as never)).toEqual({
      label: 'paused on a Brain edit',
      tone: 'waiting',
    })
    expect(swarmState({ state: 'at_merge_gate', outcome: 'running' } as never)).toEqual({
      label: 'at the merge gate',
      tone: 'waiting',
    })
    expect(swarmState({ state: 'waiting_on_tech_lead', outcome: 'running' } as never)).toEqual({
      label: 'waiting on the Tech lead',
      tone: 'waiting',
    })
    expect(swarmState({ state: 'completed', outcome: 'completed' } as never)).toEqual({
      label: 'completed',
      tone: 'done',
    })
    expect(swarmState({ state: 'merged', outcome: 'completed' } as never)).toEqual({
      label: 'merged',
      tone: 'done',
    })
  })

  it('an unknown state reads itself, muted', () => {
    expect(swarmState({ state: 'quantum_tunneling', outcome: 'running' } as never)).toEqual({
      label: 'quantum_tunneling',
      tone: 'muted',
    })
  })

  it('a terminal outcome wins over the state', () => {
    for (const outcome of ['failed', 'rejected', 'escalated']) {
      expect(swarmState({ state: 'running', outcome } as never)).toEqual({
        label: outcome,
        tone: 'failed',
      })
    }
  })
})

describe('criteriaLine', () => {
  it('counts only the Kroker- and person-verified criteria', () => {
    const criteria = [
      { verification: 'verified_by_kroker' },
      { verification: 'verified_by_person' },
      { verification: 'undecided' },
      { verification: 'not_verified' },
      { verification: 'check_failed' },
    ]
    expect(criteriaLine(criteria as never)).toBe('2 of 5 criteria verified')
    expect(criteriaLine([] as never)).toBe('0 of 0 criteria verified')
  })
})

describe('agentCell', () => {
  it('done is said; working and nothing are not', () => {
    expect(agentCell('done')).toEqual({ text: 'Agent says: done', said: true })
    expect(agentCell('working')).toEqual({ text: 'Agent says: working', said: false })
    expect(agentCell(null)).toEqual({ text: 'Agent says: nothing yet', said: false })
  })
})

describe('verifiedCell', () => {
  it('reads the five verifications with their tones', () => {
    expect(verifiedCell({ verification: 'verified_by_kroker' } as never)).toEqual({
      text: 'Verified by Kroker',
      tone: 'done',
    })
    expect(verifiedCell({ verification: 'check_failed' } as never)).toEqual({
      text: 'Kroker: check failed',
      tone: 'failed',
    })
    expect(verifiedCell({ verification: 'undecided' } as never)).toEqual({
      text: 'Checks could not decide · a person decides',
      tone: 'waiting',
    })
    expect(
      verifiedCell({
        verification: 'verified_by_person',
        verified_by: { id: 'usr_tess', kind: 'person', display_name: 'Tess' },
      } as never),
    ).toEqual({ text: 'Verified by Tess (person)', tone: 'done' })
    expect(
      verifiedCell({
        verification: 'verified_by_person',
        verified_by: { id: 'usr_tess', kind: 'person', display_name: null },
      } as never),
    ).toEqual({ text: 'Verified by usr_tess (person)', tone: 'done' })
    expect(
      verifiedCell({ verification: 'verified_by_person', verified_by: undefined } as never),
    ).toEqual({ text: 'Verified by person (person)', tone: 'done' })
    expect(verifiedCell({ verification: 'not_verified' } as never)).toEqual({
      text: 'Not verified yet',
      tone: 'muted',
    })
    expect(verifiedCell({ verification: 'mystery' } as never)).toEqual({
      text: 'Not verified yet',
      tone: 'muted',
    })
  })
})

describe('hoursText', () => {
  it('reads hours and minutes', () => {
    expect(hoursText(0.4)).toBe('24m')
    expect(hoursText(1.2)).toBe('1h 12m')
    expect(hoursText(2)).toBe('2h')
    expect(hoursText(0)).toBe('0m')
  })
})

describe('boundTiles', () => {
  it('three tiles: budget in dollars, claims bare, wall in hours', () => {
    const tiles = boundTiles({
      budget_usd: 20,
      budget_used_usd: 3.5,
      max_claims: 20,
      claims_used: 2,
      wall_clock_h: 2,
      wall_clock_used_h: 0.4,
    } as never)
    expect(tiles).toEqual([
      { id: 'budget', label: 'Budget', used: '$3.50', cap: '$20', pct: 18, warn: false },
      { id: 'claims', label: 'Claims', used: '2', cap: '20', pct: 10, warn: false },
      { id: 'wall', label: 'Wall-clock', used: '24m', cap: '2h', pct: 20, warn: false },
    ])
  })

  it('the cap carries decimals only when it has them; the used always does', () => {
    const tiles = boundTiles({
      budget_usd: 20.5,
      budget_used_usd: 20.5,
      max_claims: 3,
      claims_used: 3,
      wall_clock_h: 1.5,
      wall_clock_used_h: 1.5,
    } as never)
    expect(tiles[0].used).toBe('$20.50')
    expect(tiles[0].cap).toBe('$20.50')
    expect(tiles[1].used).toBe('3')
    expect(tiles[2].used).toBe('1h 30m')
    expect(tiles.map((t) => t.pct)).toEqual([100, 100, 100])
  })

  it('warn sits strictly above 85 percent; a zero cap reads full only when used', () => {
    const near = boundTiles({
      budget_usd: 100,
      budget_used_usd: 85,
      max_claims: 10,
      claims_used: 8,
      wall_clock_h: 10,
      wall_clock_used_h: 8.5,
    } as never)
    expect(near.map((t) => t.warn)).toEqual([false, false, false]) // exactly 85 is not warned
    const over = boundTiles({
      budget_usd: 100,
      budget_used_usd: 86,
      max_claims: 10,
      claims_used: 9,
      wall_clock_h: 10,
      wall_clock_used_h: 9,
    } as never)
    expect(over.map((t) => t.warn)).toEqual([true, true, true])
    const zero = boundTiles({
      budget_usd: 0,
      budget_used_usd: 0,
      max_claims: 0,
      claims_used: 0,
      wall_clock_h: 0,
      wall_clock_used_h: 0,
    } as never)
    expect(zero.map((t) => t.pct)).toEqual([0, 0, 0])
    expect(zero.map((t) => t.warn)).toEqual([false, false, false])
    const usedOnZero = boundTiles({
      budget_usd: 0,
      budget_used_usd: 5,
      max_claims: 0,
      claims_used: 1,
      wall_clock_h: 0,
      wall_clock_used_h: 1,
    } as never)
    expect(usedOnZero.map((t) => t.pct)).toEqual([100, 100, 100])
    expect(usedOnZero.map((t) => t.warn)).toEqual([true, true, true])
  })
})
