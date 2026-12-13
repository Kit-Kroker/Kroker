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

const greetingName = computed(() => auth.principal?.display_name ?? auth.principal?.id ?? 'there')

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
    const [decRes, runRes] = await Promise.all([
      controlPlane.GET('/decisions', {
        params: { query: { tab: 'for_me', limit: 5, ...(project ? { project } : {}) } },
      }),
      controlPlane.GET('/runs', {
        params: { query: { outcome: 'running', limit: 5, ...(project ? { project } : {}) } },
      }),
    ])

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

function openRun(run: RunCard): void {
  if (run.mode === 'swarm' || run.graph_sha) {
    void router.push(`/runs/${run.id}`)
    return
  }
  void router.push('/chat')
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
    <header class="home-header">
      <h1 class="heading" data-testid="home-greeting">Hello, {{ greetingName }}</h1>
      <p class="promise" data-testid="home-promise">
        Working in {{ scopeProjectName }}. Nothing starts until you confirm.
      </p>
    </header>

    <div v-if="loadError" class="error-banner" data-testid="home-load-error">{{ loadError }}</div>

    <div class="home-grid">
      <section class="panel" data-testid="home-waiting-section">
        <header class="panel-header">
          <h2>Waiting on you</h2>
          <router-link to="/inbox" class="panel-link" data-testid="home-inbox-link">
            Inbox →
          </router-link>
        </header>

        <p
          v-if="!loading && waitingDecisions.length === 0"
          class="empty"
          data-testid="home-waiting-empty"
        >
          Nothing needs you. The factory is working on its own.
        </p>

        <ul v-else class="row-list">
          <li v-for="decision in waitingDecisions" :key="decision.id" class="row-card">
            <div class="row-meta">
              <span class="kind-pill">{{ decision.label }}</span>
              <span class="muted">{{ decision.project.name }}</span>
            </div>
            <div class="row-title">{{ decodeClassB(decision.title) }}</div>
            <div class="row-actions">
              <router-link to="/inbox" class="open-link">Open →</router-link>
            </div>
          </li>
        </ul>
      </section>

      <section class="panel" data-testid="home-progress-section">
        <header class="panel-header">
          <h2>In progress</h2>
          <router-link to="/work" class="panel-link" data-testid="home-work-link">
            All work →
          </router-link>
        </header>

        <p
          v-if="!loading && activeRuns.length === 0"
          class="empty"
          data-testid="home-progress-empty"
        >
          Nothing running.
        </p>

        <ul v-else class="row-list">
          <li v-for="run in activeRuns" :key="run.id" class="row-card">
            <div class="row-meta">
              <ModeChip :mode="run.mode" />
              <span class="muted">{{ run.project.name }} · {{ run.id }}</span>
            </div>
            <div class="row-title">{{ decodeClassB(run.title) }}</div>
            <div v-if="run.mode === 'swarm'" class="swarm-summary" data-testid="home-swarm-summary">
              criteria {{ run.criteria_verified }}/{{ run.criteria_total }} ·
              {{ run.agents_active }} agents · claims {{ run.claims_used }}/{{ run.claims_max }}
            </div>
            <div class="row-actions">
              <button
                type="button"
                class="open-btn"
                :data-testid="`home-open-run-${run.id}`"
                @click="openRun(run)"
              >
                Open →
              </button>
            </div>
          </li>
        </ul>
      </section>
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
.p7-home {
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
  padding: var(--space-5);
  color: var(--ink-primary);
}

.home-header {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.heading {
  margin: 0;
  font-size: var(--text-xl);
}

.promise {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.home-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: var(--space-4);
}

.panel {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding: var(--space-4);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
}

.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.panel-header h2 {
  margin: 0;
  font-size: var(--text-base);
}

.panel-link,
.open-link {
  font-size: var(--text-xs);
  color: var(--accent-primary);
  text-decoration: none;
}

.row-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.row-card {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  padding: var(--space-3);
  border: 1px solid var(--line-subtle);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
}

.row-meta {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-xs);
}

.kind-pill {
  padding: 1px 6px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}

.muted,
.swarm-summary,
.empty {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.row-title {
  font-size: var(--text-sm);
  font-weight: 500;
}

.row-actions {
  display: flex;
  justify-content: flex-end;
}

.open-btn {
  padding: 0;
  border: none;
  background: transparent;
  color: var(--accent-primary);
  cursor: pointer;
  font-size: var(--text-xs);
}

.composer {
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
  border-color: var(--accent-primary);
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
  border: 1px solid var(--accent-primary);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--accent-primary);
  cursor: pointer;
  font-size: var(--text-sm);
}

.error-banner {
  margin: 0;
  color: var(--status-failed);
  font-size: var(--text-sm);
}
</style>
