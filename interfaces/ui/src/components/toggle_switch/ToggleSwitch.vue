<script setup lang="ts">
const props = withDefaults(
  defineProps<{ modelValue: boolean; label: string; disabled?: boolean }>(),
  { disabled: false },
)
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void }>()

function toggle() {
  if (!props.disabled) emit('update:modelValue', !props.modelValue)
}
</script>

<template>
  <button
    type="button"
    role="switch"
    class="cmp-toggle-switch"
    :aria-checked="modelValue"
    :aria-label="label"
    :disabled="disabled"
    @click="toggle"
  >
    <span class="track" :class="{ 'is-on': modelValue }"><span class="knob" /></span>
  </button>
</template>

<style scoped>
.cmp-toggle-switch {
  display: inline-flex;
  padding: 0;
  border: none;
  background: none;
  cursor: pointer;
}
.cmp-toggle-switch:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}
.cmp-toggle-switch:focus-visible {
  outline: 2px solid var(--ink-secondary);
  outline-offset: 2px;
}
.track {
  display: block;
  position: relative;
  width: 34px;
  height: 20px;
  border-radius: var(--radius-10);
  background: var(--line-strong);
}
.knob {
  position: absolute;
  top: 3px;
  left: 3px;
  width: 14px;
  height: 14px;
  border-radius: var(--radius-round);
  background: var(--ink-secondary);
}
.track.is-on {
  background: var(--ink-primary);
}
.is-on .knob {
  left: 17px;
  background: var(--ground-canvas);
}
</style>
