<script setup lang="ts">
import { computed } from 'vue'
// 018 T052, 027 T1701 (v14 §4.1; P:1777-1807): a board of equal columns.
// Presentational: the caller maps its wire items onto columns and cards
// and may fill a card's body through the `card` slot; the column header,
// the empty box and the card shell are the board's own.
export interface KanbanCard {
  id: string
  title?: string
  tag?: string
  tagKind?: string
  meta?: string
  /** A card that waits on a person: the shell takes the waiting outline. */
  waiting?: boolean
  /** Replaces the default test hook of this card's shell. */
  hook?: string
}

export interface KanbanColumn {
  id: string
  title: string
  status: string
  count: number
  cards: KanbanCard[]
  /** The stages the column stands for, as one line under the header. */
  stages?: string
  /** How many of the column's cards wait on a person. */
  needYou?: number
  /** The empty box's text; an em dash when absent. */
  emptyText?: string
  /** Replaces the default test hook of this column. */
  hook?: string
}

const props = defineProps<{
  columns: KanbanColumn[]
  link?: { label: string; to: string }
  /** The narrowest a column gets, as a CSS length. A board too narrow for
   * its columns then grows past its container, and the caller scrolls it. */
  minColumn?: string
}>()

// N equal columns: a repeat() count cannot read a custom property, so the
// track is written out here.
const tracks = computed(
  () => `repeat(${props.columns.length}, minmax(${props.minColumn ?? '0'}, 1fr))`,
)
</script>

<template>
  <div class="cmp-kanban" data-testid="kanban">
    <div class="columns" :style="{ gridTemplateColumns: tracks }">
      <section
        v-for="c in columns"
        :key="c.id"
        class="column"
        :data-status="c.status"
        :data-testid="c.hook ?? 'kanban-column'"
      >
        <header class="col-head">
          <div class="col-row">
            <span class="col-title">{{ c.title }}</span>
            <span class="col-count">{{ c.count }}</span>
            <span class="col-grow"></span>
            <span v-if="(c.needYou ?? 0) > 0" class="col-need" data-testid="kanban-need"
              >◉ {{ c.needYou }} need you</span
            >
          </div>
          <div v-if="c.stages" class="col-stages" data-testid="kanban-stages">{{ c.stages }}</div>
        </header>
        <div class="cards">
          <article
            v-for="card in c.cards"
            :key="card.id"
            class="card"
            :class="{ 'is-waiting': card.waiting }"
            :data-testid="card.hook ?? 'kanban-card'"
          >
            <slot name="card" :card="card" :column="c">
              <div class="card-top">
                <span class="card-id">{{ card.id }}</span>
                <span v-if="card.tag" class="tag" :class="card.tagKind" data-testid="kanban-tag">{{
                  card.tag
                }}</span>
              </div>
              <p v-if="card.title" class="card-title">{{ card.title }}</p>
              <p v-if="card.meta" class="card-meta">{{ card.meta }}</p>
            </slot>
          </article>
          <p v-if="c.cards.length === 0" class="col-empty" data-testid="kanban-empty">
            {{ c.emptyText ?? '—' }}
          </p>
        </div>
      </section>
    </div>
    <RouterLink v-if="link" class="link" data-testid="kanban-link" :to="link.to">
      {{ link.label }}
    </RouterLink>
  </div>
</template>

<style scoped>
.cmp-kanban {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.columns {
  display: grid;
  gap: var(--space-3);
}

.column {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  min-width: 0;
}

.col-head {
  padding: 0 4px 8px;
  border-bottom: 1px solid var(--line);
  margin-bottom: 4px;
}

.col-row {
  display: flex;
  align-items: baseline;
  gap: var(--space-2);
}

.col-title {
  font-size: var(--text-lg);
  font-weight: 600;
  color: var(--ink-primary);
}

.col-count {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.col-grow {
  flex: 1;
}

.col-need {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--status-waiting);
}

.col-stages {
  margin-top: 3px;
  font-family: var(--font-mono);
  font-size: var(--text-10-5);
  color: var(--ink-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.cards {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.card {
  padding: 12px 13px;
  border-radius: var(--radius-10);
  background: var(--ground-shell);
  border: 1px solid var(--line);
  display: flex;
  flex-direction: column;
  gap: 7px;
  min-width: 0;
}

.card.is-waiting {
  border-color: var(--status-waiting);
}

.card-top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-2);
}

.card-id {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-primary);
}

.tag {
  font-family: var(--font-mono);
  font-size: var(--text-10);
  padding: 1px 6px;
  border-radius: var(--radius-round);
  border: 1px solid var(--line-strong);
  color: var(--ink-secondary);
}

.card-title {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--ink-primary);
}

.card-meta {
  margin: 0;
  font-family: var(--font-mono);
  font-size: var(--text-10-5);
  color: var(--ink-muted);
}

.col-empty {
  margin: 0;
  padding: 12px 13px;
  border-radius: var(--radius-10);
  border: 1px dashed var(--line);
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.link {
  align-self: flex-start;
  color: var(--ink-secondary);
  text-decoration: none;
  font-family: var(--font-mono);
  font-size: var(--text-11-5);
}

.link:hover {
  text-decoration: underline;
}

/* The wire status vocabulary (V7) maps onto the status tokens. */
.tag.pending {
  color: var(--status-waiting);
  border-color: var(--status-waiting);
}

.tag.in_progress {
  color: var(--status-running);
  border-color: var(--status-running);
}

.tag.done {
  color: var(--status-done);
  border-color: var(--status-done);
}

.tag.failed {
  color: var(--status-failed);
  border-color: var(--status-failed);
}

.tag.blocked {
  color: var(--status-waiting);
  border-color: var(--status-waiting);
}

.tag.quarantined {
  color: var(--status-failed);
  border-color: var(--status-failed);
}
</style>
