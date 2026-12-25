<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, ref } from 'vue'
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlane } from '../../api/generated/data-plane/schema'
import P7DecisionCard from '../../shared/P7DecisionCard.vue'
import { decodeClassB } from '../../shared/classB'
import P7RunLiveSession from './P7RunLiveSession.vue'
import { defectNote, isCodeNode, statusView, type SessionRef } from './runInspector.adapter'

type RunNode = components['schemas']['RunGraph']['nodes'][number]
type Decision = components['schemas']['Decision']
type Task = DataPlane['schemas']['Task']
type TaskLock = components['schemas']['TaskLock']
type SessionEvent = DataPlane['schemas']['SessionEvent']
type Answer = {
  decisionId: string
  version: number
  outcome: string
  text?: string
  thawTests?: boolean
}

const props = withDefaults(
  defineProps<{
    node: RunNode
    // The run's open tool escalations.
    escalations?: Decision[]
    canJudge?: boolean
    busyId?: string | null
    errors?: Record<string, string>
    tasks?: Task[]
    tasksError?: string | null
    session?: SessionRef | null
    events?: SessionEvent[]
    sessionError?: string | null
    pulled?: TaskLock | null
    canMutate: boolean
    active: boolean
    lockBusy?: boolean
    steering?: boolean
    steerStatus?: string | null
    steerError?: string | null
  }>(),
  {
    escalations: () => [],
    canJudge: false,
    busyId: null,
    errors: () => ({}),
    tasks: () => [],
    tasksError: null,
    session: null,
    events: () => [],
    sessionError: null,
    pulled: null,
    lockBusy: false,
    steering: false,
    steerStatus: null,
    steerError: null,
  },
)

const emit = defineEmits<{
  'open-board': []
  steer: [text: string]
  pull: [taskId: string]
  push: [taskId: string]
  release: [taskId: string]
  answer: [payload: Answer]
}>()

const status = computed(() => statusView(props.node.status))
const code = computed(() => isCodeNode(props.node))
const note = computed(() => defectNote(props.node.model))
const differs = computed(
  () => props.node.model && props.node.model.configured !== props.node.model.answered,
)
const attempts = computed(() => props.node.activations?.attempts ?? 0)

const cards = ref<HTMLElement | null>(null)

function jumpToDecision(): void {
  cards.value?.scrollIntoView?.({ block: 'nearest' })
  cards.value?.focus()
}
</script>

<template>
  <aside class="inspector" data-testid="run-node-inspector" :data-status="node.status">
    <header class="inspector-head">
      <div class="kind-line">
        <span data-testid="inspector-kind">{{ node.kind }}</span>
        <span class="mono" data-testid="inspector-type">{{ node.type }}</span>
      </div>
      <h2 class="title" data-testid="inspector-title">{{ node.id }}</h2>
      <p v-if="node.purpose" class="purpose" data-testid="inspector-purpose">
        {{ decodeClassB(node.purpose) }}
      </p>
    </header>

    <div class="inspector-body">
      <div class="status-box" :class="`is-${status.tone}`">
        <div class="status-line">
          <span class="status-glyph" aria-hidden="true">{{ status.glyph }}</span>
          <span class="status-label" data-testid="inspector-status-label">{{ status.label }}</span>
          <span class="status-raw mono" data-testid="inspector-status-raw">{{ node.status }}</span>
        </div>
        <button
          v-if="code && escalations.length > 0"
          type="button"
          class="jump"
          data-testid="inspector-decision-jump"
          @click="jumpToDecision"
        >
          <span
            >◉ Tool escalation · {{ canJudge ? 'approve or deny' : 'waiting for a person' }}</span
          ><span aria-hidden="true">→</span>
        </button>
      </div>

      <section v-if="node.model">
        <h3 class="label">Model on this node</h3>
        <div class="model" :class="{ 'has-defect': note }" data-testid="inspector-model">
          <div class="model-row">
            <span class="model-key">configured</span>
            <span class="mono model-configured" data-testid="inspector-model-configured">{{
              node.model.configured
            }}</span>
          </div>
          <div class="model-row">
            <span class="model-key">answered</span>
            <span
              class="mono"
              :class="{ 'is-different': differs }"
              data-testid="inspector-model-answered"
              >{{ node.model.answered }}</span
            >
          </div>
          <p v-if="note" class="defect" data-testid="inspector-defect-note">{{ note }}</p>
        </div>
      </section>

      <template v-if="code">
        <section data-testid="inspector-inner">
          <div class="inner-head">
            <h3 class="label">Inside code · read-only</h3>
            <button
              type="button"
              class="link"
              data-testid="run-open-board-btn"
              @click="emit('open-board')"
            >
              Board →
            </button>
          </div>
          <StateNote kind="error" v-if="tasksError">{{ tasksError }}</StateNote>
          <StateNote kind="empty" v-else-if="tasks.length === 0">No tasks yet</StateNote>
          <ul v-else class="rows tasks">
            <li v-for="task in tasks" :key="task.id" class="task" data-testid="inspector-task">
              <div class="task-line">
                <span class="mono task-id">{{ task.id }}</span>
                <span class="task-title">{{ decodeClassB(task.title) }}</span>
              </div>
              <div class="task-meta mono">
                <span>{{ task.status }}</span>
                <span v-if="task.claim && !task.claim.released_at">{{ task.claim.claimer }}</span>
              </div>
            </li>
          </ul>
        </section>

        <P7RunLiveSession
          :session-id="session?.sessionId ?? null"
          :task-id="session?.taskId ?? null"
          :events="events"
          :session-error="sessionError"
          :pulled="pulled"
          :can-mutate="canMutate"
          :active="active"
          :escalated="escalations.length > 0"
          :lock-busy="lockBusy"
          :steering="steering"
          :steer-status="steerStatus"
          :steer-error="steerError"
          @steer="emit('steer', $event)"
          @pull="emit('pull', $event)"
          @push="emit('push', $event)"
          @release="emit('release', $event)"
        />

        <div
          v-if="escalations.length > 0"
          ref="cards"
          class="escalations"
          tabindex="-1"
          role="group"
          aria-label="Tool escalation"
          data-testid="inspector-escalation"
        >
          <P7DecisionCard
            v-for="decision in escalations"
            :key="decision.id"
            :decision="decision"
            :can-judge="canJudge"
            :busy="busyId === decision.id"
            :error="errors[decision.id] ?? null"
            @answer="emit('answer', $event)"
          />
        </div>
      </template>

      <section v-if="attempts > 0" data-testid="inspector-activations">
        <h3 class="label">Activations</h3>
        <p class="muted">{{ attempts }} {{ attempts === 1 ? 'attempt' : 'attempts' }}</p>
        <ul class="activations">
          <li
            v-for="(seconds, idx) in node.activations.durations_s"
            :key="idx"
            class="activation mono"
            data-testid="inspector-activation"
          >
            #{{ idx + 1 }} {{ seconds }}s
          </li>
        </ul>
      </section>

      <section v-if="node.artifacts?.length">
        <h3 class="label">Emitted · claim-check refs</h3>
        <ul class="boxes">
          <li
            v-for="ref_ in node.artifacts"
            :key="ref_"
            class="box mono"
            data-testid="inspector-ref"
          >
            {{ ref_ }}
          </li>
        </ul>
      </section>

      <section v-if="node.ports?.length">
        <h3 class="label">Ports</h3>
        <ul class="boxes">
          <li v-for="port in node.ports" :key="port" class="box mono" data-testid="inspector-port">
            {{ port }}
          </li>
        </ul>
      </section>
    </div>
  </aside>
</template>

<style scoped>
/* P:418-518 */
.inspector {
  flex: none;
  width: 372px;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  min-height: 0;
  border-left: 1px solid var(--line);
  background: var(--ground-shell);
}

.inspector-head {
  flex: none;
  padding: 18px 20px 14px;
  border-bottom: 1px solid var(--line);
}

.inspector-body {
  flex: 1;
  min-height: 0;
  overflow: hidden auto;
  padding: 16px 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

/* the column scrolls; its blocks keep their height */
.inspector-body > * {
  flex: none;
}

.kind-line {
  display: flex;
  justify-content: space-between;
  gap: var(--space-2);
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.title {
  margin: 6px 0 0;
  font-family: var(--font-mono);
  font-size: var(--text-19);
  font-weight: var(--weight-semibold);
  overflow-wrap: anywhere;
}

.purpose {
  margin: 6px 0 0;
  font-size: var(--text-md);
  line-height: 1.5;
  color: var(--ink-secondary);
}

.status-box {
  padding: 14px 16px;
  border-radius: var(--radius-10);
  border: 1px solid var(--line);
  background: var(--ground-canvas);
}

.status-box.is-done {
  border-color: var(--status-done);
  background: var(--status-done-tint);
  color: var(--status-done);
}

.status-box.is-running {
  border-color: var(--status-running);
  background: var(--status-running-tint);
  color: var(--status-running);
}

.status-box.is-waiting {
  border-color: var(--status-waiting);
  background: var(--status-waiting-tint);
  color: var(--status-waiting);
}

.status-box.is-failed {
  border-color: var(--status-failed);
  background: var(--status-failed-tint);
  color: var(--status-failed);
}

.status-box.is-idle {
  color: var(--ink-muted);
}

.status-line {
  display: flex;
  align-items: center;
  gap: 9px;
}

.status-glyph {
  font-size: var(--text-14);
}

.status-label {
  flex: 1;
  font-size: var(--text-lg);
  font-weight: var(--weight-semibold);
}

.status-raw {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.jump {
  cursor: pointer;
  margin-top: 12px;
  width: 100%;
  display: flex;
  justify-content: space-between;
  gap: var(--space-2);
  padding: 9px 11px;
  border-radius: var(--radius-7);
  border: 1px solid var(--status-waiting);
  background: var(--status-waiting-tint);
  color: var(--status-waiting);
  font-size: var(--text-md);
  text-align: left;
}

.label {
  margin: 0 0 8px;
  font-size: var(--text-sm);
  font-weight: var(--weight-regular);
  color: var(--ink-muted);
}

.model {
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  overflow: hidden;
}

.model.has-defect {
  border-color: var(--status-failed);
}

.model-row {
  display: flex;
  gap: 10px;
  padding: 7px 10px;
  font-size: var(--text-sm);
}

.model-row + .model-row {
  border-top: 1px solid var(--line);
}

.model-key {
  flex: none;
  width: 78px;
  color: var(--ink-muted);
}

.model-configured {
  color: var(--ink-secondary);
}

.is-different {
  color: var(--status-failed);
}

.defect {
  margin: 0;
  padding: 8px 10px;
  border-top: 1px solid var(--line);
  background: var(--status-failed-tint);
  font-size: var(--text-sm);
  line-height: 1.45;
  color: var(--ink-secondary);
}

.inner-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-2);
}

.link {
  cursor: pointer;
  border: none;
  background: none;
  padding: 0;
  color: var(--ink-secondary);
  font-size: var(--text-sm);
}

.rows,
.boxes,
.activations {
  list-style: none;
  margin: 0;
  padding: 0;
}

.tasks {
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  overflow: hidden;
}

.task {
  padding: 8px 10px;
  background: var(--ground-canvas);
}

.task + .task {
  border-top: 1px solid var(--line);
}

.task-line {
  display: flex;
  gap: var(--space-2);
  font-size: var(--text-12-5);
}

.task-id {
  flex: none;
  color: var(--ink-muted);
}

.task-title {
  font-weight: var(--weight-medium);
  overflow-wrap: anywhere;
}

.task-meta {
  display: flex;
  gap: var(--space-2);
  font-size: var(--text-xs);
  color: var(--ink-muted);
  overflow-wrap: anywhere;
}

.activations {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.activation {
  font-size: var(--text-12-5);
  color: var(--ink-secondary);
}

.boxes {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.box {
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius-7);
  background: var(--ground-canvas);
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}

.muted,
.error {
  margin: 0 0 6px;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.error {
  color: var(--status-failed);
}

.mono {
  font-family: var(--font-mono);
}
</style>
