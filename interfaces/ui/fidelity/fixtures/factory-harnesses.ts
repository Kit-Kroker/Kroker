import type { Body, Scenario } from './index'

// T2104: the harnesses tab's state (v14 §9; FR-HRN-001..003). Two installed
// harnesses, one refused under strict containment, and two registry entries
// left to install.

type Harnesses = Body<'/harnesses'>

const harnesses: Harnesses = {
  items: [
    {
      id: 'hrn_claude',
      name: 'Claude Code',
      detail: { version: '2.1.218', pinned: true, rule_layers: ['native rules', 'hook rules'] },
      limits_access: true,
      asks_a_person: true,
      session_visible: true,
      counts_cost: true,
      status: 'installed',
      used_by: ['agt_1'],
      benchmark: { adapter: true, verified_case: true },
    },
    {
      id: 'hrn_opencode',
      name: 'OpenCode',
      detail: { version: '1.18.4', pinned: false, rule_layers: ['native rules'] },
      limits_access: false,
      asks_a_person: false,
      session_visible: true,
      counts_cost: true,
      status: 'installed',
      used_by: ['agt_2', 'agt_3', 'agt_4'],
      benchmark: { adapter: true, verified_case: true },
    },
    {
      id: 'hrn_cursor',
      name: 'Cursor',
      detail: { version: '0.5.1', pinned: false, rule_layers: [] },
      limits_access: false,
      asks_a_person: false,
      session_visible: true,
      counts_cost: false,
      status: 'Refused under strict containment',
      used_by: [],
      benchmark: { adapter: true, verified_case: true },
    },
    {
      id: 'hrn_codex',
      name: 'Codex CLI',
      detail: { version: '1.0.0', pinned: false, rule_layers: [] },
      limits_access: true,
      asks_a_person: true,
      session_visible: true,
      counts_cost: true,
      status: 'registry',
      used_by: [],
      benchmark: { adapter: false, verified_case: false },
    },
    {
      id: 'hrn_gemini',
      name: 'Gemini CLI',
      detail: { version: '0.9.0', pinned: false, rule_layers: [] },
      limits_access: true,
      asks_a_person: true,
      session_visible: true,
      counts_cost: false,
      status: 'registry',
      used_by: [],
      benchmark: { adapter: false, verified_case: false },
    },
  ],
  next_cursor: null,
}

/** T2104 factory-harnesses state: installed, refused and the registry. */
export const factoryHarnesses: Record<'ok', Scenario> = {
  ok: {
    'GET /harnesses': { status: 200, body: harnesses },
  },
}

// T2202: the consistency sweep's factoryHarnesses state variants.
export const factoryHarnessesEmpty: Scenario = {
  ...factoryHarnesses.ok,
  'GET /harnesses': { status: 200, body: { items: [], next_cursor: null } },
}
export const factoryHarnessesError: Scenario = {
  ...factoryHarnesses.ok,
  'GET /harnesses': { status: 500, body: { detail: 'down for the sweep', title: 'internal' } },
}
