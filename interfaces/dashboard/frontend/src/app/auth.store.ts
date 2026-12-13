import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import {
  controlPlane as defaultControlPlane,
  getGatewayToken,
  setGatewayToken,
} from '../api/clients'
import type { components } from '../api/generated/control-plane/schema'

export type Me = components['schemas']['Me']
export type MeProject = components['schemas']['MeProject']
export type Preferences = components['schemas']['Preferences']
export type PreferencesPatch = components['schemas']['PreferencesPatch']
export type Principal = components['schemas']['Principal']
export type ControlPlaneClient = typeof defaultControlPlane

export type AuthStatus = 'idle' | 'loading' | 'authenticated' | 'unauthenticated' | 'error'

export const useAuthStore = defineStore('auth', () => {
  const status = ref<AuthStatus>('idle')
  const me = ref<Me | null>(null)
  const etag = ref<string | null>(null)
  const selectedProjectId = ref<string | null>(null)
  const error = ref<string | null>(null)

  const principal = computed<Principal | null>(() => me.value?.principal ?? null)
  const projects = computed<MeProject[]>(() => me.value?.projects ?? [])
  const preferences = computed<Preferences | null>(() => me.value?.preferences ?? null)

  const isAuthenticated = computed(() => status.value === 'authenticated' && me.value !== null)

  // Rule 15 (FR-X-009): agent principals never see judging controls.
  const isAgentPrincipal = computed(() => {
    const kind = principal.value?.kind as string | undefined
    return kind === 'agent_session' || kind === 'agent'
  })

  const canJudge = computed(() => isAuthenticated.value && !isAgentPrincipal.value)

  const currentMembership = computed<MeProject | null>(() => {
    if (!selectedProjectId.value) return null
    return projects.value.find((p) => p.project.id === selectedProjectId.value) ?? null
  })

  const isCompanyOwner = computed(() => projects.value.some((p) => p.role === 'owner'))

  const canCreateProject = computed(() => canJudge.value && isCompanyOwner.value)

  const canStartWork = computed(() => {
    if (!canJudge.value) return false
    if (selectedProjectId.value) {
      const role = currentMembership.value?.role
      return Boolean(role && role !== 'viewer')
    }
    return projects.value.some((p) => p.role !== 'viewer')
  })

  const visibleProjectIds = computed(() => projects.value.map((p) => p.project.id))

  async function loadMe(client: ControlPlaneClient = defaultControlPlane): Promise<void> {
    status.value = 'loading'
    error.value = null
    const { data, error: err, response } = await client.GET('/me')
    if (response.status === 401) {
      me.value = null
      etag.value = null
      selectedProjectId.value = null
      status.value = 'unauthenticated'
      return
    }
    if (!response.ok || !data) {
      me.value = null
      status.value = 'error'
      error.value = err?.detail ?? err?.title ?? 'Failed to load identity'
      return
    }
    me.value = data
    etag.value = response.headers.get('etag')
    if (
      selectedProjectId.value &&
      !data.projects.some((p) => p.project.id === selectedProjectId.value)
    ) {
      selectedProjectId.value = null
    }
    status.value = 'authenticated'
  }

  function selectProject(projectId: string | null): void {
    if (projectId === null) {
      selectedProjectId.value = null
      return
    }
    if (projects.value.some((p) => p.project.id === projectId)) {
      selectedProjectId.value = projectId
    }
  }

  async function updatePreferences(
    patch: PreferencesPatch,
    client: ControlPlaneClient = defaultControlPlane,
  ): Promise<boolean> {
    if (!me.value) return false
    const previous: Preferences = {
      theme: me.value.preferences.theme,
      pinned_threads: [...me.value.preferences.pinned_threads],
    }
    me.value = {
      ...me.value,
      preferences: {
        ...me.value.preferences,
        ...patch,
      },
    }
    const {
      data,
      error: err,
      response,
    } = await client.PATCH('/me/preferences', {
      params: { header: { 'If-Match': etag.value ?? '"0"' } },
      body: patch,
    })
    if (!response.ok || !data) {
      me.value = { ...me.value, preferences: previous }
      error.value = err?.detail ?? err?.title ?? 'Failed to save preferences'
      return false
    }
    const nextEtag = response.headers.get('etag')
    if (nextEtag) etag.value = nextEtag
    me.value = { ...me.value, preferences: data }
    return true
  }

  async function logout(client: ControlPlaneClient = defaultControlPlane): Promise<void> {
    await client.POST('/auth/logout').catch(() => {})
    me.value = null
    etag.value = null
    selectedProjectId.value = null
    setGatewayToken(null)
    status.value = 'unauthenticated'
  }

  async function mintGatewayToken(
    client: ControlPlaneClient = defaultControlPlane,
  ): Promise<string | null> {
    const { data, response } = await client.POST('/gateway-tokens')
    if (!response.ok || !data) return null
    setGatewayToken(data.access_token)
    return data.access_token
  }

  async function ensureGatewayToken(
    client: ControlPlaneClient = defaultControlPlane,
  ): Promise<string | null> {
    const existing = getGatewayToken()
    if (existing) return existing
    return mintGatewayToken(client)
  }

  return {
    status,
    me,
    etag,
    selectedProjectId,
    error,
    principal,
    projects,
    preferences,
    isAuthenticated,
    isAgentPrincipal,
    canJudge,
    currentMembership,
    isCompanyOwner,
    canCreateProject,
    canStartWork,
    visibleProjectIds,
    loadMe,
    selectProject,
    updatePreferences,
    logout,
    mintGatewayToken,
    ensureGatewayToken,
  }
})
