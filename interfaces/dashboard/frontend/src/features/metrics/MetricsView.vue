<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { PageHeader } from '@kroker/ui'
import { computed, ref, shallowRef, watch, type ShallowRef } from 'vue'
import { RouterLink } from 'vue-router'
import { controlPlane, dataPlane } from '../../api/clients'
import type { components, operations } from '../../api/generated/control-plane/schema'
import type { components as dataComponents } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import BySourceCard from './BySourceCard.vue'
import ClosedRunsCard from './ClosedRunsCard.vue'
import KpiTiles from './KpiTiles.vue'
import ReturnOnSpendCard from './ReturnOnSpendCard.vue'
import RunTimeCard from './RunTimeCard.vue'
import { labValue, modeRow, PERIOD_DAYS, type Period } from './metrics.adapter'

type Ok<K extends keyof operations> = operations[K] extends {
  responses: { 200: { content: { 'application/json': infer B } } }
}
  ? B
  : never
type ProposalList = components['schemas']['ProposalList']
type LabHealth = dataComponents['schemas']['LabHealth']

/** `data` is null while the read is out; `failed` says it will not come. */
interface Block<T> {
  data: T | null
  failed: boolean
}

const PERIODS: Period[] = ['7d', '30d', '90d']
const OPEN_PROPOSALS = ['not_measured', 'measuring', 'measured']
const LAB_ROWS = [
  { key: 'hidden_score', label: 'Hidden score' },
  { key: 'gap', label: 'Validation − hidden gap' },
  { key: 'gate_refusals', label: 'Gate refusals' },
]
const CHAIN_HEAD = ['Mode', 'Cases', 'Quality', 'Cost / case', 'Time', 'Rework']

const auth = useAuthStore()
const period = ref<Period>('30d')

const block = <T,>() => shallowRef<Block<T>>({ data: null, failed: false })
const kpis = block<Ok<'metrics_getKpis'>>()
const closedRuns = block<Ok<'metrics_getClosedRunsPerWeek'>>()
const runTime = block<Ok<'metrics_getRunTime'>>()
const bySource = block<Ok<'metrics_getBySource'>>()
const chain = block<Ok<'metrics_getChainVsSwarm'>>()
const waits = block<Ok<'metrics_getDecisionWaits'>>()
const proposals = block<ProposalList>()
const lab = block<LabHealth>()

/** The metrics are per project: the selected one, else the first. */
const project = computed(
  () =>
    (auth.projects.find((p) => p.project.id === auth.selectedProjectId) ?? auth.projects[0])
      ?.project,
)
const showsDefaultProject = computed(() => !auth.selectedProjectId && auth.projects.length > 1)

// Only the newest round of reads may write, so a late answer for an earlier
// period or project is dropped.
let round = 0

async function load<T>(
  target: ShallowRef<Block<T>>,
  read: () => Promise<{ data?: T; response: Response }>,
): Promise<void> {
  const mine = round
  target.value = { data: null, failed: false }
  let next: Block<T> = { data: null, failed: true }
  try {
    const { data, response } = await read()
    if (response.ok && data) next = { data, failed: false }
  } catch {
    // Reported as failed.
  }
  if (mine === round) target.value = next
}

function loadAll(id: string): void {
  round += 1
  const query = { period: period.value, project: id }
  void load(kpis, () => controlPlane.GET('/metrics/kpis', { params: { query } }))
  void load(closedRuns, () =>
    controlPlane.GET('/metrics/closed-runs', { params: { query: { project: id } } }),
  )
  void load(runTime, () => controlPlane.GET('/metrics/run-time', { params: { query } }))
  void load(bySource, () => controlPlane.GET('/metrics/by-source', { params: { query } }))
  void load(chain, () => controlPlane.GET('/metrics/chain-vs-swarm', { params: { query } }))
  void load(waits, () => controlPlane.GET('/metrics/decisions', { params: { query } }))
  void load(proposals, () => controlPlane.GET('/proposals', { params: { query: { project: id } } }))
  void load(lab, async () => {
    await auth.ensureGatewayToken()
    return dataPlane.GET('/lab/health')
  })
}

watch(
  [period, () => project.value?.id],
  ([, id]) => {
    if (id) loadAll(id)
  },
  { immediate: true },
)

const openProposals = computed(() => {
  const page = proposals.value.data
  const count = page?.items.filter((p) => OPEN_PROPOSALS.includes(p.state)).length ?? 0
  if (!count) return null
  const more = page?.next_cursor ? '+' : ''
  const noun = count === 1 && !more ? 'proposal is' : 'proposals are'
  return `${count}${more} improvement ${noun} open`
})

const lede = computed(() => {
  const days = PERIOD_DAYS[period.value]
  const runs = runTime.value.data?.runs
  if (runs === undefined) return `How the factory does on real work, last ${days} days.`
  const noun = runs === 1 ? 'run' : 'runs'
  return `How the factory does on real work: ${runs} ${noun} in the last ${days} days.`
})

const modes = computed(() => {
  const data = chain.value.data
  if (!data) return []
  return [
    { key: 'chain', name: 'Chain', ...modeRow(data.chain) },
    { key: 'swarm', name: 'Swarm', ...modeRow(data.swarm) },
  ]
})

const labRows = computed(() => {
  const tiles = lab.value.data?.tiles
  if (!tiles) return []
  return LAB_ROWS.map((row) => ({
    ...row,
    value: labValue(tiles.find((t) => t.key === row.key)?.series ?? []),
  }))
})
</script>

<template>
  <div class="metrics-view" data-testid="metrics-view">
    <header class="page-header">
      <PageHeader class="page-head" title="Metrics" subtitle-testid="metrics-lede">
        <template #subtitle>
          {{ lede }} Benchmark arms are in <RouterLink to="/compare">Compare</RouterLink>.
        </template>
      </PageHeader>
      <div class="periods" role="group" aria-label="Period">
        <button
          v-for="p in PERIODS"
          :key="p"
          type="button"
          :aria-pressed="period === p"
          :data-testid="`period-${p}`"
          @click="period = p"
        >
          {{ p }}
        </button>
      </div>
    </header>

    <StateNote kind="empty" v-if="!project" data-testid="metrics-empty"
      >No project to measure.</StateNote
    >
    <template v-else>
      <p v-if="showsDefaultProject" class="hint project-note" data-testid="metrics-note-project">
        Metrics are per project. Showing {{ project.name }}; pick another in the project switcher.
      </p>

      <div class="section-head">
        <h2 class="section-title">Quality</h2>
        <span class="hint">benchmarks that measure a change before it ships</span>
      </div>
      <div class="quality">
        <RouterLink to="/compare" class="link-card" data-testid="quality-compare">
          <span class="link-title">Compare arms × graphs →</span>
          <span class="link-what">
            The same cases on each harness × model and each graph: composite score, cost per case,
            rework by stage.
          </span>
        </RouterLink>
        <RouterLink to="/interfaces" class="link-card" data-testid="quality-interfaces">
          <span class="link-title">Harness interfaces →</span>
          <span class="link-what">
            Who can fill the developer slot: containment layers, family checks, session capture per
            harness.
          </span>
        </RouterLink>
      </div>

      <div class="pair">
        <section class="summary" data-testid="chain-vs-swarm-card">
          <header class="summary-head">
            <h2 class="section-title">Chain vs swarm</h2>
            <span class="hint">cases of the period</span>
          </header>
          <div v-if="modes.length" class="chain-grid chain-head">
            <span v-for="cell in CHAIN_HEAD" :key="cell">{{ cell }}</span>
          </div>
          <div
            v-for="m in modes"
            :key="m.key"
            class="chain-grid chain-row"
            :data-testid="`mode-${m.key}`"
          >
            <span>{{ m.name }}</span>
            <span class="num">{{ m.cases }}</span>
            <span class="num">{{ m.quality }}</span>
            <span class="num">{{ m.cost }}</span>
            <span class="num">{{ m.time }}</span>
            <span class="num">{{ m.rework }}</span>
          </div>
          <StateNote kind="error" v-if="chain.failed" data-testid="chain-vs-swarm-error">
            Chain vs swarm could not be loaded.
          </StateNote>
          <p class="hint foot">
            Quality is the share of cases whose criteria Kroker or a person verified. Rework counts
            tasks reopened or rejected per case.
          </p>
        </section>

        <RouterLink to="/lab" class="summary lab" data-testid="lab-summary-card">
          <span class="summary-head">
            <span class="section-title">Lab health</span>
            <span class="hint">Open the Lab →</span>
          </span>
          <span v-if="lab.failed" class="error" data-testid="lab-summary-error">
            Lab health could not be loaded.
          </span>
          <span
            v-for="row in labRows"
            :key="row.key"
            class="lab-row"
            :data-testid="`lab-${row.key}`"
          >
            <span>{{ row.label }}</span>
            <span class="num">{{ row.value }}</span>
          </span>
        </RouterLink>
      </div>

      <RouterLink v-if="openProposals" to="/inbox" class="banner" data-testid="proposals-banner">
        <span class="star" aria-hidden="true">✦</span>
        <strong>{{ openProposals }}</strong>
        <span class="banner-note">each is measured before it changes anything</span>
        <span class="banner-go">Review in Inbox →</span>
      </RouterLink>

      <StateNote kind="error" v-if="kpis.failed" data-testid="kpi-error">
        The headline figures could not be loaded.
      </StateNote>
      <KpiTiles v-else-if="kpis.data" :kpis="kpis.data" :period="period" />
      <StateNote kind="loading" v-else>Loading…</StateNote>

      <div class="two-up">
        <ClosedRunsCard :data="closedRuns.data" :failed="closedRuns.failed" :period="period" />
        <RunTimeCard
          :data="runTime.data"
          :failed="runTime.failed"
          :waits="waits.data"
          :waits-failed="waits.failed"
        />
      </div>
      <div class="two-up">
        <ReturnOnSpendCard
          :cost-per-pr="kpis.data?.cost_per_merged_pr.value ?? null"
          :by-source="bySource.data"
        />
        <BySourceCard :data="bySource.data" :failed="bySource.failed" />
      </div>
    </template>
  </div>
</template>

<style scoped src="./metrics.view.css"></style>
