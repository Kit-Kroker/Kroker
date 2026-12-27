import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { controlPlane as defaultControlPlane } from '../api/clients'
import type { components } from '../api/generated/control-plane/schema'

export type Capabilities = components['schemas']['Capabilities']
export type Licence = components['schemas']['Licence']
export type ControlPlaneClient = typeof defaultControlPlane

export const useCapabilitiesStore = defineStore('capabilities', () => {
  const capabilities = ref<Capabilities | null>(null)
  const loaded = ref(false)
  const error = ref<string | null>(null)

  const edition = computed(() => capabilities.value?.edition ?? 'community')
  const isCommunity = computed(() => edition.value === 'community')
  const isEnterprise = computed(() => edition.value !== 'community')
  const isEnterpriseReadOnly = computed(() => capabilities.value?.licence?.read_only === true)

  // FR-ID-043: Community shows "Instance settings" instead of "Company".
  const instanceSettingsLabel = computed(() =>
    isCommunity.value ? 'Instance settings' : 'Company',
  )

  function hasCapability(flag: string): boolean {
    return capabilities.value?.features?.[flag] === true
  }

  async function load(client: ControlPlaneClient = defaultControlPlane): Promise<void> {
    error.value = null
    const { data, error: err, response } = await client.GET('/capabilities')
    if (!response.ok || !data) {
      error.value = err?.detail ?? err?.title ?? 'Failed to load capabilities'
      return
    }
    capabilities.value = data
    loaded.value = true
  }

  async function uploadLicense(
    fileContent: string,
    client: ControlPlaneClient = defaultControlPlane,
  ): Promise<Licence | null> {
    error.value = null
    const {
      data,
      error: err,
      response,
    } = await client.PUT('/license', {
      body: fileContent,
      // The signed file goes as it is: the default serializer would quote it.
      bodySerializer: (body) => body,
      headers: { 'Content-Type': 'application/octet-stream' },
    })
    if (!response.ok || !data) {
      error.value = err?.detail ?? err?.title ?? 'Failed to verify licence'
      return null
    }
    await load(client)
    return data
  }

  return {
    capabilities,
    loaded,
    error,
    edition,
    isCommunity,
    isEnterprise,
    isEnterpriseReadOnly,
    instanceSettingsLabel,
    hasCapability,
    load,
    uploadLicense,
  }
})
