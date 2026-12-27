<script setup lang="ts">
defineProps<{ kind: string; pulsing?: boolean }>()
</script>

<template>
  <span class="cmp-status-pip" :class="[`cmp-status-pip-${kind}`, { 'is-pulsing': pulsing }]" />
</template>

<style scoped>
.cmp-status-pip {
  width: 8px;
  height: 8px;
  border-radius: var(--radius-round);
  display: inline-block;
}
.cmp-status-pip.is-pulsing {
  animation: fc-pulse 1.6s infinite;
}
@keyframes fc-pulse {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.35;
  }
}
</style>
