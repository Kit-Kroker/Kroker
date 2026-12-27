// How a served harness reads in the Harnesses tab (v14 §9).
import type { components } from '../../api/generated/control-plane/schema'

type Harness = components['schemas']['Harness']

export interface StatusView {
  text: string
  tone: 'ready' | 'refused' | 'other'
}

export function detailLine(harness: Harness): string {
  const { version, pinned, rule_layers: layers } = harness.detail
  return ['Harness', `${version} ${pinned ? 'pinned' : 'not pinned'}`, layers.join(' + ')]
    .filter(Boolean)
    .join(' · ')
}

/** The rows of the table: everything installed or refused, installed first. */
export function listed(items: Harness[]): Harness[] {
  const rows = items.filter((h) => h.status !== 'registry')
  return [
    ...rows.filter((h) => h.status === 'installed'),
    ...rows.filter((h) => h.status !== 'installed'),
  ]
}

export const registry = (items: Harness[]): Harness[] =>
  items.filter((h) => h.status === 'registry')

export function statusView(status: string): StatusView {
  if (status === 'installed') return { text: 'Ready', tone: 'ready' }
  return { text: status, tone: /refused/i.test(status) ? 'refused' : 'other' }
}

export const usedBy = (ids: string[]): string => (ids.length ? String(ids.length) : '—')
