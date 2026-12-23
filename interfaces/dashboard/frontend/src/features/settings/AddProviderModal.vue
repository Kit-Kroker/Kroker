<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Modal } from '@kroker/ui'
import { controlPlane, dataPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { providerNote, sourceKind } from './company.adapter'
import { useWrite } from './company.write'

type Kind = components['schemas']['ModelProviderCreate']['kind']

const KINDS: Kind[] = ['api_key', 'coding_plan', 'cloud_iam_role', 'company_gateway']
const SEGMENTS: Record<Kind, string> = {
  api_key: sourceKind('api_key'),
  coding_plan: sourceKind('coding_plan'),
  cloud_iam_role: 'Cloud IAM role',
  company_gateway: sourceKind('company_gateway'),
}

const props = defineProps<{ open: boolean }>()
const emit = defineEmits<{ close: []; added: [] }>()

const auth = useAuthStore()
const ui = useUiStore()
const { busy, write } = useWrite()

const kind = ref<Kind>('api_key')
const secretName = ref('company/model-key')
const secretValue = ref('')
const models = ref('')
const dataTerms = ref('')

const iam = computed(() => kind.value === 'cloud_iam_role')
const modelList = computed(() =>
  models.value
    .split(',')
    .map((m) => m.trim())
    .filter(Boolean),
)
const ready = computed(
  () =>
    modelList.value.length > 0 &&
    (iam.value || (!!secretName.value.trim() && !!secretValue.value.trim())),
)

// The key never outlives the dialog.
watch(
  () => props.open,
  () => {
    secretValue.value = ''
  },
)

async function submit(): Promise<void> {
  if (!ready.value || busy.value) return
  const name = secretName.value.trim()
  if (!iam.value) {
    const stored = await write(async () => {
      await auth.ensureGatewayToken()
      return dataPlane.PUT('/secrets/{name}', {
        params: { path: { name } },
        body: { value: secretValue.value.trim() },
      })
    }, 'Could not store the secret')
    if (!stored) return
  }
  const terms = dataTerms.value.trim()
  const out = await write(
    () =>
      controlPlane.POST('/models/providers', {
        params: { header: { 'Idempotency-Key': `mod_${Date.now()}` } },
        body: {
          kind: kind.value,
          ...(iam.value ? {} : { secret_ref: `secret:${name}` }),
          models: modelList.value,
          ...(terms ? { data_terms: terms } : {}),
        },
      }),
    'Could not add the provider',
  )
  if (!out) return
  secretValue.value = ''
  ui.toast(
    iam.value ? 'Model provider added' : 'Model provider added · secret stored in data plane only',
    'done',
  )
  emit('added')
}

function close(): void {
  secretValue.value = ''
  emit('close')
}
</script>

<template>
  <Modal
    :open="open"
    title="Add a model provider"
    style="width: 640px"
    data-testid="add-provider-modal"
    @close="close"
  >
    <form id="add-provider-form" class="form" @submit.prevent="submit">
      <div class="segments">
        <button
          v-for="k in KINDS"
          :key="k"
          type="button"
          class="segment"
          :aria-pressed="kind === k"
          :data-testid="`provider-kind-${k}`"
          @click="kind = k"
        >
          {{ SEGMENTS[k] }}
        </button>
      </div>
      <template v-if="!iam">
        <label class="s-field">
          Secret name (a secret with the same name is replaced)
          <input v-model="secretName" class="s-input" data-testid="provider-secret-name" />
        </label>
        <label class="s-field">
          {{ kind === 'company_gateway' ? 'Gateway token' : 'API key' }}
          <input
            v-model="secretValue"
            type="password"
            autocomplete="off"
            class="s-input"
            data-testid="provider-secret-input"
          />
        </label>
      </template>
      <label class="s-field">
        Models (comma-separated)
        <input v-model="models" class="s-input" data-testid="provider-models" />
      </label>
      <label class="s-field">
        Data terms (optional)
        <input v-model="dataTerms" class="s-input" data-testid="provider-data-terms" />
      </label>
      <p class="s-note" data-testid="provider-note">{{ providerNote(kind) }}</p>
    </form>

    <template #footer>
      <span class="s-note foot-note">Owners only</span>
      <button type="button" class="s-btn" @click="close">Cancel</button>
      <button
        type="submit"
        form="add-provider-form"
        class="s-btn s-btn-primary"
        data-testid="submit-provider-btn"
        :disabled="!ready || busy"
      >
        Save
      </button>
    </template>
  </Modal>
</template>

<style scoped src="./settings.page.css"></style>
<style scoped>
.form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.segments {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  padding: 3px;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-shell);
}

.segment {
  padding: 5px 10px;
  border: 0;
  border-radius: var(--radius-6);
  background: transparent;
  color: var(--ink-secondary);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

.segment[aria-pressed='true'] {
  background: var(--ink-primary);
  color: var(--ink-inverse);
}

.foot-note {
  align-self: center;
  margin-right: auto;
}
</style>
