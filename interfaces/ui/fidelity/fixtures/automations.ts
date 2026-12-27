import type { Body, Scenario } from './index'

// T1904: the automations screen's state (v14 §11; FR-AUT-004..007;
// FR-X-018). Two automations — a shadow one switched on and a live one
// switched off — four templates, and one completed run with its cost.

type Automations = Body<'/automations'>
type Templates = Body<'/automation-templates'>
type Runs = Body<'/automations/{automation_id}/runs'>

const list: Automations = {
  items: [
    {
      id: 'aut_issue_triage',
      name: 'issues labelled kroker → triage picks the graph',
      trigger: { kind: 'tracker', tracker: 'github' },
      action: { kind: 'pipeline', pipeline: 'def_issue_triage' },
      run_as: 'kroker',
      budget_owner: 'usr_olga',
      mode: 'shadow',
      enabled: true,
      etag: '"issue-triage-3f9a1c7e5b2d4a68"',
    },
    {
      id: 'aut_retro_digest',
      name: 'Nightly retro digest',
      trigger: { kind: 'schedule', schedule: 'Every night' },
      action: { kind: 'pipeline', pipeline: 'def_retro_digest' },
      run_as: 'kroker',
      budget_owner: 'usr_tess',
      mode: 'live',
      enabled: false,
      etag: '"retro-digest-c91f4a7e3b5d8260"',
    },
  ],
  page: { next_cursor: null },
}

const templates: Templates = {
  items: [
    {
      name: 'Triage new Sentry issues',
      description:
        'Files each new Sentry issue, picks the triage graph and routes the decisions it opens.',
      trigger: { kind: 'tracker', tracker: 'sentry' },
    },
    {
      name: 'Nightly retro digest',
      description: 'Reads the day’s runs each night and writes the retro digest.',
      trigger: { kind: 'schedule', schedule: 'Every night' },
    },
    {
      name: 'Weekly benchmark sweep',
      description: 'Runs the shipped graphs against the benchmark suite every Monday.',
      trigger: { kind: 'schedule', schedule: 'Every Monday' },
    },
    {
      name: 'PR review',
      description: 'Reviews each opened pull request with the reviewer agent.',
      trigger: { kind: 'tracker', tracker: 'github' },
    },
  ],
  page: { next_cursor: null },
}

const runs: Runs = {
  items: [
    {
      id: 'run_01j9v7k2m3n4',
      project: { id: 'prj_billing', name: 'Billing', colour: 'var(--status-running)' },
      mode: 'chain',
      source: 'github',
      outcome: 'completed',
      external_reference: 'kroker/kroker#412',
      title: 'issues labelled kroker → triage picks the graph',
      where: [],
      graph_sha: null,
      graph_name: null,
      started_by: { id: 'kroker', kind: 'kroker' },
      started_at: '2026-12-06T02:00:00Z',
      ended_at: '2026-12-06T02:03:00Z',
      elapsed_s: 180.0,
      cost_usd: 0.42,
      budget_usd: 5,
      needs_me: false,
      waiting_on: null,
      rerun_of: null,
    },
  ],
  page: { next_cursor: null },
}

/** T1904 automations state: two rows, four templates, one run. */
export const automationsOk: Record<'ok', Scenario> = {
  ok: {
    'GET /automations': { status: 200, body: list },
    'GET /automation-templates': { status: 200, body: templates },
    'GET /automations/{automation_id}/runs': { status: 200, body: runs },
  },
}

// T2202: the consistency sweep's automationsOk state variants.
export const automationsOkEmpty: Scenario = {
  ...automationsOk.ok,
  'GET /automations': { status: 200, body: { items: [], page: { next_cursor: null } } },
}
export const automationsOkError: Scenario = {
  ...automationsOk.ok,
  'GET /automations': { status: 500, body: { detail: 'down for the sweep', title: 'internal' } },
}
