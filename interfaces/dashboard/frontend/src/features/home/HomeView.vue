<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ModeChip } from '@kroker/ui'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import { decodeClassB } from '../../shared/classB'

type Decision = components['schemas']['Decision']
type RunCard = components['schemas']['RunCard']

const auth = useAuthStore()
const shell = useShellStore()
const ui = useUiStore()
const router = useRouter()

const waitingDecisions = ref<Decision[]>([])
const activeRuns = ref<RunCard[]>([])
// Open on a chain row goes to the chat of its run: read here so Home needs
// no shell refresh first.
const runThreads = ref<{ id: string; run_id: string | null }[]>([])
const loading = ref(false)
const loadError = ref<string | null>(null)

const composerText = ref('')
const composerError = ref<string | null>(null)
const submitting = ref(false)
const runMode = ref<'chain' | 'swarm'>('chain')
const chainGraph = ref<'triage' | 'default' | 'default-research' | 'seeded'>('triage')
const chainExecutionMode = ref<'build' | 'plan_first'>('build')
const chainBudget = ref<'none' | '10' | '20'>('none')

const selectedProject = computed(() => {
  if (auth.selectedProjectId) {
    return (
      auth.projects.find((p) => p.project.id === auth.selectedProjectId)?.project ??
      auth.projects[0]?.project ??
      null
    )
  }
  return auth.projects[0]?.project ?? null
})

const scopeProjectName = computed(() => {
  if (auth.selectedProjectId) {
    return (
      auth.projects.find((p) => p.project.id === auth.selectedProjectId)?.project.name ??
      'your projects'
    )
  }
  return auth.projects.length === 1 ? auth.projects[0].project.name : 'All projects'
})

// P:707: "Hi <first name>." - the first word of the name, not all of it.
const firstName = computed(() => {
  const name = auth.principal?.display_name ?? auth.principal?.id ?? ''
  return name.trim().split(/\s+/)[0] || 'there'
})

// P:709: the promise names the project the switcher selects, else every one.
const promiseProject = computed(() => {
  if (auth.selectedProjectId) return scopeProjectName.value
  return auth.projects.length === 1 ? auth.projects[0].project.name : 'your projects'
})

interface HomeRow {
  key: string
  mode: string
  title: string
  line2: string
  swarm: boolean
  elapsed: string
  dot: 'waiting' | 'running' | 'queued'
  open: () => void
  openTestid: string | null
}

function formatElapsed(seconds: number): string {
  if (seconds < 60) return `${Math.max(0, Math.round(seconds))}s`
  const mins = Math.floor(seconds / 60)
  if (mins < 60) return `${mins}m`
  const hours = Math.floor(mins / 60)
  return `${hours}h ${mins % 60}m`
}

// A decision without a readable opening time shows no elapsed rather than NaN.
function sinceOpened(openedAt: string | undefined): string {
  const opened = Date.parse(openedAt ?? '')
  return Number.isNaN(opened) ? '' : formatElapsed((Date.now() - opened) / 1000)
}

function threadOf(runId: string): string | undefined {
  return [...runThreads.value, ...shell.threads].find((thread) => thread.run_id === runId)?.id
}

// P:4551: a waiting row is a decision; its run is the one the shell holds,
// chain when nobody does. Line 2 names the run and the gate it waits at.
const waitingRows = computed<HomeRow[]>(() =>
  waitingDecisions.value.map((decision) => ({
    key: decision.id,
    mode: shell.runs[decision.run_id]?.mode ?? 'chain',
    title: decodeClassB(decision.title),
    line2: [decision.run_id, decision.technical?.node].filter(Boolean).join(' · '),
    swarm: false,
    elapsed: sinceOpened(decision.opened_at),
    dot: 'waiting',
    open: () => void router.push('/inbox'),
    openTestid: null,
  })),
)

function runLine2(run: RunCard): string {
  if (run.mode === 'swarm' && 'criteria_total' in run) {
    return `criteria ${run.criteria_verified}/${run.criteria_total} · ${run.agents_active} agents · claims ${run.claims_used}/${run.claims_max}`
  }
  const source = [run.source, run.external_reference].filter(Boolean).join(' ')
  return [run.id, source, run.where[0]].filter(Boolean).join(' · ')
}

const progressRows = computed<HomeRow[]>(() =>
  activeRuns.value.map((run) => ({
    key: run.id,
    mode: run.mode,
    title: decodeClassB(run.title),
    line2: runLine2(run),
    swarm: run.mode === 'swarm',
    elapsed: formatElapsed(run.elapsed_s),
    dot: run.outcome === 'queued' ? 'queued' : 'running',
    open: () => openRun(run),
    openTestid: `home-open-run-${run.id}`,
  })),
)

// P:4562: the count is every item, the list shows the first five.
const waitingCount = computed(() => Math.max(waitingRows.value.length, shell.inboxForMeCount))
const progressCount = computed(() => Math.max(progressRows.value.length, shell.workInFlightCount))

function nextKey(prefix: string): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}_${crypto.randomUUID()}`
  }
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2)}`
}

async function loadHome(): Promise<void> {
  loading.value = true
  loadError.value = null
  const project = auth.selectedProjectId ?? undefined
  try {
    const scope = auth.selectedProjectId ? [auth.selectedProjectId] : auth.visibleProjectIds
    const [decRes, runRes, threadRes] = await Promise.all([
      controlPlane.GET('/decisions', {
        params: { query: { tab: 'for_me', limit: 5, ...(project ? { project } : {}) } },
      }),
      controlPlane.GET('/runs', {
        params: { query: { outcome: 'running', limit: 5, ...(project ? { project } : {}) } },
      }),
      Promise.all(
        scope.map((project_id) =>
          controlPlane.GET('/chat/threads', { params: { query: { project_id } } }),
        ),
      ),
    ])
    runThreads.value = threadRes.flatMap((res) => res.data?.items ?? [])

    if (!decRes.response.ok || !runRes.response.ok) {
      loadError.value = 'Could not load Home.'
    }
    if (decRes.response.ok && decRes.data) {
      waitingDecisions.value = decRes.data.items.slice(0, 5)
    }
    if (runRes.response.ok && runRes.data) {
      activeRuns.value = runRes.data.items.slice(0, 5)
    }
  } catch {
    loadError.value = 'Could not load Home.'
  } finally {
    loading.value = false
  }
}

function toggleRunMode(): void {
  runMode.value = runMode.value === 'chain' ? 'swarm' : 'chain'
}

function cycleGraph(): void {
  const order: Array<'triage' | 'default' | 'default-research' | 'seeded'> = [
    'triage',
    'default',
    'default-research',
    'seeded',
  ]
  const idx = order.indexOf(chainGraph.value)
  chainGraph.value = order[(idx + 1) % order.length]
}

function toggleExecutionMode(): void {
  chainExecutionMode.value = chainExecutionMode.value === 'build' ? 'plan_first' : 'build'
}

function cycleBudget(): void {
  const order: Array<'none' | '10' | '20'> = ['none', '10', '20']
  const idx = order.indexOf(chainBudget.value)
  chainBudget.value = order[(idx + 1) % order.length]
}

const graphLabel = computed(() => {
  if (chainGraph.value === 'triage') return 'Graph · Let Kroker pick'
  if (chainGraph.value === 'default') return 'Graph · Standard'
  if (chainGraph.value === 'default-research') return 'Graph · Research first'
  return 'Graph · Code only'
})

const modeLabel = computed(() =>
  chainExecutionMode.value === 'build'
    ? 'Build · asks at HARD gates'
    : 'Plan first · stops at gate.plan',
)

const budgetLabel = computed(() =>
  chainBudget.value === 'none' ? 'Budget · no limit' : `Budget · $${chainBudget.value}`,
)

// "Open" opens the chat of a chain run, the swarm view of a swarm.
function openRun(run: RunCard): void {
  const thread = run.mode === 'swarm' ? undefined : threadOf(run.id)
  void router.push(thread ? `/chat/${thread}` : `/runs/${run.id}`)
}

async function submitComposer(): Promise<void> {
  const trimmed = composerText.value.trim()
  if (!trimmed) {
    composerError.value = 'Describe what you want to work on.'
    return
  }
  composerError.value = null

  if (runMode.value === 'swarm') {
    ui.openNewWork({ mode: 'swarm', goal: trimmed })
    return
  }

  const targetProject = selectedProject.value
  if (!targetProject) {
    composerError.value = 'Select a project first.'
    return
  }

  submitting.value = true
  try {
    const res = await controlPlane.POST('/chat/threads', {
      params: { header: { 'Idempotency-Key': nextKey('cht') } },
      body: {
        project_id: targetProject.id,
        text: trimmed,
      },
    })
    if (res.response.ok && res.data) {
      composerText.value = ''
      await shell.refresh(auth.visibleProjectIds, auth.selectedProjectId)
      await router.push(`/chat/${res.data.thread.id}`)
      return
    }
    const problem = res.error as { detail?: string } | undefined
    composerError.value = problem?.detail ?? 'Could not open chat.'
    ui.toast(composerError.value, 'failed')
  } finally {
    submitting.value = false
  }
}

watch(
  () => [auth.selectedProjectId, shell.decisionVersion, shell.workVersion],
  () => {
    void loadHome()
  },
)

onMounted(() => {
  void loadHome()
})
</script>

<template>
  <section class="p7-home" data-testid="p7-home-view">
    <div class="home-scroll">
      <div class="spacer-top" aria-hidden="true"></div>
      <h1 class="greeting" data-testid="home-greeting">
        Hi {{ firstName }}<span class="stop">.</span><br />What should the factory build next?
      </h1>
      <p class="promise" data-testid="home-promise">
        I build with {{ promiseProject }}’s graphs, ask the right person at each gate, and show the
        evidence for every change.
      </p>
      <div class="spacer-lists" aria-hidden="true"></div>

      <div v-if="loadError" class="error-banner" data-testid="home-load-error">{{ loadError }}</div>

      <div class="home-grid">
        <section class="panel" data-testid="home-waiting-section">
          <div class="panel-header">
            <span class="panel-title">Waiting on you</span>
            <span class="panel-count" :class="{ waiting: waitingCount > 0 }">{{
              waitingCount
            }}</span>
            <span class="grow"></span>
            <router-link to="/inbox" class="panel-link" data-testid="home-inbox-link"
              >Inbox →</router-link
            >
          </div>
          <div v-for="row in waitingRows" :key="row.key" class="row">
            <span class="dot" :class="row.dot" aria-hidden="true"></span>
            <span class="row-text">
              <span class="line1"
                ><ModeChip :mode="row.mode" /><span class="row-title">{{ row.title }}</span></span
              >
              <span class="line2">{{ row.line2 }}</span>
            </span>
            <span class="elapsed">{{ row.elapsed }}</span>
            <button type="button" class="open-btn waiting" @click="row.open">Open</button>
          </div>
          <div
            v-if="!loading && waitingRows.length === 0"
            class="empty"
            data-testid="home-waiting-empty"
          >
            Nothing needs you. The factory is working on its own.
          </div>
        </section>

        <section class="panel" data-testid="home-progress-section">
          <div class="panel-header">
            <span class="panel-title">In progress</span>
            <span class="panel-count">{{ progressCount }}</span>
            <span class="grow"></span>
            <router-link to="/work" class="panel-link" data-testid="home-work-link"
              >All work →</router-link
            >
          </div>
          <div v-for="row in progressRows" :key="row.key" class="row">
            <span class="dot" :class="row.dot" aria-hidden="true"></span>
            <span class="row-text">
              <span class="line1"
                ><ModeChip :mode="row.mode" /><span class="row-title">{{ row.title }}</span></span
              >
              <span class="line2" :data-testid="row.swarm ? 'home-swarm-summary' : undefined">{{
                row.line2
              }}</span>
            </span>
            <span class="elapsed">{{ row.elapsed }}</span>
            <button
              type="button"
              class="open-btn"
              :data-testid="row.openTestid ?? undefined"
              @click="row.open"
            >
              Open
            </button>
          </div>
          <div
            v-if="!loading && progressRows.length === 0"
            class="empty"
            data-testid="home-progress-empty"
          >
            Nothing running.
          </div>
        </section>
      </div>
    </div>

    <form class="composer" data-testid="home-composer" @submit.prevent="submitComposer">
      <div class="composer-pills">
        <button
          type="button"
          class="pill active"
          data-testid="home-run-pill"
          @click="toggleRunMode"
        >
          {{ runMode === 'chain' ? 'Chain · graph' : 'Swarm · goal' }}
        </button>

        <template v-if="runMode === 'chain'">
          <button type="button" class="pill" data-testid="home-graph-pill" @click="cycleGraph">
            {{ graphLabel }}
          </button>
          <button
            type="button"
            class="pill"
            data-testid="home-mode-pill"
            @click="toggleExecutionMode"
          >
            {{ modeLabel }}
          </button>
          <button type="button" class="pill" data-testid="home-budget-pill" @click="cycleBudget">
            {{ budgetLabel }}
          </button>
        </template>
      </div>

      <div class="composer-row">
        <input
          v-model="composerText"
          type="text"
          class="composer-input"
          data-testid="home-composer-input"
          :placeholder="
            runMode === 'chain'
              ? 'Describe what to build or ask Kroker…'
              : 'Describe the swarm goal…'
          "
        />
        <button
          type="submit"
          class="submit-btn"
          data-testid="home-composer-submit"
          :disabled="submitting"
        >
          {{ runMode === 'chain' ? 'Propose work' : 'Set up swarm' }}
        </button>
      </div>

      <p v-if="composerError" class="error-banner" data-testid="home-composer-error">
        {{ composerError }}
      </p>
    </form>
  </section>
</template>

<style scoped>
/* v14 §2.1 (P:704-727): the page is a column, the lists scroll above a
   composer that stays pinned. Two soft tints sit on the canvas. */
.p7-home {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  color: var(--ink-primary);
  background-color: var(--ground-canvas);
  background-image:
    radial-gradient(1100px 520px at 50% -8%, var(--status-waiting-tint), transparent 70%),
    radial-gradient(800px 420px at 85% 4%, var(--status-running-tint), transparent 70%);
}

.home-scroll {
  flex: 1;
  min-height: 0;
  overflow: auto;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 0 40px 24px;
}

.spacer-top {
  flex: none;
  height: 120px;
}

.spacer-lists {
  flex: none;
  height: 56px;
}

.greeting {
  margin: 0;
  text-align: center;
  font-size: var(--text-48);
  font-weight: 600;
  line-height: 1.12;
  letter-spacing: -0.025em;
  text-wrap: balance;
}

.stop {
  color: var(--status-waiting);
}

.promise {
  margin: var(--space-4) 0 0;
  max-width: 720px;
  text-align: center;
  font-size: var(--text-lg);
  line-height: 1.55;
  color: var(--ink-secondary);
}

.home-grid {
  width: 1100px;
  max-width: 100%;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-4);
}

.panel {
  border-radius: var(--radius-14);
  border: 1px solid var(--line);
  background: var(--ground-shell);
  overflow: hidden;
}

.panel-header {
  display: flex;
  align-items: baseline;
  gap: 10px;
  padding: 14px 18px 10px;
}

.panel-title {
  font-size: var(--text-lg);
  font-weight: 600;
}

.panel-count {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.panel-count.waiting {
  color: var(--status-waiting);
}

.grow {
  flex: 1;
}

.panel-link {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
  text-decoration: none;
}

.row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: 10px 18px;
  border-top: 1px solid var(--line);
}

.dot {
  flex: none;
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.dot.waiting {
  background: var(--status-waiting);
  box-shadow: inset 0 0 0 1.5px var(--status-waiting);
}

.dot.running {
  background: var(--status-running);
  box-shadow: inset 0 0 0 1.5px var(--status-running);
}

.dot.queued {
  background: transparent;
  box-shadow: inset 0 0 0 1.5px var(--ink-muted);
}

.row-text {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.line1 {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.row-title {
  font-size: var(--text-14);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.line2 {
  font-size: var(--text-sm);
  color: var(--ink-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.elapsed {
  flex: none;
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.open-btn {
  flex: none;
  cursor: pointer;
  padding: 5px 12px;
  border-radius: var(--radius-7);
  border: 1px solid var(--line-strong);
  background: transparent;
  color: var(--ink-primary);
  font-size: var(--text-sm);
  font-weight: 500;
}

.open-btn.waiting {
  border-color: var(--status-waiting);
  background: var(--status-waiting);
  color: var(--ink-inverse);
}

.empty {
  padding: 14px 18px;
  border-top: 1px solid var(--line);
  font-size: var(--text-md);
  color: var(--ink-muted);
}

.error-banner {
  margin-bottom: var(--space-4);
  color: var(--status-failed);
  font-size: var(--text-md);
}

.composer {
  flex: none;
  margin: 0 40px 20px;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding: var(--space-4);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
}

.composer-pills {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.pill {
  padding: var(--space-1) var(--space-2);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--ink-secondary);
  cursor: pointer;
  font-size: var(--text-xs);
}

.pill.active {
  border-color: var(--ink-primary);
  color: var(--ink-primary);
}

.composer-row {
  display: flex;
  gap: var(--space-2);
}

.composer-input {
  flex: 1;
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font-size: var(--text-sm);
}

.submit-btn {
  padding: var(--space-2) var(--space-4);
  border: 1px solid var(--ink-primary);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  cursor: pointer;
  font-size: var(--text-sm);
}
</style>
