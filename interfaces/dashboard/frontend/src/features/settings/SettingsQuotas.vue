<script setup lang="ts">
import { ref, watch } from 'vue'
import { QuotaBar } from '@kroker/ui'
import { controlPlane, dataPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlaneComponents } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'

type QuotaSetting = components['schemas']['QuotaSetting']
type QuotaUsageItem = DataPlaneComponents['schemas']['QuotaUsageItem']

const props = defineProps<{
  projectId: string | null
  canEdit: boolean
}>()

const auth = useAuthStore()
const ui = useUiStore()

const items = ref<QuotaSetting[]>([])
const usageItems = ref<QuotaUsageItem[]>([])
const etag = ref<string>('"0"')
const loading = ref(false)
const saving = ref(false)
const error = ref<string | null>(null)

function matchingUsage(scope: string): QuotaUsageItem | null {
  const parts = scope.split('.')
  const counter = parts[1] ?? scope
  return usageItems.value.find((u) => u.counter === counter || scope.endsWith(u.counter)) ?? null
}

async function loadQuotas(): Promise<void> {
  if (!props.projectId) {
    items.value = []
    usageItems.value = []
    return
  }
  loading.value = true
  error.value = null
  try {
    const res = await controlPlane.GET('/projects/{project_id}/quotas', {
      params: { path: { project_id: props.projectId } },
    })
    if (!res.response.ok || !res.data) {
      error.value = res.error?.detail ?? res.error?.title ?? 'Could not load project quotas'
      items.value = []
    } else {
      items.value = res.data.items.map((item) => ({ ...item }))
      etag.value = res.response.headers.get('etag') ?? res.data.etag
    }

    await auth.ensureGatewayToken()
    const usageRes = await dataPlane.GET('/quotas/usage', {
      params: { query: { project: props.projectId } },
    })
    if (usageRes.response.ok && usageRes.data) {
      usageItems.value = usageRes.data.items
    } else {
      usageItems.value = []
    }
  } finally {
    loading.value = false
  }
}

async function saveQuotas(): Promise<void> {
  if (!props.projectId || !props.canEdit) return
  saving.value = true
  error.value = null
  try {
    const res = await controlPlane.PUT('/projects/{project_id}/quotas', {
      params: {
        path: { project_id: props.projectId },
        header: { 'If-Match': etag.value },
      },
      body: {
        items: items.value.map((item) => ({
          scope: item.scope,
          limit: Number(item.limit),
          value: Number(item.value),
        })),
      },
    })
    if (res.response.status === 412) {
      error.value = 'Quotas changed elsewhere (stale ETag). Reloaded current values.'
      await loadQuotas()
      return
    }
    if (!res.response.ok || !res.data) {
      error.value = res.error?.detail ?? res.error?.title ?? 'Could not save quotas'
      return
    }
    items.value = res.data.items.map((item) => ({ ...item }))
    etag.value = res.response.headers.get('etag') ?? res.data.etag
    ui.toast('Project quotas saved', 'done')
  } finally {
    saving.value = false
  }
}

watch(
  () => props.projectId,
  () => {
    void loadQuotas()
  },
  { immediate: true },
)
</script>

<template>
  <section class="settings-section" data-testid="settings-quotas">
    <h2 class="section-title">Quotas</h2>
    <p class="quota-note" data-testid="quotas-note">
      Quotas are counted per session. Lab quota is spent only after anti-gaming gates pass. An agent
      over quota receives "wait" with when to retry rather than a hard error.
    </p>

    <p v-if="!projectId" class="muted">Select a project to view quotas.</p>
    <p v-else-if="loading" class="muted">Loading quotas…</p>
    <template v-else>
      <p v-if="error" class="err" data-testid="quotas-error">{{ error }}</p>
      <table v-if="items.length > 0" class="table">
        <thead>
          <tr>
            <th>Scope</th>
            <th>Limit</th>
            <th>Value</th>
            <th>Used today</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in items" :key="row.scope" :data-testid="`quota-row-${row.scope}`">
            <td class="mono">{{ row.scope }}</td>
            <td>{{ row.limit }}</td>
            <td>
              <input
                v-if="canEdit"
                v-model.number="row.value"
                type="number"
                min="0"
                class="num-input"
                :aria-label="`Value for ${row.scope}`"
                :data-testid="`quota-input-${row.scope}`"
              />
              <span v-else>{{ row.value }}</span>
            </td>
            <td class="usage-cell">
              <QuotaBar
                v-if="matchingUsage(row.scope)"
                :label="matchingUsage(row.scope)!.counter"
                :used="matchingUsage(row.scope)!.used"
                :limit="matchingUsage(row.scope)!.limit ?? row.limit"
              />
              <span v-else class="muted">0 / {{ row.limit }}</span>
            </td>
          </tr>
        </tbody>
      </table>

      <div v-if="canEdit && items.length > 0" class="actions-row">
        <button
          type="button"
          class="btn-primary"
          :disabled="saving"
          data-testid="quotas-save"
          @click="saveQuotas"
        >
          {{ saving ? 'Saving…' : 'Save quotas' }}
        </button>
      </div>
    </template>
  </section>
</template>

<style scoped>
.section-title {
  margin: 0 0 var(--space-2);
  font-size: var(--text-lg);
}

.quota-note,
.muted {
  margin: 0 0 var(--space-3);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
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
  vertical-align: middle;
}

.mono {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}

.num-input {
  width: 110px;
  padding: 4px 6px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font: inherit;
}

.usage-cell {
  min-width: 180px;
}

.actions-row {
  margin-top: var(--space-3);
}

.btn-primary {
  padding: 6px 12px;
  border: 0;
  border-radius: var(--radius-sm);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-size: var(--text-xs);
  font-weight: 500;
  cursor: pointer;
}

.err {
  margin: 0 0 var(--space-2);
  font-size: var(--text-xs);
  color: var(--status-failed);
}
</style>
