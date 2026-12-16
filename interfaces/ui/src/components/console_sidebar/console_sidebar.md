# Console Sidebar Component

Global left sidebar shell for the v14 console (FR-SH-001..004, FR-SH-008, v14 §1.1):
project switcher, New chat, primary navigation with badges, agents online indicator,
chat search and grouped chat list, project icon strip, settings, and theme toggle.

## Requirements

### CONSOLE_SIDEBAR-1

Renders `aside.cmp-console-sidebar` (260 px width) containing the project switcher,
New chat button, navigation items (with numeric badge when `badge > 0` and
`is-indented` when `indented`), agents online indicator, chat search, chat list,
and footer controls. [FR-SH-001]

### CONSOLE_SIDEBAR-2

Clicking the project switcher opens the menu listing each project (name,
description, active check), `"All projects"`, `"Project settings"`, and
`"+ New project"` when `canCreateProject` is true; selecting a project emits
`selectProject` and closes the menu. [FR-SH-002]

### CONSOLE_SIDEBAR-3

The chat list groups items into **Pinned**, **Today** (sorted `needsYou` first),
and **Earlier**; empty Pinned shows `"Pin a chat from its header"`; `needsYou` rows
show `"you"`; live search filters by `title` and `subtitle` and renders
`"No chat matches."` when empty. [FR-SH-003]

### CONSOLE_SIDEBAR-4

Status outcomes map to `StatusPip` kinds (`waiting`, `running`, hollow `queued`,
`completed` -> `done`, `failed`/`rejected`/`escalated` -> `failed`); `chat`, a
thread with no run, renders a hollow `pending` pip; unknown outcomes render a
hollow `pending` pip beside `.chat-unknown-status` carrying the raw status
string. [FR-SH-004, FR-X-016]

### CONSOLE_SIDEBAR-5

Renders `"● <n> agents online"` (`data-testid="agents-online"`) and emits
`openConnectedAgents` when clicked. [FR-SH-008]

### CONSOLE_SIDEBAR-6

Footer renders project icon buttons plus `"∗"` (All projects), `"+"` when
`canCreateProject`, the `settingsLabel` button, and the theme toggle button.
[FR-SH-001, FR-ID-043]

## Failure modes

Missing project scoping, ungrouped chats, or throwing on an unknown outcome breaks
global console navigation and forward compatibility.
