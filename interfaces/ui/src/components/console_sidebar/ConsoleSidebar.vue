<script setup lang="ts">
import { computed, ref } from 'vue'
import StatusPip from '../status_pip/StatusPip.vue'

export interface SidebarProject {
  id: string
  name: string
  description?: string
  colour?: string
}

export interface SidebarNavItem {
  id: string
  label: string
  to: string
  badge?: number
  indented?: boolean
  active?: boolean
  glyph?: string
  /** The badge counts what waits on the caller: shown in the waiting colour. */
  waiting?: boolean
}

export interface SidebarChatItem {
  id: string
  title: string
  subtitle?: string
  status: string
  needsYou?: boolean
  pinned?: boolean
  closed?: boolean
  tooltip?: string
  active?: boolean
  mode?: string
}

const props = withDefaults(
  defineProps<{
    workspaceName?: string
    companyName?: string
    newChatActive?: boolean
    projects: SidebarProject[]
    selectedProjectId: string | null
    canCreateProject?: boolean
    navItems: SidebarNavItem[]
    agentsOnline: number
    chats: SidebarChatItem[]
    theme: 'dark' | 'light'
    settingsLabel?: string
  }>(),
  {
    workspaceName: 'Kroker',
    companyName: undefined,
    canCreateProject: false,
    settingsLabel: 'Settings',
  },
)

const emit = defineEmits<{
  selectProject: [id: string | null]
  newProject: []
  openProjectSettings: []
  newChat: []
  navigate: [item: SidebarNavItem]
  openConnectedAgents: []
  selectChat: [id: string]
  openSettings: []
  toggleTheme: []
}>()

const switcherOpen = ref(false)
const switcherButton = ref<HTMLButtonElement | null>(null)

/** Escape closes the menu only, not what lies under it. */
function onSwitcherEscape(e: KeyboardEvent): void {
  if (!switcherOpen.value) return
  e.stopPropagation()
  switcherOpen.value = false
  switcherButton.value?.focus()
}
const searchQuery = ref('')

const activeProject = computed(
  () => props.projects.find((p) => p.id === props.selectedProjectId) ?? null,
)

const workspaceLine = computed(() =>
  props.companyName ? `${props.workspaceName} · ${props.companyName}` : props.workspaceName,
)

const filteredChats = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  if (!q) return props.chats
  return props.chats.filter(
    (c) => c.title.toLowerCase().includes(q) || (c.subtitle ?? '').toLowerCase().includes(q),
  )
})

const pinnedChats = computed(() => filteredChats.value.filter((c) => c.pinned === true))

const todayChats = computed(() =>
  filteredChats.value
    .filter((c) => !c.pinned && !c.closed)
    .sort((a, b) => Number(Boolean(b.needsYou)) - Number(Boolean(a.needsYou))),
)

const earlierChats = computed(() =>
  filteredChats.value.filter((c) => !c.pinned && c.closed === true),
)

// 'chat' is a thread with no run: a hollow dot, not an unknown status.
const chatGroups = computed(() =>
  [
    { id: 'pinned', label: 'Pinned', chats: pinnedChats.value },
    { id: 'today', label: 'Today', chats: todayChats.value },
    { id: 'earlier', label: 'Earlier', chats: earlierChats.value },
  ].filter(
    (group) => group.chats.length > 0 || (group.id === 'pinned' && !searchQuery.value.trim()),
  ),
)

const KNOWN_STATUSES = new Set([
  'chat',
  'waiting',
  'running',
  'queued',
  'completed',
  'failed',
  'rejected',
  'escalated',
])

function pipKindOf(status: string): string {
  if (status === 'waiting') return 'waiting'
  if (status === 'running') return 'running'
  if (status === 'queued') return 'queued'
  if (status === 'completed') return 'done'
  if (status === 'failed' || status === 'rejected' || status === 'escalated') return 'failed'
  return 'pending'
}

function isUnknownStatus(status: string): boolean {
  return !KNOWN_STATUSES.has(status)
}

function chooseProject(id: string | null): void {
  switcherOpen.value = false
  emit('selectProject', id)
}

function openProjectSettingsFromMenu(): void {
  switcherOpen.value = false
  emit('openProjectSettings')
}

function openNewProjectFromMenu(): void {
  switcherOpen.value = false
  emit('newProject')
}

function initialsOf(name: string): string {
  const clean = name.trim()
  return clean ? clean.slice(0, 1).toUpperCase() : '?'
}
</script>

<template>
  <aside class="cmp-console-sidebar" aria-label="Console navigation">
    <div class="switcher-wrap" @keydown.esc="onSwitcherEscape">
      <button
        ref="switcherButton"
        type="button"
        class="switcher-btn"
        data-testid="project-switcher"
        :aria-expanded="switcherOpen"
        @click="switcherOpen = !switcherOpen"
      >
        <span class="switcher-mark" aria-hidden="true">K</span>
        <span class="switcher-text">
          <span class="switcher-label">{{ workspaceLine }}</span>
          <span class="switcher-project">
            <span
              class="switcher-project-dot"
              :style="activeProject?.colour ? { background: activeProject.colour } : undefined"
              aria-hidden="true"
            />
            <span class="switcher-project-name">{{ activeProject?.name ?? 'All projects' }}</span>
          </span>
        </span>
        <span class="caret" aria-hidden="true">▾</span>
      </button>

      <div v-if="switcherOpen" class="switcher-menu" role="menu" data-testid="project-menu">
        <div class="menu-heading">Projects</div>
        <button
          v-for="project in projects"
          :key="project.id"
          type="button"
          role="menuitemradio"
          class="switcher-item"
          :aria-checked="selectedProjectId === project.id"
          data-testid="project-option"
          @click="chooseProject(project.id)"
        >
          <span
            class="project-dot"
            :style="project.colour ? { background: project.colour } : undefined"
          />
          <span class="project-info">
            <span class="project-name">{{ project.name }}</span>
            <span v-if="project.description" class="project-desc">{{ project.description }}</span>
          </span>
          <span v-if="selectedProjectId === project.id" class="check" aria-hidden="true">✓</span>
        </button>

        <button
          type="button"
          role="menuitemradio"
          class="switcher-item"
          :aria-checked="selectedProjectId === null"
          data-testid="project-option-all"
          @click="chooseProject(null)"
        >
          <span class="project-dot is-all" />
          <span class="project-info">
            <span class="project-name">All projects</span>
            <span class="project-desc">Everything you can see</span>
          </span>
          <span v-if="selectedProjectId === null" class="check" aria-hidden="true">✓</span>
        </button>

        <div class="menu-sep" />

        <button
          type="button"
          role="menuitem"
          class="switcher-item is-action"
          data-testid="project-settings-action"
          @click="openProjectSettingsFromMenu"
        >
          <span class="project-name">Project settings</span>
        </button>

        <button
          v-if="canCreateProject"
          type="button"
          role="menuitem"
          class="switcher-item is-action"
          data-testid="new-project-action"
          @click="openNewProjectFromMenu"
        >
          <span class="project-name">+ New project</span>
        </button>
      </div>
    </div>

    <nav class="nav-list" aria-label="Primary">
      <button
        type="button"
        class="nav-item"
        :class="{ 'is-active': newChatActive }"
        :aria-current="newChatActive ? 'page' : undefined"
        data-testid="new-chat"
        @click="emit('newChat')"
      >
        <span class="nav-glyph" aria-hidden="true">+</span>
        <span class="nav-label">New chat</span>
      </button>
      <button
        v-for="item in navItems"
        :key="item.id"
        type="button"
        class="nav-item"
        :class="{ 'is-active': item.active, 'is-indented': item.indented }"
        :aria-current="item.active ? 'page' : undefined"
        :data-testid="`sidebar-nav-${item.id}`"
        @click="emit('navigate', item)"
      >
        <span class="nav-glyph" aria-hidden="true">{{ item.glyph }}</span>
        <span class="nav-label">{{ item.label }}</span>
        <span
          v-if="item.badge && item.badge > 0"
          class="nav-badge"
          :class="{ 'is-waiting': item.waiting }"
          :data-testid="`nav-badge-${item.id}`"
        >
          {{ item.badge }}
        </span>
      </button>
      <button
        type="button"
        class="agents-online"
        data-testid="agents-online"
        @click="emit('openConnectedAgents')"
      >
        <span class="online-square" aria-hidden="true" />
        <span>{{ agentsOnline }} agents online</span>
      </button>
    </nav>

    <div class="chat-search-wrap">
      <span class="search-icon" aria-hidden="true">⌕</span>
      <input
        v-model="searchQuery"
        type="search"
        class="chat-search"
        placeholder="Search chats…"
        aria-label="Search chats"
        data-testid="chat-search"
      />
    </div>

    <div class="chat-groups" data-testid="chat-list">
      <div
        v-if="searchQuery.trim() && filteredChats.length === 0"
        class="chat-none"
        data-testid="chat-search-empty"
      >
        No chat matches.
      </div>
      <section
        v-for="group in chatGroups"
        :key="group.id"
        class="chat-group"
        :data-testid="`chat-group-${group.id}`"
      >
        <div class="chat-group-title">
          <span class="chat-group-label">{{ group.label }}</span>
          <span v-if="group.chats.length" class="chat-group-count">{{ group.chats.length }}</span>
        </div>
        <div v-if="group.chats.length === 0" class="chat-empty">Pin a chat from its header</div>
        <button
          v-for="chat in group.chats"
          :key="chat.id"
          type="button"
          class="chat-row"
          :class="{ 'is-active': chat.active }"
          :title="chat.tooltip"
          :data-testid="`chat-row-${chat.id}`"
          @click="emit('selectChat', chat.id)"
        >
          <StatusPip :kind="pipKindOf(chat.status)" :pulsing="chat.status === 'running'" />
          <span class="chat-title">{{ chat.title }}</span>
          <span v-if="isUnknownStatus(chat.status)" class="chat-unknown-status">{{
            chat.status
          }}</span>
          <span v-if="chat.needsYou" class="you-badge">you</span>
        </button>
      </section>
    </div>

    <footer class="sidebar-footer">
      <div class="project-icons" role="group" aria-label="Projects">
        <button
          v-for="project in projects"
          :key="project.id"
          type="button"
          class="project-icon"
          :class="{ 'is-current': selectedProjectId === project.id }"
          :style="project.colour ? { '--square-colour': project.colour } : undefined"
          :title="project.name"
          :aria-label="project.name"
          :data-testid="`project-icon-${project.id}`"
          @click="emit('selectProject', project.id)"
        >
          {{ initialsOf(project.name) }}
        </button>
        <button
          type="button"
          class="project-icon is-all"
          :class="{ 'is-current': selectedProjectId === null }"
          title="All projects"
          aria-label="All projects"
          data-testid="project-icon-all"
          @click="emit('selectProject', null)"
        >
          ∗
        </button>
        <button
          v-if="canCreateProject"
          type="button"
          class="project-icon is-new"
          title="New project"
          aria-label="New project"
          data-testid="project-icon-new"
          @click="emit('newProject')"
        >
          +
        </button>
      </div>

      <div class="footer-controls">
        <button
          type="button"
          class="footer-btn"
          :title="settingsLabel"
          :aria-label="settingsLabel"
          data-testid="sidebar-settings"
          @click="emit('openSettings')"
        >
          ⚙
        </button>
        <button
          type="button"
          class="footer-btn"
          :title="theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'"
          :aria-label="theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'"
          data-testid="sidebar-theme-toggle"
          @click="emit('toggleTheme')"
        >
          {{ theme === 'dark' ? '☾' : '☀' }}
        </button>
      </div>
    </footer>
  </aside>
</template>

<style scoped>
.cmp-console-sidebar {
  width: 260px;
  min-width: 260px;
  height: 100%;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  padding: var(--space-3) 10px 10px;
  background: var(--ground-shell);
  border-right: 1px solid var(--line);
  color: var(--ink-primary);
  font-family: var(--font-sans);
  font-size: var(--text-md);
  overflow: hidden;
}
button {
  font-family: inherit;
  cursor: pointer;
}
button:focus-visible,
.chat-search:focus-visible {
  outline: 2px solid var(--ink-secondary);
  outline-offset: -2px;
}

.switcher-wrap {
  position: relative;
  padding: 2px 0 var(--space-3);
}
.switcher-btn {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 7px 8px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  text-align: left;
}
.switcher-mark {
  flex: none;
  width: 26px;
  height: 26px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-7);
  background: var(--ink-primary);
  color: var(--ground-shell);
  font-size: var(--text-md);
  font-weight: 600;
}
.switcher-text {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}
.switcher-label {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.switcher-project {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-md);
  font-weight: 600;
}
.switcher-project-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.switcher-project-dot,
.project-dot {
  flex: none;
  width: 8px;
  height: 8px;
  border-radius: var(--radius-2);
  background: var(--ink-muted);
}
.caret {
  color: var(--ink-muted);
  font-size: var(--text-xs);
}

.switcher-menu {
  position: absolute;
  top: 54px;
  left: 0;
  right: 0;
  z-index: 40;
  display: flex;
  flex-direction: column;
  padding: 6px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-10);
  background: var(--ground-raised);
  box-shadow: var(--shadow-overlay);
}
.menu-heading {
  padding: 6px 8px 4px;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.switcher-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 7px 8px;
  border: none;
  border-radius: var(--radius-7);
  background: none;
  color: var(--ink-primary);
  text-align: left;
}
.switcher-item:hover {
  background: var(--ground-canvas);
}
.project-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}
.project-name {
  font-size: var(--text-md);
}
.switcher-item.is-action {
  color: var(--ink-secondary);
}
.project-desc {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.check {
  font-size: var(--text-sm);
}
.menu-sep {
  height: 1px;
  margin: 6px 2px;
  background: var(--line);
}

.nav-list {
  display: flex;
  flex-direction: column;
  gap: 1px;
}
.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 7px 10px;
  border: none;
  border-radius: var(--radius-md);
  background: none;
  color: var(--ink-secondary);
  font-size: var(--text-14);
  font-weight: 400;
  text-align: left;
}
.nav-item.is-indented {
  padding-left: 30px;
}
.nav-item:hover {
  background: var(--ground-raised);
}
.nav-item.is-active {
  background: var(--ground-raised);
  color: var(--ink-primary);
  font-weight: 500;
}
.nav-glyph {
  flex: none;
  width: 16px;
  text-align: center;
  color: var(--ink-secondary);
}
.nav-label {
  flex: 1;
}
.nav-badge {
  display: flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 18px;
  box-sizing: border-box;
  padding: 0 6px;
  border-radius: var(--radius-9);
  background: var(--ground-raised);
  color: var(--ink-secondary);
  font-size: var(--text-xs);
  font-weight: 600;
}
.nav-badge.is-waiting {
  background: var(--status-waiting);
  color: var(--ink-inverse);
}

.agents-online {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: 5px 10px;
  border: none;
  border-radius: var(--radius-md);
  background: none;
  color: var(--ink-muted);
  font-size: var(--text-xs);
  text-align: left;
}
.online-square {
  width: 7px;
  height: 7px;
  border-radius: var(--radius-2);
  background: var(--status-done);
}

.chat-search-wrap {
  position: relative;
  margin: var(--space-3) 0 var(--space-1);
}
.search-icon {
  position: absolute;
  left: 10px;
  top: 7px;
  color: var(--ink-muted);
  font-size: var(--text-md);
}
.chat-search {
  width: 100%;
  box-sizing: border-box;
  padding: 7px 10px 7px 28px;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-md);
}

.chat-groups {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  margin: 0 -4px;
  padding: 0 4px;
}
.chat-group {
  display: flex;
  flex-direction: column;
}
.chat-group-title {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: 14px 10px 4px;
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--ink-muted);
}
.chat-group-label {
  flex: 1;
}
.chat-group-count {
  font-family: var(--font-mono);
  font-weight: 400;
}
.chat-empty {
  padding: 2px 10px 4px;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.chat-none {
  padding: var(--space-4) 10px;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.chat-row {
  flex: none;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 10px;
  border: none;
  border-radius: var(--radius-md);
  background: none;
  color: var(--ink-primary);
  text-align: left;
}
.chat-row .cmp-status-pip {
  flex: none;
}
.chat-row:hover,
.chat-row.is-active {
  background: var(--ground-raised);
}
.chat-title {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--text-md);
}
.chat-unknown-status {
  flex: none;
  padding: 0 6px;
  border: 1px solid var(--line);
  border-radius: var(--radius-5);
  color: var(--ink-muted);
  font-size: var(--text-10-5);
}
.you-badge {
  flex: none;
  padding: 0 6px;
  border-radius: var(--radius-md);
  background: var(--status-waiting-tint);
  color: var(--status-waiting);
  font-size: var(--text-10-5);
  font-weight: 600;
}

.sidebar-footer {
  flex: none;
  display: flex;
  align-items: flex-end;
  gap: 6px;
  padding: 10px 4px var(--space-2);
  border-top: 1px solid var(--line);
}
.project-icons {
  flex: 1;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.footer-controls {
  display: flex;
  gap: 6px;
}
.project-icon,
.footer-btn {
  width: 30px;
  height: 30px;
  padding: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.project-icon {
  --square-colour: var(--ink-secondary);
  border: none;
  border-radius: var(--radius-md);
  background: color-mix(in oklab, var(--square-colour) 18%, transparent);
  color: var(--square-colour);
  font-size: var(--text-sm);
  font-weight: 700;
}
.project-icon.is-all {
  background: transparent;
  color: var(--ink-muted);
}
.project-icon.is-new {
  border: 1px dashed var(--line-strong);
  background: transparent;
  color: var(--ink-muted);
  font-size: var(--text-lg);
  font-weight: 400;
}
.project-icon.is-current {
  box-shadow: inset 0 0 0 1.5px var(--ink-primary);
}
.footer-btn {
  border: 1px solid var(--line);
  border-radius: var(--radius-7);
  background: none;
  color: var(--ink-secondary);
  font-size: var(--text-14);
}
.footer-btn:hover {
  border-color: var(--line-strong);
  color: var(--ink-primary);
}
</style>
