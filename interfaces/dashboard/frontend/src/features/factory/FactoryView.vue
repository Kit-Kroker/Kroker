<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import FactoryAgentsTab from './FactoryAgentsTab.vue'
import FactoryHarnessesTab from './FactoryHarnessesTab.vue'
import FactoryPipelineTab from './FactoryPipelineTab.vue'

type FactoryTab = 'pipeline' | 'agents' | 'connected-agents' | 'harnesses'

const route = useRoute()
const router = useRouter()

const scope = ref<'instance' | 'project'>('instance')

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
</script>

<template>
  <div class="factory-view" data-testid="factory-view">
    <header class="factory-header">
      <div class="title-block">
        <h1 class="page-title">Factory</h1>
        <div class="scope-switch" role="group" aria-label="Scope">
          <button
            type="button"
            class="scope-btn"
            :class="{ 'is-active': scope === 'instance' }"
            data-testid="scope-instance"
            @click="scope = 'instance'"
          >
            Instance
          </button>
          <button
            type="button"
            class="scope-btn"
            :class="{ 'is-active': scope === 'project' }"
            data-testid="scope-project"
            @click="scope = 'project'"
          >
            Project
          </button>
        </div>
      </div>

      <nav class="secondary-links" aria-label="Factory secondary views">
        <router-link to="/graphs" class="sec-link">Detailed editor</router-link>
        <router-link to="/compare" class="sec-link">Compare</router-link>
        <router-link to="/interfaces" class="sec-link">Interfaces</router-link>
      </nav>
    </header>

    <div class="tabs" role="tablist" aria-label="Factory tabs">
      <button
        type="button"
        role="tab"
        :aria-selected="activeTab === 'pipeline'"
        class="tab-btn"
        :class="{ 'is-active': activeTab === 'pipeline' }"
        data-testid="factory-tab-pipeline"
        @click="setTab('pipeline')"
      >
        Pipeline
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="activeTab === 'agents'"
        class="tab-btn"
        :class="{ 'is-active': activeTab === 'agents' }"
        data-testid="factory-tab-agents"
        @click="setTab('agents')"
      >
        Agents
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="activeTab === 'connected-agents'"
        class="tab-btn"
        :class="{ 'is-active': activeTab === 'connected-agents' }"
        data-testid="factory-tab-connected-agents"
        @click="setTab('connected-agents')"
      >
        Connected agents
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="activeTab === 'harnesses'"
        class="tab-btn"
        :class="{ 'is-active': activeTab === 'harnesses' }"
        data-testid="factory-tab-harnesses"
        @click="setTab('harnesses')"
      >
        Harnesses
      </button>
    </div>

    <div class="tab-body">
      <FactoryPipelineTab v-if="activeTab === 'pipeline'" :scope="scope" />
      <FactoryAgentsTab v-else-if="activeTab === 'agents'" :scope="scope" />
      <slot v-else-if="activeTab === 'connected-agents'" name="connected-agents" />
      <FactoryHarnessesTab v-else-if="activeTab === 'harnesses'" />
    </div>
  </div>
</template>

<style scoped>
.factory-view {
  padding: var(--space-5);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}
.factory-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-3);
}
.title-block {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}
.page-title {
  margin: 0;
  font-size: var(--text-xl);
}
.scope-switch {
  display: inline-flex;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  overflow: hidden;
}
.scope-btn {
  padding: var(--space-1) var(--space-2);
  border: none;
  background: transparent;
  color: var(--ink-secondary);
  cursor: pointer;
  font-size: var(--text-xs);
}
.scope-btn.is-active {
  background: var(--ground-raised);
  color: var(--ink-primary);
}
.secondary-links {
  display: flex;
  gap: var(--space-3);
}
.sec-link {
  color: var(--accent);
  text-decoration: none;
  font-size: var(--text-sm);
}
.tabs {
  display: flex;
  gap: var(--space-2);
  border-bottom: 1px solid var(--line);
  padding-bottom: var(--space-2);
}
.tab-btn {
  padding: var(--space-1) var(--space-3);
  border: 1px solid transparent;
  border-radius: var(--radius-sm, 6px);
  background: transparent;
  color: var(--ink-secondary);
  cursor: pointer;
  font-size: var(--text-sm);
}
.tab-btn.is-active {
  background: var(--ground-canvas);
  border-color: var(--line);
  color: var(--ink-primary);
}
</style>
