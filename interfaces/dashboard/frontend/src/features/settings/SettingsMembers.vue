<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import {
  ROLES,
  canManageProject,
  decidesFor,
  initials,
  personName,
  roleLabel,
} from './settings.adapter'

type Member = components['schemas']['Member']
type Mapping = components['schemas']['Deciders']['mappings'][number]
type Person = components['schemas']['Person']

const NO_CHANGE =
  'Roles cannot be changed yet: the members list carries no version to write against.'

const props = defineProps<{
  projectId: string | null
  projectName: string
}>()

const auth = useAuthStore()
const ui = useUiStore()

const members = ref<Member[] | null>(null)
const mappings = ref<Mapping[] | null>(null)
const directory = ref<Person[]>([])
const failed = ref(false)
let round = 0

const callerRole = computed(() => auth.projects.find((p) => p.project.id === props.projectId)?.role)
const canManage = computed(() => auth.canJudge && canManageProject(callerRole.value))
// Only an Owner grants Owner (FR-ID-013).
const grantable = computed(() => ROLES.filter((r) => r !== 'owner' || callerRole.value === 'owner'))

async function read<T>(request: Promise<{ data?: T; response: Response }>): Promise<T | null> {
  try {
    const { data, response } = await request
    return response.ok && data ? data : null
  } catch {
    return null
  }
}

async function load(): Promise<void> {
  const mine = ++round
  members.value = null
  mappings.value = null
  directory.value = []
  failed.value = false
  closeInvite()
  if (!props.projectId) return
  const params = { path: { project_id: props.projectId } }
  const [page, table, people] = await Promise.all([
    read(controlPlane.GET('/projects/{project_id}/members', { params })),
    read(controlPlane.GET('/projects/{project_id}/deciders', { params })),
    read(controlPlane.GET('/people')),
  ])
  if (mine !== round) return
  if (page) members.value = page.items
  else failed.value = true
  mappings.value = table?.mappings ?? null
  directory.value = people?.items ?? []
}

const rows = computed(() =>
  (members.value ?? []).map((m) => {
    const name = personName(m)
    const entry = directory.value.find((p) => p.id === m.person.id)
    const projects = entry?.projects.map((p) => p.project.name).join(', ')
    return {
      id: m.id,
      name: m.person.id === auth.me?.principal.id ? `${name} (you)` : name,
      initials: initials(name),
      meta: [
        entry?.title || 'title not recorded',
        projects ? `in ${projects}` : 'projects not recorded',
      ].join(' · '),
      role: roleLabel(m.role),
      decides: mappings.value ? decidesFor(m.role, mappings.value) : 'not recorded',
    }
  }),
)

const inviting = ref(false)
const email = ref('')
const inviteRole = ref<Member['role']>('developer')
const sending = ref(false)

function closeInvite(): void {
  inviting.value = false
  email.value = ''
  inviteRole.value = 'developer'
}

async function invite(): Promise<void> {
  const address = email.value.trim()
  const projectId = props.projectId
  if (!address || !projectId || sending.value) return
  sending.value = true
  const role = inviteRole.value
  try {
    const { response, error } = await controlPlane.POST('/projects/{project_id}/members', {
      params: {
        path: { project_id: projectId },
        header: { 'Idempotency-Key': `invite_${Date.now()}` },
      },
      body: { email: address, role },
    })
    if (response.ok) {
      ui.toast(`Invited ${address} as ${roleLabel(role)}`, 'done')
      if (props.projectId === projectId) closeInvite()
    } else {
      const detail = (error as { detail?: string } | undefined)?.detail
      ui.toast(detail || 'Could not send the invite', 'failed')
    }
  } catch {
    ui.toast('Could not send the invite', 'failed')
  } finally {
    sending.value = false
  }
}

watch(() => props.projectId, load, { immediate: true })
</script>

<template>
  <div class="members" data-testid="settings-members">
    <p v-if="!projectId" class="s-note">Select a project to view members.</p>
    <StateNote kind="error" v-else-if="failed" data-testid="members-error">
      The members could not be loaded.
    </StateNote>
    <StateNote kind="loading" v-else-if="!members">Loading members…</StateNote>
    <StateNote kind="empty" v-else-if="rows.length === 0" data-testid="members-empty"
      >No members yet.</StateNote
    >
    <div v-else class="list">
      <div v-for="row in rows" :key="row.id" class="s-card s-row member" data-testid="member-row">
        <span class="avatar" aria-hidden="true" data-testid="member-avatar">{{
          row.initials
        }}</span>
        <span class="who">
          <span class="name" data-testid="member-name">{{ row.name }}</span>
          <span class="meta" data-testid="member-meta">{{ row.meta }}</span>
        </span>
        <span class="role" data-testid="member-role">{{ row.role }}</span>
        <span class="decides" data-testid="member-decides">{{ row.decides }}</span>
        <button
          type="button"
          class="s-btn"
          disabled
          :title="NO_CHANGE"
          :data-testid="`member-change-${row.id}`"
        >
          Change
        </button>
      </div>
    </div>

    <template v-if="projectId && canManage">
      <button
        v-if="!inviting"
        type="button"
        class="s-btn invite-open"
        data-testid="invite-open"
        @click="inviting = true"
      >
        + Invite to {{ projectName }}
      </button>
      <form v-else class="invite" data-testid="invite-form" @submit.prevent="invite">
        <input
          v-model="email"
          type="email"
          required
          class="s-input email"
          aria-label="Email"
          placeholder="name@company.com"
          data-testid="invite-email"
        />
        <select v-model="inviteRole" class="s-input" aria-label="Role" data-testid="invite-role">
          <option v-for="r in grantable" :key="r" :value="r">{{ roleLabel(r) }}</option>
        </select>
        <button type="submit" class="s-btn" :disabled="sending" data-testid="invite-submit">
          Send invite
        </button>
        <button type="button" class="s-btn" @click="closeInvite">Cancel</button>
      </form>
    </template>
  </div>
</template>

<style scoped src="./settings.page.css"></style>
<style scoped>
.members {
  max-width: 1000px;
}

.list {
  max-width: 1000px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.member {
  grid-template-columns: 34px minmax(0, 1fr) 180px 200px 90px;
}

.avatar {
  width: 30px;
  height: 30px;
  box-sizing: border-box;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-9);
  background: var(--ground-raised);
  font-size: var(--text-xs);
  font-weight: 600;
}

.who {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.name {
  font-size: var(--text-14);
  font-weight: 500;
}

.meta {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.role {
  font-size: var(--text-md);
}

.decides {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
  overflow-wrap: anywhere;
}

.invite-open {
  margin-top: var(--space-3);
  padding: 7px 14px;
  border-radius: var(--radius-md);
  font-size: var(--text-md);
}

.invite {
  margin-top: var(--space-3);
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.email {
  flex: 1;
  max-width: 320px;
}
</style>
