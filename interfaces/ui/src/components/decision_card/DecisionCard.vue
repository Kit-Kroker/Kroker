<script setup lang="ts">
// 027 T1602 (v14 §3; P:2053-2107): the decision detail. One card for every
// kind: kicker and schema, title, where, a plain lead, the facts, an
// optional text and toggle, the buttons each with the outcome it causes in
// view, then the chat row and the technical details. Presentational: the
// caller maps its own decision onto these props and turns `act` into a
// client call. Each action's title renders as visible text before the
// click (never only a tooltip): a decision is taken with its consequence
// in view.
import { computed, ref, watch } from 'vue'
import TrustZoneFrame from '../trust_zone_frame/TrustZoneFrame.vue'
import ToggleSwitch from '../toggle_switch/ToggleSwitch.vue'

export interface CardField {
  k: string
  v: string
  mono?: boolean
  zone?: 'agent' | 'system'
  /** Prose: the value keeps its line breaks instead of collapsing them. */
  pre?: boolean
}

export interface CardText {
  label: string
  hint: string
  value: string
  required: boolean
}

export interface CardAction {
  id: string
  label: string
  /** The outcome of this button, in plain words; empty = none known. */
  title: string
  variant: 'primary' | 'default' | 'danger'
  needsText?: boolean
  /** Replaces the default test hook of this button. */
  hook?: string
}

export interface CardToggle {
  label: string
  value: boolean
}

export interface CardDetail {
  k: string
  v: string
}

/** `text` names the textarea and `toggle` the switch; their wrappers keep card-text and card-toggle. */
export type CardHookName =
  | 'kicker'
  | 'title'
  | 'lead'
  | 'fields'
  | 'text'
  | 'toggle'
  | 'openChat'
  | 'detailsToggle'
  | 'answered'

const props = withDefaults(
  defineProps<{
    kicker: string
    schema: string
    title: string
    where: string
    lead?: string
    waiting?: string
    deadline?: string
    fields: CardField[]
    text?: CardText
    toggle?: CardToggle
    actions: CardAction[]
    note?: string
    /** Set when the decision has a chat; the button emits `openChat`. */
    chat?: string | boolean
    alsoSent?: string
    details?: CardDetail[]
    foot?: string
    answered?: string
    error?: string | null
    busy?: boolean
    /** Replace the default test hook of named elements (see CardHookName). */
    hooks?: Partial<Record<CardHookName, string>>
  }>(),
  { busy: false, error: null },
)

const emit = defineEmits<{
  (e: 'act', id: string, text: string, toggle: boolean): void
  (e: 'openChat'): void
}>()

const draft = ref(props.text?.value ?? '')
const toggleOn = ref(props.toggle?.value ?? false)
const detailsOpen = ref(false)

// Only a changed value resets what the person typed: a refetch hands over
// equal props in a new object, and the caller keys the card per decision.
watch(
  () => props.text?.value,
  (v) => {
    draft.value = v ?? ''
  },
)
watch(
  () => props.toggle?.value,
  (v) => {
    toggleOn.value = v ?? false
  },
)

const DEFAULTS: Record<Exclude<CardHookName, 'text' | 'toggle' | 'answered'>, string> = {
  kicker: 'card-kicker',
  title: 'card-title',
  lead: 'card-lead',
  fields: 'card-fields',
  openChat: 'card-open-chat',
  detailsToggle: 'card-details-toggle',
}
function hook(name: keyof typeof DEFAULTS): string {
  return props.hooks?.[name] ?? DEFAULTS[name]
}

const plain = computed(() => props.fields.filter((f) => !f.zone))
const zones = computed(() => {
  const order: Array<'agent' | 'system'> = []
  for (const f of props.fields) if (f.zone && !order.includes(f.zone)) order.push(f.zone)
  return order.map((zone) => ({ zone, fields: props.fields.filter((f) => f.zone === zone) }))
})
const outcomes = computed(() => props.actions.filter((a) => a.title))

function gated(a: CardAction): boolean {
  return a.needsText === true && draft.value.trim() === ''
}
function disabled(a: CardAction): boolean {
  return props.busy || gated(a)
}
function act(a: CardAction): void {
  if (disabled(a)) return
  emit('act', a.id, draft.value, toggleOn.value)
}

// The track and its label are one control (P:2070). The switch handles a
// click on itself; the row handles a click anywhere else in it.
function onToggleRow(e: MouseEvent): void {
  if (props.busy || (e.target as Element).closest('button')) return
  toggleOn.value = !toggleOn.value
}
</script>

<template>
  <article class="cmp-decision-card" data-testid="decision-card">
    <div>
      <div class="head">
        <span class="kicker" :data-testid="hook('kicker')">{{ kicker }}</span>
        <span class="schema" data-testid="card-schema">{{ schema }}</span>
      </div>
      <h3 class="title" :data-testid="hook('title')">{{ title }}</h3>
      <p class="meta where" data-testid="card-where">{{ where }}</p>
      <p v-if="waiting" class="meta" data-testid="card-waiting">{{ waiting }}</p>
      <p v-if="deadline" class="meta" data-testid="card-deadline">{{ deadline }}</p>
    </div>

    <p v-if="lead" class="lead" :data-testid="hook('lead')">{{ lead }}</p>

    <div class="facts" :data-testid="hook('fields')">
      <div v-for="(f, i) in plain" :key="`p${i}-${f.k}`" class="field" data-testid="card-field">
        <span class="k">{{ f.k }}</span>
        <span class="v" :class="{ mono: f.mono, 'is-pre': f.pre }">{{ f.v }}</span>
      </div>
      <TrustZoneFrame v-for="z in zones" :key="z.zone" :zone="z.zone" class="zone">
        <div class="zone-grid">
          <div
            v-for="(f, i) in z.fields"
            :key="`${z.zone}${i}-${f.k}`"
            class="field"
            data-testid="card-field"
          >
            <span class="k">{{ f.k }}</span>
            <span class="v" :class="{ mono: f.mono, 'is-pre': f.pre }">{{ f.v }}</span>
          </div>
        </div>
      </TrustZoneFrame>
    </div>

    <template v-if="!answered">
      <label v-if="text" class="text-block" data-testid="card-text">
        <span class="text-label"
          >{{ text.label }}<span v-if="text.required" class="req"> · required</span></span
        >
        <textarea
          class="text"
          :data-testid="hooks?.text"
          :aria-label="text.label"
          :placeholder="text.hint"
          :disabled="busy"
          v-model="draft"
        />
      </label>

      <div
        v-if="toggle"
        class="toggle-row"
        :class="{ 'is-busy': busy }"
        data-testid="card-toggle"
        @click="onToggleRow"
      >
        <ToggleSwitch
          v-model="toggleOn"
          :label="toggle.label"
          :disabled="busy"
          :data-testid="hooks?.toggle"
        />
        <span class="toggle-label" data-testid="card-toggle-label">{{ toggle.label }}</span>
      </div>
    </template>

    <div v-if="error" class="error" data-testid="card-error">{{ error }}</div>

    <div v-if="!answered" class="actions">
      <button
        v-for="a in actions"
        :key="a.id"
        type="button"
        class="btn"
        :class="`action-${a.variant}`"
        :data-testid="a.hook ?? 'card-action'"
        :title="a.title || undefined"
        :disabled="disabled(a)"
        @click="act(a)"
      >
        {{ a.label }}
      </button>
    </div>
    <div v-else class="answered" :data-testid="hooks?.answered">
      <span data-testid="card-answered">{{ answered }}</span>
    </div>

    <div v-if="!answered && (outcomes.length || note)" class="outcomes" data-testid="card-outcomes">
      <span v-for="a in outcomes" :key="a.id" class="outcome" data-testid="card-outcome"
        ><span class="outcome-label">{{ a.label }}</span> — {{ a.title }}</span
      >
      <span v-if="note" class="note" data-testid="card-note">{{ note }}</span>
    </div>

    <div v-if="chat" class="chat-row">
      <button
        type="button"
        class="chat-btn"
        :data-testid="hook('openChat')"
        @click="emit('openChat')"
      >
        Open the chat →
      </button>
      <span v-if="alsoSent" class="also" data-testid="card-also-sent">{{ alsoSent }}</span>
    </div>

    <div v-if="details?.length || foot" class="details">
      <button
        type="button"
        class="details-toggle"
        :data-testid="hook('detailsToggle')"
        :aria-expanded="detailsOpen"
        @click="detailsOpen = !detailsOpen"
      >
        Technical details {{ detailsOpen ? '▴' : '▾' }}
      </button>
      <div v-if="detailsOpen" class="details-body">
        <div data-testid="card-details">
          <span v-for="d in details" :key="d.k" class="detail"
            ><span class="dk">{{ d.k }}</span> · {{ d.v }}</span
          >
        </div>
        <span v-if="foot" class="foot" data-testid="card-foot">{{ foot }}</span>
      </div>
    </div>
  </article>
</template>

<style scoped>
.cmp-decision-card {
  max-width: 720px;
  display: flex;
  flex-direction: column;
  gap: 18px;
  font-family: var(--font-sans);
  color: var(--ink-primary);
}

.head {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: var(--text-sm);
}

.kicker {
  padding: 2px 8px;
  border-radius: var(--radius-5);
  background: var(--status-waiting-tint);
  color: var(--status-waiting);
  font-weight: 600;
}

.schema {
  color: var(--ink-muted);
}

.title {
  margin: 10px 0 0;
  font-size: var(--text-22);
  font-weight: 600;
  line-height: 1.3;
  text-wrap: pretty;
}

.meta {
  margin: 6px 0 0;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.lead {
  margin: 0;
  font-size: var(--text-lg);
  line-height: 1.55;
  color: var(--ink-primary);
  text-wrap: pretty;
}

.facts {
  display: grid;
  grid-template-columns: 130px minmax(0, 1fr);
  row-gap: 10px;
  column-gap: 16px;
  font-size: var(--text-13-5);
  line-height: 1.5;
}

.zone {
  grid-column: 1 / -1;
}

.zone-grid {
  display: grid;
  grid-template-columns: 130px minmax(0, 1fr);
  row-gap: 10px;
  column-gap: 16px;
  font-size: var(--text-13-5);
  line-height: 1.5;
}

.field {
  display: contents;
}

.k {
  color: var(--ink-muted);
}

.v {
  color: var(--ink-primary);
  text-wrap: pretty;
  overflow-wrap: anywhere;
}

.v.mono {
  font-family: var(--font-mono);
}

.v.is-pre {
  white-space: pre-wrap;
}

.text-block {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.text-label {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.text {
  width: 100%;
  box-sizing: border-box;
  min-height: 96px;
  padding: 11px 13px;
  border-radius: var(--radius-9);
  border: 1px solid var(--line-strong);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-13-5);
  line-height: 1.5;
  resize: vertical;
  outline: none;
}

.text:focus {
  border-color: var(--ink-secondary);
}

.toggle-row {
  display: flex;
  align-items: center;
  gap: 10px;
  align-self: flex-start;
  font-size: var(--text-md);
  color: var(--ink-secondary);
}

.toggle-label {
  cursor: pointer;
}

.toggle-row.is-busy .toggle-label {
  cursor: not-allowed;
}

.error {
  font-size: var(--text-sm);
  color: var(--status-failed);
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.btn {
  cursor: pointer;
  padding: 9px 16px;
  border-radius: var(--radius-md);
  border: 1px solid var(--line-strong);
  background: transparent;
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-13-5);
  font-weight: 500;
}

.btn:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.action-primary {
  background: var(--ink-primary);
  border-color: var(--ink-primary);
  color: var(--ink-inverse);
}

.action-danger {
  border-color: var(--status-failed);
  color: var(--status-failed);
}

.answered {
  font-size: var(--text-md);
  color: var(--status-done);
}

.outcomes {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.outcome-label {
  color: var(--ink-primary);
  font-weight: 500;
}

.note {
  color: var(--ink-muted);
}

.chat-row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.chat-btn {
  cursor: pointer;
  padding: 7px 13px;
  border-radius: var(--radius-7);
  border: 1px solid var(--line-strong);
  background: none;
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-md);
}

.also {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.details {
  border-top: 1px solid var(--line);
  padding-top: 12px;
}

.details-toggle {
  cursor: pointer;
  border: none;
  background: none;
  padding: 0;
  color: var(--ink-muted);
  font-family: inherit;
  font-size: var(--text-sm);
}

.details-body {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 10px;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-muted);
  line-height: 1.5;
}

.details-body > div {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.dk {
  color: var(--ink-secondary);
}

.foot {
  font-family: inherit;
}
</style>
