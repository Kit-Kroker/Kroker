<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  CommandPalette,
  ConsoleSidebar,
  type SidebarNavItem,
  type SidebarProject,
} from '@kroker/ui'
import { chatRows } from './shellChats'
import type { components } from '../api/generated/control-plane/schema'
import { formatShortcut } from '../shared/shortcuts'
import { useAuthStore } from './auth.store'
import { useCapabilitiesStore } from './capabilities.store'
import { useEventsStore } from './events.store'
import { p7CommandsOf } from './p7Commands'
import { useShellStore } from './shell.store'
import SignInView from './SignInView.vue'
import GateScreen from './GateScreen.vue'
import Toasts from './shell/Toasts.vue'
import NewWorkModal from '../features/work/NewWorkModal.vue'
import ChatDock from '../features/chat/ChatDock.vue'
import { useUiStore } from './ui.store'
import { useNarrow } from './useNarrow'

const auth = useAuthStore()
const caps = useCapabilitiesStore()
const events = useEventsStore()
const shell = useShellStore()
const ui = useUiStore()
const route = useRoute()
const router = useRouter()

const paletteOpen = ref(false)
let stopHintSub: (() => void) | null = null
let stopReconnectSub: (() => void) | null = null

const sidebarProjects = computed<SidebarProject[]>(() =>
  auth.projects.map((entry) => ({
    id: entry.project.id,
    name: entry.project.name,
    description: entry.description,
    colour: entry.project.colour,
  })),
)

const navItems = computed<SidebarNavItem[]>(() => [
  {
    id: 'inbox',
    glyph: '◉',
    waiting: true,
    label: 'Inbox',
    to: '/inbox',
    badge: shell.inboxForMeCount,
    active: route.path.startsWith('/inbox'),
  },
  {
    id: 'work',
    glyph: '▦',
    label: 'Work',
    to: '/work',
    badge: shell.workInFlightCount,
    active: route.path.startsWith('/work') || route.path.startsWith('/runs'),
  },
  {
    id: 'artifacts',
    glyph: '❐',
    label: 'Artifacts',
    to: '/artifacts',
    active: route.path.startsWith('/artifacts'),
  },
  {
    id: 'brain',
    glyph: '◈',
    label: 'Brain',
    to: '/brain',
    active: route.path.startsWith('/brain'),
  },
  {
    id: 'factory',
    glyph: '⌥',
    label: 'Factory',
    to: '/factory',
    active:
      route.path.startsWith('/factory') ||
      route.path.startsWith('/graphs') ||
      route.path.startsWith('/compare') ||
      route.path.startsWith('/interfaces'),
  },
  {
    id: 'lab',
    glyph: '⚗',
    label: 'Lab',
    to: '/lab',
    indented: true,
    active: route.path.startsWith('/lab'),
  },
  {
    id: 'automations',
    glyph: '↻',
    label: 'Automations',
    to: '/automations',
    active: route.path.startsWith('/automations'),
  },
  {
    id: 'metrics',
    glyph: '∿',
    label: 'Metrics',
    to: '/metrics',
    active: route.path.startsWith('/metrics'),
  },
])

const pinnedSet = computed(() => new Set(auth.preferences?.pinned_threads ?? []))

const sidebarChats = computed(() =>
  chatRows(shell.threads, shell.runs, {
    pinned: pinnedSet.value,
    activeId: route.path.startsWith('/chat/') ? route.path.slice('/chat/'.length) : null,
    now: new Date(),
  }),
)

const theme = computed<'dark' | 'light'>(() => auth.preferences?.theme ?? 'dark')

// "Open run board" opens the newest running chain run.
const runBoardId = computed(
  () =>
    Object.values(shell.runs)
      .filter((run) => run.mode === 'chain' && run.outcome === 'running')
      .sort((a, b) => b.started_at.localeCompare(a.started_at))[0]?.id ?? null,
)

const commands = computed(() =>
  p7CommandsOf({
    inboxCount: shell.inboxForMeCount,
    canStartWork: auth.canStartWork,
    canJudge: auth.canJudge,
    liveSwarmIds: shell.liveSwarmIds,
    runBoardId: runBoardId.value,
    graphs: shell.graphs,
  }),
)

watch(
  theme,
  (val) => {
    if (val === 'light') document.documentElement.dataset.theme = 'light'
    else delete document.documentElement.dataset.theme
  },
  { immediate: true },
)

async function refreshShell(): Promise<void> {
  await shell.refresh(auth.visibleProjectIds, auth.selectedProjectId)
}

function selectProject(projectId: string | null): void {
  auth.selectProject(projectId)
  void refreshShell()
}

// Below 1280px the sidebar is a drawer over the page (NFR-P7-13, D3).
const narrow = useNarrow()
const drawerOpen = ref(false)
const navToggle = ref<HTMLButtonElement | null>(null)
const navFrame = ref<HTMLElement | null>(null)

async function openDrawer(): Promise<void> {
  drawerOpen.value = true
  await nextTick()
  navFrame.value?.querySelector<HTMLElement>('button, a, input')?.focus()
}

/** Closed by the person, not by going somewhere: focus returns to the toggle. */
async function dismissDrawer(): Promise<void> {
  drawerOpen.value = false
  await nextTick()
  navToggle.value?.focus()
}

watch([narrow, () => route.fullPath], () => {
  drawerOpen.value = false
})

/** Every way out of the drawer closes it, also one that stays on this route. */
function go(path: string): void {
  drawerOpen.value = false
  void router.push(path)
}

function navigateItem(item: SidebarNavItem): void {
  go(item.to)
}

function openSettings(section = 'members'): void {
  go(`/settings/${section}`)
}

async function toggleTheme(): Promise<void> {
  const next = theme.value === 'dark' ? 'light' : 'dark'
  const ok = await auth.updatePreferences({ theme: next })
  ui.toast(
    ok ? `Theme switched to ${next} · saved for your account` : 'Could not save theme',
    ok ? 'done' : 'failed',
  )
}

function runCommand(id: string): void {
  paletteOpen.value = false
  if (id === 'open-inbox') void router.push('/inbox')
  else if (id === 'home') void router.push('/home')
  else if (id === 'open-work') void router.push('/work')
  else if (id === 'open-chat') void router.push('/chat')
  else if (id === 'open-brain') void router.push('/brain')
  else if (id === 'brain-quarantine') void router.push('/brain?tab=quarantine')
  else if (id === 'open-lab' || id === 'lab-health') void router.push('/lab')
  else if (id === 'approve-finalists') void router.push('/inbox')
  else if (id === 'connected-agents') void router.push('/factory?tab=connected-agents')
  else if (id === 'factory') void router.push('/factory')
  else if (id === 'open-automations') void router.push('/automations')
  else if (id === 'artifacts') void router.push('/artifacts')
  else if (id === 'metrics') void router.push('/metrics')
  else if (id === 'project-settings') openSettings('members')
  else if (id === 'where-data-lives') openSettings('data')
  else if (id === 'quotas') openSettings('quotas')
  else if (id === 'integrations') openSettings('integrations')
  else if (id === 'models') openSettings('models-keys')
  else if (id === 'open-run-board') void router.push(`/runs/${runBoardId.value}?tab=board`)
  else if (id.startsWith('design-')) void router.push(`/graphs/${id.slice('design-'.length)}`)
  else if (id === 'connect-agent') openSettings('my-agents')
  else if (id === 'compare') void router.push('/compare')
  else if (id === 'interfaces') void router.push('/interfaces')
  else if (id.startsWith('open-swarm-')) void router.push(`/runs/${id.slice('open-swarm-'.length)}`)
  else if (id === 'new-work-item') ui.openNewWork({ mode: 'chain' })
  else if (id === 'start-swarm') ui.openNewWork({ mode: 'swarm' })
}

function onRunCreated(run: components['schemas']['Run']): void {
  void refreshShell()
  // FR-SWM-005: a swarm opens its own view; a chain shows in Work.
  void router.push(run.mode === 'swarm' ? `/runs/${run.id}` : '/work')
}

/** The open drawer and the button that opened it are the whole tab order. */
function keepTabInDrawer(e: KeyboardEvent): void {
  const inside = navFrame.value?.querySelectorAll<HTMLElement>(
    'a[href], button:not(:disabled), input:not(:disabled), [tabindex]:not([tabindex="-1"])',
  )
  if (!navToggle.value || !inside?.length) return
  const items = [navToggle.value, ...inside]
  const at = items.indexOf(document.activeElement as HTMLElement)
  const edge = e.shiftKey ? at <= 0 : at < 0 || at === items.length - 1
  if (!edge) return
  e.preventDefault()
  items[e.shiftKey ? items.length - 1 : 0].focus()
}

function onKeydown(e: KeyboardEvent): void {
  if (e.key === 'Tab' && drawerOpen.value) {
    keepTabInDrawer(e)
    return
  }
  if ((e.metaKey || e.ctrlKey) && (e.key === 'k' || e.key === 'K')) {
    e.preventDefault()
    drawerOpen.value = false // an overlay never opens under the drawer
    paletteOpen.value = !paletteOpen.value
  } else if ((e.metaKey || e.ctrlKey) && (e.key === 'j' || e.key === 'J')) {
    e.preventDefault()
    drawerOpen.value = false
    ui.toggleChatDock(shell.threads[0]?.id ?? null)
  } else if (e.key === 'Escape') {
    // the drawer is on top, so it closes alone
    if (drawerOpen.value && !paletteOpen.value) {
      void dismissDrawer()
      return
    }
    paletteOpen.value = false
    ui.closeChatDock()
  }
}

onMounted(async () => {
  window.addEventListener('keydown', onKeydown)
  await auth.loadMe()
  if (auth.isAuthenticated) {
    await Promise.all([caps.load(), refreshShell(), shell.loadCompany(), shell.loadGraphs()])
    events.connect()
    stopHintSub = events.onHint((hint) => {
      void shell.handleHint(hint, auth.visibleProjectIds, auth.selectedProjectId)
    })
    stopReconnectSub = events.onReconnect(() => {
      void refreshShell()
    })
  }
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
  stopHintSub?.()
  stopReconnectSub?.()
  events.disconnect()
})
</script>

<template>
  <SignInView v-if="auth.status === 'unauthenticated'" />
  <GateScreen
    v-else-if="auth.status === 'loading' || auth.status === 'idle'"
    data-testid="p7-loading"
    role="status"
  >
    <p class="p7-gate-note">Loading console…</p>
  </GateScreen>
  <GateScreen v-else-if="auth.status === 'error'" failed data-testid="p7-error" role="alert">
    <p class="p7-gate-error">{{ auth.error ?? 'Failed to load console' }}</p>
  </GateScreen>
  <div v-else class="p7-shell" :class="{ 'is-narrow': narrow }" data-testid="p7-shell">
    <div v-if="narrow" class="p7-bar">
      <button
        ref="navToggle"
        type="button"
        class="p7-nav-toggle"
        data-testid="shell-nav-toggle"
        aria-label="Open navigation"
        :aria-expanded="drawerOpen"
        @click="drawerOpen ? dismissDrawer() : openDrawer()"
      >
        <span aria-hidden="true">☰</span>
      </button>
    </div>
    <div
      v-if="narrow && drawerOpen"
      class="p7-backdrop"
      data-testid="shell-nav-backdrop"
      @click="dismissDrawer"
    />
    <div
      ref="navFrame"
      class="p7-nav"
      :class="{ 'is-drawer': narrow, 'is-open': drawerOpen }"
      :inert="narrow && !drawerOpen"
    >
      <ConsoleSidebar
        :projects="sidebarProjects"
        :company-name="shell.companyName || undefined"
        :new-chat-active="route.path === '/' || route.path === '/home'"
        :selected-project-id="auth.selectedProjectId"
        :can-create-project="auth.canCreateProject"
        :nav-items="navItems"
        :agents-online="shell.agentsOnlineCount"
        :chats="sidebarChats"
        :theme="theme"
        :settings-label="caps.instanceSettingsLabel"
        @select-project="selectProject"
        @open-project-settings="openSettings('members')"
        @new-project="openSettings('members')"
        @new-chat="go('/home')"
        @navigate="navigateItem"
        @open-connected-agents="go('/factory')"
        @select-chat="(id) => go(`/chat/${id}`)"
        @open-settings="openSettings('members')"
        @toggle-theme="toggleTheme"
      />
    </div>
    <main class="p7-main" :inert="narrow && drawerOpen">
      <RouterView />
    </main>
    <Toasts />
    <NewWorkModal @created="onRunCreated" />
    <ChatDock />
    <CommandPalette
      :open="paletteOpen"
      :commands="commands"
      :shortcut-hint="formatShortcut('Mod+K')"
      @run="runCommand"
      @close="paletteOpen = false"
    />
  </div>
</template>

<style scoped>
.p7-shell {
  height: 100vh;
  display: flex;
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font-family: var(--font-sans);
  overflow: hidden;
}

.p7-shell.is-narrow {
  flex-direction: column;
}

/* Wide: the frame is not there, the sidebar is the shell's own column. */
.p7-nav {
  display: contents;
}

.p7-nav.is-drawer {
  display: block;
  position: fixed;
  inset: 0 auto 0 0;
  z-index: 60;
  visibility: hidden;
}

.p7-nav.is-drawer.is-open {
  visibility: visible;
}

.p7-backdrop {
  position: fixed;
  inset: 0;
  z-index: 55;
  background: var(--backdrop);
}

.p7-bar {
  flex: none;
  display: flex;
  align-items: center;
  padding: var(--space-1) var(--space-3);
  border-bottom: 1px solid var(--line);
  background: var(--ground-shell);
}

.p7-nav-toggle {
  width: 32px;
  height: 32px;
  border: 1px solid var(--line);
  border-radius: var(--radius-7);
  background: none;
  color: var(--ink-primary);
  font: inherit;
  cursor: pointer;
}

.p7-main {
  flex: 1;
  min-width: 0;
  min-height: 0;
  overflow-y: auto;
}

.p7-gate-error {
  margin: 0;
  font-size: var(--text-md);
}

.p7-gate-note {
  margin: 0;
  font-size: var(--text-md);
  color: var(--ink-muted);
}
</style>
