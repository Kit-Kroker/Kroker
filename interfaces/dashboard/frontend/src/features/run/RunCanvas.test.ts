import { describe, expect, it, beforeAll } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, getActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import type { components } from '../../api/generated/control-plane/schema'
import RunCanvas from './RunCanvas.vue'
import P7DecisionCard from '../../shared/P7DecisionCard.vue'

// T1802 RED: the run canvas (v14 §5.1; FR-RUN-001). RunCanvas maps the run
// graph through toRunCanvas, carries the legend and the read-only controls,
// and draws the pending-decision popover over the canvas.

const server = useMswServer()

// vue-flow needs a ResizeObserver, which jsdom does not have
beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver
})

type RunGraph = components['schemas']['RunGraph']
type Decision = components['schemas']['Decision']

const SHA = '3f7a1c9e2b8d4a6f0c1e2b3a4d5f6e7a8b9c0d1e'

function graph(overrides: Partial<RunGraph> = {}): RunGraph {
  return {
    run_id: 'run_c_01',
    graph_sha: SHA,
    graph_name: 'standard',
    nodes: [
      {
        id: 'intake',
        type: 'intake',
        kind: 'kroker',
        status: 'done',
        activations: { attempts: 1, durations_s: [2] },
        model: { configured: 'glm', answered: 'glm', defect_note: null },
        artifacts: [],
        ports: [],
      },
      {
        id: 'code',
        type: 'code',
        kind: 'harness',
        status: 'active',
        activations: { attempts: 2, durations_s: [30, 45] },
        model: { configured: 'glm', answered: 'glm', defect_note: null },
        artifacts: [],
        ports: [],
      },
    ],
    edges: [{ from: 'intake', to: 'code', kind: 'stage', traversed: true }],
    outcome_sinks: [],
    active_path: ['intake', 'code'],
    execution_closed: false,
    close_status: null,
    ...overrides,
  } as RunGraph
}

const TOOL_DECISION: Decision = {
  id: 'dec_run_tool_01',
  version: 3,
  kind: 'tool.escalation',
  label: 'Tool escalation',
  run_id: 'run_c_01',
  project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
  work_item: 'T-04',
  routed_role: 'tech_lead',
  waiting_on: [{ id: 'usr_dana_01', kind: 'person', display_name: 'Dana' }],
  title: 'Tool escalation on code',
  lead: 'The code agent asked for a tool the run does not carry.',
  facts: [
    { zone: 'system', text: 'Tool: deploy.keys.read' },
    { zone: 'agent', text: 'Attempt: publish the export bundle' },
  ],
  answers: [
    { id: 'approve', label: 'Approve', requires_text: false },
    { id: 'deny', label: 'Deny', requires_text: true },
  ],
  chat: null,
  also_sent_to: [],
  technical: {
    type: 'decision.opened',
    run: 'run_c_01',
    node: 'gate.tool_escalation',
    schema: 'EventHint',
    raw: {},
    policy_text: 'Tech lead decides this kind',
    state: 'open',
  },
  state: 'open',
  opened_at: '2026-12-01T09:07:00Z',
  no_answer_deadline: null,
  answered: null,
}

// jsdom implements no scrollIntoView and no PointerEvent constructor detail
// RunCanvas relies on; the stub keeps the popover events assertable.
if (typeof Element.prototype.scrollIntoView !== 'function') {
  Element.prototype.scrollIntoView = () => {}
}

const mountCanvas = (props: Record<string, unknown> = {}) => {
  const pinia = getActivePinia() ?? createPinia()
  return mount(RunCanvas, {
    props: {
      graph: graph(),
      selected: null,
      decision: null,
      canJudge: true,
      busy: false,
      error: null,
      ...props,
    },
    attachTo: document.body,
    global: { plugins: [pinia] },
  })
}

describe('RunCanvas', () => {
  it('builds the canvas from the run graph', async () => {
    const w = mountCanvas()
    // vue-flow lays its nodes out on a later tick
    await flushPromises()
    expect(w.get('[data-testid="run-canvas"]').exists()).toBe(true)
    expect(w.findAll('[data-testid="graph-node"]').length).toBeGreaterThan(0)
    expect(w.find('[data-testid="graph-canvas"]').exists()).toBe(true)
    w.unmount()
  })

  it('the legend lists the five states with their words', () => {
    const w = mountCanvas()
    expect(w.get('[data-testid="run-canvas-legend"]').exists()).toBe(true)
    expect(w.get('[data-testid="run-canvas-legend-done"]').text()).toBe('✓ done')
    expect(w.get('[data-testid="run-canvas-legend-running"]').text()).toBe('● running')
    expect(w.get('[data-testid="run-canvas-legend-waiting"]').text()).toBe('◉ waiting')
    expect(w.get('[data-testid="run-canvas-legend-failed"]').text()).toBe('✕ failed')
    expect(w.get('[data-testid="run-canvas-legend-not-reached"]').text()).toBe('○ not reached')
    w.unmount()
  })

  it('a null graph and a node-less graph show the empty sentence and no canvas', () => {
    const none = mountCanvas({ graph: null })
    expect(none.get('[data-testid="run-canvas-empty"]').text()).toBe(
      'This run has no graph to show.',
    )
    expect(none.find('[data-testid="graph-canvas"]').exists()).toBe(false)
    none.unmount()

    const bare = mountCanvas({ graph: graph({ nodes: [] }) })
    expect(bare.get('[data-testid="run-canvas-empty"]').exists()).toBe(true)
    bare.unmount()
  })

  it('the revise limit comes from the pinned document', async () => {
    server.use(
      http.get(`*/api/v1/graphs/${SHA}`, () =>
        HttpResponse.json({
          sha: SHA,
          nodes: [
            { id: 'code', type: 'trigger', ports: [] },
            { id: 'review', type: 'gate', ports: [] },
          ],
          edges: [{ from: 'review', to: 'code', max_traversals: 2 }],
        }),
      ),
    )
    const g = graph({
      nodes: [
        { ...graph().nodes[0] },
        { ...graph().nodes[1] },
        {
          id: 'review',
          type: 'review',
          kind: 'gate',
          status: 'blocked',
          activations: { attempts: 0, durations_s: [] },
          model: { configured: 'glm', answered: 'glm', defect_note: null },
          artifacts: [],
          ports: [],
        },
      ],
      edges: [
        { from: 'intake', to: 'code', kind: 'stage', traversed: true },
        { from: 'review', to: 'code', kind: 'revise', traversed: false },
      ],
    })
    const w = mountCanvas({ graph: g })
    // vue-flow lays nodes and edge labels out on later ticks
    await flushPromises()
    await flushPromises()
    expect(w.find('[data-testid="edge-note"]').text()).toBe('revise · max 2 · then escalated')
    w.unmount()
  })

  it('a failed pinned read leaves the limits empty without throwing', async () => {
    server.use(
      http.get(`*/api/v1/graphs/${SHA}`, () =>
        HttpResponse.json({ title: 'Not found', status: 404 }, { status: 404 }),
      ),
    )
    const g = graph({
      nodes: [
        ...graph().nodes,
        {
          id: 'review',
          type: 'review',
          kind: 'gate',
          status: 'blocked',
          activations: { attempts: 0, durations_s: [] },
          model: { configured: 'glm', answered: 'glm', defect_note: null },
          artifacts: [],
          ports: [],
        },
      ],
      edges: [{ from: 'review', to: 'code', kind: 'revise', traversed: false }],
    })
    const w = mountCanvas({ graph: g })
    await flushPromises()
    await flushPromises()
    expect(w.find('[data-testid="edge-note"]').text()).toBe('revise · then escalated')
    w.unmount()
  })

  it('a node click emits select with the node id', async () => {
    const w = mountCanvas()
    await flushPromises()
    await w.get('[data-testid="graph-node"]').trigger('click')
    expect(w.emitted('select')).toEqual([['intake']])
    w.unmount()
  })

  it('the popover holds the label and the card, closes by button and Escape, and returns the focus', async () => {
    const w = mountCanvas({ decision: TOOL_DECISION })
    await flushPromises()
    const popover = w.get('[data-testid="run-decision-popover"]')
    expect(popover.get('[data-testid="run-decision-label"]').text()).toBe('◉ Tool escalation')
    expect(popover.get('[data-testid="p7-decision-card"]').text()).toContain(
      'Tool escalation on code',
    )
    // the focus moved into the popover on open
    expect(popover.element.contains(document.activeElement)).toBe(true)

    const outside = document.createElement('button')
    document.body.appendChild(outside)
    outside.focus()

    await w.get('[data-testid="run-decision-close"]').trigger('click')
    expect(w.emitted('close-decision')).toHaveLength(1)
    expect(document.activeElement).toBe(outside)
    outside.remove()
    w.unmount()

    const esc = mountCanvas({ decision: TOOL_DECISION })
    await flushPromises()
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await flushPromises()
    expect(esc.emitted('close-decision')).toHaveLength(1)
    esc.unmount()
  })

  it('a pointerdown outside the popover closes it', async () => {
    const w = mountCanvas({ decision: TOOL_DECISION })
    await flushPromises()
    // jsdom has no PointerEvent constructor; the canvas hears the event type
    document.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true }))
    await flushPromises()
    expect(w.emitted('close-decision')).toHaveLength(1)
    w.unmount()
  })

  it('the card’s answer is re-emitted as it comes', async () => {
    const w = mountCanvas({ decision: TOOL_DECISION })
    await flushPromises()
    const payload = { decisionId: 'dec_run_tool_01', version: 3, outcome: 'approve' }
    w.getComponent(P7DecisionCard).vm.$emit('answer', payload)
    await flushPromises()
    expect(w.emitted('answer')).toEqual([[payload]])
    w.unmount()
  })

  it('without a decision no popover renders', () => {
    const w = mountCanvas()
    expect(w.find('[data-testid="run-decision-popover"]').exists()).toBe(false)
    w.unmount()
  })
})
