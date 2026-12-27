<script setup lang="ts">
// v14 §5.1 (T1802): one node's body - the head with its type line and the
// state's glyph, the title, the token on a node that runs or waits, the
// ports with their dots - or, for a sink, the outcome pill (P:332-367).
import { Handle, Position } from '@vue-flow/core'
import type { CanvasNode, CanvasSink, CanvasStatus } from './types'
import { handleId } from './connection'

defineProps<{
  node: CanvasNode
  selected: boolean
  editable: boolean
  terminal: boolean
}>()

// One glyph per state, in the state's colour (spec 5.1's five node states).
const STATE_GLYPHS: Partial<Record<CanvasStatus, string>> = {
  done: '✓',
  running: '●',
  blocked: '◉',
  failed: '✕',
  idle: '○',
  stale: '○',
  skipped: '○',
  cancelled: '○',
}
const glyphOf = (n: CanvasNode): string | null =>
  n.status ? (STATE_GLYPHS[n.status] ?? null) : null
const tokenOf = (n: CanvasNode): string | null =>
  n.status === 'running' ? '● Running' : n.status === 'blocked' ? '◉ Waiting on you' : null
const isDim = (n: CanvasNode): boolean =>
  n.status === 'idle' || n.status === 'skipped' || n.status === 'cancelled'
const SINK_GLYPHS: Record<CanvasSink['outcome'], string> = {
  completed: '✓',
  rejected: '⊘',
  failed: '✕',
  escalated: '◉',
}
const inPorts = (n: CanvasNode) => n.ports.filter((p) => p.side === 'in')
const outPorts = (n: CanvasNode) => n.ports.filter((p) => p.side === 'out')
</script>

<template>
  <div
    class="cmp-graph-node"
    :class="[
      node.status ? `cmp-graph-node-${node.status}` : '',
      { [`cmp-graph-sink-${node.sink?.outcome}`]: node.kind === 'sink' },
      {
        'is-readonly': node.readonly,
        'is-selected': selected,
        'cmp-graph-sink': node.kind === 'sink',
        'cmp-graph-sink-lit': node.sink?.lit === true,
        'cmp-graph-node-terminal': terminal,
        'cmp-graph-node-gate': node.gate === true,
        'is-dim': isDim(node),
      },
    ]"
    data-testid="graph-node"
    :data-key="node.key"
  >
    <!-- v14 §5.1: a sink is the outcome pill - glyph, outcome, caption. -->
    <template v-if="node.sink">
      <div class="sink-block">
        <span class="sink-glyph" data-testid="sink-glyph" aria-hidden="true">
          {{ SINK_GLYPHS[node.sink!.outcome] }}
        </span>
        <div class="sink-text">
          <div class="sink-outcome" data-testid="sink-outcome">
            {{ node.sink!.outcome }}
          </div>
          <div class="sink-sub" data-testid="sink-sub" :title="node.sink!.sub">
            {{ node.sink!.sub }}
          </div>
        </div>
      </div>
      <div class="sink-port">
        <Handle
          v-for="p in inPorts(node)"
          :key="p.name"
          :id="handleId('in', p.name)"
          type="target"
          :position="Position.Left"
          :connectable="false"
        />
      </div>
    </template>
    <template v-else>
      <!-- P:343-351: the head - the type line with the state's glyph, the title. -->
      <div class="head">
        <div class="type-row">
          <span v-if="node.subtitle" class="node-type" data-testid="node-type">
            {{ node.subtitle }}
          </span>
          <span v-else class="type-gap" aria-hidden="true"></span>
          <span v-if="glyphOf(node)" class="node-state-glyph" data-testid="node-state-glyph">{{
            glyphOf(node)
          }}</span>
        </div>
        <div class="title-row">
          <span class="title">{{ node.title }}</span>
          <span v-if="node.issueCount > 0" class="issues" data-testid="node-issues">{{
            node.issueCount
          }}</span>
        </div>
      </div>
      <!-- P:363-367: the token on a node that runs or waits. -->
      <span
        v-if="tokenOf(node)"
        class="node-token"
        :class="`is-${node.status}`"
        data-testid="node-token"
        >{{ tokenOf(node) }}</span
      >
      <div v-if="node.metrics" class="metrics" data-testid="node-metrics">
        <span v-if="node.metrics!.round">{{ node.metrics!.round }}</span>
        <span v-if="node.metrics!.elapsed">{{ node.metrics!.elapsed }}</span>
        <span v-if="node.metrics!.cost">{{ node.metrics!.cost }}</span>
      </div>
      <div class="ports">
        <div class="col">
          <div
            v-for="p in inPorts(node)"
            :key="p.name"
            class="port in"
            :class="{ optional: p.optional, signal: p.kind === 'signal' }"
          >
            <Handle
              :id="handleId('in', p.name)"
              type="target"
              :position="Position.Left"
              :connectable="editable && !node.readonly"
            />
            {{ p.label }}
          </div>
        </div>
        <div class="col out">
          <div
            v-for="p in outPorts(node)"
            :key="p.name"
            class="port out"
            :class="{ signal: p.kind === 'signal' }"
          >
            {{ p.label }}
            <Handle
              :id="handleId('out', p.name)"
              type="source"
              :position="Position.Right"
              :connectable="editable && !node.readonly"
            />
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.cmp-graph-node {
  position: relative;
  box-sizing: border-box;
  width: 172px;
  background: var(--ground-raised);
  border: 1px solid var(--line-strong);
  border-radius: 9px;
  color: var(--ink-secondary);
  font-family: var(--font-sans);
  font-size: 12px;
}
.cmp-graph-node.cmp-graph-node-gate {
  border-radius: 16px;
}
.cmp-graph-node.is-readonly {
  border-style: dashed;
}
.cmp-graph-node.is-selected {
  border: 1.5px solid var(--ink-primary);
}
.cmp-graph-node.cmp-graph-node-blocked {
  border: 1.5px solid var(--status-waiting);
}
.cmp-graph-node.is-dim {
  opacity: 0.62;
}
.head {
  box-sizing: border-box;
  height: 54px;
  padding: 9px 12px 0;
  border-bottom: 1px solid var(--line);
}
.type-row {
  display: flex;
  align-items: center;
  gap: 6px;
  height: 14px;
}
.node-type {
  flex: 1;
  min-width: 0;
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: var(--ink-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.type-gap {
  flex: 1;
}
.node-state-glyph {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}
.cmp-graph-node-done .node-state-glyph {
  color: var(--status-done);
}
.cmp-graph-node-running .node-state-glyph {
  color: var(--status-running);
}
.cmp-graph-node-blocked .node-state-glyph {
  color: var(--status-waiting);
}
.cmp-graph-node-failed .node-state-glyph {
  color: var(--status-failed);
}
.title-row {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 6px;
}
.title {
  flex: 1;
  min-width: 0;
  font-family: var(--font-mono);
  font-size: 14px;
  font-weight: 600;
  color: var(--ink-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.issues {
  flex: none;
  background: var(--status-failed);
  color: var(--ground-shell);
  border-radius: 8px;
  padding: 0 6px;
  font-size: 11px;
}
.node-token {
  position: absolute;
  left: 10px;
  top: -11px;
  height: 21px;
  box-sizing: border-box;
  display: flex;
  align-items: center;
  padding: 0 9px 0 8px;
  border-radius: 11px;
  background: var(--status-running);
  color: var(--ink-inverse);
  font-size: var(--text-xs);
  font-weight: 600;
  white-space: nowrap;
  box-shadow: 0 0 0 3px var(--ground-canvas);
}
.node-token.is-blocked {
  background: var(--status-waiting);
  animation: cmp-graph-pulse 1.8s ease-in-out infinite;
}
@keyframes cmp-graph-pulse {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.35;
  }
}
.metrics {
  display: flex;
  gap: 8px;
  padding: 2px 12px;
  color: var(--ink-muted);
  font-family: var(--font-mono);
  font-size: 11px;
}
.ports {
  display: flex;
  justify-content: space-between;
  padding: 5px 0;
}
.col {
  display: flex;
  flex-direction: column;
}
.col.out {
  align-items: flex-end;
}
.port {
  position: relative;
  display: flex;
  align-items: center;
  gap: 5px;
  height: 18px;
  padding: 0 12px;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}
.col.out .port {
  color: var(--ink-primary);
}
.port.optional {
  color: var(--ink-secondary);
}
.port.signal {
  font-style: italic;
}
.cmp-graph-node-terminal {
  border-color: var(--ink-secondary);
}
/* v14 §5.1: a sink is the outcome pill, 170 by 52 at radius 26 (P:332). */
.cmp-graph-node.cmp-graph-sink {
  width: 170px;
  height: 52px;
  border-radius: 26px;
  background: var(--ground-shell);
}
.cmp-graph-node.cmp-graph-sink-lit {
  border-color: var(--ink-primary);
}
.sink-block {
  box-sizing: border-box;
  display: flex;
  align-items: center;
  gap: 10px;
  height: 100%;
  padding: 0 12px 0 14px;
}
.sink-glyph {
  font-size: var(--text-md);
  color: var(--ink-secondary);
}
.cmp-graph-sink-completed .sink-glyph {
  color: var(--status-done);
}
.cmp-graph-sink-rejected .sink-glyph,
.cmp-graph-sink-failed .sink-glyph {
  color: var(--status-failed);
}
.cmp-graph-sink-escalated .sink-glyph {
  color: var(--status-waiting);
}
.sink-text {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}
.sink-outcome {
  font-size: var(--text-md);
  font-weight: 600;
  color: var(--ink-primary);
  white-space: nowrap;
}
.sink-sub {
  font-family: var(--font-mono);
  font-size: 10px;
  color: var(--ink-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.sink-port {
  position: absolute;
  left: 0;
  top: 26px;
  width: 0;
  height: 0;
}
</style>
