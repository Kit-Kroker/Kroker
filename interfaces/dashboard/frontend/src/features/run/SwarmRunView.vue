<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { controlPlane, dataPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlaneComponents } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import P7DecisionCard from '../../shared/P7DecisionCard.vue'
import RecallPanel from '../../shared/RecallPanel.vue'
import { decodeClassB } from '../../shared/classB'
import P7RunBoardTab from './P7RunBoardTab.vue'
import Criteria from './swarm/Criteria.vue'
import Roster from './swarm/Roster.vue'
import SwarmHeader from './swarm/SwarmHeader.vue'

type SwarmRun = components['schemas']['SwarmRun']
type Decision = components['schemas']['Decision']
type TaskLock = components['schemas']['TaskLock']
type BoardTask = DataPlaneComponents['schemas']['Task']
type ActivityRow = DataPlaneComponents['schemas']['ActivityRow']

const props = defineProps<{
  run: SwarmRun
  decisions: Decision[]
}>()

const emit = defineEmits<{
  refresh: []
}>()

const auth = useAuthStore()
const shell = useShellStore()
const ui = useUiStore()

const activeTab = ref<'board' | 'recall'>('board')
const activity = ref<ActivityRow[]>([])
const activityError = ref<string | null>(null)

const steerTarget = ref('')
const steerText = ref('')
const steering = ref(false)
const steerStatus = ref<string | null>(null)
const steerError = ref<string | null>(null)
const cancelling = ref(false)

const decisionBusyId = ref<string | null>(null)
const decisionErrors = ref<Record<string, string>>({})

const boardTasks = ref<BoardTask[]>([])
const boardLoading = ref(false)
const boardError = ref<string | null>(null)
const taskLocks = ref<Record<string, TaskLock>>({})
const lockBusyTaskId = ref<string | null>(null)

const canMutate = computed(() => auth.canJudge && auth.canStartWork)
const isActive = computed(() => props.run.outcome === 'running' || props.run.outcome === 'queued')
const openDecisions = computed(() => props.decisions.filter((d) => d.state === 'open'))
function newKey(prefix: string): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}_${crypto.randomUUID()}`
  }
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
}

async function loadActivity(): Promise<void> {
  const runId = props.run.id
  activityError.value = null
  await auth.ensureGatewayToken()
  const res = await dataPlane.GET('/runs/{run_id}/activity', {
    params: { path: { run_id: runId } },
  })
  if (runId !== props.run.id) return
  if (res.response.ok && res.data) {
    activity.value = res.data.items
  } else {
    activityError.value = res.error?.detail ?? 'Could not load activity'
    activity.value = []
  }
}

async function loadBoard(): Promise<void> {
  const runId = props.run.id
  boardLoading.value = true
  boardError.value = null
  try {
    await auth.ensureGatewayToken()
    const res = await dataPlane.GET('/runs/{run_id}/board/tasks', {
      params: { path: { run_id: runId } },
    })
    if (runId !== props.run.id) return
    if (res.response.ok && res.data) {
      boardTasks.value = res.data.items
    } else {
      boardError.value = res.error?.detail ?? 'Could not load board tasks'
      boardTasks.value = []
    }
  } finally {
    boardLoading.value = false
  }
}

async function cancelRun(): Promise<void> {
  if (!canMutate.value) return
  cancelling.value = true
  try {
    const res = await controlPlane.POST('/runs/{run_id}/cancel', {
      params: {
        path: { run_id: props.run.id },
        header: { 'Idempotency-Key': newKey('cancel') },
      },
    })
    if (res.response.ok) {
      ui.toast('Swarm cancelled', 'done')
      shell.notifyWorkChanged()
      emit('refresh')
    } else {
      ui.toast(res.error?.detail ?? 'Could not cancel swarm', 'failed')
    }
  } finally {
    cancelling.value = false
  }
}

async function submitSteer(): Promise<void> {
  if (!canMutate.value || !steerText.value.trim()) return
  steering.value = true
  steerError.value = null
  steerStatus.value = null
  try {
    const body = steerTarget.value
      ? { text: steerText.value.trim(), agent: steerTarget.value }
      : { text: steerText.value.trim() }
    const res = await controlPlane.POST('/runs/{run_id}/steer', {
      params: {
        path: { run_id: props.run.id },
        header: { 'Idempotency-Key': newKey('steer') },
      },
      body,
    })
    if (res.response.ok && res.data) {
      steerStatus.value =
        res.data.delivery === 'delivered' ? 'Delivered to swarm' : 'Queued for next claim'
      steerText.value = ''
      ui.toast(steerStatus.value, 'done')
      await loadActivity()
    } else {
      steerError.value = res.error?.detail ?? 'Could not send steer'
    }
  } finally {
    steering.value = false
  }
}

async function answerDecision(payload: {
  decisionId: string
  version: number
  outcome: string
  text?: string
  thawTests?: boolean
}): Promise<void> {
  if (!auth.canJudge) return
  decisionBusyId.value = payload.decisionId
  decisionErrors.value = { ...decisionErrors.value, [payload.decisionId]: '' }
  try {
    const res = await controlPlane.POST('/decisions/{decision_id}/answer', {
      params: {
        path: { decision_id: payload.decisionId },
        header: { 'Idempotency-Key': newKey('ans') },
      },
      body: {
        outcome: payload.outcome,
        decision_version: payload.version,
        thaw_tests: payload.thawTests ?? false,
        ...(payload.text ? { text: payload.text } : {}),
      },
    })
    if (!res.response.ok || !res.data) {
      decisionErrors.value = {
        ...decisionErrors.value,
        [payload.decisionId]: res.error?.detail ?? 'Could not submit answer',
      }
      return
    }
    ui.toast('Decision answered', 'done')
    shell.notifyDecisionsChanged()
    emit('refresh')
  } finally {
    decisionBusyId.value = null
  }
}

async function pullTask(taskId: string): Promise<void> {
  if (!canMutate.value) return
  lockBusyTaskId.value = taskId
  try {
    const res = await controlPlane.POST('/runs/{run_id}/tasks/{task_id}/pull', {
      params: {
        path: { run_id: props.run.id, task_id: taskId },
        header: { 'Idempotency-Key': newKey('pull') },
      },
    })
    if (res.response.ok && res.data) {
      taskLocks.value = { ...taskLocks.value, [taskId]: res.data }
      ui.toast(`Pulled ${taskId}`, 'done')
    }
  } finally {
    lockBusyTaskId.value = null
  }
}

async function pushTask(taskId: string): Promise<void> {
  const lock = taskLocks.value[taskId]
  if (!canMutate.value || !lock?.fencing) return
  lockBusyTaskId.value = taskId
  try {
    const res = await controlPlane.POST('/runs/{run_id}/tasks/{task_id}/push', {
      params: {
        path: { run_id: props.run.id, task_id: taskId },
        header: { 'Idempotency-Key': newKey('push') },
      },
      body: { fencing: lock.fencing },
    })
    if (res.response.ok && res.data) {
      taskLocks.value = { ...taskLocks.value, [taskId]: dataOrLock(res.data) }
      ui.toast(`Pushed ${taskId}`, 'done')
    }
  } finally {
    lockBusyTaskId.value = null
  }
}

function dataOrLock(lock: TaskLock): TaskLock {
  return lock
}

async function releaseTask(taskId: string): Promise<void> {
  const lock = taskLocks.value[taskId]
  if (!canMutate.value || !lock?.fencing) return
  lockBusyTaskId.value = taskId
  try {
    const res = await controlPlane.POST('/runs/{run_id}/tasks/{task_id}/release', {
      params: {
        path: { run_id: props.run.id, task_id: taskId },
      },
      body: { fencing: lock.fencing },
    })
    if (res.response.ok) {
      const next = { ...taskLocks.value }
      delete next[taskId]
      taskLocks.value = next
      ui.toast(`Released ${taskId}`, 'done')
    }
  } finally {
    lockBusyTaskId.value = null
  }
}

watch(
  () => props.run.id,
  () => {
    boardTasks.value = []
    taskLocks.value = {}
    void loadActivity()
    void loadBoard()
  },
)

onMounted(() => {
  void loadActivity()
  void loadBoard()
})
</script>

<template>
  <div class="swarm-view" data-testid="swarm-run-view">
    <SwarmHeader
      :run="run"
      :can-cancel="canMutate && isActive"
      :cancelling="cancelling"
      @cancel="cancelRun"
    />

    <div class="swarm-frame">
      <aside class="swarm-left" data-testid="swarm-left">
        <Criteria :criteria="run.criteria" />
        <Roster :roster="run.roster" />
      </aside>

      <div class="swarm-centre" data-testid="swarm-centre">
        <div
          v-if="run.rejection"
          class="banner banner-waiting"
          data-testid="swarm-rejection-banner"
        >
          <span>{{ decodeClassB(run.rejection) }}</span>
          <RouterLink to="/brain?tab=edits" class="banner-link"
            >Review the edit in Brain →</RouterLink
          >
        </div>

        <div v-if="run.merge?.merged" class="banner banner-done" data-testid="swarm-merged-banner">
          Merged · PR #{{ run.merge.pr_number }} · the swarm is completed.
        </div>
        <div
          v-else-if="run.merge?.gate_open"
          class="banner banner-waiting"
          data-testid="swarm-merge-gate-banner"
        >
          Merge gate is open · answer the inline decision to approve merge.
        </div>

        <nav class="tab-bar" aria-label="Swarm tabs">
          <button
            type="button"
            class="tab-btn"
            :class="{ active: activeTab === 'board' }"
            data-testid="swarm-tab-board"
            @click="activeTab = 'board'"
          >
            Board
          </button>
          <button
            type="button"
            class="tab-btn"
            :class="{ active: activeTab === 'recall' }"
            data-testid="swarm-tab-recall"
            @click="activeTab = 'recall'"
          >
            Recall
          </button>
        </nav>

        <P7RunBoardTab
          class="swarm-board"
          v-if="activeTab === 'board'"
          :pull-blocked="openDecisions.some((d) => d.kind === 'tool.escalation')"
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

        <RecallPanel
          v-else
          :project-id="run.project.id"
          :run-id="run.id"
          :ensure-token="() => auth.ensureGatewayToken()"
        />
      </div>

      <aside class="swarm-right" data-testid="swarm-right">
        <section v-if="openDecisions.length > 0" class="panel" data-testid="swarm-decisions">
          <h2 class="section-title">Decisions</h2>
          <p class="footnote">The same card is in Inbox. The first answer wins.</p>
          <P7DecisionCard
            v-for="dec in openDecisions"
            :key="dec.id"
            :decision="dec"
            :can-judge="auth.canJudge"
            :busy="decisionBusyId === dec.id"
            :error="decisionErrors[dec.id] || null"
            @answer="answerDecision"
          />
        </section>

        <section class="panel" data-testid="swarm-activity">
          <h2 class="section-title">Activity</h2>
          <p v-if="activityError" class="err">{{ activityError }}</p>
          <p v-else-if="activity.length === 0" class="muted">No activity recorded yet.</p>
          <ul v-else class="activity-list">
            <li v-for="(row, idx) in activity" :key="idx" class="activity-row">
              <span class="mono glyph">{{ row.glyph }}</span>
              <div class="activity-content">
                <div class="activity-meta">
                  <strong>{{ row.principal }}</strong>
                  <span>{{ row.time }}</span>
                </div>
                <p class="activity-text">{{ decodeClassB(row.text) }}</p>
              </div>
            </li>
          </ul>
        </section>

        <section v-if="canMutate && isActive" class="panel" data-testid="swarm-steer">
          <h2 class="section-title">Steer</h2>
          <form class="steer-form" @submit.prevent="submitSteer">
            <label class="field">
              <span class="field-label">Target</span>
              <select v-model="steerTarget" class="input" data-testid="swarm-steer-target">
                <option value="">Whole swarm</option>
                <option v-for="slot in run.roster" :key="slot.session_id" :value="slot.session_id">
                  {{ slot.agent }} ({{ slot.session_id }})
                </option>
              </select>
            </label>
            <textarea
              v-model="steerText"
              rows="2"
              class="input"
              placeholder="Instruction delivered at next claim…"
              data-testid="swarm-steer-input"
            />
            <p v-if="steerError" class="err">{{ steerError }}</p>
            <p v-if="steerStatus" class="status-note" data-testid="swarm-steer-status">
              {{ steerStatus }}
            </p>
            <button
              type="submit"
              class="btn-primary"
              :disabled="steering || !steerText.trim()"
              data-testid="swarm-steer-submit"
            >
              {{ steering ? 'Sending…' : 'Send steer' }}
            </button>
          </form>
        </section>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.swarm-view {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.swarm-frame {
  flex: 1;
  min-height: 0;
  display: flex;
}

.swarm-left,
.swarm-centre,
.swarm-right {
  box-sizing: border-box;
  overflow: auto;
  display: flex;
  flex-direction: column;
}

.swarm-left {
  flex: none;
  width: 330px;
  gap: 18px;
  padding: 16px 18px 24px;
  border-right: 1px solid var(--line);
}

.swarm-centre {
  flex: 1;
  min-width: 0;
  gap: 12px;
  padding: 16px 20px 24px;
}

/* Five columns keep a readable width; the centre scrolls when narrower. */
.swarm-board {
  flex: none;
  min-width: 720px;
}

.swarm-right {
  flex: none;
  width: 380px;
  gap: 12px;
  padding: 16px 18px 24px;
  border-left: 1px solid var(--line);
}

.banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-md);
  font-size: var(--text-xs);
}

.banner-waiting {
  border: 1px solid var(--status-waiting);
  background: var(--ground-raised);
  color: var(--status-waiting);
}

.banner-done {
  border: 1px solid var(--status-done);
  background: var(--status-done-tint);
  color: var(--status-done);
}

.banner-link {
  color: var(--ink-primary);
  text-decoration: underline;
}

.tab-bar {
  display: flex;
  gap: var(--space-2);
}

.tab-btn {
  padding: 6px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-raised);
  color: var(--ink-secondary);
  font-size: var(--text-xs);
  cursor: pointer;
}

.tab-btn.active {
  border-color: var(--line-strong);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font-weight: 500;
}

.panel {
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.section-title {
  margin: 0;
  font-size: var(--text-md);
}

.activity-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.activity-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.footnote,
.muted {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.activity-row {
  display: flex;
  gap: var(--space-2);
  padding-bottom: var(--space-2);
  border-bottom: 1px solid var(--line);
}

.activity-text {
  margin: 2px 0 0;
  font-size: var(--text-xs);
}

.glyph,
.mono {
  font-family: var(--font-mono);
}

.steer-form,
.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.field-label {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.input {
  padding: 6px 8px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-xs);
}

.btn-primary {
  padding: 6px 12px;
  border: 0;
  border-radius: var(--radius-sm);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-size: var(--text-xs);
  cursor: pointer;
}

.status-note {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--status-done);
}

.err {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--status-failed);
}
</style>
