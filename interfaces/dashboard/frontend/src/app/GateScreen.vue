<script setup lang="ts">
// Sign-in, loading and error have no v14 drawing (D7): one layout, built from
// the shell's tokens and the Settings page's card. Attributes (test id, role)
// belong to the card, not the full-height ground.
defineOptions({ inheritAttrs: false })
defineProps<{ failed?: boolean }>()
</script>

<template>
  <div class="gate">
    <section class="gate-card" :class="{ 'is-failed': failed }" v-bind="$attrs">
      <span class="mark" aria-hidden="true">K</span>
      <slot />
    </section>
  </div>
</template>

<style scoped>
.gate {
  min-height: 100vh;
  box-sizing: border-box;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-5);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font-family: var(--font-sans);
}
.gate-card {
  width: 100%;
  max-width: 380px;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--space-3);
  padding: var(--space-5);
  border: 1px solid var(--line);
  border-radius: var(--radius-14);
  background: var(--ground-shell);
}
.gate-card.is-failed {
  color: var(--status-failed);
}
.mark {
  width: 26px;
  height: 26px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-7);
  background: var(--ink-primary);
  color: var(--ground-shell);
  font-size: var(--text-md);
  font-weight: 600;
}
</style>
