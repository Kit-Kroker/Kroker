<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Kanban, ModeChip, SegmentedControl } from '@kroker/ui'
import type { KanbanColumn, SegmentOption } from '@kroker/ui'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import { decodeClassB } from '../../shared/classB'
import { elapsedLabel } from '../../shared/elapsed'
import WorkCard from './WorkCard.vue'
import {
  columnForRun,
  costLabel,
  isWaiting,
  outcomeLabel,
  sourceLabel,
  type BoardColumnId,
} from './workCopy'

// T1701 (v14 §4.1; P:1755-1809): the Work board. Every work item the
// factory holds, in the stage it has reached, the ones that wait on a
// person outlined. Every filter goes to the server (FR-WRK-008), and the
// counts are the server's for the whole project: the counters take no
// filter, and the prototype counts its pills over every item too.

type RunCard = components['schemas']['RunCard']
type RunCounters = components['schemas']['RunCounters']
type StatusFilter = 'all' | 'needs_me' | 'in_progress' | 'closed'
type ModeFilter = 'all' | 'chain' | 'swarm'
type ViewMode = 'board' | 'table'

// The six columns and the stages each stands for.
const BOARD_COLUMNS: ReadonlyArray<{ id: BoardColumnId; title: string; stages: string }> = [
  { id: 'swarms', title: 'Swarms', stages: 'goal · claims · evidence' },
  { id: 'triage', title: 'Triage', stages: 'queued · intake · context' },
  { id: 'planning', title: 'Planning', stages: 'research · clarify · architecture · planning' },
  { id: 'building', title: 'Building', stages: 'code' },
  { id: 'reviewing', title: 'Reviewing', stages: 'analyze · quality_gate · deploy' },
  { id: 'closed', title: 'Closed', stages: 'completed · rejected · failed · escalated' },
]

// Each pill keeps the hook it has always carried.
const STATUS_FILTERS: ReadonlyArray<{ id: StatusFilter; label: string; hook: string }> = [
  { id: 'all', label: 'All', hook: 'work-status-all' },
  { id: 'needs_me', label: 'Needs you', hook: 'work-status-needs-me' },
  { id: 'in_progress', label: 'In progress', hook: 'work-status-in-progress' },
  { id: 'closed', label: 'Closed', hook: 'work-status-closed' },
]

const auth = useAuthStore()
const shell = useShellStore()
const ui = useUiStore()
const router = useRouter()

const runs = ref<RunCard[]>([])
const counters = ref<RunCounters | null>(null)
const loading = ref(false)
const loadError = ref<string | null>(null)
const modeFilter = ref<ModeFilter>('all')
const statusFilter = ref<StatusFilter>('all')
const sourceFilter = ref('all')
const viewMode = ref<ViewMode>('board')

const modeOptions: SegmentOption[] = [
  { value: 'all', label: 'All modes' },
  { value: 'chain', label: 'Chain' },
  { value: 'swarm', label: 'Swarm' },
]
const viewOptions: SegmentOption[] = [
  { value: 'board', label: 'Board' },
  { value: 'table', label: 'Table' },
]

function onMode(value: string): void {
  if (value === 'all' || value === 'chain' || value === 'swarm') modeFilter.value = value
}

function onView(value: string): void {
  if (value === 'board' || value === 'table') viewMode.value = value
}

// The pills read the server's counters for the project, whatever the
// filters: the counters take none, and the prototype counts its pills
// over every item too (P:4441).
function pillCount(id: StatusFilter): number {
  const counted = counters.value?.[id]
  if (counted !== undefined) return counted
  return id === 'all' ? runs.value.length : 0
}

const statusOptions = computed(() =>
  STATUS_FILTERS.map((filter) => ({ ...filter, count: pillCount(filter.id) })),
)

// Each source the project holds, as the counters count it (FR-WRK-003).
const sourceOptions = computed(() =>
  Object.entries(counters.value?.by_source ?? {})
    .filter(([, count]) => typeof count === 'number' && count > 0)
    .map(([id, count]) => ({ id, label: sourceLabel(id), count: count as number })),
)

const runOf = computed(() => new Map(runs.value.map((run) => [run.id, run])))

const boardCounters = computed(
  () => new Map((counters.value?.board ?? []).map((entry) => [entry.column, entry])),
)

// A column lists the items that wait on a person first. Its count and its
// need-you are the server's for that column, falling back to the items
// loaded when the counters carry no entry for it.
const columns = computed<KanbanColumn[]>(() =>
  BOARD_COLUMNS.map((column) => {
    const items = runs.value
      .filter((run) => columnForRun(run) === column.id)
      .sort((a, b) => Number(isWaiting(b)) - Number(isWaiting(a)))
    const meta = boardCounters.value.get(column.id)
    return {
      id: column.id,
      title: column.title,
      status: column.id,
      count: meta?.count ?? items.length,
      cards: items.map((run) => ({
        id: run.id,
        waiting: isWaiting(run),
        hook: `work-card-${run.id}`,
      })),
      stages: column.stages,
      needYou: meta?.need_you ?? items.filter((run) => run.needs_me).length,
      emptyText: statusFilter.value === 'all' ? 'Nothing here' : 'Nothing matches the filter',
      hook: `work-col-${column.id}`,
    }
  }),
)

function openRun(run: RunCard): void {
  if (run.mode === 'swarm' || run.graph_sha) {
    void router.push(`/runs/${run.id}`)
    return
  }
  void router.push('/chat')
}

function openById(runId: string): void {
  const run = runs.value.find((r) => r.id === runId)
  if (run) openRun(run)
}

// Every filter goes to the server (FR-WRK-008). The list takes one outcome,
// so In progress asks for running and Closed for completed, as before.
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
      controlPlane.GET('/runs', { params: { query } }),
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
      <div class="work-heading">
        <h1 class="work-title" data-testid="work-title">Work</h1>
        <p class="work-subtitle" data-testid="work-subtitle">
          Every work item the factory holds, in the stage it has reached. Items that wait on a
          person are outlined.
        </p>
      </div>
      <!-- the controls travel together: a row that cannot hold them drops
           them, right-aligned, under the heading instead of crushing them -->
      <div class="work-controls">
        <SegmentedControl
          class="work-mode"
          :options="modeOptions"
          :model-value="modeFilter"
          label="Mode filter"
          @update:model-value="onMode"
        />
        <div class="status-pills">
          <button
            v-for="status in statusOptions"
            :key="status.id"
            type="button"
            class="status-pill"
            :class="{
              'is-active': statusFilter === status.id,
              'is-waiting': status.id === 'needs_me' && status.count > 0,
            }"
            :aria-pressed="statusFilter === status.id"
            :data-testid="status.hook"
            @click="statusFilter = status.id"
          >
            {{ status.label }}<span class="count">{{ status.count }}</span>
          </button>
        </div>
        <!-- FR-WRK-003: the source filter is an addition to v14 section 4.1 -->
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
        <SegmentedControl
          class="work-view"
          :options="viewOptions"
          :model-value="viewMode"
          label="View"
          @update:model-value="onView"
        />
        <button
          v-if="auth.canStartWork"
          type="button"
          class="new-work"
          data-testid="work-new-btn"
          @click="ui.openNewWork({ mode: 'chain' })"
        >
          New work item
        </button>
      </div>
    </header>

    <div v-if="loadError" class="error-banner" data-testid="work-load-error">{{ loadError }}</div>

    <div v-else-if="viewMode === 'board'" class="work-board" data-testid="work-board">
      <!-- six usable columns: a main area too narrow for them scrolls the
           board inside itself, never the page -->
      <Kanban :columns="columns" min-column="240px">
        <template #card="{ card }">
          <WorkCard v-if="runOf.get(card.id)" :run="runOf.get(card.id)!" @open="openById" />
        </template>
      </Kanban>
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
            <td>{{ costLabel(run.cost_usd) }}</td>
            <td>{{ elapsedLabel(run.elapsed_s) }}</td>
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
  padding: 28px 36px 40px;
  color: var(--ink-primary);
}

.work-header {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 14px;
  margin-bottom: 20px;
}

/* the heading takes what the controls leave, and is never squeezed below
   this before the controls drop to a row of their own */
.work-heading {
  flex: 1 1 360px;
  min-width: 0;
}

/* the controls live at the right, on whichever row they land */
.work-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 10px 14px;
  margin-left: auto;
}

/* below about 1600px of main area the board scrolls inside itself, never
   the page; the bar it gets is the base style's (tokens/base.css) */
.work-board {
  overflow-x: auto;
}

.work-title {
  margin: 0;
  font-size: var(--text-24);
  font-weight: 600;
}

.work-subtitle {
  margin: 6px 0 0;
  font-size: var(--text-13-5);
  color: var(--ink-secondary);
  /* when it must wrap, into two even lines rather than an orphan word */
  text-wrap: balance;
}

.status-pills {
  display: flex;
  gap: 6px;
}

.status-pill {
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 6px 12px;
  border-radius: var(--radius-16);
  border: 1px solid var(--line);
  background: transparent;
  color: var(--ink-secondary);
  font-family: inherit;
  font-size: var(--text-md);
  font-weight: 500;
}

.status-pill .count {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}

.status-pill.is-active {
  background: var(--ground-raised);
  border-color: var(--line-strong);
  color: var(--ink-primary);
}

/* a count that needs the person outweighs the active look */
.status-pill.is-waiting {
  color: var(--status-waiting);
}

/* the source filter reads as one more filter chip (FR-WRK-003) */
.source-select {
  padding: 6px 12px;
  border-radius: var(--radius-16);
  border: 1px solid var(--line);
  background: transparent;
  color: var(--ink-secondary);
  font-family: inherit;
  font-size: var(--text-md);
  font-weight: 500;
}

.new-work {
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--ink-primary);
  border-radius: var(--radius-sm);
  background: var(--ground-raised);
  color: var(--ink-primary);
  cursor: pointer;
  font-family: inherit;
  font-size: var(--text-sm);
}

.open-btn {
  padding: 0;
  border: none;
  background: transparent;
  color: var(--ink-primary);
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
  border-bottom: 1px solid var(--line);
  text-align: left;
}

.mono {
  font-family: var(--font-mono);
}

.error-banner {
  color: var(--status-failed);
  font-size: var(--text-sm);
}
</style>
