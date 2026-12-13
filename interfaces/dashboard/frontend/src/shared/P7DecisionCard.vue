<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { PrincipalAvatar, TrustZoneFrame } from '@kroker/ui'
import type { components } from '../api/generated/control-plane/schema'
import { decodeClassB } from './classB'

type Decision = components['schemas']['Decision']
type Principal = components['schemas']['Principal']

const props = withDefaults(
  defineProps<{
    decision: Decision
    canJudge: boolean
    busy?: boolean
    error?: string | null
    lateNotice?: string | null
  }>(),
  {
    busy: false,
    error: null,
    lateNotice: null,
  },
)

const emit = defineEmits<{
  answer: [
    payload: {
      decisionId: string
      version: number
      outcome: string
      text?: string
      thawTests?: boolean
    },
  ]
  'open-chat': [threadId: string]
}>()

const guidanceText = ref('')
const thawTests = ref(false)
const validationError = ref<string | null>(null)

watch(
  () => props.decision.id,
  () => {
    guidanceText.value = ''
    thawTests.value = false
    validationError.value = null
  },
)

function avatarKind(kind: Principal['kind'] | string): string {
  return kind === 'agent_session' ? 'agent' : kind
}

function principalLabel(person: Principal): string {
  return person.display_name ?? person.id
}

function relativeAge(iso: string): string {
  const ts = Date.parse(iso)
  if (Number.isNaN(ts)) return iso
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000))
  if (diffSec < 60) return `${diffSec}s ago`
  const diffMin = Math.floor(diffSec / 60)
  if (diffMin < 60) return `${diffMin}m ago`
  const diffHours = Math.floor(diffMin / 60)
  if (diffHours < 24) return `${diffHours}h ago`
  const diffDays = Math.floor(diffHours / 24)
  return `${diffDays}d ago`
}

const ageText = computed(() => relativeAge(props.decision.opened_at))
const titleText = computed(() => decodeClassB(props.decision.title))
const leadText = computed(() => decodeClassB(props.decision.lead))
const scopeText = computed(
  () => `${props.decision.project.name} · ${props.decision.work_item ?? props.decision.run_id}`,
)

const isOpen = computed(() => props.decision.state === 'open' && !props.decision.answered)
const showControls = computed(() => props.canJudge && isOpen.value)
const hasTextOption = computed(() => props.decision.answers.some((ans) => ans.requires_text))
const showThawOption = computed(() => props.decision.kind === 'gate.task')

const alsoSentToNames = computed(() =>
  props.decision.also_sent_to.map((person) => principalLabel(person)).join(', '),
)

const technicalRawText = computed(() => JSON.stringify(props.decision.technical.raw, null, 2))

function submitAnswer(option: Decision['answers'][number]): void {
  if (!showControls.value || props.busy) return
  const trimmed = guidanceText.value.trim()
  if (option.requires_text && trimmed.length === 0) {
    validationError.value = 'Guidance text is required.'
    return
  }
  validationError.value = null
  emit('answer', {
    decisionId: props.decision.id,
    version: props.decision.version,
    outcome: option.id,
    ...(trimmed.length > 0 ? { text: trimmed } : {}),
    ...(showThawOption.value ? { thawTests: thawTests.value } : {}),
  })
}

function openChat(): void {
  if (props.decision.chat) {
    emit('open-chat', props.decision.chat)
  }
}
</script>

<template>
  <article class="p7-decision-card" data-testid="p7-decision-card">
    <header class="card-header">
      <div class="header-meta">
        <span class="kind-label" data-testid="decision-kind-label">{{ decision.label }}</span>
        <span class="scope">{{ scopeText }}</span>
      </div>
      <span class="age">{{ ageText }}</span>
    </header>

    <h3 class="title" data-testid="decision-title">{{ titleText }}</h3>
    <p class="lead" data-testid="decision-lead">{{ leadText }}</p>

    <div class="routing" data-testid="decision-routing">
      <span class="routing-role">Role: {{ decision.routed_role }}</span>
      <span v-if="decision.waiting_on.length === 0" class="no-holder">
        No one holds {{ decision.routed_role }}
      </span>
      <span v-else class="waiting-list">
        <PrincipalAvatar
          v-for="person in decision.waiting_on"
          :key="person.id"
          :kind="avatarKind(person.kind)"
          :name="principalLabel(person)"
          :id="person.id"
          size="sm"
        />
      </span>
    </div>

    <p v-if="decision.no_answer_deadline" class="deadline" data-testid="decision-deadline">
      No-answer deadline: {{ decision.no_answer_deadline }}
    </p>

    <div class="facts" data-testid="decision-facts">
      <TrustZoneFrame
        v-for="(fact, idx) in decision.facts"
        :key="`${idx}-${fact.zone}`"
        :zone="fact.zone"
      >
        <p class="fact-text">{{ decodeClassB(fact.text) }}</p>
      </TrustZoneFrame>
    </div>

    <div
      v-if="!isOpen && decision.answered"
      class="answered-banner"
      data-testid="decision-answered"
    >
      {{ principalLabel(decision.answered.principal) }} decided · {{ decision.answered.outcome }}
    </div>

    <div v-if="lateNotice" class="late-banner" data-testid="decision-late-notice">
      {{ lateNotice }}
    </div>
    <div v-if="error" class="error-banner" data-testid="decision-error-banner">{{ error }}</div>
    <div v-if="validationError" class="error-banner" data-testid="decision-validation-error">
      {{ validationError }}
    </div>

    <div v-if="showControls" class="controls" data-testid="decision-controls">
      <textarea
        v-if="hasTextOption"
        v-model="guidanceText"
        class="guidance-input"
        data-testid="decision-guidance-input"
        rows="3"
        placeholder="Guidance or answer…"
      />

      <label v-if="showThawOption" class="thaw-option" data-testid="decision-thaw-checkbox">
        <input v-model="thawTests" type="checkbox" />
        <span>Let the agent edit the locked tests</span>
      </label>

      <div class="answer-actions">
        <button
          v-for="ans in decision.answers"
          :key="ans.id"
          type="button"
          class="answer-btn"
          :data-testid="`decision-answer-${ans.id}`"
          :disabled="busy"
          @click="submitAnswer(ans)"
        >
          {{ ans.label }}
        </button>
      </div>
    </div>

    <footer class="card-footer">
      <button
        v-if="decision.chat"
        type="button"
        class="chat-link"
        data-testid="decision-open-chat"
        @click="openChat"
      >
        Open the chat →
      </button>
      <span v-if="decision.also_sent_to.length > 0" class="also-sent">
        Also sent to {{ alsoSentToNames }}
      </span>
    </footer>

    <details class="technical" data-testid="decision-technical">
      <summary>Technical details</summary>
      <dl class="tech-grid">
        <dt>Type</dt>
        <dd>{{ decision.technical.type }}</dd>
        <dt>Run</dt>
        <dd>{{ decision.technical.run }}</dd>
        <dt>Node</dt>
        <dd>{{ decision.technical.node }}</dd>
        <dt>Schema</dt>
        <dd>{{ decision.technical.schema }}</dd>
        <dt>Policy</dt>
        <dd>{{ decision.technical.policy_text }}</dd>
      </dl>
      <pre class="tech-raw">{{ technicalRawText }}</pre>
    </details>
  </article>
</template>

<style scoped>
.p7-decision-card {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding: var(--space-4);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  color: var(--ink-primary);
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.header-meta {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.kind-label {
  padding: 2px 8px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--line-strong);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--accent-primary);
}

.scope,
.age {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.title {
  margin: 0;
  font-size: var(--text-base);
  font-weight: 600;
}

.lead {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.routing {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.waiting-list {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.no-holder {
  color: var(--status-warning);
}

.deadline {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--status-warning);
}

.facts {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.fact-text {
  margin: 0;
  white-space: pre-wrap;
  font-size: var(--text-sm);
}

.answered-banner {
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-sm);
  border: 1px solid var(--line-strong);
  background: var(--ground-canvas);
  font-size: var(--text-sm);
}

.late-banner,
.error-banner {
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-sm);
  border: 1px solid var(--status-failed);
  color: var(--status-failed);
  font-size: var(--text-sm);
}

.controls {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.guidance-input {
  width: 100%;
  padding: var(--space-2);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font-family: var(--font-sans);
  font-size: var(--text-sm);
}

.thaw-option {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.answer-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.answer-btn {
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  cursor: pointer;
  font-size: var(--text-sm);
}

.answer-btn:hover:not(:disabled) {
  border-color: var(--accent-primary);
}

.answer-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.card-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  flex-wrap: wrap;
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.chat-link {
  padding: 0;
  border: none;
  background: transparent;
  color: var(--accent-primary);
  cursor: pointer;
  font-size: var(--text-xs);
}

.technical {
  border-top: 1px solid var(--line-subtle);
  padding-top: var(--space-2);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.tech-grid {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: var(--space-1) var(--space-3);
  margin: var(--space-2) 0;
}

.tech-grid dt {
  font-family: var(--font-mono);
}

.tech-grid dd {
  margin: 0;
  font-family: var(--font-mono);
}

.tech-raw {
  margin: 0;
  padding: var(--space-2);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  font-family: var(--font-mono);
  overflow-x: auto;
}
</style>
