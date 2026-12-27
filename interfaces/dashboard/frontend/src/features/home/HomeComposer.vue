<script setup lang="ts">
import { computed, ref } from 'vue'

// T1502 (v14 §2.1; P:728-749): the Home composer. It owns the text and the
// pill choices and tells its parent what was asked; the parent sends it.
// The graph, mode and budget are display-only today: the create-chat
// request carries the project and the text, nothing else.

export type ComposerRun = 'chain' | 'swarm'
export type ComposerGraph = 'auto' | 'default' | 'default-research' | 'seeded'
export type ComposerMode = 'build' | 'plan_first'
export type ComposerBudget = 'none' | '10' | '20'

export interface ComposerSend {
  text: string
  run: ComposerRun
  graph: ComposerGraph
  mode: ComposerMode
  budget: ComposerBudget
}

defineProps<{
  submitting: boolean
  error: string | null
}>()

const emit = defineEmits<{
  send: [payload: ComposerSend]
  empty: []
  attach: []
}>()

const GRAPHS: ComposerGraph[] = ['auto', 'default', 'default-research', 'seeded']
const BUDGETS: ComposerBudget[] = ['none', '10', '20']
const STARTERS: Array<[label: string, glyph: string, text: string]> = [
  ['Fix a bug', '✕', 'Fix: '],
  ['Add a feature', '+', 'Add '],
  ['Write tests', '✓', 'Add tests for '],
  ['Refactor', '⟲', 'Refactor '],
  ['Sweep dead code', '⌫', 'Remove dead code in '],
]

const input = ref<HTMLTextAreaElement | null>(null)
const text = ref('')
const run = ref<ComposerRun>('chain')
const graph = ref<ComposerGraph>('auto')
const mode = ref<ComposerMode>('build')
const budget = ref<ComposerBudget>('none')

const chain = computed(() => run.value === 'chain')
const ready = computed(() => text.value.trim().length > 0)
const planFirst = computed(() => mode.value === 'plan_first')

const graphLabel = computed(() => (graph.value === 'auto' ? 'Auto graph' : graph.value))
const graphTitle = computed(() =>
  graph.value === 'auto'
    ? 'Graph: triage decides · click to choose one'
    : `Graph: ${graph.value} · click to change`,
)
const modeTitle = computed(() =>
  planFirst.value
    ? 'Stops at gate.plan for your review before any code'
    : 'Goes straight through; you are asked only at HARD gates',
)
const budgetLabel = computed(() =>
  budget.value === 'none' ? 'no budget' : `budget $${budget.value}`,
)

const hint = computed(() => {
  if (!chain.value) {
    return 'Enter opens New work item on Swarm with this goal · nothing starts until Start swarm'
  }
  const which = graph.value === 'auto' ? 'Triage picks the graph' : `Runs on ${graph.value}`
  const asks = planFirst.value
    ? 'you review the plan before code starts'
    : 'you are asked at HARD gates, clarify questions and tool escalations'
  return `${which} · ${asks} · Enter starts a chat, you confirm the run`
})

function next<T>(list: readonly T[], current: T): T {
  return list[(list.indexOf(current) + 1) % list.length]
}

function pick(starter: string): void {
  text.value = starter
  const el = input.value
  if (!el) return
  el.value = starter
  el.focus()
  el.setSelectionRange(starter.length, starter.length)
}

function submit(): void {
  const trimmed = text.value.trim()
  if (!trimmed) {
    input.value?.focus()
    emit('empty')
    return
  }
  emit('send', {
    text: trimmed,
    run: run.value,
    graph: graph.value,
    mode: mode.value,
    budget: budget.value,
  })
}

function onEnter(e: KeyboardEvent): void {
  if (e.shiftKey) return
  e.preventDefault()
  submit()
}

function clear(): void {
  text.value = ''
}

defineExpose({ clear })
</script>

<template>
  <form class="dock" data-testid="home-composer" @submit.prevent="submit">
    <div class="inner">
      <div class="starters">
        <button
          v-for="([label, glyph, starter], n) in STARTERS"
          :key="label"
          type="button"
          class="starter"
          :data-testid="`home-starter-${n}`"
          @click="pick(starter)"
        >
          <span class="glyph" aria-hidden="true">{{ glyph }}</span>{{ label }}
        </button>
      </div>
      <div class="box">
        <textarea
          ref="input"
          v-model="text"
          class="input"
          data-testid="home-composer-input"
          aria-label="Describe the work"
          placeholder="Give the factory a task: describe a change, paste an issue link, or name a bug…"
          @keydown.enter="onEnter"
        ></textarea>
        <div class="toolbar">
          <button
            type="button"
            class="attach"
            data-testid="home-attach"
            aria-label="Attach an issue, file or screenshot"
            title="Attach an issue, file or screenshot"
            @click="emit('attach')"
          >
            +
          </button>
          <span class="grow"></span>
          <button
            type="button"
            class="pill run"
            data-testid="home-run-pill"
            title="Chain runs a pipeline graph; Swarm works toward a goal"
            @click="run = chain ? 'swarm' : 'chain'"
          >
            {{ chain ? 'Chain · graph' : 'Swarm · goal'
            }}<span class="caret" aria-hidden="true">⌄</span>
          </button>
          <template v-if="chain">
            <button
              type="button"
              class="pill"
              data-testid="home-graph-pill"
              :title="graphTitle"
              @click="graph = next(GRAPHS, graph)"
            >
              {{ graphLabel }}<span class="caret" aria-hidden="true">⌄</span>
            </button>
            <button
              type="button"
              class="pill"
              data-testid="home-mode-pill"
              :title="modeTitle"
              @click="mode = planFirst ? 'build' : 'plan_first'"
            >
              {{ planFirst ? 'Plan first' : 'Build'
              }}<span class="caret" aria-hidden="true">⌄</span>
            </button>
            <button
              type="button"
              class="pill"
              data-testid="home-budget-pill"
              title="run_budget_usd for this run"
              @click="budget = next(BUDGETS, budget)"
            >
              {{ budgetLabel }}<span class="caret" aria-hidden="true">⌄</span>
            </button>
          </template>
          <button
            type="button"
            class="send"
            :class="{ ready }"
            data-testid="home-composer-submit"
            aria-label="Start chat"
            title="Start chat · Enter"
            :disabled="submitting"
            @click="submit"
          >
            ↑
          </button>
        </div>
      </div>
      <div class="hint" data-testid="home-composer-hint">{{ hint }}</div>
      <p v-if="error" class="error" data-testid="home-composer-error">{{ error }}</p>
    </div>
  </form>
</template>

<style scoped>
.dock {
  flex: none;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 12px 40px 20px;
}

.inner {
  width: 920px;
  max-width: 100%;
}

.starters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-bottom: 10px;
}

.starter {
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 11px;
  border-radius: var(--radius-md);
  border: 1px solid var(--line-strong);
  background: var(--ground-shell);
  color: var(--ink-secondary);
  font-size: var(--text-sm);
}

.starter:hover {
  border-color: var(--ink-muted);
}

.glyph {
  color: var(--ink-muted);
}

.box {
  border-radius: var(--radius-16);
  border: 1px solid var(--status-waiting);
  background: var(--ground-raised);
  box-shadow: var(--shadow-overlay);
}

/* The box carries the ring: its amber border is the resting look (v14 §2). */
.box:has(.input:focus-visible) {
  outline: 2px solid var(--ink-secondary);
  outline-offset: 2px;
}

.input {
  display: block;
  width: 100%;
  min-height: 64px;
  padding: 16px 18px 4px;
  border: none;
  background: none;
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-lg);
  line-height: 1.5;
  resize: none;
  outline: none;
}

.toolbar {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: 8px 10px 10px;
}

.grow {
  flex: 1;
}

.attach {
  cursor: pointer;
  width: 30px;
  height: 30px;
  border-radius: var(--radius-md);
  border: 1px solid var(--line-strong);
  background: none;
  color: var(--ink-secondary);
  font-size: var(--text-16);
  line-height: 1;
}

.pill {
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 6px;
  height: 30px;
  padding: 0 10px;
  border-radius: var(--radius-md);
  border: none;
  background: none;
  color: var(--ink-secondary);
  font-size: var(--text-md);
}

.pill.run {
  border: 1px solid var(--line);
  color: var(--ink-primary);
}

.caret {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.send {
  cursor: pointer;
  width: 34px;
  height: 34px;
  border-radius: var(--radius-round);
  border: none;
  background: var(--line-strong);
  color: var(--ink-muted);
  font-size: var(--text-16);
  font-weight: 700;
  line-height: 1;
}

.send.ready {
  background: var(--ink-primary);
  color: var(--ink-inverse);
}

.hint {
  margin-top: 8px;
  text-align: center;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.error {
  margin: 8px 0 0;
  text-align: center;
  font-size: var(--text-sm);
  color: var(--status-failed);
}
</style>
