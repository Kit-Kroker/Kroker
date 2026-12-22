<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { controlPlane, dataPlane, getGatewayToken } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlaneComponents } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import P7DecisionCard from '../../shared/P7DecisionCard.vue'
import { decodeClassB } from '../../shared/classB'
import { formatShortcut } from '../../shared/shortcuts'
import P7RunBoardTab from './P7RunBoardTab.vue'
import P7RunLiveSession from './P7RunLiveSession.vue'
import SwarmRunView from './SwarmRunView.vue'
import RunHeader from './RunHeader.vue'
import RunRail from './RunRail.vue'
import RunCanvas from './RunCanvas.vue'

type Run = components['schemas']['Run']
type RunGraph = components['schemas']['RunGraph']
type RunNode = RunGraph['nodes'][number]
type Decision = components['schemas']['Decision']
type TaskLock = components['schemas']['TaskLock']
type BoardTask = DataPlaneComponents['schemas']['Task']
type SessionEvent = DataPlaneComponents['schemas']['SessionEvent']

const props = withDefaults(
  defineProps<{
    id: string
    tab?: string
  }>(),
  {
    tab: 'graph',
  },
)

const auth = useAuthStore()
const shell = useShellStore()
const ui = useUiStore()

const activeTab = ref<'graph' | 'board'>(props.tab === 'board' ? 'board' : 'graph')

const run = ref<Run | null>(null)
const graph = ref<RunGraph | null>(null)
const decisions = ref<Decision[]>([])
const selectedNodeId = ref<string | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)

const sessionId = ref<string>('ses_01h9k5q2')
const sessionEvents = ref<SessionEvent[]>([])
const sessionError = ref<string | null>(null)

const steerText = ref('')
const steerStatus = ref<string | null>(null)
const steerError = ref<string | null>(null)
const steering = ref(false)
const cancellingRun = ref(false)

const decisionBusyId = ref<string | null>(null)
const decisionErrors = ref<Record<string, string>>({})

const boardTasks = ref<BoardTask[]>([])
const boardLoading = ref(false)
const boardError = ref<string | null>(null)
const taskLocks = ref<Record<string, TaskLock>>({})
const lockBusyTaskId = ref<string | null>(null)

const canMutate = computed(() => auth.canStartWork && auth.canJudge)
const isActiveRun = computed(
  () => run.value?.outcome === 'running' || run.value?.outcome === 'queued',
)
const openDecisions = computed(() => decisions.value.filter((d) => d.state === 'open'))

const router = useRouter()
// The decision the popover over the canvas holds; null while none is open.
const popoverDecision = ref<Decision | null>(null)

// T1801: what the frame needs. The switch to Design needs a graph; the rail's
// button needs the decision the run waits on; the Chat button needs the run's
// thread, which the shell holds.
const hasGraph = computed(() => Boolean(graph.value?.graph_sha))
const graphLabel = computed(() => {
  const g = graph.value
  if (!g) return '—'
  return g.graph_name ?? (g.graph_sha ? g.graph_sha.slice(0, 7) : '—')
})
const railDecision = computed(() => {
  const waiting = run.value?.waiting_decision
  if (!waiting) return null
  return decisions.value.find((d) => d.id === waiting.id) ?? null
})
const chatShortcut = formatShortcut('Mod+J')

function goBack(): void {
  void router.push('/work')
}

// The v14 Design mode comes with T1805; until then the pinned graph opens in
// the editor that exists.
function goDesign(): void {
  const sha = graph.value?.graph_sha
  if (sha) void router.push(`/graphs/${sha}`)
}

function toggleChat(): void {
  const thread = shell.threads.find((t) => t.run_id === run.value?.id)
  ui.toggleChatDock(thread?.id ?? null)
}

// The rail's button opens the decision's popover over the canvas (v14 §5.1).
function openDecision(id: string): void {
  popoverDecision.value = openDecisions.value.find((d) => d.id === id) ?? null
}

// A popover outlives its decision by no longer being open: it closes.
watch(openDecisions, (list) => {
  const open = popoverDecision.value
  if (open && !list.some((d) => d.id === open.id)) popoverDecision.value = null
})

const selectedNode = computed<RunNode | null>(() => {
  const nodes = graph.value?.nodes ?? []
  if (nodes.length === 0) return null
  if (selectedNodeId.value) {
    const found = nodes.find((n) => n.id === selectedNodeId.value)
    if (found) return found
  }
  return nodes.find((n) => n.status === 'active') ?? nodes[0]
})

const NODE_STATUS_LABELS: Record<RunNode['status'], string> = {
  done: 'done',
  active: 'running',
  blocked: 'waiting',
  failed: 'failed',
  pending: 'not reached',
  skipped: 'not reached',
}

function nodeStatusLabel(status: RunNode['status']): string {
  return NODE_STATUS_LABELS[status] ?? status
}

function newIdempotencyKey(prefix: string): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}_${crypto.randomUUID()}`
  }
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
}

function selectNode(nodeId: string | null): void {
  selectedNodeId.value = nodeId
}

function switchTab(tab: 'graph' | 'board'): void {
  popoverDecision.value = null
  activeTab.value = tab
  if (tab === 'board' && boardTasks.value.length === 0) {
    void loadBoardTasks()
  }
}

async function loadSessionEvents(runId: string): Promise<void> {
  sessionError.value = null
  try {
    await auth.ensureGatewayToken()
    const token = getGatewayToken()
    const headers: Record<string, string> = {}
    if (token) headers.Authorization = `Bearer ${token}`

    const base =
      typeof window !== 'undefined' && window.location?.origin && window.location.origin !== 'null'
        ? `${window.location.origin}/data/v1`
        : '/data/v1'
    const res = await globalThis.fetch(
      `${base}/runs/${encodeURIComponent(runId)}/sessions/${encodeURIComponent(sessionId.value)}/events`,
      { headers },
    )
    if (!res.ok) {
      sessionEvents.value = []
      return
    }
    const contentType = res.headers.get('content-type') ?? ''
    if (contentType.includes('text/event-stream')) {
      const text = await res.text()
      const parsed: SessionEvent[] = []
      for (const line of text.split('\n')) {
        if (!line.startsWith('data:')) continue
        const raw = line.slice(5).trim()
        if (!raw) continue
        try {
          parsed.push(JSON.parse(raw) as SessionEvent)
        } catch {
          /* skip malformed line */
        }
      }
      sessionEvents.value = parsed
      return
    }
    const data = (await res.json()) as SessionEvent[] | { items?: SessionEvent[] }
    sessionEvents.value = Array.isArray(data) ? data : (data.items ?? [])
  } catch {
    sessionError.value = 'Could not load session events'
  }
}

async function loadBoardTasks(): Promise<void> {
  boardLoading.value = true
  boardError.value = null
  try {
    await auth.ensureGatewayToken()
    const {
      data,
      response,
      error: err,
    } = await dataPlane.GET('/runs/{run_id}/board/tasks', {
      params: { path: { run_id: props.id } },
    })
    if (!response.ok || !data) {
      boardError.value = err?.detail ?? err?.title ?? 'Could not load board tasks'
      boardTasks.value = []
      return
    }
    boardTasks.value = data.items
  } finally {
    boardLoading.value = false
  }
}

async function loadRun(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    const [runRes, graphRes, decRes, connRes] = await Promise.all([
      controlPlane.GET('/runs/{run_id}', { params: { path: { run_id: props.id } } }),
      controlPlane.GET('/runs/{run_id}/graph', { params: { path: { run_id: props.id } } }),
      controlPlane.GET('/runs/{run_id}/decisions', { params: { path: { run_id: props.id } } }),
      controlPlane.GET('/agent-connections'),
    ])

    if (!runRes.response.ok || !runRes.data) {
      run.value = null
      error.value = runRes.error?.detail ?? runRes.error?.title ?? 'Run not found'
      return
    }

    run.value = runRes.data
    graph.value = graphRes.response.ok && graphRes.data ? graphRes.data : null
    decisions.value = decRes.response.ok && decRes.data ? decRes.data.items : []

    if (connRes.response.ok && connRes.data) {
      const liveForProject = connRes.data.items.find(
        (c) => c.project.id === runRes.data.project.id && c.state === 'live',
      )
      if (liveForProject) {
        sessionId.value = liveForProject.id
      }
    }

    void loadSessionEvents(props.id)
    // The Chat button reads the shell's threads; the page may be the first to need them.
    void shell.refresh(auth.visibleProjectIds, auth.selectedProjectId)
    if (activeTab.value === 'board') {
      void loadBoardTasks()
    }
  } catch {
    error.value = 'Could not load run'
  } finally {
    loading.value = false
  }
}

async function sendSteer(rawText: string): Promise<void> {
  if (!canMutate.value || !run.value) return
  const text = rawText.trim()
  if (!text) {
    steerError.value = 'Enter steer guidance before sending.'
    return
  }
  steerError.value = null
  steerStatus.value = null
  steering.value = true
  try {
    const {
      data,
      response,
      error: err,
    } = await controlPlane.POST('/runs/{run_id}/steer', {
      params: {
        path: { run_id: run.value.id },
        header: { 'Idempotency-Key': newIdempotencyKey('str') },
      },
      body: { text },
    })
    if (!response.ok || !data) {
      steerError.value = err?.detail ?? err?.title ?? 'Could not steer run'
      return
    }
    steerText.value = ''
    steerStatus.value =
      data.delivery === 'queued'
        ? 'Guidance is queued and delivered when it resumes.'
        : 'Delivered as a user turn at the next tool boundary.'
    ui.toast('Guidance sent', 'done')
  } finally {
    steering.value = false
  }
}

async function cancelRun(): Promise<void> {
  if (!canMutate.value || !run.value) return
  cancellingRun.value = true
  try {
    const {
      data,
      response,
      error: err,
    } = await controlPlane.POST('/runs/{run_id}/cancel', {
      params: {
        path: { run_id: run.value.id },
        header: { 'Idempotency-Key': newIdempotencyKey('can') },
      },
    })
    if (!response.ok || !data) {
      ui.toast(err?.detail ?? err?.title ?? 'Could not cancel run', 'failed')
      return
    }
    run.value = data
    shell.notifyWorkChanged()
    ui.toast('Run cancelled', 'done')
  } finally {
    cancellingRun.value = false
  }
}

async function answerDecision(payload: {
  decisionId: string
  version: number
  outcome: string
  text?: string
  thawTests?: boolean
}): Promise<void> {
  decisionBusyId.value = payload.decisionId
  try {
    const {
      data,
      response,
      error: err,
    } = await controlPlane.POST('/decisions/{decision_id}/answer', {
      params: {
        path: { decision_id: payload.decisionId },
        header: { 'Idempotency-Key': newIdempotencyKey('dec') },
      },
      body: {
        decision_version: payload.version,
        outcome: payload.outcome,
        text: payload.text,
        thaw_tests: payload.thawTests ?? false,
      },
    })
    if (!response.ok || !data) {
      decisionErrors.value = {
        ...decisionErrors.value,
        [payload.decisionId]: err?.detail ?? err?.title ?? 'Could not answer decision',
      }
      return
    }
    decisions.value = decisions.value.filter((d) => d.id !== payload.decisionId)
    shell.notifyDecisionsChanged()
    ui.toast('Decision recorded', 'done')
  } finally {
    decisionBusyId.value = null
  }
}

async function pullTask(taskId: string): Promise<void> {
  if (!canMutate.value || !run.value) return
  lockBusyTaskId.value = taskId
  try {
    const {
      data,
      response,
      error: err,
    } = await controlPlane.POST('/runs/{run_id}/tasks/{task_id}/pull', {
      params: {
        path: { run_id: run.value.id, task_id: taskId },
        header: { 'Idempotency-Key': newIdempotencyKey('pull') },
      },
    })
    if (!response.ok || !data) {
      ui.toast(err?.detail ?? err?.title ?? 'Could not pull task', 'failed')
      return
    }
    taskLocks.value = { ...taskLocks.value, [taskId]: data }
    ui.toast(`Pulled ${taskId} to local`, 'done')
  } finally {
    lockBusyTaskId.value = null
  }
}

async function pushTask(taskId: string): Promise<void> {
  const lock = taskLocks.value[taskId]
  if (!canMutate.value || !run.value || !lock?.fencing) return
  lockBusyTaskId.value = taskId
  try {
    const {
      data,
      response,
      error: err,
    } = await controlPlane.POST('/runs/{run_id}/tasks/{task_id}/push', {
      params: {
        path: { run_id: run.value.id, task_id: taskId },
        header: { 'Idempotency-Key': newIdempotencyKey('push') },
      },
      body: { fencing: lock.fencing },
    })
    if (!response.ok || !data) {
      ui.toast(err?.detail ?? err?.title ?? 'Could not push task', 'failed')
      return
    }
    taskLocks.value = { ...taskLocks.value, [taskId]: data }
    ui.toast(`Pushed ${taskId} back`, 'done')
  } finally {
    lockBusyTaskId.value = null
  }
}

async function releaseTask(taskId: string): Promise<void> {
  const lock = taskLocks.value[taskId]
  if (!canMutate.value || !run.value || !lock?.fencing) return
  lockBusyTaskId.value = taskId
  try {
    const {
      data,
      response,
      error: err,
    } = await controlPlane.POST('/runs/{run_id}/tasks/{task_id}/release', {
      params: {
        path: { run_id: run.value.id, task_id: taskId },
      },
      body: { fencing: lock.fencing },
    })
    if (!response.ok || !data) {
      ui.toast(err?.detail ?? err?.title ?? 'Could not release task', 'failed')
      return
    }
    taskLocks.value = { ...taskLocks.value, [taskId]: data }
    ui.toast(`Released ${taskId}`, 'done')
  } finally {
    lockBusyTaskId.value = null
  }
}

onMounted(() => {
  void loadRun()
})

watch(
  () => [props.id, shell.workVersion, shell.decisionVersion],
  () => {
    void loadRun()
  },
)
</script>

<template>
  <section class="run-view" data-testid="p7-run-view">
    <p v-if="loading && !run" class="run-state">Loading run…</p>
    <p v-else-if="error" class="run-state run-error" data-testid="run-error">{{ error }}</p>

    <SwarmRunView
      v-else-if="run && run.mode === 'swarm'"
      :run="run"
      :decisions="decisions"
      @refresh="loadRun"
    />

    <template v-else-if="run">
      <RunHeader
        :run="run"
        :tab="activeTab"
        :has-graph="hasGraph"
        :can-cancel="canMutate && isActiveRun"
        :cancelling="cancellingRun"
        :shortcut="chatShortcut"
        @back="goBack"
        @update:tab="switchTab"
        @design="goDesign"
        @chat="toggleChat"
        @cancel="cancelRun"
      />

      <div class="run-body">
        <div v-if="activeTab === 'graph'" class="run-graph-tab" data-testid="run-graph-tab">
          <RunRail
            :run="run"
            :graph-name="graph?.graph_name ?? null"
            :decision="railDecision"
            @open-decision="openDecision"
          />

          <main class="run-main">
            <div class="run-main-head">
              <span class="run-graph-name" data-testid="run-graph-name">{{ graphLabel }}</span>
              <span v-if="graph?.graph_sha" class="run-pinned" data-testid="run-pinned">
                pinned · {{ graph.graph_sha.slice(0, 7) }}
              </span>
              <span class="run-readonly" data-testid="run-readonly">read-only in Observe</span>
            </div>

            <div class="run-main-body">
              <div class="observe-center">
                <section class="graph-canvas" data-testid="run-graph-canvas">
                  <!-- v14 §5.1: the canvas is the design system one, read-only (T1802). -->
                  <RunCanvas
                    :graph="graph"
                    :selected="selectedNode?.id ?? null"
                    :decision="popoverDecision"
                    :can-judge="auth.canJudge"
                    :busy="decisionBusyId === popoverDecision?.id"
                    :error="popoverDecision ? (decisionErrors[popoverDecision.id] ?? null) : null"
                    @select="selectNode"
                    @close-decision="popoverDecision = null"
                    @answer="answerDecision"
                  />
                </section>

                <P7RunLiveSession
                  :session-id="sessionId"
                  :session-events="sessionEvents"
                  :session-error="sessionError"
                  :can-mutate="canMutate"
                  :steering="steering"
                  :steer-status="steerStatus"
                  :steer-error="steerError"
                  @open-board="switchTab('board')"
                  @steer="sendSteer"
                />

                <section
                  v-if="openDecisions.length > 0"
                  class="inline-decisions"
                  data-testid="run-inline-decisions"
                >
                  <h2 class="section-heading">Open decisions</h2>
                  <P7DecisionCard
                    v-for="dec in openDecisions"
                    :key="dec.id"
                    :decision="dec"
                    :can-judge="auth.canJudge"
                    :busy="decisionBusyId === dec.id"
                    :error="decisionErrors[dec.id] ?? null"
                    @answer="answerDecision"
                  />
                </section>
              </div>

              <aside v-if="selectedNode" class="node-inspector" data-testid="run-node-inspector">
                <h2 class="rail-heading">Node: {{ selectedNode.id }}</h2>
                <dl class="rail-list">
                  <div>
                    <dt>Kind</dt>
                    <dd>{{ selectedNode.kind }}</dd>
                  </div>
                  <div>
                    <dt>Type</dt>
                    <dd>{{ selectedNode.type }}</dd>
                  </div>
                  <div>
                    <dt>Status</dt>
                    <dd>{{ nodeStatusLabel(selectedNode.status) }}</dd>
                  </div>
                  <div v-if="selectedNode.purpose">
                    <dt>Purpose</dt>
                    <dd>{{ decodeClassB(selectedNode.purpose) }}</dd>
                  </div>
                  <div>
                    <dt>Activations</dt>
                    <dd>{{ selectedNode.activations.attempts }}</dd>
                  </div>
                  <div>
                    <dt>Model on this node</dt>
                    <dd class="mono" data-testid="inspector-model">
                      {{ selectedNode.model.configured }} / {{ selectedNode.model.answered }}
                    </dd>
                  </div>
                </dl>

                <p
                  v-if="
                    selectedNode.model.defect_note ||
                    selectedNode.model.configured !== selectedNode.model.answered
                  "
                  class="defect-note"
                  data-testid="inspector-defect-note"
                >
                  {{
                    selectedNode.model.defect_note ??
                    `Configured ${selectedNode.model.configured} but ${selectedNode.model.answered} answered.`
                  }}
                </p>

                <div v-if="selectedNode.artifacts.length > 0" class="inspector-group">
                  <span class="inspector-label">Artifacts</span>
                  <ul class="inspector-list">
                    <li v-for="art in selectedNode.artifacts" :key="art" class="mono">{{ art }}</li>
                  </ul>
                </div>

                <div v-if="selectedNode.ports.length > 0" class="inspector-group">
                  <span class="inspector-label">Ports</span>
                  <ul class="inspector-list">
                    <li v-for="port in selectedNode.ports" :key="port" class="mono">{{ port }}</li>
                  </ul>
                </div>
              </aside>
            </div>
          </main>
        </div>

        <P7RunBoardTab
          v-else-if="activeTab === 'board'"
          :loading="boardLoading"
          :error="boardError"
          :tasks="boardTasks"
          :task-locks="taskLocks"
          :lock-busy-task-id="lockBusyTaskId"
          :can-mutate="canMutate"
          @pull="pullTask"
          @push="pushTask"
          @release="releaseTask"
        />
      </div>
    </template>
  </section>
</template>

<style scoped>
/* The page fills the shell's main area: a fixed bar over a body whose parts
   scroll inside themselves (P:97, P:149). The centre is as it was; T1802 and
   T1803 rebuild it. */
.run-view {
  height: 100%;
  display: flex;
  flex-direction: column;
  min-height: 0;
  color: var(--ink-primary);
}

.run-state,
.run-muted {
  margin: 0;
  padding: var(--space-4);
  color: var(--ink-secondary);
  font-size: var(--text-sm);
}

.run-error {
  margin: 0;
  padding: var(--space-4);
  color: var(--status-failed);
  font-size: var(--text-sm);
}

.run-body {
  flex: 1;
  display: flex;
  min-height: 0;
}

.run-graph-tab {
  flex: 1;
  display: flex;
  min-width: 0;
  min-height: 0;
}

.run-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
}

/* P:274-279: the canvas's own top bar */
.run-main-head {
  flex: none;
  display: flex;
  align-items: center;
  gap: var(--space-3);
  height: 56px;
  padding: 0 18px;
  border-bottom: 1px solid var(--line);
  background: var(--ground-canvas);
}

.run-graph-name {
  font-family: var(--font-mono);
  font-size: var(--text-xl);
  font-weight: 600;
}

.run-pinned {
  padding: 3px 8px;
  border-radius: var(--radius-6);
  border: 1px solid var(--line);
  font-family: var(--font-mono);
  font-size: var(--text-11-5);
  color: var(--ink-muted);
}

.run-readonly {
  font-size: 12.5px;
  color: var(--ink-muted);
}

.run-main-body {
  flex: 1;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 260px;
  gap: var(--space-4);
  align-items: stretch;
  padding: var(--space-4);
  min-height: 0;
  overflow: auto;
}

.node-inspector,
.graph-canvas,
.live-session,
.inline-decisions {
  padding: var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.observe-center {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  min-width: 0;
}

/* v14 §5.1 (T1802): the canvas fills the centre's height above a floor; the
   live session and the decisions sit under it and the body scrolls. */
.graph-canvas {
  flex: 1 1 480px;
  min-height: 480px;
}

.rail-heading,
.section-heading {
  margin: 0;
  font-size: var(--text-xs);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-secondary);
}

.defect-note {
  margin: 0;
  padding: var(--space-2);
  border: 1px solid var(--status-waiting);
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  color: var(--status-waiting);
}

.inspector-group {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.inspector-label {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.inspector-list {
  margin: 0;
  padding-left: var(--space-3);
  font-size: var(--text-xs);
  color: var(--ink-primary);
}

.mono {
  font-family: var(--font-mono);
}

.btn-primary,
.btn-secondary,
.btn-danger {
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  cursor: pointer;
  border: 1px solid var(--line);
}

.btn-primary {
  background: var(--accent);
  color: var(--ink-inverse);
  border-color: var(--accent);
}

.btn-secondary {
  background: var(--ground-raised);
  color: var(--ink-primary);
}

.btn-danger {
  background: transparent;
  color: var(--status-failed);
  border-color: var(--status-failed);
}
</style>
