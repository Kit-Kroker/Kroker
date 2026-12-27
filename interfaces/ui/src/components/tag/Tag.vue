<script setup lang="ts">
export type TagTone = 'neutral' | 'strong'
withDefaults(defineProps<{ tone?: TagTone; mono?: boolean }>(), { tone: 'neutral', mono: false })
</script>

<template>
  <span class="cmp-tag" :class="[`cmp-tag-${tone}`, { 'is-mono': mono }]"><slot /></span>
</template>

<style scoped>
.cmp-tag {
  display: inline-flex;
  align-items: center;
  padding: 1px 6px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  font-family: var(--font-sans);
  font-size: var(--text-10-5);
  font-weight: 400;
  line-height: 1.5;
  white-space: nowrap;
  color: var(--ink-secondary);
}
.cmp-tag-strong {
  background: var(--ink-primary);
  border-color: var(--ink-primary);
  color: var(--ink-inverse);
}
.cmp-tag.is-mono {
  font-family: var(--font-mono);
}
</style>
