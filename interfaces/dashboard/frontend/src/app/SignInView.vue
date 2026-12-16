<script setup lang="ts">
import GateScreen from './GateScreen.vue'

withDefaults(
  defineProps<{
    loginHref?: string
    error?: string | null
  }>(),
  {
    loginHref: '/api/v1/auth/login',
    error: null,
  },
)
</script>

<template>
  <GateScreen data-testid="signin-page">
    <h1 class="heading">Sign in to continue</h1>
    <p class="copy">
      Authenticate with your workspace identity provider to view your projects, decisions, and runs.
    </p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <a class="signin-btn" :href="loginHref" data-testid="signin-link">Sign in</a>
  </GateScreen>
</template>

<style scoped>
.heading {
  margin: 0;
  font-size: var(--text-20);
  font-weight: 600;
}
.copy {
  margin: 0;
  font-size: var(--text-13-5);
  line-height: 1.5;
  color: var(--ink-secondary);
}
.error {
  margin: 0;
  padding: var(--space-2);
  border-radius: var(--radius-7);
  background: var(--status-failed-tint);
  color: var(--status-failed);
  font-size: var(--text-md);
}
.signin-btn {
  padding: 9px var(--space-4);
  border-radius: var(--radius-md);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-size: var(--text-13-5);
  font-weight: 500;
  text-decoration: none;
}
</style>
