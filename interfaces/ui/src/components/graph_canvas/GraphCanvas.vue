<script setup lang="ts">
// One renderer, two modes (E-76 spec §8-§10, FR-1205). Renders display
// primitives only; decides no legality. The single connection rule it runs
// is the caller's `connectable` (GRAPH_CANVAS-6).
import { computed, ref, shallowRef, watch } from 'vue'
import { VueFlow, BaseEdge, EdgeLabelRenderer, getBezierPath, useVueFlow } from '@vue-flow/core'
import type { Connection, Edge, EdgeProps, Node, NodeDragEvent } from '@vue-flow/core'
import {
  CANVAS_STATUSES,
  type CanvasEdge,
  type CanvasNode,
  type Point,
  type PortRef,
} from './types'
import { backwardPath, isFinitePoint, layoutGraph, NODE_WIDTH } from './graph_layout'
import { acceptConnection, handleId, toPortRefs } from './connection'
import EdgeTooltip from './EdgeTooltip.vue'
import GraphControls from './GraphControls.vue'
import GraphNode from './GraphNode.vue'

const props = withDefaults(
  defineProps<{
    nodes: CanvasNode[]
    edges: CanvasEdge[]
    editable?: boolean
    connectable?: (from: PortRef, to: PortRef) => boolean
    selectedKey?: string | null
    tidyRequest?: number
    /** 018 data-model §4.1 (S3): edge payloads on every edge, not only selected or revise loops. */
    showPayloads?: boolean
    /** 018 data-model §4.1 (S3): mark terminal stages (nodes with no outgoing edge). */
    showTerminals?: boolean
    /** 018 data-model §4.1 (S3): the dot grid behind the canvas. */
    grid?: boolean
    /** v14 §5.1: the zoom and fit cluster at the canvas's foot. */
    controls?: boolean
  }>(),
  {
    editable: false,
    connectable: () => false,
    selectedKey: null,
    tidyRequest: 0,
    showPayloads: false,
    showTerminals: false,
    grid: false,
    controls: false,
  },
)

const emit = defineEmits<{
  (e: 'connect', v: { from: PortRef; to: PortRef }): void
  (e: 'connect-refused', v: { from: PortRef; to: PortRef }): void
  (e: 'move', v: { key: string } & Point): void
  (e: 'remove', v: { kind: 'node' | 'edge'; key: string }): void
  (e: 'select', key: string | null): void
  (e: 'drop-type', v: { type: string } & Point): void
  (e: 'layout-failed', message: string): void
}>()

// v14 §5.1 (T1802): how the run stands on an edge. The flow store is
// shared with <VueFlow> by id, so the controls read the viewport it holds.
const flowId = `graph-canvas-${Math.random().toString(36).slice(2, 10)}`
const flow = useVueFlow(flowId)
// vue-flow's own fit on init may enlarge the graph past its size; the canvas
// fits as its Fit button does, never above 100% (the later transform wins).
function fitToView(): void {
  void flow.fitView({ padding: 0.1, maxZoom: 1, duration: 0 })
}
const RUN_COLOURS = {
  idle: 'var(--edge)',
  active: 'var(--status-running)',
  done: 'var(--status-done)',
  waiting: 'var(--status-waiting)',
  failed: 'var(--status-failed)',
} as const
const hoveredEdge = ref<string | null>(null)
// The hovered edge's midpoint in flow coordinates, taken as the pointer enters.
const hoveredSpot = ref<Spot | null>(null)
function hoverEdge(key: string, spot: Spot): void {
  hoveredEdge.value = key
  hoveredSpot.value = spot
}
function leaveEdge(): void {
  hoveredEdge.value = null
  hoveredSpot.value = null
}
function runClassOf(key: string): Record<string, boolean> {
  const run = edgeByKey.value.get(key)?.run
  return run ? { [`is-${run.state}`]: true, 'is-dashed': run.dashed === true } : {}
}
// The marker's id: the edge key, cut to what a url() carries safely.
const arrowKey = (key: string): string => key.replace(/[^a-zA-Z0-9_-]/g, '_')
const arrowColour = (key: string): string =>
  RUN_COLOURS[edgeByKey.value.get(key)?.run?.state ?? 'idle']
// Chips and the tooltip sit on the edge's own midpoint (P:327, P:393).
type Spot = { x: number; y: number }
const atLabel = (p: Spot): Record<string, string> => ({
  position: 'absolute',
  transform: 'translate(-50%, -50%)',
  left: `${p.x}px`,
  top: `${p.y}px`,
})
const aboveLabel = (p: Spot): Record<string, string> => ({
  position: 'absolute',
  transform: 'translate(-50%, -100%) translateY(-10px)',
  left: `${p.x}px`,
  top: `${p.y}px`,
})
const forwardLabel = (edge: EdgeProps): Spot => {
  const [, x, y] = getBezierPath(edge)
  return { x, y }
}
const backwardLabel = (edge: EdgeProps): Spot => {
  const [, x, y] = backwardPath(edge.sourceX, edge.sourceY, edge.targetX, edge.targetY)
  return { x, y }
}
const hoveredTip = computed(() =>
  hoveredEdge.value ? (edgeByKey.value.get(hoveredEdge.value) ?? null) : null,
)
// The card is drawn at the canvas's root, above the nodes and never scaled
// (v14 §5.1; P:393): its place is the edge's midpoint through the viewport's
// transform, so it follows a pan or a zoom while it shows.
const tooltipAt = computed(() => {
  const spot = hoveredSpot.value
  if (!spot) return undefined
  const { x, y, zoom } = flow.viewport.value
  // The card is 270px wide: it stays whole inside the canvas, whichever edge it names.
  const half = 143
  const width = root.value?.clientWidth ?? 0
  const at = spot.x * zoom + x
  const left = width > 2 * half ? Math.min(Math.max(at, half), width - half) : at
  return aboveLabel({ x: left, y: spot.y * zoom + y })
})
const laid = ref<Record<string, Point>>({})
const backwardKeys = computed(
  () => new Set(props.edges.filter((e) => e.backward).map((e) => e.key)),
)

function relayout(all: boolean) {
  const result = layoutGraph(props.nodes, props.edges, { all, backwardKeys: backwardKeys.value })
  if (result.failed) emit('layout-failed', result.failed)
  laid.value = all ? result.positions : { ...laid.value, ...result.positions }
  if (props.editable) {
    // Positions the layout chose become cosmetic data (spec §8.4).
    for (const [key, p] of Object.entries(result.positions)) emitMove(key, p)
  }
}

function emitMove(key: string, p: Point) {
  // GRAPH_CANVAS-8: never a non-finite coordinate, never an unknown key.
  if (!isFinitePoint(p) || !props.nodes.some((n) => n.key === key)) return
  emit('move', { key, x: p.x, y: p.y })
}

watch(
  () =>
    props.nodes
      .filter((n) => !isFinitePoint(n.position) && !laid.value[n.key])
      .map((n) => n.key)
      .join('|'),
  (missing) => {
    if (missing) relayout(false)
  },
  { immediate: true },
)
watch(
  () => props.tidyRequest,
  (v, old) => {
    if (v !== old) relayout(true)
  },
)

// Decorations (status, metrics, counters, issue counts) are read by the slot
// templates from these maps. vue-flow's own element arrays below change ONLY
// when structure changes: replacing them on every run-state tick drops the
// measured handle bounds and the edges with them (verified 2026-09-14,
// @vue-flow/core 1.48.2).
// GRAPH_CANVAS-4: an unknown status is a product fault, not a default.
// Checked synchronously at setup (so mounting fails) and on every update.
function assertStatuses(nodes: readonly CanvasNode[]) {
  for (const n of nodes) {
    if (n.status !== undefined && !CANVAS_STATUSES.includes(n.status)) {
      throw new Error(`GraphCanvas: unknown status "${n.status}" for node "${n.key}"`)
    }
  }
}
assertStatuses(props.nodes)
watch(() => props.nodes, assertStatuses)
const nodeByKey = computed(() => new Map(props.nodes.map((n) => [n.key, n])))
const edgeByKey = computed(() => new Map(props.edges.map((e) => [e.key, e])))

// 018 data-model §4.1: a payload shows under the toggle, the selection,
// or on a revise loop (backward) — never otherwise.
function payloadVisible(key: string): boolean {
  const e = edgeByKey.value.get(key)
  if (!e || e.payload === undefined) return false
  return props.showPayloads || props.selectedKey === key || e.backward
}

// 018 data-model §4.1: terminal stages are nodes with no outgoing edge.
const terminalKeys = computed(
  () =>
    new Set(
      props.nodes.filter((n) => !props.edges.some((e) => e.from.node === n.key)).map((n) => n.key),
    ),
)

const flowNodes = shallowRef<Node[]>([])
const flowEdges = shallowRef<Edge[]>([])

// 018 T033: vue-flow does not apply node ADDITIONS after its initial render
// (the run view's outcome sinks arrive with the first final state, after the
// graph). A changed element KEY SET remounts the flow; decoration-only
// updates (statuses, metrics, counters — GRAPH_CANVAS-9) keep the key and
// with it the mounted element list.
const structureKey = computed(
  () => `${props.nodes.map((n) => n.key).join('|')}#${props.edges.map((e) => e.key).join('|')}`,
)

const positionOf = (n: CanvasNode): Point =>
  isFinitePoint(n.position) ? n.position : (laid.value[n.key] ?? { x: 0, y: 0 })

watch(
  () =>
    JSON.stringify([
      props.editable,
      props.nodes.map((n) => [n.key, positionOf(n), n.ports, n.readonly ?? false]),
    ]),
  () => {
    flowNodes.value = props.nodes.map((n) => ({
      id: n.key,
      type: 'kroker',
      position: positionOf(n),
      data: { key: n.key },
      draggable: props.editable,
    }))
  },
  { immediate: true },
)
watch(
  () => JSON.stringify(props.edges.map((e) => [e.key, e.from, e.to, e.backward])),
  () => {
    flowEdges.value = props.edges.map((e) => ({
      id: e.key,
      type: e.backward ? 'backward' : 'forward',
      source: e.from.node,
      sourceHandle: handleId('out', e.from.port),
      target: e.to.node,
      targetHandle: handleId('in', e.to.port),
      data: { key: e.key },
    }))
  },
  { immediate: true },
)

const edgeText = (key: string): string | undefined => {
  const e = edgeByKey.value.get(key)
  if (!e) return undefined
  return e.counter ? `${e.counter.used}/${e.counter.max}` : e.label
}

const accepts = (c: Connection) => acceptConnection(props.editable, props.connectable, c)
// vue-flow runs this over every edge it is handed, not over a drag alone: an
// edge of the graph itself is not the caller's to judge again (GRAPH_CANVAS-18).
const valid = (c: Connection & { id?: string }) =>
  (c.id !== undefined && edgeByKey.value.has(c.id)) || accepts(c)

// An editable canvas takes a change in place and fits only once, so the
// person's pan and zoom hold while they draw.
let fitted = false
function onNodesReady(): void {
  if (props.editable && fitted) return
  fitted = true
  fitToView()
}

function onConnect(c: Connection) {
  // The fence (GRAPH_CANVAS-6) decides acceptance; a fenced drop in edit
  // mode is REPORTED (connect-refused) so the caller can say why — the
  // component itself still evaluates no rule of its own.
  if (accepts(c)) emit('connect', toPortRefs(c))
  else if (props.editable) emit('connect-refused', toPortRefs(c))
}

function onDragStop(ev: NodeDragEvent) {
  if (!props.editable) return
  for (const n of ev.nodes) emitMove(n.id, n.position)
}

// vue-flow writes `tabIndex` on the edge's SVG group, and SVG attribute names
// are case-sensitive, so the edge takes no focus until the name is right.
const vFocusableEdge = {
  mounted(el: SVGGElement): void {
    el.closest('.vue-flow__edge')?.setAttribute('tabindex', '0')
  },
}

/** Enter or Space on a focused node or edge selects it, as a click does. */
function selectFocused(ev: KeyboardEvent): void {
  const target = ev.target as HTMLElement
  // a control inside a node keeps its own Enter
  if (target.closest('button, a, input, select, textarea')) return
  const id = target.closest<HTMLElement>('.vue-flow__node, .vue-flow__edge')?.dataset.id
  if (!id) return
  ev.preventDefault()
  emit('select', id)
}

function onKey(ev: KeyboardEvent) {
  if (ev.key === 'Enter' || ev.key === ' ') return selectFocused(ev)
  if (!props.editable || !props.selectedKey) return
  if (ev.key !== 'Delete' && ev.key !== 'Backspace') return
  const kind = props.nodes.some((n) => n.key === props.selectedKey) ? 'node' : 'edge'
  emit('remove', { kind, key: props.selectedKey })
}

const root = ref<HTMLElement | null>(null)
function onDrop(ev: DragEvent) {
  if (!props.editable) return
  const type = ev.dataTransfer?.getData('application/x-kroker-node-type')
  if (!type || !root.value) return
  const box = root.value.getBoundingClientRect()
  // Into the flow's own coordinates: the graph may be panned or zoomed.
  const { x, y, zoom } = flow.viewport.value
  const p = {
    x: (ev.clientX - box.left - x) / zoom - NODE_WIDTH / 2,
    y: (ev.clientY - box.top - y) / zoom - 20,
  }
  if (isFinitePoint(p)) emit('drop-type', { type, ...p })
}

defineExpose({ relayout })
</script>

<template>
  <div
    ref="root"
    class="cmp-graph-canvas"
    :class="{ 'is-editable': editable, 'cmp-graph-canvas--grid': grid }"
    tabindex="0"
    data-testid="graph-canvas"
    @keydown="onKey"
    @dragover.prevent
    @drop.prevent="onDrop"
  >
    <VueFlow
      :id="flowId"
      :key="editable ? 'draft' : structureKey"
      :nodes="flowNodes"
      :edges="flowEdges"
      :nodes-draggable="editable"
      :nodes-connectable="editable"
      :elements-selectable="true"
      :delete-key-code="null"
      :is-valid-connection="valid"
      :fit-view-on-init="true"
      :min-zoom="0.2"
      @nodes-initialized="onNodesReady"
      @connect="onConnect"
      @node-drag-stop="onDragStop"
      @node-click="(e) => emit('select', e.node.id)"
      @edge-click="(e) => emit('select', e.edge.id)"
      @pane-click="emit('select', null)"
    >
      <template #node-kroker="{ id }">
        <GraphNode
          v-if="nodeByKey.get(id)"
          :node="nodeByKey.get(id)!"
          :selected="id === selectedKey"
          :editable="editable"
          :terminal="showTerminals && terminalKeys.has(id)"
        >
          <template #node-extra="{ nodeKey }">
            <slot name="node-extra" :node-key="nodeKey" />
          </template>
        </GraphNode>
      </template>

      <template #edge-forward="edge">
        <g
          v-focusable-edge
          class="cmp-graph-edge"
          :class="[
            {
              'has-issues': (edgeByKey.get(edge.id)?.issueCount ?? 0) > 0,
              'is-selected': edge.id === selectedKey,
            },
            runClassOf(edge.id),
          ]"
          data-testid="graph-edge"
          :data-key="edge.id"
          @mouseenter="hoverEdge(edge.id, forwardLabel(edge))"
          @mouseleave="leaveEdge"
        >
          <BaseEdge
            :id="edge.id"
            :path="getBezierPath(edge)[0]"
            :label-x="getBezierPath(edge)[1]"
            :label-y="getBezierPath(edge)[2]"
            :label="edgeText(edge.id)"
            :marker-end="`url(#graph-arrow-${arrowKey(edge.id)}`"
          />
          <defs>
            <marker
              :id="`graph-arrow-${arrowKey(edge.id)}`"
              viewBox="0 0 10 10"
              refX="9"
              refY="5"
              markerWidth="8"
              markerHeight="8"
              markerUnits="userSpaceOnUse"
              orient="auto"
            >
              <path d="M0 0 L10 5 L0 10 z" :style="{ fill: arrowColour(edge.id) }" />
            </marker>
          </defs>
          <EdgeLabelRenderer>
            <div
              v-if="payloadVisible(edge.id)"
              class="edge-chip"
              data-testid="edge-payload"
              :style="atLabel(forwardLabel(edge))"
            >
              {{ edgeByKey.get(edge.id)!.payload }}
            </div>
            <div
              v-if="edgeByKey.get(edge.id)?.note"
              class="edge-note"
              data-testid="edge-note"
              :style="atLabel(forwardLabel(edge))"
            >
              {{ edgeByKey.get(edge.id)!.note }}
            </div>
          </EdgeLabelRenderer>
        </g>
      </template>

      <template #edge-backward="edge">
        <g
          v-focusable-edge
          class="cmp-graph-edge cmp-graph-edge-backward"
          :class="[
            {
              'has-issues': (edgeByKey.get(edge.id)?.issueCount ?? 0) > 0,
              'is-selected': edge.id === selectedKey,
            },
            runClassOf(edge.id),
          ]"
          data-testid="graph-edge"
          :data-key="edge.id"
          @mouseenter="hoverEdge(edge.id, backwardLabel(edge))"
          @mouseleave="leaveEdge"
        >
          <BaseEdge
            :id="edge.id"
            :path="backwardPath(edge.sourceX, edge.sourceY, edge.targetX, edge.targetY)[0]"
            :label-x="backwardPath(edge.sourceX, edge.sourceY, edge.targetX, edge.targetY)[1]"
            :label-y="backwardPath(edge.sourceX, edge.sourceY, edge.targetX, edge.targetY)[2]"
            :label="edgeText(edge.id)"
            :marker-end="`url(#graph-arrow-${arrowKey(edge.id)}`"
          />
          <defs>
            <marker
              :id="`graph-arrow-${arrowKey(edge.id)}`"
              viewBox="0 0 10 10"
              refX="9"
              refY="5"
              markerWidth="8"
              markerHeight="8"
              markerUnits="userSpaceOnUse"
              orient="auto"
            >
              <path d="M0 0 L10 5 L0 10 z" :style="{ fill: arrowColour(edge.id) }" />
            </marker>
          </defs>
          <EdgeLabelRenderer>
            <div
              v-if="payloadVisible(edge.id)"
              class="edge-chip"
              data-testid="edge-payload"
              :style="atLabel(backwardLabel(edge))"
            >
              {{ edgeByKey.get(edge.id)!.payload }}
            </div>
            <div
              v-if="edgeByKey.get(edge.id)?.note"
              class="edge-note"
              data-testid="edge-note"
              :style="atLabel(backwardLabel(edge))"
            >
              {{ edgeByKey.get(edge.id)!.note }}
            </div>
          </EdgeLabelRenderer>
        </g>
      </template>
    </VueFlow>
    <!-- v14 §5.1: hovering an edge shows From, To and State (P:393-403). -->
    <EdgeTooltip
      v-if="hoveredTip?.tooltip"
      :tooltip="hoveredTip.tooltip"
      :tone="hoveredTip.run?.state"
      :style="tooltipAt"
    />
    <div v-if="$slots.legend" class="cmp-graph-legend" data-testid="graph-legend">
      <slot name="legend" />
    </div>
    <GraphControls v-if="controls" :flow-id="flowId" />
  </div>
</template>

<style>
/* vue-flow's structural rules, re-declared with tokens (GRAPH_CANVAS-7).
   @vue-flow/core/dist/style.css is NOT imported: it ships bare hex greys
   and a bare white, verified 2026-09-14 against 1.48.2 (exact values in
   the vendor file; the raw-colour gate keeps them out of this tree). */
/* v14 (T1802): the flow fills the canvas's own height, whether a parent sizes
   the canvas or its floor does; a percent of an auto height here was zero. */
.cmp-graph-canvas .vue-flow {
  position: relative;
  width: 100%;
  flex: 1 1 auto;
  min-height: 0;
  overflow: hidden;
  z-index: 0;
  direction: ltr;
}
.cmp-graph-canvas .vue-flow__container {
  position: absolute;
  height: 100%;
  width: 100%;
  left: 0;
  top: 0;
}
.cmp-graph-canvas .vue-flow__pane {
  z-index: 1;
}
.cmp-graph-canvas.cmp-graph-canvas--grid .vue-flow__pane {
  background-image: radial-gradient(var(--grid-dot) 1px, transparent 1px);
  background-size: 22px 22px;
}
.cmp-graph-canvas .vue-flow__pane.draggable {
  cursor: grab;
}
.cmp-graph-canvas .vue-flow__transformationpane {
  transform-origin: 0 0;
  z-index: 2;
  pointer-events: none;
}
.cmp-graph-canvas .vue-flow__viewport {
  z-index: 4;
  overflow: clip;
}
.cmp-graph-canvas .vue-flow__edge-labels {
  position: absolute;
  width: 100%;
  height: 100%;
  pointer-events: none;
  user-select: none;
}
.cmp-graph-canvas .vue-flow__edges {
  pointer-events: none;
  overflow: visible;
}
.cmp-graph-canvas .vue-flow__edge-path,
.cmp-graph-canvas .vue-flow__connection-path {
  stroke: var(--edge);
  stroke-width: 1.5;
  fill: none;
}
.cmp-graph-canvas .vue-flow__edge {
  pointer-events: visibleStroke;
  cursor: pointer;
}
.cmp-graph-canvas .cmp-graph-edge.is-selected .vue-flow__edge-path {
  stroke: var(--ink-primary);
}
.cmp-graph-canvas .cmp-graph-edge.has-issues .vue-flow__edge-path {
  stroke: var(--status-failed);
}
/* v14 §5.1 (T1802): how the run stands on an edge. */
.cmp-graph-canvas .cmp-graph-edge.is-idle .vue-flow__edge-path {
  opacity: 0.45;
}
.cmp-graph-canvas .cmp-graph-edge.is-dashed .vue-flow__edge-path {
  stroke-dasharray: 6 5;
}
.cmp-graph-canvas .cmp-graph-edge.is-active .vue-flow__edge-path {
  stroke: var(--status-running);
  stroke-width: 2;
  stroke-dasharray: 7 6;
  animation: cmp-graph-dash 1s linear infinite;
}
.cmp-graph-canvas .cmp-graph-edge.is-done .vue-flow__edge-path {
  stroke: var(--status-done);
}
.cmp-graph-canvas .cmp-graph-edge.is-waiting .vue-flow__edge-path {
  stroke: var(--status-waiting);
}
.cmp-graph-canvas .cmp-graph-edge.is-failed .vue-flow__edge-path {
  stroke: var(--status-failed);
}
@keyframes cmp-graph-dash {
  to {
    stroke-dashoffset: -26;
  }
}
.cmp-graph-canvas .vue-flow__edge-textbg {
  fill: var(--ground-raised);
}
.cmp-graph-canvas .vue-flow__edge-text {
  fill: var(--ink-secondary);
  font-family: var(--font-mono);
  font-size: 11px;
}
.cmp-graph-canvas .vue-flow__connection {
  pointer-events: none;
}
.cmp-graph-canvas .vue-flow__connectionline {
  z-index: 1001;
}
.cmp-graph-canvas .vue-flow__nodes {
  pointer-events: none;
  transform-origin: 0 0;
}
.cmp-graph-canvas .vue-flow__node {
  position: absolute;
  user-select: none;
  pointer-events: all;
  transform-origin: 0 0;
  box-sizing: border-box;
  cursor: default;
}
.cmp-graph-canvas .vue-flow__node.draggable {
  cursor: grab;
}
/* v14 §5.1: a handle is the port's dot on the node's edge (P:355). */
.cmp-graph-canvas .vue-flow__handle {
  position: absolute;
  box-sizing: border-box;
  width: 11px;
  height: 11px;
  min-width: 0;
  min-height: 0;
  pointer-events: none;
  background: var(--ground-canvas);
  border: 1.5px solid var(--ink-secondary);
  border-radius: 50%;
}
.cmp-graph-canvas .port.optional .vue-flow__handle {
  border-color: var(--ink-secondary);
}
.cmp-graph-canvas .sink-port .vue-flow__handle {
  border-radius: 2px;
}
.cmp-graph-canvas .cmp-graph-sink-completed .vue-flow__handle {
  border-color: var(--status-done);
}
.cmp-graph-canvas .cmp-graph-sink-rejected .vue-flow__handle,
.cmp-graph-canvas .cmp-graph-sink-failed .vue-flow__handle {
  border-color: var(--status-failed);
}
.cmp-graph-canvas .cmp-graph-sink-escalated .vue-flow__handle {
  border-color: var(--status-waiting);
}
.cmp-graph-canvas .vue-flow__handle.connectable {
  pointer-events: all;
  cursor: crosshair;
}
.cmp-graph-canvas .vue-flow__handle-left {
  top: 50%;
  left: 0;
  transform: translate(-50%, -50%);
}
.cmp-graph-canvas .vue-flow__handle-right {
  top: 50%;
  right: 0;
  transform: translate(50%, -50%);
}
.cmp-graph-canvas .vue-flow__panel {
  position: absolute;
  z-index: 5;
  margin: 15px;
}

.cmp-graph-canvas .vue-flow__node:focus-visible {
  outline: 2px solid var(--ink-secondary);
  outline-offset: 2px;
}

.cmp-graph-canvas .vue-flow__edge:focus-visible {
  outline: none;
}

.cmp-graph-canvas .vue-flow__edge:focus-visible .cmp-graph-edge .vue-flow__edge-path {
  stroke: var(--ink-primary);
  stroke-width: 3px;
}
</style>

<style scoped>
.cmp-graph-canvas {
  position: relative;
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  min-height: 360px;
  background: var(--ground-canvas);
  outline: none;
}
.cmp-graph-canvas:focus-visible {
  outline: 2px solid var(--ink-secondary);
  outline-offset: -2px;
}
.cmp-graph-legend {
  position: absolute;
  left: 16px;
  bottom: 14px;
  max-width: calc(100% - 170px);
  z-index: 6;
  padding: 7px 12px;
  border-radius: var(--radius-md);
  background: var(--ground-shell);
  border: 1px solid var(--line);
  font-size: var(--text-sm);
  color: var(--ink-secondary);
  pointer-events: none;
}
.edge-chip,
.edge-note {
  position: absolute;
  pointer-events: none;
  white-space: nowrap;
}
.edge-chip {
  padding: 1px 6px;
  border-radius: var(--radius-sm);
  background: var(--ground-raised);
  border: 1px solid var(--line);
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--ink-secondary);
}
/* v14 §5.1: the revise label rides the note (P:4210). */
.edge-note {
  padding: 1px 6px;
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  border: 1px solid var(--status-waiting);
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: var(--status-waiting);
}
.vue-flow__edge-labelrenderer {
  pointer-events: none;
}
</style>
