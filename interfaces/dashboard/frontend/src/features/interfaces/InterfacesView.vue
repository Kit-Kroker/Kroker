<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { PageHeader } from '@kroker/ui'
import { computed, onMounted, ref } from 'vue'
import CheckMatrix from '@kroker/ui/components/check_matrix/CheckMatrix.vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { matrixFrom } from './interfaces.adapter'

type InterfacesViewData = components['schemas']['InterfacesView']
type Harness = components['schemas']['Harness']

const listed = ref<InterfacesViewData | null>(null)
const listFailed = ref(false)
const harnesses = ref<Harness[] | null>(null)
const harnessesFailed = ref(false)

const matrix = computed(() => (harnesses.value ? matrixFrom(harnesses.value) : null))

async function loadList(): Promise<void> {
  try {
    const { data, error } = await controlPlane.GET('/interfaces')
    if (error || !data) listFailed.value = true
    else listed.value = data
  } catch {
    listFailed.value = true
  }
}

async function loadHarnesses(): Promise<void> {
  try {
    const { data, error } = await controlPlane.GET('/harnesses')
    if (error || !data) harnessesFailed.value = true
    else harnesses.value = data.items
  } catch {
    harnessesFailed.value = true
  }
}

onMounted(() => {
  void loadList()
  void loadHarnesses()
})
</script>

<template>
  <main class="view" data-testid="if-view">
    <PageHeader class="page-head" title="Interfaces">
      <template #subtitle>
        Who can fill the developer slot (PipelineConfig.roles.dev), and what Kroker controls on each
        harness in the catalog.
      </template>
    </PageHeader>
    <p class="notice" data-testid="if-superseded-notice">
      Superseded by harnesses:
      <RouterLink to="/factory?tab=harnesses" data-testid="if-harnesses-link"
        >Factory → Harnesses</RouterLink
      >
      installs and pins them.
    </p>

    <div class="content">
      <StateNote kind="error" v-if="harnessesFailed" data-testid="if-harness-error">
        The harness catalog could not be loaded.
      </StateNote>
      <StateNote kind="loading" v-else-if="!matrix">loading…</StateNote>
      <StateNote kind="empty" v-else-if="matrix.rows.length === 0" data-testid="if-harness-empty">
        No harnesses in the catalog.
      </StateNote>
      <CheckMatrix
        v-else
        lead="Harness"
        :columns="matrix.columns"
        :rows="matrix.rows"
        :facts="matrix.facts"
      />

      <h2>Graph interfaces</h2>
      <StateNote kind="error" v-if="listFailed" data-testid="if-error">
        interfaces read failed — retry in a moment
      </StateNote>
      <StateNote kind="loading" v-else-if="!listed" data-testid="if-loading">loading…</StateNote>
      <StateNote kind="empty" v-else-if="listed.interfaces.length === 0"
        >No interfaces listed.</StateNote
      >
      <ul v-else class="list">
        <li v-for="iface in listed.interfaces" :key="iface.name" data-testid="if-row">
          <span>{{ iface.name }}</span>
          <span class="kind">{{ iface.kind }}</span>
        </li>
      </ul>
    </div>
  </main>
</template>

<style scoped>
.view {
  height: 100%;
  box-sizing: border-box;
  overflow: auto;
  padding: 28px 36px 40px;
}
.page-head {
  margin-bottom: 4px;
}

.page-head :deep(.subtitle) {
  max-width: 980px;
  line-height: 1.5;
}
.notice {
  margin: 0 0 22px;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.notice a {
  color: var(--ink-primary);
}
.content {
  max-width: 1560px;
}
h2 {
  margin: 34px 0 var(--space-2);
  font-size: 16px;
  font-weight: 600;
  color: var(--ink-primary);
}
.list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  max-width: 480px;
}
.list li {
  display: flex;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-2) 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-shell);
  font: var(--text-sm) / 1.4 var(--font-mono);
  color: var(--ink-primary);
}
.kind {
  color: var(--ink-secondary);
}
</style>
