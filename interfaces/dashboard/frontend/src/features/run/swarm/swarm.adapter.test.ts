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

// --- T2002: the centre and right columns -----------------------------------

import {
  allVerified,
  clockText,
  glyphTone,
  mergeAnswer,
  principalKind,
  taskCard,
} from './swarm.adapter'

describe('clockText', () => {
  it('reads the local HH:MM; unparsable reads not recorded', () => {
    const at = new Date('2026-01-15T14:30:00Z')
    const expected = `${String(at.getHours()).padStart(2, '0')}:${String(at.getMinutes()).padStart(2, '0')}`
    expect(clockText('2026-01-15T14:30:00Z')).toBe(expected)
    expect(clockText('not a date')).toBe('not recorded')
  })
})

describe('allVerified', () => {
  it('true only when non-empty and every criterion is verified', () => {
    expect(
      allVerified([
        { verification: 'verified_by_kroker' },
        { verification: 'verified_by_person' },
      ] as never),
    ).toBe(true)
    expect(allVerified([] as never)).toBe(false)
    expect(
      allVerified([{ verification: 'verified_by_kroker' }, { verification: 'undecided' }] as never),
    ).toBe(false)
  })
})

describe('taskCard', () => {
  const task = (over: Record<string, unknown>) =>
    ({
      id: 'T-01',
      title: 'Write the export endpoint',
      status: 'open',
      claim: null,
      diverged: false,
      ...over,
    }) as never

  it('an open task reads unclaimed with no lease, evidence or note', () => {
    expect(taskCard(task({}))).toEqual({
      id: 'T-01',
      title: 'Write the export endpoint',
      claimant: 'unclaimed',
      lease: null,
      evidence: null,
      note: null,
      noteTone: 'muted',
      diverged: false,
    })
  })

  it('a claim reads its holder and the lease clock; released reads released', () => {
    const claimed = taskCard(
      task({
        status: 'claimed',
        claim: {
          id: 'clm_1',
          claimer: 'ses_01',
          fencing_value: 1,
          lease_expires_at: '2026-01-15T14:30:00Z',
          released_at: null,
        },
      }),
    )
    expect(claimed.claimant).toBe('ses_01')
    const at = new Date('2026-01-15T14:30:00Z')
    const expected = `${String(at.getHours()).padStart(2, '0')}:${String(at.getMinutes()).padStart(2, '0')}`
    expect(claimed.lease).toBe(`lease until ${expected}`)

    expect(
      taskCard(
        task({
          status: 'claimed',
          claim: {
            id: 'clm_1',
            claimer: 'ses_01',
            fencing_value: 1,
            lease_expires_at: '2026-01-15T14:30:00Z',
            released_at: '2026-01-15T10:00:00Z',
          },
        }),
      ).lease,
    ).toBe('claim released')
  })

  it('the Kroker-written statuses carry the evidence and the note with its tone', () => {
    expect(taskCard(task({ status: 'evidence_posted' })).evidence).toBe('evidence: not recorded')
    expect(taskCard(task({ status: 'evidence_posted' })).note).toBeNull()
    const verified = taskCard(task({ status: 'verified' }))
    expect(verified.evidence).toBe('evidence: not recorded')
    expect(verified.note).toBe('Kroker note: not recorded')
    expect(verified.noteTone).toBe('done')
    const rejected = taskCard(task({ status: 'rejected' }))
    expect(rejected.noteTone).toBe('failed')
    expect(taskCard(task({ status: 'claimed' })).evidence).toBeNull()
  })

  it('the title decodes and the divergence carries through', () => {
    expect(taskCard(task({ title: 'Ship the **bold** plan' })).title).toBe('Ship the **bold** plan')
    expect(taskCard(task({ diverged: true })).diverged).toBe(true)
  })
})

describe('glyphTone', () => {
  it('the four glyphs and the fallback', () => {
    expect(glyphTone('■')).toBe('done')
    expect(glyphTone('✕')).toBe('failed')
    expect(glyphTone('◉')).toBe('waiting')
    expect(glyphTone('✎')).toBe('running')
    expect(glyphTone('~')).toBe('muted')
  })
})

describe('principalKind', () => {
  it('persons, agents, the service, and the unknown', () => {
    expect(principalKind('usr_tess')).toBe('person')
    expect(principalKind('ses_01')).toBe('agent')
    expect(principalKind('kroker')).toBe('kroker')
    expect(principalKind('con_github')).toBe('unknown')
  })
})

describe('mergeAnswer', () => {
  const decision = (over: Record<string, unknown>) =>
    ({
      id: 'dec_1',
      version: 1,
      kind: 'gate.merge',
      label: 'Merge gate',
      run_id: 'swarm-1',
      routed_role: 'tech_lead',
      waiting_on: [{ id: 'usr_tess', kind: 'person', display_name: 'Tess' }],
      title: 'Approve merge?',
      answers: [{ id: 'approve', label: 'Approve merge', tone: 'primary', requires_text: false }],
      state: 'open',
      opened_at: '2026-12-01T10:00:00Z',
      ...over,
    }) as never

  it('the first open merge-gate decision of the run with an answerable first option', () => {
    const decisions = [
      decision({ id: 'dec_other', kind: 'gate.plan' }),
      decision({ id: 'dec_1' }),
      decision({ id: 'dec_2' }),
    ]
    expect(mergeAnswer(decisions, 'swarm-1')).toEqual({
      decision: decisions[1],
      answerId: 'approve',
    })
  })

  it('skips everything that cannot be answered now', () => {
    expect(mergeAnswer([decision({ run_id: 'other-run' })], 'swarm-1')).toBeNull()
    expect(mergeAnswer([decision({ state: 'answered' })], 'swarm-1')).toBeNull()
    expect(
      mergeAnswer(
        [decision({ answers: [{ id: 'a', label: 'Approve', requires_text: true }] })],
        'swarm-1',
      ),
    ).toBeNull()
    expect(
      mergeAnswer(
        [decision({ answers: [{ id: 'reject', label: 'Reject merge', requires_text: false }] })],
        'swarm-1',
      ),
    ).toBeNull()
    expect(
      mergeAnswer(
        [decision({ answers: [{ id: 'deny', label: 'Deny', requires_text: false }] })],
        'swarm-1',
      ),
    ).toBeNull()
    expect(
      mergeAnswer(
        [decision({ answers: [{ id: 'stop', label: 'Stop the swarm', requires_text: false }] })],
        'swarm-1',
      ),
    ).toBeNull()
    expect(mergeAnswer([], 'swarm-1')).toBeNull()
  })
})
