import type { Body, Scenario } from './index'

// T1902: the Compare and Interfaces screens' states (v14 §5.4; FR-FAC-021,
// FR-HRN-001, FR-X-018). One compare read — two arms scored 0.87/0.81 and
// two rework edges — a four-harness catalog (installed, unpinned, registry,
// refused) and two graph interfaces.

type Compare = Body<'/compare'>
type HarnessList = Body<'/harnesses'>
type Interfaces = Body<'/interfaces'>

const compareRead: Compare = {
  arms: [
    { graph: 'standard', version: 'ver_1c4b9e0a2d7f53a6' },
    { graph: 'standard', version: 'draft' },
  ],
  weights: { quality: 0.6, cost: 0.2, speed: 0.2 },
  composite: { ver_1c4b9e0a2d7f53a6: 0.87, draft: 0.81 },
  rework_heatmap: [
    { from: 'plan', to: 'plan-check', reworks: 2 },
    { from: 'architecture', to: 'plan', reworks: 1 },
  ],
}

const harnessItem = (over: {
  id: string
  name: string
  version: string
  pinned: boolean
  rule_layers: string[]
  limits_access: boolean
  asks_a_person: boolean
  session_visible: boolean
  counts_cost: boolean
  status: string
}): HarnessList['items'][number] => ({
  id: over.id,
  name: over.name,
  detail: { version: over.version, pinned: over.pinned, rule_layers: over.rule_layers },
  limits_access: over.limits_access,
  asks_a_person: over.asks_a_person,
  session_visible: over.session_visible,
  counts_cost: over.counts_cost,
  status: over.status,
  used_by: [],
  benchmark: { adapter: true, verified_case: true },
})

const harnesses: HarnessList = {
  items: [
    harnessItem({
      id: 'har_claude',
      name: 'Claude Code',
      version: '2.1.218',
      pinned: true,
      rule_layers: ['native rules', 'hook rules'],
      limits_access: true,
      asks_a_person: true,
      session_visible: true,
      counts_cost: true,
      status: 'installed',
    }),
    harnessItem({
      id: 'har_opencode',
      name: 'OpenCode',
      version: '0.6.2',
      pinned: false,
      rule_layers: [],
      limits_access: false,
      asks_a_person: true,
      session_visible: true,
      counts_cost: true,
      status: 'installed',
    }),
    harnessItem({
      id: 'har_pyai',
      name: 'pyai',
      version: '0.3.0',
      pinned: false,
      rule_layers: ['native rules'],
      limits_access: true,
      asks_a_person: true,
      session_visible: true,
      counts_cost: true,
      status: 'registry',
    }),
    harnessItem({
      id: 'har_cursor',
      name: 'Cursor',
      version: '0.48.5',
      pinned: false,
      rule_layers: ['no access rules'],
      limits_access: false,
      asks_a_person: false,
      session_visible: true,
      counts_cost: false,
      status: 'Refused under strict containment',
    }),
  ],
  next_cursor: null,
}

const interfaces: Interfaces = {
  interfaces: [
    { name: 'graph-events', kind: 'websocket' },
    { name: 'case-files', kind: 'rest' },
  ],
  superseded_by: 'harnesses',
}

/** T1902 compare/interfaces states: one ok state per screen. */
export const compareScreens: Record<'ok', Scenario> = {
  ok: {
    'GET /compare': { status: 200, body: compareRead },
    'GET /harnesses': { status: 200, body: harnesses },
    'GET /interfaces': { status: 200, body: interfaces },
  },
}

// T2202: the consistency sweep's compareScreens state variants.
export const compareScreensError: Scenario = {
  ...compareScreens.ok,
  'GET /compare': { status: 500, body: { detail: 'down for the sweep', title: 'internal' } },
}
