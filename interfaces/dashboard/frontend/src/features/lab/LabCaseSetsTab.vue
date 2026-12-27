<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed } from 'vue'
import type { components } from '../../api/generated/data-plane/schema'
import { caseSetCards } from './lab-tabs.adapter'

const props = defineProps<{
  caseSets: components['schemas']['CaseSet'][] | null
  viewingAsAgent: boolean
}>()

const cards = computed(() => caseSetCards(props.caseSets ?? [], props.viewingAsAgent))
</script>

<template>
  <div data-testid="lab-case-sets-tab">
    <StateNote kind="error" v-if="!caseSets" data-testid="lab-case-sets-error">
      Could not load the case sets
    </StateNote>
    <template v-else>
      <div class="grid">
        <article
          v-for="card in cards"
          :key="card.tier"
          class="card"
          :data-testid="`case-set-${card.tier}`"
        >
          <header class="head">
            <h2 class="name">{{ card.name }}</h2>
            <span class="count">{{ card.count }}</span>
          </header>
          <span class="who">{{ card.who }}</span>
          <span class="rule">{{ card.rule }}</span>
          <span
            class="body"
            :data-testid="card.tier === 'hidden' ? 'hidden-case-set-notice' : undefined"
            >{{ card.body }}</span
          >
        </article>
      </div>
      <p class="note" data-testid="lab-case-sets-note">
        The hidden set lives with the hidden evaluator in the system zone. It writes only aggregates
        to the registry, so no case text reaches Brain, logs or this screen.
      </p>
    </template>
  </div>
</template>

<style scoped>
p,
h2 {
  margin: 0;
}

.grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  max-width: 1100px;
}

.card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 16px 18px;
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  background: var(--ground-shell);
  font-size: var(--text-sm);
}

.head {
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.name {
  font-size: var(--text-lg);
  font-weight: 600;
}

.count {
  font-family: var(--font-mono);
  color: var(--ink-muted);
}

.who {
  font-weight: 500;
}

.rule {
  color: var(--ink-secondary);
}

.body {
  color: var(--ink-muted);
  line-height: 1.5;
}

.note {
  max-width: 1000px;
  margin-top: 14px;
  font-size: var(--text-sm);
  line-height: 1.5;
  color: var(--ink-muted);
}
</style>
