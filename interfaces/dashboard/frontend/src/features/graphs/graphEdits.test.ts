import { describe, expect, it } from 'vitest'
import type { components } from '../../api/generated/control-plane/schema'
import { canConnect, connect, nextId, removeEdge, removeNode, setMax } from './graphEdits'

// T1805 RED: the design editor's pure edits (v14 §5.3; FR-FAC-020). Every
// function answers a new document and touches nothing in place; the view
// re-validates (POST /graphs/validate) and stacks the undo around them.

type GraphDocument = components['schemas']['GraphDocument']

const port = (direction: 'in' | 'out', name: string, payload: string) => ({
  direction,
  name,
  payload,
})

const doc = (overrides: Partial<GraphDocument> = {}): GraphDocument =>
  ({
    sha: 'sha256:d51a',
    nodes: [
      { id: 'n1', type: 'trigger', ports: [port('out', 'out', 'user')] },
      {
        id: 'n2',
        type: 'gate',
        ports: [port('in', 'in', 'user'), port('out', 'out', 'user')],
      },
      { id: 'n3', type: 'terminal', ports: [port('in', 'in', 'data')] },
    ],
    edges: [],
    ...overrides,
  }) as GraphDocument

const OUT_N1 = { node: 'n1', port: 'out' }
const OUT_N2 = { node: 'n2', port: 'out' }
const IN_N2 = { node: 'n2', port: 'in' }
const IN_N3 = { node: 'n3', port: 'in' }

describe('graphEdits', () => {
  it('canConnect is true only for an out-port into an in-port of the same payload with no edge yet', () => {
    expect(canConnect(doc(), OUT_N1, IN_N2)).toBe(true)
    // payload names differ
    expect(canConnect(doc(), OUT_N2, IN_N3)).toBe(false)
    // the source has no such out-port
    expect(canConnect(doc(), { node: 'n1', port: 'approve' }, IN_N2)).toBe(false)
    // the target has no such in-port
    expect(canConnect(doc(), OUT_N1, { node: 'n1', port: 'in' })).toBe(false)
    // an in-port is not a source
    expect(canConnect(doc(), { node: 'n2', port: 'in' }, IN_N3)).toBe(false)
    // the wire's edges carry no ports: one edge from -> to, ever
    expect(canConnect(connect(doc(), OUT_N1, IN_N2), OUT_N1, IN_N2)).toBe(false)
  })

  it('connect adds the edge without a max and leaves the given doc alone', () => {
    const before = doc()
    const next = connect(before, OUT_N1, IN_N2)
    expect(next.edges).toEqual([{ from: 'n1', to: 'n2' }])
    expect('max_traversals' in next.edges[0]).toBe(false)
    expect(before.edges).toHaveLength(0)
    expect(next.nodes.map((n) => n.id)).toEqual(['n1', 'n2', 'n3'])
  })

  it('removeNode drops the node and every edge touching it', () => {
    const d = doc({
      edges: [
        { from: 'n1', to: 'n2' },
        { from: 'n2', to: 'n3' },
        { from: 'n1', to: 'n3' },
      ],
    })
    const next = removeNode(d, 'n2')
    expect(next.nodes.map((n) => n.id)).toEqual(['n1', 'n3'])
    expect(next.edges).toEqual([{ from: 'n1', to: 'n3' }])
    expect(d.edges).toHaveLength(3)
  })

  it('removeEdge drops only the edge at the index', () => {
    const d = doc({
      edges: [
        { from: 'n1', to: 'n2' },
        { from: 'n1', to: 'n3' },
      ],
    })
    expect(removeEdge(d, 0).edges).toEqual([{ from: 'n1', to: 'n3' }])
    expect(removeEdge(d, 1).edges).toEqual([{ from: 'n1', to: 'n2' }])
    expect(d.edges).toHaveLength(2)
  })

  it('setMax bounds the count to 1..9 and null removes it', () => {
    const d = doc({ edges: [{ from: 'n1', to: 'n2', max_traversals: 3 }] })
    expect(setMax(d, 0, 7).edges[0].max_traversals).toBe(7)
    expect(setMax(d, 0, 9).edges[0].max_traversals).toBe(9)
    expect(setMax(d, 0, 1).edges[0].max_traversals).toBe(1)
    expect('max_traversals' in setMax(d, 0, null).edges[0]).toBe(false)
    // outside 1..9, or at an index with no edge, the doc does not change
    expect(setMax(d, 0, 0).edges[0].max_traversals).toBe(3)
    expect(setMax(d, 0, 10).edges[0].max_traversals).toBe(3)
    expect(setMax(d, 5, 2).edges[0].max_traversals).toBe(3)
    expect(d.edges[0].max_traversals).toBe(3)
  })

  it('nextId keeps counting from the node count and never collides', () => {
    expect(nextId(doc(), 'intake')).toBe('intake_4')
    const crowded = doc({
      nodes: [doc().nodes[0], { id: 'intake_3', type: 'gate', ports: [] }],
    })
    expect(nextId(crowded, 'intake')).toBe('intake_4')
    expect(nextId(crowded, 'review')).toBe('review_3')
  })
})
