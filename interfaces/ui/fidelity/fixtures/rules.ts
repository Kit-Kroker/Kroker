import type { Scenario } from './index'
import { home } from './home'

// T2201: the rules sweep's overlays. Every route keeps its own screen's
// fixture (they share endpoint keys, so they cannot be merged); these add the
// state one rule needs on top of it.

type Body = Record<string, unknown>

const bodyOf = (scenario: Scenario, key: keyof Scenario): Body => {
  const entry = scenario[key] as { body?: unknown } | undefined
  return JSON.parse(JSON.stringify(entry?.body ?? {})) as Body
}

export const asAgent = (base: Scenario): Scenario => ({
  ...base,
  'GET /me': {
    status: 200,
    body: {
      principal: { id: 'ses_sweep', kind: 'agent_session', display_name: 'sweep' },
      projects: [
        {
          project: { id: 'prj_billing_01', name: 'Billing', colour: '#4f7cff' },
          description: 'Billing',
          role: 'owner',
        },
      ],
      preferences: { theme: 'dark', pinned_threads: [] },
    },
  },
})

export const asCommunity = (base: Scenario): Scenario => ({
  ...base,
  'GET /capabilities': {
    status: 200,
    body: { edition: 'community', features: {}, limits: {}, licence: null },
  },
})

/** GET /runs answers these runs, so the shell knows their mode. */
export function withKnownRuns(base: Scenario, runs: Body[]): Scenario {
  const template = (bodyOf(home.ok, 'GET /runs').items as Body[])[0]
  return {
    ...base,
    'GET /runs': {
      status: 200,
      body: { items: runs.map((run) => ({ ...template, ...run })), next_cursor: null },
    },
  }
}

/** A run of an unknown mode that ended in an unknown outcome. */
export const withRunsAndUnknowns = (base: Scenario): Scenario =>
  withKnownRuns(base, [
    {
      id: 'run_mesh_01',
      title: 'Mesh the fallback routes',
      mode: 'mesh',
      outcome: 'paused_by_policy',
      needs_me: false,
      waiting_on: null,
    },
    {
      id: 'run_other_01',
      title: 'Waiting on a colleague',
      mode: 'chain',
      outcome: 'running',
      needs_me: false,
      waiting_on: 'Tess',
    },
  ])
