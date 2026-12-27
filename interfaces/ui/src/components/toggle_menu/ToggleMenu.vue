<script setup lang="ts">
// 018 data-model §4.2: the ⋯ display menu. Pure display — the app owns
// the toggle state; the menu shows labels, descriptions and checks.
export interface ToggleItem {
  id: string
  label: string
  desc?: string
  on: boolean
}

defineProps<{
  items: ToggleItem[]
}>()

const emit = defineEmits<{
  toggle: [id: string]
}>()
</script>

<template>
  <div class="cmp-toggle-menu menu">
    <button
      v-for="item in items"
      :key="item.id"
      data-testid="toggle-item"
      type="button"
      role="menuitemcheckbox"
      :aria-checked="item.on"
      class="item"
      :class="{ 'item-on': item.on }"
      @click="emit('toggle', item.id)"
    >
      <span class="texts">
        <span class="label">{{ item.label }}</span>
        <span v-if="item.desc" class="desc">{{ item.desc }}</span>
      </span>
      <span v-if="item.on" data-testid="toggle-check" class="check">✓</span>
    </button>
  </div>
</template>

<style scoped>
.menu {
  min-width: 220px;
  background: var(--ground-raised);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-10);
  box-shadow: var(--shadow-overlay);
  padding: 6px;
  display: flex;
  flex-direction: column;
}
.item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  background: none;
  border: none;
  text-align: left;
  padding: 7px 8px;
  border-radius: var(--radius-7);
  cursor: pointer;
  font-family: var(--font-sans);
}
.item:hover {
  background: var(--ground-canvas);
}
.texts {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.label {
  font-size: var(--text-md);
  color: var(--ink-primary);
}
.desc {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.check {
  font-size: var(--text-sm);
  color: var(--ink-primary);
}
</style>
