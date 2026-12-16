<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { controlPlane, dataPlane } from '../../api/clients'
import type { operations } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'

type ModelProvider =
  operations['connections_listModels']['responses'][200]['content']['application/json']['items'][number]

defineProps<{
  canManage: boolean
}>()

const auth = useAuthStore()
const ui = useUiStore()

const providers = ref<ModelProvider[]>([])
const loading = ref(false)
const showAddModal = ref(false)
const newKind = ref<ModelProvider['kind']>('api_key')
const newSecretName = ref('company/anthropic-key')
const newSecretValue = ref('')
const newModels = ref('claude-sonnet-4-5')

async function load(): Promise<void> {
  loading.value = true
  try {
    const { data, response } = await controlPlane.GET('/models')
    if (response.ok && data) {
      providers.value = data.items
    }
  } finally {
    loading.value = false
  }
}

async function addProvider(): Promise<void> {
  let secretRef: string | undefined
  if (newKind.value !== 'cloud_iam_role') {
    if (!newSecretValue.value.trim()) return
    await auth.ensureGatewayToken()
    const secRes = await dataPlane.PUT('/secrets/{name}', {
      params: { path: { name: newSecretName.value.trim() } },
      body: { value: newSecretValue.value.trim() },
    })
    if (!secRes.response.ok) {
      ui.toast('Could not store secret in data plane', 'failed')
      return
    }
    secretRef = `secret:${newSecretName.value.trim()}`
  }

  const models = newModels.value
    .split(',')
    .map((m) => m.trim())
    .filter(Boolean)
  const { data, response } = await controlPlane.POST('/models/providers', {
    params: { header: { 'Idempotency-Key': `mod_${Date.now()}` } },
    body: {
      kind: newKind.value,
      ...(secretRef ? { secret_ref: secretRef } : {}),
      models,
    },
  })
  if (response.ok && data) {
    providers.value.push(data)
    showAddModal.value = false
    newSecretValue.value = ''
    ui.toast('Model provider added · secret stored in data plane only', 'done')
  } else {
    ui.toast('Could not add model provider', 'failed')
  }
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="settings-panel" data-testid="settings-models-keys">
    <header class="head-row">
      <h2 class="section-title">Models &amp; keys</h2>
      <button
        v-if="canManage"
        type="button"
        class="btn btn-primary"
        data-testid="add-provider-btn"
        @click="showAddModal = true"
      >
        + Add provider
      </button>
    </header>

    <p v-if="loading" class="muted">Loading model sources…</p>
    <div v-else class="cards-grid">
      <article
        v-for="p in providers"
        :key="p.id"
        class="provider-card"
        :data-testid="`provider-card-${p.id}`"
      >
        <div class="card-top">
          <strong>{{ p.id }}</strong>
          <span class="chip">{{ p.kind }}</span>
        </div>
        <div class="mono muted">{{ p.masked_credential ?? 'No stored secret (IAM)' }}</div>
        <div class="meta-line">Models: {{ p.models.join(', ') }}</div>
        <div class="meta-line">Data terms: {{ p.data_terms }}</div>
        <div v-if="p.spend_30d" class="meta-line">
          30d spend: {{ p.spend_30d.amount }} {{ p.spend_30d.currency }}
        </div>
        <div v-if="canManage && p.kind !== 'cloud_iam_role'" class="card-actions">
          <button type="button" class="btn" @click="showAddModal = true">Rotate</button>
        </div>
      </article>
    </div>

    <div v-if="showAddModal" class="modal-backdrop" data-testid="add-provider-modal">
      <div class="modal-card">
        <h3>Add model provider</h3>
        <label class="field">
          Kind
          <select v-model="newKind" class="input">
            <option value="api_key">API key</option>
            <option value="coding_plan">Coding plan</option>
            <option value="cloud_iam_role">Cloud IAM role</option>
            <option value="company_gateway">Company gateway</option>
          </select>
        </label>
        <template v-if="newKind !== 'cloud_iam_role'">
          <label class="field">
            Secret name
            <input v-model="newSecretName" type="text" class="input" />
          </label>
          <label class="field">
            Secret value (stored in data plane only)
            <input
              v-model="newSecretValue"
              type="password"
              class="input"
              data-testid="provider-secret-input"
            />
          </label>
        </template>
        <label class="field">
          Models (comma-separated)
          <input v-model="newModels" type="text" class="input" />
        </label>
        <div class="modal-actions">
          <button type="button" class="btn" @click="showAddModal = false">Cancel</button>
          <button
            type="button"
            class="btn btn-primary"
            data-testid="submit-provider-btn"
            @click="addProvider"
          >
            Save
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
.provider-card {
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
