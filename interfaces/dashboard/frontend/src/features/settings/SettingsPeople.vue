<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import type { components } from '../../api/generated/control-plane/schema'
import { initials, roleLabel } from './settings.adapter'

type Person = components['schemas']['Person']

defineProps<{
  people: Person[]
  loading: boolean
  error: string | null
}>()
</script>

<template>
  <section class="people" data-testid="settings-people">
    <StateNote kind="loading" v-if="loading">Loading directory…</StateNote>
    <StateNote kind="error" v-else-if="error">{{ error }}</StateNote>
    <StateNote kind="empty" v-else-if="people.length === 0">No people found.</StateNote>
    <ul v-else class="list">
      <li v-for="person in people" :key="person.id" class="s-card person" data-testid="person-row">
        <span class="avatar" aria-hidden="true" data-testid="person-initials">
          {{ initials(person.display_name) }}
        </span>
        <span class="name" data-testid="person-name">{{ person.display_name }}</span>
        <span class="title" data-testid="person-title">{{ person.title ?? 'not recorded' }}</span>
        <span class="projects">
          <span
            v-for="p in person.projects"
            :key="p.project.id"
            :data-testid="`person-project-${p.project.id}`"
          >
            {{ p.project.name }} · {{ roleLabel(p.role) }}
          </span>
          <span v-if="person.projects.length === 0">No projects</span>
        </span>
      </li>
    </ul>
  </section>
</template>

<style scoped src="./settings.page.css"></style>
<style scoped>
.list {
  list-style: none;
  max-width: 1000px;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.person {
  display: grid;
  grid-template-columns: 34px 180px 170px minmax(0, 1fr);
  gap: 14px;
  align-items: center;
  padding: 10px 14px;
}

.avatar {
  box-sizing: border-box;
  width: 30px;
  height: 30px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-9);
  background: var(--ground-raised);
  font-size: var(--text-xs);
  font-weight: 600;
}

.name {
  min-width: 0;
  font-size: var(--text-14);
  font-weight: 500;
  overflow-wrap: anywhere;
}

.title {
  min-width: 0;
  font-size: var(--text-md);
  color: var(--ink-secondary);
}

.projects {
  min-width: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 4px 14px;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
</style>
