<script setup lang="ts">
import { PrincipalAvatar } from '@kroker/ui'
import type { components } from '../../api/generated/control-plane/schema'

type Person = components['schemas']['Person']

defineProps<{
  people: Person[]
  loading: boolean
  error: string | null
}>()
</script>

<template>
  <section class="settings-section" data-testid="settings-people">
    <h2 class="section-title">People</h2>
    <p v-if="loading" class="muted">Loading directory…</p>
    <p v-else-if="error" class="err">{{ error }}</p>
    <p v-else-if="people.length === 0" class="muted">No people found.</p>
    <ul v-else class="people-list">
      <li v-for="person in people" :key="person.id" class="person-row" data-testid="person-row">
        <PrincipalAvatar kind="person" :name="person.display_name" />
        <div class="person-meta">
          <span class="title">{{ person.title ?? '—' }}</span>
          <span class="projects">
            {{
              person.projects.map((p) => `${p.project.name} (${p.role})`).join(' · ') ||
              'No projects'
            }}
          </span>
        </div>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.section-title {
  margin: 0 0 var(--space-3);
  font-size: var(--text-lg);
}

.people-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.person-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
}

.person-meta {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 2px;
  font-size: var(--text-xs);
}

.title {
  color: var(--ink-primary);
}

.projects,
.muted {
  color: var(--ink-secondary);
  font-size: var(--text-xs);
}

.err {
  color: var(--status-failed);
  font-size: var(--text-sm);
}
</style>
