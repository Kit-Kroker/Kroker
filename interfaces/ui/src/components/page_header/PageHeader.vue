<script setup lang="ts">
defineProps<{ title: string; subtitle?: string }>()
</script>

<template>
  <header class="cmp-page-header">
    <div class="row">
      <h1 class="title">{{ title }}</h1>
      <div v-if="$slots.actions" class="actions"><slot name="actions" /></div>
    </div>
    <p v-if="subtitle" class="subtitle">{{ subtitle }}</p>
  </header>
</template>

<style scoped>
.cmp-page-header {
  display: flex;
  flex-direction: column;
  color: var(--ink-primary);
  font-family: var(--font-sans);
}
.row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}
.title {
  margin: 0;
  font-size: var(--text-24);
  font-weight: 600;
}
.actions {
  display: flex;
  gap: var(--space-2);
  margin-left: auto;
}
.subtitle {
  margin: 6px 0 0;
  font-size: var(--text-13-5);
  color: var(--ink-secondary);
}
</style>
