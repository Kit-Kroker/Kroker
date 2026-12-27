<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import GraphCanvas from '@kroker/ui/components/graph_canvas/GraphCanvas.vue'
import NodePalette from '@kroker/ui/components/node_palette/NodePalette.vue'
import type { Point } from '@kroker/ui/components/graph_canvas/types'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import DesignEdgeEditor from './DesignEdgeEditor.vue'
import DesignInspector from './DesignInspector.vue'
import DesignToolbar from './DesignToolbar.vue'
import {
  catalogInfo,
  edgeKeys,
  graphCounts,
  inspectorPorts,
  toDesignCanvas,
} from './graphEditor.adapter'
import {
  addNode,
  canConnect,
  connect,
  contentOf,
  nextId,
  refusal,
  removeEdge,
  removeNode,
  setMax,
  type GraphDocument,
  type PortRef,
} from './graphEdits'
import ValidationPanel from './ValidationPanel.vue'

type GraphCatalog = components['schemas']['GraphCatalog']
type GraphValidation = components['schemas']['GraphValidation']

const props = defineProps<{ sha: string }>()
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const ui = useUiStore()

const catalog = ref<GraphCatalog | null>(null)
const doc = shallowRef<GraphDocument | null>(null)
const saved = ref('')
const validation = ref<GraphValidation | null>(null)
const selected = ref<string | null>(null)
const notice = ref<string | null>(null)
const saving = ref(false)
const failed = ref(false)
/** Where the nodes stand. The layout is outside the content address: never saved, never undone. */
const positions = ref<Record<string, Point>>({})
const undoStack = shallowRef<GraphDocument[]>([])
const redoStack = shallowRef<GraphDocument[]>([])

// An agent drafts like anyone, but saves nothing (rule 15).
const canSave = computed(() => !auth.isAgentPrincipal)
const fromFactory = computed(() => route.query.from === 'factory')
const dirty = computed(() => !!doc.value && contentOf(doc.value) !== saved.value)
const failedChecks = computed(() =>
  validation.value ? validation.value.checks.filter((c) => !c.passed).length : null,
)
const canvas = computed(() =>
  doc.value ? toDesignCanvas(doc.value, positions.value) : { nodes: [], edges: [] },
)

const stepsWhere = (planned: boolean) =>
  (catalog.value?.stages ?? []).map((group) => ({
    title: group.title ?? group.stage,
    items: group.steps
      .filter((step) => (group.stage === 'planned' || step.shipped === false) === planned)
      .map((step) => ({ key: step.key, right: step.who })),
  }))
const groups = computed(() => stepsWhere(false).filter((g) => g.items.length > 0))
const planned = computed(() => stepsWhere(true).flatMap((g) => g.items))

const selectedNode = computed(() => doc.value?.nodes.find((n) => n.id === selected.value) ?? null)
const selectedEdge = computed(() => {
  const d = doc.value
  if (!d || !selected.value) return null
  const index = edgeKeys(d).indexOf(selected.value)
  if (index < 0) return null
  return {
    index,
    edge: d.edges[index],
    backward: canvas.value.edges.find((e) => e.key === selected.value)?.backward ?? false,
  }
})

let validationRun = 0
async function runValidation(): Promise<void> {
  if (!doc.value) return
  const run = ++validationRun
  // The answer for the last document says nothing about this one.
  validation.value = null
  try {
    const res = await controlPlane.POST('/graphs/validate', { body: doc.value })
    if (run === validationRun && res.data) validation.value = res.data
  } catch {
    if (run === validationRun) notice.value = 'Could not validate the draft.'
  }
}

/** Shows a document after an edit, an undo or a redo. */
function show(next: GraphDocument): void {
  doc.value = next
  if (selected.value && !selectedNode.value && !selectedEdge.value) selected.value = null
  void runValidation()
}

function commitEdit(next: GraphDocument): void {
  if (!doc.value || next === doc.value) return
  undoStack.value = [...undoStack.value, doc.value]
  redoStack.value = []
  notice.value = null
  show(next)
}

function undo(): void {
  const prev = undoStack.value[undoStack.value.length - 1]
  if (!prev || !doc.value) return
  undoStack.value = undoStack.value.slice(0, -1)
  redoStack.value = [...redoStack.value, doc.value]
  show(prev)
}

function redo(): void {
  const next = redoStack.value[redoStack.value.length - 1]
  if (!next || !doc.value) return
  redoStack.value = redoStack.value.slice(0, -1)
  undoStack.value = [...undoStack.value, doc.value]
  show(next)
}

function add(key: string, at?: Point): void {
  if (!doc.value) return
  if (planned.value.some((step) => step.key === key)) {
    notice.value = `Cannot place "${key}": planned step is not shipped yet.`
    return
  }
  // A drop carries whatever was dragged: only a catalog step adds a node.
  if (!groups.value.some((g) => g.items.some((step) => step.key === key))) return
  const id = nextId(doc.value, key)
  if (at) positions.value = { ...positions.value, [id]: at }
  commitEdit(addNode(doc.value, id))
  selected.value = id
}

function onMove({ key, x, y }: { key: string; x: number; y: number }): void {
  positions.value = { ...positions.value, [key]: { x, y } }
}

const connectable = (from: PortRef, to: PortRef): boolean =>
  !!doc.value && canConnect(doc.value, from, to)

function onConnect({ from, to }: { from: PortRef; to: PortRef }): void {
  if (doc.value && canConnect(doc.value, from, to)) commitEdit(connect(doc.value, from, to))
}

/** What each OUT port of the selected node may be connected to. */
const connectTargets = computed(() => {
  const draft = doc.value
  const node = selectedNode.value
  if (!draft || !node) return {}
  const inputs = draft.nodes.flatMap((n) =>
    inspectorPorts(draft, n.id)
      .filter((p) => p.direction === 'in')
      .map((p) => ({ node: n.id, port: p.name })),
  )
  return Object.fromEntries(
    inspectorPorts(draft, node.id)
      .filter((p) => p.direction === 'out')
      .map((out) => [
        out.name,
        inputs
          .filter((to) => canConnect(draft, { node: node.id, port: out.name }, to))
          .map((to) => `${to.node}/${to.port}`),
      ]),
  )
})

function onPickTarget({
  node,
  port,
  target,
}: {
  node: string
  port: string
  target: string
}): void {
  const at = target.indexOf('/')
  onConnect({ from: { node, port }, to: { node: target.slice(0, at), port: target.slice(at + 1) } })
}

function onRefused({ from, to }: { from: PortRef; to: PortRef }): void {
  if (doc.value) notice.value = refusal(doc.value, from, to)
}

function onRemove({ kind, key }: { kind: 'node' | 'edge'; key: string }): void {
  if (!doc.value) return
  if (kind === 'node') commitEdit(removeNode(doc.value, key))
  else {
    const index = edgeKeys(doc.value).indexOf(key)
    if (index >= 0) commitEdit(removeEdge(doc.value, index))
  }
}

function onSetMax(max: number | null): void {
  if (doc.value && selectedEdge.value) {
    commitEdit(setMax(doc.value, selectedEdge.value.index, max))
  }
}

async function saveVersion(): Promise<void> {
  const draft = doc.value
  if (!draft || !canSave.value || saving.value) return
  saving.value = true
  notice.value = null
  try {
    const key =
      typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
        ? crypto.randomUUID()
        : `save-${Date.now()}`
    const res = await controlPlane.POST('/graphs', {
      params: { header: { 'Idempotency-Key': key } },
      body: { document: draft },
    })
    if (res.error || !res.data) {
      notice.value = res.error?.detail ?? 'Save failed.'
      return
    }
    saved.value = contentOf(res.data)
    // An edit made while the save was in flight stays, unsaved, on the screen.
    if (doc.value === draft) show(res.data)
    ui.toast('Graph version saved', 'done')
  } finally {
    saving.value = false
  }
}

function onKeydown(ev: KeyboardEvent): void {
  if (!(ev.metaKey || ev.ctrlKey) || ev.key.toLowerCase() !== 'z') return
  if (document.activeElement?.closest('input, textarea, select')) return
  ev.preventDefault()
  if (ev.shiftKey) redo()
  else undo()
}

onBeforeUnmount(() => document.removeEventListener('keydown', onKeydown))

onMounted(async () => {
  document.addEventListener('keydown', onKeydown)
  try {
    const [catRes, docRes] = await Promise.all([
      controlPlane.GET('/graphs/catalog'),
      controlPlane.GET('/graphs/{sha}', { params: { path: { sha: props.sha } } }),
    ])
    if (catRes.data) catalog.value = catRes.data
    if (docRes.error || !docRes.data) {
      failed.value = true
      return
    }
    saved.value = contentOf(docRes.data)
    doc.value = docRes.data
    await runValidation()
  } catch {
    failed.value = true
  }
})
</script>

<template>
  <main class="design-view" data-testid="design-view">
    <StateNote kind="error" v-if="failed" data-testid="design-error"
      >Graph could not be loaded.</StateNote
    >
    <StateNote kind="loading" v-else-if="!doc" data-testid="design-loading">loading…</StateNote>

    <template v-else>
      <div class="palette" data-testid="design-palette">
        <NodePalette :groups="groups" :planned="planned" @pick="add($event)" />
      </div>

      <section class="main">
        <DesignToolbar
          :sha="doc.sha"
          :dirty="dirty"
          :failed="failedChecks"
          :can-save="canSave"
          :can-undo="undoStack.length > 0"
          :can-redo="redoStack.length > 0"
          :from-factory="fromFactory"
          @undo="undo"
          @redo="redo"
          @show-validation="selected = null"
          @save="saveVersion"
          @run="router.push('/work')"
        />
        <p v-if="notice" class="notice" role="status" data-testid="design-notice">{{ notice }}</p>
        <div class="canvas" data-testid="design-canvas">
          <GraphCanvas
            :nodes="canvas.nodes"
            :edges="canvas.edges"
            :connectable="connectable"
            :selected-key="selected"
            editable
            controls
            grid
            @select="selected = $event"
            @connect="onConnect"
            @connect-refused="onRefused"
            @remove="onRemove"
            @move="onMove"
            @drop-type="add($event.type, { x: $event.x, y: $event.y })"
          />
        </div>
      </section>

      <aside class="aside" data-testid="design-aside">
        <div v-if="selectedEdge" class="edge">
          <DesignEdgeEditor
            :from="selectedEdge.edge.from"
            :to="selectedEdge.edge.to"
            :max="selectedEdge.edge.max_traversals ?? null"
            :backward="selectedEdge.backward"
            @set-max="onSetMax"
            @remove="onRemove({ kind: 'edge', key: selected ?? '' })"
          />
        </div>

        <DesignInspector
          v-else-if="selectedNode"
          :node="selectedNode"
          :ports="inspectorPorts(doc, selectedNode.id)"
          :info="catalogInfo(catalog, selectedNode.id)"
          :connect-targets="connectTargets"
          @connect="onPickTarget"
          @remove="onRemove({ kind: 'node', key: selectedNode.id })"
        />

        <ValidationPanel v-else :checks="validation?.checks ?? null" :counts="graphCounts(doc)" />
      </aside>
    </template>
  </main>
</template>

<style scoped>
/* v14 §5.3: palette | canvas | aside, filling the shell's main area (P:231). */
.design-view {
  height: 100%;
  min-height: 0;
  display: flex;
  color: var(--ink-primary);
}
.palette {
  flex: none;
  width: 264px;
  min-height: 0;
  border-right: 1px solid var(--line);
  background: var(--ground-shell);
}
.main {
  position: relative;
  flex: 1;
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.canvas {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.notice {
  position: absolute;
  left: 18px;
  right: 18px;
  bottom: 64px;
  z-index: 10;
  margin: 0;
  padding: 8px 12px;
  border: 1px solid var(--status-waiting);
  border-radius: var(--radius-md);
  background: var(--ground-shell);
  font-size: var(--text-12-5);
}
.aside {
  flex: none;
  width: 372px;
  min-height: 0;
  display: flex;
  flex-direction: column;
  border-left: 1px solid var(--line);
  background: var(--ground-shell);
}
.edge {
  min-height: 0;
  overflow: auto;
  padding: 16px 20px 24px;
}

/* NFR-P7-13, D3: narrow windows. */
@media (max-width: 1279px) {
  .palette {
    width: 230px;
  }

  .aside {
    width: 340px;
  }
}
</style>
