// One row of Brain → Recall (v14 §6.2; FR-BRN-020).
import type { components } from '../api/generated/data-plane/schema'
import { decodeClassB } from './classB'

type RecallEntry = components['schemas']['RecallEntry']

export function recallRow(entry: RecallEntry) {
  const what = [
    ...entry.documents,
    ...entry.gotchas.map((gotcha) => `gotcha “${decodeClassB(gotcha)}”`),
  ]
  return {
    run: entry.run,
    scope: entry.step ?? entry.session ?? 'not recorded',
    what: what.join(' · ') || 'nothing recalled',
    count: what.length === 1 ? '1 item' : `${what.length} items`,
  }
}
