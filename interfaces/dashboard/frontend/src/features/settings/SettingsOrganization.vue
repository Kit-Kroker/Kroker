<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, onMounted, ref } from 'vue'
import { useAuthStore } from '../../app/auth.store'
import { useCapabilitiesStore } from '../../app/capabilities.store'
import { useUiStore } from '../../app/ui.store'
import { day } from './you.adapter'

const ADDS = [
  'Teams and business units, SAML SSO and SCIM provisioning',
  'Custom roles, escalation chains with SLA, delegation and two-person approval',
  'A second approver for proposals and publishing',
  'Company templates and locked pipelines',
  'Immutable audit log and SIEM export',
  'Company and team budgets with chargeback',
  'External secret stores',
  'Team memory banks and Brain spaces',
  'High availability and support with SLA',
]

const auth = useAuthStore()
const caps = useCapabilitiesStore()
const ui = useUiStore()

const key = ref('')
const busy = ref(false)

const licence = computed(() => caps.capabilities?.licence ?? null)
const limits = computed(() => caps.capabilities?.limits)
const features = computed(() =>
  Object.entries(caps.capabilities?.features ?? {})
    .filter(([, on]) => on)
    .map(([flag]) => flag),
)

async function activate(): Promise<void> {
  const text = key.value.trim()
  if (!text || busy.value) return
  busy.value = true
  try {
    if (await caps.uploadLicense(text)) {
      key.value = ''
      ui.toast('Licence activated · capabilities updated', 'done')
    } else {
      ui.toast(caps.error ?? 'Invalid licence key', 'failed')
    }
  } catch {
    ui.toast('Invalid licence key', 'failed')
  } finally {
    busy.value = false
  }
}

onMounted(() => {
  if (!caps.loaded) void caps.load()
})
</script>

<template>
  <section class="org" data-testid="settings-organization">
    <template v-if="!caps.loaded">
      <StateNote kind="error" v-if="caps.error" data-testid="organization-error">
        The edition could not be read.
      </StateNote>
      <p v-else class="s-note">Reading the edition…</p>
    </template>
    <template v-else>
      <div class="s-card card">
        <span class="s-note">Edition</span>
        <strong class="edition" data-testid="edition-label">
          {{ caps.isCommunity ? 'Community' : 'Enterprise' }}
        </strong>
        <p class="s-note" data-testid="never-paid">
          Agent safety and quality are never paid: containment, gates, the ADR-6 check, secret
          redaction, per-run credentials, benchmarks and shadow mode.
        </p>
      </div>

      <div v-if="caps.isCommunity" class="s-card card" data-testid="enterprise-adds">
        <h2 class="s-title">What Enterprise adds</h2>
        <ul class="adds">
          <li v-for="item in ADDS" :key="item">{{ item }}</li>
        </ul>
      </div>

      <div v-else class="s-card card" data-testid="licence-facts">
        <h2 class="s-title">Licence</h2>
        <p v-if="licence?.read_only" class="s-error" data-testid="licence-read-only">
          The licence is past its grace period: Enterprise settings are read-only. Running work does
          not stop.
        </p>
        <span>Seats {{ limits?.seats ?? 'no limit' }}</span>
        <span>Projects {{ limits?.projects ?? 'no limit' }}</span>
        <template v-if="licence">
          <span>Expires {{ day(licence.expires_at) }}</span>
          <span v-if="licence.grace_until">Grace until {{ day(licence.grace_until) }}</span>
        </template>
        <span v-else>No licence stored</span>
        <ul v-if="features.length" class="features">
          <li v-for="flag in features" :key="flag">{{ flag }}</li>
        </ul>
        <span v-else>No features enabled</span>
      </div>

      <form
        v-if="auth.canJudge && auth.isCompanyOwner"
        class="s-card card"
        data-testid="license-upload-box"
        @submit.prevent="activate"
      >
        <label class="s-field">
          Licence key
          <textarea
            v-model="key"
            rows="3"
            class="s-input key"
            placeholder="Paste a signed licence key"
            data-testid="license-input"
          />
        </label>
        <!-- A click, not a form submit: the key is sent once. -->
        <button
          type="button"
          class="s-btn s-btn-primary activate"
          :disabled="!key.trim() || busy"
          data-testid="license-submit"
          @click="activate"
        >
          Activate licence
        </button>
      </form>
    </template>
  </section>
</template>

<style scoped src="./settings.page.css"></style>
<style scoped>
.org {
  max-width: 1000px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 16px 18px;
  border-radius: var(--radius-lg);
  font-size: var(--text-md);
}

.card .s-title {
  margin: 0;
}

.edition {
  font-size: var(--text-lg);
}

.adds,
.features {
  margin: 0;
  padding-left: 18px;
  line-height: 1.6;
  color: var(--ink-secondary);
}

.features {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
}

.key {
  font-family: var(--font-mono);
}

.activate {
  align-self: flex-start;
}
</style>
