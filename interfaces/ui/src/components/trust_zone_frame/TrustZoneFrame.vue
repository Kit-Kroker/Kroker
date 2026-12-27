<script setup lang="ts">
import { computed } from 'vue'

export type TrustZone = 'agent' | 'system'

const props = defineProps<{
  zone: TrustZone
  label?: string
  verifiedBy?: string
}>()

const headerLabel = computed(() => {
  if (props.label) return props.label
  return props.zone === 'agent'
    ? 'Agent zone · agents may write'
    : 'System zone · only Kroker writes'
})

const verifierText = computed(() => {
  if (props.zone !== 'system' || !props.verifiedBy) return null
  return `Verified by ${props.verifiedBy}`
})
</script>

<template>
  <section class="cmp-trust-zone" :class="`cmp-trust-zone-${zone}`">
    <header class="header">
      <span class="label">{{ headerLabel }}</span>
      <span class="right">
        <span v-if="verifierText" class="cmp-trust-zone-verified">{{ verifierText }}</span>
        <slot name="actions" />
      </span>
    </header>
    <div class="body">
      <slot />
    </div>
  </section>
</template>

<style scoped>
.cmp-trust-zone {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-10);
  background: transparent;
  color: var(--ink-primary);
  font-family: var(--font-sans);
}

.cmp-trust-zone-agent {
  border: 1px dashed var(--line-strong);
}

.cmp-trust-zone-system {
  border: 1px solid var(--line);
}

.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.label {
  font-size: var(--text-10-5);
}

.cmp-trust-zone-agent .label {
  color: var(--status-running);
}

.cmp-trust-zone-system .label {
  color: var(--status-done);
}

.right {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
}

.cmp-trust-zone-verified {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--status-done);
}

.body {
  min-width: 0;
}
</style>
