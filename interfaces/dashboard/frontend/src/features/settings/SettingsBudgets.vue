<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { onMounted, ref } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useUiStore } from '../../app/ui.store'
import { budgetPct, money } from './company.adapter'
import { useWrite } from './company.write'

type Budgets = components['schemas']['Budgets']
type Budget = components['schemas']['Budget']

defineProps<{ canManage: boolean }>()

const ui = useUiStore()
const { busy, write } = useWrite()

const budgets = ref<Budgets | null>(null)
const failed = ref(false)
let round = 0

const idOf = (b: Budget) => `${b.scope}-${b.project?.id ?? 'company'}`

async function load(): Promise<void> {
  const mine = ++round
  try {
    const { data, response } = await controlPlane.GET('/budgets')
    if (mine !== round) return
    if (response.ok && data) {
      budgets.value = data
      failed.value = false
    } else failed.value = true
  } catch {
    if (mine === round) failed.value = true
  }
}

async function saveCap(target: Budget, input: HTMLInputElement): Promise<void> {
  const current = budgets.value
  if (!current) return
  const amount = Number(input.value)
  if (!input.value.trim() || !Number.isFinite(amount) || amount < 0) {
    input.value = String(target.cap.amount)
    return
  }
  const out = await write(
    () =>
      controlPlane.PUT('/budgets', {
        params: { header: { 'If-Match': current.etag } },
        body: {
          items: current.items.map((b) => ({
            scope: b.scope,
            ...(b.project ? { project: b.project } : {}),
            month: b.month,
            cap: idOf(b) === idOf(target) ? { ...b.cap, amount } : b.cap,
          })),
        },
      }),
    'Could not change the budget',
    load,
  )
  if (!out?.data) {
    input.value = String(target.cap.amount)
    return
  }
  budgets.value = out.data
  ui.toast('Budget cap updated', 'done')
}

onMounted(() => {
  void load()
})
</script>

<template>
  <section data-testid="settings-budgets">
    <h2 class="s-title">Budgets · this month</h2>
    <StateNote kind="error" v-if="failed" data-testid="budgets-error">
      The budgets could not be loaded.
    </StateNote>
    <StateNote kind="loading" v-else-if="!budgets">Loading budgets…</StateNote>
    <StateNote kind="empty" v-else-if="budgets.items.length === 0">No budgets set.</StateNote>
    <div v-else class="grid">
      <article
        v-for="b in budgets.items"
        :key="idOf(b)"
        class="s-card budget"
        :data-testid="`budget-${idOf(b)}`"
      >
        <div class="top">
          <span class="name">{{ b.scope === 'company' ? 'Company' : b.project?.name }}</span>
          <span class="amounts">{{ money(b.used) }} / {{ money(b.cap) }}</span>
        </div>
        <div
          class="bar"
          data-testid="budget-bar"
          :data-pct="budgetPct(b.used.amount, b.cap.amount)"
        >
          <div class="fill" :style="{ width: `${budgetPct(b.used.amount, b.cap.amount)}%` }" />
        </div>
        <label v-if="canManage" class="cap">
          Cap ({{ b.cap.currency }})
          <input
            type="number"
            min="0"
            class="s-input"
            :value="b.cap.amount"
            :disabled="busy"
            :data-testid="`budget-cap-${idOf(b)}`"
            @change="saveCap(b, $event.target as HTMLInputElement)"
          />
        </label>
      </article>
    </div>
  </section>
</template>

<style scoped src="./settings.page.css"></style>
<style scoped>
.grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}

.budget {
  min-width: 0;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.top {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 4px 8px;
}

.name {
  font-size: var(--text-md);
  font-weight: 600;
}

.amounts {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
}

.bar {
  height: 4px;
  overflow: hidden;
  border-radius: 2px;
  background: var(--ground-raised);
}

.fill {
  height: 100%;
  background: var(--ink-secondary);
}

.cap {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.cap .s-input {
  flex: 1;
}
</style>
