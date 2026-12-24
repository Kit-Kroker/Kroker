<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { controlPlane } from '../../api/clients'
import { useAuthStore } from '../../app/auth.store'
import { useCapabilitiesStore } from '../../app/capabilities.store'
import { useShellStore } from '../../app/shell.store'
import { tabCount } from './factory.adapter'
import FactoryAgentsTab from './FactoryAgentsTab.vue'
import FactoryHarnessesTab from './FactoryHarnessesTab.vue'
import { listed } from './harnesses.adapter'
import FactoryPipelineTab from './FactoryPipelineTab.vue'

type FactoryTab = 'pipeline' | 'agents' | 'connected-agents' | 'harnesses'

const route = useRoute()
const router = useRouter()

const auth = useAuthStore()
const caps = useCapabilitiesStore()
const shell = useShellStore()

const TABS: Array<{ id: FactoryTab; label: string }> = [
  { id: 'pipeline', label: 'Pipeline' },
  { id: 'agents', label: 'Agents' },
  { id: 'connected-agents', label: 'Connected agents' },
  { id: 'harnesses', label: 'Harnesses' },
]

const project = computed(
  () =>
    (auth.projects.find((p) => p.project.id === auth.selectedProjectId) ?? auth.projects[0])
      ?.project,
)
const chosenScope = ref<'instance' | 'project'>('project')
const scope = computed(() => (project.value ? chosenScope.value : 'instance'))

const instanceLabel = computed(() => {
  const kind = caps.isCommunity ? 'instance' : 'company'
  if (shell.companyName) return `${shell.companyName} · ${kind}`
  return caps.isCommunity ? 'Instance' : 'Company'
})
const where = computed(() =>
  scope.value === 'project' && project.value
    ? project.value.name
    : shell.companyName || 'this instance',
)

const activeTab = computed<FactoryTab>(() => {
  const q = route.query.tab
  if (q === 'agents' || q === 'connected-agents' || q === 'harnesses' || q === 'pipeline') {
    return q
  }
  return 'pipeline'
})

function setTab(tab: FactoryTab): void {
  void router.replace({ path: '/factory', query: { ...route.query, tab } })
}

// The tab counts; a read that fails shows no number.
const counts = ref<Partial<Record<FactoryTab, string>>>({})
let latest = 0

async function loadCounts(): Promise<void> {
  const read = ++latest
  counts.value = {}
  const put = async (tab: FactoryTab, count: () => Promise<string | null>) => {
    try {
      const text = await count()
      if (read === latest && text !== null) counts.value = { ...counts.value, [tab]: text }
    } catch {
      // no number for this tab
    }
  }
  await Promise.all([
    put('pipeline', async () => {
      const { data } = await controlPlane.GET('/pipelines', {
        params: { query: scope.value === 'instance' ? { scope: 'instance' } : {} },
      })
      return data ? tabCount(data.items, data.next_cursor) : null
    }),
    put('agents', async () => {
      const { data } = await controlPlane.GET('/agents')
      return data ? tabCount(data.items, data.next_cursor) : null
    }),
    put('connected-agents', async () => {
      const { data } = await controlPlane.GET('/agent-connections')
      if (!data) return null
      const selected = auth.selectedProjectId
      const items = selected ? data.items.filter((c) => c.project.id === selected) : data.items
      return tabCount(items, data.page.next_cursor)
    }),
    put('harnesses', async () => {
      const { data } = await controlPlane.GET('/harnesses')
      return data ? tabCount(listed(data.items), data.next_cursor) : null
    }),
  ])
}

watch([activeTab, scope, () => auth.selectedProjectId], () => void loadCounts(), {
  immediate: true,
})
</script>

<template>
  <div class="factory-view" data-testid="factory-view">
    <header class="factory-header">
      <div class="title-row">
        <div>
          <h1 class="page-title">Factory</h1>
          <p class="lede" data-testid="factory-lede">
            How work gets done in {{ where }}: the pipeline work follows and the agents that do each
            step.
          </p>
        </div>
        <span class="grow" />
        <span class="configuring">Configuring</span>
        <div class="scope-switch" role="group" aria-label="Scope">
          <button
            type="button"
            class="scope-btn"
            :aria-pressed="scope === 'instance'"
            data-testid="scope-instance"
            @click="chosenScope = 'instance'"
          >
            {{ instanceLabel }}
          </button>
          <button
            v-if="project"
            type="button"
            class="scope-btn"
            :aria-pressed="scope === 'project'"
            data-testid="scope-project"
            @click="chosenScope = 'project'"
          >
            {{ project.name }} · project
          </button>
        </div>
      </div>

      <div class="tab-row">
        <div class="tabs" role="tablist" aria-label="Factory tabs">
          <button
            v-for="tab in TABS"
            :key="tab.id"
            type="button"
            role="tab"
            class="tab-btn"
            :aria-selected="activeTab === tab.id"
            :data-testid="`factory-tab-${tab.id}`"
            @click="setTab(tab.id)"
          >
            {{ tab.label }}
            <span
              v-if="counts[tab.id] !== undefined"
              class="count"
              :data-testid="`factory-count-${tab.id}`"
              >{{ counts[tab.id] }}</span
            >
          </button>
        </div>
        <nav class="secondary-links" aria-label="Factory secondary views">
          <router-link to="/graphs" class="sec-link">Detailed editor</router-link>
          <router-link to="/compare" class="sec-link">Compare</router-link>
          <router-link to="/interfaces" class="sec-link">Interfaces</router-link>
        </nav>
      </div>
    </header>

    <div class="tab-body" :class="{ 'is-padded': activeTab === 'connected-agents' }">
      <FactoryPipelineTab
        v-if="activeTab === 'pipeline'"
        :scope="scope"
        :project-id="project?.id ?? null"
        @changed="loadCounts"
      />
      <FactoryAgentsTab
        v-else-if="activeTab === 'agents'"
        :scope="scope"
        :project-id="project?.id ?? null"
      />
      <slot v-else-if="activeTab === 'connected-agents'" name="connected-agents" />
      <FactoryHarnessesTab v-else-if="activeTab === 'harnesses'" @changed="loadCounts" />
    </div>
  </div>
</template>

<style scoped>
.factory-view {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.factory-header {
  flex: none;
  padding: 24px 36px 0;
}

.title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 16px;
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

.grow {
  flex: 1;
}

.configuring {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.scope-switch {
  display: flex;
  gap: 2px;
  padding: 3px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-raised);
}

.scope-btn {
  padding: 6px 12px;
  border: none;
  border-radius: var(--radius-6);
  background: none;
  color: var(--ink-secondary);
  font: inherit;
  font-size: var(--text-md);
  font-weight: 500;
  cursor: pointer;
}

.scope-btn[aria-pressed='true'] {
  background: var(--ink-primary);
  color: var(--ink-inverse);
}

.tab-row {
  display: flex;
  flex-wrap: wrap;
  row-gap: 8px;
  margin-top: 20px;
}

.tabs {
  display: flex;
  flex: 1;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 22px;
  border-bottom: 1px solid var(--line);
}

.tab-btn {
  display: flex;
  align-items: baseline;
  gap: 6px;
  padding: 0 0 10px;
  border: none;
  border-bottom: 2px solid transparent;
  background: none;
  color: var(--ink-secondary);
  font: inherit;
  font-size: var(--text-14);
  cursor: pointer;
}

.tab-btn[aria-selected='true'] {
  border-bottom-color: var(--ink-primary);
  color: var(--ink-primary);
  font-weight: 600;
}

.count {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.secondary-links {
  display: flex;
  align-items: flex-end;
  gap: var(--space-3);
  padding: 0 0 10px 22px;
  border-bottom: 1px solid var(--line);
}

.sec-link {
  font-size: var(--text-sm);
  color: var(--ink-muted);
  text-decoration: none;
}

.tab-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
}

.tab-body.is-padded {
  padding: 18px 36px 32px;
}
</style>
