<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import AgentBuilderModal from './AgentBuilderModal.vue'

type Agent = components['schemas']['Agent']
type AgentConfig = components['schemas']['AgentConfig']
type AgentDraft = components['schemas']['AgentDraft']
type AgentDryRunResult = components['schemas']['AgentDryRunResult']

const CHECK_TEMPLATES = new Set(['reviewer', 'qa', 'merge_verdict', 'risk'])
const CODE_TEMPLATES = new Set(['dev', 'test', 'devops'])

const WHAT_WILL_RUN_LABELS: Record<string, string> = {
  same_family_as_dev: "Checks never run on dev's model family (ADR-6)",
  thin_prompt: 'Prompt under 100 words',
  no_eval_cases: 'No eval cases attached',
  cursor_enforces_no_access_rules: 'Cursor enforces no access rules',
  opencode_cannot_ask_person: 'OpenCode cannot ask a person',
  no_budget: 'No budget set',
}

const props = defineProps<{
  scope: 'instance' | 'project'
}>()

const auth = useAuthStore()
const ui = useUiStore()

const agents = ref<Agent[]>([])
const selectedAgentId = ref<string | null>(null)
const config = ref<AgentConfig | null>(null)
const draft = ref<AgentDraft | null>(null)
const dryRun = ref<AgentDryRunResult | null>(null)
const searchQuery = ref('')
const builderOpen = ref(false)
const measurementId = ref<string | null>(null)
const confirmUnmeasured = ref(false)
const loading = ref(false)

function groupOf(agent: Agent): 'Check' | 'Write' | 'Change code' {
  if (CHECK_TEMPLATES.has(agent.template)) return 'Check'
  if (CODE_TEMPLATES.has(agent.template)) return 'Change code'
  return 'Write'
}

const filteredAgents = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  if (!q) return agents.value
  return agents.value.filter(
    (a) => a.name.toLowerCase().includes(q) || a.template.toLowerCase().includes(q),
  )
})

const groupedAgents = computed(() => {
  const groups: { title: 'Check' | 'Write' | 'Change code'; items: Agent[] }[] = [
    { title: 'Check', items: [] },
    { title: 'Write', items: [] },
    { title: 'Change code', items: [] },
  ]
  for (const agent of filteredAgents.value) {
    const g = groups.find((x) => x.title === groupOf(agent))
    if (g) g.items.push(agent)
  }
  return groups
})

const selectedAgent = computed(
  () => agents.value.find((a) => a.id === selectedAgentId.value) ?? agents.value[0] ?? null,
)

async function loadAgents(): Promise<void> {
  loading.value = true
  try {
    const { data, response } = await controlPlane.GET('/agents')
    if (response.ok && data) {
      agents.value = data.items
      if (!selectedAgentId.value && data.items[0]) {
        selectedAgentId.value = data.items[0].id
      }
    }
  } finally {
    loading.value = false
  }
}

async function loadAgentDetail(): Promise<void> {
  const id = selectedAgentId.value
  if (!id) return
  dryRun.value = null
  const projectQuery =
    props.scope === 'project' && auth.selectedProjectId ? auth.selectedProjectId : undefined
  const scopeQuery = props.scope === 'project' ? 'project' : 'instance'
  const [cfgRes, draftRes] = await Promise.all([
    controlPlane.GET('/agents/{agent_id}/config', {
      params: {
        path: { agent_id: id },
        ...(projectQuery ? { query: { project: projectQuery } } : {}),
      },
    }),
    controlPlane.GET('/agents/{agent_id}/draft', {
      params: { path: { agent_id: id }, query: { scope: scopeQuery } },
    }),
  ])
  config.value = cfgRes.response.ok && cfgRes.data ? cfgRes.data : null
  draft.value = draftRes.response.ok && draftRes.data ? draftRes.data : null
}

async function updateField(field: string, value: unknown): Promise<void> {
  if (!selectedAgent.value) return
  const scopeQuery = props.scope === 'project' ? 'project' : 'instance'
  const { data, response } = await controlPlane.PATCH('/agents/{agent_id}/draft', {
    params: {
      path: { agent_id: selectedAgent.value.id },
      query: { scope: scopeQuery },
      header: { 'If-Match': draft.value?.etag ?? '"0"' },
    },
    body: { changes: [{ field, value }] },
  })
  if (response.ok && data) {
    draft.value = data
    ui.toast(`Updated ${field} in draft`, 'done')
  } else {
    ui.toast('Could not update agent draft', 'failed')
  }
}

async function discardDraft(): Promise<void> {
  if (!selectedAgent.value || !draft.value) return
  const scopeQuery = props.scope === 'project' ? 'project' : 'instance'
  const { response } = await controlPlane.DELETE('/agents/{agent_id}/draft', {
    params: {
      path: { agent_id: selectedAgent.value.id },
      query: { scope: scopeQuery },
      header: { 'If-Match': draft.value.etag },
    },
  })
  if (response.ok) {
    draft.value = null
    measurementId.value = null
    confirmUnmeasured.value = false
    ui.toast('Agent draft discarded', 'done')
    await loadAgentDetail()
  }
}

async function measureDraft(): Promise<void> {
  if (!selectedAgent.value) return
  const { data, response } = await controlPlane.POST('/agents/{agent_id}/draft/measure', {
    params: {
      path: { agent_id: selectedAgent.value.id },
      header: { 'Idempotency-Key': `agm_${Date.now()}` },
    },
  })
  if (response.ok && data) {
    measurementId.value = data.id
    ui.toast('Agent measurement started', 'done')
  }
}

async function publishDraft(): Promise<void> {
  if (!selectedAgent.value) return
  if (!measurementId.value && !confirmUnmeasured.value) return
  const body: components['schemas']['AgentPublishRequest'] = measurementId.value
    ? { measurement_id: measurementId.value }
    : { unmeasured: true }
  const { response } = await controlPlane.POST('/agents/{agent_id}/publish', {
    params: {
      path: { agent_id: selectedAgent.value.id },
      header: { 'Idempotency-Key': `agp_${Date.now()}` },
    },
    body,
  })
  if (response.ok) {
    draft.value = null
    measurementId.value = null
    confirmUnmeasured.value = false
    ui.toast('Agent published', 'done')
    await loadAgents()
    await loadAgentDetail()
  }
}

async function runDryRun(): Promise<void> {
  if (!selectedAgent.value) return
  const { data, response } = await controlPlane.POST('/agents/{agent_id}/dry-run', {
    params: {
      path: { agent_id: selectedAgent.value.id },
      header: { 'Idempotency-Key': `agdry_${Date.now()}` },
    },
  })
  if (response.ok && data) {
    dryRun.value = data
  }
}

watch([selectedAgentId, () => props.scope], () => {
  void loadAgentDetail()
})

onMounted(async () => {
  await loadAgents()
  await loadAgentDetail()
})
</script>

<template>
  <div class="agents-tab" data-testid="factory-agents-tab">
    <aside class="agents-sidebar">
      <div class="sidebar-top">
        <input
          v-model="searchQuery"
          type="search"
          class="input"
          placeholder="Search agents…"
          data-testid="agents-search"
        />
        <button
          v-if="auth.canJudge"
          type="button"
          class="btn btn-primary"
          data-testid="new-agent-btn"
          @click="builderOpen = true"
        >
          + New
        </button>
      </div>

      <div v-for="group in groupedAgents" :key="group.title" class="agent-group">
        <div class="group-title">{{ group.title }}</div>
        <button
          v-for="ag in group.items"
          :key="ag.id"
          type="button"
          class="agent-item"
          :class="{ 'is-active': selectedAgent?.id === ag.id }"
          :data-testid="`agent-item-${ag.id}`"
          @click="selectedAgentId = ag.id"
        >
          <span>{{ ag.name }}</span>
          <span class="chip">{{ ag.runtime }}</span>
        </button>
      </div>
    </aside>

    <section v-if="selectedAgent" class="agent-detail" data-testid="agent-detail">
      <header class="detail-head">
        <div>
          <h2 class="detail-title">{{ selectedAgent.name }}</h2>
          <div class="chips">
            <span class="chip">template: {{ selectedAgent.template }}</span>
            <span class="chip">runtime: {{ selectedAgent.runtime }}</span>
            <span class="chip">scope: {{ props.scope }}</span>
          </div>
        </div>
        <div class="head-actions">
          <button type="button" class="btn" data-testid="agent-dry-run-btn" @click="runDryRun">
            Test on last 5 runs
          </button>
        </div>
      </header>

      <div v-if="draft && auth.canJudge" class="draft-bar" data-testid="agent-draft-bar">
        <span>Draft · {{ draft.changes.length }} changes</span>
        <div class="draft-actions">
          <button type="button" class="btn" @click="discardDraft">Discard</button>
          <button type="button" class="btn" @click="measureDraft">Measure</button>
          <label v-if="!measurementId" class="unmeasured-check">
            <input v-model="confirmUnmeasured" type="checkbox" />
            Publish unmeasured
          </label>
          <button
            type="button"
            class="btn btn-primary"
            :disabled="!measurementId && !confirmUnmeasured"
            @click="publishDraft"
          >
            Publish
          </button>
        </div>
      </div>

      <div
        v-if="config?.what_will_run?.length"
        class="warnings-box"
        data-testid="agent-what-will-run"
      >
        <strong>What will run · checks</strong>
        <ul>
          <li v-for="w in config.what_will_run" :key="w">
            {{ WHAT_WILL_RUN_LABELS[w] ?? w }}
          </li>
        </ul>
      </div>

      <table v-if="config" class="table" data-testid="agent-config-table">
        <thead>
          <tr>
            <th>Field</th>
            <th>Effective value</th>
            <th>Source</th>
            <th v-if="auth.canJudge">Action</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="f in config.fields" :key="f.name" :data-testid="`config-field-${f.name}`">
            <td class="mono">{{ f.name }}</td>
            <td>{{ String(f.value) }}</td>
            <td>
              <span class="chip">{{ f.source }}</span>
            </td>
            <td v-if="auth.canJudge">
              <button v-if="f.reset" type="button" class="btn" @click="updateField(f.name, null)">
                {{ f.reset }}
              </button>
            </td>
          </tr>
        </tbody>
      </table>

      <section v-if="dryRun" class="dry-run-box" data-testid="agent-dry-run-results">
        <h3>Read-only replay</h3>
        <ul class="dry-list">
          <li v-for="r in dryRun.runs" :key="r.run" class="dry-row">
            <span class="mono">{{ r.run }}</span>
            <span class="chip">{{ r.verdict }}</span>
            <span>{{ r.detail }}</span>
          </li>
        </ul>
      </section>
    </section>

    <AgentBuilderModal
      :open="builderOpen"
      mode="agent"
      :agent-id="selectedAgent?.id ?? 'def_reviewer'"
      @close="builderOpen = false"
      @saved="loadAgents"
    />
  </div>
</template>

<style scoped>
.agents-tab {
  display: grid;
  grid-template-columns: 260px 1fr;
  gap: var(--space-4);
  align-items: start;
}
.agents-sidebar {
  background: var(--ground-canvas);
  border: 1px solid var(--line);
  border-radius: var(--radius-md, 8px);
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.sidebar-top {
  display: flex;
  gap: var(--space-2);
}
.agent-group {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}
.group-title {
  font-size: var(--text-xs);
  color: var(--ink-muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
.agent-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-2);
  border: 1px solid transparent;
  border-radius: var(--radius-sm, 6px);
  background: transparent;
  color: var(--ink-primary);
  cursor: pointer;
  text-align: left;
  font-size: var(--text-sm);
}
.agent-item.is-active {
  background: var(--ground-raised);
  border-color: var(--accent);
}
.agent-detail {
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
  gap: var(--space-3);
}
.detail-title {
  margin: 0 0 var(--space-1) 0;
  font-size: var(--text-lg);
}
.chips {
  display: flex;
  gap: var(--space-2);
  flex-wrap: wrap;
}
.chip {
  font-size: var(--text-xs);
  padding: 2px 8px;
  border-radius: var(--radius-sm, 4px);
  border: 1px solid var(--line);
  background: var(--ground-raised);
}
.draft-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--accent);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
}
.draft-actions {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}
.unmeasured-check {
  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
  font-size: var(--text-xs);
}
.warnings-box {
  padding: var(--space-3);
  border: 1px solid var(--status-waiting);
  border-radius: var(--radius-sm, 6px);
  font-size: var(--text-sm);
}
.warnings-box ul {
  margin: var(--space-1) 0 0 var(--space-4);
  padding: 0;
}
.table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-sm);
}
.table th,
.table td {
  text-align: left;
  padding: var(--space-2);
  border-bottom: 1px solid var(--line);
}
.dry-run-box {
  border-top: 1px solid var(--line);
  padding-top: var(--space-3);
}
.dry-list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.dry-row {
  display: grid;
  grid-template-columns: auto auto 1fr;
  gap: var(--space-2);
  font-size: var(--text-xs);
}
.input {
  width: 100%;
  padding: var(--space-1) var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  color: var(--ink-primary);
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
.mono {
  font-family: var(--font-mono);
}
</style>
