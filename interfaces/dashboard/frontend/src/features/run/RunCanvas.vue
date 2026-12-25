<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
// v14 §5.1 (T1802): the run's canvas (FR-RUN-001). The design system canvas,
// read-only, drawn from the run graph through toRunCanvas; the legend of the
// node states; zoom and fit. It reads the pinned document itself for the
// revise edges' limits, and while a decision waits for the caller it draws
// the popover that holds the decision's card.
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import GraphCanvas from '@kroker/ui/components/graph_canvas/GraphCanvas.vue'
import P7DecisionCard from '../../shared/P7DecisionCard.vue'
import { controlPlane } from '../../api/clients'
import { decodeClassB } from '../../shared/classB'
import { NODE_LEGEND, type Decision, type DecisionAnswer } from './runCopy'
import { toRunCanvas, type RunGraph } from './runGraphCanvas'

const props = defineProps<{
  graph: RunGraph | null
  selected: string | null
  /** The decision the popover shows; null while no popover is open. */
  decision: Decision | null
  canJudge: boolean
  busy: boolean
  error: string | null
}>()

const emit = defineEmits<{
  select: [nodeId: string | null]
  'close-decision': []
  answer: [payload: DecisionAnswer]
}>()

// ---- the pinned document: where a revise edge's max comes from ----
type DocumentEdge = { from: string; to: string; max_traversals?: number }

function limitsOf(edges: ReadonlyArray<DocumentEdge>): Record<string, number> {
  const out: Record<string, number> = {}
  for (const e of edges) {
    if (typeof e.max_traversals === 'number') out[`${e.from}>${e.to}`] = e.max_traversals
  }
  return out
}

const limits = ref<Record<string, number>>({})
let readTicket = 0
watch(
  () => props.graph?.graph_sha ?? null,
  async (sha) => {
    const ticket = ++readTicket
    if (!sha) {
      limits.value = {}
      return
    }
    // A read that fails leaves the limits empty: the label then carries no number.
    let next: Record<string, number> = {}
    try {
      const res = await controlPlane.GET('/graphs/{sha}', { params: { path: { sha } } })
      next = limitsOf((res.data as { edges?: DocumentEdge[] } | undefined)?.edges ?? [])
    } catch {
      next = {}
    }
    if (ticket === readTicket) limits.value = next
  },
  { immediate: true },
)

// ---- the canvas ----
const model = computed(() =>
  props.graph ? toRunCanvas(props.graph, limits.value) : { nodes: [], edges: [] },
)
const empty = computed(() => model.value.nodes.length === 0)

// ---- the popover ----
const popover = ref<HTMLElement | null>(null)
const returnTo = ref<HTMLElement | null>(null)

function takeFocus(): void {
  // Remember who had the focus, then hand it to the dialog.
  returnTo.value = document.activeElement instanceof HTMLElement ? document.activeElement : null
  void nextTick(() => popover.value?.focus())
}

function close(): void {
  // The focus goes back only while the popover still holds it; a caller
  // that moved on keeps the focus where it is.
  if (popover.value?.contains(document.activeElement)) returnTo.value?.focus()
  emit('close-decision')
}

function onKey(ev: KeyboardEvent): void {
  if (ev.key === 'Escape') close()
}

function onPointerDown(ev: PointerEvent): void {
  if (!popover.value?.contains(ev.target as Node | null)) close()
}

watch(
  () => props.decision,
  (decision) => {
    document.removeEventListener('keydown', onKey)
    document.removeEventListener('pointerdown', onPointerDown)
    if (decision) {
      takeFocus()
      document.addEventListener('keydown', onKey)
      document.addEventListener('pointerdown', onPointerDown)
    }
  },
  { immediate: true },
)
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKey)
  document.removeEventListener('pointerdown', onPointerDown)
})
</script>

<template>
  <div class="run-canvas" data-testid="run-canvas">
    <StateNote kind="empty" v-if="empty" class="run-canvas-empty" data-testid="run-canvas-empty">
      This run has no graph to show.
    </StateNote>
    <GraphCanvas
      v-else
      class="run-canvas-graph"
      :nodes="model.nodes"
      :edges="model.edges"
      :selected-key="selected"
      :editable="false"
      grid
      controls
      @select="emit('select', $event)"
    >
      <template #legend>
        <div class="run-canvas-legend" data-testid="run-canvas-legend">
          <span
            v-for="item in NODE_LEGEND"
            :key="item.id"
            class="run-legend-item"
            :data-testid="`run-canvas-legend-${item.id}`"
          >
            <span class="run-legend-glyph" :class="item.tone" aria-hidden="true">
              {{ item.glyph }}
            </span>
            {{ item.word }}
          </span>
        </div>
      </template>
    </GraphCanvas>

    <!-- The pending-decision popover (P:392-415): the decision's card over the canvas. -->
    <div
      v-if="decision"
      ref="popover"
      class="run-decision-popover"
      role="dialog"
      tabindex="-1"
      :aria-label="`Decision: ${decodeClassB(decision.title)}`"
      data-testid="run-decision-popover"
    >
      <div class="run-decision-head">
        <span class="run-decision-label" data-testid="run-decision-label">
          <span aria-hidden="true">◉</span> {{ decision.label }}
        </span>
        <button
          type="button"
          class="run-decision-close"
          data-testid="run-decision-close"
          aria-label="Close"
          @click="close"
        >
          ×
        </button>
      </div>
      <P7DecisionCard
        :decision="decision"
        :can-judge="canJudge"
        :busy="busy"
        :error="error"
        @answer="emit('answer', $event)"
      />
    </div>
  </div>
</template>

<style scoped>
/* A flex column: the canvas's own root is the item that grows, so the graph
   gets a real height (the design system canvas fills its parent). */
.run-canvas {
  position: relative;
  display: flex;
  flex-direction: column;
  flex: 1 1 auto;
  min-height: 420px;
}

.run-canvas-graph {
  flex: 1 1 auto;
}

.run-canvas-empty {
  flex: 1 1 auto;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-5);
  border-radius: var(--radius-md);
  background: var(--ground-canvas);
}

/* On a narrow canvas the entries wrap rather than run under the controls. */
.run-canvas-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px 14px;
  white-space: nowrap;
}

.run-legend-glyph {
  font-family: var(--font-mono);
}

.run-legend-glyph.is-done {
  color: var(--status-done);
}

.run-legend-glyph.is-running {
  color: var(--status-running);
}

.run-legend-glyph.is-waiting {
  color: var(--status-waiting);
}

.run-legend-glyph.is-failed {
  color: var(--status-failed);
}

.run-legend-glyph.is-idle {
  color: var(--ink-secondary);
}

.run-decision-popover {
  position: absolute;
  top: 18px;
  right: 18px;
  z-index: 6;
  box-sizing: border-box;
  width: 420px;
  max-height: calc(100% - 36px);
  overflow: auto;
  border-radius: var(--radius-lg);
  background: var(--ground-raised);
  border: 1px solid var(--status-waiting);
  box-shadow: var(--shadow-overlay);
}

.run-decision-popover:focus {
  outline: none;
}

.run-decision-popover:focus-visible {
  outline: 2px solid var(--line-strong);
  outline-offset: 2px;
}

.run-decision-head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: 12px 14px 0 18px;
}

.run-decision-label {
  flex: 1;
  min-width: 0;
  font-size: var(--text-sm);
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--status-waiting);
}

.run-decision-close {
  flex: none;
  cursor: pointer;
  border: none;
  background: none;
  color: var(--ink-muted);
  font-size: 16px;
  line-height: 1;
}
</style>
