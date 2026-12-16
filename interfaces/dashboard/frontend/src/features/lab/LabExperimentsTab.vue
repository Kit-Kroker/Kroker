<script setup lang="ts">
import { computed, ref } from 'vue'
import { TrustZoneFrame } from '@kroker/ui'
import { controlPlane, dataPlane } from '../../api/clients'
import type { operations } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'

type Experiment =
  operations['lab_listExperiments']['responses'][200]['content']['application/json']['items'][number]
type ExperimentDetail =
  operations['lab_getExperiment']['responses'][200]['content']['application/json']

const props = defineProps<{
  experiments: Experiment[]
  viewingAsAgent: boolean
}>()

const auth = useAuthStore()
const ui = useUiStore()

const statusFilter = ref<string>('all')
const selectedDetail = ref<ExperimentDetail | null>(null)
const loadingDetail = ref(false)
const publishingDraft = ref(false)

const statusCounts = computed(() => {
  const counts = new Map<string, number>()
  for (const exp of props.experiments) {
    counts.set(exp.status, (counts.get(exp.status) ?? 0) + 1)
  }
  return Array.from(counts.entries())
})

const filteredExperiments = computed(() => {
  if (statusFilter.value === 'all') return props.experiments
  return props.experiments.filter((e) => e.status === statusFilter.value)
})

function formatHidden(val: number | 'hidden' | null | undefined): string {
  if (props.viewingAsAgent || val === 'hidden' || val === null || val === undefined) return 'hidden'
  return val.toFixed(2)
}

function formatGap(val: number | 'hidden' | null | undefined): string {
  if (props.viewingAsAgent || val === 'hidden' || val === null || val === undefined) return '—'
  return val.toFixed(2)
}

function isGapHigh(val: number | 'hidden' | null | undefined): boolean {
  return !props.viewingAsAgent && typeof val === 'number' && val > 0.08
}

async function openDetail(id: string): Promise<void> {
  loadingDetail.value = true
  try {
    await auth.ensureGatewayToken()
    const { data, response } = await dataPlane.GET('/lab/experiments/{experiment_id}', {
      params: { path: { experiment_id: id } },
    })
    if (response.ok && data) {
      selectedDetail.value = data
    }
  } finally {
    loadingDetail.value = false
  }
}

async function publishAsDraft(experimentId: string): Promise<void> {
  publishingDraft.value = true
  try {
    const { response } = await controlPlane.POST('/lab/experiments/{experiment_id}/draft', {
      params: {
        path: { experiment_id: experimentId },
        header: { 'Idempotency-Key': `labdraft_${experimentId}_${Date.now()}` },
      },
    })
    if (response.ok) {
      ui.toast('Created factory draft from experiment · review in Factory', 'done')
    } else {
      ui.toast('Could not create draft from experiment', 'failed')
    }
  } finally {
    publishingDraft.value = false
  }
}
</script>

<template>
  <div class="lab-experiments" data-testid="lab-experiments-tab">
    <div class="filter-bar">
      <button
        type="button"
        class="filter-chip"
        :class="{ 'is-active': statusFilter === 'all' }"
        @click="statusFilter = 'all'"
      >
        All ({{ experiments.length }})
      </button>
      <button
        v-for="[status, count] in statusCounts"
        :key="status"
        type="button"
        class="filter-chip"
        :class="{ 'is-active': statusFilter === status }"
        :data-testid="`lab-filter-${status}`"
        @click="statusFilter = status"
      >
        {{ status }} ({{ count }})
      </button>
    </div>

    <div class="table-wrap">
      <table class="table" data-testid="lab-experiments-table">
        <thead>
          <tr>
            <th>Exp.</th>
            <th>Change</th>
            <th>Island</th>
            <th>Parent</th>
            <th>Status</th>
            <th>Valid.</th>
            <th>Hidden</th>
            <th>Gap</th>
            <th>Cost/case</th>
            <th>Time</th>
            <th>Flags</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="exp in filteredExperiments"
            :key="exp.id"
            class="exp-row"
            :data-testid="`lab-exp-row-${exp.id}`"
            @click="openDetail(exp.id)"
          >
            <td class="mono">{{ exp.id }}</td>
            <td>{{ exp.change }}</td>
            <td>{{ exp.island }}</td>
            <td class="mono">{{ exp.parent ?? 'root' }}</td>
            <td>
              <span class="chip">{{ exp.status }}</span>
            </td>
            <td class="mono">
              {{
                exp.validation !== undefined && exp.validation !== null
                  ? exp.validation.toFixed(2)
                  : '—'
              }}
            </td>
            <td class="mono" :data-testid="`lab-hidden-${exp.id}`">
              {{ formatHidden(exp.hidden) }}
            </td>
            <td
              class="mono"
              :class="{ 'is-high-gap': isGapHigh(exp.gap) }"
              :data-testid="`lab-gap-${exp.id}`"
            >
              {{ formatGap(exp.gap) }}
            </td>
            <td class="mono">
              {{ exp.cost !== undefined && exp.cost !== null ? `$${exp.cost.toFixed(2)}` : '—' }}
            </td>
            <td class="mono">
              {{
                exp.latency_ms !== undefined && exp.latency_ms !== null
                  ? `${exp.latency_ms}ms`
                  : '—'
              }}
            </td>
            <td class="mono">{{ exp.flag_count }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <section v-if="loadingDetail" class="muted">Loading experiment details…</section>

    <aside v-else-if="selectedDetail" class="detail-panel" data-testid="lab-exp-detail">
      <header class="detail-head">
        <div>
          <h3 class="detail-title">{{ selectedDetail.change }}</h3>
          <span class="mono muted">{{ selectedDetail.id }} · {{ selectedDetail.island }}</span>
        </div>
        <button
          v-if="!viewingAsAgent && auth.canJudge && selectedDetail.status === 'scored'"
          type="button"
          class="btn btn-primary"
          :disabled="publishingDraft"
          data-testid="lab-publish-draft-btn"
          @click="publishAsDraft(selectedDetail.id)"
        >
          Publish as a new version (draft)
        </button>
      </header>

      <p v-if="selectedDetail.hypothesis_ref" class="meta-line">
        Hypothesis:
        <router-link :to="`/brain?doc=${encodeURIComponent(selectedDetail.hypothesis_ref)}`">
          {{ selectedDetail.hypothesis_ref }}
        </router-link>
      </p>

      <TrustZoneFrame zone="system" label="System zone · only Kroker writes">
        <div class="metrics-grid">
          <div>
            <span class="muted">Validation</span>
            <strong class="mono">{{ selectedDetail.validation ?? '—' }}</strong>
          </div>
          <div>
            <span class="muted">Hidden</span>
            <strong class="mono">{{ formatHidden(selectedDetail.hidden) }}</strong>
          </div>
          <div>
            <span class="muted">Gap</span>
            <strong class="mono" :class="{ 'is-high-gap': isGapHigh(selectedDetail.gap) }">
              {{ formatGap(selectedDetail.gap) }}
            </strong>
          </div>
          <div>
            <span class="muted">Eligible as parent</span>
            <strong class="mono">{{
              selectedDetail.eligible_as_parent ? 'yes' : 'not a parent'
            }}</strong>
          </div>
        </div>
      </TrustZoneFrame>

      <div v-if="selectedDetail.transitions?.length" class="transitions-block">
        <h4>Lifecycle</h4>
        <ul class="transitions-list">
          <li v-for="t in selectedDetail.transitions" :key="t.seq" class="mono">
            {{ t.from_state }} → {{ t.to_state }} · by {{ t.writer }} · {{ t.at }}
          </li>
        </ul>
      </div>
    </aside>
  </div>
</template>

<style scoped>
.lab-experiments {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
.filter-chip {
  padding: var(--space-1) var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-canvas);
  color: var(--ink-secondary);
  cursor: pointer;
  font-size: var(--text-xs);
}
.filter-chip.is-active {
  border-color: var(--accent);
  color: var(--ink-primary);
}
.table-wrap {
  background: var(--ground-canvas);
  border: 1px solid var(--line);
  border-radius: var(--radius-md, 8px);
  overflow-x: auto;
}
.table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-xs);
}
.table th,
.table td {
  text-align: left;
  padding: var(--space-2);
  border-bottom: 1px solid var(--line);
}
.exp-row {
  cursor: pointer;
}
.exp-row:hover {
  background: var(--ground-raised);
}
.is-high-gap {
  color: var(--status-failed);
  font-weight: 700;
}
.chip {
  padding: 1px 6px;
  border-radius: var(--radius-sm, 4px);
  border: 1px solid var(--line);
  background: var(--ground-raised);
}
.detail-panel {
  background: var(--ground-canvas);
  border: 1px solid var(--line);
  border-radius: var(--radius-md, 8px);
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.detail-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: var(--space-2);
}
.detail-title {
  margin: 0;
  font-size: var(--text-md);
}
.metrics-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-3);
}
.metrics-grid > div {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.transitions-list {
  list-style: none;
  padding: 0;
  margin: 0;
  font-size: var(--text-xs);
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.btn {
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  color: var(--ink-primary);
  cursor: pointer;
  font-size: var(--text-xs);
}
.btn-primary {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--ink-inverse, var(--ink-primary));
}
.muted {
  color: var(--ink-muted);
  font-size: var(--text-xs);
}
.mono {
  font-family: var(--font-mono);
}
</style>
