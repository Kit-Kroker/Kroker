import { describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../api/msw.node'
import RecallPanel from './RecallPanel.vue'

// T2004 RED: the recall panel (v14 §6.2; FR-BRN-020, FR-BRN-021; FR-X-018;
// P:1737-1754). It reads the project's runs, then each run's recall, and
// lists everything in run order — capped at twenty, partial on failures.

const server = useMswServer()

const RUNS = {
  items: [
    { id: 'run_a', title: 'Run A' },
    { id: 'run_b', title: 'Run B' },
  ],
  next_cursor: null,
}

function recallBody(runId: string, items: unknown[]) {
  return HttpResponse.json({ items, page: { next_cursor: null } })
}

describe('RecallPanel', () => {
  it('the intro and the advisory stay; the rows read run, scope, what and counts', async () => {
    server.use(
      http.get('*/api/v1/runs', () => HttpResponse.json(RUNS as never)),
      http.get('*/data/v1/recall', ({ request }) => {
        const run = new URL(request.url).searchParams.get('run')
        if (run === 'run_a') {
          return recallBody(run, [
            {
              run: 'run_a',
              step: 'code',
              session: null,
              documents: ['specs/export/plan.md'],
              gotchas: ['Never trust row counts'],
            },
          ])
        }
        return recallBody(run, [
          { run: 'run_b', step: null, session: 'ses_01', documents: [], gotchas: [] },
        ])
      }),
    )
    const w = mount(RecallPanel, { props: { projectId: 'prj_billing_01' } })
    await flushPromises()

    expect(w.get('[data-testid="recall-panel"]').text()).toContain(
      'Hindsight memory is recall built from Brain and from runs. Each run stores what it recalled per step, so you can see which documents shaped it.',
    )
    expect(w.get('[data-testid="recall-advisory"]').text()).toContain(
      'Advisory only — validators, contracts and deterministic checks outrank recalled memory.',
    )

    const rows = w.findAll('[data-testid="recall-entry"]')
    expect(rows).toHaveLength(2)
    expect(rows[0].get('[data-testid="recall-run"]').text()).toBe('run_a')
    expect(rows[0].get('[data-testid="recall-scope"]').text()).toBe('code')
    expect(rows[0].get('[data-testid="recall-what"]').text()).toContain('specs/export/plan.md')
    expect(rows[0].get('[data-testid="recall-counts"]').text()).toBe('2 items')
    expect(rows[1].get('[data-testid="recall-scope"]').text()).toBe('ses_01')
    expect(rows[1].get('[data-testid="recall-what"]').text()).toBe('nothing recalled')
    // no cap note under twenty runs
    expect(w.find('[data-testid="recall-capped"]').exists()).toBe(false)
  })

  it('more than twenty runs caps the list with its note', async () => {
    const many = {
      items: Array.from({ length: 21 }, (_, i) => ({ id: `run_${i}`, title: `Run ${i}` })),
      next_cursor: null,
    }
    const read: string[] = []
    server.use(
      http.get('*/api/v1/runs', () => HttpResponse.json(many as never)),
      http.get('*/data/v1/recall', ({ request }) => {
        const run = new URL(request.url).searchParams.get('run')!
        read.push(run)
        return recallBody(run, [{ run, step: null, session: null, documents: [], gotchas: [] }])
      }),
    )
    const w = mount(RecallPanel, { props: { projectId: 'prj_billing_01' } })
    await flushPromises()
    expect(w.get('[data-testid="recall-capped"]').text()).toBe(
      'Showing recall for the first 20 runs listed.',
    )
    // only twenty recall reads went out
    const rows = w.findAll('[data-testid="recall-entry"]')
    expect(rows).toHaveLength(20)
    expect(read).toHaveLength(20)
    expect(read).not.toContain('run_20')
  })

  it('a next_cursor on the runs read caps too', async () => {
    server.use(
      http.get('*/api/v1/runs', () => HttpResponse.json({ items: RUNS.items, next_cursor: 'c2' })),
      http.get('*/data/v1/recall', () =>
        recallBody('run_a', [
          { run: 'run_a', step: null, session: null, documents: [], gotchas: [] },
        ]),
      ),
    )
    const w = mount(RecallPanel, { props: { projectId: 'prj_billing_01' } })
    await flushPromises()
    expect(w.get('[data-testid="recall-capped"]').exists()).toBe(true)
  })

  it('some recall reads failing keep the others with the partial note', async () => {
    server.use(
      http.get('*/api/v1/runs', () => HttpResponse.json(RUNS as never)),
      http.get('*/data/v1/recall', ({ request }) => {
        const run = new URL(request.url).searchParams.get('run')
        if (run === 'run_a') return HttpResponse.error()
        return recallBody(run, [
          {
            run: 'run_b',
            step: 'review',
            session: null,
            documents: ['howtos/csv.md'],
            gotchas: [],
          },
        ])
      }),
    )
    const w = mount(RecallPanel, { props: { projectId: 'prj_billing_01' } })
    await flushPromises()
    expect(w.get('[data-testid="recall-partial"]').text()).toBe('1 run could not be read.')
    expect(w.findAll('[data-testid="recall-entry"]')).toHaveLength(1)
    expect(w.get('[data-testid="recall-entry"]').get('[data-testid="recall-what"]').text()).toBe(
      'howtos/csv.md',
    )
  })

  it('all recall failing, or the runs read failing, reads the error', async () => {
    server.use(
      http.get('*/api/v1/runs', () => HttpResponse.json(RUNS as never)),
      http.get('*/data/v1/recall', () => HttpResponse.error()),
    )
    const w = mount(RecallPanel, { props: { projectId: 'prj_billing_01' } })
    await flushPromises()
    expect(w.get('[data-testid="recall-error"]').text()).toBe('Failed to load recall')
    w.unmount()

    server.use(
      http.get('*/api/v1/runs', () => HttpResponse.json({ detail: 'down' }, { status: 500 })),
    )
    const failed = mount(RecallPanel, { props: { projectId: 'prj_billing_01' } })
    await flushPromises()
    expect(failed.get('[data-testid="recall-error"]').text()).toBe('Failed to load recall')
    failed.unmount()
  })

  it('no entries at all reads the empty line', async () => {
    server.use(
      http.get('*/api/v1/runs', () => HttpResponse.json(RUNS as never)),
      http.get('*/data/v1/recall', () => recallBody('run_a', [])),
    )
    const w = mount(RecallPanel, { props: { projectId: 'prj_billing_01' } })
    await flushPromises()
    expect(w.get('[data-testid="recall-empty"]').text()).toBe('No documents or gotchas recalled.')
  })

  it('a late answer for a previous project never lands', async () => {
    server.use(
      http.get('*/api/v1/runs', async ({ request }) => {
        const project = new URL(request.url).searchParams.get('project')
        if (project === 'prj_billing_01') await new Promise((r) => setTimeout(r, 60))
        const id = project === 'prj_billing_01' ? 'run_slow' : 'run_fast'
        return HttpResponse.json({ items: [{ id, title: id }], next_cursor: null })
      }),
      http.get('*/data/v1/recall', ({ request }) => {
        const run = new URL(request.url).searchParams.get('run')!
        return recallBody(run, [{ run, step: 'code', session: null, documents: [], gotchas: [] }])
      }),
    )
    const w = mount(RecallPanel, { props: { projectId: 'prj_billing_01' } })
    await flushPromises()
    await w.setProps({ projectId: 'prj_other' })
    await new Promise((r) => setTimeout(r, 90))
    await flushPromises()
    expect(w.findAll('[data-testid="recall-run"]').map((r) => r.text())).toEqual(['run_fast'])
  })
})
