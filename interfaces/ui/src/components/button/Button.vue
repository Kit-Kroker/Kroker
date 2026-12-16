<script setup lang="ts">
export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'pill' | 'send'
export type ButtonSize = 'sm' | 'md' | 'lg'

const props = withDefaults(
  defineProps<{
    variant?: ButtonVariant
    size?: ButtonSize
    disabled?: boolean
    busy?: boolean
    type?: 'button' | 'submit'
  }>(),
  { variant: 'secondary', size: 'md', disabled: false, busy: false, type: 'button' },
)
const emit = defineEmits<{ (e: 'click', ev: MouseEvent): void }>()

function onClick(ev: MouseEvent) {
  if (props.disabled || props.busy) return
  emit('click', ev)
}
</script>

<template>
  <button
    :type="type"
    class="cmp-button"
    :class="[`cmp-button-${variant}`, `cmp-button-${size}`, { 'is-busy': busy }]"
    :disabled="disabled || busy"
    :aria-busy="busy || undefined"
    @click="onClick"
  >
    <slot />
  </button>
</template>

<style scoped>
.cmp-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  border: 1px solid transparent;
  font-family: var(--font-sans);
  font-weight: 500;
  line-height: 1.3;
  white-space: nowrap;
  cursor: pointer;
}
.cmp-button-sm {
  padding: 4px 10px;
  border-radius: var(--radius-6);
  font-size: var(--text-xs);
}
.cmp-button-md {
  padding: 6px 13px;
  border-radius: var(--radius-7);
  font-size: var(--text-md);
}
.cmp-button-lg {
  padding: 9px 16px;
  border-radius: var(--radius-md);
  font-size: var(--text-13-5);
}
.cmp-button-primary {
  background: var(--ink-primary);
  border-color: var(--ink-primary);
  color: var(--ink-inverse);
}
.cmp-button-primary:hover:not(:disabled) {
  background: var(--ink-secondary);
  border-color: var(--ink-secondary);
}
.cmp-button-secondary {
  background: transparent;
  border-color: var(--line-strong);
  color: var(--ink-primary);
}
.cmp-button-secondary:hover:not(:disabled) {
  border-color: var(--ink-muted);
}
.cmp-button-ghost {
  background: transparent;
  color: var(--ink-secondary);
}
.cmp-button-ghost:hover:not(:disabled) {
  background: var(--ground-raised);
  color: var(--ink-primary);
}
.cmp-button-danger {
  background: transparent;
  border-color: var(--line-strong);
  color: var(--status-failed);
}
.cmp-button-danger:hover:not(:disabled) {
  background: var(--status-failed-tint);
}
/* pill and send have one shape each, whatever the size. */
.cmp-button.cmp-button-pill {
  padding: 5px 11px;
  border-color: var(--line-strong);
  border-radius: var(--radius-md);
  background: var(--ground-shell);
  color: var(--ink-secondary);
  font-size: var(--text-sm);
}
.cmp-button.cmp-button-pill:hover:not(:disabled) {
  border-color: var(--ink-muted);
}
.cmp-button.cmp-button-send {
  flex-shrink: 0;
  width: 34px;
  height: 34px;
  padding: 0;
  border: none;
  border-radius: var(--radius-round);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-size: var(--text-lg);
  font-weight: 700;
  line-height: 1;
}
.cmp-button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}
.cmp-button.cmp-button-send:disabled {
  background: var(--line-strong);
  color: var(--ink-muted);
  opacity: 1;
}
.cmp-button.is-busy {
  cursor: progress;
}
.cmp-button:focus-visible {
  outline: 2px solid var(--ink-secondary);
  outline-offset: 2px;
}
</style>
