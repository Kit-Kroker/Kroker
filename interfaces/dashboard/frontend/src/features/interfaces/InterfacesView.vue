<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'

type InterfacesViewData = components['schemas']['InterfacesView']

const data = ref<InterfacesViewData | null>(null)
const failed = ref(false)

onMounted(async () => {
  try {
    const res = await controlPlane.GET('/interfaces')
    if (res.error || !res.data) {
      failed.value = true
      return
    }
    data.value = res.data
  } catch {
    failed.value = true
  }
})
</script>

<template>
  <section class="if page" data-testid="if-view">
    <header class="head">
      <h1>Interfaces</h1>
      <p class="desc">
        Secondary view, superseded by
        <RouterLink to="/factory?tab=harnesses" data-testid="if-harnesses-link">
          Harnesses
        </RouterLink>
        in the Factory.
      </p>
    </header>

    <div v-if="failed" class="empty" data-testid="if-error">
      interfaces read failed — retry in a moment
    </div>
    <div v-else-if="!data" class="empty" data-testid="if-loading">loading…</div>
    <template v-else>
      <div class="notice" data-testid="if-superseded-notice">
        Superseded by: <strong>{{ data.superseded_by }}</strong>
      </div>
      <table v-if="data.interfaces.length > 0" class="table" data-testid="if-table">
        <thead>
          <tr>
            <th>Name</th>
            <th>Kind</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="iface in data.interfaces" :key="iface.name" data-testid="if-row">
            <td>{{ iface.name }}</td>
            <td class="kind">{{ iface.kind }}</td>
          </tr>
        </tbody>
      </table>
      <div v-else class="empty">No interfaces listed.</div>
    </template>
  </section>
</template>

<style scoped>
.if {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 20px;
}
.head h1 {
  font-family: var(--font-sans);
  font-size: 16px;
  font-weight: 600;
  color: var(--ink-primary);
  margin: 0;
}
.desc {
  font-family: var(--font-sans);
  font-size: 13px;
  color: var(--ink-muted);
  margin: 4px 0 0;
}
.desc a {
  color: var(--accent);
}
.notice {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--ink-secondary);
  padding: 8px 12px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: var(--ground-1);
  max-width: 480px;
}
.table {
  width: 100%;
  max-width: 480px;
  border-collapse: collapse;
  font-family: var(--font-mono);
  font-size: 12px;
}
.table th {
  text-align: left;
  color: var(--ink-muted);
  font-weight: 500;
  font-size: 11px;
  padding: 6px 10px;
  border-bottom: 1px solid var(--line);
}
.table td {
  padding: 8px 10px;
  border-bottom: 1px solid var(--line);
  color: var(--ink-primary);
}
.kind {
  color: var(--ink-secondary);
}
.empty {
  color: var(--ink-muted);
  font-size: 13px;
}
</style>
