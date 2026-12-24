<script setup lang="ts">
// The full-screen agent builder (v14 §10): chat on the left, the draft on the
// right, in step, agent and automation modes.
import { computed, ref, watch } from 'vue'
import BuilderChat from './BuilderChat.vue'
import BuilderConfigure from './BuilderConfigure.vue'
import BuilderTest from './BuilderTest.vue'
import {
  KIND_IO,
  KIND_LABEL,
  STAGE_LABEL,
  type Kind,
  type Mode,
  type Stage,
} from './builder.adapter'
import { useBuilder, type Seed } from './useBuilder'

const props = defineProps<{
  open: boolean
  mode: Mode
  stage?: Stage
  /** The label of the step a new step lands after. */
  after?: string
  projectId: string | null
  seed?: Seed
}>()

const emit = defineEmits<{
  close: []
  created: [made: { agentId: string; name: string }, kind: Kind]
}>()

const {
  messages,
  draft,
  tab,
  harnesses,
  models,
  devModel,
  saved,
  runs,
  busy,
  error,
  stage: phase,
  allowed,
  ready,
  reset,
  say,
  update,
  create,
  tryRuns,
} = useBuilder(props)

const overlay = ref<HTMLElement | null>(null)
let opener: HTMLElement | null = null

const title = computed(() => {
  if (props.mode === 'agent') return 'New agent'
  if (props.mode === 'automation') return 'New automation'
  const where = `New step · ${STAGE_LABEL[phase.value]}`
  return props.after ? `${where}, after ${props.after}` : where
})
const savedAs = computed(() => draft.value?.name || '<name>')
const primary = computed(
  () =>
    ({ step: 'Add as shadow step', agent: 'Create agent', automation: 'Create automation' })[
      props.mode
    ],
)
const placement = computed(() => {
  if (props.mode === 'automation') return 'Runs on a trigger, outside the pipeline'
  if (props.mode === 'agent') {
    return 'Not placed yet; add it to a pipeline or an automation later'
  }
  const label = STAGE_LABEL[phase.value]
  return props.after ? `${label} · after ${props.after}` : label
})

async function submit(): Promise<void> {
  const made = await create()
  if (!made) return
  emit('created', { agentId: made.agentId, name: made.name }, made.kind)
  emit('close')
}

/** Tab stays inside the dialog. */
function trap(event: KeyboardEvent): void {
  const inside = [
    ...(overlay.value?.querySelectorAll<HTMLElement>('button, input, textarea') ?? []),
  ].filter((el) => !el.hasAttribute('disabled'))
  const edge = event.shiftKey ? inside[0] : inside[inside.length - 1]
  if (document.activeElement !== edge) return
  event.preventDefault()
  const next = event.shiftKey ? inside[inside.length - 1] : inside[0]
  next?.focus()
}

watch(
  () => props.open,
  (open) => {
    if (open) {
      opener = document.activeElement as HTMLElement | null
      reset()
    } else {
      opener?.focus()
      opener = null
    }
  },
  { immediate: true },
)
</script>

<template>
  <div
    v-if="open"
    ref="overlay"
    class="builder"
    role="dialog"
    aria-modal="true"
    aria-label="Agent builder"
    tabindex="-1"
    data-testid="agent-builder-modal"
    @keydown.esc="emit('close')"
    @keydown.tab="trap"
  >
    <header class="head">
      <button type="button" class="back" data-testid="builder-back" @click="emit('close')">
        ← Back
      </button>
      <h2 class="title" data-testid="builder-title">{{ title }}</h2>
      <span class="shadow-note" data-testid="builder-note">
        Starts in shadow · saved as agents/{{ savedAs }}/
      </span>
      <button
        type="button"
        class="primary"
        data-testid="builder-primary"
        :disabled="!ready"
        @click="submit"
      >
        {{ primary }}
      </button>
    </header>
    <p v-if="error" class="error" role="alert" data-testid="builder-error">{{ error }}</p>

    <div class="columns">
      <div class="left">
        <BuilderChat :messages="messages" @say="say" />
      </div>
      <aside class="pane" data-testid="builder-pane">
        <div class="tabs" role="tablist">
          <button
            v-for="id in ['configure', 'test'] as const"
            :key="id"
            type="button"
            role="tab"
            class="tab"
            :data-testid="`builder-tab-${id}`"
            :aria-selected="tab === id"
            @click="tab = id"
          >
            {{ id === 'configure' ? 'Configure' : 'Test' }}
          </button>
        </div>
        <div class="panel" role="tabpanel">
          <template v-if="!draft">
            <p class="hint" data-testid="builder-hint">
              The draft appears here as you describe it.
            </p>
            <div class="card">
              <div class="card-label">Where</div>
              <div>{{ placement }}</div>
              <div class="card-label">What it can be</div>
              <div v-for="kind in allowed" :key="kind">
                <b>{{ KIND_LABEL[kind] }}</b> <span class="io">{{ KIND_IO[kind] }}</span>
              </div>
            </div>
          </template>
          <BuilderConfigure
            v-else-if="tab === 'configure'"
            :mode="mode"
            :draft="draft"
            :allowed="allowed"
            :harnesses="harnesses"
            :models="models"
            :dev-model="devModel"
            :named="!!saved"
            :copied="!!seed?.instructions"
            @update="update"
          />
          <BuilderTest
            v-else
            :name="draft.name"
            :saved="!!saved"
            :busy="busy"
            :runs="runs"
            @run="tryRuns"
          />
        </div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.builder {
  position: fixed;
  inset: 0;
  z-index: 46;
  display: flex;
  flex-direction: column;
  background: var(--ground-canvas);
  color: var(--ink-primary);
}
.head {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: 14px 24px;
  border-bottom: 1px solid var(--line);
}
.back,
.primary {
  border: 1px solid var(--line-strong);
  background: transparent;
  color: var(--ink-primary);
  cursor: pointer;
}
.back {
  padding: 5px 10px;
  border-radius: var(--radius-7);
  font-size: var(--text-sm);
}
.title {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 600;
}
.shadow-note {
  margin-right: auto;
  color: var(--ink-muted);
  font-size: var(--text-xs);
}
.primary {
  padding: 8px 16px;
  border-radius: var(--radius-md);
  font-size: var(--text-md);
  font-weight: 600;
}
.primary:disabled {
  color: var(--ink-muted);
  cursor: default;
}
.error {
  margin: 0;
  padding: 8px 24px;
  background: var(--status-failed-tint);
  color: var(--status-failed);
  font-size: var(--text-sm);
}
.columns {
  flex: 1;
  display: flex;
  min-height: 0;
}
.left {
  flex: 1;
  display: flex;
  min-width: 0;
  border-right: 1px solid var(--line);
}
.pane {
  flex: 0 1 540px;
  display: flex;
  flex-direction: column;
  width: 540px;
  min-width: 420px;
  background: var(--ground-shell);
}
.tabs {
  display: flex;
  gap: 18px;
  padding: 14px 24px 0;
  border-bottom: 1px solid var(--line);
}
.tab {
  padding: 0 0 9px;
  border: 0;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--ink-secondary);
  font-size: var(--text-md);
  font-weight: 500;
  cursor: pointer;
}
.tab[aria-selected='true'] {
  border-bottom-color: var(--ink-primary);
  color: var(--ink-primary);
}
.panel {
  flex: 1;
  overflow-y: auto;
  padding: 18px 24px 28px;
}
.hint {
  margin: 0 0 var(--space-3);
  color: var(--ink-muted);
  font-size: var(--text-sm);
}
.card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  font-size: var(--text-sm);
}
.card-label {
  color: var(--ink-muted);
}
.io {
  color: var(--ink-muted);
}
</style>
