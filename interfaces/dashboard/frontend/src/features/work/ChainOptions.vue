<script setup lang="ts">
// T1703 (v14 §4.2; FR-WRK-011; P:2466-2484): the chain form's options inside
// New work item — the spending limit, and the gates block in its empty state.

// The limit as a model: bound by the dialog (v-model:budget), and on its own
// when nothing binds it.
const budget = defineModel<number | null>('budget', { required: true })

// P:2468: No limit, $10, $20.
const LIMITS = [
  { value: null, label: 'No limit', hook: 'new-work-budget-none' },
  { value: 10, label: '$10', hook: 'new-work-budget-10' },
  { value: 20, label: '$20', hook: 'new-work-budget-20' },
]

function pick(value: number | null): void {
  budget.value = value
}
</script>

<template>
  <div class="chain-options">
    <div class="spending">
      <span class="option-label">Spending limit</span>
      <div class="segment" role="group" aria-label="Spending limit" data-testid="new-work-budget">
        <button
          v-for="limit in LIMITS"
          :key="limit.hook"
          type="button"
          class="segment-btn"
          :class="{ 'is-on': budget === limit.value }"
          :aria-pressed="budget === limit.value"
          :data-testid="limit.hook"
          @click="pick(limit.value)"
        >
          {{ limit.label }}
        </button>
      </div>
      <span v-if="budget !== null" class="budget-note" data-testid="new-work-budget-note">
        The run pauses and asks before going over ${{ budget }}.
      </span>
    </div>

    <div class="gates" data-testid="new-work-gates">
      <span class="option-label" data-testid="new-work-gates-title">Where it stops for people</span>
      <!-- The contract has no read for a shipped graph's gates yet (the
           pipeline read is keyed by def_ ids, the start request names
           graphs), so the block shows its empty state (FR-X-018). -->
      <p class="gates-empty" data-testid="new-work-gates-empty">
        The gate settings for this pipeline are not available here.
      </p>
    </div>
  </div>
</template>

<style scoped>
.chain-options {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.spending {
  display: flex;
  align-items: center;
  gap: 12px;
}

.option-label {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--ink-primary);
}

.segment {
  display: flex;
  padding: 3px;
  gap: 2px;
  border-radius: var(--radius-md);
  background: var(--ground-shell);
  border: 1px solid var(--line);
}

.segment-btn {
  cursor: pointer;
  padding: 5px 12px;
  border: none;
  border-radius: var(--radius-6);
  background: transparent;
  color: var(--ink-secondary);
  font-family: inherit;
  font-size: var(--text-sm);
}

.segment-btn.is-on {
  background: var(--ground-raised);
  color: var(--ink-primary);
}

.budget-note {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.gates {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px 16px;
  border-radius: var(--radius-10);
  background: var(--ground-shell);
  border: 1px solid var(--line);
}

.gates-empty {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
</style>
