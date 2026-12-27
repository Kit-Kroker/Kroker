<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, ref, watch } from 'vue'
import { controlPlane, dataPlane } from '../../api/clients'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { idempotencyKey } from '../../shared/idempotency'
import { whenText } from '../../shared/when'
import {
  cost,
  duration,
  gapHigh,
  gapText,
  hiddenText,
  lineage,
  score,
  splitChange,
  statusTone,
  writerName,
  type Experiment,
  type ExperimentSummary,
  type Finalist,
} from './lab.adapter'

const props = defineProps<{
  id: string
  experiments: ExperimentSummary[]
  finalists: Finalist[]
  people: Map<string, string>
  viewingAsAgent: boolean
}>()

const GATES = [
  'No task literals from the case texts',
  'No branching on the task id',
  'No reads of evaluator files',
]

const auth = useAuthStore()
const ui = useUiStore()

const detail = ref<Experiment | null>(null)
const failed = ref(false)
const publishing = ref(false)
const drafted = ref(false)
const publishError = ref('')
let latest = 0

watch(
  () => props.id,
  async (id) => {
    const request = ++latest
    detail.value = null
    failed.value = false
    publishing.value = false
    drafted.value = false
    publishError.value = ''
    try {
      await auth.ensureGatewayToken()
      const { data } = await dataPlane.GET('/lab/experiments/{experiment_id}', {
        params: { path: { experiment_id: id } },
      })
      if (request !== latest) return
      if (data) detail.value = data
      else failed.value = true
    } catch {
      if (request === latest) failed.value = true
    }
  },
  { immediate: true },
)

const name = computed(() =>
  detail.value ? splitChange(detail.value.change, detail.value.id) : null,
)
const parent = computed(() => {
  const id = detail.value?.parent
  if (!id) return 'root'
  const row = props.experiments.find((e) => e.id === id)
  return row ? splitChange(row.change, row.id).short : id
})
const chain = computed(() => lineage(props.id, props.experiments))
const transitions = computed(() =>
  [...(detail.value?.transitions ?? [])].sort((a, b) => a.seq - b.seq),
)
const metrics = computed(() => {
  const d = detail.value
  if (!d) return []
  const agent = props.viewingAsAgent
  return [
    { key: 'validation', label: 'Validation', value: score(d.validation) },
    { key: 'hidden', label: 'Hidden', value: hiddenText(d.hidden, agent) },
    { key: 'gap', label: 'Gap', value: gapText(d.gap, agent), high: gapHigh(d.gap, agent) },
    { key: 'cost', label: 'Cost/case', value: cost(d.cost) },
    { key: 'latency', label: 'Latency', value: duration(d.latency_ms) },
    { key: 'size', label: 'Code size', value: d.code_size ?? '—' },
  ]
})
const flagged = computed(
  () => !!detail.value && (detail.value.flags.length > 0 || !detail.value.eligible_as_parent),
)
const mayJudge = computed(() => !props.viewingAsAgent && auth.canJudge)
const awaitsApproval = computed(
  () =>
    mayJudge.value &&
    detail.value?.status === 'finalist' &&
    props.finalists.some((f) => f.experiment.id === props.id && f.approval !== 'approved'),
)
const publishable = computed(() => mayJudge.value && detail.value?.status === 'scored')

async function publish(): Promise<void> {
  if (publishing.value || drafted.value) return
  const request = latest
  publishing.value = true
  publishError.value = ''
  try {
    const { response, error } = await controlPlane.POST('/lab/experiments/{experiment_id}/draft', {
      params: {
        path: { experiment_id: props.id },
        header: { 'Idempotency-Key': idempotencyKey('labdraft') },
      },
    })
    if (response.ok) ui.toast('Created a Factory draft · review it in Factory', 'done')
    if (request !== latest) return
    if (response.ok) drafted.value = true
    else publishError.value = error?.detail || 'Could not create the draft'
  } catch {
    if (request === latest) publishError.value = 'Could not create the draft'
  } finally {
    if (request === latest) publishing.value = false
  }
}
</script>

<template>
  <aside class="detail" aria-label="Experiment" data-testid="lab-exp-detail">
    <StateNote kind="error" v-if="failed" data-testid="lab-detail-error">
      Could not load the experiment
    </StateNote>
    <StateNote kind="loading" v-else-if="!detail || !name">Loading the experiment…</StateNote>
    <template v-else>
      <header class="block tight">
        <span class="meta" data-testid="lab-detail-meta">
          {{ name.short }} · {{ detail.island }} island · by
          {{ people.get(detail.author) ?? detail.author }}
        </span>
        <h2 class="title" data-testid="lab-detail-title">{{ name.title }}</h2>
        <span
          class="status"
          :class="`tone-${statusTone(detail.status)}`"
          data-testid="lab-detail-status"
          >● {{ detail.status }}</span
        >
      </header>

      <router-link
        v-if="detail.hypothesis_ref"
        class="hypothesis"
        :to="`/brain?doc=${encodeURIComponent(detail.hypothesis_ref)}`"
        data-testid="lab-detail-hypothesis"
      >
        Hypothesis in Brain · <span class="mono">{{ detail.hypothesis_ref }}</span> →
      </router-link>

      <section class="block" data-testid="lab-detail-diff">
        <h3>Diff vs parent {{ parent }}</h3>
        <p class="faint">The diff is not served by the API yet.</p>
      </section>

      <section class="block" data-testid="lab-detail-gates">
        <h3>Anti-gaming gates</h3>
        <ul>
          <li v-for="gate in GATES" :key="gate">{{ gate }}</li>
        </ul>
        <p class="faint">Gate results are not served by the API yet.</p>
      </section>

      <section class="block" data-testid="lab-detail-metrics">
        <div class="metrics-head">
          <h3>Metrics</h3>
          <span class="zone" data-testid="lab-detail-zone">System zone · only Kroker writes</span>
        </div>
        <dl class="metrics">
          <div v-for="m in metrics" :key="m.key" class="cell" :data-testid="`lab-metric-${m.key}`">
            <dt>{{ m.label }}</dt>
            <dd class="mono" :class="{ 'is-high-gap': m.high }">{{ m.value }}</dd>
          </div>
        </dl>
      </section>

      <div v-if="flagged" class="flag-box" data-testid="lab-detail-flags">
        <span class="flag-head">Audit flags · cannot become a parent</span>
        <span v-for="flag in detail.flags" :key="flag.id">⚑ {{ flag.detail }}</span>
      </div>

      <section class="block tight" data-testid="lab-detail-lineage">
        <h3>Lineage</h3>
        <span v-for="step in chain" :key="step.id">
          <span class="mono">{{ step.short }}</span> · {{ step.title }}
          <span class="mono faint">{{ score(step.validation) }}</span>
        </span>
      </section>

      <section class="block tight" data-testid="lab-detail-lifecycle">
        <h3>Lifecycle · written by the system</h3>
        <span v-for="t in transitions" :key="t.seq" class="life" data-testid="lab-life-row">
          <span class="state" :class="`tone-${statusTone(t.to_state)}`">{{ t.to_state }}</span>
          <span class="writer">{{ writerName(t.writer, people) }}</span>
          <span class="mono when">{{ whenText(t.at, new Date()) }}</span>
        </span>
      </section>

      <router-link
        v-if="awaitsApproval"
        class="action approve"
        to="/inbox"
        data-testid="lab-approve-link"
      >
        Approve for the hidden set in Inbox →
      </router-link>
      <button
        v-if="publishable"
        type="button"
        class="action publish"
        :disabled="publishing || drafted"
        data-testid="lab-publish-draft-btn"
        @click="publish"
      >
        Publish as a new version (draft)
      </button>
      <p v-if="publishError" class="failed" role="alert" data-testid="lab-publish-error">
        {{ publishError }}
      </p>
      <p v-if="viewingAsAgent" class="faint" data-testid="lab-detail-agent-note">
        Viewing as an agent session: no approve, score or publish controls exist for agents, and
        hidden scores are not shown.
      </p>
    </template>
  </aside>
</template>

<style scoped>
.detail {
  box-sizing: border-box;
  flex: none;
  width: 430px;
  overflow: auto;
  padding: 16px 20px 24px;
  border-left: 1px solid var(--line);
  display: flex;
  flex-direction: column;
  gap: 14px;
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}

.detail > * {
  flex: none;
}

p,
h2,
h3,
ul,
dl,
dd {
  margin: 0;
  padding: 0;
}

h3 {
  font-size: var(--text-md);
  font-weight: 600;
}

ul {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.block {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.tight {
  gap: 4px;
}

.meta,
.faint {
  font-size: var(--text-xs);
  color: var(--ink-muted);
  line-height: 1.5;
}

.meta,
.mono {
  font-family: var(--font-mono);
}

.title {
  font-size: var(--text-18);
  font-weight: 600;
  line-height: 1.3;
}

.hypothesis {
  padding: 8px 10px;
  border: 1px dashed var(--status-running);
  border-radius: var(--radius-md);
  color: var(--ink-primary);
  text-decoration: none;
}

.metrics-head {
  display: flex;
  gap: 8px;
  align-items: baseline;
}

.zone {
  font-size: var(--text-10-5);
  color: var(--ink-muted);
}

.metrics {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px;
}

.cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 7px 9px;
  border: 1px solid var(--line);
  border-radius: var(--radius-7);
  background: var(--ground-shell);
}

dt {
  font-size: var(--text-10-5);
  color: var(--ink-muted);
}

.flag-box {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 9px 11px;
  border: 1px solid var(--status-failed);
  border-radius: var(--radius-md);
}

.flag-head {
  font-weight: 600;
  color: var(--status-failed);
}

.life {
  display: flex;
  gap: 8px;
}

.state {
  flex: none;
  width: 78px;
}

.writer {
  flex: 1;
  min-width: 0;
  color: var(--ink-secondary);
}

.when {
  font-size: var(--text-10-5);
  color: var(--ink-muted);
}

.action {
  padding: 7px 12px;
  border: none;
  border-radius: var(--radius-7);
  font: inherit;
  font-weight: 600;
  text-align: center;
  text-decoration: none;
  cursor: pointer;
}

.approve {
  background: var(--status-waiting);
  color: var(--ink-inverse);
}

.publish {
  background: var(--ink-primary);
  color: var(--ground-canvas);
}

.publish:disabled {
  opacity: 0.55;
  cursor: default;
}

.failed,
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
</style>
