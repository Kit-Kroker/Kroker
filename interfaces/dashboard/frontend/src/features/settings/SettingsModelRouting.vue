<script setup lang="ts">
import { ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components, operations } from '../../api/generated/control-plane/schema'

type RoutingEntry = components['schemas']['RoutingEntry']
type RoutingFinding =
  operations['connections_getRouting']['responses'][200]['content']['application/json']['check']['findings'][number]

const props = defineProps<{ projectId: string | null }>()

const routing = ref<RoutingEntry[] | null>(null)
const findings = ref<RoutingFinding[]>([])
const failed = ref(false)
let round = 0

async function load(): Promise<void> {
  const mine = ++round
  routing.value = null
  findings.value = []
  failed.value = false
  if (!props.projectId) return
  try {
    const { data, response } = await controlPlane.GET('/models/routing', {
      params: { query: { project: props.projectId } },
    })
    if (mine !== round) return
    if (response.ok && data) {
      routing.value = data.items
      findings.value = data.check.findings
    } else failed.value = true
  } catch {
    if (mine === round) failed.value = true
  }
}

watch(() => props.projectId, load, { immediate: true })
</script>

<template>
  <section v-if="projectId" class="routing" data-testid="settings-model-routing">
    <h2 class="title">Model routing</h2>
    <p v-if="failed" class="s-error">Model routing could not be loaded.</p>
    <p v-else-if="!routing" class="s-note">Loading model routing…</p>
    <template v-else>
      <p v-if="findings.length" class="s-error">
        ADR-6 findings: {{ findings.map((f) => `${f.role}: ${f.detail}`).join('; ') }}
      </p>
      <table class="table" data-testid="routing-table">
        <thead>
          <tr>
            <th>Role</th>
            <th>Model</th>
            <th>Source</th>
            <th>Fallback</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in routing" :key="r.role">
            <td class="mono">{{ r.role }}</td>
            <td class="mono">{{ r.model }}</td>
            <td>{{ r.source }}</td>
            <td class="mono">{{ r.fallback ?? '—' }}</td>
          </tr>
        </tbody>
      </table>
    </template>
  </section>
</template>

<style scoped src="./settings.page.css"></style>
<style scoped>
.routing {
  max-width: 1000px;
  margin-top: 26px;
}

.title {
  margin: 0 0 10px;
  font-size: var(--text-lg);
  font-weight: 600;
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

.mono {
  font-family: var(--font-mono);
}
</style>
