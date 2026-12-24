<script setup lang="ts">
import { Modal } from '@kroker/ui'
import { computed, onMounted, ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { idempotencyKey } from '../../shared/idempotency'
import { disabledReason, execName, offReason, PACKS } from './agents.adapter'

type Schemas = components['schemas']
type Source = Schemas['ModelSourcePage']['items'][number]
type Harness = Schemas['Harness']

const props = defineProps<{ sources: Source[]; scope: 'instance' | 'project' }>()
const emit = defineEmits<{
  created: [id: string, setupError: string | null]
  close: []
}>()

// The API cuts an agent from a built-in; these stand for the three kinds.
const TYPES = [
  {
    id: 'check',
    label: 'Check',
    template: 'reviewer',
    sub: 'Reviews other work, returns pass or fail with findings',
  },
  {
    id: 'write',
    label: 'Write',
    template: 'architect',
    sub: 'Produces a document: notes, ADR, plan',
  },
  {
    id: 'code',
    label: 'Change code',
    template: 'dev',
    sub: 'Edits code in its own branch, runs tests',
  },
]
const HARNESS_IDS: Record<string, string> = {
  'Claude Code': 'claude_code',
  OpenCode: 'opencode',
  Cursor: 'cursor',
}
const CONTROLS = [
  { key: 'limits_access', label: 'Limits access' },
  { key: 'asks_a_person', label: 'Asks a person' },
  { key: 'session_visible', label: 'Session visible' },
  { key: 'counts_cost', label: 'Counts cost' },
] as const

const description = ref('')
const typedName = ref<string | null>(null)
const type = ref(TYPES[0])
const harnesses = ref<Harness[]>([])
const chosenExec = ref('kroker')
const pack = ref('Careful judge')
const chosenSource = ref<string | null>(null)
const chosenModel = ref<string | null>(null)
const error = ref<string | null>(null)
const creating = ref(false)

const slug = computed(() => {
  const words = description.value
    .toLowerCase()
    .replace(/[^a-z0-9 ]/g, '')
    .split(' ')
    .filter((w) => w.length > 2)
  return words.slice(0, 2).join('-') || 'new-agent'
})
const name = computed({
  get: () => typedName.value ?? slug.value,
  set: (value: string) => (typedName.value = value),
})

const runs = computed(() => [
  { id: 'kroker', harness: null as Harness | null },
  ...harnesses.value
    .filter((h) => h.status !== 'registry' && HARNESS_IDS[h.name])
    .map((h) => ({ id: HARNESS_IDS[h.name], harness: h as Harness | null })),
])
const allowed = (exec: string): boolean => !disabledReason('harness', exec, type.value.template)
const exec = computed(() =>
  allowed(chosenExec.value) ? chosenExec.value : (runs.value.find((r) => allowed(r.id))?.id ?? ''),
)

const source = computed(
  () => props.sources.find((s) => s.id === chosenSource.value) ?? props.sources[0] ?? null,
)
const model = computed(() => {
  const models = source.value?.models ?? []
  return chosenModel.value && models.includes(chosenModel.value) ? chosenModel.value : models[0]
})
const ready = computed(() => description.value.trim().length > 3 && Boolean(exec.value))

/** The pack's values this agent can take. */
function setup(): { field: string; value: unknown }[] {
  const kind = { template: type.value.template, custom: true }
  return Object.entries(PACKS[pack.value])
    .filter(
      ([field, value]) =>
        !offReason(field, exec.value, kind) && !disabledReason(field, value, kind.template),
    )
    .map(([field, value]) => ({ field, value }))
}

async function create(): Promise<void> {
  if (!ready.value || creating.value) return
  const chosen = name.value.trim()
  if (!/^[a-z0-9][a-z0-9-]*$/.test(chosen)) {
    error.value = 'Use lowercase letters, digits and hyphens.'
    return
  }
  error.value = null
  creating.value = true
  const changes = [
    { field: 'job', value: description.value.trim() },
    { field: 'harness', value: exec.value },
    ...(source.value && model.value
      ? [
          { field: 'source', value: source.value.id },
          { field: 'model', value: model.value },
        ]
      : []),
    ...setup(),
  ]
  let made: Schemas['Agent']
  try {
    const res = await controlPlane.POST('/agents', {
      params: { header: { 'Idempotency-Key': idempotencyKey('agn') } },
      body: { name: chosen, template: type.value.template },
    })
    if (!res.response.ok || !res.data) {
      error.value = res.error?.detail ?? 'Could not create the agent'
      creating.value = false
      return
    }
    made = res.data
  } catch {
    error.value = 'Could not create the agent'
    creating.value = false
    return
  }
  // The agent exists from here on: a refused setup is reported, not undone.
  let setupError: string | null = null
  const fallback = `${chosen} was created, but its setup was not saved`
  try {
    const res = await controlPlane.PATCH('/agents/{agent_id}/draft', {
      params: {
        path: { agent_id: made.id },
        query: { scope: props.scope },
        header: { 'If-Match': made.draft?.etag ?? '"0"' },
      },
      body: { changes },
    })
    if (!res.response.ok) setupError = res.error?.detail ?? fallback
  } catch {
    setupError = fallback
  }
  emit('created', made.id, setupError)
}

watch(type, () => (error.value = null))

onMounted(async () => {
  try {
    harnesses.value = (await controlPlane.GET('/harnesses')).data?.items ?? []
  } catch {
    harnesses.value = []
  }
})
</script>

<template>
  <Modal
    open
    size="xl"
    :top="48"
    title="New agent"
    data-testid="new-agent-modal"
    @close="$emit('close')"
  >
    <p class="sub">starts in shadow: it watches runs but decides nothing until you make it live</p>

    <section class="section">
      <span class="heading">1 · What should it do?</span>
      <textarea
        v-model="description"
        class="input description"
        aria-label="What should it do?"
        placeholder="e.g. Check every change for security problems: injection, secrets in logs, missing auth checks."
        data-testid="new-agent-desc"
      />
      <div class="types">
        <button
          v-for="t in TYPES"
          :key="t.id"
          type="button"
          class="card"
          :class="{ 'is-on': type.id === t.id }"
          :aria-pressed="type.id === t.id"
          :data-testid="`new-agent-tpl-${t.id}`"
          @click="type = t"
        >
          <span class="card-name">{{ t.label }}</span>
          <span class="card-meta">{{ t.sub }}</span>
        </button>
      </div>
      <label class="name">
        Name
        <input v-model="name" type="text" class="input mono" data-testid="new-agent-name" />
      </label>
    </section>

    <section class="section">
      <span class="heading">2 · How it runs</span>
      <div class="runs">
        <button
          v-for="r in runs"
          :key="r.id"
          type="button"
          class="card"
          :class="{ 'is-on': exec === r.id }"
          :aria-pressed="exec === r.id"
          :disabled="!allowed(r.id)"
          :title="disabledReason('harness', r.id, type.template) ?? undefined"
          :data-testid="`new-agent-run-${r.id}`"
          @click="chosenExec = r.id"
        >
          <span class="card-name">{{ execName(r.id) }}</span>
          <template v-if="r.harness">
            <span class="card-meta">{{ r.harness.detail.version }}</span>
            <span
              v-for="c in CONTROLS"
              :key="c.key"
              class="control"
              :data-testid="`new-agent-cap-${r.id}-${c.key}`"
            >
              <span class="glyph" :class="r.harness[c.key] ? 'is-yes' : 'is-no'">
                {{ r.harness[c.key] ? '✓' : '✕' }}
              </span>
              {{ c.label }}
            </span>
          </template>
          <span v-else class="card-meta">Kroker runs the loop; typed, checked result</span>
        </button>
        <button type="button" class="card" disabled data-testid="new-agent-run-sdk">
          <span class="card-name">Your agent · planned</span>
          <span class="card-meta">Your code via the kroker-agent SDK</span>
        </button>
      </div>
    </section>

    <section class="section">
      <span class="heading">
        3 · Starting setup
        <span class="aside">prompt, memory, safety and the rest are tuned on the agent’s page</span>
      </span>
      <div class="pill-row">
        <span class="pill-label">Pack</span>
        <button
          v-for="(_, p) in PACKS"
          :key="p"
          type="button"
          class="pill"
          :class="{ 'is-on': pack === p }"
          :aria-pressed="pack === p"
          :data-testid="`new-agent-pack-${p}`"
          @click="pack = String(p)"
        >
          {{ p }}
        </button>
      </div>
      <div class="pill-row">
        <span class="pill-label">Source</span>
        <button
          v-for="s in sources"
          :key="s.id"
          type="button"
          class="pill"
          :class="{ 'is-on': source?.id === s.id }"
          :aria-pressed="source?.id === s.id"
          :data-testid="`new-agent-source-${s.id}`"
          @click="chosenSource = s.id"
        >
          {{ s.id }}
        </button>
      </div>
      <div class="pill-row">
        <span class="pill-label">Model</span>
        <button
          v-for="m in source?.models ?? []"
          :key="m"
          type="button"
          class="pill mono"
          :class="{ 'is-on': model === m }"
          :aria-pressed="model === m"
          :data-testid="`new-agent-model-${m}`"
          @click="chosenModel = m"
        >
          {{ m }}
        </button>
      </div>
    </section>

    <p v-if="error" role="alert" class="error" data-testid="new-agent-error">{{ error }}</p>

    <template #footer>
      <span class="saved">Saved as agents/{{ name }}/ · reviewed like any prompt change</span>
      <button type="button" class="btn" data-testid="new-agent-cancel" @click="$emit('close')">
        Cancel
      </button>
      <button
        type="button"
        class="btn is-primary"
        :disabled="!ready || creating"
        data-testid="new-agent-create"
        @click="create"
      >
        Create agent
      </button>
    </template>
  </Modal>
</template>

<style scoped>
.sub {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.section {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.heading {
  font-size: var(--text-md);
  font-weight: 600;
}
.aside {
  font-weight: 400;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.input {
  padding: 5px 9px;
  border: 1px solid var(--line);
  border-radius: var(--radius-7);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-sm);
}
.description {
  width: 100%;
  min-height: 64px;
  padding: 10px 12px;
  border-color: var(--line-strong);
  border-radius: var(--radius-9);
  font-size: var(--text-14);
  line-height: 1.5;
  resize: vertical;
}
.name {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.name .input {
  width: 220px;
}
.mono {
  font-family: var(--font-mono);
}
.types,
.runs {
  display: grid;
  gap: var(--space-2);
}
.types {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.runs {
  grid-template-columns: repeat(5, minmax(0, 1fr));
}
.card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  background: none;
  color: var(--ink-primary);
  text-align: left;
  cursor: pointer;
}
.card.is-on {
  border-color: var(--ink-primary);
  background: var(--ground-raised);
}
.card:disabled {
  opacity: 0.45;
  cursor: default;
}
.card-name {
  font-size: var(--text-md);
  font-weight: 600;
}
.card-meta {
  font-size: var(--text-xs);
  line-height: 1.35;
  color: var(--ink-muted);
}
.control {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}
.glyph {
  display: inline-block;
  width: 14px;
  font-weight: 600;
}
.glyph.is-yes {
  color: var(--status-done);
}
.glyph.is-no {
  color: var(--status-failed);
}
.pill-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
.pill-label {
  width: 60px;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.pill {
  padding: 4px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: none;
  color: var(--ink-secondary);
  font-size: var(--text-sm);
  cursor: pointer;
}
.pill.is-on {
  border-color: var(--ink-primary);
  background: var(--ink-primary);
  color: var(--ink-inverse);
}
.error {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--status-failed);
}
.saved {
  flex: 1;
  align-self: center;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.btn {
  padding: var(--space-2) 14px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-7);
  background: none;
  color: var(--ink-primary);
  font-size: var(--text-md);
  cursor: pointer;
}
.btn.is-primary {
  border-color: var(--ink-primary);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-weight: 600;
}
.btn:disabled {
  opacity: 0.45;
  cursor: default;
}
</style>
