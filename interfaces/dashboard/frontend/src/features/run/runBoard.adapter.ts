// The run's Board tab (v14 §5.2; FR-RUN-004): the wire's task as one card.
// The columns are the contract's five live statuses (FR-SWM-034), not the
// prototype's six. The wire carries only a `diverged` flag, never the
// authoritative status, so a card says that the two differ and no more.

import type { components } from '../../api/generated/data-plane/schema'
import { decodeClassB } from '../../shared/classB'

type Task = components['schemas']['Task']

export interface BoardColumn {
  key: Task['status']
  label: string
  /** The design system's status pip, `cmp-status-pip-<pip>`. */
  pip: string
}

export const BOARD_COLUMNS: readonly BoardColumn[] = [
  { key: 'open', label: 'Open', pip: 'pending' },
  { key: 'claimed', label: 'Claimed', pip: 'in_progress' },
  { key: 'evidence_posted', label: 'Evidence posted', pip: 'waiting' },
  { key: 'verified', label: 'Verified by Kroker', pip: 'done' },
  { key: 'rejected', label: 'Rejected by Kroker', pip: 'rejected' },
]

export interface CardView {
  title: string
  statusLine: string
  /** The claim in words; null when the task was never claimed. */
  meta: string | null
  diverged: boolean
}

function claimLine(claim: Task['claim']): string | null {
  if (!claim) return null
  return claim.released_at ? 'claim released' : `claimed by ${claim.claimer}`
}

export function cardView(task: Task): CardView {
  const live = `live ${task.status}`
  return {
    title: decodeClassB(task.title),
    statusLine: task.diverged ? `${live} · authoritative status differs` : live,
    meta: claimLine(task.claim),
    diverged: task.diverged,
  }
}
