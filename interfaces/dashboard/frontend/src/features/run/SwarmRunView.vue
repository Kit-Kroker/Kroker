<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { controlPlane, dataPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlaneComponents } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import P7DecisionCard from '../../shared/P7DecisionCard.vue'
import Activity from './swarm/Activity.vue'
import Banners from './swarm/Banners.vue'
import Criteria from './swarm/Criteria.vue'
import Roster from './swarm/Roster.vue'
import Steer from './swarm/Steer.vue'
import SwarmHeader from './swarm/SwarmHeader.vue'
import { mergeAnswer } from './swarm/swarm.adapter'
import TaskBoard from './swarm/TaskBoard.vue'

type SwarmRun = components['schemas']['SwarmRun']
type Decision = components['schemas']['Decision']
type BoardTask = DataPlaneComponents['schemas']['Task']
type ActivityRow = DataPlaneComponents['schemas']['ActivityRow']

const props = defineProps<{
  run: SwarmRun
  decisions: Decision[]
}>()

const emit = defineEmits<{
  refresh: []
  /** A timed re-read of the run: no loading line, a failure changes nothing. */
  poll: []
}>()

/** How often an active swarm is read again; the contract serves no stream. */
const POLL_MS = 3000

const auth = useAuthStore()
const shell = useShellStore()
const ui = useUiStore()

const activity = ref<ActivityRow[]>([])
const activityError = ref<string | null>(null)

const steering = ref(false)
const steerStatus = ref<string | null>(null)
const steerError = ref<string | null>(null)
const cancelling = ref(false)

const decisionBusyId = ref<string | null>(null)
const decisionErrors = ref<Record<string, string>>({})

const boardTasks = ref<BoardTask[]>([])
const boardLoading = ref(false)
const boardError = ref<string | null>(null)
const canMutate = computed(() => auth.canJudge && auth.canStartWork)
const isActive = computed(() => props.run.outcome === 'running' || props.run.outcome === 'queued')
const openDecisions = computed(() => props.decisions.filter((d) => d.state === 'open'))
const merge = computed(() => mergeAnswer(props.decisions, props.run.id))
// The mapped role of FR-SWM-033: a person the decision waits on, or one who
// holds its role in this project.
const canApprove = computed(() => {
  const decision = merge.value?.decision
  if (!auth.canJudge || !decision || props.run.merge?.approved_by) return false
  const me = auth.me?.principal.id
  const role = auth.me?.projects.find((p) => p.project.id === props.run.project.id)?.role
  return decision.waiting_on.some((p) => p.id === me) || role === decision.routed_role
})
function newKey(prefix: string): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}_${crypto.randomUUID()}`
  }
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
}

async function loadActivity(quiet = false): Promise<void> {
  const runId = props.run.id
  if (!quiet) activityError.value = null
  await auth.ensureGatewayToken()
  const res = await dataPlane.GET('/runs/{run_id}/activity', {
    params: { path: { run_id: runId } },
  })
  if (runId !== props.run.id) return
  if (res.response.ok && res.data) {
    activity.value = res.data.items
    activityError.value = null
  } else if (!quiet) {
    activityError.value = res.error?.detail ?? 'Could not load activity'
    activity.value = []
  }
}

async function loadBoard(quiet = false): Promise<void> {
  const runId = props.run.id
  if (!quiet) {
    boardLoading.value = true
    boardError.value = null
  }
  try {
    await auth.ensureGatewayToken()
    const res = await dataPlane.GET('/runs/{run_id}/board/tasks', {
      params: { path: { run_id: runId } },
    })
    if (runId !== props.run.id) return
    if (res.response.ok && res.data) {
      boardTasks.value = res.data.items
      boardError.value = null
    } else if (!quiet) {
      boardError.value = res.error?.detail ?? 'Could not load board tasks'
      boardTasks.value = []
    }
  } finally {
    if (runId === props.run.id) boardLoading.value = false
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

async function submitSteer(body: { text: string; agent?: string }): Promise<void> {
  if (!canMutate.value) return
  const runId = props.run.id
  steering.value = true
  steerError.value = null
  steerStatus.value = null
  try {
    const res = await controlPlane.POST('/runs/{run_id}/steer', {
      params: {
        path: { run_id: runId },
        header: { 'Idempotency-Key': newKey('steer') },
      },
      body,
    })
    if (runId !== props.run.id) return
    if (res.response.ok && res.data) {
      steerStatus.value =
        res.data.delivery === 'delivered' ? 'Delivered to swarm' : 'Queued for next claim'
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

function approveMerge(): void {
  const gate = merge.value
  if (!gate || !canApprove.value) return
  void answerDecision({
    decisionId: gate.decision.id,
    version: gate.decision.version,
    outcome: gate.answerId,
  })
}

watch(
  () => props.run.id,
  () => {
    boardTasks.value = []
    steerStatus.value = null
    steerError.value = null
    void loadActivity()
    void loadBoard()
  },
)

let timer: ReturnType<typeof setInterval> | undefined
let polling = false

async function poll(): Promise<void> {
  if (polling || !isActive.value || document.visibilityState === 'hidden') return
  polling = true
  try {
    await Promise.all([loadBoard(true), loadActivity(true)])
    emit('poll')
  } catch {
    // the next tick reads again
  } finally {
    polling = false
  }
}

onMounted(() => {
  void loadActivity()
  void loadBoard()
  timer = setInterval(() => void poll(), POLL_MS)
})

onBeforeUnmount(() => clearInterval(timer))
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
        <Banners
          :run="run"
          :can-approve="canApprove"
          :busy="!!merge && decisionBusyId === merge.decision.id"
          @approve="approveMerge"
        />
        <p v-if="merge && decisionErrors[merge.decision.id]" class="err">
          {{ decisionErrors[merge.decision.id] }}
        </p>
        <TaskBoard
          :tasks="boardTasks"
          :loading="boardLoading"
          :error="boardError"
          :recorded="!isActive"
        />
      </div>

      <aside class="swarm-right" data-testid="swarm-right">
        <section v-if="openDecisions.length > 0" class="decisions" data-testid="swarm-decisions">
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

        <Activity :rows="activity" :error="activityError" />

        <Steer
          v-if="canMutate && isActive"
          :roster="run.roster"
          :sending="steering"
          :status="steerStatus"
          :error="steerError"
          :reset-key="run.id"
          @send="submitSteer"
        />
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
  display: flex;
  flex-direction: column;
}

.swarm-left {
  flex: none;
  width: 330px;
  overflow: auto;
  gap: 18px;
  padding: 16px 18px 24px;
  border-right: 1px solid var(--line);
}

.swarm-centre {
  flex: 1;
  min-width: 0;
  overflow: auto;
  gap: 12px;
  padding: 16px 20px 24px;
}

/* The decision and the steer box hold their place; the activity scrolls. */
.swarm-right {
  flex: none;
  width: 380px;
  overflow: hidden;
  border-left: 1px solid var(--line);
}

.decisions {
  flex: 0 1 auto;
  max-height: 55%;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  margin: 14px 14px 0;
}

.section-title {
  margin: 0;
  font-size: var(--text-md);
}

.footnote {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.err {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--status-failed);
}

/* NFR-P7-13, D3: narrow windows. */
@media (max-width: 1279px) {
  .swarm-left {
    width: 260px;
  }

  .swarm-right {
    width: 320px;
  }
}
</style>
