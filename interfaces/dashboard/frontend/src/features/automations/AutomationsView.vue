<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { decodeClassB } from '../../shared/classB'

type Automation = components['schemas']['Automation']
type AutomationTemplate = components['schemas']['AutomationTemplate']
type RunCard = components['schemas']['RunCard']

const MANAGED_AUTOMATIONS = [
  {
    id: 'kroker_triage',
    name: 'Triage',
    detail: 'Routes incoming tracker items to a pipeline; person can override.',
  },
  {
    id: 'kroker_retro',
    name: 'Retro digest',
    detail: 'Summarises the day’s runs into a digest.',
  },
  {
    id: 'kroker_reflect',
    name: 'Nightly memory reflect',
    detail: 'Consolidates run learnings nightly.',
  },
]

const auth = useAuthStore()
const ui = useUiStore()

const automations = ref<Automation[]>([])
const templates = ref<AutomationTemplate[]>([])
const runsByAutomation = ref<Record<string, RunCard[]>>({})
const expandedId = ref<string | null>(null)
const goLiveError = ref<Record<string, string>>({})
const loading = ref(false)

function triggerLabel(t: Automation['trigger']): string {
  if (t.kind === 'schedule') return `schedule: ${t.schedule ?? 'scheduled'}`
  if (t.kind === 'tracker') return `tracker: ${t.tracker ?? 'tracker'}`
  return `webhook: ${t.kind}`
}

function actionLabel(a: Automation['action']): string {
  if (a.kind === 'pipeline') return `pipeline: ${a.pipeline ?? 'standard'}`
  return `agent: ${a.agent ?? 'agent'}`
}

async function loadAll(): Promise<void> {
  loading.value = true
  try {
    const [autRes, tplRes] = await Promise.all([
      controlPlane.GET('/automations'),
      controlPlane.GET('/automation-templates'),
    ])
    if (autRes.response.ok && autRes.data) automations.value = autRes.data.items
    if (tplRes.response.ok && tplRes.data) templates.value = tplRes.data.items
  } finally {
    loading.value = false
  }
}

async function createFromTemplate(tpl: AutomationTemplate): Promise<void> {
  const budgetOwner = auth.principal?.id ?? 'usr_olga'
  const { data, response } = await controlPlane.POST('/automations', {
    params: { header: { 'Idempotency-Key': `aut_${Date.now()}` } },
    body: {
      name: tpl.name,
      trigger: tpl.trigger,
      action: { kind: 'pipeline', pipeline: 'def_issue_triage' },
      run_as: 'kroker',
      budget_owner: budgetOwner,
    },
  })
  if (response.ok && data) {
    automations.value.unshift(data)
    ui.toast(`Created "${decodeClassB(data.name)}" in shadow`, 'done')
  } else {
    ui.toast('Could not create automation', 'failed')
  }
}

async function toggleEnabled(aut: Automation): Promise<void> {
  const { data, response } = await controlPlane.PUT('/automations/{automation_id}/enabled', {
    params: {
      path: { automation_id: aut.id },
      header: { 'If-Match': aut.etag },
    },
    body: { enabled: !aut.enabled },
  })
  if (response.ok && data) {
    automations.value = automations.value.map((a) => (a.id === aut.id ? data : a))
    ui.toast(
      data.enabled ? 'Automation enabled' : 'Automation switched off · open items keep running',
      'done',
    )
  } else if (response.status === 412) {
    await loadAll()
  }
}

async function goLive(aut: Automation): Promise<void> {
  delete goLiveError.value[aut.id]
  const { data, error, response } = await controlPlane.POST(
    '/automations/{automation_id}/go-live',
    {
      params: {
        path: { automation_id: aut.id },
        header: { 'Idempotency-Key': `golive_${aut.id}_${Date.now()}` },
      },
    },
  )
  if (response.ok && data) {
    automations.value = automations.value.map((a) => (a.id === aut.id ? data : a))
    ui.toast(`"${decodeClassB(data.name)}" is now live`, 'done')
  } else {
    const msg = error?.detail ?? error?.title ?? 'Missing required project binding'
    goLiveError.value[aut.id] = msg
    ui.toast(msg, 'failed')
  }
}

async function runNow(aut: Automation): Promise<void> {
  const { data, response } = await controlPlane.POST('/automations/{automation_id}/runs', {
    params: {
      path: { automation_id: aut.id },
      header: { 'Idempotency-Key': `runnow_${aut.id}_${Date.now()}` },
    },
  })
  if (response.ok && data) {
    runsByAutomation.value[aut.id] = [data, ...(runsByAutomation.value[aut.id] ?? [])]
    ui.toast(`Run queued as ${aut.run_as === 'kroker' ? 'Kroker service' : aut.run_as}`, 'done')
  }
}

async function toggleRuns(autId: string): Promise<void> {
  if (expandedId.value === autId) {
    expandedId.value = null
    return
  }
  expandedId.value = autId
  const { data, response } = await controlPlane.GET('/automations/{automation_id}/runs', {
    params: { path: { automation_id: autId } },
  })
  if (response.ok && data) {
    runsByAutomation.value[autId] = data.items
  }
}

onMounted(() => {
  void loadAll()
})
</script>

<template>
  <div class="automations-view" data-testid="automations-view">
    <header class="page-header">
      <div>
        <h1 class="page-title">Automations</h1>
        <p class="subtitle">
          New automations start in shadow; going live requires a bound connection.
        </p>
      </div>
    </header>

    <section class="panel" data-testid="automation-templates">
      <h2 class="section-title">Templates</h2>
      <div class="templates-grid">
        <article
          v-for="tpl in templates"
          :key="tpl.name"
          class="tpl-card"
          :data-testid="`tpl-${tpl.name}`"
        >
          <div class="tpl-name">{{ decodeClassB(tpl.name) }}</div>
          <p class="muted">{{ decodeClassB(tpl.description ?? '') }}</p>
          <div class="tpl-foot">
            <span class="chip">{{ triggerLabel(tpl.trigger) }}</span>
            <button
              v-if="auth.canJudge"
              type="button"
              class="btn btn-primary"
              :data-testid="`create-from-${tpl.name}`"
              @click="createFromTemplate(tpl)"
            >
              Create in shadow
            </button>
          </div>
        </article>
      </div>
    </section>

    <section class="panel" data-testid="automations-yours">
      <h2 class="section-title">Yours</h2>
      <p v-if="loading" class="muted">Loading automations…</p>
      <table v-else class="table">
        <thead>
          <tr>
            <th>On</th>
            <th>Name &amp; trigger</th>
            <th>Then</th>
            <th>Runs as</th>
            <th>Budget owner</th>
            <th>Mode</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          <template v-for="aut in automations" :key="aut.id">
            <tr :data-testid="`automation-row-${aut.id}`">
              <td>
                <button
                  v-if="auth.canJudge"
                  type="button"
                  class="switch-btn"
                  :class="{ 'is-on': aut.enabled }"
                  :data-testid="`toggle-${aut.id}`"
                  @click="toggleEnabled(aut)"
                >
                  {{ aut.enabled ? 'On' : 'Off' }}
                </button>
                <span v-else>{{ aut.enabled ? 'On' : 'Off' }}</span>
              </td>
              <td>
                <div class="aut-name">{{ decodeClassB(aut.name) }}</div>
                <div class="muted">{{ triggerLabel(aut.trigger) }}</div>
                <div
                  v-if="goLiveError[aut.id]"
                  class="err-text"
                  :data-testid="`golive-err-${aut.id}`"
                >
                  {{ goLiveError[aut.id] }}
                </div>
              </td>
              <td class="mono">{{ actionLabel(aut.action) }}</td>
              <td>{{ aut.run_as === 'kroker' ? 'Kroker service' : aut.run_as }}</td>
              <td class="mono">{{ aut.budget_owner }}</td>
              <td>
                <span class="chip" :class="{ 'is-shadow': aut.mode === 'shadow' }">
                  {{ aut.mode }}
                </span>
              </td>
              <td class="actions-cell">
                <button
                  v-if="auth.canJudge && aut.mode === 'shadow'"
                  type="button"
                  class="btn"
                  :data-testid="`golive-${aut.id}`"
                  @click="goLive(aut)"
                >
                  Go live
                </button>
                <button
                  v-if="auth.canJudge"
                  type="button"
                  class="btn"
                  :data-testid="`runnow-${aut.id}`"
                  @click="runNow(aut)"
                >
                  Run now
                </button>
                <button type="button" class="btn" @click="toggleRuns(aut.id)">Runs</button>
              </td>
            </tr>
            <tr v-if="expandedId === aut.id">
              <td colspan="7">
                <ul class="runs-list">
                  <li v-for="r in runsByAutomation[aut.id] ?? []" :key="r.id" class="mono">
                    {{ r.id }} · {{ decodeClassB(r.title) }} · {{ r.outcome }}
                  </li>
                  <li v-if="!runsByAutomation[aut.id]?.length" class="muted">
                    No runs recorded yet.
                  </li>
                </ul>
              </td>
            </tr>
          </template>
        </tbody>
      </table>
    </section>

    <section class="panel" data-testid="automations-from-kroker">
      <h2 class="section-title">From Kroker</h2>
      <ul class="managed-list">
        <li v-for="m in MANAGED_AUTOMATIONS" :key="m.id" class="managed-row">
          <strong>{{ m.name }}</strong>
          <span class="muted">{{ m.detail }}</span>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.automations-view {
  padding: var(--space-5);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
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
.panel {
  background: var(--ground-canvas);
  border: 1px solid var(--line);
  border-radius: var(--radius-md, 8px);
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.section-title {
  margin: 0;
  font-size: var(--text-md);
}
.templates-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-3);
}
.tpl-card {
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.tpl-name,
.aut-name {
  font-weight: 600;
  font-size: var(--text-sm);
}
.tpl-foot {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
  margin-top: auto;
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
.actions-cell {
  display: flex;
  gap: var(--space-1);
}
.switch-btn {
  padding: 2px 8px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 4px);
  background: var(--ground-raised);
  color: var(--ink-muted);
  cursor: pointer;
}
.switch-btn.is-on {
  border-color: var(--accent);
  color: var(--ink-primary);
}
.chip {
  font-size: var(--text-xs);
  padding: 2px 6px;
  border-radius: var(--radius-sm, 4px);
  border: 1px solid var(--line);
  background: var(--ground-raised);
}
.chip.is-shadow {
  border-style: dashed;
}
.btn {
  padding: var(--space-1) var(--space-2);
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
.runs-list,
.managed-list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}
.managed-row {
  display: flex;
  justify-content: space-between;
  gap: var(--space-2);
  padding: var(--space-1) 0;
  border-bottom: 1px solid var(--line);
}
.err-text {
  color: var(--status-failed);
  font-size: var(--text-xs);
}
.muted {
  color: var(--ink-muted);
  font-size: var(--text-xs);
}
.mono {
  font-family: var(--font-mono);
}
</style>
