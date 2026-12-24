<script setup lang="ts">
import { ModeChip } from '@kroker/ui'
import { onMounted, ref, useSlots } from 'vue'
import { RouterLink } from 'vue-router'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { decodeClassB } from '../../shared/classB'
import { lastRunLabel, runAsLabel, thenLabel, triggerLabel } from './automations.adapter'

type Automation = components['schemas']['Automation']
type AutomationTemplate = components['schemas']['AutomationTemplate']
type RunCard = components['schemas']['RunCard']

const HEAD = ['', 'Automation', 'Then', 'Runs as', 'Last run', '']

// Views over what already runs (FR-AUT-006). The contract carries no activity
// for them, so each card says so rather than showing a count (FR-X-018).
const MANAGED_AUTOMATIONS = [
  {
    id: 'kroker_triage',
    name: 'Triage',
    to: '/factory',
    what: 'Reads every new item and picks a route before intake.',
  },
  {
    id: 'kroker_retro',
    name: 'Retro digest',
    to: '/inbox',
    what: 'Scores each closed run and feeds improvement proposals into Inbox.',
  },
  {
    id: 'kroker_reflect',
    name: 'Nightly memory reflect',
    to: '/brain',
    what: '03:00 UTC: consolidates project memory and promotes gotchas seen in 2+ projects to the company.',
  },
]

const auth = useAuthStore()
const ui = useUiStore()

const automations = ref<Automation[]>([])
const templates = ref<AutomationTemplate[]>([])
const runsByAutomation = ref<Record<string, RunCard[]>>({})
const expandedId = ref<string | null>(null)
const goLiveError = ref<Record<string, string>>({})
const loading = ref(true)
const listFailed = ref(false)
const templatesFailed = ref(false)

/** A row whose runs cannot be read keeps "not recorded"; the others are unaffected. */
async function loadRuns(autId: string): Promise<void> {
  try {
    const { data, response } = await controlPlane.GET('/automations/{automation_id}/runs', {
      params: { path: { automation_id: autId } },
    })
    if (response.ok && data) runsByAutomation.value[autId] = data.items
  } catch {
    // Left unread.
  }
}

async function loadAutomations(): Promise<void> {
  try {
    const { data, response } = await controlPlane.GET('/automations')
    listFailed.value = !response.ok || !data
    if (response.ok && data) {
      automations.value = data.items
      for (const aut of data.items) void loadRuns(aut.id)
    }
  } catch {
    listFailed.value = true
  } finally {
    loading.value = false
  }
}

async function loadTemplates(): Promise<void> {
  try {
    const { data, response } = await controlPlane.GET('/automation-templates')
    templatesFailed.value = !response.ok || !data
    if (response.ok && data) templates.value = data.items
  } catch {
    templatesFailed.value = true
  }
}

function replaceRow(row: Automation): void {
  automations.value = automations.value.map((a) => (a.id === row.id ? row : a))
}

async function createFromTemplate(tpl: AutomationTemplate): Promise<void> {
  const budgetOwner = auth.principal?.id
  if (!budgetOwner) return
  const { data, response } = await controlPlane.POST('/automations', {
    params: { header: { 'Idempotency-Key': `aut_${Date.now()}` } },
    body: {
      name: tpl.name,
      trigger: tpl.trigger,
      // A template carries no action; triage picks the graph.
      action: { kind: 'pipeline', pipeline: 'def_issue_triage' },
      run_as: 'kroker',
      budget_owner: budgetOwner,
    },
  })
  if (response.ok && data) {
    automations.value.unshift(data)
    runsByAutomation.value[data.id] = []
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
    replaceRow(data)
    ui.toast(
      data.enabled ? 'Automation enabled' : 'Automation switched off · open items keep running',
      'done',
    )
  } else if (response.status === 412) {
    await loadAutomations()
  } else {
    ui.toast('Could not switch the automation', 'failed')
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
    replaceRow(data)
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
    ui.toast(`Run queued as ${runAsLabel(aut.run_as, auth.principal?.id)}`, 'done')
  } else {
    ui.toast('Could not start the run', 'failed')
  }
}

/** A refusal is answered by each write; this covers a request that never arrives. */
async function orToast(write: () => Promise<void>, message: string): Promise<void> {
  try {
    await write()
  } catch {
    ui.toast(message, 'failed')
  }
}

function toggleRuns(autId: string): void {
  expandedId.value = expandedId.value === autId ? null : autId
}

// The builder lives in another feature; the app hands it in through a slot.
const slots = useSlots()
const building = ref(false)
function built(): void {
  building.value = false
  ui.toast('Automation created · it starts in shadow', 'done')
  void loadAutomations()
}

onMounted(() => {
  void loadAutomations()
  void loadTemplates()
})
</script>

<template>
  <div class="automations-view" data-testid="automations-view">
    <div class="block">
      <header class="page-header">
        <div>
          <h1 class="page-title">Automations</h1>
          <p class="lede" data-testid="automations-lede">
            Agents that start on their own: on an event or a schedule. Each one runs as someone and
            on someone’s budget.
          </p>
        </div>
        <button
          type="button"
          class="new-btn"
          data-testid="new-automation"
          :disabled="!slots.builder || !auth.canJudge"
          @click="building = true"
        >
          + New automation
        </button>
      </header>

      <section class="section templates" data-testid="automation-templates">
        <span class="label">Start from a template</span>
        <p v-if="templatesFailed" class="error" data-testid="templates-error">
          The templates could not be loaded.
        </p>
        <div v-else class="templates-grid">
          <component
            :is="auth.canJudge ? 'button' : 'div'"
            v-for="tpl in templates"
            :key="tpl.name"
            :type="auth.canJudge ? 'button' : undefined"
            class="card tpl-card"
            :class="{ 'is-action': auth.canJudge }"
            :title="tpl.description ? decodeClassB(tpl.description) : undefined"
            :data-testid="`tpl-${tpl.name}`"
            @click="
              auth.canJudge && orToast(() => createFromTemplate(tpl), 'Could not create automation')
            "
          >
            <span class="card-name">{{ decodeClassB(tpl.name) }}</span>
            <span class="card-note">{{ triggerLabel(tpl.trigger) }}</span>
          </component>
        </div>
      </section>

      <section class="section" data-testid="automations-yours">
        <h2 class="section-title">Yours</h2>
        <p v-if="listFailed" class="error" data-testid="automations-error">
          The automations could not be loaded.
        </p>
        <p v-else-if="loading" class="note">Loading automations…</p>
        <p v-else-if="!automations.length" class="note" data-testid="automations-empty">
          No automations yet. Start from a template.
        </p>
        <div v-else class="table">
          <div class="grid head" data-testid="automations-yours-head">
            <span v-for="(cell, i) in HEAD" :key="i">{{ cell }}</span>
          </div>
          <div
            v-for="aut in automations"
            :key="aut.id"
            class="grid row"
            :class="{ 'is-off': !aut.enabled }"
            :data-testid="`automation-row-${aut.id}`"
          >
            <span>
              <button
                v-if="auth.canJudge"
                type="button"
                role="switch"
                class="switch"
                :aria-checked="aut.enabled"
                :aria-label="decodeClassB(aut.name)"
                :data-testid="`toggle-${aut.id}`"
                @click="orToast(() => toggleEnabled(aut), 'Could not switch the automation')"
              >
                <span class="track"><span class="knob" /></span>
              </button>
              <span v-else class="note">{{ aut.enabled ? 'On' : 'Off' }}</span>
            </span>

            <span class="cell stack">
              <span class="name-line">
                <span class="name" :title="decodeClassB(aut.name)">{{
                  decodeClassB(aut.name)
                }}</span>
                <span v-if="aut.mode === 'shadow'" class="mode" :data-testid="`mode-${aut.id}`">
                  shadow
                </span>
              </span>
              <span class="note" :data-testid="`trigger-${aut.id}`"
                >⏵ {{ triggerLabel(aut.trigger) }}</span
              >
              <button
                v-if="auth.canJudge && aut.mode === 'shadow'"
                type="button"
                class="link-btn"
                :data-testid="`golive-${aut.id}`"
                @click="orToast(() => goLive(aut), 'Could not make the automation live')"
              >
                Go live
              </button>
            </span>

            <span class="cell text" :data-testid="`then-${aut.id}`">{{
              thenLabel(aut.action, aut.mode)
            }}</span>

            <span class="cell stack" :data-testid="`runas-${aut.id}`">
              <span class="text">{{ runAsLabel(aut.run_as, auth.principal?.id) }}</span>
              <span class="note">budget {{ aut.budget_owner }}</span>
            </span>

            <span class="cell">
              <button
                type="button"
                class="last-btn"
                :aria-expanded="expandedId === aut.id"
                :data-testid="`lastrun-${aut.id}`"
                @click="toggleRuns(aut.id)"
              >
                {{ lastRunLabel(runsByAutomation[aut.id]) }}
              </button>
            </span>

            <span>
              <button
                v-if="auth.canJudge"
                type="button"
                class="run-btn"
                :data-testid="`runnow-${aut.id}`"
                @click="orToast(() => runNow(aut), 'Could not start the run')"
              >
                Run now
              </button>
            </span>

            <p v-if="goLiveError[aut.id]" class="wide error" :data-testid="`golive-err-${aut.id}`">
              {{ goLiveError[aut.id] }}
            </p>
            <div v-if="expandedId === aut.id" class="wide" :data-testid="`runs-${aut.id}`">
              <p v-if="!runsByAutomation[aut.id]" class="note">The runs could not be read.</p>
              <p v-else-if="!runsByAutomation[aut.id].length" class="note">No runs recorded yet.</p>
              <ul v-else class="runs">
                <li v-for="r in runsByAutomation[aut.id]" :key="r.id">
                  <ModeChip :mode="r.mode" :data-testid="`history-mode-chip-${r.id}`" />
                  <RouterLink :to="`/runs/${r.id}`">{{ r.id }}</RouterLink>
                  · {{ decodeClassB(r.title) }} · {{ r.outcome }}
                </li>
              </ul>
            </div>
          </div>
        </div>
      </section>

      <section class="section" data-testid="automations-from-kroker">
        <h2 class="section-title">From Kroker</h2>
        <div class="kroker-grid">
          <RouterLink
            v-for="m in MANAGED_AUTOMATIONS"
            :key="m.id"
            :to="m.to"
            class="card kroker-card is-action"
            :data-testid="`kroker-card-${m.id}`"
          >
            <span class="card-name">{{ m.name }}</span>
            <span class="what">{{ m.what }}</span>
            <span class="card-note">activity not measured</span>
          </RouterLink>
        </div>
      </section>
    </div>
    <slot name="builder" :open="building" :close="() => (building = false)" :created="built" />
  </div>
</template>

<style scoped>
.automations-view {
  flex: 1;
  min-width: 0;
  overflow: auto;
  padding: 28px 36px 48px;
}
.block {
  max-width: 1180px;
  display: flex;
  flex-direction: column;
  gap: 26px;
}
.page-header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 14px;
}
.page-title {
  margin: 0;
  font-size: var(--text-24);
  font-weight: 600;
}
.lede {
  margin: 6px 0 0;
  font-size: var(--text-13-5);
  color: var(--ink-secondary);
}
.new-btn {
  flex: none;
  padding: 8px 14px;
  border: none;
  border-radius: var(--radius-md);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font: inherit;
  font-size: var(--text-md);
  font-weight: 600;
}
.new-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.templates {
  gap: 10px;
}
.label {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.section-title {
  margin: 0;
  font-size: var(--text-16);
  font-weight: 600;
}
.templates-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}
.kroker-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}
.card {
  display: flex;
  flex-direction: column;
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  background: var(--ground-shell);
  color: var(--ink-primary);
  font: inherit;
  text-align: left;
  text-decoration: none;
}
.card.is-action {
  cursor: pointer;
}
.card.is-action:hover {
  border-color: var(--line-strong);
}
.tpl-card {
  gap: 4px;
  padding: 12px 14px;
}
.kroker-card {
  gap: 6px;
  padding: 14px 16px;
}
.card-name {
  font-size: var(--text-md);
  font-weight: 600;
}
.card-note {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.what {
  font-size: var(--text-sm);
  line-height: 1.45;
  color: var(--ink-secondary);
}
.table {
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  overflow: hidden;
}
.grid {
  display: grid;
  grid-template-columns: 52px minmax(0, 1.4fr) minmax(0, 1fr) 130px 140px 80px;
  column-gap: 12px;
  align-items: center;
}
.head {
  padding: 8px 16px;
  background: var(--ground-shell);
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.row {
  row-gap: 6px;
  padding: 10px 16px;
  border-top: 1px solid var(--line);
}
.row.is-off {
  opacity: 0.6;
}
.cell {
  min-width: 0;
  overflow-wrap: anywhere;
}
.stack {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
}
.name-line {
  display: flex;
  align-items: baseline;
  gap: 6px;
  max-width: 100%;
}
.name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--text-md);
  font-weight: 500;
}
.mode {
  flex: none;
  white-space: nowrap;
  font-size: var(--text-xs);
  color: var(--status-waiting);
}
.text {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}
.note {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.switch {
  display: flex;
  padding: 0;
  border: none;
  border-radius: var(--radius-10);
  background: none;
  cursor: pointer;
}
.track {
  position: relative;
  width: 34px;
  height: 20px;
  border-radius: var(--radius-10);
  background: var(--line-strong);
}
.knob {
  position: absolute;
  top: 3px;
  left: 3px;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: var(--ink-secondary);
}
.switch[aria-checked='true'] .track {
  background: var(--ink-primary);
}
.switch[aria-checked='true'] .knob {
  left: 17px;
  background: var(--ground-canvas);
}
.link-btn,
.last-btn {
  padding: 0;
  border: none;
  background: none;
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.link-btn {
  font-size: var(--text-xs);
  color: var(--ink-primary);
  text-decoration: underline;
}
.last-btn {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.run-btn {
  padding: 4px 9px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: none;
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-xs);
  white-space: nowrap;
  cursor: pointer;
}
.wide {
  grid-column: 2 / -1;
  margin: 0;
}
.runs {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}
.runs a {
  font-family: var(--font-mono);
  color: var(--ink-primary);
}
.error {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--status-failed);
}
</style>
