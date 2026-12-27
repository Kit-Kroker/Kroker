import { describe, expect, it } from 'vitest'
import type { components } from '../../api/generated/control-plane/schema'
import { toRunCanvas } from './runGraphCanvas'

// T1802 RED: the run canvas adapter (v14 §5.1; FR-RUN-001). Pure:
// toRunCanvas(graph, limits) maps the run graph wire onto the design
// system's CanvasNode/CanvasEdge — statuses, ports, gates, sinks and the
// edge run states, tooltips and revise notes.

type RunGraph = components['schemas']['RunGraph']

function graph(overrides: Partial<RunGraph> = {}): RunGraph {
  return {
    run_id: 'run_c_01',
    graph_sha: '3f7a1c9e2b8d4a6f0c1e2b3a4d5f6e7a8b9c0d1e',
    graph_name: 'standard',
    nodes: [
      node('intake', 'intake', 'kroker', 'done'),
      node('code', 'code', 'harness', 'active'),
      node('review', 'review', 'kroker', 'pending'),
    ],
    edges: [{ from: 'intake', to: 'code', kind: 'stage', traversed: true }],
    outcome_sinks: ['review'],
    active_path: ['intake', 'code'],
    execution_closed: false,
    close_status: null,
    ...overrides,
  } as RunGraph
}

function node(
  id: string,
  type: string,
  kind: string,
  status: RunGraph['nodes'][number]['status'],
  ports: string[] = [],
  extra: Partial<RunGraph['nodes'][number]> = {},
): RunGraph['nodes'][number] {
  return {
    id,
    type,
    kind,
    status,
    activations: { attempts: 1, durations_s: [2] },
    model: { configured: 'glm', answered: 'glm', defect_note: null },
    artifacts: [],
    ports,
    ...extra,
  } as RunGraph['nodes'][number]
}

const CANVAS_NODE_KEYS = ['intake', 'code', 'review']

describe('runGraphCanvas', () => {
  it('maps every wire status onto the canvas status', () => {
    const g = graph({
      nodes: [
        node('n1', 'intake', 'kroker', 'pending'),
        node('n2', 'code', 'harness', 'active'),
        node('n3', 'gate.plan', 'gate', 'blocked'),
        node('n4', 'review', 'kroker', 'done'),
        node('n5', 'merge', 'kroker', 'failed'),
        node('n6', 'deploy', 'kroker', 'skipped'),
      ],
      edges: [],
      outcome_sinks: [],
    })
    const { nodes } = toRunCanvas(g, {})
    const byKey = new Map(nodes.map((n) => [n.key, n]))
    expect(byKey.get('n1')?.status).toBe('idle')
    expect(byKey.get('n2')?.status).toBe('running')
    expect(byKey.get('n3')?.status).toBe('blocked')
    expect(byKey.get('n4')?.status).toBe('done')
    expect(byKey.get('n5')?.status).toBe('failed')
    expect(byKey.get('n6')?.status).toBe('skipped')
  })

  it('a node with named ports gains one in-port and one out-port per name; without, one empty out', () => {
    const g = graph({
      nodes: [node('code', 'code', 'harness', 'active', ['review', 'escalate'])],
      edges: [],
      outcome_sinks: [],
    })
    const { nodes } = toRunCanvas(g, {})
    const ports = nodes.find((n) => n.key === 'code')!.ports
    const ins = ports.filter((p) => p.side === 'in')
    const outs = ports.filter((p) => p.side === 'out')
    expect(ins).toHaveLength(1)
    expect(ins[0].label).toBe('')
    expect(outs.map((p) => p.name)).toEqual(['review', 'escalate'])

    const bare = toRunCanvas(
      graph({
        nodes: [node('code', 'code', 'harness', 'active', [])],
        edges: [],
        outcome_sinks: [],
      }),
      {},
    )
    const bareOuts = bare.nodes[0].ports.filter((p) => p.side === 'out')
    expect(bareOuts).toHaveLength(1)
    expect(bareOuts[0].name).toBe('out')
    expect(bareOuts[0].label).toBe('')
  })

  it('gate is true only for kind gate', () => {
    const g = graph({
      nodes: [
        node('gate.plan', 'gate.plan', 'gate', 'blocked'),
        node('code', 'code', 'harness', 'active'),
      ],
      edges: [],
      outcome_sinks: [],
    })
    const { nodes } = toRunCanvas(g, {})
    const byKey = new Map(nodes.map((n) => [n.key, n]))
    expect(byKey.get('gate.plan')?.gate).toBe(true)
    expect(byKey.get('code')?.gate ?? false).toBe(false)
  })

  it('the subtitle is the kind when the type is the id, else type · kind', () => {
    const g = graph({
      nodes: [
        node('code', 'code', 'harness', 'active'),
        node('rev_1', 'review', 'kroker', 'pending'),
      ],
      edges: [],
      outcome_sinks: [],
    })
    const { nodes } = toRunCanvas(g, {})
    const byKey = new Map(nodes.map((n) => [n.key, n]))
    expect(byKey.get('code')?.subtitle).toBe('harness')
    expect(byKey.get('rev_1')?.subtitle).toBe('review · kroker')
  })

  it.each([
    ['active', 'active'],
    ['done', 'done'],
    // the contract: done when traversed; active/blocked targets are the only
    // exception, so a pending target reads done too
    ['pending', 'done'],
  ] as const)('a traversed stage edge into a %s target runs %s', (targetStatus, state) => {
    const g = graph({
      nodes: [node('a', 'intake', 'kroker', 'done'), node('b', 'code', 'harness', targetStatus)],
      edges: [{ from: 'a', to: 'b', kind: 'stage', traversed: true }],
      outcome_sinks: [],
    })
    const { edges } = toRunCanvas(g, {})
    expect(edges).toHaveLength(1)
    expect(edges[0].key).toBe('a>b')
    expect(edges[0].run?.state).toBe(state)
    expect(edges[0].run?.dashed ?? false).toBe(false)
  })

  it('a stage edge not traversed is idle', () => {
    const g = graph({
      nodes: [node('a', 'intake', 'kroker', 'done'), node('b', 'code', 'harness', 'active')],
      edges: [{ from: 'a', to: 'b', kind: 'stage', traversed: false }],
      outcome_sinks: [],
    })
    const { edges } = toRunCanvas(g, {})
    expect(edges[0].run?.state).toBe('idle')
  })

  it('a revise edge is backward and dashed, waiting when traversed, idle otherwise', () => {
    const forward = graph({
      nodes: [
        node('code', 'code', 'harness', 'done'),
        node('review', 'review', 'kroker', 'blocked'),
      ],
      edges: [
        { from: 'code', to: 'review', kind: 'stage', traversed: true },
        { from: 'review', to: 'code', kind: 'revise', traversed: false },
      ],
      outcome_sinks: [],
    })
    const { edges } = toRunCanvas(forward, {})
    const revise = edges.find((e) => e.key === 'review>code:revise')!
    expect(revise).toBeTruthy()
    expect(revise.backward).toBe(true)
    expect(revise.run?.state).toBe('idle')
    expect(revise.run?.dashed).toBe(true)

    const traversed = toRunCanvas(
      graph({
        nodes: [
          node('code', 'code', 'harness', 'active'),
          node('review', 'review', 'kroker', 'blocked'),
        ],
        edges: [
          { from: 'code', to: 'review', kind: 'stage', traversed: true },
          { from: 'review', to: 'code', kind: 'revise', traversed: true },
        ],
        outcome_sinks: [],
      }),
      {},
    )
    const taken = traversed.edges.find((e) => e.key === 'review>code:revise')!
    expect(taken.run?.state).toBe('waiting')
    expect(taken.run?.dashed).toBe(true)
  })

  it('the revise note names the limit when the shipped document carries it', () => {
    const g = graph({
      nodes: [
        node('code', 'code', 'harness', 'active'),
        node('review', 'review', 'kroker', 'blocked'),
      ],
      edges: [{ from: 'review', to: 'code', kind: 'revise', traversed: false }],
      outcome_sinks: [],
    })
    const limited = toRunCanvas(g, { 'review>code': 2 })
    const revise = limited.edges.find((e) => e.key === 'review>code:revise')!
    expect(revise.note).toBe('revise · max 2 · then escalated')

    const unlimited = toRunCanvas(g, {})
    expect(unlimited.edges.find((e) => e.key === 'review>code:revise')!.note).toBe(
      'revise · then escalated',
    )
  })

  it('the tooltip carries title, from, to and state; from keeps the port only when named', () => {
    const named = graph({
      nodes: [
        node('a', 'intake', 'kroker', 'done', ['review']),
        node('b', 'code', 'harness', 'active'),
      ],
      edges: [{ from: 'a', to: 'b', kind: 'stage', traversed: true }],
      outcome_sinks: [],
    })
    const { edges } = toRunCanvas(named, {})
    expect(edges[0].tooltip).toEqual({
      title: 'stage',
      from: 'a.review',
      to: 'b',
      state: 'taken',
    })

    const bare = toRunCanvas(
      graph({
        nodes: [node('a', 'intake', 'kroker', 'done'), node('b', 'code', 'harness', 'active')],
        edges: [{ from: 'a', to: 'b', kind: 'stage', traversed: false }],
        outcome_sinks: [],
      }),
      {},
    )
    expect(bare.edges[0].tooltip).toEqual({
      title: 'stage',
      from: 'a',
      to: 'b',
      state: 'not taken',
    })
  })

  it('four sink nodes with the contract captions, lit only on a closed run naming them', () => {
    const open = toRunCanvas(graph(), {})
    const openByKey = new Map(open.nodes.map((n) => [n.key, n]))
    for (const key of ['sink:completed', 'sink:rejected', 'sink:failed', 'sink:escalated']) {
      expect(openByKey.get(key)?.kind).toBe('sink')
      expect(openByKey.get(key)?.ports.some((p) => p.side === 'in' && p.label === '')).toBe(true)
      expect(openByKey.get(key)?.sink?.lit).toBe(false)
    }
    expect(openByKey.get('sink:completed')?.sink?.sub).toBe("the last node's port fired")
    expect(openByKey.get('sink:rejected')?.sink?.sub).toBe('a reject verdict')
    expect(openByKey.get('sink:failed')?.sink?.sub).toBe('a node failed and the run halted')
    expect(openByKey.get('sink:escalated')?.sink?.sub).toBe('revise past its max')

    const closed = toRunCanvas(graph({ execution_closed: true, close_status: 'completed' }), {})
    const closedByKey = new Map(closed.nodes.map((n) => [n.key, n]))
    expect(closedByKey.get('sink:completed')?.sink?.lit).toBe(true)
    expect(closedByKey.get('sink:rejected')?.sink?.lit).toBe(false)
    expect(closedByKey.get('sink:failed')?.sink?.lit).toBe(false)
    expect(closedByKey.get('sink:escalated')?.sink?.lit).toBe(false)
  })

  it('the sink wires run from the outcome sinks with their states and dashes', () => {
    const g = graph({
      nodes: [node('review', 'review', 'kroker', 'pending', ['done'])],
      edges: [],
      outcome_sinks: ['review'],
    })
    const { edges } = toRunCanvas(g, {})
    const byKey = new Map(edges.map((e) => [e.key, e]))
    expect(byKey.get('review>sink:completed')?.run?.state).toBe('idle')
    expect(byKey.get('review>sink:completed')?.run?.dashed ?? false).toBe(false)
    expect(byKey.get('review>sink:rejected')?.run?.state).toBe('failed')
    expect(byKey.get('review>sink:rejected')?.run?.dashed).toBe(true)
    expect(byKey.get('review>sink:failed')?.run?.state).toBe('failed')
    expect(byKey.get('review>sink:failed')?.run?.dashed).toBe(true)
    expect(byKey.get('review>sink:escalated')?.run?.state).toBe('waiting')
    expect(byKey.get('review>sink:escalated')?.run?.dashed).toBe(true)
    for (const edge of byKey.values()) {
      expect(edge.tooltip).toBeUndefined()
    }
  })

  it('an edge naming a node the graph does not have is dropped', () => {
    const g = graph({
      nodes: [node('a', 'intake', 'kroker', 'done')],
      edges: [
        { from: 'a', to: 'ghost', kind: 'stage', traversed: false },
        { from: 'ghost', to: 'a', kind: 'stage', traversed: false },
      ],
      outcome_sinks: [],
    })
    const { edges } = toRunCanvas(g, {})
    expect(edges).toHaveLength(0)
  })

  it('an empty graph draws no sinks', () => {
    const { nodes } = toRunCanvas(graph({ nodes: [], edges: [], outcome_sinks: [] }), {})
    expect(nodes.filter((n) => n.kind === 'sink')).toHaveLength(0)
    expect(nodes.every((n) => CANVAS_NODE_KEYS.every((k) => n.key !== k))).toBe(true)
  })

  it('an outcome_sinks id that is not a node draws no wire', () => {
    const { edges } = toRunCanvas(graph({ outcome_sinks: ['not-a-node'] }), {})
    expect(edges.filter((e) => e.key.includes('sink:'))).toHaveLength(0)
  })
})
