<script setup lang="ts">
export type SurfaceElevation = 'flat' | 'panel' | 'overlay'
export type SurfacePadding = 'none' | 'sm' | 'md'

withDefaults(
  defineProps<{ elevation?: SurfaceElevation; padding?: SurfacePadding; as?: string }>(),
  {
    elevation: 'flat',
    padding: 'md',
    as: 'div',
  },
)
</script>

<template>
  <component
    :is="as"
    class="cmp-surface"
    :class="[`cmp-surface-${elevation}`, `cmp-surface-pad-${padding}`]"
  >
    <slot />
  </component>
</template>

<style scoped>
.cmp-surface {
  background: var(--ground-shell);
  border: 1px solid var(--line);
  color: var(--ink-primary);
}
.cmp-surface-flat {
  border-radius: var(--radius-10);
}
.cmp-surface-panel {
  border-radius: var(--radius-14);
}
.cmp-surface-overlay {
  border-radius: var(--radius-14);
  background: var(--ground-raised);
  box-shadow: var(--shadow-overlay);
}
.cmp-surface-pad-none {
  padding: 0;
}
.cmp-surface-pad-sm {
  padding: 6px;
}
.cmp-surface-pad-md {
  padding: var(--space-3) 14px;
}
</style>
