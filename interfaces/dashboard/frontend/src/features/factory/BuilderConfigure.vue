<script setup lang="ts">
// Every field of the draft, editable by hand (v14 §10.4).
import { computed, ref } from 'vue'
import { useUiStore } from '../../app/ui.store'
import { wordCount } from './agents.adapter'
import {
  harnessKey,
  KIND_IO,
  KIND_LABEL,
  triggerBody,
  TRIGGERS,
  type Access,
  type Draft,
  type Kind,
  type Mode,
  type OnProblem,
} from './builder.adapter'
import { installed, modelRefused, type Harness, type ModelChoice } from './builder.script'

const props = defineProps<{
  mode: Mode
  draft: Draft
  allowed: Kind[]
  harnesses: Harness[]
  models: ModelChoice[]
  devModel: string
  /** The agent exists, so its name is settled. */
  named: boolean
  /** The instructions were copied from another agent, not drafted here. */
  copied: boolean
}>()
const emit = defineEmits<{ update: [patch: Partial<Draft>] }>()

const ui = useUiStore()
const query = ref('')

const ADR = 'Checks never run on dev’s model family (ADR-6)'
const INTEGRATIONS = ['GitHub', 'Linear', 'Slack', 'Sentry', 'Figma', 'Web']
const SKILLS = [
  'review-checklist',
  'security-basics',
  'sql-safety',
  'repo-conventions',
  'release-notes-style',
]
const ACCESS: [Access, string][] = [
  ['read', 'Read-only'],
  ['comment', 'Read + comment on PR'],
  ['write', 'Write in its own branch'],
]
const PROBLEMS: [OnProblem, string][] = [
  ['block', 'Block'],
  ['ask', 'Ask the Tech lead'],
  ['comment', 'Comment only'],
]
const PEOPLE: Record<string, string> = {
  'product-owner': 'Product owner',
  designer: 'Designer',
  'tech-lead': 'Tech lead',
  nobody: 'Nobody',
}
const asksOptions = computed(() =>
  props.draft.kind === 'ask'
    ? ['product-owner', 'designer', 'tech-lead']
    : ['nobody', 'tech-lead', 'product-owner'],
)

const count = computed(() => wordCount(props.draft.instructions))
const slug = (label: string) => label.toLowerCase().replace(/ /g, '-')
const refused = (model: string) => modelRefused(props.draft.kind, model, props.devModel)
const modelLabel = (choice: ModelChoice) =>
  props.models.some((m) => m.model === choice.model && m.source !== choice.source)
    ? `${choice.model} · ${choice.source}`
    : choice.model

const has = (list: 'integrations' | 'skills', name: string) => props.draft[list].includes(name)
function toggle(list: 'integrations' | 'skills', name: string): void {
  const next = has(list, name)
    ? props.draft[list].filter((n) => n !== name)
    : [...props.draft[list], name]
  emit('update', { [list]: next })
}

const chosen = computed(
  () => props.harnesses.find((h) => harnessKey(h) === props.draft.harness) ?? null,
)
const listed = computed(() => {
  const q = query.value.trim().toLowerCase()
  return [
    ...installed(props.harnesses),
    ...props.harnesses.filter((h) => h.status !== 'installed'),
  ].filter((h) => !q || h.name.toLowerCase().includes(q))
})
const controls = (h: Harness): [string, boolean][] => [
  ['Limits access', h.limits_access],
  ['Can ask a person', h.asks_a_person],
  ['Session visible', h.session_visible],
  ['Counts cost', h.counts_cost],
]
function pick(h: Harness): void {
  if (h.status === 'installed') emit('update', { harness: harnessKey(h) })
  else {
    const why = h.status === 'registry' ? 'install from the registry first' : h.status
    ui.toast(`${h.name}: ${why}`, 'failed')
  }
}

const value = (event: Event) => (event.target as HTMLInputElement).value
</script>

<template>
  <div class="configure">
    <div class="block">
      <input
        class="name"
        data-testid="builder-name"
        aria-label="Name"
        spellcheck="false"
        :value="draft.name"
        :readonly="named"
        @input="emit('update', { name: value($event) })"
      />
      <input
        class="desc"
        data-testid="builder-desc"
        aria-label="What it does"
        :value="draft.description"
        @input="emit('update', { description: value($event) })"
      />
      <div class="row">
        <button
          v-for="kind in allowed"
          :key="kind"
          type="button"
          class="pill"
          :data-testid="`builder-kind-${kind}`"
          :aria-pressed="draft.kind === kind"
          @click="emit('update', { kind })"
        >
          {{ KIND_LABEL[kind] }}
        </button>
        <span class="note" data-testid="builder-io">{{ KIND_IO[draft.kind] }}</span>
      </div>
    </div>

    <template v-if="mode === 'automation'">
      <div class="block">
        <span class="label">When</span>
        <div class="row">
          <button
            v-for="label in TRIGGERS"
            :key="label"
            type="button"
            class="pill"
            :data-testid="`builder-trigger-${slug(label)}`"
            :aria-pressed="draft.trigger === label"
            :disabled="!triggerBody(label)"
            :title="triggerBody(label) ? undefined : 'The API has no webhook trigger yet'"
            @click="emit('update', { trigger: label })"
          >
            {{ label }}
          </button>
        </div>
      </div>
      <div class="block">
        <span class="label">Runs as</span>
        <div class="row">
          <button
            type="button"
            class="pill"
            data-testid="builder-runas-me"
            :aria-pressed="draft.runAs === 'me'"
            @click="emit('update', { runAs: 'me' })"
          >
            Me · my budget
          </button>
          <button
            type="button"
            class="pill"
            data-testid="builder-runas-service"
            :aria-pressed="draft.runAs === 'service'"
            @click="emit('update', { runAs: 'service' })"
          >
            Service account · team budget
          </button>
        </div>
      </div>
    </template>

    <label class="block">
      <span class="label">Instructions</span>
      <textarea
        class="instructions"
        rows="9"
        data-testid="builder-instructions"
        :value="draft.instructions"
        @input="emit('update', { instructions: value($event) })"
      ></textarea>
      <span class="note" :class="{ 'is-thin': count < 100 }" data-testid="builder-words">
        {{ count }} words · {{ copied ? 'copied' : 'drafted by Kroker' }}, edit freely
      </span>
    </label>

    <div v-if="draft.kind !== 'do'" class="block">
      <span class="label">Model</span>
      <div class="row">
        <button
          type="button"
          class="pill"
          data-testid="builder-model-default"
          :aria-pressed="draft.model === null && draft.kind !== 'check'"
          :disabled="draft.kind === 'check'"
          :title="draft.kind === 'check' ? ADR : undefined"
          @click="emit('update', { model: null, source: '' })"
        >
          Project default
        </button>
        <button
          v-for="m in models"
          :key="`${m.source}-${m.model}`"
          type="button"
          class="pill"
          :data-testid="`builder-model-${m.source}-${m.model}`"
          :aria-pressed="draft.source === m.source && draft.model === m.model"
          :disabled="refused(m.model)"
          :title="refused(m.model) ? ADR : m.source"
          @click="emit('update', { source: m.source, model: m.model })"
        >
          {{ modelLabel(m) }}
        </button>
      </div>
      <span v-if="!models.length" class="note" data-testid="builder-models-empty">
        No model source is connected to this project.
      </span>
      <span v-if="draft.kind === 'check'" class="note">{{ ADR }}, so they are off here.</span>
    </div>

    <div v-else class="block">
      <span class="label">Harness</span>
      <div v-if="chosen" class="card" data-testid="builder-harness-selected">
        <div class="card-head">
          <span class="card-name">{{ chosen.name }}</span>
          <span class="note">{{ chosen.detail.version }}</span>
        </div>
        <span class="note">What Kroker controls</span>
        <div class="controls">
          <span v-for="[label, on] in controls(chosen)" :key="label" class="control">
            <b :class="on ? 'is-yes' : 'is-no'">{{ on ? '✓' : '✕' }}</b> {{ label }}
          </span>
        </div>
      </div>
      <input
        v-model="query"
        class="desc"
        data-testid="builder-harness-search"
        aria-label="Search harnesses"
        placeholder="Search harnesses"
      />
      <div class="list">
        <button
          v-for="h in listed"
          :key="h.id"
          type="button"
          class="entry"
          :data-testid="`builder-harness-${h.id}`"
          :aria-pressed="harnessKey(h) === draft.harness"
          @click="pick(h)"
        >
          <span>{{ h.name }}</span>
          <span class="note">{{ h.status }}</span>
        </button>
      </div>
      <span class="note" data-testid="builder-harness-count">
        {{ harnesses.length }} in the registry · {{ installed(harnesses).length }} installed
      </span>
    </div>

    <div v-if="draft.kind === 'check'" class="block">
      <span class="label">When it finds a problem</span>
      <div class="row">
        <button
          v-for="[id, label] in PROBLEMS"
          :key="id"
          type="button"
          class="pill"
          :data-testid="`builder-problem-${id}`"
          :aria-pressed="draft.onProblem === id"
          @click="emit('update', { onProblem: id })"
        >
          {{ label }}
        </button>
      </div>
    </div>

    <div v-if="draft.kind === 'ask' || draft.kind === 'write'" class="block">
      <span class="label">{{ draft.kind === 'ask' ? 'Who answers' : 'Who approves' }}</span>
      <div class="row">
        <button
          v-for="who in asksOptions"
          :key="who"
          type="button"
          class="pill"
          :data-testid="`builder-asks-${who}`"
          :aria-pressed="draft.asks === who"
          @click="emit('update', { asks: who })"
        >
          {{ PEOPLE[who] }}
        </button>
      </div>
    </div>

    <div class="block">
      <span class="label">Access</span>
      <div class="row">
        <button
          v-for="[id, label] in ACCESS"
          :key="id"
          type="button"
          class="pill"
          :data-testid="`builder-access-${id}`"
          :aria-pressed="draft.access === id"
          :disabled="id === 'write' && draft.kind !== 'do'"
          @click="emit('update', { access: id })"
        >
          {{ label }}
        </button>
      </div>
      <div class="row">
        <button
          v-for="name in INTEGRATIONS"
          :key="name"
          type="button"
          class="pill"
          :data-testid="`builder-int-${name}`"
          :aria-pressed="has('integrations', name)"
          @click="toggle('integrations', name)"
        >
          {{ name }}
        </button>
      </div>
    </div>

    <div class="block">
      <span class="label">Skills</span>
      <div class="row">
        <button
          v-for="name in SKILLS"
          :key="name"
          type="button"
          class="pill"
          :data-testid="`builder-skill-${name}`"
          :aria-pressed="has('skills', name)"
          @click="toggle('skills', name)"
        >
          {{ name }}
        </button>
      </div>
    </div>

    <div class="block">
      <span class="label">Memory</span>
      <div class="switch-row">
        <button
          type="button"
          role="switch"
          class="switch"
          data-testid="builder-memory"
          aria-label="Reads project memory: gotchas and gate decisions"
          :aria-checked="draft.readsMemory"
          @click="emit('update', { readsMemory: !draft.readsMemory })"
        ></button>
        <span>Reads project memory: gotchas and gate decisions</span>
      </div>
      <div class="switch-row">
        <button
          type="button"
          role="switch"
          class="switch"
          data-testid="builder-learns"
          aria-label="Learns from corrections"
          aria-checked="false"
          disabled
        ></button>
        <span>Learns from corrections <span class="note">planned</span></span>
      </div>
    </div>

    <p class="note" data-testid="builder-footnote">
      Context, safety and execution keep the project defaults; change them on the agent’s page after
      it is created.
    </p>
  </div>
</template>

<style scoped>
.configure {
  display: flex;
  flex-direction: column;
  gap: 18px;
}
.block {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
}
.label {
  font-size: var(--text-sm);
  font-weight: 600;
}
.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.note {
  color: var(--ink-muted);
  font-size: var(--text-sm);
}
.note.is-thin {
  color: var(--status-waiting);
}
.name,
.desc,
.instructions {
  width: 100%;
  box-sizing: border-box;
  color: var(--ink-primary);
  font: inherit;
}
.name {
  padding: 0;
  border: 0;
  background: transparent;
  font-family: var(--font-mono);
  font-size: var(--text-20);
  font-weight: 600;
}
.desc {
  padding: 6px 9px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-7);
  background: var(--ground-canvas);
  font-size: var(--text-sm);
}
.instructions {
  resize: vertical;
  padding: 10px 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-md);
  background: var(--ground-canvas);
  font-size: var(--text-13-5);
  line-height: 1.55;
}
.pill {
  padding: 3px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-6);
  background: transparent;
  color: var(--ink-secondary);
  font-size: var(--text-sm);
  cursor: pointer;
}
.pill[aria-pressed='true'] {
  border-color: var(--ink-primary);
  background: var(--ink-primary);
  color: var(--ink-inverse);
}
.pill:disabled {
  opacity: 0.45;
  cursor: default;
}
.card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px 12px;
  border: 1px solid var(--ink-primary);
  border-radius: var(--radius-9);
  background: var(--ground-canvas);
}
.card-head {
  display: flex;
  justify-content: space-between;
  gap: 8px;
}
.card-name {
  font-weight: 600;
}
.controls {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px 12px;
  font-size: var(--text-sm);
}
.is-yes {
  color: var(--status-done);
}
.is-no {
  color: var(--status-failed);
}
.list {
  max-height: 180px;
  overflow-y: auto;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
}
.entry {
  display: flex;
  justify-content: space-between;
  width: 100%;
  padding: 7px 10px;
  border: 0;
  background: transparent;
  color: var(--ink-primary);
  font-size: var(--text-sm);
  text-align: left;
  cursor: pointer;
}
.entry[aria-pressed='true'] {
  background: var(--ground-raised);
}
.switch-row {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: var(--text-sm);
}
.switch {
  position: relative;
  flex: none;
  width: 34px;
  height: 20px;
  padding: 0;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-round);
  background: transparent;
  cursor: pointer;
}
.switch::after {
  content: '';
  position: absolute;
  top: 3px;
  left: 3px;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: var(--ink-secondary);
}
.switch[aria-checked='true'] {
  border-color: var(--ink-primary);
  background: var(--ink-primary);
}
.switch[aria-checked='true']::after {
  left: 17px;
  background: var(--ink-inverse);
}
.switch:disabled {
  opacity: 0.45;
  cursor: default;
}
</style>
