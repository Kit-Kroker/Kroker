<script setup lang="ts">
import { ref } from 'vue'
import type { components } from '../../api/generated/control-plane/schema'

type Pat = components['schemas']['Pat']
type MeProject = components['schemas']['MeProject']

const props = defineProps<{
  pats: Pat[]
  projects: MeProject[]
  loading: boolean
  error: string | null
  createdSecret: string | null
}>()

const emit = defineEmits<{
  create: [
    payload: { name: string; project_scope: string[]; expires_at: string; decision_scope: boolean },
  ]
  revoke: [patId: string]
}>()

const tokenName = ref('')
const selectedProjects = ref<string[]>(props.projects[0] ? [props.projects[0].project.id] : [])
const expiresAt = ref('2027-06-01T00:00:00Z')
const decisionScope = ref(false)

function toggleProject(id: string): void {
  if (selectedProjects.value.includes(id)) {
    selectedProjects.value = selectedProjects.value.filter((p) => p !== id)
  } else {
    selectedProjects.value = [...selectedProjects.value, id]
  }
}

function submitCreate(): void {
  if (!tokenName.value.trim() || selectedProjects.value.length === 0) return
  emit('create', {
    name: tokenName.value.trim(),
    project_scope: selectedProjects.value,
    expires_at: expiresAt.value,
    decision_scope: decisionScope.value,
  })
  tokenName.value = ''
}
</script>

<template>
  <section class="settings-section" data-testid="settings-my-agents">
    <h2 class="section-title">My agents (Personal access tokens)</h2>
    <p class="hint">
      Connect local CLI or MCP clients with a scoped token. Project-wide connected sessions live in
      Factory → Connected agents.
    </p>

    <div v-if="createdSecret" class="secret-banner" data-testid="pat-secret-banner">
      <strong>Copy token secret now (shown once):</strong>
      <code>{{ createdSecret }}</code>
    </div>

    <form class="create-form" @submit.prevent="submitCreate">
      <input
        v-model="tokenName"
        type="text"
        placeholder="Token name (e.g. Laptop CLI)"
        data-testid="pat-name-input"
      />
      <div class="scope-row">
        <label v-for="m in projects" :key="m.project.id" class="scope-check">
          <input
            type="checkbox"
            :checked="selectedProjects.includes(m.project.id)"
            @change="toggleProject(m.project.id)"
          />
          <span>{{ m.project.name }}</span>
        </label>
      </div>
      <div class="options-row">
        <label class="scope-check">
          <input v-model="decisionScope" type="checkbox" data-testid="pat-decision-scope" />
          <span>Allow answering decisions (opt-in)</span>
        </label>
        <input
          v-model="expiresAt"
          type="text"
          aria-label="Expires at"
          data-testid="pat-expires-input"
        />
        <button type="submit" class="btn-primary" data-testid="pat-create-btn">Create token</button>
      </div>
    </form>

    <p v-if="loading" class="muted">Loading tokens…</p>
    <p v-else-if="error" class="err">{{ error }}</p>
    <ul v-else class="pat-list">
      <li v-for="pat in pats" :key="pat.id" class="pat-row" data-testid="pat-row">
        <div class="pat-main">
          <strong>{{ pat.name }}</strong>
          <span class="meta">
            Projects: {{ pat.project_scope.join(', ') }} · Expires: {{ pat.expires_at }} · Last
            used:
            {{ pat.last_used_at ?? 'Never' }}
          </span>
        </div>
        <button
          type="button"
          class="btn-revoke"
          :data-testid="`pat-revoke-${pat.id}`"
          @click="emit('revoke', pat.id)"
        >
          Revoke
        </button>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.section-title {
  margin: 0 0 var(--space-2);
  font-size: var(--text-lg);
}

.hint,
.meta,
.muted {
  margin: 0 0 var(--space-3);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.secret-banner {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: var(--space-2) var(--space-3);
  margin-bottom: var(--space-3);
  border: 1px solid var(--status-done);
  border-radius: var(--radius-md);
  background: var(--status-done-tint);
  font-size: var(--text-xs);
}

.create-form {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding: var(--space-3);
  margin-bottom: var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
}

.create-form input[type='text'] {
  padding: 6px 8px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-sm);
}

.scope-row,
.options-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
}

.scope-check {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-xs);
}

.btn-primary {
  padding: 6px 12px;
  border: 0;
  border-radius: var(--radius-sm);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-size: var(--text-xs);
  font-weight: 500;
  cursor: pointer;
}

.pat-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.pat-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
}

.pat-main {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.btn-revoke {
  padding: 4px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--status-failed);
  font-size: var(--text-xs);
  cursor: pointer;
}

.err {
  color: var(--status-failed);
  font-size: var(--text-sm);
}
</style>
