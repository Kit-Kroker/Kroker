<script setup lang="ts">
/** A screen-, tab- or panel-level loading, empty or error line (T2202). */
defineProps<{ kind: 'loading' | 'empty' | 'error' }>()

const ROLE = { loading: 'status', empty: undefined, error: 'alert' } as const
</script>

<template>
  <p class="state-note" :data-state="kind" :role="ROLE[kind]"><slot /></p>
</template>

<style scoped>
.state-note {
  margin: 0;
  font-size: var(--text-md);
  line-height: 1.45;
  color: var(--ink-muted);
}
.state-note[data-state='error'] {
  color: var(--status-failed);
}
</style>
