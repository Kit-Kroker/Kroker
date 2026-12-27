<script setup lang="ts">
// 018 T024 (data-model §4.2, S3): the v5 run rail — the run-block head
// (title, state, fact rows, budget), call-to-actions, segmented section
// tabs and one section slot per tab. The caller owns the graph and the
// active section; the rail only renders and reports clicks.
export interface RailBudget {
  spent: string
  limit: number | null
  pct: number | null
  note: string
}

export interface RailHead {
  title: string
  state: string
  stateKind: string
  rows: { k: string; v: string }[]
  budget: RailBudget
}

export interface RailTabItem {
  id: string
  label: string
}

export interface RailCall {
  label: string
  kind: string
}

withDefaults(
  defineProps<{
    head: RailHead
    tabs: RailTabItem[]
    active: string
    calls?: RailCall[]
  }>(),
  { calls: () => [] },
)

const emit = defineEmits<{
  (e: 'select', id: string): void
  (e: 'call', index: number): void
}>()
</script>

<template>
  <aside class="cmp-rail" data-testid="rail">
    <div class="head">
      <div class="title" data-testid="rail-title">{{ head.title }}</div>
      <div class="state" :class="`is-${head.stateKind}`" data-testid="rail-state">
        {{ head.state }}
      </div>
      <div class="rows" data-testid="rail-rows">
        <div v-for="r in head.rows" :key="r.k" class="row" data-testid="rail-row">
          <span class="k">{{ r.k }}</span>
          <span class="v">{{ r.v }}</span>
        </div>
      </div>
      <div class="budget" data-testid="rail-budget">
        <!-- Only a null limit is "off"; a numeric limit (even 0) draws the bar. -->
        <div v-if="head.budget.limit === null" class="off">off</div>
        <div v-else class="bar" data-testid="rail-budget-bar">
          <div
            class="fill"
            :style="{ width: `${Math.min(100, Math.max(0, head.budget.pct ?? 0))}%` }"
          />
        </div>
        <span class="spent">{{ head.budget.spent }}</span>
        <span class="note">{{ head.budget.note }}</span>
      </div>
    </div>
    <!-- 018 T032 (R-5a): notes that belong to the run block — E-77 reasons,
         the interim open-copy link — render here, between head and calls. -->
    <div v-if="$slots.headNote" class="head-note"><slot name="headNote" /></div>
    <div v-if="calls.length" class="calls">
      <button
        v-for="(c, i) in calls"
        :key="i"
        class="call"
        :class="`is-${c.kind}`"
        data-testid="rail-call"
        @click="emit('call', i)"
      >
        {{ c.label }}
      </button>
    </div>
    <nav class="tabs">
      <button
        v-for="t in tabs"
        :key="t.id"
        class="tab"
        :class="{ 'is-active': t.id === active }"
        data-testid="rail-tab"
        @click="emit('select', t.id)"
      >
        {{ t.label }}
      </button>
    </nav>
    <div class="section"><slot :name="active" /></div>
  </aside>
</template>

<style scoped>
.cmp-rail {
  width: 264px;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  background: var(--ground-shell);
  border-right: 1px solid var(--line);
  padding: var(--space-4);
  font-family: var(--font-sans);
  font-size: var(--text-12-5);
  color: var(--ink-secondary);
}
.head {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.title {
  font-weight: 600;
  color: var(--ink-primary);
}
.state {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--ink-secondary);
}
.state.is-failed {
  color: var(--status-failed);
}
.state.is-waiting {
  color: var(--status-waiting);
}
.state.is-done {
  color: var(--status-done);
}
.rows {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.row {
  display: flex;
  justify-content: space-between;
  font-size: var(--text-xs);
}
.row .k {
  color: var(--ink-muted);
}
.row .v {
  font-family: var(--font-mono);
  color: var(--ink-secondary);
}
.budget {
  display: flex;
  flex-direction: column;
  gap: 3px;
  border-top: 1px solid var(--line);
  padding-top: var(--space-2);
}
.budget .off {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.budget .bar {
  height: 4px;
  border-radius: var(--radius-2);
  background: var(--ground-raised);
  overflow: hidden;
}
.budget .bar .fill {
  height: 100%;
  background: var(--ink-secondary);
}
.budget .spent {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-primary);
}
.budget .note {
  font-size: var(--text-10-5);
  color: var(--ink-muted);
}
.head-note {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  border-top: 1px solid var(--line);
  padding-top: var(--space-2);
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.calls {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.call {
  cursor: pointer;
  text-align: left;
  padding: 6px 13px;
  border-radius: var(--radius-7);
  border: 1px solid var(--line-strong);
  background: transparent;
  color: var(--ink-primary);
  font-family: var(--font-sans);
  font-size: var(--text-sm);
}
.call.is-primary {
  border-color: var(--ink-primary);
  background: var(--ink-primary);
  color: var(--ink-inverse);
}
.call.is-danger {
  color: var(--status-failed);
}
.tabs {
  display: flex;
  gap: 2px;
  border-top: 1px solid var(--line);
  padding-top: 10px;
}
.tab {
  cursor: pointer;
  padding: 5px 10px;
  border: none;
  border-radius: var(--radius-6);
  background: none;
  color: var(--ink-muted);
  font-family: var(--font-sans);
  font-size: var(--text-xs);
}
.tab.is-active {
  background: var(--ground-raised);
  color: var(--ink-primary);
}
.section {
  border-top: 1px solid var(--line);
  padding-top: var(--space-2);
}
</style>
