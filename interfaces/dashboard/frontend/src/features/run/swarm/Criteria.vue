<script setup lang="ts">
import StateNote from '../../../shared/StateNote.vue'
import type { components } from '../../../api/generated/control-plane/schema'
import { decodeClassB } from '../../../shared/classB'
import { agentCell, verifiedCell } from './swarm.adapter'

type Criterion = components['schemas']['SwarmRun']['criteria'][number]

defineProps<{ criteria: Criterion[] }>()
</script>

<template>
  <section class="criteria" data-testid="swarm-criteria">
    <h2 class="title">Acceptance criteria</h2>
    <StateNote kind="empty" v-if="criteria.length === 0">No criteria recorded.</StateNote>
    <div v-for="(c, i) in criteria" :key="i" class="card" :data-testid="`swarm-criterion-${i}`">
      <span class="text"
        ><span class="n">{{ i + 1 }}.</span> {{ decodeClassB(c.text) }}</span
      >
      <div class="zones">
        <span
          class="zone agent"
          data-testid="criterion-agent-zone"
          :data-said="agentCell(c.agent_says).said"
        >
          {{ agentCell(c.agent_says).text }}
        </span>
        <span
          class="zone system"
          data-testid="criterion-system-zone"
          :data-tone="verifiedCell(c).tone"
        >
          {{ verifiedCell(c).text }}
        </span>
      </div>
    </div>
    <p class="fine" data-testid="criteria-footnote">
      Dashed: what an agent says (agent zone). Solid: what Kroker or a person verified (system
      zone). Only the solid one counts.
    </p>
  </section>
</template>

<style scoped>
.criteria {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.title {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 600;
}

.card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-shell);
}

.text {
  font-size: var(--text-md);
  line-height: 1.4;
  overflow-wrap: anywhere;
}

.n {
  font-family: var(--font-mono);
  color: var(--ink-muted);
}

.zones {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
  font-size: var(--text-xs);
}

.zone {
  padding: 4px 7px;
  border-radius: var(--radius-6);
  color: var(--ink-muted);
}

.agent {
  border: 1px dashed var(--line-strong);
}

.agent[data-said='true'] {
  color: var(--ink-primary);
}

.system {
  border: 1px solid var(--line-strong);
}

.system[data-tone='done'] {
  color: var(--status-done);
}

.system[data-tone='failed'] {
  color: var(--status-failed);
}

.system[data-tone='waiting'] {
  color: var(--status-waiting);
}

.fine {
  margin: 0;
  font-size: var(--text-xs);
  line-height: 1.5;
  color: var(--ink-muted);
}
</style>
