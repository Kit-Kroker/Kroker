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
import { resolveOpenEnum } from '../../shared/openEnum'

type RunCard = components['schemas']['RunCard']
type RunCounters = components['schemas']['RunCounters']
type BoardColumnId = 'swarms' | 'triage' | 'planning' | 'building' | 'reviewing' | 'closed'
type StatusFilter = 'all' | 'needs_me' | 'in_progress' | 'closed'

const BOARD_COLUMNS: ReadonlyArray<{ id: BoardColumnId; label: string }> = [
  { id: 'swarms', label: 'Swarms' },
  { id: 'triage', label: 'Triage' },
  { id: 'planning', label: 'Planning' },
  { id: 'building', label: 'Building' },
  { id: 'reviewing', label: 'Reviewing' },
  { id: 'closed', label: 'Closed' },
]

const OUTCOME_LABELS: Readonly<Record<string, string>> = {
  running: 'running',
  queued: 'queued',
  completed: 'completed',
  failed: 'failed',
  rejected: 'rejected',
  escalated: 'escalated',
}

const SOURCE_LABELS: Readonly<Record<string, string>> = {
  console: 'Console',
  chat: 'Chat',
  cli: 'CLI',
  linear: 'Linear',
  github: 'GitHub',
  slack: 'Slack',
  sentry: 'Sentry',
  agent: 'Agent',
  benchmark: 'Benchmark',
  automation: 'Automation',
}

const CLOSED_OUTCOMES = new Set(['completed', 'failed', 'rejected', 'escalated'])

const auth = useAuthStore()
const shell = useShellStore()
const ui = useUiStore()
const router = useRouter()

const runs = ref<RunCard[]>([])
const counters = ref<RunCounters | null>(null)
const loading = ref(false)
const loadError = ref<string | null>(null)

const modeFilter = ref<'all' | 'chain' | 'swarm'>('all')
const statusFilter = ref<StatusFilter>('all')
const sourceFilter = ref<string>('all')
const viewMode = ref<'board' | 'table'>('board')

function formatCost(costUsd: number | null): string {
  if (costUsd === null) return 'unpriced'
  return `$${costUsd.toFixed(2)}`
}

function formatElapsed(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)}s`
  const mins = Math.floor(seconds / 60)
  if (mins < 60) return `${mins}m`
  const hours = Math.floor(mins / 60)
  return `${hours}h ${mins % 60}m`
}

function sourceLabel(source: string): string {
  return resolveOpenEnum(source, SOURCE_LABELS).label
}

function outcomeLabel(outcome: string): string {
  return resolveOpenEnum(outcome, OUTCOME_LABELS).label
}

function columnForRun(run: RunCard): BoardColumnId {
  if (CLOSED_OUTCOMES.has(run.outcome)) return 'closed'
  if (run.mode === 'swarm') return 'swarms'
  const stage = (run.where[0] ?? '').toLowerCase()
  if (
    stage.includes('review') ||
    stage.includes('qa') ||
    stage.includes('merge') ||
    stage.includes('deploy')
  ) {
    return 'reviewing'
  }
  if (stage.includes('code') || stage.includes('build')) {
    return 'building'
  }
  if (
    stage.includes('clarify') ||
    stage.includes('research') ||
    stage.includes('arch') ||
    stage.includes('plan')
  ) {
    return 'planning'
  }
  return 'triage'
}

const sourceOptions = computed(() => {
  const bySource = counters.value?.by_source ?? {}
  return Object.entries(bySource)
    .filter(([, count]) => typeof count === 'number' && count > 0)
    .map(([key, count]) => ({
      id: key,
      label: sourceLabel(key),
      count: count as number,
    }))
})

const boardColumns = computed(() => {
  const countMap = new Map((counters.value?.board ?? []).map((entry) => [entry.column, entry]))
  return BOARD_COLUMNS.map((col) => {
    const colRuns = runs.value.filter((run) => columnForRun(run) === col.id)
    const meta = countMap.get(col.id)
    return {
      id: col.id,
      label: col.label,
      count: meta?.count ?? colRuns.length,
      needYou: meta?.need_you ?? colRuns.filter((r) => r.needs_me).length,
      items: colRuns,
    }
  })
})

function openRun(run: RunCard): void {
  if (run.mode === 'swarm' || run.graph_sha) {
    void router.push(`/runs/${run.id}`)
    return
  }
  void router.push('/chat')
}

async function loadWork(): Promise<void> {
  loading.value = true
  loadError.value = null
  const project = auth.selectedProjectId ?? undefined
  const query: Record<string, unknown> = {}
  if (project) query.project = project
  if (modeFilter.value !== 'all') query.mode = modeFilter.value
  if (sourceFilter.value !== 'all') query.source = sourceFilter.value
  if (statusFilter.value === 'needs_me') query.needs_me = true
  else if (statusFilter.value === 'in_progress') query.outcome = 'running'
  else if (statusFilter.value === 'closed') query.outcome = 'completed'

  try {
    const [countersRes, runsRes] = await Promise.all([
      controlPlane.GET('/runs/counters', {
        params: { query: project ? { project } : {} },
      }),
      controlPlane.GET('/runs', {
        params: { query },
      }),
    ])

    if (!countersRes.response.ok || !runsRes.response.ok) {
      loadError.value = 'Could not load Work.'
    }
    if (countersRes.response.ok && countersRes.data) {
      counters.value = countersRes.data
    }
    if (runsRes.response.ok && runsRes.data) {
      runs.value = runsRes.data.items
    }
  } catch {
    loadError.value = 'Could not load Work.'
  } finally {
    loading.value = false
  }
}

watch(
  () => [
    auth.selectedProjectId,
    shell.workVersion,
    modeFilter.value,
    statusFilter.value,
    sourceFilter.value,
  ],
  () => {
    void loadWork()
  },
)

onMounted(() => {
  void loadWork()
})
</script>

<template>
  <section class="p7-work" data-testid="p7-work-view">
    <header class="work-header">
      <div>
        <h1 class="heading">Work</h1>
        <p class="subtitle">Every chain and swarm run with its provenance.</p>
      </div>
      <div class="header-actions">
        <div class="segmented" role="group" aria-label="View mode">
          <button
            type="button"
            class="seg-btn"
            :class="{ active: viewMode === 'board' }"
            data-testid="work-view-board"
            @click="viewMode = 'board'"
          >
            Board
          </button>
          <button
            type="button"
            class="seg-btn"
            :class="{ active: viewMode === 'table' }"
            data-testid="work-view-table"
            @click="viewMode = 'table'"
          >
            Table
          </button>
        </div>

        <button
          v-if="auth.canStartWork"
          type="button"
          class="primary-btn"
          data-testid="work-new-btn"
          @click="ui.openNewWork({ mode: 'chain' })"
        >
          New work item
        </button>
      </div>
    </header>

    <div class="filters" data-testid="work-filters">
      <div class="filter-group">
        <button
          type="button"
          class="filter-pill"
          :class="{ active: modeFilter === 'all' }"
          data-testid="work-mode-all"
          @click="modeFilter = 'all'"
        >
          All modes ({{ counters?.all ?? runs.length }})
        </button>
        <button
          type="button"
          class="filter-pill"
          :class="{ active: modeFilter === 'chain' }"
          data-testid="work-mode-chain"
          @click="modeFilter = 'chain'"
        >
          Chain ({{ counters?.by_mode.chain ?? 0 }})
        </button>
        <button
          type="button"
          class="filter-pill"
          :class="{ active: modeFilter === 'swarm' }"
          data-testid="work-mode-swarm"
          @click="modeFilter = 'swarm'"
        >
          Swarm ({{ counters?.by_mode.swarm ?? 0 }})
        </button>
      </div>

      <div class="filter-group">
        <button
          type="button"
          class="filter-pill"
          :class="{ active: statusFilter === 'all' }"
          data-testid="work-status-all"
          @click="statusFilter = 'all'"
        >
          All ({{ counters?.all ?? runs.length }})
        </button>
        <button
          type="button"
          class="filter-pill"
          :class="{ active: statusFilter === 'needs_me' }"
          data-testid="work-status-needs-me"
          @click="statusFilter = 'needs_me'"
        >
          Needs you ({{ counters?.needs_me ?? 0 }})
        </button>
        <button
          type="button"
          class="filter-pill"
          :class="{ active: statusFilter === 'in_progress' }"
          data-testid="work-status-in-progress"
          @click="statusFilter = 'in_progress'"
        >
          In progress ({{ counters?.in_progress ?? 0 }})
        </button>
        <button
          type="button"
          class="filter-pill"
          :class="{ active: statusFilter === 'closed' }"
          data-testid="work-status-closed"
          @click="statusFilter = 'closed'"
        >
          Closed ({{ counters?.closed ?? 0 }})
        </button>
      </div>

      <select
        v-model="sourceFilter"
        class="source-select"
        aria-label="Filter by source"
        data-testid="work-source-filter"
      >
        <option value="all">All sources</option>
        <option v-for="src in sourceOptions" :key="src.id" :value="src.id">
          {{ src.label }} ({{ src.count }})
        </option>
      </select>
    </div>

    <div v-if="loadError" class="error-banner" data-testid="work-load-error">{{ loadError }}</div>

    <div v-else-if="viewMode === 'board'" class="board-grid" data-testid="work-board">
      <section
        v-for="col in boardColumns"
        :key="col.id"
        class="board-column"
        :data-testid="`work-col-${col.id}`"
      >
        <header class="col-header">
          <span class="col-title">{{ col.label }} ({{ col.count }})</span>
          <span v-if="col.needYou > 0" class="need-you-badge">◉ {{ col.needYou }} need you</span>
        </header>

        <div class="col-cards">
          <article
            v-for="run in col.items"
            :key="run.id"
            class="run-card"
            :class="{ 'needs-me': run.needs_me }"
            :data-testid="`work-card-${run.id}`"
          >
            <div class="card-top">
              <ModeChip :mode="run.mode" />
              <span class="source-tag">
                {{ sourceLabel(run.source) }}
                <template v-if="run.external_reference"> · {{ run.external_reference }}</template>
              </span>
            </div>

            <div class="card-id">
              {{ run.id }}
              <span v-if="run.rerun_of" class="rerun">re-run of {{ run.rerun_of }}</span>
            </div>
            <div class="card-title">{{ decodeClassB(run.title) }}</div>

            <div v-if="run.mode === 'swarm'" class="card-meta">
              criteria {{ run.criteria_verified }}/{{ run.criteria_total }} ·
              {{ run.agents_active }} agents · claims {{ run.claims_used }}/{{ run.claims_max }}
            </div>

            <div class="card-meta">
              {{ outcomeLabel(run.outcome) }}
              <template v-if="run.where.length > 0"> · {{ run.where.join(', ') }}</template>
            </div>

            <div v-if="run.waiting_on" class="waiting-line">Waiting on {{ run.waiting_on }}</div>

            <footer class="card-footer">
              <span
                >{{ run.started_by.display_name ?? run.started_by.id }} ·
                {{ formatCost(run.cost_usd) }} · {{ formatElapsed(run.elapsed_s) }}</span
              >
              <button
                type="button"
                class="open-btn"
                :data-testid="`work-open-${run.id}`"
                @click="openRun(run)"
              >
                {{ run.mode === 'swarm' ? 'Open swarm' : 'Open' }}
              </button>
            </footer>
          </article>
        </div>
      </section>
    </div>

    <div v-else class="table-wrap" data-testid="work-table">
      <table class="work-table">
        <thead>
          <tr>
            <th>Run</th>
            <th>Work item</th>
            <th>Graph</th>
            <th>Arm</th>
            <th>Outcome</th>
            <th>Where / reason</th>
            <th>Cost</th>
            <th>Elapsed</th>
            <th>Open</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="run in runs" :key="run.id" :data-testid="`work-row-${run.id}`">
            <td class="mono">
              <ModeChip :mode="run.mode" />
              <span>{{ run.id }}</span>
            </td>
            <td>{{ decodeClassB(run.title) }}</td>
            <td>{{ run.graph_name ?? '—' }}</td>
            <td>{{ run.started_by.display_name ?? run.started_by.id }}</td>
            <td>{{ outcomeLabel(run.outcome) }}</td>
            <td>{{ run.where.join(', ') || '—' }}</td>
            <td>{{ formatCost(run.cost_usd) }}</td>
            <td>{{ formatElapsed(run.elapsed_s) }}</td>
            <td>
              <button type="button" class="open-btn" @click="openRun(run)">Open</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<style scoped>
.p7-work {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  padding: var(--space-5);
  color: var(--ink-primary);
}

.work-header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--space-3);
  flex-wrap: wrap;
}

.heading {
  margin: 0;
  font-size: var(--text-xl);
}

.subtitle {
  margin: var(--space-1) 0 0;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.header-actions,
.filters,
.filter-group {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.segmented {
  display: inline-flex;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  padding: 2px;
  background: var(--ground-raised);
}

.seg-btn,
.filter-pill {
  padding: var(--space-1) var(--space-2);
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-secondary);
  cursor: pointer;
  font-size: var(--text-xs);
}

.filter-pill {
  border-color: var(--line-strong);
  background: var(--ground-raised);
}

.seg-btn.active,
.filter-pill.active {
  border-color: var(--accent-primary);
  color: var(--ink-primary);
}

.primary-btn {
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--accent-primary);
  border-radius: var(--radius-sm);
  background: var(--ground-raised);
  color: var(--accent-primary);
  cursor: pointer;
  font-size: var(--text-sm);
}

.source-select {
  padding: var(--space-1) var(--space-2);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: var(--ground-raised);
  color: var(--ink-primary);
  font-size: var(--text-xs);
}

.board-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(210px, 1fr));
  gap: var(--space-3);
  overflow-x: auto;
}

.board-column {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding: var(--space-3);
  border: 1px solid var(--line-subtle);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  min-height: 240px;
}

.col-header {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: var(--text-xs);
}

.col-title {
  font-weight: 600;
}

.need-you-badge {
  color: var(--accent-primary);
}

.col-cards {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.run-card {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  padding: var(--space-2);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
}

.run-card.needs-me {
  border-color: var(--accent-primary);
}

.card-top,
.card-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-1);
  flex-wrap: wrap;
}

.source-tag,
.card-id,
.card-meta,
.card-footer {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.card-id,
.mono {
  font-family: var(--font-mono);
}

.card-title {
  font-size: var(--text-sm);
  font-weight: 500;
}

.waiting-line {
  font-size: var(--text-xs);
  color: var(--accent-primary);
}

.open-btn {
  padding: 0;
  border: none;
  background: transparent;
  color: var(--accent-primary);
  cursor: pointer;
  font-size: var(--text-xs);
}

.table-wrap {
  overflow-x: auto;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
}

.work-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-xs);
}

.work-table th,
.work-table td {
  padding: var(--space-2) var(--space-3);
  border-bottom: 1px solid var(--line-subtle);
  text-align: left;
}

.error-banner {
  color: var(--status-failed);
  font-size: var(--text-sm);
}
</style>
