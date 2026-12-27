import type { Body, Scenario } from './index'

// T2106: the lab's registry state (v14 §17, §17.1; FR-LAB-001, 002, 010).
// Four experiments — a flagged finalist with a high gap, its clean parent, a
// scored one and a bare proposal — plus two finalists, one waiting on the
// DRI. The reads are the data plane's; the LabView frame also reads people.

type Experiments =
  import('../../../dashboard/frontend/src/api/generated/data-plane/schema').components['schemas']['ExperimentList']
type Experiment =
  import('../../../dashboard/frontend/src/api/generated/data-plane/schema').components['schemas']['Experiment']
type Finalists =
  import('../../../dashboard/frontend/src/api/generated/data-plane/schema').components['schemas']['FinalistList']
type People = Body<'/people'>

const exp = (over: Record<string, unknown> & { id: string; change: string }) => ({
  island: 'build',
  author: 'usr_tess_01',
  status: 'scored',
  hidden: null,
  gap: null,
  flag_count: 0,
  ...over,
})

const experiments: Experiments = {
  items: [
    exp({
      id: 'exp_x121',
      change: 'x-121 - retrieve the gate checklist',
      island: 'review',
      status: 'finalist',
      validation: 0.7,
      hidden: 0.58,
      gap: 0.12,
      cost: 0.42,
      latency_ms: 840,
      code_size: 31,
      parent: 'exp_x118',
      author: 'ses_builder_01',
      flag_count: 1,
    }),
    exp({
      id: 'exp_x118',
      change: 'x-118 - cut the prompt to two sentences',
      island: 'build',
      status: 'finalist',
      validation: 0.62,
      hidden: 0.55,
      gap: 0.07,
      cost: 0.21,
      latency_ms: 1800,
      code_size: 42,
    }),
    exp({
      id: 'exp_x999',
      change: 'x-999 - tighten the replay loop',
      island: 'build',
      status: 'scored',
      validation: 0.92,
      hidden: 0.78,
      gap: 0.14,
      cost: 0.35,
      latency_ms: 920,
      code_size: 28,
      parent: 'exp_x118',
      author: 'kroker',
    }),
    exp({
      id: 'exp_prop',
      change: 'x-201 - propose a faster summariser',
      island: 'research',
      status: 'proposed',
      parent: 'exp_x118',
    }),
  ] as Experiments['items'],
  page: { next_cursor: null },
}

const experimentFor = (id: string): Experiment => {
  const row = experiments.items.find((r) => r.id === id) ?? experiments.items[0]
  return {
    ...(row as Experiment),
    hypothesis_ref: id === 'exp_x999' ? '' : `hypotheses/${row.change.split(' - ')[0]}.md`,
    eligible_as_parent: row.flag_count === 0,
    flags:
      row.flag_count > 0
        ? [
            {
              id: 'flag_1',
              source: 'heuristic',
              kind: 'flagged',
              detail: 'Gap above 0.08 on the validation set',
            },
          ]
        : [],
    transitions: [
      {
        seq: 1,
        from_state: 'proposed',
        to_state: 'ranked',
        writer: row.author,
        at: '2026-01-12T09:00:00Z',
      },
      {
        seq: 2,
        from_state: 'ranked',
        to_state: 'built',
        writer: 'sys_tournament',
        at: '2026-01-13T09:00:00Z',
      },
      {
        seq: 3,
        from_state: 'built',
        to_state: 'gated',
        writer: 'sys_gates',
        at: '2026-01-13T11:00:00Z',
      },
      {
        seq: 4,
        from_state: 'gated',
        to_state: 'evaluated',
        writer: 'sys_evaluator',
        at: '2026-01-14T09:00:00Z',
      },
      {
        seq: 5,
        from_state: 'evaluated',
        to_state: row.status,
        writer: 'sys_lab',
        at: '2026-01-15T09:00:00Z',
      },
    ],
  } as Experiment
}

const finalists: Finalists = {
  items: [
    {
      experiment: {
        id: 'exp_x118',
        change: 'x-118 - cut the prompt to two sentences',
        island: 'build',
      },
      validation: 0.62,
      approval: 'approved',
    },
    {
      experiment: {
        id: 'exp_x121',
        change: 'x-121 - retrieve the gate checklist',
        island: 'review',
      },
      validation: 0.7,
    },
  ],
  page: { next_cursor: null },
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

/** T2106 lab-experiments state: the registry, the detail reads, finalists. */
export const labExperiments: Record<'ok', Scenario> = {
  ok: {
    'GET /lab/experiments': { status: 200, body: experiments },
    'GET /lab/experiments/{experiment_id}': {
      status: 200,
      body: experimentFor('exp_x121'),
    },
    'GET /lab/finalists': { status: 200, body: finalists },
    'GET /people': { status: 200, body: people },
  },
}

// T2202: the consistency sweep's labExperiments state variants.
export const labExperimentsEmpty: Scenario = {
  ...labExperiments.ok,
  'GET /lab/experiments': { status: 200, body: { items: [], page: { next_cursor: null } } },
}
export const labExperimentsError: Scenario = {
  ...labExperiments.ok,
  'GET /lab/experiments': {
    status: 500,
    body: { detail: 'down for the sweep', title: 'internal' },
  },
}
