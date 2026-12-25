import { describe, it, expect, beforeAll } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import GraphCanvas from './GraphCanvas.vue'
import { NODE_WIDTH } from './graph_layout'
import type { CanvasNode } from './types'

// vue-flow needs real layout, so rendering clauses are Playwright-tier
// (graph_canvas.pw.ts). jsdom covers the fail-fast contract and events that
// do not depend on measured geometry.
beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver
  globalThis.DataTransfer ??= class {
    private data = new Map<string, string>()
    setData(format: string, data: string) {
      this.data.set(format, data)
    }
    getData(format: string) {
      return this.data.get(format) ?? ''
    }
  } as unknown as typeof DataTransfer
})

const node = (key: string, extra: Partial<CanvasNode> = {}): CanvasNode => ({
  key,
  title: key,
  ports: [],
  issueCount: 0,
  position: { x: 0, y: 0 },
  ...extra,
})

describe('GraphCanvas', () => {
  it('fails rendering on an unknown status', () => {
    // clause: GRAPH_CANVAS-4
    expect(() =>
      mount(GraphCanvas, {
        props: { nodes: [node('a', { status: 'sideways' as never })], edges: [] },
      }),
    ).toThrow(/sideways/)
  })

  // --- canvas run-mode wiring (E75-OQ-1, bug canvas-run-mode): skipped and
  // cancelled are served statuses (recorded interrupted scenario) -- they
  // carry their stable classes and must not trip the unknown-status throw.
  // vue-flow's node slots need real layout and never render in jsdom (the
  // pw tier owns full rendering); stubbing just the VueFlow renderer
  // surfaces this component's own node template so the class is assertable.

  const VueFlowStub = {
    name: 'VueFlow',
    setup:
      (
        _p: unknown,
        { slots }: { slots: Record<string, ((args: { id: string }) => unknown) | undefined> },
      ) =>
      () =>
        slots['node-kroker']?.({ id: 'a' }),
  }
  const mountStatus = (status: string) => {
    let w: ReturnType<typeof mount> | undefined
    expect(() => {
      w = mount(GraphCanvas, {
        props: { nodes: [node('a', { status: status as never })], edges: [] },
        global: { stubs: { VueFlow: VueFlowStub } },
      })
    }).not.toThrow()
    return w!
  }

  it('renders a skipped node with its stable class, not the GRAPH_CANVAS-4 throw', () => {
    // clause: GRAPH_CANVAS-4
    expect(mountStatus('skipped').find('.cmp-graph-node-skipped').exists()).toBe(true)
  })

  it('renders a cancelled node with its stable class, not the GRAPH_CANVAS-4 throw', () => {
    // clause: GRAPH_CANVAS-4
    expect(mountStatus('cancelled').find('.cmp-graph-node-cancelled').exists()).toBe(true)
  })

  it('emits no remove in run mode and removes the selection in edit mode', async () => {
    // clause: GRAPH_CANVAS-5
    const ro = mount(GraphCanvas, { props: { nodes: [node('a')], edges: [], selectedKey: 'a' } })
    await ro.find('[data-testid="graph-canvas"]').trigger('keydown', { key: 'Delete' })
    expect(ro.emitted('remove')).toBeUndefined()
    const rw = mount(GraphCanvas, {
      props: { nodes: [node('a')], edges: [], selectedKey: 'a', editable: true },
    })
    await rw.find('[data-testid="graph-canvas"]').trigger('keydown', { key: 'Delete' })
    expect(rw.emitted('remove')).toEqual([[{ kind: 'node', key: 'a' }]])
  })

  it('an edge of the graph passes the library’s check even when connectable refuses it', () => {
    // clause: GRAPH_CANVAS-18
    const edge = {
      key: 'a>b',
      from: { node: 'a', port: 'spec' },
      to: { node: 'b', port: 'plan' },
      backward: false,
      issueCount: 0,
    }
    const w = mount(GraphCanvas, {
      props: {
        nodes: [node('a'), node('b')],
        edges: [edge],
        editable: true,
        connectable: () => false,
      },
      global: { stubs: { VueFlow: VueFlowStub } },
    })
    const stub = w.findComponent(VueFlowStub)
    const check = (stub.vm.$attrs['is-valid-connection'] ??
      stub.vm.$attrs.isValidConnection ??
      (stub.props() as Record<string, unknown>).isValidConnection) as
      ((c: Record<string, string>) => boolean) | undefined
    expect(check, 'the library is given a check').toBeTypeOf('function')
    expect(check?.({ id: 'a>b', source: 'a', target: 'b' })).toBe(true)
    // a drag carries no id of the graph's: the caller still decides
    expect(check?.({ source: 'a', target: 'b' })).toBe(false)
  })

  it('a fenced drop in edit mode emits connect-refused with the port refs; the fence still decides', async () => {
    // clause: GRAPH_CANVAS-6
    const conn = { source: 'a', sourceHandle: 'out:spec', target: 'b', targetHandle: 'in:plan' }
    const w = mount(GraphCanvas, {
      props: { nodes: [node('a'), node('b')], edges: [], editable: true, connectable: () => false },
      global: { stubs: { VueFlow: VueFlowStub } },
    })
    w.findComponent(VueFlowStub).vm.$emit('connect', conn)
    await nextTick()
    expect(w.emitted('connect')).toBeUndefined()
    expect(w.emitted('connect-refused')).toEqual([
      [{ from: { node: 'a', port: 'spec' }, to: { node: 'b', port: 'plan' } }],
    ])
    // Not editable: the refusal is silent too (GRAPH_CANVAS-5's fence).
    const ro = mount(GraphCanvas, {
      props: { nodes: [node('a'), node('b')], edges: [], connectable: () => false },
      global: { stubs: { VueFlow: VueFlowStub } },
    })
    ro.findComponent(VueFlowStub).vm.$emit('connect', conn)
    await nextTick()
    expect(ro.emitted('connect-refused')).toBeUndefined()
  })

  it('lays out an unpositioned node and emits its finite position only when editable', () => {
    // clause: GRAPH_CANVAS-8
    const rw = mount(GraphCanvas, {
      props: { nodes: [node('a', { position: undefined })], edges: [], editable: true },
    })
    const moves = rw.emitted('move') as [{ key: string; x: number; y: number }][]
    expect(moves).toHaveLength(1)
    expect(Number.isFinite(moves[0][0].x) && Number.isFinite(moves[0][0].y)).toBe(true)
    const ro = mount(GraphCanvas, {
      props: { nodes: [node('a', { position: undefined })], edges: [] },
    })
    expect(ro.emitted('move')).toBeUndefined()
  })

  // --- chaos: contract corners the happy paths above leave open ----------

  it('an empty canvas mounts silently: no moves, no layout failure', () => {
    // clause: GRAPH_CANVAS-8
    const w = mount(GraphCanvas, { props: { nodes: [], edges: [], editable: true } })
    expect(w.emitted('move')).toBeUndefined()
    expect(w.emitted('layout-failed')).toBeUndefined()
  })

  it('Delete with no selection removes nothing; an edge key removes as an edge', async () => {
    // clause: GRAPH_CANVAS-5
    const w = mount(GraphCanvas, { props: { nodes: [node('a')], edges: [], editable: true } })
    await w.find('[data-testid="graph-canvas"]').trigger('keydown', { key: 'Delete' })
    expect(w.emitted('remove')).toBeUndefined()
    const we = mount(GraphCanvas, {
      props: { nodes: [node('a')], edges: [], editable: true, selectedKey: 'e1' },
    })
    await we.find('[data-testid="graph-canvas"]').trigger('keydown', { key: 'Delete' })
    expect(we.emitted('remove')).toEqual([[{ kind: 'edge', key: 'e1' }]])
  })

  it('tidyRequest re-lays out every node once per distinct request', async () => {
    // clause: GRAPH_CANVAS-8
    const w = mount(GraphCanvas, {
      props: { nodes: [node('a'), node('b')], edges: [], editable: true },
    })
    expect(w.emitted('move')).toBeUndefined() // fully positioned: the auto-layout watch stays quiet
    await w.setProps({ tidyRequest: 1 })
    const moves = w.emitted('move') as [{ key: string; x: number; y: number }][]
    expect(moves.map((m) => m[0].key).sort()).toEqual(['a', 'b'])
    for (const m of moves) expect(Number.isFinite(m[0].x) && Number.isFinite(m[0].y)).toBe(true)
    await w.setProps({ tidyRequest: 1 }) // the same request again: no re-fire
    expect((w.emitted('move') as unknown[]).length).toBe(moves.length)
  })

  it('drop-type fires in edit mode only, for palette payloads only, canvas-relative', async () => {
    // clause: GRAPH_CANVAS-5
    const payload = new DataTransfer()
    payload.setData('application/x-kroker-node-type', 'architect')
    const w = mount(GraphCanvas, { props: { nodes: [node('a')], edges: [], editable: true } })
    await w
      .find('[data-testid="graph-canvas"]')
      .trigger('drop', { dataTransfer: payload, clientX: 210, clientY: 120 })
    // node-centred (NODE_WIDTH/2, half a node tall) and canvas-relative, not viewport-absolute
    expect(w.emitted('drop-type')).toEqual([
      [{ type: 'architect', x: 210 - NODE_WIDTH / 2, y: 100 }],
    ])
    const ro = mount(GraphCanvas, { props: { nodes: [node('a')], edges: [] } })
    await ro
      .find('[data-testid="graph-canvas"]')
      .trigger('drop', { dataTransfer: payload, clientX: 210, clientY: 120 })
    expect(ro.emitted('drop-type')).toBeUndefined()
    const foreign = mount(GraphCanvas, { props: { nodes: [node('a')], edges: [], editable: true } })
    await foreign
      .find('[data-testid="graph-canvas"]')
      .trigger('drop', { dataTransfer: new DataTransfer(), clientX: 10, clientY: 10 })
    expect(foreign.emitted('drop-type')).toBeUndefined()
  })
})

// --- v5 sinks and edge labels (018 T021 RED; data-model §4.1) ---------------
// CanvasNode gains kind?: 'node' | 'sink' and sink?: { outcome, lit, sub };
// CanvasEdge gains payload?: string and note?: string; the canvas gains
// showPayloads?: boolean and grid?: boolean. None exist yet — that is the RED.

describe('GraphCanvas v5 sinks and edge labels (018 T021 RED)', () => {
  // Unique stub (the PIN tests above own 'VueFlowStub'): renders the node
  // template for 'a' AND the edge template for every flow edge, forward or
  // backward, mirroring how VueFlow invokes the named slots. Coordinates are
  // supplied so BaseEdge's path math stays finite in jsdom.
  const VueFlowEdgesStub = {
    name: 'VueFlowEdgesStub',
    props: { edges: { type: Array, default: () => [] } },
    setup:
      (
        p: Record<string, unknown>,
        {
          slots,
        }: { slots: Record<string, ((args: Record<string, unknown>) => unknown) | undefined> },
      ) =>
      () => [
        slots['node-kroker']?.({ id: 'a' }),
        ...((p.edges as Array<Record<string, unknown>> | undefined) ?? []).map((e) =>
          (e.type === 'backward' ? slots['edge-backward'] : slots['edge-forward'])?.({
            ...e,
            sourceX: 0,
            sourceY: 0,
            targetX: 120,
            targetY: 80,
          }),
        ),
      ],
  }

  const edge = (key: string, extra: Record<string, unknown> = {}) => ({
    key,
    from: { node: 'a', port: 'out' },
    to: { node: 'a', port: 'in' },
    backward: false,
    issueCount: 0,
    ...extra,
  })

  const mountV5 = (props: Record<string, unknown>) =>
    mount(GraphCanvas, {
      props: { nodes: [node('a')], edges: [], ...props },
      global: { stubs: { VueFlow: VueFlowEdgesStub } },
    })

  it("renders a lit sink's outcome and sub, and the same texts unlit without the lit class", () => {
    // clause: GRAPH_CANVAS-10
    const lit = mountV5({
      nodes: [
        node('a', {
          kind: 'sink',
          sink: { outcome: 'failed', lit: true, sub: 'failed:quarantined-tasks' },
        }),
      ],
    })
    expect(lit.find('[data-testid="sink-outcome"]').text()).toBe('failed')
    expect(lit.find('[data-testid="sink-sub"]').text()).toBe('failed:quarantined-tasks')
    expect(lit.find('[data-testid="graph-node"]').classes()).toContain('cmp-graph-sink-lit')

    const unlit = mountV5({
      nodes: [
        node('a', {
          kind: 'sink',
          sink: { outcome: 'failed', lit: false, sub: 'failed:quarantined-tasks' },
        }),
      ],
    })
    expect(unlit.find('[data-testid="sink-outcome"]').text()).toBe('failed')
    expect(unlit.find('[data-testid="sink-sub"]').text()).toBe('failed:quarantined-tasks')
    expect(unlit.find('[data-testid="graph-node"]').classes()).not.toContain('cmp-graph-sink-lit')
  })

  it('renders an edge payload when showPayloads is on, the edge is selected, or the edge is backward — and never otherwise', () => {
    // clause: GRAPH_CANVAS-11
    const shown = mountV5({ edges: [edge('e1', { payload: 'plan.json' })], showPayloads: true })
    expect(shown.find('[data-testid="edge-payload"]').text()).toBe('plan.json')

    const selected = mountV5({ edges: [edge('e1', { payload: 'plan.json' })], selectedKey: 'e1' })
    expect(selected.find('[data-testid="edge-payload"]').text()).toBe('plan.json')

    const backward = mountV5({ edges: [edge('e1', { payload: 'plan.json', backward: true })] })
    expect(backward.find('[data-testid="edge-payload"]').text()).toBe('plan.json')

    const hidden = mountV5({ edges: [edge('e1', { payload: 'plan.json' })] })
    expect(hidden.find('[data-testid="edge-payload"]').exists()).toBe(false)
  })

  it('renders an edge note on the edge, and no note element without one', () => {
    // clause: GRAPH_CANVAS-12
    const noted = mountV5({ edges: [edge('e1', { note: 'next revise escalates the run' })] })
    expect(noted.find('[data-testid="edge-note"]').text()).toBe('next revise escalates the run')

    const bare = mountV5({ edges: [edge('e1')] })
    expect(bare.find('[data-testid="edge-note"]').exists()).toBe(false)
  })

  it('toggles the dot-grid class on the canvas with the grid prop', () => {
    // clause: GRAPH_CANVAS-13
    const gridded = mountV5({ grid: true })
    expect(gridded.find('[data-testid="graph-canvas"]').classes()).toContain(
      'cmp-graph-canvas--grid',
    )
    const plain = mountV5({})
    expect(plain.find('[data-testid="graph-canvas"]').classes()).not.toContain(
      'cmp-graph-canvas--grid',
    )
  })

  // --- chaos (018 T021 RED) ------------------------------------------------

  it('a sink with an empty-string sub renders sink-sub present and EMPTY, never undefined', () => {
    // clause: GRAPH_CANVAS-10
    const w = mountV5({
      nodes: [node('a', { kind: 'sink', sink: { outcome: 'failed', lit: true, sub: '' } })],
    })
    const sub = w.find('[data-testid="sink-sub"]')
    expect(sub.exists()).toBe(true)
    expect(sub.text()).toBe('')
  })

  it('a plain node (no sink, no kind) renders no sink elements or lit class even when done', () => {
    // clause: GRAPH_CANVAS-10
    const w = mountV5({ nodes: [node('a', { status: 'done' as never })] })
    expect(w.find('[data-testid="sink-outcome"]').exists()).toBe(false)
    expect(w.find('[data-testid="sink-sub"]').exists()).toBe(false)
    expect(w.find('[data-testid="graph-node"]').classes()).not.toContain('cmp-graph-sink-lit')
  })

  it('showPayloads true does not fabricate a payload for an edge without one', () => {
    // clause: GRAPH_CANVAS-11
    const w = mountV5({ edges: [edge('e1')], showPayloads: true })
    expect(w.find('[data-testid="edge-payload"]').exists()).toBe(false)
  })

  it('backward shows its payload regardless of selection and toggles; deselection hides a selection-shown forward payload', () => {
    // clause: GRAPH_CANVAS-11
    // backward beats everything: shown with no selection and showPayloads false.
    const backward = mountV5({
      edges: [edge('e1', { payload: 'plan.json', backward: true })],
      selectedKey: null,
      showPayloads: false,
    })
    expect(backward.find('[data-testid="edge-payload"]').text()).toBe('plan.json')

    // A forward edge shown only by selection hides again when deselected.
    const shown = mountV5({ edges: [edge('e1', { payload: 'plan.json' })], selectedKey: 'e1' })
    expect(shown.find('[data-testid="edge-payload"]').exists()).toBe(true)
    const deselected = mountV5({ edges: [edge('e1', { payload: 'plan.json' })], selectedKey: null })
    expect(deselected.find('[data-testid="edge-payload"]').exists()).toBe(false)
  })

  it('a note on a backward edge renders without selection or the payloads toggle', () => {
    // clause: GRAPH_CANVAS-12
    const w = mountV5({
      edges: [edge('e1', { note: 'next revise escalates the run', backward: true })],
    })
    expect(w.find('[data-testid="edge-note"]').text()).toBe('next revise escalates the run')
  })

  it('explicit grid false and explicit showPayloads false behave exactly like unset', () => {
    // clause: GRAPH_CANVAS-13
    const ungridded = mountV5({ grid: false })
    expect(ungridded.find('[data-testid="graph-canvas"]').classes()).not.toContain(
      'cmp-graph-canvas--grid',
    )

    const explicitOff = mountV5({
      edges: [edge('e1', { payload: 'plan.json' })],
      showPayloads: false,
    })
    expect(explicitOff.find('[data-testid="edge-payload"]').exists()).toBe(false)
  })

  it('decoration updates preserve node and edge structure across status changes', async () => {
    // clause: GRAPH_CANVAS-9
    const w = mountV5({
      nodes: [node('a', { status: 'running' }), node('b', { status: 'idle' })],
      edges: [edge('e1', { from: 'a', to: 'b' })],
    })
    expect(w.find('[data-testid="graph-node"]').classes()).toContain('cmp-graph-node-running')
    expect(w.findAll('[data-testid="graph-edge"]')).toHaveLength(1)

    await w.setProps({
      nodes: [node('a', { status: 'done' }), node('b', { status: 'running' })],
      edges: [edge('e1', { from: 'a', to: 'b' })],
    })
    expect(w.find('[data-testid="graph-node"]').classes()).toContain('cmp-graph-node-done')
    expect(w.findAll('[data-testid="graph-edge"]')).toHaveLength(1)
  })
})

// --- T1802 RED: the run canvas look (v14 §5.1; FR-RUN-001; P:341-419) ------
// CanvasNode gains gate?: boolean; CanvasEdge gains run?: { state, dashed? }
// and tooltip?: { title, from, to, state }; the canvas gains controls? and a
// legend slot. None exist yet — that is the RED.

describe('GraphCanvas run look (T1802 RED)', () => {
  const VueFlowRunStub = {
    name: 'VueFlowRunStub',
    props: { edges: { type: Array, default: () => [] } },
    setup:
      (
        p: Record<string, unknown>,
        {
          slots,
        }: { slots: Record<string, ((args: Record<string, unknown>) => unknown) | undefined> },
      ) =>
      () => [
        slots['node-kroker']?.({ id: 'a' }),
        ...((p.edges as Array<Record<string, unknown>> | undefined) ?? []).map((e) =>
          (e.type === 'backward' ? slots['edge-backward'] : slots['edge-forward'])?.({
            ...e,
            sourceX: 0,
            sourceY: 0,
            targetX: 120,
            targetY: 80,
          }),
        ),
      ],
  }

  const runEdge = (key: string, extra: Record<string, unknown> = {}) => ({
    key,
    from: { node: 'a', port: 'out' },
    to: { node: 'a', port: 'in' },
    backward: false,
    issueCount: 0,
    ...extra,
  })

  const mountRun = (props: Record<string, unknown>, slots: Record<string, string> = {}) =>
    mount(GraphCanvas, {
      props: { nodes: [node('a')], edges: [], ...props },
      slots,
      global: { stubs: { VueFlow: VueFlowRunStub } },
      attachTo: document.body,
    })

  it('a node with gate carries the gate class; a plain node does not', () => {
    // clause: GRAPH_CANVAS-14
    // clause: GRAPH_CANVAS-1
    const gate = mountRun({ nodes: [node('a', { gate: true })] })
    expect(gate.find('[data-testid="graph-node"]').classes()).toContain('cmp-graph-node-gate')
    gate.unmount()
    const plain = mountRun({})
    expect(plain.find('[data-testid="graph-node"]').classes()).not.toContain('cmp-graph-node-gate')
    plain.unmount()
  })

  it('the head carries the type line when the node has a subtitle', () => {
    // clause: GRAPH_CANVAS-14
    // clause: GRAPH_CANVAS-1
    const w = mountRun({ nodes: [node('a', { subtitle: 'code · harness' })] })
    expect(w.find('[data-testid="node-type"]').text()).toBe('code · harness')
    w.unmount()
    const bare = mountRun({ nodes: [node('a')] })
    expect(bare.find('[data-testid="node-type"]').exists()).toBe(false)
    bare.unmount()
  })

  it.each([
    ['done', '✓'],
    ['running', '●'],
    ['blocked', '◉'],
    ['failed', '✕'],
    ['idle', '○'],
    ['stale', '○'],
    ['skipped', '○'],
    ['cancelled', '○'],
  ] as const)('a %s node shows the %s glyph and no glyph without a status', (status, glyph) => {
    // clause: GRAPH_CANVAS-14
    // clause: GRAPH_CANVAS-4
    const w = mountRun({ nodes: [node('a', { status })] })
    expect(w.find('[data-testid="node-state-glyph"]').text()).toBe(glyph)
    w.unmount()
    const bare = mountRun({ nodes: [node('a')] })
    expect(bare.find('[data-testid="node-state-glyph"]').exists()).toBe(false)
    bare.unmount()
  })

  it('the token shows on a running and a blocked node only', () => {
    // clause: GRAPH_CANVAS-14
    // clause: GRAPH_CANVAS-4
    const running = mountRun({ nodes: [node('a', { status: 'running' })] })
    expect(running.find('[data-testid="node-token"]').text()).toBe('● Running')
    running.unmount()
    const blocked = mountRun({ nodes: [node('a', { status: 'blocked' })] })
    expect(blocked.find('[data-testid="node-token"]').text()).toBe('◉ Waiting on you')
    blocked.unmount()
    const done = mountRun({ nodes: [node('a', { status: 'done' })] })
    expect(done.find('[data-testid="node-token"]').exists()).toBe(false)
    done.unmount()
    const idle = mountRun({ nodes: [node('a', { status: 'idle' })] })
    expect(idle.find('[data-testid="node-token"]').exists()).toBe(false)
    idle.unmount()
  })

  it('an idle node carries the dim class; a running one does not', () => {
    // clause: GRAPH_CANVAS-14
    // clause: GRAPH_CANVAS-4
    const idle = mountRun({ nodes: [node('a', { status: 'idle' })] })
    expect(idle.find('[data-testid="graph-node"]').classes()).toContain('is-dim')
    idle.unmount()
    const running = mountRun({ nodes: [node('a', { status: 'running' })] })
    expect(running.find('[data-testid="graph-node"]').classes()).not.toContain('is-dim')
    running.unmount()
  })

  it('an edge with run carries one state class, and is-dashed when dashed', () => {
    // clause: GRAPH_CANVAS-15
    // clause: GRAPH_CANVAS-2
    for (const [state, cls] of [
      ['idle', 'is-idle'],
      ['active', 'is-active'],
      ['done', 'is-done'],
      ['waiting', 'is-waiting'],
      ['failed', 'is-failed'],
    ] as const) {
      const w = mountRun({ edges: [runEdge('e1', { run: { state } })] })
      expect(w.find('[data-testid="graph-edge"]').classes()).toContain(cls)
      w.unmount()
    }
    const dashed = mountRun({ edges: [runEdge('e1', { run: { state: 'waiting', dashed: true } })] })
    expect(dashed.find('[data-testid="graph-edge"]').classes()).toContain('is-dashed')
    dashed.unmount()
    const plain = mountRun({ edges: [runEdge('e1')] })
    expect(plain.find('[data-testid="graph-edge"]').classes()).not.toContain('is-active')
    expect(plain.find('[data-testid="graph-edge"]').classes()).not.toContain('is-dashed')
    plain.unmount()
  })

  it('hovering an edge with a tooltip shows its four fields; leaving hides it; an edge without the field never shows one', async () => {
    // clause: GRAPH_CANVAS-16
    // clause: GRAPH_CANVAS-2
    const w = mountRun({
      edges: [
        runEdge('e1', { tooltip: { title: 'stage', from: 'a.out', to: 'b', state: 'taken' } }),
      ],
    })
    await w.get('[data-testid="graph-edge"]').trigger('mouseenter')
    expect(w.find('[data-testid="graph-edge-tooltip"]').exists()).toBe(true)
    expect(w.get('[data-testid="edge-tooltip-title"]').text()).toBe('stage')
    expect(w.get('[data-testid="edge-tooltip-from"]').text()).toBe('a.out')
    expect(w.get('[data-testid="edge-tooltip-to"]').text()).toBe('b')
    expect(w.get('[data-testid="edge-tooltip-state"]').text()).toBe('taken')
    await w.get('[data-testid="graph-edge"]').trigger('mouseleave')
    expect(w.find('[data-testid="graph-edge-tooltip"]').exists()).toBe(false)
    w.unmount()

    const bare = mountRun({ edges: [runEdge('e1')] })
    await bare.get('[data-testid="graph-edge"]').trigger('mouseenter')
    expect(bare.find('[data-testid="graph-edge-tooltip"]').exists()).toBe(false)
    bare.unmount()
  })

  it('controls render their three buttons when on and nothing when off', async () => {
    // clause: GRAPH_CANVAS-17
    // clause: GRAPH_CANVAS-5
    const on = mountRun({ controls: true })
    expect(on.get('[data-testid="graph-zoom-out"]').attributes('aria-label')).toBe('Zoom out')
    expect(on.get('[data-testid="graph-zoom-fit"]').attributes('aria-label')).toBe('Fit')
    expect(on.get('[data-testid="graph-zoom-in"]').attributes('aria-label')).toBe('Zoom in')
    expect(on.get('[data-testid="graph-zoom-fit"]').text()).toMatch(/%/)
    // out and in scale by 1.15, fit returns to 100
    await on.get('[data-testid="graph-zoom-in"]').trigger('click')
    expect(on.get('[data-testid="graph-zoom-fit"]').text()).toMatch(/115/)
    await on.get('[data-testid="graph-zoom-fit"]').trigger('click')
    expect(on.get('[data-testid="graph-zoom-fit"]').text()).toMatch(/100/)
    on.unmount()
    const off = mountRun({})
    expect(off.find('[data-testid="graph-controls"]').exists()).toBe(false)
    off.unmount()
  })

  it('the legend slot renders in its wrapper, and never without the slot', () => {
    // clause: GRAPH_CANVAS-17
    // clause: GRAPH_CANVAS-1
    const withLegend = mountRun({}, { legend: 'LEGEND CONTENT' })
    expect(withLegend.get('[data-testid="graph-legend"]').text()).toContain('LEGEND CONTENT')
    withLegend.unmount()
    const without = mountRun({})
    expect(without.find('[data-testid="graph-legend"]').exists()).toBe(false)
    without.unmount()
  })
})

// T2204 K6 (NFR-P7-12): Enter or Space on a focused node or edge selects it,
// as a click does; vue-flow marks both with data-id.
describe('GraphCanvas keyboard (T2204 K6)', () => {
  it.each([
    ['node', 'vue-flow__node', 'Enter', 'a'],
    ['node', 'vue-flow__node', ' ', 'b'],
    ['edge', 'vue-flow__edge', 'Enter', 'a-b'],
  ])('a focused %s selects on %s', async (_kind, klass, key, id) => {
    const w = mount(GraphCanvas, { props: { nodes: [node('a'), node('b')], edges: [] } })
    const target = document.createElement('div')
    target.className = klass
    target.dataset.id = id
    w.element.appendChild(target)
    target.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }))
    await flushPromises()
    expect(w.emitted('select')).toEqual([[id]])
    w.unmount()
  })
})
