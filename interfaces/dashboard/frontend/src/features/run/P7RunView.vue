<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { ModeChip } from '@kroker/ui'
import { controlPlane, dataPlane, getGatewayToken } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlaneComponents } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import P7DecisionCard from '../../shared/P7DecisionCard.vue'
import RecallPanel from '../../shared/RecallPanel.vue'
import { decodeClassB } from '../../shared/classB'
import P7RunBoardTab from './P7RunBoardTab.vue'
import P7RunLiveSession from './P7RunLiveSession.vue'
import SwarmRunView from './SwarmRunView.vue'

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
    tab: 'observe',
  },
)

const auth = useAuthStore()
const shell = useShellStore()
const ui = useUiStore()

const activeTab = ref<'observe' | 'board' | 'recall'>(
  props.tab === 'board' || props.tab === 'recall' ? props.tab : 'observe',
)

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

function formatCost(cost: number | null): string {
  if (cost === null) return 'unpriced'
  return `$${cost.toFixed(2)}`
}

function formatElapsed(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)}s`
  const mins = Math.floor(seconds / 60)
  if (mins < 60) return `${mins}m`
  const hrs = Math.floor(mins / 60)
  return `${hrs}h ${mins % 60}m`
}

function selectNode(nodeId: string): void {
  selectedNodeId.value = nodeId
}

function switchTab(tab: 'observe' | 'board' | 'recall'): void {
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
      <header class="run-header" data-testid="run-header">
        <div class="run-header-top">
          <div class="run-title-group">
            <ModeChip :mode="run.mode" />
            <span class="run-id mono">{{ run.id }}</span>
            <h1 class="run-title" data-testid="run-title">
              {{ decodeClassB(run.title ?? 'untitled') }}
            </h1>
          </div>
          <div class="run-header-actions">
            <span class="run-badge" data-testid="run-outcome">{{ run.outcome }}</span>
            <span v-if="graph?.graph_sha" class="run-pinned" data-testid="run-pinned">
              {{ graph.graph_name ?? 'graph' }} · pinned · {{ graph.graph_sha.slice(0, 7) }}
            </span>
            <button
              v-if="canMutate && isActiveRun"
              type="button"
              class="btn-danger"
              data-testid="run-cancel-btn"
              :disabled="cancellingRun"
              @click="cancelRun"
            >
              Cancel run
            </button>
          </div>
        </div>

        <nav class="run-tabs" aria-label="Run tabs">
          <button
            type="button"
            class="tab-btn"
            :class="{ active: activeTab === 'observe' }"
            data-testid="run-tab-observe"
            @click="switchTab('observe')"
          >
            Observe
          </button>
          <button
            type="button"
            class="tab-btn"
            :class="{ active: activeTab === 'board' }"
            data-testid="run-tab-board"
            @click="switchTab('board')"
          >
            Board
          </button>
          <button
            type="button"
            class="tab-btn"
            :class="{ active: activeTab === 'recall' }"
            data-testid="run-tab-recall"
            @click="switchTab('recall')"
          >
            Recall
          </button>
        </nav>
      </header>

      <div v-if="activeTab === 'observe'" class="observe-layout" data-testid="run-observe-tab">
        <aside class="run-rail" data-testid="run-rail">
          <h2 class="rail-heading">Run status</h2>
          <dl class="rail-list">
            <div>
              <dt>State</dt>
              <dd>{{ run.state }}</dd>
            </div>
            <div v-if="run.mode === 'chain' && 'progress' in run">
              <dt>Progress</dt>
              <dd>{{ run.progress.done }} / {{ run.progress.total }}</dd>
            </div>
            <div>
              <dt>Spend</dt>
              <dd>
                {{ formatCost(run.cost_usd) }}
                <span v-if="run.budget_usd !== null"> / ${{ run.budget_usd }}</span>
              </dd>
            </div>
            <div>
              <dt>Elapsed</dt>
              <dd>{{ formatElapsed(run.elapsed_s) }}</dd>
            </div>
            <div v-if="'dev_note' in run && run.dev_note">
              <dt>Dev note</dt>
              <dd class="mono">{{ run.dev_note }}</dd>
            </div>
            <div v-if="run.waiting_on">
              <dt>Waiting on</dt>
              <dd>{{ run.waiting_on }}</dd>
            </div>
          </dl>

          <div class="outcome-legend" data-testid="run-outcome-legend">
            <span class="legend-item">done</span>
            <span class="legend-item">running</span>
            <span class="legend-item">waiting</span>
            <span class="legend-item">failed</span>
            <span class="legend-item">not reached</span>
          </div>
        </aside>

        <div class="observe-center">
          <section class="graph-canvas" data-testid="run-graph-canvas">
            <div class="section-head">
              <h2 class="section-heading">Graph (read-only)</h2>
              <span v-if="graph?.active_path?.length" class="active-path">
                Active path: {{ graph.active_path.join(' → ') }}
              </span>
            </div>

            <div v-if="graph && graph.nodes.length > 0" class="nodes-grid">
              <button
                v-for="node in graph.nodes"
                :key="node.id"
                type="button"
                class="graph-node"
                :class="[
                  `node-${node.status}`,
                  {
                    selected: selectedNode?.id === node.id,
                    'on-active-path': graph.active_path.includes(node.id),
                  },
                ]"
                :data-testid="`run-node-${node.id}`"
                @click="selectNode(node.id)"
              >
                <span class="node-id mono">{{ node.id }}</span>
                <span class="node-status">{{ nodeStatusLabel(node.status) }}</span>
              </button>
            </div>
            <p v-else class="run-muted">No graph attached to this run.</p>

            <div v-if="graph && graph.edges.length > 0" class="edges-list">
              <span
                v-for="(edge, idx) in graph.edges"
                :key="idx"
                class="edge-chip"
                :class="{ 'edge-revise': edge.kind === 'revise', traversed: edge.traversed }"
              >
                {{ edge.from }} → {{ edge.to }}
                <template v-if="edge.kind === 'revise'">(revise)</template>
              </span>
            </div>

            <div v-if="graph && graph.outcome_sinks.length > 0" class="sinks-line">
              Outcome sinks: {{ graph.outcome_sinks.join(', ') }}
            </div>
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

      <div v-else class="recall-tab" data-testid="run-recall-tab">
        <RecallPanel
          :project-id="run.project.id"
          :run-id="run.id"
          :ensure-token="auth.ensureGatewayToken"
        />
      </div>
    </template>
  </section>
</template>

<style scoped>
.run-view {
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.run-state,
.run-muted {
  margin: 0;
  color: var(--ink-secondary);
  font-size: var(--text-sm);
}

.run-error {
  margin: 0;
  color: var(--status-failed);
  font-size: var(--text-sm);
}

.run-header {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  border-bottom: 1px solid var(--line);
  padding-bottom: var(--space-3);
}

.run-header-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-3);
  flex-wrap: wrap;
}

.run-title-group,
.run-header-actions {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.run-title {
  margin: 0;
  font-size: var(--text-lg);
  color: var(--ink-primary);
}

.run-id,
.run-pinned,
.run-badge {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.run-badge {
  padding: 2px var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
}

.run-tabs {
  display: flex;
  gap: var(--space-2);
}

.tab-btn {
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-raised);
  color: var(--ink-secondary);
  font-size: var(--text-xs);
  cursor: pointer;
}

.tab-btn.active {
  border-color: var(--accent);
  color: var(--ink-primary);
}

.observe-layout {
  display: grid;
  grid-template-columns: 220px minmax(0, 1fr) 260px;
  gap: var(--space-4);
  align-items: start;
}

.run-rail,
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

.rail-heading,
.section-heading {
  margin: 0;
  font-size: var(--text-xs);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-secondary);
}

.section-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
}

.rail-list {
  margin: 0;
  display: grid;
  gap: var(--space-2);
}

.rail-list > div {
  display: flex;
  justify-content: space-between;
  gap: var(--space-2);
  font-size: var(--text-xs);
}

.rail-list dt {
  color: var(--ink-secondary);
}

.rail-list dd {
  margin: 0;
  color: var(--ink-primary);
  text-align: right;
}

.outcome-legend {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1);
}

.legend-item {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
  padding: 2px var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
}

.nodes-grid {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.graph-node {
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-shell);
  color: var(--ink-primary);
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  cursor: pointer;
}

.graph-node.selected {
  border-color: var(--accent);
}

.node-status {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.edges-list {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1);
}

.edge-chip {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
  padding: 2px var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
}

.edge-revise {
  color: var(--status-waiting);
}

.active-path,
.sinks-line {
  font-size: var(--text-xs);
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
  color: var(--ink-on-accent);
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
