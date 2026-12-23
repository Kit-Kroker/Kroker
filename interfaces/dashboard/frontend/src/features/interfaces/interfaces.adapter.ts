// The Interfaces screen's matrix, from the harness catalog (v14 §5.4; FR-HRN-001).
import type { MatrixCell } from '@kroker/ui/components/check_matrix/CheckMatrix.vue'
import type { components } from '../../api/generated/control-plane/schema'

type Harness = components['schemas']['Harness']

const COLUMNS = [
  { key: 'layers', name: 'Rule layers', ref: 'FR-HRN-001' },
  { key: 'access', name: 'Limits access', ref: 'FR-HRN-001' },
  { key: 'asks', name: 'Asks a person', ref: 'FR-HRN-001' },
  { key: 'session', name: 'Session visible', ref: 'FR-HRN-001' },
  { key: 'cost', name: 'Counts cost', ref: 'FR-HRN-001' },
  { key: 'install', name: 'Installed', ref: 'adapter · benchmark case' },
]

const control = (on: boolean): MatrixCell => ({ state: on ? 'yes' : 'no', text: on ? 'yes' : 'no' })

function install(status: string): MatrixCell {
  if (status === 'installed') return { state: 'yes', text: status }
  if (status === 'registry') return { state: 'not_measured', text: status }
  return { state: 'no', text: status }
}

export function matrixFrom(harnesses: Harness[]) {
  return {
    columns: COLUMNS,
    rows: harnesses.map((h) => ({
      harness: h.name,
      sub: `${h.detail.version} · ${h.detail.pinned ? 'pinned' : 'not pinned'}`,
      planned: h.status === 'registry',
      cells: [
        {
          state: h.limits_access ? 'yes' : 'no',
          text: h.detail.rule_layers.join(' + ') || 'none',
        } satisfies MatrixCell,
        control(h.limits_access),
        control(h.asks_a_person),
        control(h.session_visible),
        control(h.counts_cost),
        install(h.status),
      ],
    })),
    // A status that is neither is the refusal itself (FR-HRN-002).
    facts: harnesses
      .filter((h) => h.status !== 'installed' && h.status !== 'registry')
      .map((h) => ({ who: h.name, severity: 'error' as const, text: h.status })),
  }
}
