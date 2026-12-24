<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { components } from '../../api/generated/control-plane/schema'
import { decisionKind, removeRefusal, roleLabel, stepInfo } from './steps.adapter'

type Schemas = components['schemas']
type Stage = Schemas['Pipeline']['stages'][number]
type Step = Stage['steps'][number]
type Policy = NonNullable<Step['gate']>['policy']

const props = defineProps<{
  stage: Stage['stage']
  step: Step
  routing: Schemas['Routing'] | null
  sources: Schemas['ModelSourcePage']['items']
  mappings: Schemas['Deciders']['mappings']
  members: Schemas['Member'][]
  canJudge: boolean
  canRoute: boolean
  busy: boolean
}>()
const emit = defineEmits<{
  model: [role: string, model: string, source: string]
  policy: [policy: Policy]
  golive: []
  remove: []
  settings: [role: string]
}>()

const POLICY_LABELS: Record<Policy, string> = {
  always_asks: 'Always asks',
  asks_if_unsure: 'Asks if unsure',
  never_asks: 'Never asks',
}

const openRole = ref<string | null>(null)
const refusal = ref<string | null>(null)

const info = computed(() => stepInfo(props.step.key))
const phase = computed(() => roleLabel(props.stage))

const findingFor = (role: string) => props.routing?.check.findings.find((f) => f.role === role)
const warning = computed(() =>
  info.value.roles.includes('dev')
    ? (props.routing?.check.findings.find((f) => f.role !== 'dev') ?? null)
    : null,
)

const agents = computed(() =>
  info.value.roles.map((role) => ({
    role,
    entry: props.routing?.items.find((e) => e.role === role),
    finding: findingFor(role),
  })),
)

function decider(role: string): string {
  const names = props.members.filter((m) => m.role === role).map((m) => m.person.display_name)
  return [roleLabel(role), names.join(', ')].filter(Boolean).join(' · ')
}

const facts = computed(() => {
  const rows: Array<{ k: string; v: string }> = []
  if (info.value.doneBy) rows.push({ k: 'Done by', v: `${info.value.doneBy} · no model cost` })
  const kind = decisionKind(props.step.key)
  const role = props.mappings.find((m) => m.decision_kind === kind)?.role
  const asks = kind === 'clarify'
  if (role && (asks || props.step.gate)) {
    rows.push({ k: asks ? 'Asks' : 'Decides', v: decider(role) })
  }
  // Code asks about tool requests rather than holding a gate (v14 §7.3).
  if (info.value.roles.includes('dev')) {
    const asked = props.mappings.find((m) => m.decision_kind === 'tool.escalation')?.role
    if (asked) rows.push({ k: 'Asks', v: decider(asked) })
  }
  if (info.value.memory) rows.push({ k: 'Memory', v: info.value.memory })
  return rows
})

// Merge and deploy act on the world; they have no "if unsure" (FR-FAC-012).
const policies = computed<Policy[]>(() =>
  ['gate.merge', 'gate.deploy'].includes(decisionKind(props.step.key) ?? '')
    ? ['always_asks', 'never_asks']
    : ['always_asks', 'asks_if_unsure', 'never_asks'],
)

function remove(): void {
  refusal.value = removeRefusal(props.step)
  if (!refusal.value) emit('remove')
}

watch(
  () => props.step.key,
  () => {
    openRole.value = null
    refusal.value = null
  },
)
watch(
  () => props.routing,
  () => (openRole.value = null),
)
</script>

<template>
  <aside class="panel" data-testid="step-inspector">
    <div>
      <div class="phase">{{ phase }}</div>
      <div class="title" data-testid="step-panel-name">{{ info.name }}</div>
      <div v-if="info.purpose" class="purpose" data-testid="step-panel-purpose">
        {{ info.purpose }}
      </div>
    </div>

    <div v-if="warning" class="warning" data-testid="step-warning">
      <span class="grow">{{ warning.detail }}</span>
      <button
        v-if="canRoute"
        type="button"
        class="fix"
        :disabled="busy"
        data-testid="step-fix"
        @click="emit('model', warning.role, warning.fix.model, warning.fix.source)"
      >
        Fix
      </button>
    </div>

    <div v-if="agents.length" class="agents">
      <span class="caption">Agents</span>
      <div v-for="a in agents" :key="a.role" class="agent" :data-testid="`step-agent-${a.role}`">
        <div class="agent-line">
          <span class="role">{{ a.role }}</span>
          <span class="model">{{ a.entry?.model ?? '—' }}</span>
          <span v-if="a.finding" class="flag">{{ a.finding.detail }}</span>
          <span class="grow" />
          <button
            v-if="canRoute"
            type="button"
            class="change"
            :disabled="busy"
            :data-testid="`step-change-${a.role}`"
            @click="openRole = openRole === a.role ? null : a.role"
          >
            {{ openRole === a.role ? 'Close' : 'Change' }}
          </button>
        </div>
        <div v-if="canRoute && openRole === a.role" class="pills">
          <template v-for="source in sources" :key="source.id">
            <button
              v-for="model in source.models"
              :key="model"
              type="button"
              class="pill"
              :aria-pressed="a.entry?.model === model && a.entry?.source === source.id"
              :disabled="busy"
              :data-testid="`model-option-${source.id}-${model}`"
              @click="emit('model', a.role, model, source.id)"
            >
              {{ model }} · {{ source.id }}
            </button>
          </template>
        </div>
      </div>
    </div>

    <div v-if="facts.length" class="facts" data-testid="step-facts">
      <template v-for="row in facts" :key="row.k">
        <span class="key">{{ row.k }}</span>
        <span>{{ row.v }}</span>
      </template>
    </div>

    <template v-if="step.gate">
      <div v-if="canJudge" class="policies" role="group" aria-label="Gate policy">
        <button
          v-for="p in policies"
          :key="p"
          type="button"
          class="policy"
          :aria-pressed="step.gate.policy === p"
          :data-testid="`gate-policy-${p}`"
          @click="step.gate.policy !== p && emit('policy', p)"
        >
          {{ POLICY_LABELS[p] }}
        </button>
      </div>
      <div v-else class="purpose" data-testid="gate-policy-read">
        Gate: {{ POLICY_LABELS[step.gate.policy].toLowerCase() }}
      </div>
    </template>

    <div class="actions">
      <button
        v-if="info.roles.length"
        type="button"
        class="action"
        data-testid="step-agent-settings"
        @click="emit('settings', info.roles[0])"
      >
        Agent settings
      </button>
      <button
        v-if="canJudge && step.shadow"
        type="button"
        class="action is-primary"
        data-testid="step-go-live-btn"
        @click="emit('golive')"
      >
        Go live
      </button>
      <button
        v-if="canJudge"
        type="button"
        class="action is-danger"
        data-testid="step-remove-btn"
        @click="remove"
      >
        Remove step
      </button>
    </div>
    <p v-if="refusal" class="refusal" data-testid="step-remove-error">{{ refusal }}</p>

    <div class="tech" data-testid="step-tech">node {{ step.key }}</div>
  </aside>
</template>

<style scoped>
.panel {
  box-sizing: border-box;
  flex: none;
  width: 400px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 22px 22px 32px;
  border-left: 1px solid var(--line);
  background: var(--ground-shell);
}

.phase {
  font-size: var(--text-xs);
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: var(--ink-muted);
}

.title {
  margin-top: 4px;
  font-size: var(--text-20);
  font-weight: 600;
  overflow-wrap: anywhere;
}

.purpose {
  margin-top: 4px;
  font-size: var(--text-md);
  line-height: 1.5;
  color: var(--ink-secondary);
  text-wrap: pretty;
}

.warning {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 11px;
  border-radius: var(--radius-md);
  background: var(--status-failed-tint);
  font-size: var(--text-sm);
  line-height: 1.45;
}

.grow {
  flex: 1;
}

.fix {
  flex: none;
  padding: 4px 9px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-6);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-xs);
  cursor: pointer;
}

.agents {
  display: flex;
  flex-direction: column;
}

.caption {
  margin-bottom: 4px;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.agent {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 8px 0;
  border-top: 1px solid var(--line);
}

.agent-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  font-size: var(--text-md);
}

.role {
  min-width: 70px;
  font-weight: 600;
}

.model {
  color: var(--ink-secondary);
}

.flag {
  order: 1;
  flex-basis: 100%;
  font-size: var(--text-xs);
  color: var(--status-failed);
}

.change {
  padding: 0;
  border: none;
  background: none;
  color: var(--ink-muted);
  font: inherit;
  font-size: var(--text-xs);
  cursor: pointer;
}

.pills,
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.actions {
  gap: 8px;
}

.pill {
  padding: 4px 9px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-6);
  background: none;
  color: var(--ink-secondary);
  font: inherit;
  font-size: var(--text-xs);
  cursor: pointer;
}

.pill[aria-pressed='true'],
.policy[aria-pressed='true'] {
  border-color: var(--ink-primary);
  background: var(--ink-primary);
  color: var(--ink-inverse);
}

.facts {
  display: grid;
  grid-template-columns: 96px minmax(0, 1fr);
  gap: 8px 12px;
  font-size: var(--text-md);
  line-height: 1.4;
}

.key {
  color: var(--ink-muted);
}

.policies {
  align-self: flex-start;
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
  padding: 3px;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
}

.policy {
  padding: 4px 10px;
  border: 1px solid transparent;
  border-radius: 5px;
  background: none;
  color: var(--ink-secondary);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

.action {
  padding: 6px 11px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-7);
  background: none;
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-sm);
  font-weight: 500;
  cursor: pointer;
}

.action.is-primary {
  border-color: var(--ink-primary);
  background: var(--ink-primary);
  color: var(--ink-inverse);
}

.action.is-danger {
  color: var(--status-failed);
}

.refusal {
  margin: 0;
  font-size: var(--text-sm);
  line-height: 1.45;
  color: var(--status-failed);
}

.tech {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
</style>
