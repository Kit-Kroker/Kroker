import { beforeEach, describe, expect, it } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { createKrokerClients } from '../api/clients'
import { useMswServer } from '../api/msw.node'
import { useCapabilitiesStore } from './capabilities.store'

useMswServer()
const liveFetch: typeof fetch = (i, init) => globalThis.fetch(i, init)

describe('useCapabilitiesStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('loads Community capabilities and Instance settings label', async () => {
    const { controlPlane } = createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
    })
    const caps = useCapabilitiesStore()
    await caps.load(controlPlane)

    expect(caps.loaded).toBe(true)
    expect(caps.edition).toBe('community')
    expect(caps.isCommunity).toBe(true)
    expect(caps.instanceSettingsLabel).toBe('Instance settings')
    expect(caps.hasCapability('sso')).toBe(false)
  })

  it('renders Enterprise flags and Company label when enabled', async () => {
    const { controlPlane } = createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
      exampleHeader: () => 'flags-on',
    })
    const caps = useCapabilitiesStore()
    await caps.load(controlPlane)

    expect(caps.edition).toBe('enterprise')
    expect(caps.isEnterprise).toBe(true)
    expect(caps.instanceSettingsLabel).toBe('Company')
    expect(caps.hasCapability('sso')).toBe(true)
    expect(caps.hasCapability('custom_roles')).toBe(false)
  })

  it('uploads a licence key and reloads capabilities', async () => {
    const { controlPlane } = createKrokerClients({
      controlBaseUrl: 'https://kroker.test/api/v1',
      dataBaseUrl: 'https://kroker.test/data/v1',
      fetch: liveFetch,
    })
    const caps = useCapabilitiesStore()
    const licence = await caps.uploadLicense('signed-licence-bytes', controlPlane)

    expect(licence?.seats).toBe(25)
    expect(caps.loaded).toBe(true)
  })
})
