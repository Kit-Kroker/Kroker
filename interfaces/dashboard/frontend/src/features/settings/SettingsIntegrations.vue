<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useUiStore } from '../../app/ui.store'

type Connection = components['schemas']['Connection']

defineProps<{
  canManage: boolean
}>()

const ui = useUiStore()
const connections = ref<Connection[]>([])
const loading = ref(false)
const showConnectModal = ref(false)
const connectKind = ref('sentry')
const connectScopes = ref('project:read, event:read')

async function load(): Promise<void> {
  loading.value = true
  try {
    const { data, response } = await controlPlane.GET('/connections')
    if (response.ok && data) {
      connections.value = data.items
    }
  } finally {
    loading.value = false
  }
}

async function submitConnect(): Promise<void> {
  const scopes = connectScopes.value
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean)
  const { data, response } = await controlPlane.POST('/connections', {
    params: { header: { 'Idempotency-Key': `con_${connectKind.value}_${Date.now()}` } },
    body: { kind: connectKind.value.trim(), scopes },
  })
  if (response.ok && data) {
    showConnectModal.value = false
    ui.toast(`Connected ${data.kind} · audit entry recorded`, 'done')
    await load()
  } else {
    ui.toast('Could not connect integration', 'failed')
  }
}

async function removeConnection(id: string): Promise<void> {
  const { response } = await controlPlane.DELETE('/connections/{connection_id}', {
    params: { path: { connection_id: id } },
  })
  if (response.ok) {
    connections.value = connections.value.filter((c) => c.id !== id)
    ui.toast('Integration disconnected', 'done')
  }
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="settings-panel" data-testid="settings-integrations">
    <header class="head-row">
      <h2 class="section-title">Integrations</h2>
      <button
        v-if="canManage"
        type="button"
        class="btn btn-primary"
        data-testid="connect-integration-btn"
        @click="showConnectModal = true"
      >
        + Connect integration
      </button>
    </header>

    <p v-if="loading" class="muted">Loading integrations…</p>
    <div v-else class="cards-grid">
      <article
        v-for="c in connections"
        :key="c.id"
        class="conn-card"
        :data-testid="`connection-card-${c.id}`"
      >
        <div class="card-top">
          <strong>{{ c.kind }}</strong>
          <span class="chip">{{ c.status }}</span>
        </div>
        <p class="muted">{{ c.detail }}</p>
        <div class="meta-line">
          Egress: <span class="mono">{{ c.egress_host }}</span>
        </div>
        <div class="meta-line">
          Connected by: <span class="mono">{{ c.connected_by }}</span>
        </div>
        <div class="meta-line">
          Projects: {{ c.projects.map((p) => p.name).join(', ') || 'none' }}
        </div>
        <div v-if="canManage" class="card-actions">
          <button type="button" class="btn" @click="removeConnection(c.id)">Disconnect</button>
        </div>
      </article>
    </div>

    <div v-if="showConnectModal" class="modal-backdrop" data-testid="connect-review-modal">
      <div class="modal-card">
        <h3>Review connection</h3>
        <label class="field">
          Kind
          <input v-model="connectKind" type="text" class="input" />
        </label>
        <label class="field">
          Scopes (comma-separated)
          <input v-model="connectScopes" type="text" class="input" />
        </label>
        <p class="muted">
          Connecting adds an egress host to the allowlist and writes an entry to the audit log.
        </p>
        <div class="modal-actions">
          <button type="button" class="btn" @click="showConnectModal = false">Cancel</button>
          <button
            type="button"
            class="btn btn-primary"
            data-testid="confirm-connect-btn"
            @click="submitConnect"
          >
            Connect
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.settings-panel {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.head-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.section-title {
  margin: 0;
  font-size: var(--text-lg);
}
.cards-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-3);
}
.conn-card {
  padding: var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-md, 8px);
  background: var(--ground-canvas);
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}
.card-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.meta-line {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}
.card-actions {
  margin-top: var(--space-2);
}
.chip {
  font-size: var(--text-xs);
  padding: 2px 6px;
  border-radius: var(--radius-sm, 4px);
  border: 1px solid var(--line);
  background: var(--ground-raised);
}
.modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 50;
  background: var(--backdrop, var(--ground-shell));
  display: flex;
  align-items: center;
  justify-content: center;
}
.modal-card {
  width: min(420px, 92vw);
  background: var(--ground-canvas);
  border: 1px solid var(--line);
  border-radius: var(--radius-md, 8px);
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.field {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  font-size: var(--text-xs);
}
.input {
  padding: var(--space-1) var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  color: var(--ink-primary);
}
.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-2);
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
.muted {
  color: var(--ink-muted);
  font-size: var(--text-xs);
}
.mono {
  font-family: var(--font-mono);
}
</style>
