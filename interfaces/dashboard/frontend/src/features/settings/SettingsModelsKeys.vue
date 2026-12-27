<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { onMounted, ref } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import AddProviderModal from './AddProviderModal.vue'
import SettingsBudgets from './SettingsBudgets.vue'
import SettingsModelRouting from './SettingsModelRouting.vue'
import { money, projectCount, sourceKind } from './company.adapter'

type Source = components['schemas']['ModelSource']

defineProps<{
  canManage: boolean
  projectId: string | null
  projectName: string
}>()

const sources = ref<Source[] | null>(null)
const failed = ref(false)
const adding = ref(false)
let round = 0

async function load(): Promise<void> {
  const mine = ++round
  try {
    const { data, response } = await controlPlane.GET('/models')
    if (mine !== round) return
    if (response.ok && data) {
      sources.value = data.items
      failed.value = false
    } else failed.value = true
  } catch {
    if (mine === round) failed.value = true
  }
}

function added(): void {
  adding.value = false
  void load()
}

onMounted(() => {
  void load()
})
</script>

<template>
  <section class="models" data-testid="settings-models-keys">
    <div class="s-card banner" data-testid="models-banner">
      <span class="shield" aria-hidden="true">⛨</span>
      <p class="banner-text">
        <strong>Agents never see these credentials.</strong> Each run gets a short-lived token to
        the Kroker model proxy, scoped to the models its roles may use and to the run budget,
        revoked when the run ends. The proxy holds the real keys in the vault (E-59), meters every
        call (E-60) and checks ADR-6 by model id.
        <span class="planned">Planned: today keys are worker environment variables.</span>
      </p>
      <button
        v-if="canManage"
        type="button"
        class="s-btn s-btn-primary add"
        data-testid="add-provider-btn"
        @click="adding = true"
      >
        + Add provider
      </button>
    </div>

    <div>
      <h2 class="s-title">Sources</h2>
      <StateNote kind="error" v-if="failed" data-testid="sources-error">
        The model sources could not be loaded.
      </StateNote>
      <StateNote kind="loading" v-else-if="!sources">Loading model sources…</StateNote>
      <StateNote kind="empty" v-else-if="sources.length === 0">No model sources yet.</StateNote>
      <div v-else class="grid">
        <article
          v-for="s in sources"
          :key="s.id"
          class="s-card source"
          :data-testid="`provider-card-${s.id}`"
        >
          <span class="name">{{ s.id }}</span>
          <span class="kind">{{ sourceKind(s.kind) }}</span>
          <dl class="facts">
            <dt>credential</dt>
            <dd class="mono">
              {{
                s.masked_credential ??
                (s.kind === 'cloud_iam_role' ? 'no stored secret' : 'not recorded')
              }}
            </dd>
            <dt>models</dt>
            <dd class="mono">{{ s.models.join(', ') }}</dd>
            <dt>data</dt>
            <dd>{{ s.data_terms ?? 'not recorded' }}</dd>
            <dt>30 days</dt>
            <dd class="mono">{{ money(s.spend_30d) }}</dd>
          </dl>
          <span class="set-by">set by {{ s.set_by }} · {{ projectCount(s.projects.length) }}</span>
          <span v-if="s.kind === 'coding_plan'" class="warn" data-testid="source-warning">
            Subscription endpoint. Check the provider’s terms before more people and projects use
            it.
          </span>
          <div v-if="canManage && s.kind !== 'cloud_iam_role'" class="actions">
            <button
              type="button"
              class="s-btn"
              disabled
              title="Rotating needs the secret’s name, which the model source does not carry."
              :data-testid="`rotate-${s.id}`"
            >
              Rotate
            </button>
          </div>
        </article>
      </div>
    </div>

    <SettingsModelRouting :project-id="projectId" :project-name="projectName" />
    <SettingsBudgets :can-manage="canManage" />

    <AddProviderModal :open="adding" @close="adding = false" @added="added" />
  </section>
</template>

<style scoped src="./settings.page.css"></style>
<style scoped>
.models {
  max-width: 1240px;
  display: flex;
  flex-direction: column;
  gap: 26px;
}

.banner {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  padding: 14px 16px;
  border-color: var(--line-strong);
  border-radius: var(--radius-lg);
}

.shield {
  font-size: var(--text-18);
  color: var(--status-done);
}

.banner-text {
  flex: 1;
  min-width: 0;
  margin: 0;
  font-size: var(--text-md);
  line-height: 1.55;
  color: var(--ink-secondary);
}

.banner-text strong {
  color: var(--ink-primary);
}

.planned {
  color: var(--ink-muted);
}

.add {
  flex: none;
  padding: 7px 14px;
}

.grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.source {
  min-width: 0;
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.name {
  font-size: var(--text-14);
  font-weight: 600;
  overflow-wrap: anywhere;
}

.kind {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.facts {
  margin: 0;
  display: grid;
  grid-template-columns: 62px minmax(0, 1fr);
  gap: 3px 8px;
  font-size: var(--text-xs);
}

.facts dt,
.set-by {
  color: var(--ink-muted);
}

.facts dd {
  margin: 0;
  color: var(--ink-secondary);
  overflow-wrap: anywhere;
}

.mono {
  font-family: var(--font-mono);
}

.set-by {
  font-size: var(--text-xs);
}

.warn {
  font-size: var(--text-xs);
  line-height: 1.45;
  color: var(--status-waiting);
}

.actions {
  margin-top: auto;
}
</style>
