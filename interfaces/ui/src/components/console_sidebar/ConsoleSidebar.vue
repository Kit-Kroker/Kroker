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
const searchQuery = ref('')

const activeProject = computed(
  () => props.projects.find((p) => p.id === props.selectedProjectId) ?? null,
)

const switcherTitle = computed(() =>
  activeProject.value
    ? `${props.workspaceName} · ${activeProject.value.name}`
    : `${props.workspaceName} · All projects`,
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
    <div class="switcher-wrap">
      <button
        type="button"
        class="switcher-btn"
        data-testid="project-switcher"
        :aria-expanded="switcherOpen"
        @click="switcherOpen = !switcherOpen"
      >
        <span
          class="project-dot"
          :style="activeProject?.colour ? { background: activeProject.colour } : undefined"
        />
        <span class="switcher-label">{{ switcherTitle }}</span>
        <span class="caret" aria-hidden="true">▾</span>
      </button>

      <div v-if="switcherOpen" class="switcher-menu" role="menu" data-testid="project-menu">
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
          </span>
          <span v-if="selectedProjectId === null" class="check" aria-hidden="true">✓</span>
        </button>

        <div class="menu-sep" />

        <button
          type="button"
          role="menuitem"
          class="switcher-item"
          data-testid="project-settings-action"
          @click="openProjectSettingsFromMenu"
        >
          <span class="project-name">Project settings</span>
        </button>

        <button
          v-if="canCreateProject"
          type="button"
          role="menuitem"
          class="switcher-item"
          data-testid="new-project-action"
          @click="openNewProjectFromMenu"
        >
          <span class="project-name">+ New project</span>
        </button>
      </div>
    </div>

    <div class="top-actions">
      <button type="button" class="new-chat-btn" data-testid="new-chat" @click="emit('newChat')">
        + New chat
      </button>
    </div>

    <nav class="nav-list" aria-label="Primary">
      <button
        v-for="item in navItems"
        :key="item.id"
        type="button"
        class="nav-item"
        :class="{ 'is-active': item.active, 'is-indented': item.indented }"
        :data-testid="`sidebar-nav-${item.id}`"
        @click="emit('navigate', item)"
      >
        <span class="nav-label">{{ item.label }}</span>
        <span
          v-if="item.badge && item.badge > 0"
          class="nav-badge"
          :data-testid="`nav-badge-${item.id}`"
        >
          {{ item.badge }}
        </span>
      </button>
    </nav>

    <button
      type="button"
      class="agents-online"
      data-testid="agents-online"
      @click="emit('openConnectedAgents')"
    >
      <span class="online-dot" aria-hidden="true">●</span>
      <span>{{ agentsOnline }} agents online</span>
    </button>

    <div class="chat-search-wrap">
      <input
        v-model="searchQuery"
        type="search"
        class="chat-search"
        placeholder="Search chats"
        aria-label="Search chats"
        data-testid="chat-search"
      />
    </div>

    <div class="chat-groups" data-testid="chat-list">
      <template v-if="searchQuery.trim() && filteredChats.length === 0">
        <div class="chat-empty" data-testid="chat-search-empty">No chat matches.</div>
      </template>
      <template v-else>
        <section class="chat-group" data-testid="chat-group-pinned">
          <div class="chat-group-title">Pinned</div>
          <div v-if="pinnedChats.length === 0" class="chat-empty">Pin a chat from its header</div>
          <button
            v-for="chat in pinnedChats"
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

        <section v-if="todayChats.length > 0" class="chat-group" data-testid="chat-group-today">
          <div class="chat-group-title">Today</div>
          <button
            v-for="chat in todayChats"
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

        <section v-if="earlierChats.length > 0" class="chat-group" data-testid="chat-group-earlier">
          <div class="chat-group-title">Earlier</div>
          <button
            v-for="chat in earlierChats"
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
      </template>
    </div>

    <footer class="sidebar-footer">
      <div class="project-icons" role="group" aria-label="Projects">
        <button
          v-for="project in projects"
          :key="project.id"
          type="button"
          class="project-icon"
          :class="{ 'is-current': selectedProjectId === project.id }"
          :title="project.name"
          :data-testid="`project-icon-${project.id}`"
          @click="emit('selectProject', project.id)"
        >
          {{ initialsOf(project.name) }}
        </button>
        <button
          type="button"
          class="project-icon"
          :class="{ 'is-current': selectedProjectId === null }"
          title="All projects"
          data-testid="project-icon-all"
          @click="emit('selectProject', null)"
        >
          ∗
        </button>
        <button
          v-if="canCreateProject"
          type="button"
          class="project-icon"
          title="New project"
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
          data-testid="sidebar-settings"
          @click="emit('openSettings')"
        >
          {{ settingsLabel }}
        </button>
        <button
          type="button"
          class="footer-btn"
          :aria-label="theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'"
          data-testid="sidebar-theme-toggle"
          @click="emit('toggleTheme')"
        >
          {{ theme === 'dark' ? 'Light' : 'Dark' }}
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
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding: var(--space-3);
  background: var(--ground-shell);
  border-right: 1px solid var(--line);
  color: var(--ink-primary);
  font-family: var(--font-sans);
  font-size: var(--text-md);
  box-sizing: border-box;
  overflow: hidden;
}

.switcher-wrap {
  position: relative;
}

.switcher-btn {
  width: 100%;
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: 6px 8px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-raised);
  color: var(--ink-primary);
  font: inherit;
  font-weight: 500;
  text-align: left;
  cursor: pointer;
}

.switcher-label {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.caret {
  color: var(--ink-muted);
  font-size: var(--text-xs);
}

.project-dot {
  width: 8px;
  height: 8px;
  border-radius: 999px;
  background: var(--ink-secondary);
  flex-shrink: 0;
}

.project-dot.is-all {
  background: transparent;
  box-shadow: inset 0 0 0 1.5px var(--ink-secondary);
}

.switcher-menu {
  position: absolute;
  top: calc(100% + 4px);
  left: 0;
  right: 0;
  z-index: 30;
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 6px;
  background: var(--ground-raised);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-overlay);
}

.switcher-item {
  width: 100%;
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: 6px 8px;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-primary);
  font: inherit;
  text-align: left;
  cursor: pointer;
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
  font-size: var(--text-sm);
  font-weight: 500;
}

.project-desc {
  font-size: var(--text-xs);
  color: var(--ink-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.check {
  color: var(--status-done);
  font-size: var(--text-xs);
}

.menu-sep {
  height: 1px;
  margin: 4px 0;
  background: var(--line);
}

.new-chat-btn {
  width: 100%;
  padding: 6px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-sm);
  font-weight: 500;
  text-align: left;
  cursor: pointer;
}

.nav-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.nav-item {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  padding: 5px 8px;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-secondary);
  font: inherit;
  font-size: var(--text-sm);
  text-align: left;
  cursor: pointer;
}

.nav-item.is-indented {
  padding-left: 22px;
}

.nav-item.is-active,
.nav-item:hover {
  background: var(--ground-raised);
  color: var(--ink-primary);
}

.nav-badge {
  padding: 0 6px;
  border-radius: 999px;
  background: var(--ground-canvas);
  border: 1px solid var(--line);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-primary);
}

.agents-online {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 8px;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-secondary);
  font: inherit;
  font-size: var(--text-xs);
  text-align: left;
  cursor: pointer;
}

.agents-online:hover {
  background: var(--ground-raised);
  color: var(--ink-primary);
}

.online-dot {
  color: var(--status-done);
  font-size: 9px;
}

.chat-search {
  width: 100%;
  box-sizing: border-box;
  padding: 5px 8px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-sm);
}

.chat-groups {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.chat-group {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.chat-group-title {
  padding: 0 6px;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--ink-muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.chat-empty {
  padding: 4px 6px;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.chat-row {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 6px;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-secondary);
  font: inherit;
  font-size: var(--text-sm);
  text-align: left;
  cursor: pointer;
}

.chat-row.is-active,
.chat-row:hover {
  background: var(--ground-raised);
  color: var(--ink-primary);
}

.chat-title {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chat-unknown-status {
  padding: 0 4px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  font-family: var(--font-mono);
  font-size: 10px;
  color: var(--ink-muted);
}

.you-badge {
  padding: 0 5px;
  border-radius: var(--radius-sm);
  background: var(--status-waiting-tint);
  color: var(--status-waiting);
  font-family: var(--font-mono);
  font-size: 10px;
}

.sidebar-footer {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding-top: var(--space-2);
  border-top: 1px solid var(--line);
}

.project-icons {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.project-icon {
  width: 24px;
  height: 24px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--ink-secondary);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  cursor: pointer;
}

.project-icon.is-current {
  border-color: var(--ink-primary);
  color: var(--ink-primary);
}

.footer-controls {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.footer-btn {
  padding: 4px 8px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-secondary);
  font: inherit;
  font-size: var(--text-xs);
  cursor: pointer;
}

.footer-btn:hover {
  color: var(--ink-primary);
  border-color: var(--line-strong);
}
</style>
