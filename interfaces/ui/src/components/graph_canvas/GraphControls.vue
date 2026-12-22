<script setup lang="ts">
// v14 §5.1 (T1802): zoom out, the zoom as a percent, zoom in (P:386-390).
// The flow store is shared with <VueFlow> by id, so this reads the viewport
// it holds. The helpers are no-ops until the viewport is bound (jsdom), so
// a button says at once what it asked for and the viewport corrects it.
import { ref, watch } from 'vue'
import { useVueFlow } from '@vue-flow/core'

const props = defineProps<{ flowId: string }>()
const flow = useVueFlow(props.flowId)
const percentOf = (zoom: number): number =>
  Number.isFinite(zoom) && zoom > 0 ? Math.round(zoom * 100) : 100
const zoomPercent = ref(100)
watch(
  () => flow.viewport.value.zoom,
  (zoom) => {
    zoomPercent.value = percentOf(zoom)
  },
)
function zoomBy(factor: number): void {
  zoomPercent.value = percentOf(flow.viewport.value.zoom * factor)
  if (factor > 1) void flow.zoomIn({ duration: 0 })
  else void flow.zoomOut({ duration: 0 })
}
async function fit(): Promise<void> {
  await flow.fitView({ padding: 0.1, maxZoom: 1, duration: 0 })
  zoomPercent.value = percentOf(flow.viewport.value.zoom)
}
</script>

<template>
  <div class="cmp-graph-controls" data-testid="graph-controls">
    <button
      type="button"
      class="zoom-step"
      data-testid="graph-zoom-out"
      aria-label="Zoom out"
      @click="zoomBy(1 / 1.15)"
    >
      −
    </button>
    <button
      type="button"
      class="zoom-fit"
      data-testid="graph-zoom-fit"
      aria-label="Fit"
      @click="fit"
    >
      {{ zoomPercent }}%
    </button>
    <button
      type="button"
      class="zoom-step"
      data-testid="graph-zoom-in"
      aria-label="Zoom in"
      @click="zoomBy(1.15)"
    >
      +
    </button>
  </div>
</template>

<style scoped>
.cmp-graph-controls {
  position: absolute;
  right: 16px;
  bottom: 14px;
  z-index: 6;
  display: flex;
  align-items: center;
  gap: 2px;
  padding: 3px;
  border-radius: var(--radius-md);
  background: var(--ground-shell);
  border: 1px solid var(--line);
}
.cmp-graph-controls button {
  cursor: pointer;
  height: 26px;
  border: none;
  border-radius: var(--radius-sm);
  background: none;
  color: var(--ink-secondary);
}
.zoom-step {
  width: 28px;
  font-size: 16px;
  line-height: 1;
}
.zoom-fit {
  min-width: 52px;
  font-family: var(--font-mono);
  font-size: var(--text-11-5);
}
/* v14 §5.1 (T1802): a node is 172px on the raised ground (P:343); a gate
   rounds wider; a waiting node wears the waiting colour. */
</style>
