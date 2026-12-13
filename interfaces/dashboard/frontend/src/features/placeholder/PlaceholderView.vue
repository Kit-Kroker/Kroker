<script setup lang="ts">
defineProps<{
  title: string
  stage: string
}>()
</script>

<template>
  <section class="placeholder" data-testid="placeholder-view">
    <header class="header">
      <h1 class="title">{{ title }}</h1>
      <span class="stage">{{ stage }}</span>
    </header>
    <p class="note">This surface is scheduled for {{ stage }} in the Track FE waterfall.</p>
  </section>
</template>

<style scoped>
.placeholder {
  padding: var(--space-5);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  color: var(--ink-primary);
  font-family: var(--font-sans);
}

.header {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.title {
  margin: 0;
  font-size: var(--text-xl);
  font-weight: 600;
}

.stage {
  padding: 2px 6px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.note {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}
</style>
