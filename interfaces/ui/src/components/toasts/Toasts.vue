<script setup lang="ts">
export type ToastKind = 'done' | 'running' | 'waiting' | 'failed' | 'idle'
export interface ToastItem {
  id: string | number
  msg: string
  /** 018 R-10: status kind, mapped to a --status-* token. */
  kind?: ToastKind
}

defineProps<{
  toasts: ToastItem[]
}>()
</script>

<template>
  <div v-if="toasts.length > 0" class="cmp-toasts stack cmp-toasts--bottom-centre">
    <div
      v-for="t in toasts"
      :key="t.id"
      data-testid="toast"
      class="toast"
      :class="t.kind ? `cmp-toast-${t.kind}` : undefined"
      :role="t.kind === 'failed' ? 'alert' : 'status'"
    >
      {{ t.msg }}
    </div>
  </div>
</template>

<style scoped>
.stack {
  position: fixed;
  /* TOASTS-2: bottom-centre, above every overlay. */
  left: 50%;
  bottom: 52px;
  transform: translateX(-50%);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-2);
  z-index: 80;
  width: max-content;
  max-width: calc(100vw - 32px);
  pointer-events: none;
}
.toast {
  box-sizing: border-box;
  max-width: 900px;
  padding: 10px var(--space-4);
  border-radius: var(--radius-9);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-family: var(--font-sans);
  font-size: var(--text-md);
  font-weight: 500;
  box-shadow: var(--shadow-overlay);
  animation: fc-toast 0.18s ease-out;
}
/* v14 has two looks: confirmation and failure. */
.cmp-toast-failed {
  background: var(--status-failed);
}
@keyframes fc-toast {
  from {
    transform: translateY(8px);
    opacity: 0;
  }
  to {
    transform: translateY(0);
    opacity: 1;
  }
}
</style>
