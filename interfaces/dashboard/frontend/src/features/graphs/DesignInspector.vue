<script setup lang="ts">
import type { components } from '../../api/generated/control-plane/schema'
import type { CatalogInfo, InspectorPort } from './graphEditor.adapter'

defineProps<{
  node: components['schemas']['GraphDocument']['nodes'][number]
  ports: InspectorPort[]
  info: CatalogInfo | null
  /** Per OUT port, the "<node>/<port>" inputs it may be connected to. */
  connectTargets?: Record<string, string[]>
}>()
const emit = defineEmits<{
  remove: []
  connect: [edge: { node: string; port: string; target: string }]
}>()

// The keyboard way to do what a drag from a port does (NFR-P7-12).
function pick(node: string, port: string, event: Event): void {
  const select = event.target as HTMLSelectElement
  const target = select.value
  select.value = ''
  if (target) emit('connect', { node, port, target })
}

function flag(port: InspectorPort): string {
  if (port.direction === 'out') return port.edges ? `→ ${port.edges}` : 'unrouted'
  if (!port.edges) return 'unfed'
  return port.edges === 1 ? '1 edge' : `${port.edges} edges`
}
</script>

<template>
  <div class="inspector" data-testid="node-inspector">
    <header class="head">
      <div class="kind">
        <span data-testid="inspector-kind">{{
          info ? `${node.type} · ${info.stage}` : node.type
        }}</span>
      </div>
      <div class="title" data-testid="inspector-title">{{ node.id }}</div>
    </header>

    <div class="body">
      <p class="note" data-testid="inspector-no-config">
        No settings here: the graph document holds only the node’s type and ports.
      </p>

      <section v-if="ports.length">
        <h3 class="label">Ports</h3>
        <div class="box">
          <div
            v-for="p in ports"
            :key="p.key"
            class="port"
            data-testid="inspector-port"
            :data-key="p.key"
          >
            <span class="dir">{{ p.direction }}</span>
            <span class="names">
              <span class="name">{{ p.name }}</span>
              <span class="payload">{{ p.payload }}</span>
            </span>
            <span class="flag" data-testid="inspector-port-flag">{{ flag(p) }}</span>
            <select
              v-if="p.direction === 'out' && connectTargets?.[p.name]?.length"
              class="connect"
              :data-testid="`inspector-connect-${p.name}`"
              :aria-label="`Connect ${p.name} to`"
              @change="pick(node.id, p.name, $event)"
            >
              <option value="">Connect to…</option>
              <option v-for="target in connectTargets[p.name]" :key="target" :value="target">
                {{ target.replace('/', ' · ') }}
              </option>
            </select>
          </div>
        </div>
      </section>

      <dl v-if="info" class="details">
        <div class="detail" data-testid="inspector-detail" data-key="stage">
          <dt>canonical_stage</dt>
          <dd>{{ info.stage }}</dd>
        </div>
        <div class="detail" data-testid="inspector-detail" data-key="who">
          <dt>who</dt>
          <dd>{{ info.who }}</dd>
        </div>
      </dl>

      <div>
        <button
          type="button"
          class="delete"
          data-testid="inspector-delete"
          @click="$emit('remove')"
        >
          Delete node
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.inspector {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.head {
  flex: none;
  padding: 18px 20px 14px;
  border-bottom: 1px solid var(--line);
}
.kind {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.title {
  margin-top: 6px;
  font-family: var(--font-mono);
  font-size: var(--text-19);
  font-weight: 600;
  overflow-wrap: anywhere;
}
.body {
  flex: 1;
  min-height: 0;
  overflow: hidden auto;
  padding: 16px 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}
.note {
  margin: 0;
  font-size: var(--text-12-5);
  line-height: 1.45;
  color: var(--ink-muted);
}
.label {
  margin: 0 0 8px;
  font-size: var(--text-sm);
  font-weight: 400;
  color: var(--ink-muted);
}
.box {
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  overflow: hidden;
  background: var(--ground-canvas);
}
.port {
  display: grid;
  grid-template-columns: 26px 1fr auto;
  gap: var(--space-2);
  align-items: center;
  padding: 6px 10px;
}
.connect {
  grid-column: 1 / -1;
  min-width: 0;
  padding: 4px 6px;
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-sm);
}
.port + .port {
  border-top: 1px solid var(--line);
}
.dir,
.payload {
  font-family: var(--font-mono);
  color: var(--ink-muted);
}
.dir {
  font-size: var(--text-10-5);
}
.names {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
  overflow-wrap: anywhere;
}
.name {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
}
.payload,
.flag {
  font-size: var(--text-xs);
}
.flag {
  color: var(--ink-muted);
  text-align: right;
}
.details {
  margin: 0;
}
.detail {
  display: flex;
  gap: 10px;
  padding: 6px 0;
  border-top: 1px solid var(--line);
}
.detail dt {
  flex: none;
  width: 112px;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.detail dd {
  flex: 1;
  min-width: 0;
  margin: 0;
  font-family: var(--font-mono);
  font-size: var(--text-11-5);
  color: var(--ink-secondary);
  overflow-wrap: anywhere;
}
.delete {
  cursor: pointer;
  padding: 7px 13px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-7);
  background: none;
  color: var(--status-failed);
  font-size: var(--text-12-5);
  font-weight: 500;
}
</style>
