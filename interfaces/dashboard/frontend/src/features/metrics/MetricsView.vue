<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { controlPlane, dataPlane } from '../../api/clients'
import type { components, operations } from '../../api/generated/control-plane/schema'
import type { components as dpComponents } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'

type MetricsKpis = operations['metrics_getKpis']['responses'][200]['content']['application/json']
type KpiTile = components['schemas']['KpiTile']
type ClosedRunsPerWeek =
  operations['metrics_getClosedRunsPerWeek']['responses'][200]['content']['application/json']
type RunTimeBreakdown =
  operations['metrics_getRunTime']['responses'][200]['content']['application/json']
type MetricsBySource =
  operations['metrics_getBySource']['responses'][200]['content']['application/json']
type ChainVsSwarm =
  operations['metrics_getChainVsSwarm']['responses'][200]['content']['application/json']
type DecisionWaits =
  operations['metrics_getDecisionWaits']['responses'][200]['content']['application/json']
type LabHealth = dpComponents['schemas']['LabHealth']

const auth = useAuthStore()

const period = ref<'7d' | '30d' | '90d'>('30d')
const loading = ref(false)
const kpis = ref<MetricsKpis | null>(null)
const closedRuns = ref<ClosedRunsPerWeek | null>(null)
const runTime = ref<RunTimeBreakdown | null>(null)
const bySource = ref<MetricsBySource | null>(null)
const chainVsSwarm = ref<ChainVsSwarm | null>(null)
const decisionWaits = ref<DecisionWaits | null>(null)
const labHealth = ref<LabHealth | null>(null)

// Return on spend model (FR-RD-013): two user inputs, explicitly labelled "a model, not a measurement"
const hourlyRateUsd = ref(120)
const hoursSavedPerPr = ref(2.5)

const modeledMonthlySavingsUsd = computed(() => {
  const perWeek = kpis.value?.merged_prs_per_week?.value
  if (perWeek === null || perWeek === undefined) return null
  return Math.round(perWeek * 4.33 * hoursSavedPerPr.value * hourlyRateUsd.value)
})

function formatKpiValue(tile: KpiTile): string {
  if (tile.value === null || tile.value === undefined) return '—'
  if (tile.unit === 'usd') return `$${tile.value.toFixed(2)}`
  if (tile.unit === 'seconds') return `${Math.round(tile.value / 60)}m`
  return String(tile.value)
}

function sparklinePoints(values: number[]): string {
  if (values.length < 2) return ''
  const min = Math.min(...values)
  const max = Math.max(...values)
  const span = max - min || 1
  return values
    .map((v, i) => {
      const x = (i / (values.length - 1)) * 100
      const y = 26 - ((v - min) / span) * 22
      return `${x.toFixed(1)},${y.toFixed(1)}`
    })
    .join(' ')
}

async function loadMetrics(): Promise<void> {
  loading.value = true
  try {
    const project = auth.selectedProjectId ?? auth.projects[0]?.project.id ?? 'prj_billing'
    const query = { period: period.value, project }
    await auth.ensureGatewayToken()
    const [kpiRes, crRes, rtRes, bsRes, csRes, dwRes, lhRes] = await Promise.all([
      controlPlane.GET('/metrics/kpis', { params: { query } }),
      controlPlane.GET('/metrics/closed-runs', { params: { query: { project } } }),
      controlPlane.GET('/metrics/run-time', { params: { query } }),
      controlPlane.GET('/metrics/by-source', { params: { query } }),
      controlPlane.GET('/metrics/chain-vs-swarm', { params: { query } }),
      controlPlane.GET('/metrics/decisions', { params: { query } }),
      dataPlane.GET('/lab/health'),
    ])
    if (kpiRes.response.ok && kpiRes.data) kpis.value = kpiRes.data
    if (crRes.response.ok && crRes.data) closedRuns.value = crRes.data
    if (rtRes.response.ok && rtRes.data) runTime.value = rtRes.data
    if (bsRes.response.ok && bsRes.data) bySource.value = bsRes.data
    if (csRes.response.ok && csRes.data) chainVsSwarm.value = csRes.data
    if (dwRes.response.ok && dwRes.data) decisionWaits.value = dwRes.data
    if (lhRes.response.ok && lhRes.data) labHealth.value = lhRes.data
  } finally {
    loading.value = false
  }
}

watch([period, () => auth.selectedProjectId], () => {
  void loadMetrics()
})

onMounted(() => {
  void loadMetrics()
})
</script>

<template>
  <div class="metrics-view" data-testid="metrics-view">
    <header class="metrics-header">
      <div>
        <h1 class="page-title">Metrics</h1>
        <p class="subtitle">Project &amp; source telemetry · no separate store of record in P7</p>
      </div>
      <div class="period-switch" role="group" aria-label="Period">
        <button
          v-for="p in ['7d', '30d', '90d'] as const"
          :key="p"
          type="button"
          class="period-btn"
          :class="{ 'is-active': period === p }"
          :data-testid="`period-${p}`"
          @click="period = p"
        >
          {{ p }}
        </button>
      </div>
    </header>

    <p v-if="loading" class="muted">Loading metrics…</p>

    <template v-else>
      <!-- Four KPI tiles -->
      <section v-if="kpis" class="kpi-grid" data-testid="metrics-kpi-grid">
        <article
          v-for="[key, label, tile] in [
            ['finished_without_person', 'Finished without a person', kpis.finished_without_person],
            ['cost_per_merged_pr', 'Cost per merged PR', kpis.cost_per_merged_pr],
            ['merged_prs_per_week', 'Merged PRs per week', kpis.merged_prs_per_week],
            ['median_wait_on_you', 'Median wait on you', kpis.median_wait_on_you],
          ] as const"
          :key="key"
          class="kpi-card"
          :data-testid="`kpi-${key}`"
        >
          <span class="kpi-label">{{ label }}</span>
          <strong class="kpi-value mono">{{ formatKpiValue(tile) }}</strong>
          <div class="kpi-foot">
            <span class="muted">
              {{ tile.delta !== null && tile.delta !== undefined ? `Δ ${tile.delta}` : '—' }}
            </span>
            <svg v-if="tile.sparkline.length >= 2" viewBox="0 0 100 28" class="sparkline">
              <polyline
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                :points="sparklinePoints(tile.sparkline)"
              />
            </svg>
          </div>
        </article>
      </section>

      <!-- Chain vs Swarm + Lab summary + Quality links -->
      <section class="summary-grid">
        <article v-if="chainVsSwarm" class="panel" data-testid="chain-vs-swarm-card">
          <h2 class="section-title">Chain vs swarm</h2>
          <div class="compare-rows">
            <div>
              <strong>Chain</strong> · {{ chainVsSwarm.chain.cases }} cases ·
              {{
                chainVsSwarm.chain.verified_share !== null
                  ? `${Math.round(chainVsSwarm.chain.verified_share * 100)}%`
                  : '—'
              }}
              verified · rework {{ chainVsSwarm.chain.rework }} ·
              {{ chainVsSwarm.chain.cost_usd ? `$${chainVsSwarm.chain.cost_usd.amount}` : '—' }}
            </div>
            <div>
              <strong>Swarm</strong> · {{ chainVsSwarm.swarm.cases }} cases ·
              {{
                chainVsSwarm.swarm.verified_share !== null
                  ? `${Math.round(chainVsSwarm.swarm.verified_share * 100)}%`
                  : '—'
              }}
              verified · rework {{ chainVsSwarm.swarm.rework }} ·
              {{ chainVsSwarm.swarm.cost_usd ? `$${chainVsSwarm.swarm.cost_usd.amount}` : '—' }}
            </div>
          </div>
        </article>

        <article class="panel" data-testid="lab-summary-card">
          <header class="card-head">
            <h2 class="section-title">Lab health</h2>
            <router-link to="/lab" class="link">Open the Lab →</router-link>
          </header>
          <p class="muted">
            {{
              labHealth
                ? `${labHealth.tiles.length} health tiles · as of ${labHealth.as_of}`
                : 'No Lab series yet.'
            }}
          </p>
          <div class="quality-links">
            <router-link to="/compare" class="link">Compare arms × graphs</router-link>
            <router-link to="/interfaces" class="link">Harness containment</router-link>
          </div>
        </article>
      </section>

      <!-- Closed runs per week + Where run time goes -->
      <section class="summary-grid">
        <article v-if="closedRuns" class="panel" data-testid="closed-runs-card">
          <h2 class="section-title">Closed runs per week</h2>
          <ul class="bars-list">
            <li v-for="w in closedRuns.weeks" :key="w.week_start" class="bar-row mono">
              <span>{{ w.week_start }}</span>
              <span>{{ w.total }} runs</span>
            </li>
          </ul>
        </article>

        <article v-if="runTime" class="panel" data-testid="run-time-card">
          <h2 class="section-title">
            Where run time goes · median
            {{ runTime.median_run_s !== null ? `${Math.round(runTime.median_run_s)}s` : '—' }}
          </h2>
          <ul class="bars-list">
            <li v-for="s in runTime.stages" :key="s.stage" class="bar-row mono">
              <span>{{ s.stage }}</span>
              <span>{{ Math.round(s.share * 100) }}%</span>
            </li>
          </ul>
        </article>
      </section>

      <!-- Decision waits + By source -->
      <section class="summary-grid">
        <article v-if="decisionWaits" class="panel" data-testid="decision-waits-card">
          <h2 class="section-title">
            Decision wait times · median
            {{
              decisionWaits.median_s !== null ? `${Math.round(decisionWaits.median_s / 60)}m` : '—'
            }}
          </h2>
          <table class="table">
            <thead>
              <tr>
                <th>Role</th>
                <th>Decisions</th>
                <th>Median</th>
                <th>p90</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(val, role) in decisionWaits.by_role" :key="role">
                <td class="mono">{{ role }}</td>
                <td class="mono">{{ val.decisions }}</td>
                <td class="mono">
                  {{ val.median_s !== null ? `${Math.round(val.median_s / 60)}m` : '—' }}
                </td>
                <td class="mono">
                  {{ val.p90_s !== null ? `${Math.round(val.p90_s / 60)}m` : '—' }}
                </td>
              </tr>
            </tbody>
          </table>
        </article>

        <article v-if="bySource" class="panel" data-testid="by-source-card">
          <h2 class="section-title">By source</h2>
          <table class="table">
            <thead>
              <tr>
                <th>Source</th>
                <th>Runs</th>
                <th>Merged</th>
                <th>Unpriced</th>
                <th>Cost</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in bySource.sources" :key="s.source">
                <td class="mono">{{ s.source }}</td>
                <td class="mono">{{ s.runs }}</td>
                <td class="mono">{{ s.merged }}</td>
                <td class="mono">{{ s.unpriced_runs }}</td>
                <td class="mono">{{ s.cost_usd ? `$${s.cost_usd.amount.toFixed(2)}` : '—' }}</td>
              </tr>
            </tbody>
          </table>
        </article>
      </section>

      <!-- Return on spend (FR-RD-013) -->
      <section class="panel" data-testid="return-on-spend-card">
        <header class="card-head">
          <h2 class="section-title">Return on spend</h2>
          <span class="chip">a model, not a measurement</span>
        </header>
        <div class="ros-inputs">
          <label class="field">
            <span>Engineer hourly rate (USD)</span>
            <input
              v-model.number="hourlyRateUsd"
              type="number"
              class="input"
              data-testid="ros-hourly-rate"
            />
          </label>
          <label class="field">
            <span>Hours saved per merged PR</span>
            <input
              v-model.number="hoursSavedPerPr"
              type="number"
              step="0.5"
              class="input"
              data-testid="ros-hours-saved"
            />
          </label>
          <div class="ros-output">
            <span class="muted">Modeled monthly value</span>
            <strong class="mono" data-testid="ros-result">
              {{ modeledMonthlySavingsUsd !== null ? `$${modeledMonthlySavingsUsd}` : '—' }}
            </strong>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.metrics-view {
  padding: var(--space-5);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}
.metrics-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-3);
}
.page-title {
  margin: 0;
  font-size: var(--text-xl);
}
.subtitle {
  margin: 2px 0 0;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.period-switch {
  display: inline-flex;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  overflow: hidden;
}
.period-btn {
  padding: var(--space-1) var(--space-3);
  border: none;
  background: var(--ground-canvas);
  color: var(--ink-secondary);
  cursor: pointer;
}
.period-btn.is-active {
  background: var(--ground-raised);
  color: var(--ink-primary);
}
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-3);
}
.kpi-card,
.panel {
  background: var(--ground-canvas);
  border: 1px solid var(--line);
  border-radius: var(--radius-md, 8px);
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.kpi-label {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.kpi-value {
  font-size: var(--text-xl);
}
.kpi-foot {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.sparkline {
  width: 72px;
  height: 24px;
  color: var(--accent);
}
.summary-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-3);
}
.section-title {
  margin: 0;
  font-size: var(--text-md);
}
.card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.link {
  color: var(--accent);
  text-decoration: none;
  font-size: var(--text-xs);
}
.quality-links {
  display: flex;
  gap: var(--space-3);
}
.compare-rows,
.bars-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  list-style: none;
  padding: 0;
  margin: 0;
  font-size: var(--text-xs);
}
.bar-row {
  display: flex;
  justify-content: space-between;
  padding: 2px 0;
  border-bottom: 1px solid var(--line);
}
.table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-xs);
}
.table th,
.table td {
  text-align: left;
  padding: var(--space-1) var(--space-2);
  border-bottom: 1px solid var(--line);
}
.chip {
  font-size: var(--text-xs);
  padding: 2px 6px;
  border-radius: var(--radius-sm, 4px);
  border: 1px solid var(--line);
  background: var(--ground-raised);
}
.ros-inputs {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: var(--space-3);
  align-items: end;
}
.field {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  font-size: var(--text-xs);
}
.input {
  padding: var(--space-1) var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  color: var(--ink-primary);
}
.ros-output {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.muted {
  color: var(--ink-muted);
  font-size: var(--text-xs);
}
.mono {
  font-family: var(--font-mono);
}
</style>
