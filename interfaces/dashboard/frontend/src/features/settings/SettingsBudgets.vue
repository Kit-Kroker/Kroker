<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { QuotaBar } from '@kroker/ui'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useUiStore } from '../../app/ui.store'

type Budget = components['schemas']['Budget']

defineProps<{
  canManage: boolean
}>()

const ui = useUiStore()
const items = ref<Budget[]>([])
const etag = ref('"0"')
const loading = ref(false)

async function load(): Promise<void> {
  loading.value = true
  try {
    const { data, response } = await controlPlane.GET('/budgets')
    if (response.ok && data) {
      items.value = data.items
      etag.value = data.etag
    }
  } finally {
    loading.value = false
  }
}

async function saveCap(idx: number, rawCap: string): Promise<void> {
  const capAmount = Number(rawCap)
  if (!Number.isFinite(capAmount) || capAmount < 0) return
  const payload = items.value.map((b, i) => ({
    scope: b.scope,
    ...(b.project ? { project: b.project } : {}),
    month: b.month,
    cap: i === idx ? { ...b.cap, amount: capAmount } : b.cap,
  }))
  const { data, response } = await controlPlane.PUT('/budgets', {
    params: { header: { 'If-Match': etag.value } },
    body: { items: payload },
  })
  if (response.ok && data) {
    items.value = data.items
    etag.value = data.etag
    ui.toast('Budget cap updated', 'done')
  }
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="settings-panel" data-testid="settings-budgets">
    <h2 class="section-title">Budgets</h2>
    <p v-if="loading" class="muted">Loading budgets…</p>
    <div v-else class="budget-list">
      <article
        v-for="(b, idx) in items"
        :key="`${b.scope}-${b.project?.id ?? 'company'}`"
        class="budget-card"
        :data-testid="`budget-${b.scope}-${b.project?.id ?? 'company'}`"
      >
        <div class="card-top">
          <strong>{{ b.scope === 'company' ? 'Company' : (b.project?.name ?? 'Project') }}</strong>
          <span class="mono muted">{{ b.month }}</span>
        </div>
        <QuotaBar
          :label="`${b.used.amount} / ${b.cap.amount} ${b.cap.currency}`"
          :used="b.used.amount"
          :limit="b.cap.amount"
          :warn-at="0.85"
        />
        <div v-if="canManage" class="cap-edit">
          <label class="muted">Monthly cap ({{ b.cap.currency }})</label>
          <input
            type="number"
            :value="b.cap.amount"
            class="input"
            @change="saveCap(idx, ($event.target as HTMLInputElement).value)"
          />
        </div>
      </article>
    </div>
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
.budget-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.budget-card {
  padding: var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-md, 8px);
  background: var(--ground-canvas);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.card-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.cap-edit {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}
.input {
  width: 140px;
  padding: var(--space-1) var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  color: var(--ink-primary);
}
.muted {
  color: var(--ink-muted);
  font-size: var(--text-xs);
}
.mono {
  font-family: var(--font-mono);
}
</style>
