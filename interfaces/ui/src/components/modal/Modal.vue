<script lang="ts">
// Vue ^3.4 has no useId(); a module counter gives each instance a stable id.
let seq = 0

export type ModalSize = 'md' | 'lg' | 'xl'
</script>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

// 027 T1703: what a caller passes (a hook, aria, a class) belongs to the
// dialog, not to the backdrop, so a screen can name its own dialog.
defineOptions({ inheritAttrs: false })

const props = withDefaults(
  defineProps<{
    open: boolean
    title: string
    size?: ModalSize
    inline?: boolean
    /** The backdrop's top padding in pixels; a taller form sits higher (027 T1704, P:5215). */
    top?: number
  }>(),
  { size: 'md', inline: false },
)
const emit = defineEmits<{ (e: 'close'): void }>()

const titleId = `cmp-modal-${++seq}`
const dialog = ref<HTMLElement | null>(null)
let opener: HTMLElement | null = null
let trapping = false

const FOCUSABLE =
  'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])'

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    emit('close')
    return
  }
  if (e.key !== 'Tab' || !dialog.value) return
  const items = [...dialog.value.querySelectorAll<HTMLElement>(FOCUSABLE)]
  if (!items.length) return
  const first = items[0]
  const last = items[items.length - 1]
  const outside = !dialog.value.contains(document.activeElement)
  if (e.shiftKey && (outside || document.activeElement === first)) {
    e.preventDefault()
    last.focus()
  } else if (!e.shiftKey && (outside || document.activeElement === last)) {
    e.preventDefault()
    first.focus()
  }
}

// MODAL-6: an inline preview never takes focus or keys from the page.
function release() {
  if (!trapping) return
  trapping = false
  document.removeEventListener('keydown', onKey)
  opener?.focus()
}

// Runs with the dialog already in the DOM.
function trap() {
  opener = document.activeElement as HTMLElement | null
  trapping = true
  document.addEventListener('keydown', onKey)
  dialog.value?.querySelector<HTMLElement>(FOCUSABLE)?.focus()
}

const modal = () => props.open && !props.inline
onMounted(() => {
  if (modal()) trap()
})
watch(modal, (active) => (active ? trap() : release()), { flush: 'post' })
onBeforeUnmount(release)
</script>

<template>
  <div
    v-if="open"
    class="cmp-modal"
    :class="{ 'is-inline': inline }"
    :style="
      inline ? { position: 'relative' } : top !== undefined ? { paddingTop: `${top}px` } : undefined
    "
    data-testid="modal-backdrop"
    @click.self="emit('close')"
  >
    <div
      ref="dialog"
      v-bind="$attrs"
      class="dialog"
      :class="`cmp-modal-${size}`"
      role="dialog"
      aria-modal="true"
      :aria-labelledby="titleId"
    >
      <div class="body">
        <header class="head">
          <h2 :id="titleId" class="title">{{ title }}</h2>
          <button type="button" class="close" aria-label="Close" @click="emit('close')">×</button>
        </header>
        <slot />
      </div>
      <footer v-if="$slots.footer" class="footer"><slot name="footer" /></footer>
    </div>
  </div>
</template>

<style scoped>
.cmp-modal {
  position: fixed;
  inset: 0;
  z-index: 40;
  display: flex;
  justify-content: center;
  align-items: flex-start;
  padding: 150px var(--space-4) var(--space-4);
  overflow: auto;
  background: var(--backdrop);
}
.cmp-modal.is-inline {
  inset: auto;
  z-index: auto;
  padding: var(--space-4);
}
.dialog {
  max-width: 100%;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: var(--radius-14);
  background: var(--ground-raised);
  box-shadow: var(--shadow-overlay);
  color: var(--ink-primary);
  font-family: var(--font-sans);
}
.cmp-modal-md {
  width: 620px;
}
.cmp-modal-lg {
  width: 760px;
}
.cmp-modal-xl {
  width: 860px;
}
.body {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  padding: 20px 22px 18px;
}
.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}
.title {
  margin: 0;
  font-size: var(--text-xl);
  font-weight: 600;
}
.close {
  border: none;
  background: none;
  padding: 0;
  color: var(--ink-muted);
  font-size: var(--text-18);
  line-height: 1;
  cursor: pointer;
}
.close:focus-visible {
  outline: 2px solid var(--ink-secondary);
  outline-offset: 2px;
}
.footer {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-2);
  padding: var(--space-3) 22px;
  border-top: 1px solid var(--line);
  background: var(--ground-shell);
}
</style>
