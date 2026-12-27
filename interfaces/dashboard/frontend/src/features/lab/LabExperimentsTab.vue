<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, onMounted, ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import ExperimentDetail from './ExperimentDetail.vue'
import {
  cost,
  duration,
  gapHigh,
  gapText,
  hiddenText,
  score,
  splitChange,
  stageCounts,
  statusTone,
  type ExperimentSummary,
  type Finalist,
  type Status,
} from './lab.adapter'

const props = defineProps<{
  experiments: ExperimentSummary[]
  finalists: Finalist[]
  viewingAsAgent: boolean
  loadFailed: boolean
  /** An experiment another tab asked to see. */
  open?: string | null
}>()

const COLUMNS = [
  'Exp.',
  'Change',
  'Island',
  'Parent',
  'Status',
  'Valid.',
  'Hidden',
  'Gap',
  'Cost/case',
  'Time',
  'Flags',
]

const filter = ref<Status | 'all'>('all')
const selectedId = ref<string | null>(props.open ?? null)
const people = ref(new Map<string, string>())

const stages = computed(() => stageCounts(props.experiments))
const rows = computed(() =>
  props.experiments
    .filter((e) => filter.value === 'all' || e.status === filter.value)
    .map((e) => ({
      ...e,
      ...splitChange(e.change, e.id),
      parentShort: parentShort(e.parent),
    })),
)

function parentShort(id: string | null | undefined): string {
  if (!id) return 'root'
  const parent = props.experiments.find((e) => e.id === id)
  return parent ? splitChange(parent.change, parent.id).short : id
}

watch(
  () => props.experiments,
  (list) => {
    if (!list.some((e) => e.id === selectedId.value)) selectedId.value = list[0]?.id ?? null
  },
  { immediate: true },
)

onMounted(async () => {
  try {
    const { data } = await controlPlane.GET('/people')
    if (data) people.value = new Map(data.items.map((p) => [p.id, p.display_name]))
  } catch {
    // The lifecycle then names writers by their ids.
  }
})
</script>

<template>
  <div class="experiments" data-testid="lab-experiments-tab">
    <div class="list">
      <StateNote kind="error" v-if="loadFailed" data-testid="lab-experiments-error">
        Could not load experiments
      </StateNote>
      <StateNote
        kind="empty"
        v-else-if="experiments.length === 0"
        data-testid="lab-experiments-empty"
      >
        No experiments yet.
      </StateNote>
      <template v-else>
        <div class="filters">
          <button
            type="button"
            class="chip"
            :aria-pressed="filter === 'all'"
            data-testid="lab-filter-all"
            @click="filter = 'all'"
          >
            All <span class="mono" data-testid="lab-filter-count">{{ experiments.length }}</span>
          </button>
          <button
            v-for="stage in stages"
            :key="stage.status"
            type="button"
            class="chip"
            :aria-pressed="filter === stage.status"
            :data-testid="`lab-filter-${stage.status}`"
            @click="filter = stage.status"
          >
            {{ stage.status }}
            <span class="mono" data-testid="lab-filter-count">{{ stage.count }}</span>
          </button>
        </div>

        <table class="registry" role="table" data-testid="lab-experiments-table">
          <thead role="rowgroup">
            <tr class="cells head" role="row">
              <th v-for="name in COLUMNS" :key="name" role="columnheader" scope="col">
                <span :class="{ 'visually-hidden': name === 'Flags' }">{{ name }}</span>
              </th>
            </tr>
          </thead>
          <tbody role="rowgroup">
            <tr
              v-for="row in rows"
              :key="row.id"
              class="cells row"
              role="row"
              :class="{ 'is-selected': row.id === selectedId }"
              :aria-current="row.id === selectedId ? 'true' : undefined"
              :data-testid="`lab-exp-row-${row.id}`"
              @click="selectedId = row.id"
            >
              <td role="cell">
                <button type="button" class="pick mono" :aria-label="`${row.short} ${row.title}`">
                  {{ row.short }}
                </button>
              </td>
              <td role="cell" class="title" :title="row.title">{{ row.title }}</td>
              <td role="cell" class="soft">{{ row.island }}</td>
              <td role="cell" class="mono faint">{{ row.parentShort }}</td>
              <td role="cell" class="status" :class="`tone-${statusTone(row.status)}`">
                ● {{ row.status }}
              </td>
              <td role="cell" class="mono">{{ score(row.validation) }}</td>
              <td role="cell" class="mono" :data-testid="`lab-hidden-${row.id}`">
                {{ hiddenText(row.hidden, viewingAsAgent) }}
              </td>
              <td
                role="cell"
                class="mono"
                :class="{ 'is-high-gap': gapHigh(row.gap, viewingAsAgent) }"
                :data-testid="`lab-gap-${row.id}`"
              >
                {{ gapText(row.gap, viewingAsAgent) }}
              </td>
              <td role="cell" class="mono soft small">{{ cost(row.cost) }}</td>
              <td role="cell" class="mono soft small">{{ duration(row.latency_ms) }}</td>
              <td role="cell" class="flags">
                <template v-if="row.flag_count > 0">⚑ {{ row.flag_count }}</template>
              </td>
            </tr>
          </tbody>
        </table>

        <p class="note" data-testid="lab-gap-note">
          Gap = validation − hidden. A large gap means the change fits the open cases, not the work;
          such an experiment is flagged and cannot become a parent.
        </p>
      </template>
    </div>

    <ExperimentDetail
      v-if="selectedId"
      :id="selectedId"
      :experiments="experiments"
      :finalists="finalists"
      :people="people"
      :viewing-as-agent="viewingAsAgent"
    />
  </div>
</template>

<style scoped>
.experiments {
  flex: 1;
  min-height: 0;
  display: flex;
}

.list {
  flex: 1;
  min-width: 0;
  overflow: auto;
  padding: 14px 24px 24px 36px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.chip {
  display: flex;
  gap: 6px;
  padding: 4px 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius-14);
  background: none;
  color: var(--ink-secondary);
  font: inherit;
  font-size: var(--text-xs);
  cursor: pointer;
}

.chip[aria-pressed='true'] {
  background: var(--ground-raised);
  color: var(--ink-primary);
}

/* The change column keeps a readable width; a narrow screen scrolls the list. */
.registry {
  display: block;
  min-width: 850px;
}

.registry thead,
.registry tbody {
  display: flex;
  flex-direction: column;
}

.registry tbody {
  gap: 10px;
}

.cells {
  display: grid;
  grid-template-columns: 62px minmax(140px, 1fr) 78px 62px 82px 54px 54px 50px 64px 50px 34px;
  gap: 10px;
  align-items: center;
}

.cells > * {
  min-width: 0;
  padding: 0;
  text-align: left;
}

.head {
  padding: 0 12px 8px;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.head th {
  font-weight: 400;
}

.row {
  padding: 9px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  font-size: var(--text-sm);
  cursor: pointer;
}

.row.is-selected {
  background: var(--ground-raised);
}

.row:focus-within {
  border-color: var(--ink-secondary);
}

.pick {
  padding: 0;
  border: none;
  background: none;
  color: var(--ink-primary);
  font-weight: 600;
  cursor: pointer;
}

.title {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.soft {
  color: var(--ink-secondary);
}

.faint {
  color: var(--ink-muted);
  font-size: var(--text-xs);
}

.small,
.status,
.flags {
  font-size: var(--text-xs);
}

.flags,
.is-high-gap,
.tone-failed {
  color: var(--status-failed);
}

.tone-done {
  color: var(--status-done);
}

.tone-waiting {
  color: var(--status-waiting);
}

.tone-running {
  color: var(--status-running);
}

.tone-muted {
  color: var(--ink-muted);
}

.tone-plain {
  color: var(--ink-secondary);
}

.mono {
  font-family: var(--font-mono);
}

.note {
  margin: 0;
  font-size: var(--text-xs);
  line-height: 1.5;
}

.note {
  color: var(--ink-muted);
}

.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
}
</style>
