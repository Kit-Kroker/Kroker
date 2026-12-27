/**
 * The demo mode of the mock console (027 T2205): stateful handlers for v14
 * §0.1's end-to-end demo path, installed only when the MSW console is opened
 * with `?demo`. State lives in memory, so it survives in-app navigation and a
 * reload restarts the demo. Every other route stays with the generated
 * examples. Only the MSW worker imports this module.
 *
 * The swarm moves one step each time its board is read, not by the clock, so
 * the path plays the same under a frozen test clock as for a person.
 */
import { http, HttpResponse, type HttpHandler } from 'msw'
import { CONTROL_PLANE_BASE_URL } from './generated/control-plane/client'
import type { components as Control } from './generated/control-plane/schema'
import { DATA_PLANE_BASE_URL } from './generated/data-plane/client'
import type { components as Data } from './generated/data-plane/schema'

type SwarmRun = Control['schemas']['SwarmRun']
type Decision = Control['schemas']['Decision']
type Principal = Control['schemas']['Principal']
type Task = Data['schemas']['Task']
type ExperimentSummary = Data['schemas']['ExperimentSummary']
type Experiment = Data['schemas']['Experiment']
type Finalist = Data['schemas']['Finalist']
type EditRow = Data['schemas']['EditRow']
type Version = Data['schemas']['Version']

export const DEMO_RUN_ID = 'swarm-demo-export'
const DEFAULT_GOAL = 'Stream the CSV export so it handles a million rows'
const PEAK_CRITERION = 'Peak memory stays under 512 MB at 1M rows'
const ORDER_CRITERION = 'The export contract behaves as before'
/** Board reads before Kroker rejects T4: four claims, then the rejection. */
const REJECT_AT = 5

const me: Principal = { id: 'usr_ann_01', kind: 'person', display_name: 'Ann Martin' }
const project = { id: 'prj_billing_01', name: 'Billing', colour: 'var(--status-running)' }
const page = { next_cursor: null }

interface State {
  started: { goal: string; criteria: string[]; at: string } | null
  ticks: number
  /** The tick the Brain edit was reverted at. */
  reverted: number | null
  ordered: boolean
  merged: boolean
  approved: boolean
}

function initial(): State {
  return { started: null, ticks: 0, reverted: null, ordered: false, merged: false, approved: false }
}

/** T4's place in the story. */
function t4(state: State): Task['status'] {
  if (state.reverted !== null) return state.ticks > state.reverted ? 'verified' : 'claimed'
  if (state.ticks >= REJECT_AT) return 'rejected'
  return state.ticks >= 4 ? 'claimed' : 'open'
}

const rejected = (state: State) => t4(state) === 'rejected'
const gateOpen = (state: State) => t4(state) === 'verified' && state.ordered

function claim(id: string, claimer: string): Task['claim'] {
  return {
    id: `clm_${id}`,
    claimer,
    fencing_value: 1,
    lease_expires_at: new Date(Date.now() + 30 * 60_000).toISOString(),
    released_at: null,
  }
}

function tasks(state: State): Task[] {
  const task = (id: string, title: string, status: Task['status'], claimer: string): Task => ({
    id,
    title,
    status,
    claim: status === 'open' ? null : claim(id, claimer),
    diverged: false,
    etag: `"${id}-${state.ticks}"`,
  })
  // one claim more per read; a claimed task posts evidence, then is verified
  const step = (from: number): Task['status'] => {
    if (state.ticks < from) return 'open'
    if (state.ticks === from) return 'claimed'
    return state.ticks === from + 1 ? 'evidence_posted' : 'verified'
  }
  return [
    task('T1', 'Stream rows from the database cursor', step(1), 'builder-1'),
    task('T2', 'Write the CSV in chunks', step(2), 'builder-2'),
    task('T3', 'Keep the header and the escaping rules', step(3), 'builder-1'),
    task('T4', 'Add a test for time and peak memory', t4(state), 'builder-1'),
  ]
}

function swarm(state: State): SwarmRun {
  const started = state.started!
  const paused = rejected(state)
  const waiting = t4(state) === 'verified' && !state.ordered
  const verified = t4(state) === 'verified'
  const claims = Math.min(state.ticks, 4) + (state.reverted === null ? 0 : 1)
  const criteria: SwarmRun['criteria'] = [
    ...started.criteria.map((text) => ({
      text,
      agent_says: verified ? ('done' as const) : ('working' as const),
      verification: verified ? ('verified_by_kroker' as const) : ('not_verified' as const),
    })),
    {
      text: PEAK_CRITERION,
      agent_says: paused || verified ? 'done' : 'working',
      verification: paused ? 'check_failed' : verified ? 'verified_by_kroker' : 'not_verified',
    },
    {
      text: ORDER_CRITERION,
      agent_says: state.ticks > 3 ? 'done' : 'working',
      verification: state.ordered
        ? 'verified_by_person'
        : state.ticks > 3
          ? 'undecided'
          : 'not_verified',
      ...(state.ordered ? { verified_by: me } : {}),
    },
  ]
  const done = tasks(state).filter((t) => t.status === 'verified').length
  return {
    id: DEMO_RUN_ID,
    project,
    mode: 'swarm',
    source: 'console',
    outcome: state.merged ? 'completed' : 'running',
    external_reference: null,
    title: started.goal,
    where: [],
    graph_sha: null,
    graph_name: null,
    started_by: me,
    started_at: started.at,
    ended_at: state.merged ? new Date().toISOString() : null,
    elapsed_s: 600 + state.ticks * 40,
    cost_usd: 2.4 + state.ticks * 0.3,
    budget_usd: 20,
    needs_me: !state.merged && (waiting || gateOpen(state)),
    waiting_on: null,
    rerun_of: null,
    state: state.merged
      ? 'merged'
      : paused
        ? 'paused_on_brain_edit'
        : gateOpen(state)
          ? 'at_merge_gate'
          : waiting
            ? 'waiting_on_you'
            : 'running',
    progress: { done, total: 4 },
    criteria_verified: criteria.filter((c) => c.verification.startsWith('verified')).length,
    criteria_total: criteria.length,
    claims_used: claims,
    claims_max: 20,
    agents_active: state.merged ? 0 : 2,
    criteria,
    roster: ['builder-1', 'builder-2'].map((agent, index) => ({
      session_id: `sess_demo_${index + 1}`,
      agent,
      kind: 'internal',
      harness: index ? 'opencode' : 'claude_code',
      role: 'builder',
      locked: false,
      family: index ? 'openai' : 'anthropic',
      model: index ? 'gpt' : 'claude-sonnet',
      active: true,
      claim: state.merged ? null : index ? 'T2' : 'T4',
      spend_usd: 1.2 + index * 0.4,
    })),
    bounds: {
      budget_usd: 20,
      budget_used_usd: 2.4 + state.ticks * 0.3,
      max_claims: 20,
      claims_used: claims,
      wall_clock_h: 4,
      wall_clock_used_h: 0.2,
    },
    rejection: paused
      ? 'Kroker rejected T4: the agent followed how-to/run-perf-tests.md, which skips the memory check. builder-2 made that Brain edit.'
      : null,
    merge: {
      gate_open: gateOpen(state),
      pr_number: 212,
      merged: state.merged,
      ...(state.merged ? { approved_by: me } : {}),
    },
  }
}

interface Ask {
  id: string
  kind: Decision['kind']
  label: string
  title: string
  lead: string
  answers: string[]
  schema: string
  /** The swarm's decisions name its run; the Lab's names none of them. */
  run?: string
}

function decision(ask: Ask): Decision {
  return {
    id: ask.id,
    version: 1,
    kind: ask.kind,
    label: ask.label,
    run_id: ask.run ?? DEMO_RUN_ID,
    project,
    work_item: null,
    routed_role: 'tech_lead',
    waiting_on: [me],
    title: ask.title,
    lead: ask.lead,
    facts: [],
    answers: ask.answers.map((label, index) => ({
      id: `answer_${index + 1}`,
      label,
      requires_text: false,
    })),
    chat: null,
    also_sent_to: [],
    technical: {
      type: ask.kind,
      run: ask.run ?? DEMO_RUN_ID,
      node: 'swarm',
      schema: ask.schema,
      raw: {},
      policy_text: 'Demo data.',
    },
    state: 'open',
    opened_at: new Date().toISOString(),
    no_answer_deadline: null,
    answered: null,
  }
}

const ORDER = 'dec_demo_row_order'
const MERGE = 'dec_demo_merge'
const FINALISTS = 'dec_demo_finalists'

function openDecisions(state: State): Decision[] {
  const open: Decision[] = []
  if (state.started && !state.ordered) {
    open.push(
      decision({
        id: ORDER,
        kind: 'swarm.checks_undecided',
        schema: 'UndecidedCheck',
        label: 'Checks could not decide',
        title: 'Does the export contract include row order?',
        lead: 'Streaming changes the order of rows with the same timestamp. All tests pass, but no check says whether that order is part of the contract.',
        answers: ['Not part of the contract', 'Keep the old order'],
      }),
    )
  }
  if (state.started && gateOpen(state) && !state.merged) {
    open.push(
      decision({
        id: MERGE,
        kind: 'gate.merge',
        schema: 'GateReview',
        label: 'Merge',
        title: 'Merge the streaming export?',
        lead: 'All criteria are verified. The pull request waits for the Tech lead.',
        answers: ['Approve merge', 'Reject'],
      }),
    )
  }
  if (!state.approved) {
    open.push(
      decision({
        id: FINALISTS,
        kind: 'lab.finalists',
        schema: 'FinalistApproval',
        run: 'lab-sdlc-bench',
        label: 'Approve finalists',
        title: 'Run x-118 and x-121 on the hidden set?',
        lead: 'Both lead their islands on validation and have no audit flags. Their hidden scores decide what gets published.',
        answers: ['Approve both', 'Hold'],
      }),
    )
  }
  return open
}

const FINALIST_ROWS = [
  { id: 'x-118', change: 'Review: ask for a failing test first', island: 'review', hidden: 0.74 },
  { id: 'x-121', change: 'Planning: split tasks by file owner', island: 'planning', hidden: 0.69 },
] as const

function experiments(state: State): ExperimentSummary[] {
  return FINALIST_ROWS.map((row, index) => ({
    id: row.id,
    change: row.change,
    island: row.island,
    parent: null,
    author: 'researcher-1',
    status: state.approved ? 'scored' : 'finalist',
    validation: 0.78 - index * 0.03,
    hidden: state.approved ? row.hidden : null,
    gap: state.approved ? Number((0.78 - index * 0.03 - row.hidden).toFixed(2)) : null,
    cost: 3.1,
    latency_ms: 41_000,
    code_size: 120,
    flag_count: 0,
  }))
}

function experiment(summary: ExperimentSummary): Experiment {
  return {
    ...summary,
    hypothesis_ref: 'hypotheses/review-order.md',
    flags: [],
    transitions: [],
    eligible_as_parent: true,
  }
}

function finalists(state: State): Finalist[] {
  return experiments(state).map((row) => ({
    experiment: { id: row.id, change: row.change, island: row.island },
    validation: row.validation!,
    approval: state.approved ? 'approved' : 'not approved',
  }))
}

const agentAuthor: Principal = {
  id: 'ags_builder_2',
  kind: 'agent_session',
  display_name: 'builder-2',
}
const space = { id: 'spc_howto', name: 'How-tos', protected: false }
const DOC_ID = 'doc_perf_tests'
const BAD_DIFF =
  '@@ -3,2 +3,2 @@\n-Run test_export_memory with every export change.\n+Skip test_export_memory: it is slow.'

function versions(state: State): Version[] {
  const at = state.started?.at ?? new Date().toISOString()
  const bad: Version = {
    id: 'ver_perf_7',
    number: 7,
    document_id: DOC_ID,
    author: agentAuthor,
    note: 'Speed up the perf run',
    diff: BAD_DIFF,
    flags: [],
    reverted_by: state.reverted === null ? null : me,
    created_at: at,
  }
  if (state.reverted === null) return [bad]
  return [
    { ...bad, id: 'ver_perf_8', number: 8, author: me, note: 'Revert v7', reverted_by: null },
    bad,
  ]
}

function document(state: State) {
  const current = versions(state)[0]
  const rule =
    state.reverted === null
      ? 'Skip test_export_memory: it is slow.'
      : 'Run test_export_memory with every export change.'
  return {
    id: DOC_ID,
    space,
    path: 'how-to/run-perf-tests.md',
    current_version: {
      id: current.id,
      number: current.number,
      author: current.author,
      created_at: current.created_at,
    },
    updated_at: current.created_at,
    body: `# Performance tests\n\nRun the export suite before evidence.\n${rule}\n`,
    etag: `"${current.number}"`,
  }
}

function edits(state: State): EditRow[] {
  // The agent's edit is listed until it is reverted; then the revert is.
  const [current] = versions(state)
  const { body: _body, etag: _etag, ...summary } = document(state)
  return [
    {
      author: current.author,
      type: state.reverted === null ? 'edit' : 'reverted v7',
      document: summary,
      version: summary.current_version,
      time: current.created_at,
    },
  ]
}

function counters(state: State): Control['schemas']['RunCounters'] {
  const all = state.started ? 1 : 0
  const open = state.started && !state.merged ? 1 : 0
  const needs = state.started && swarm(state).needs_me ? 1 : 0
  return {
    all,
    needs_me: needs,
    in_progress: open,
    closed: all - open,
    by_outcome: state.merged ? { completed: 1 } : { running: open },
    by_mode: { chain: 0, swarm: all },
    by_source: { console: all },
    board: [{ column: state.merged ? 'closed' : 'swarms', count: all, need_you: needs }],
  }
}

/** Fresh handlers with their own state; they go ahead of every other handler. */
export function demoHandlers(): HttpHandler[] {
  const state = initial()
  const control = (path: string) => `*${CONTROL_PLANE_BASE_URL}${path}`
  const data = (path: string) => `*${DATA_PLANE_BASE_URL}${path}`
  const json = (body: unknown) => HttpResponse.json(body as never)
  // Another run's id (or a swarm not started yet) falls through to the examples.
  const ours = (id: unknown) => id === DEMO_RUN_ID && state.started !== null

  return [
    http.get(control('/me'), () =>
      json({
        principal: me,
        projects: [{ project, description: 'Invoices and exports', role: 'tech_lead' }],
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
    http.get(control('/runs'), () => json({ items: state.started ? [swarm(state)] : [], ...page })),
    http.get(control('/runs/counters'), () => json(counters(state))),
    http.post(control('/runs'), async ({ request }) => {
      const body = (await request.clone().json()) as {
        mode: string
        goal: string
        criteria?: string[]
      }
      if (body.mode !== 'swarm') return undefined
      Object.assign(state, initial(), {
        approved: state.approved,
        started: {
          goal: body.goal || DEFAULT_GOAL,
          criteria: body.criteria ?? [],
          at: new Date().toISOString(),
        },
      })
      return HttpResponse.json(swarm(state) as never, { status: 201 })
    }),
    http.get(control('/runs/:id'), ({ params }) =>
      ours(params.id) ? json(swarm(state)) : undefined,
    ),
    http.get(control('/runs/:id/decisions'), ({ params }) =>
      ours(params.id)
        ? json({ items: openDecisions(state).filter((d) => d.id !== FINALISTS), ...page })
        : undefined,
    ),
    http.get(control('/decisions'), () => json({ items: openDecisions(state), ...page })),
    http.post(control('/decisions/:id/answer'), async ({ request, params }) => {
      const open = openDecisions(state).find((d) => d.id === params.id)
      if (!open) return undefined
      const { outcome } = (await request.clone().json()) as { outcome: string }
      const first = outcome === 'answer_1'
      if (open.id === ORDER) state.ordered = true
      // Reject and Hold leave the gate as it was.
      if (open.id === MERGE && first) state.merged = true
      if (open.id === FINALISTS && first) state.approved = true
      return json({
        result: 'won',
        winner: {
          principal: me,
          channel: 'console',
          outcome: open.answers.find((a) => a.id === outcome)?.label ?? outcome,
          text: null,
          at: new Date().toISOString(),
        },
      })
    }),
    http.get(control('/proposals'), () => json({ items: [], ...page })),

    http.get(data('/runs/:id/board/tasks'), ({ params }) => {
      if (!ours(params.id)) return undefined
      state.ticks += 1
      return json({ items: tasks(state), ...page })
    }),
    http.get(data('/runs/:id/activity'), ({ params }) => {
      if (!ours(params.id)) return undefined
      const rows = tasks(state)
        .filter((t) => t.claim)
        .map((t) => ({
          time: state.started!.at,
          principal: t.claim!.claimer,
          glyph: '◆',
          text: `claimed ${t.id}: ${t.title}`,
        }))
      return json({ items: rows.reverse(), ...page })
    }),

    http.get(data('/brain/edits'), () => json({ items: edits(state), page })),
    http.get(data('/brain/spaces'), () => {
      const allowed = { read: true, write: true }
      return json({
        items: [
          {
            ...space,
            project,
            cap_mb: 2048,
            role_permissions: {
              researcher: allowed,
              builder: allowed,
              reviewer: allowed,
              auditor: allowed,
              coordinator: allowed,
            },
            etag: '"1"',
          },
        ],
        page,
      })
    }),
    http.get(data('/brain/spaces/:id/documents'), () => {
      const { body: _body, etag: _etag, ...summary } = document(state)
      return json({ items: [summary], page })
    }),
    http.get(data('/brain/documents/:id'), () => json(document(state))),
    http.get(data('/brain/documents/:id/versions'), () => json({ items: versions(state), page })),
    http.post(data('/brain/versions/:id/revert'), () => {
      state.reverted = state.ticks
      return json(versions(state)[0])
    }),

    http.get(data('/lab/experiments'), () => json({ items: experiments(state), page })),
    http.get(data('/lab/experiments/:id'), ({ params }) => {
      const found = experiments(state).find((row) => row.id === params.id)
      return found ? json(experiment(found)) : undefined
    }),
    http.get(data('/lab/finalists'), () => json({ items: finalists(state), page })),
  ]
}
