<script setup lang="ts">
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
  <main class="signin-page" data-testid="signin-page">
    <section class="signin-card">
      <div class="brand">Kroker</div>
      <h1 class="heading">Sign in to continue</h1>
      <p class="copy">
        Authenticate with your workspace identity provider to view your projects, decisions, and
        runs.
      </p>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <a class="signin-btn" :href="loginHref" data-testid="signin-link">Sign in</a>
    </section>
  </main>
</template>

<style scoped>
.signin-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-5);
  background: var(--ground-shell);
  color: var(--ink-primary);
  font-family: var(--font-sans);
}

.signin-card {
  width: 100%;
  max-width: 380px;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding: var(--space-5);
  background: var(--ground-raised);
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
}

.brand {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-muted);
  text-transform: uppercase;
  letter-spacing: 0.08em;
}

.heading {
  margin: 0;
  font-size: var(--text-xl);
  font-weight: 600;
}

.copy {
  margin: 0;
  font-size: var(--text-sm);
  line-height: 1.5;
  color: var(--ink-secondary);
}

.error {
  margin: 0;
  padding: var(--space-2);
  border-radius: var(--radius-sm);
  background: var(--status-failed-tint);
  color: var(--status-failed);
  font-size: var(--text-sm);
}

.signin-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 8px 16px;
  border-radius: var(--radius-sm);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-size: var(--text-sm);
  font-weight: 500;
  text-decoration: none;
}
</style>
