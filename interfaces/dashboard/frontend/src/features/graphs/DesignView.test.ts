import { describe, it, expect, beforeAll, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import DesignView from './DesignView.vue'
import GraphCanvas from '@kroker/ui/components/graph_canvas/GraphCanvas.vue'
import NodePalette from '@kroker/ui/components/node_palette/NodePalette.vue'
import type { components } from '../../api/generated/control-plane/schema'

// T1805 RED: the design view rebuild (v14 §5.3; FR-FAC-020). Three columns —
// palette 264, the canvas between, the aside 372 — a toolbar over the design
// system canvas (editable, controls, grid), and the canvas events driving
// the edits. The old node list, edge list and connect selects are retired.
// The canvas is driven by emitting on the GraphCanvas component directly.

type GraphDocument = components['schemas']['GraphDocument']

const server = useMswServer()

const SHA = 'sha256:497efd86fd91928395e879ff72f3d9f4d6228eacbc6a8040168d2d2d58ab8360'
const DOC_ROUTE = `*/api/v1/graphs/${SHA}`

beforeAll(() => {
  // vue-flow needs a ResizeObserver, which jsdom does not have
  globalThis.ResizeObserver ??= class {
    observe() {
      /* no-op */
    }
    unobserve() {
      /* no-op */
    }
    disconnect() {
      /* no-op */
    }
  } as unknown as typeof ResizeObserver
})

beforeEach(() => {
  setActivePinia(createPinia())
})

const VALID_OK = {
  valid: true,
  checks: [
    'reachability',
    'port compatibility',
    'required in-ports',
    'bounded cycles',
    'references resolve',
    'gate shape',
    'path to a terminal outcome',
    'role models',
  ].map((name) => ({ name, passed: true })),
}

const port = (direction: 'in' | 'out', name: string, payload: string) => ({
  direction,
  name,
  payload,
})

const docOf = (nodes: GraphDocument['nodes'], edges: GraphDocument['edges']): GraphDocument =>
  ({ sha: SHA, nodes, edges }) as GraphDocument

// today's msw document is n1 -> n2 (max 3); these are the alternates
const OPEN_DOC = docOf(
  [
    { id: 'n1', type: 'trigger', ports: [port('out', 'out', 'user')] },
    {
      id: 'n2',
      type: 'gate',
      ports: [port('in', 'in', 'user'), port('out', 'out', 'user')],
    },
  ],
  [],
)
const MISMATCH_DOC = docOf(
  [
    { id: 'n1', type: 'trigger', ports: [port('out', 'out', 'user')] },
    {
      id: 'n2',
      type: 'gate',
      ports: [port('in', 'in', 'data'), port('out', 'out', 'user')],
    },
  ],
  [],
)
const CYCLE_DOC = docOf(
  [
    { id: 'n1', type: 'trigger', ports: [port('out', 'out', 'user')] },
    {
      id: 'n2',
      type: 'gate',
      ports: [port('in', 'in', 'user'), port('out', 'out', 'user')],
    },
  ],
  [
    { from: 'n1', to: 'n2' },
    { from: 'n2', to: 'n1' },
  ],
)
const CAPPED_DOC = docOf(CYCLE_DOC.nodes, [
  { from: 'n1', to: 'n2' },
  { from: 'n2', to: 'n1', max_traversals: 9 },
])
const CROWDED_DOC = docOf(
  [
    { id: 'n1', type: 'trigger', ports: [port('out', 'out', 'user')] },
    {
      id: 'intake_3',
      type: 'gate',
      ports: [port('in', 'in', 'user'), port('out', 'out', 'user')],
    },
  ],
  [],
)

async function mountDesign(isAgent = false, query = '', attach = false) {
  const auth = useAuthStore()
  auth.me = {
    principal: {
      kind: isAgent ? 'agent_session' : 'person',
      id: isAgent ? 'agent-1' : 'dana',
    },
    projects: [],
    preferences: {},
  }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/graphs/:sha', component: DesignView, props: true },
      { path: '/graphs', component: { template: '<div />' } },
      { path: '/factory', component: { template: '<div />' } },
      { path: '/work', component: { template: '<div />' } },
    ],
  })
  await router.push(`/graphs/${SHA}${query}`)
  await router.isReady()
  const w = mount(
    DesignView,
    attach
      ? { props: { sha: SHA }, global: { plugins: [router] }, attachTo: document.body }
      : { props: { sha: SHA }, global: { plugins: [router] } },
  )
  await flushPromises()
  return { w, router }
}

const canvasOf = (w: Awaited<ReturnType<typeof mountDesign>>['w']) => w.findComponent(GraphCanvas)
const nodesOf = (w: Awaited<ReturnType<typeof mountDesign>>['w']) =>
  canvasOf(w).props('nodes') as Array<{
    key: string
    gate?: boolean
    position?: { x: number; y: number }
  }>
const edgesOf = (w: Awaited<ReturnType<typeof mountDesign>>['w']) =>
  canvasOf(w).props('edges') as Array<{ key: string; note?: string }>

describe('DesignView', () => {
  it('lays the toolbar over the editable canvas between the palette and the aside', async () => {
    const { w } = await mountDesign()
    expect(w.get('[data-testid="design-view"]').exists()).toBe(true)
    expect(w.get('[data-testid="design-toolbar"]').exists()).toBe(true)
    expect(w.get('[data-testid="design-palette"]').exists()).toBe(true)
    expect(w.get('[data-testid="design-canvas"]').exists()).toBe(true)
    expect(w.get('[data-testid="design-aside"]').exists()).toBe(true)
    const canvas = canvasOf(w)
    expect(canvas.props('editable')).toBe(true)
    expect(canvas.props('controls')).toBe(true)
    expect(canvas.props('grid')).toBe(true)
    expect(nodesOf(w).map((n) => n.key)).toEqual(['n1', 'n2'])
    expect(nodesOf(w).find((n) => n.key === 'n2')?.gate).toBe(true)
    expect(nodesOf(w).find((n) => n.key === 'n1')?.gate).toBe(false)
    expect(edgesOf(w).map((e) => e.key)).toEqual(['n1>n2'])
    expect(edgesOf(w)[0].note).toBe('max 3')
  })

  it('maps the catalog onto palette groups and the planned stage onto planned', async () => {
    const { w } = await mountDesign()
    const palette = w.findComponent(NodePalette)
    const groups = palette.props('groups') as Array<{
      title: string
      items: Array<{ key: string; right: string }>
    }>
    expect(groups.map((g) => g.title)).toEqual(['understand', 'design', 'ship'])
    expect(groups[0].items).toEqual([{ key: 'intake', right: 'coordinator' }])
    expect(groups[2].items).toEqual([{ key: 'deploy', right: 'coordinator' }])
    expect(palette.props('planned')).toEqual([{ key: 'simulate', right: 'builder' }])
  })

  it('the node list, the edge list and the connect selects are retired', async () => {
    const { w } = await mountDesign()
    for (const hook of [
      'node-n1',
      'edge-row-0',
      'edge-max-0',
      'connect-ports',
      'connect-from',
      'connect-to',
      'connect-submit',
    ]) {
      expect(w.find(`[data-testid="${hook}"]`).exists(), hook).toBe(false)
    }
  })

  it('from the factory it shows the back trail, else it does not (v14 §5.3)', async () => {
    const plain = await mountDesign()
    expect(plain.w.find('[data-testid="design-back"]').exists()).toBe(false)
    expect(plain.w.find('[data-testid="design-crumb"]').exists()).toBe(false)
    const { w } = await mountDesign(false, '?from=factory')
    expect(w.get('[data-testid="design-back"]').exists()).toBe(true)
    expect(w.get('[data-testid="design-crumb"]').text()).toBe('Factory · Pipeline · Detailed')
  })

  it('nothing is selected at load: the validation panel shows; a pick moves the aside', async () => {
    const { w } = await mountDesign()
    // nothing is selected on load: the validation panel shows first
    expect(w.find('[data-testid="node-inspector"]').exists()).toBe(false)
    expect(w.find('[data-testid="design-edge-editor"]').exists()).toBe(false)
    const panel = w.get('[data-testid="validation-panel"]')
    expect(panel.findAll('[data-testid="validation-check"]')).toHaveLength(8)
    // the panel is the ValidationPanel component now, not an inline aside
    expect(w.findComponent('[data-testid="validation-panel"]').exists()).toBe(true)
    await canvasOf(w).vm.$emit('select', 'n2')
    await flushPromises()
    expect(w.get('[data-testid="node-inspector"]').text()).toContain('n2')
    expect(w.find('[data-testid="validation-panel"]').exists()).toBe(false)
    // the toolbar's validation button clears the selection so the panel shows
    await w.get('[data-testid="design-valid"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="validation-panel"]').exists()).toBe(true)
    expect(w.find('[data-testid="node-inspector"]').exists()).toBe(false)
  })

  it('a node opens the inspector; its delete drops the node, re-validates, and undoes', async () => {
    const bodies: unknown[] = []
    server.use(
      http.post('*/api/v1/graphs/validate', async ({ request }) => {
        bodies.push(await request.json())
        return HttpResponse.json(VALID_OK)
      }),
    )
    const { w } = await mountDesign()
    await canvasOf(w).vm.$emit('select', 'n2')
    await flushPromises()
    expect(w.find('[data-testid="design-edge-editor"]').exists()).toBe(false)
    const inspector = w.findComponent('[data-testid="node-inspector"]')
    expect(inspector.exists()).toBe(true)
    // the view feeds the wire node, the port reads and no catalog info
    expect(inspector.props('node')).toMatchObject({ id: 'n2', type: 'gate' })
    expect(inspector.props('ports')).toEqual([
      { key: 'in:in', direction: 'in', name: 'in', payload: 'user', edges: 1 },
    ])
    // the msw catalog has no n2
    expect(inspector.props('info')).toBeNull()

    const before = bodies.length
    await inspector.get('[data-testid="inspector-delete"]').trigger('click')
    await flushPromises()
    expect(nodesOf(w).map((n) => n.key)).toEqual(['n1'])
    expect(edgesOf(w)).toHaveLength(0)
    expect(bodies.length).toBe(before + 1) // the removal re-validated
    expect(w.findComponent('[data-testid="validation-panel"]').exists()).toBe(true)

    await w.get('[data-testid="design-undo"]').trigger('click')
    await flushPromises()
    expect(nodesOf(w)).toHaveLength(2)
    expect(edgesOf(w)).toHaveLength(1)
  })

  it('the inspector names the step a catalog id came from', async () => {
    const { w } = await mountDesign()
    await w.get('[data-key="intake"]').trigger('click')
    await flushPromises()
    expect(canvasOf(w).props('selectedKey')).toBe('intake_3')
    const inspector = w.findComponent('[data-testid="node-inspector"]')
    expect(inspector.props('info')).toEqual({ stage: 'understand', who: 'coordinator' })
    expect(inspector.props('node')).toMatchObject({ id: 'intake_3', type: 'gate' })
  })

  it('the edge editor edits max_traversals with its stepper and its delete', async () => {
    const { w } = await mountDesign()
    await canvasOf(w).vm.$emit('select', 'n1>n2')
    await flushPromises()
    // an edge keeps today's DesignEdgeEditor; no inspector, no panel
    expect(w.findComponent('[data-testid="design-edge-editor"]').exists()).toBe(true)
    expect(w.find('[data-testid="node-inspector"]').exists()).toBe(false)
    expect(w.find('[data-testid="validation-panel"]').exists()).toBe(false)
    const editor = w.get('[data-testid="design-edge-editor"]')
    expect(editor.text()).toContain('Edge')
    expect(editor.text()).toContain('n1 → n2')
    // the doc's only edge is no back edge, yet it carries a value: 3
    expect(editor.text()).toContain('only a back edge may carry it')
    expect(w.get('[data-testid="edge-max-value"]').text()).toBe('3')
    await w.get('[data-testid="edge-max-inc"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="edge-max-value"]').text()).toBe('4')
    await w.get('[data-testid="edge-max-dec"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="edge-max-dec"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="edge-max-value"]').text()).toBe('2')
    await w.get('[data-testid="edge-delete"]').trigger('click')
    await flushPromises()
    expect(edgesOf(w)).toHaveLength(0)
    // the edit was undoable
    expect((w.get('[data-testid="design-undo"]').element as HTMLButtonElement).disabled).toBe(false)
  })

  it('a back edge steers to unset while a forward edge without a value cannot move', async () => {
    server.use(http.get(DOC_ROUTE, () => HttpResponse.json(CYCLE_DOC)))
    const { w } = await mountDesign()
    await canvasOf(w).vm.$emit('select', 'n2>n1')
    await flushPromises()
    const editor = w.get('[data-testid="design-edge-editor"]')
    expect(editor.text()).toContain('this edge closes a cycle; the router counts each traversal')
    expect(w.get('[data-testid="edge-max-value"]').text()).toBe('—')
    await w.get('[data-testid="edge-max-inc"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="edge-max-value"]').text()).toBe('1')
    await w.get('[data-testid="edge-max-inc"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="edge-max-value"]').text()).toBe('2')
    await w.get('[data-testid="edge-max-dec"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="edge-max-dec"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="edge-max-value"]').text()).toBe('—')

    await canvasOf(w).vm.$emit('select', 'n1>n2')
    await flushPromises()
    expect(w.get('[data-testid="edge-max-value"]').text()).toBe('—')
    expect((w.get('[data-testid="edge-max-inc"]').element as HTMLButtonElement).disabled).toBe(true)
    expect((w.get('[data-testid="edge-max-dec"]').element as HTMLButtonElement).disabled).toBe(true)
  })

  it('the back edge caps at nine', async () => {
    server.use(http.get(DOC_ROUTE, () => HttpResponse.json(CAPPED_DOC)))
    const { w } = await mountDesign()
    await canvasOf(w).vm.$emit('select', 'n2>n1')
    await flushPromises()
    expect(w.get('[data-testid="edge-max-value"]').text()).toBe('9')
    expect((w.get('[data-testid="edge-max-inc"]').element as HTMLButtonElement).disabled).toBe(true)
    expect((w.get('[data-testid="edge-max-dec"]').element as HTMLButtonElement).disabled).toBe(
      false,
    )
  })

  it('picking adds a gate node with user ports and selects it; planned adds nothing', async () => {
    const bodies: unknown[] = []
    server.use(
      http.post('*/api/v1/graphs/validate', async ({ request }) => {
        bodies.push(await request.json())
        return HttpResponse.json(VALID_OK)
      }),
    )
    const { w } = await mountDesign()
    await w.get('[data-testid="palette-planned-toggle"]').trigger('click')
    await w.get('[data-key="simulate"]').trigger('click')
    expect(w.get('[data-testid="design-notice"]').text()).toContain('not shipped')
    expect(nodesOf(w)).toHaveLength(2)

    await w.get('[data-key="intake"]').trigger('click')
    await flushPromises()
    expect(nodesOf(w).map((n) => n.key)).toEqual(['n1', 'n2', 'intake_3'])
    expect(canvasOf(w).props('selectedKey')).toBe('intake_3')
    expect(w.get('[data-testid="design-draft"]').attributes('data-dirty')).toBe('true')
    // the added node is a gate with in/out ports of payload user
    const last = bodies.at(-1) as {
      nodes: Array<{
        id: string
        ports: Array<{ direction: string; name: string; payload: string }>
      }>
    }
    expect(last.nodes.find((n) => n.id === 'intake_3')?.ports).toEqual([
      { direction: 'in', name: 'in', payload: 'user' },
      { direction: 'out', name: 'out', payload: 'user' },
    ])
  })

  it('a drop places the node at the drop point and the id never collides', async () => {
    const { w } = await mountDesign()
    await canvasOf(w).vm.$emit('drop-type', { type: 'intake', x: 200, y: 140 })
    await flushPromises()
    expect(nodesOf(w).map((n) => n.key)).toEqual(['n1', 'n2', 'intake_3'])
    expect(nodesOf(w).find((n) => n.key === 'intake_3')?.position).toEqual({ x: 200, y: 140 })
    expect(canvasOf(w).props('selectedKey')).toBe('intake_3')

    server.use(http.get(DOC_ROUTE, () => HttpResponse.json(CROWDED_DOC)))
    const { w: crowded } = await mountDesign()
    await canvasOf(crowded).vm.$emit('drop-type', { type: 'intake', x: 10, y: 10 })
    await flushPromises()
    const keys = nodesOf(crowded).map((n) => n.key)
    expect(keys).toContain('intake_4')
    expect(keys.filter((k) => k === 'intake_3')).toHaveLength(1)
  })

  it('a refused drop says why; a good connect adds the edge, re-validates, and undoes', async () => {
    const bodies: unknown[] = []
    server.use(
      http.post('*/api/v1/graphs/validate', async ({ request }) => {
        bodies.push(await request.json())
        return HttpResponse.json(VALID_OK)
      }),
    )
    const { w } = await mountDesign()
    // the msw document already carries n1 -> n2
    await canvasOf(w).vm.$emit('connect-refused', {
      from: { node: 'n1', port: 'out' },
      to: { node: 'n2', port: 'in' },
    })
    expect(w.get('[data-testid="design-notice"]').text()).toBe(
      'Port connection refused: these nodes are already connected.',
    )

    server.use(http.get(DOC_ROUTE, () => HttpResponse.json(MISMATCH_DOC)))
    const { w: mismatch } = await mountDesign()
    await canvasOf(mismatch).vm.$emit('connect-refused', {
      from: { node: 'n1', port: 'out' },
      to: { node: 'n2', port: 'in' },
    })
    expect(mismatch.get('[data-testid="design-notice"]').text()).toBe(
      'Port connection refused: payload "user" does not match "data".',
    )

    server.use(http.get(DOC_ROUTE, () => HttpResponse.json(OPEN_DOC)))
    const { w: open } = await mountDesign()
    const before = bodies.length
    await canvasOf(open).vm.$emit('connect', {
      from: { node: 'n1', port: 'out' },
      to: { node: 'n2', port: 'in' },
    })
    await flushPromises()
    expect(edgesOf(open).map((e) => e.key)).toEqual(['n1>n2'])
    expect(edgesOf(open)[0].note).toBeUndefined()
    expect(bodies.length).toBe(before + 1) // the edit re-validated
    const last = bodies.at(-1) as { edges: Array<Record<string, unknown>> }
    expect(last.edges).toEqual([{ from: 'n1', to: 'n2' }])
    await open.get('[data-testid="design-undo"]').trigger('click')
    await flushPromises()
    expect(edgesOf(open)).toHaveLength(0)
  })

  it('moving a node changes no document: no dirty, no undo, and the spot survives', async () => {
    const bodies: unknown[] = []
    server.use(
      http.post('*/api/v1/graphs/validate', async ({ request }) => {
        bodies.push(await request.json())
        return HttpResponse.json(VALID_OK)
      }),
    )
    const { w } = await mountDesign()
    const atLoad = bodies.length
    await canvasOf(w).vm.$emit('move', { key: 'n2', x: 120, y: 80 })
    await flushPromises()
    expect(w.get('[data-testid="design-draft"]').attributes('data-dirty')).toBe('false')
    expect((w.get('[data-testid="design-undo"]').element as HTMLButtonElement).disabled).toBe(true)
    expect(nodesOf(w).find((n) => n.key === 'n2')?.position).toEqual({ x: 120, y: 80 })
    expect(bodies).toHaveLength(atLoad) // the move validated nothing

    await w.get('[data-key="intake"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="design-draft"]').attributes('data-dirty')).toBe('true')
    await w.get('[data-testid="design-undo"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="design-draft"]').attributes('data-dirty')).toBe('false')
    expect(nodesOf(w).find((n) => n.key === 'n2')?.position).toEqual({ x: 120, y: 80 })
  })

  it('Mod+Z undoes, Mod+Shift+Z redoes, and typing fields are ignored', async () => {
    server.use(http.get(DOC_ROUTE, () => HttpResponse.json(OPEN_DOC)))
    // attached, so focus() can really move document.activeElement
    const { w } = await mountDesign(false, '', true)
    await w.get('[data-key="intake"]').trigger('click')
    await flushPromises()
    expect(nodesOf(w)).toHaveLength(3)

    const press = (target: EventTarget, init: KeyboardEventInit) =>
      target.dispatchEvent(new KeyboardEvent('keydown', init))
    press(document, { key: 'z', ctrlKey: true, cancelable: true })
    await flushPromises()
    expect(nodesOf(w)).toHaveLength(2)

    press(document, { key: 'z', metaKey: true, shiftKey: true, cancelable: true })
    await flushPromises()
    expect(nodesOf(w)).toHaveLength(3)

    // focus in the palette search: the key bubbles up from the field and is
    // ignored there
    const search = w.get('[data-testid="palette-search"]')
    ;(search.element as HTMLInputElement).focus()
    expect(document.activeElement).toBe(search.element)
    press(search.element, { key: 'z', ctrlKey: true, bubbles: true, cancelable: true })
    await flushPromises()
    expect(nodesOf(w)).toHaveLength(3)
    press(search.element, { key: 'Backspace', bubbles: true, cancelable: true })
    await flushPromises()
    expect(nodesOf(w)).toHaveLength(3)
    w.unmount()
  })

  it('the canvas remove event drops the node and its edges', async () => {
    const { w } = await mountDesign() // the msw document is n1 -> n2 (max 3)
    await canvasOf(w).vm.$emit('remove', { kind: 'node', key: 'n2' })
    await flushPromises()
    expect(nodesOf(w).map((n) => n.key)).toEqual(['n1'])
    expect(edgesOf(w)).toHaveLength(0)
    await w.get('[data-testid="design-undo"]').trigger('click')
    await flushPromises()
    expect(nodesOf(w)).toHaveLength(2)
    expect(edgesOf(w)).toHaveLength(1)
  })

  it('run refuses a dirty draft, then an invalid graph, with their sentences', async () => {
    const { w } = await mountDesign()
    await w.get('[data-key="intake"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="design-run"]').trigger('click')
    expect(w.get('[data-testid="design-run-prompt"]').text()).toBe(
      'Save version before running this graph.',
    )

    // clean again: the default msw validation answers two failed checks
    await w.get('[data-testid="design-undo"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="design-run"]').trigger('click')
    expect(w.get('[data-testid="design-run-prompt"]').text()).toBe(
      'Fix the validation errors before running.',
    )
  })

  it('a clean valid run navigates to /work', async () => {
    server.use(http.post('*/api/v1/graphs/validate', () => HttpResponse.json(VALID_OK)))
    const { w, router } = await mountDesign()
    await w.get('[data-testid="design-run"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/work')
  })

  it('an agent principal gets no save; the canvas stays editable for drafting (rule 15)', async () => {
    const { w } = await mountDesign(true)
    expect(w.find('[data-testid="design-save"]').exists()).toBe(false)
    // drafting is local: the agent can still draw the draft it cannot save
    expect(canvasOf(w).props('editable')).toBe(true)
  })
})
