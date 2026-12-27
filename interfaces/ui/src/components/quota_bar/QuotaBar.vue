<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    label: string
    used: number
    limit: number
    unit?: string
    warnAt?: number
  }>(),
  {
    warnAt: 0.8,
  },
)

const safeUsed = computed(() => (Number.isFinite(props.used) ? Math.max(0, props.used) : 0))
const safeLimit = computed(() => (Number.isFinite(props.limit) ? Math.max(0, props.limit) : 0))

const ratio = computed(() => {
  if (safeLimit.value <= 0) {
    return safeUsed.value > 0 ? 1 : 0
  }
  return safeUsed.value / safeLimit.value
})

const percent = computed(() => Math.min(100, Math.max(0, Math.round(ratio.value * 100))))

const state = computed<'normal' | 'warn' | 'exceeded'>(() => {
  if (ratio.value >= 1) return 'exceeded'
  if (ratio.value >= props.warnAt) return 'warn'
  return 'normal'
})

const formattedUsage = computed(() => {
  const base = `${safeUsed.value} / ${safeLimit.value}`
  return props.unit ? `${base} ${props.unit}` : base
})
</script>

<template>
  <div class="cmp-quota-bar" :class="`cmp-quota-bar-${state}`">
    <div class="head">
      <span class="label">{{ label }}</span>
      <span class="usage">{{ formattedUsage }}</span>
    </div>
    <div
      class="track"
      role="progressbar"
      :aria-label="label"
      :aria-valuenow="safeUsed"
      aria-valuemin="0"
      :aria-valuemax="safeLimit"
    >
      <div class="fill" :style="{ width: `${percent}%` }" />
    </div>
  </div>
</template>

<style scoped>
.cmp-quota-bar {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-family: var(--font-sans);
}

.head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-2);
}

.label {
  font-size: var(--text-sm);
  color: var(--ink-primary);
}

.usage {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  color: var(--ink-secondary);
  white-space: nowrap;
}

.track {
  height: 4px;
  border-radius: var(--radius-2);
  background: var(--ground-raised);
  overflow: hidden;
}

.fill {
  height: 100%;
  border-radius: var(--radius-2);
  transition: width 0.15s ease;
}

.cmp-quota-bar-normal .fill {
  background: var(--ink-secondary);
}

.cmp-quota-bar-warn .fill {
  background: var(--status-waiting);
}

.cmp-quota-bar-warn .usage {
  color: var(--status-waiting);
}

.cmp-quota-bar-exceeded .fill {
  background: var(--status-failed);
}

.cmp-quota-bar-exceeded .usage {
  color: var(--status-failed);
}
</style>
