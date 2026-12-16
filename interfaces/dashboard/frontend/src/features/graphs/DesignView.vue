<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'

type GraphCatalog = components['schemas']['GraphCatalog']
type GraphDocument = components['schemas']['GraphDocument']
type GraphValidation = components['schemas']['GraphValidation']

const props = defineProps<{ sha: string }>()
const router = useRouter()
const auth = useAuthStore()
const ui = useUiStore()

const catalog = ref<GraphCatalog | null>(null)
const doc = ref<GraphDocument | null>(null)
const validation = ref<GraphValidation | null>(null)
const selectedNodeId = ref<string | null>(null)
const notice = ref<string | null>(null)
const runPrompt = ref<string | null>(null)
const dirty = ref(false)
const saving = ref(false)
const failed = ref(false)

const undoStack = ref<GraphDocument[]>([])
const redoStack = ref<GraphDocument[]>([])

const connectFrom = ref('')
const connectTo = ref('')

const canEdit = computed(() => !auth.isAgentPrincipal)

const selectedNode = computed(
  () => doc.value?.nodes.find((n) => n.id === selectedNodeId.value) ?? null,
)

const outPorts = computed(() => {
  if (!doc.value) return []
  const list: { key: string; nodeId: string; name: string; payload: string }[] = []
  for (const n of doc.value.nodes) {
    for (const p of n.ports ?? []) {
      if (p.direction === 'out') {
        list.push({ key: `${n.id}.${p.name}`, nodeId: n.id, name: p.name, payload: p.payload })
      }
    }
  }
  return list
})

const inPorts = computed(() => {
  if (!doc.value) return []
  const list: { key: string; nodeId: string; name: string; payload: string }[] = []
  for (const n of doc.value.nodes) {
    for (const p of n.ports ?? []) {
      if (p.direction === 'in') {
        list.push({ key: `${n.id}.${p.name}`, nodeId: n.id, name: p.name, payload: p.payload })
      }
    }
  }
  return list
})

function cloneDoc(d: GraphDocument): GraphDocument {
  return JSON.parse(JSON.stringify(d)) as GraphDocument
}

async function runValidation(): Promise<void> {
  if (!doc.value) return
  try {
    const res = await controlPlane.POST('/graphs/validate', { body: doc.value })
    if (res.data) {
      validation.value = res.data
    }
  } catch {
    /* keep existing validation */
  }
}

function commitEdit(next: GraphDocument): void {
  if (doc.value) {
    undoStack.value.push(cloneDoc(doc.value))
    redoStack.value = []
  }
  doc.value = next
  dirty.value = true
  runPrompt.value = null
  void runValidation()
}

function undo(): void {
  const prev = undoStack.value.pop()
  if (!prev || !doc.value) return
  redoStack.value.push(cloneDoc(doc.value))
  doc.value = prev
  dirty.value = undoStack.value.length > 0
  void runValidation()
}

function redo(): void {
  const next = redoStack.value.pop()
  if (!next || !doc.value) return
  undoStack.value.push(cloneDoc(doc.value))
  doc.value = next
  dirty.value = true
  void runValidation()
}

function addFromPalette(stage: string, stepKey: string, shipped?: boolean): void {
  if (stage === 'planned' || shipped === false) {
    notice.value = `Cannot place "${stepKey}": planned step is not shipped yet.`
    return
  }
  if (!doc.value) return
  notice.value = null
  const next = cloneDoc(doc.value)
  const id = `${stepKey}_${next.nodes.length + 1}`
  next.nodes.push({
    id,
    type: 'gate',
    ports: [
      { direction: 'in', name: 'in', payload: 'user' },
      { direction: 'out', name: 'out', payload: 'user' },
    ],
  })
  selectedNodeId.value = id
  commitEdit(next)
}

function connectPorts(): void {
  if (!doc.value) return
  const outP = outPorts.value.find((p) => p.key === connectFrom.value)
  const inP = inPorts.value.find((p) => p.key === connectTo.value)
  if (!outP || !inP) {
    notice.value = 'Select both an out-port and an in-port to connect.'
    return
  }
  if (outP.payload !== inP.payload) {
    notice.value = `Port connection refused: payload "${outP.payload}" does not match "${inP.payload}".`
    return
  }
  notice.value = null
  const next = cloneDoc(doc.value)
  next.edges.push({ from: outP.nodeId, to: inP.nodeId, max_traversals: 2 })
  commitEdit(next)
}

function updateMaxTraversals(index: number, raw: string): void {
  if (!doc.value) return
  const parsed = Number.parseInt(raw, 10)
  if (!Number.isFinite(parsed) || parsed < 1) return
  const next = cloneDoc(doc.value)
  if (!next.edges[index] || next.edges[index].max_traversals === parsed) return
  next.edges[index].max_traversals = parsed
  commitEdit(next)
}

async function saveVersion(): Promise<void> {
  if (!doc.value || !canEdit.value || saving.value) return
  saving.value = true
  notice.value = null
  try {
    const key =
      typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
        ? crypto.randomUUID()
        : `save-${Date.now()}`
    const res = await controlPlane.POST('/graphs', {
      params: { header: { 'Idempotency-Key': key } },
      body: { document: doc.value },
    })
    if (res.error || !res.data) {
      notice.value = res.error?.detail ?? 'Save failed.'
      return
    }
    doc.value = res.data
    dirty.value = false
    runPrompt.value = null
    ui.toast('Graph version saved', 'done')
  } finally {
    saving.value = false
  }
}

function onRunClick(): void {
  if (dirty.value) {
    runPrompt.value = 'Save version before running this graph.'
    return
  }
  void router.push('/work')
}

onMounted(async () => {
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
    doc.value = docRes.data
    selectedNodeId.value = docRes.data.nodes[0]?.id ?? null
    await runValidation()
  } catch {
    failed.value = true
  }
})
</script>

<template>
  <main class="design-view" data-testid="design-view">
    <header class="head">
      <div>
        <h1>Detailed editor</h1>
        <p class="sha mono" data-testid="design-sha">{{ doc?.sha ?? props.sha }}</p>
      </div>
      <div class="actions">
        <button
          type="button"
          class="btn"
          data-testid="design-undo"
          :disabled="undoStack.length === 0"
          @click="undo"
        >
          Undo
        </button>
        <button
          type="button"
          class="btn"
          data-testid="design-redo"
          :disabled="redoStack.length === 0"
          @click="redo"
        >
          Redo
        </button>
        <button
          v-if="canEdit"
          type="button"
          class="btn primary"
          data-testid="design-save"
          :disabled="saving || !doc"
          @click="saveVersion"
        >
          Save version
        </button>
        <button type="button" class="btn" data-testid="design-run" @click="onRunClick">Run</button>
      </div>
    </header>

    <div v-if="notice" class="banner warn" data-testid="design-notice">{{ notice }}</div>
    <div v-if="runPrompt" class="banner warn" data-testid="design-run-prompt">{{ runPrompt }}</div>

    <div v-if="failed" class="empty" data-testid="design-error">Graph could not be loaded.</div>
    <div v-else-if="!doc" class="empty" data-testid="design-loading">loading…</div>

    <div v-else class="workspace">
      <aside class="panel palette" data-testid="design-palette">
        <h2>Palette</h2>
        <div
          v-for="group in catalog?.stages ?? []"
          :key="group.stage"
          class="palette-group"
          :data-stage="group.stage"
        >
          <h3>{{ group.title ?? group.stage }}</h3>
          <div class="palette-steps">
            <button
              v-for="step in group.steps"
              :key="step.key"
              type="button"
              class="palette-item"
              :class="{ planned: group.stage === 'planned' || step.shipped === false }"
              :data-testid="`palette-${step.key}`"
              @click="addFromPalette(group.stage, step.key, step.shipped)"
            >
              <span>{{ step.key }}</span>
              <span class="who">{{ step.who }}</span>
            </button>
          </div>
        </div>
      </aside>

      <section class="panel graph-body">
        <h2>Nodes ({{ doc.nodes.length }})</h2>
        <ul class="node-list">
          <li v-for="n in doc.nodes" :key="n.id">
            <button
              type="button"
              class="node-btn"
              :class="{ active: selectedNodeId === n.id }"
              :data-testid="`node-${n.id}`"
              @click="selectedNodeId = n.id"
            >
              <span class="mono">{{ n.id }}</span>
              <span class="badge">{{ n.type }}</span>
            </button>
          </li>
        </ul>

        <div v-if="selectedNode" class="inspector" data-testid="node-inspector">
          <h3>Node inspector: {{ selectedNode.id }}</h3>
          <p class="meta">Type: {{ selectedNode.type }}</p>
          <ul class="ports">
            <li v-for="p in selectedNode.ports ?? []" :key="`${p.direction}:${p.name}`">
              <span class="mono">{{ p.direction ?? 'port' }} {{ p.name }}</span>
              <span class="payload">payload: {{ p.payload }}</span>
            </li>
          </ul>
        </div>

        <h2>Edges ({{ doc.edges.length }})</h2>
        <ul class="edge-list">
          <li
            v-for="(edge, idx) in doc.edges"
            :key="`${edge.from}:${edge.to}:${idx}`"
            class="edge-row"
            :data-testid="`edge-row-${idx}`"
          >
            <span class="mono">{{ edge.from }} → {{ edge.to }}</span>
            <label class="traversals">
              max_traversals
              <input
                type="number"
                min="1"
                :value="edge.max_traversals ?? 1"
                :data-testid="`edge-max-${idx}`"
                @change="updateMaxTraversals(idx, ($event.target as HTMLInputElement).value)"
              />
            </label>
          </li>
        </ul>

        <div class="connect-box" data-testid="connect-ports">
          <h3>Connect ports</h3>
          <div class="connect-row">
            <select v-model="connectFrom" data-testid="connect-from">
              <option value="">Out-port…</option>
              <option v-for="p in outPorts" :key="p.key" :value="p.key">
                {{ p.key }} ({{ p.payload }})
              </option>
            </select>
            <select v-model="connectTo" data-testid="connect-to">
              <option value="">In-port…</option>
              <option v-for="p in inPorts" :key="p.key" :value="p.key">
                {{ p.key }} ({{ p.payload }})
              </option>
            </select>
            <button type="button" class="btn" data-testid="connect-submit" @click="connectPorts">
              Connect
            </button>
          </div>
        </div>
      </section>

      <aside class="panel validation" data-testid="validation-panel">
        <h2>Validation</h2>
        <p class="meta">{{ validation?.valid ? 'Valid graph' : 'Checks failing' }}</p>
        <ul class="checks">
          <li
            v-for="chk in validation?.checks ?? []"
            :key="chk.name"
            class="chk"
            :data-passed="chk.passed"
            data-testid="validation-check"
          >
            <span class="chk-name">{{ chk.passed ? '✓' : '✕' }} {{ chk.name }}</span>
            <p v-if="chk.reason" class="chk-reason">{{ chk.reason }}</p>
          </li>
        </ul>
      </aside>
    </div>
  </main>
</template>

<style scoped>
.design-view {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 20px;
}
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.head h1 {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: var(--ink-primary);
}
.sha {
  margin: 2px 0 0;
  font-size: 11px;
  color: var(--ink-muted);
}
.actions {
  display: flex;
  gap: 8px;
}
.btn {
  padding: 6px 12px;
  border-radius: 6px;
  border: 1px solid var(--line);
  background: var(--ground-1);
  color: var(--ink-primary);
  font-size: 12px;
  cursor: pointer;
}
.btn.primary {
  background: var(--accent);
  color: var(--ground-0);
  border-color: var(--accent);
}
.btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.banner {
  padding: 8px 12px;
  border-radius: 6px;
  font-size: 12.5px;
  border: 1px solid var(--status-waiting);
  color: var(--ink-primary);
  background: var(--ground-1);
}
.workspace {
  display: grid;
  grid-template-columns: 220px 1fr 280px;
  gap: 14px;
  align-items: start;
}
.panel {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 12px;
  background: var(--ground-1);
}
.panel h2 {
  margin: 0 0 10px;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-primary);
}
.panel h3 {
  margin: 10px 0 6px;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--ink-muted);
  text-transform: uppercase;
}
.palette-steps {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.palette-item {
  display: flex;
  justify-content: space-between;
  padding: 6px 8px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: var(--ground-0);
  color: var(--ink-primary);
  font-size: 12px;
  cursor: pointer;
}
.palette-item.planned {
  border-style: dashed;
  color: var(--ink-muted);
}
.who {
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: var(--ink-muted);
}
.node-list,
.edge-list,
.checks,
.ports {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.node-btn {
  width: 100%;
  display: flex;
  justify-content: space-between;
  padding: 6px 8px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: var(--ground-0);
  color: var(--ink-primary);
  cursor: pointer;
}
.node-btn.active {
  border-color: var(--accent);
}
.badge {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--ink-muted);
}
.inspector {
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid var(--line);
}
.edge-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border: 1px solid var(--line);
  border-radius: 6px;
}
.traversals {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11.5px;
  color: var(--ink-muted);
}
.traversals input {
  width: 56px;
  padding: 3px 6px;
  border: 1px solid var(--line);
  border-radius: 4px;
  background: var(--ground-0);
  color: var(--ink-primary);
}
.connect-box {
  margin-top: 14px;
  padding-top: 10px;
  border-top: 1px solid var(--line);
}
.connect-row {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.connect-row select {
  padding: 5px 8px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: var(--ground-0);
  color: var(--ink-primary);
  font-size: 12px;
}
.chk {
  padding: 6px 8px;
  border-radius: 6px;
  border: 1px solid var(--line);
}
.chk[data-passed='false'] .chk-name {
  color: var(--status-failed);
}
.chk[data-passed='true'] .chk-name {
  color: var(--status-done);
}
.chk-reason {
  margin: 4px 0 0;
  font-size: 11.5px;
  color: var(--ink-secondary);
}
.meta,
.empty,
.payload {
  font-size: 12px;
  color: var(--ink-muted);
}
.mono {
  font-family: var(--font-mono);
}
</style>
