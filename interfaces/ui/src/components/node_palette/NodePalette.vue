<script setup lang="ts">
// v14 §5.3 (T1805): the "Add a node" column (P:231-272). The caller owns the
// catalog and what adding means; the palette owns its grouping, the search,
// the planned section and the drag payload.
import { computed, ref } from 'vue'

export interface PaletteItem {
  key: string
  right: string
}

export interface PaletteGroup {
  title: string
  items: PaletteItem[]
}

const props = withDefaults(
  defineProps<{ groups: PaletteGroup[]; planned?: PaletteItem[]; disabled?: boolean }>(),
  { planned: () => [], disabled: false },
)
const emit = defineEmits<{ (e: 'pick', key: string): void }>()

const query = ref('')
const plannedByHand = ref(false)
const needle = computed(() => query.value.trim().toLowerCase())

const matches = (...texts: string[]) => texts.some((t) => t.toLowerCase().includes(needle.value))

const shownGroups = computed(() =>
  props.groups
    .map((g) => ({ ...g, items: g.items.filter((i) => matches(i.key, i.right, g.title)) }))
    .filter((g) => g.items.length > 0),
)
const shownPlanned = computed(() => props.planned.filter((i) => matches(i.key, i.right)))
// While a query is live the section follows it; else the toggle.
const plannedOpen = computed(() =>
  needle.value ? shownPlanned.value.length > 0 : plannedByHand.value,
)
const nothing = computed(() => !shownGroups.value.length && !shownPlanned.value.length)

function onDragStart(ev: DragEvent, key: string) {
  if (props.disabled) {
    ev.preventDefault()
    return
  }
  ev.dataTransfer?.setData('application/x-kroker-node-type', key)
}

function onPick(key: string) {
  if (!props.disabled) emit('pick', key)
}
</script>

<template>
  <aside class="cmp-node-palette" data-testid="node-palette">
    <div class="head">
      <div class="head-line">
        <span class="title">Add a node</span>
        <span class="hint">drag or click</span>
      </div>
      <input
        v-model="query"
        type="search"
        class="search"
        data-testid="palette-search"
        aria-label="Filter node types"
        placeholder="Filter by name, role or stage"
      />
    </div>

    <div class="list">
      <section v-for="group in shownGroups" :key="group.title">
        <h4 class="group" data-testid="palette-title">{{ group.title }}</h4>
        <button
          v-for="item in group.items"
          :key="item.key"
          type="button"
          class="item"
          data-testid="palette-item"
          :data-key="item.key"
          :disabled="disabled"
          draggable="true"
          @dragstart="onDragStart($event, item.key)"
          @click="onPick(item.key)"
        >
          <span class="key">{{ item.key }}</span>
          <span class="right">{{ item.right }}</span>
        </button>
      </section>

      <p v-if="nothing" class="empty" data-testid="palette-empty">No node type matches.</p>

      <template v-if="planned.length">
        <button
          type="button"
          class="planned-toggle"
          data-testid="palette-planned-toggle"
          :aria-expanded="plannedOpen ? 'true' : 'false'"
          @click="plannedByHand = !plannedByHand"
        >
          <span>Planned · not shipped</span>
          <span aria-hidden="true">{{ plannedOpen ? '▾' : '▸' }}</span>
        </button>
        <div v-if="plannedOpen" data-testid="palette-planned-open">
          <button
            v-for="item in shownPlanned"
            :key="item.key"
            type="button"
            class="item is-planned"
            data-testid="palette-item"
            :data-key="item.key"
            :disabled="disabled"
            draggable="true"
            @dragstart="onDragStart($event, item.key)"
            @click="onPick(item.key)"
          >
            <span class="key">{{ item.key }}</span>
            <span class="right">{{ item.right }}</span>
          </button>
        </div>
      </template>
    </div>
  </aside>
</template>

<style scoped>
.cmp-node-palette {
  display: flex;
  flex-direction: column;
  width: 100%;
  min-height: 0;
  height: 100%;
}
.head {
  flex: none;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 16px 14px 12px;
  border-bottom: 1px solid var(--line);
}
.head-line {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
}
.title {
  font-size: var(--text-lg);
  font-weight: 600;
}
.hint {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.search {
  width: 100%;
  padding: 7px 10px;
  border: 1px solid var(--line-strong);
  border-radius: 7px;
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font-size: var(--text-md);
}
.list {
  flex: 1;
  min-height: 0;
  overflow: hidden auto;
  padding: 2px 8px 16px;
}
.group {
  margin: 0;
  padding: 14px 8px 4px;
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.07em;
  text-transform: uppercase;
  color: var(--ink-muted);
}
.item {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 6px 8px;
  border: none;
  border-radius: 7px;
  background: none;
  color: var(--ink-primary);
  text-align: left;
  cursor: grab;
}
.item:hover:not(:disabled) {
  background: var(--ground-raised);
}
.item.is-planned {
  color: var(--ink-secondary);
}
.item:disabled {
  cursor: not-allowed;
  color: var(--ink-muted);
}
.key {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-family: var(--font-mono);
  font-size: 13px;
}
.right {
  flex: none;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.empty {
  margin: 0;
  padding: 16px 8px;
  font-size: var(--text-md);
  color: var(--ink-muted);
}
.planned-toggle {
  display: flex;
  justify-content: space-between;
  align-items: center;
  width: 100%;
  margin-top: 14px;
  padding: 10px 8px 4px;
  border: none;
  border-top: 1px solid var(--line);
  background: none;
  cursor: pointer;
  text-align: left;
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.07em;
  text-transform: uppercase;
  color: var(--ink-muted);
}
</style>
