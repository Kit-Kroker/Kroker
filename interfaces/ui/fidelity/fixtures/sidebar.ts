import type { Body, Scenario } from './index'

type Run = Body<'/runs'>['items'][number]
type Thread = Body<'/chat/threads'>['items'][number]

const ANN = { id: 'usr_ann_01', kind: 'person' as const, display_name: 'Ann Martin' }

/** `minutes` before the harness's frozen clock. */
const ago = (minutes: number) =>
  new Date(Date.parse('2026-01-15T12:00:00Z') - minutes * 60_000).toISOString()

function run(id: string, needsMe: boolean): Run {
  return {
    id,
    project: { id: 'prj_billing_01', name: 'Billing', colour: '#4f7cff' },
    mode: 'chain',
    source: 'linear',
    outcome: 'running',
    external_reference: 'LIN-418',
    title: 'Retry Linear webhooks on a 5xx',
    where: [],
    graph_sha: null,
    graph_name: null,
    started_by: ANN,
    started_at: ago(180),
    ended_at: null,
    elapsed_s: 120.0,
    cost_usd: 0.1,
    budget_usd: null,
    needs_me: needsMe,
    waiting_on: null,
    rerun_of: null,
  }
}

function thread(id: string, runId: string | null, minutes: number): Thread {
  return {
    id,
    project_id: 'prj_billing_01',
    title: 'Rate-limit the public API',
    visibility: 'project',
    pinned: false,
    participants: [],
    run_id: runId,
    created_at: ago(minutes + 30),
    last_message_at: ago(minutes),
  }
}

/**
 * T1402 sidebar state: the tenant is Acme, one chat's run needs a human (a
 * `you` badge), and a second chat has no run at all (the plain-chat pip).
 */
export const sidebar: Scenario = {
  // The mock principal is a company owner so canCreateProject is true.
  'GET /me': {
    status: 200,
    body: {
      principal: ANN,
      projects: [
        {
          project: { id: 'prj_billing_01', name: 'Billing', colour: '#4f7cff' },
          description: 'Invoices, dunning and gateway',
          role: 'owner',
        },
        {
          project: { id: 'prj_search_01', name: 'Search', colour: '#e0a526' },
          description: 'Search over runs, chats and Brain',
          role: 'developer',
        },
      ],
      preferences: { theme: 'dark', pinned_threads: [] },
    },
  },
  'GET /company': {
    status: 200,
    body: { id: 'cmp_acme', name: 'Acme' },
  },
  'GET /runs': {
    status: 200,
    body: { items: [run('run_needs', true)], next_cursor: null },
  },
  'GET /agent-connections': {
    status: 200,
    body: {
      items: [
        {
          id: 'ses_bld_01',
          avatar: 'CC',
          client: 'claude_code',
          internal: false,
          on_behalf_of: 'usr_ann_01',
          project: { id: 'prj_billing_01', name: 'Billing' },
          created_at: ago(600),
          role: 'builder',
          model_family: 'claude',
          family_verified: false,
          tools: ['board.read'],
          state: 'live',
        },
        {
          id: 'ses_rev_01',
          avatar: 'CX',
          client: 'codex_cli',
          internal: false,
          on_behalf_of: 'usr_dana',
          project: { id: 'prj_search_01', name: 'Search' },
          created_at: ago(600),
          role: 'reviewer',
          model_family: 'glm',
          family_verified: false,
          tools: ['board.read'],
          state: 'live',
        },
      ],
      page: { next_cursor: null },
    },
  },
  'GET /chat/threads': {
    status: 200,
    body: {
      items: [thread('t_needs', 'run_needs', 30), thread('t_plain', null, 90)],
      page_info: { next_cursor: null },
    },
  },
}
