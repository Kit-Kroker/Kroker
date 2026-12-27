<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, ref } from 'vue'
import type { components as ControlPlane } from '../../api/generated/control-plane/schema'
import type { components as DataPlane } from '../../api/generated/data-plane/schema'
import { eventLine, type EventLine, lockHoursLeft } from './runInspector.adapter'

type SessionEvent = DataPlane['schemas']['SessionEvent']
type TaskLock = ControlPlane['schemas']['TaskLock']

const props = withDefaults(
  defineProps<{
    sessionId: string | null
    taskId: string | null
    events?: SessionEvent[]
    sessionError?: string | null
    pulled?: TaskLock | null
    canMutate: boolean
    active: boolean
    // An open tool escalation holds the session.
    escalated?: boolean
    lockBusy?: boolean
    steering?: boolean
    steerStatus?: string | null
    steerError?: string | null
  }>(),
  {
    events: () => [],
    sessionError: null,
    pulled: null,
    escalated: false,
    lockBusy: false,
    steering: false,
    steerStatus: null,
    steerError: null,
  },
)

const emit = defineEmits<{
  steer: [text: string]
  pull: [taskId: string]
  push: [taskId: string]
  release: [taskId: string]
}>()

const QUEUED = 'Guidance is queued and delivered when it resumes.'
const DELIVERED = 'Delivered as a user turn at the next tool boundary.'

const steerInput = ref('')

const lines = computed(() =>
  props.events.map(eventLine).filter((line): line is EventLine => line !== null),
)
const controls = computed(() => props.canMutate && props.active)
const steerHelp = computed(() => props.steerStatus ?? (props.escalated ? QUEUED : DELIVERED))

const hoursLeft = computed(() => lockHoursLeft(props.pulled?.expires_at))
const pulledText = computed(() => {
  const lock = props.pulled
  if (!lock) return ''
  const parts = [`${lock.task_id} is on your machine`]
  if (lock.branch) parts.push(lock.branch)
  parts.push('the run waits for you')
  if (hoursLeft.value !== null) parts.push(`lock expires in ${hoursLeft.value}h`)
  return parts.join(' · ')
})

function pull(): void {
  if (props.taskId) emit('pull', props.taskId)
}

function submitSteer(): void {
  emit('steer', steerInput.value)
  if (steerInput.value.trim()) steerInput.value = ''
}
</script>

<template>
  <section class="live-session" data-testid="run-live-session">
    <div class="session-head">
      <span class="session-title">Live session</span>
      <span v-if="sessionId" class="session-ref" data-testid="run-session-ref">
        {{ sessionId }} · {{ taskId }}
      </span>
      <span class="session-spacer"></span>
      <button
        v-if="sessionId && controls && !pulled"
        type="button"
        class="session-btn"
        data-testid="run-pull-btn"
        title="Hand the task branch to your machine; the run waits at this task"
        :disabled="escalated || lockBusy"
        @click="pull"
      >
        Pull to local
      </button>
    </div>

    <p
      v-if="sessionId && controls && !pulled && escalated"
      class="session-note"
      data-testid="run-pull-blocked"
    >
      Answer the tool escalation first.
    </p>

    <div v-if="pulled" class="pulled">
      <p class="pulled-text" data-testid="run-pulled">{{ pulledText }}</p>
      <div v-if="canMutate" class="pulled-actions">
        <button
          type="button"
          class="session-btn"
          data-testid="run-push-btn"
          :disabled="lockBusy"
          @click="emit('push', pulled.task_id)"
        >
          ⇡ Push back
        </button>
        <button
          type="button"
          class="session-btn"
          data-testid="run-release-btn"
          :disabled="lockBusy"
          @click="emit('release', pulled.task_id)"
        >
          Release
        </button>
      </div>
    </div>

    <p v-if="!sessionId && !pulled" class="session-note">No live session</p>
    <StateNote kind="error" v-else-if="sessionError" class="session-line">{{
      sessionError
    }}</StateNote>
    <StateNote kind="empty" v-else-if="sessionId && lines.length === 0" class="session-line">
      No session events recorded yet.
    </StateNote>
    <ul v-if="lines.length > 0" class="session-events" data-testid="session-events-list">
      <li v-for="(line, idx) in lines" :key="idx" class="session-event" data-testid="session-event">
        <span class="event-who" :class="`is-${line.who}`" data-testid="session-event-who">{{
          line.who
        }}</span>
        <span class="event-text" data-testid="session-event-text">{{ line.text }}</span>
      </li>
    </ul>

    <form
      v-if="controls"
      class="steer-form"
      data-testid="run-steer-form"
      @submit.prevent="submitSteer"
    >
      <div class="steer-row">
        <input
          v-model="steerInput"
          type="text"
          class="steer-input"
          aria-label="Guidance for the agent"
          placeholder="Steer the agent…"
          data-testid="run-steer-input"
        />
        <button
          type="submit"
          class="session-btn steer-send"
          data-testid="run-steer-submit"
          :disabled="steering"
        >
          Send
        </button>
      </div>
      <p class="steer-help" data-testid="run-steer-help">{{ steerHelp }}</p>
      <p v-if="steerError" class="session-error" data-testid="run-steer-error">{{ steerError }}</p>
    </form>
  </section>
</template>

<style scoped>
/* P:453-487 */
.live-session {
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-canvas);
  overflow: hidden;
}

.session-head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: 8px 10px;
  border-bottom: 1px solid var(--line);
}

.session-title {
  font-size: var(--text-12-5);
  font-weight: var(--weight-medium);
}

.session-ref {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-muted);
  overflow-wrap: anywhere;
}

.session-spacer {
  flex: 1;
}

.session-btn {
  cursor: pointer;
  padding: 3px 9px;
  border-radius: var(--radius-6);
  border: 1px solid var(--line-strong);
  background: none;
  color: var(--ink-primary);
  font-size: var(--text-sm);
}

.session-btn:disabled {
  cursor: default;
  color: var(--ink-muted);
}

.session-line {
  padding: 9px 10px;
}

.session-note,
.session-error,
.pulled-text {
  margin: 0;
  padding: 9px 10px;
  font-size: var(--text-sm);
  line-height: 1.45;
  color: var(--ink-muted);
}

.session-error {
  color: var(--status-failed);
}

.pulled {
  border-bottom: 1px solid var(--line);
}

.pulled-text {
  color: var(--ink-secondary);
  overflow-wrap: anywhere;
}

.pulled-actions {
  display: flex;
  gap: var(--space-2);
  padding: 0 10px 9px;
}

.session-events {
  list-style: none;
  margin: 0;
  padding: 9px 10px;
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.session-event {
  display: flex;
  gap: 10px;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  line-height: 1.45;
}

.event-who {
  flex: none;
  width: 38px;
  color: var(--ink-muted);
}

.event-who.is-hook {
  color: var(--status-waiting);
}

.event-who.is-agent {
  color: var(--status-running);
}

.event-text {
  flex: 1;
  color: var(--ink-secondary);
  overflow-wrap: anywhere;
}

.steer-form {
  border-top: 1px solid var(--line);
}

.steer-row {
  display: flex;
  gap: var(--space-2);
  padding: 8px;
}

.steer-input {
  flex: 1;
  min-width: 0;
  padding: 7px 10px;
  border-radius: var(--radius-7);
  border: 1px solid var(--line-strong);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font-size: var(--text-12-5);
}

.steer-send {
  padding: 7px 12px;
  border-radius: var(--radius-7);
  font-size: var(--text-12-5);
  font-weight: var(--weight-medium);
}

.steer-help {
  margin: 0;
  padding: 0 10px 9px;
  font-size: var(--text-xs);
  line-height: 1.45;
  color: var(--ink-muted);
}
</style>
