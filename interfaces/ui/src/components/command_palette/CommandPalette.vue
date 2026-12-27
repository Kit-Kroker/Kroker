<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'

// 018 data-model §4.2: the ⌘K palette. Pure display — the app owns the
// command list and runs them; the palette filters, highlights and closes.
export interface PaletteCommand {
  id: string
  label: string
  hint?: string
}

const props = defineProps<{
  open: boolean
  commands: PaletteCommand[]
  /** The platform's key for opening the palette, e.g. "Ctrl+K". */
  shortcutHint?: string
}>()

const emit = defineEmits<{
  run: [id: string]
  close: []
}>()

const query = ref('')
const highlighted = ref(0)
const input = ref<HTMLInputElement | null>(null)
const list = ref<HTMLElement | null>(null)
let opener: HTMLElement | null = null

const visible = computed(() => {
  const q = query.value.trim().toLowerCase()
  if (!q) return props.commands
  return props.commands.filter((c) => c.label.toLowerCase().includes(q))
})

// A new filter re-ranks the list: the highlight resets to the first match.
watch(query, () => {
  highlighted.value = 0
})
// Focus follows a change only: a palette mounted already open (a preview)
// takes nothing from the page.
watch(
  () => props.open,
  (open) => {
    if (open) {
      opener = document.activeElement as HTMLElement | null
      query.value = ''
      highlighted.value = 0
      input.value?.focus()
    } else {
      opener?.focus()
      opener = null
    }
  },
  { flush: 'post' },
)

function move(to: number) {
  highlighted.value = Math.min(Math.max(to, 0), Math.max(visible.value.length - 1, 0))
  void nextTick(() => list.value?.querySelector('.cmd-on')?.scrollIntoView?.({ block: 'nearest' }))
}

function keepInput(e: MouseEvent) {
  if (e.target !== input.value) e.preventDefault()
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    emit('close')
    return
  }
  // The input is the palette's one tab stop (the list is arrowed), so Tab stays.
  if (e.key === 'Tab') {
    e.preventDefault()
    return
  }
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    // Clamps at the ends: the highlight never leaves the list.
    move(highlighted.value + (e.key === 'ArrowDown' ? 1 : -1))
    e.preventDefault()
    return
  }
  if (e.key === 'Enter') {
    const cmd = visible.value[highlighted.value]
    if (cmd) emit('run', cmd.id)
  }
}
</script>

<template>
  <div
    v-if="open"
    data-testid="palette-backdrop"
    class="cmp-command-palette backdrop"
    @click="emit('close')"
  >
    <div class="card" @click.stop @mousedown="keepInput">
      <div class="search">
        <input
          ref="input"
          data-testid="palette-input"
          class="input"
          type="text"
          placeholder="Search commands…"
          aria-label="Search commands"
          :value="query"
          @input="query = ($event.target as HTMLInputElement).value"
          @keydown="onKey"
        />
        <span v-if="shortcutHint" class="shortcut-hint">{{ shortcutHint }}</span>
      </div>
      <div ref="list" class="list" role="listbox">
        <div
          v-for="(c, i) in visible"
          :key="c.id"
          data-testid="palette-command"
          role="option"
          :aria-selected="i === highlighted"
          class="cmd"
          :class="{ 'cmd-on': i === highlighted }"
          @mouseenter="highlighted = i"
          @click="emit('run', c.id)"
        >
          <span class="cmd-label">{{ c.label }}</span>
          <span v-if="c.hint" class="cmd-hint">{{ c.hint }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.backdrop {
  position: fixed;
  inset: 0;
  background: var(--backdrop);
  z-index: 70;
  display: flex;
  justify-content: center;
  align-items: flex-start;
  padding-top: 150px;
}
.card {
  width: 620px;
  max-width: calc(100vw - 48px);
  background: var(--ground-raised);
  border: 1px solid var(--line);
  border-radius: var(--radius-14);
  box-shadow: var(--shadow-overlay);
  overflow: hidden;
  font-family: var(--font-sans);
}
.search {
  position: relative;
}
.input {
  width: 100%;
  box-sizing: border-box;
  background: transparent;
  border: none;
  border-bottom: 1px solid var(--line);
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-16);
  padding: 18px 20px;
  outline: none;
}
.shortcut-hint {
  position: absolute;
  top: 50%;
  right: 20px;
  transform: translateY(-50%);
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.list {
  max-height: 420px;
  overflow: auto;
  padding: 6px;
}
.cmd {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: 10px 14px;
  border-radius: var(--radius-md);
  color: var(--ink-primary);
  font-size: var(--text-14);
  cursor: pointer;
}
/* The prototype highlights with the card's own colour, which cannot be seen. */
.cmd-on {
  background: var(--ground-canvas);
}
.cmd-label {
  flex: 1;
}
.cmd-hint {
  flex: none;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
</style>
