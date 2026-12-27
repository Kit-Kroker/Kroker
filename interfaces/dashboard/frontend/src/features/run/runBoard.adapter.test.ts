import { describe, expect, it } from 'vitest'
import type { components as DataPlane } from '../../api/generated/data-plane/schema'
import { BOARD_COLUMNS, cardView } from './runBoard.adapter'

// T1804 RED: the board adapter (v14 §5.2; FR-RUN-004). Pure: BOARD_COLUMNS
// is the contract's five live statuses in order with their pips; cardView
// turns a wire task into its status line, meta line and divergence flag.

type Task = DataPlane['schemas']['Task']

const task = (overrides: Partial<Task> & { id: string }): Task =>
  ({
    title: `Do ${overrides.id}`,
    status: 'open',
    claim: null,
    diverged: false,
    ...overrides,
  }) as Task

describe('runBoard.adapter', () => {
  it('the columns are the contract’s five live statuses in order, with pips', () => {
    expect(BOARD_COLUMNS.map((c) => c.key)).toEqual([
      'open',
      'claimed',
      'evidence_posted',
      'verified',
      'rejected',
    ])
    expect(BOARD_COLUMNS.map((c) => c.label)).toEqual([
      'Open',
      'Claimed',
      'Evidence posted',
      'Verified by Kroker',
      'Rejected by Kroker',
    ])
    expect(BOARD_COLUMNS.map((c) => c.pip)).toEqual([
      'pending',
      'in_progress',
      'waiting',
      'done',
      'rejected',
    ])
  })

  it('a plain task reads its live status and no meta without a claim', () => {
    const view = cardView(task({ id: 'T-05', status: 'open' }))
    expect(view.statusLine).toBe('live open')
    expect(view.meta).toBeNull()
    expect(view.diverged).toBe(false)
  })

  it('a diverged task names the authoritative difference in its status line', () => {
    const view = cardView(task({ id: 'T-06', status: 'claimed', diverged: true }))
    expect(view.statusLine).toBe('live claimed · authoritative status differs')
    expect(view.diverged).toBe(true)
  })

  it('the meta line reads the claim while it stands and its release after', () => {
    const claimed = cardView(
      task({
        id: 'T-04',
        status: 'claimed',
        claim: {
          id: 'clm_1',
          claimer: 'ses_live_01',
          fencing_value: 1,
          lease_expires_at: '2026-01-15T20:00:00Z',
          released_at: null,
        },
      }),
    )
    expect(claimed.meta).toBe('claimed by ses_live_01')

    const released = cardView(
      task({
        id: 'T-08',
        status: 'claimed',
        claim: {
          id: 'clm_2',
          claimer: 'ses_live_01',
          fencing_value: 1,
          lease_expires_at: '2026-01-15T20:00:00Z',
          released_at: '2026-01-15T10:00:00Z',
        },
      }),
    )
    expect(released.meta).toBe('claim released')
  })
})
