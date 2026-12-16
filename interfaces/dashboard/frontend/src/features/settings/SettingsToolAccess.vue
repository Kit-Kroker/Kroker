<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components, operations } from '../../api/generated/control-plane/schema'
import { useUiStore } from '../../app/ui.store'

type AccessGrant = components['schemas']['AccessGrant']
type RoutingEntry = components['schemas']['RoutingEntry']
type AccessLevel = AccessGrant['level']

type RoutingFinding =
  operations['connections_getRouting']['responses'][200]['content']['application/json']['check']['findings'][number]

const LEVELS: AccessLevel[] = ['none', 'read', 'write', 'test', 'comment']

const props = defineProps<{
  projectId: string | null
  canEdit: boolean
}>()

const ui = useUiStore()
const grants = ref<AccessGrant[]>([])
const accessEtag = ref('"0"')
const routing = ref<RoutingEntry[]>([])
const routingFindings = ref<RoutingFinding[]>([])
const routingEtag = ref('"0"')
const loading = ref(false)

async function load(): Promise<void> {
  if (!props.projectId) return
  loading.value = true
  try {
    const [accRes, rtgRes] = await Promise.all([
      controlPlane.GET('/projects/{project_id}/agent-access', {
        params: { path: { project_id: props.projectId } },
      }),
      controlPlane.GET('/models/routing', {
        params: { query: { project: props.projectId } },
      }),
    ])
    if (accRes.response.ok && accRes.data) {
      grants.value = accRes.data.items
      accessEtag.value = accRes.data.etag
    }
    if (rtgRes.response.ok && rtgRes.data) {
      routing.value = rtgRes.data.items
      routingFindings.value = rtgRes.data.check.findings
      routingEtag.value = rtgRes.data.etag
    }
  } finally {
    loading.value = false
  }
}

async function updateLevel(idx: number, level: AccessLevel): Promise<void> {
  if (!props.projectId) return
  const next = grants.value.map((g, i) => (i === idx ? { ...g, level } : g))
  const { data, response } = await controlPlane.PUT('/projects/{project_id}/agent-access', {
    params: {
      path: { project_id: props.projectId },
      header: { 'If-Match': accessEtag.value },
    },
    body: { items: next },
  })
  if (response.ok && data) {
    grants.value = data.items
    accessEtag.value = data.etag
    ui.toast('Agent tool access updated', 'done')
  }
}

watch(
  () => props.projectId,
  () => {
    void load()
  },
)

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="settings-panel" data-testid="settings-tool-access">
    <h2 class="section-title">Tool access &amp; model routing</h2>
    <p v-if="!projectId" class="muted">Select a project to manage tool access and routing.</p>
    <p v-else-if="loading" class="muted">Loading…</p>
    <template v-else>
      <h3 class="sub-title">Agent access matrix</h3>
      <table class="table" data-testid="tool-access-table">
        <thead>
          <tr>
            <th>Agent role</th>
            <th>Tool</th>
            <th>Level</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(g, idx) in grants" :key="`${g.agent_role}-${g.tool}`">
            <td class="mono">{{ g.agent_role }}</td>
            <td class="mono">{{ g.tool }}</td>
            <td>
              <select
                v-if="canEdit"
                :value="g.level"
                class="select"
                :data-testid="`access-${g.agent_role}-${g.tool}`"
                @change="
                  updateLevel(idx, ($event.target as HTMLSelectElement).value as AccessLevel)
                "
              >
                <option v-for="lv in LEVELS" :key="lv" :value="lv">{{ lv }}</option>
              </select>
              <span v-else class="mono">{{ g.level }}</span>
            </td>
          </tr>
        </tbody>
      </table>

      <h3 class="sub-title">Model routing</h3>
      <p v-if="routingFindings.length" class="err-text">
        ADR-6 findings: {{ routingFindings.map((f) => `${f.role}: ${f.detail}`).join('; ') }}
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
  </div>
</template>

<style scoped>
.settings-panel {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.section-title {
  margin: 0;
  font-size: var(--text-lg);
}
.sub-title {
  margin: var(--space-2) 0 0;
  font-size: var(--text-md);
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
.select {
  padding: 2px var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  color: var(--ink-primary);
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
