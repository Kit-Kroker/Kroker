<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'

type Harness = components['schemas']['Harness']

const auth = useAuthStore()
const ui = useUiStore()

const harnesses = ref<Harness[]>([])
const loading = ref(false)
const installingId = ref<string | null>(null)

async function loadHarnesses(): Promise<void> {
  loading.value = true
  try {
    const { data, response } = await controlPlane.GET('/harnesses')
    if (response.ok && data) {
      harnesses.value = data.items
    }
  } finally {
    loading.value = false
  }
}

async function installHarness(harnessId: string): Promise<void> {
  installingId.value = harnessId
  try {
    const { data, response } = await controlPlane.POST('/harnesses/{harness_id}/install', {
      params: {
        path: { harness_id: harnessId },
        header: { 'Idempotency-Key': `har_${harnessId}_${Date.now()}` },
      },
    })
    if (response.ok && data) {
      harnesses.value = harnesses.value.map((h) => (h.id === harnessId ? data : h))
      ui.toast(`${data.name} installed`, 'done')
    } else {
      ui.toast('Could not install harness', 'failed')
    }
  } finally {
    installingId.value = null
  }
}

onMounted(() => {
  void loadHarnesses()
})
</script>

<template>
  <div class="harnesses-tab" data-testid="factory-harnesses-tab">
    <p v-if="loading" class="muted">Loading harnesses…</p>
    <table v-else class="table" data-testid="harnesses-table">
      <thead>
        <tr>
          <th>Harness</th>
          <th>Version</th>
          <th>Rule layers</th>
          <th>Limits access</th>
          <th>Asks a person</th>
          <th>Session visible</th>
          <th>Counts cost</th>
          <th>Status</th>
          <th>Used by</th>
          <th v-if="auth.canJudge && auth.isCompanyOwner">Action</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="h in harnesses" :key="h.id" :data-testid="`harness-row-${h.id}`">
          <td>
            <strong>{{ h.name }}</strong>
          </td>
          <td class="mono">
            {{ h.detail.version }}
            <span class="chip">{{ h.detail.pinned ? 'pinned' : 'unpinned' }}</span>
          </td>
          <td>{{ h.detail.rule_layers.join(', ') }}</td>
          <td>{{ h.limits_access ? 'yes' : 'no' }}</td>
          <td>{{ h.asks_a_person ? 'yes' : 'no' }}</td>
          <td>{{ h.session_visible ? 'yes' : 'no' }}</td>
          <td>{{ h.counts_cost ? 'yes' : 'no' }}</td>
          <td>
            <span
              class="status-chip"
              :class="{ 'is-refused': h.status.toLowerCase().includes('refused') }"
            >
              {{ h.status }}
            </span>
          </td>
          <td>{{ h.used_by.length ? h.used_by.join(', ') : '—' }}</td>
          <td v-if="auth.canJudge && auth.isCompanyOwner">
            <button
              v-if="h.status === 'registry'"
              type="button"
              class="btn"
              :disabled="installingId === h.id"
              :data-testid="`install-harness-${h.id}`"
              @click="installHarness(h.id)"
            >
              {{ installingId === h.id ? 'Installing…' : 'Install' }}
            </button>
            <span v-else class="muted">—</span>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.harnesses-tab {
  background: var(--bg-panel);
  border: 1px solid var(--border-subtle);
  border-radius: var(--rad-md, 8px);
  padding: var(--sp-3);
  overflow-x: auto;
}
.table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--fs-sm);
}
.table th,
.table td {
  text-align: left;
  padding: var(--sp-2);
  border-bottom: 1px solid var(--border-subtle);
}
.chip,
.status-chip {
  font-size: var(--fs-xs);
  padding: 2px 6px;
  border-radius: var(--rad-sm, 4px);
  border: 1px solid var(--border-subtle);
  background: var(--bg-surface);
}
.status-chip.is-refused {
  border-color: var(--st-failed);
  color: var(--st-failed);
}
.btn {
  padding: var(--sp-1) var(--sp-2);
  border: 1px solid var(--border-subtle);
  border-radius: var(--rad-sm, 6px);
  background: var(--bg-surface);
  color: var(--ink-primary);
  cursor: pointer;
  font-size: var(--fs-xs);
}
.muted {
  color: var(--ink-muted);
  font-size: var(--fs-xs);
}
.mono {
  font-family: var(--font-mono);
}
</style>
