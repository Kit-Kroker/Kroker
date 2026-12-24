import type { Body, Scenario } from './index'

// T2107: the lab tabs' state (v14 §17.2-17.6; FR-LAB-011..014). The five
// islands over the registry rows, the three case sets, the published rules,
// and the six health tiles with a rising cost.

type Experiments =
  import('../../../dashboard/frontend/src/api/generated/data-plane/schema').components['schemas']['ExperimentList']
type Islands =
  import('../../../dashboard/frontend/src/api/generated/data-plane/schema').components['schemas']['IslandList']
type CaseSets =
  import('../../../dashboard/frontend/src/api/generated/data-plane/schema').components['schemas']['CaseSetList']
type LabRules =
  import('../../../dashboard/frontend/src/api/generated/data-plane/schema').components['schemas']['LabRules']
type Health =
  import('../../../dashboard/frontend/src/api/generated/data-plane/schema').components['schemas']['LabHealth']
type People = Body<'/people'>

const experiments: Experiments = {
  items: [
    {
      id: 'exp_a',
      change: 'x-1 - root idea',
      island: 'review',
      author: 'usr_tess_01',
      status: 'ranked',
      validation: 0.5,
      hidden: null,
      gap: null,
      flag_count: 0,
    },
    {
      id: 'exp_b',
      change: 'x-2 - child of root',
      island: 'build',
      author: 'usr_tess_01',
      status: 'built',
      validation: 0.6,
      hidden: null,
      gap: null,
      flag_count: 0,
      parent: 'exp_a',
    },
    {
      id: 'exp_c',
      change: 'x-3 - grandchild',
      island: 'build',
      author: 'ses_builder_01',
      status: 'gated',
      hidden: null,
      gap: null,
      flag_count: 0,
      parent: 'exp_b',
    },
    {
      id: 'exp_flag',
      change: 'x-7 - flagged one',
      island: 'design',
      author: 'usr_tess_01',
      status: 'flagged',
      hidden: null,
      gap: null,
      flag_count: 1,
    },
  ],
  page: { next_cursor: null },
}

const islands: Islands = {
  items: [
    {
      name: 'review',
      experiments: [{ id: 'exp_a', change: 'x-1 - root idea', island: 'review' }],
    },
    { name: 'planning', experiments: [] },
    {
      name: 'build',
      experiments: [
        { id: 'exp_c', change: 'x-3 - grandchild', island: 'build' },
        { id: 'exp_b', change: 'x-2 - child of root', island: 'build' },
      ],
    },
    { name: 'research', experiments: [] },
    {
      name: 'design',
      experiments: [
        { id: 'exp_flag', change: 'x-7 - flagged one', island: 'design', lineage: 'not a parent' },
      ],
    },
  ],
  page: { next_cursor: null },
}

const caseSets: CaseSets = {
  items: [
    { id: 'cs_hidden', tier: 'hidden', hidden_count: 18, hidden_refreshed_on: '2026-01-10' },
    {
      id: 'cs_validation',
      tier: 'validation',
      bucket: 'lab-validation-bucket',
      metadata: { cases: '24' },
    },
    { id: 'cs_dev', tier: 'dev', bucket: 'lab-dev-bucket', metadata: { cases: '40' } },
  ],
  page: { next_cursor: null },
}

const rules: LabRules = {
  version: 3,
  document: {
    'rule.1': 'The hidden set never leaves the system zone.',
    'rule.2': 'The gates run before any validation run.',
    'rule.3': 'Flagged experiments are never parents.',
    'rule.4': 'No self-review, comparison or audit.',
    'rule.5': 'Reviewer and auditor run on another model family.',
    'rule.6': 'Validation runs spend quota only after the gates pass.',
    'rule.7': 'At most three finalists per island a day.',
    'rule.8': 'The DRI approves daily; only the hidden score publishes.',
  },
  published_at: '2026-01-10T10:00:00Z',
}

const day = (date: string, value: number | null | 'hidden') => ({ date, value })

const health: Health = {
  as_of: '2026-01-15T12:00:00Z',
  tiles: [
    { key: 'hidden_score', series: [day('2026-01-08', 0.55), day('2026-01-09', 0.61)] },
    { key: 'gap', series: [day('2026-01-08', 0.07), day('2026-01-09', 0.06)] },
    { key: 'gate_refusals', series: [day('2026-01-08', 2), day('2026-01-09', 5)] },
    { key: 'flagged_share', series: [day('2026-01-08', 0.11), day('2026-01-09', 0.09)] },
    { key: 'cost_per_point', series: [day('2026-01-08', 18.2), day('2026-01-09', 21.4)] },
    { key: 'island_diversity', series: [] },
  ],
}

const people: People = {
  items: [
    {
      id: 'usr_tess_01',
      email: 'tess@kroker.io',
      display_name: 'Tess',
      title: 'DRI',
      projects: [],
    },
  ],
  next_cursor: null,
}

/** T2107 lab-tabs state: islands, case sets, rules and health. */
export const labTabs: Record<'ok', Scenario> = {
  ok: {
    'GET /lab/experiments': { status: 200, body: experiments },
    'GET /lab/islands': { status: 200, body: islands },
    'GET /lab/case-sets': { status: 200, body: caseSets },
    'GET /lab/rules': { status: 200, body: rules },
    'GET /lab/health': { status: 200, body: health },
    'GET /lab/finalists': {
      status: 200,
      body: {
        items: [
          {
            experiment: { id: 'exp_x118', change: 'x-118 - cut the prompt', island: 'build' },
            validation: 0.62,
            approval: 'approved',
          },
        ],
        page: { next_cursor: null },
      },
    },
    'GET /people': { status: 200, body: people },
  },
}
