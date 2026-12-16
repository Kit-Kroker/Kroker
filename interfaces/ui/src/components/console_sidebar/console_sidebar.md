# Console Sidebar Component

The v14 console sidebar (v14 §1.1, P:32-97; width 260px per D1): the project
switcher, New chat, primary navigation with glyphs and badges, the agents
online indicator, chat search and the grouped chat list, and the footer strip.
The caller owns the data; the component owns the chrome.

## Props

`companyName?` — the tenant name shown in the switcher's first line ('Kroker ·
Acme'; just 'Kroker' while empty). `newChatActive?` — marks New chat active.
`SidebarNavItem` gains `glyph?: string` (the leading character) and
`waiting?: boolean` (a purple waiting badge, used by Inbox).

## Requirements

### CONSOLE_SIDEBAR-1

The shell: 260px wide (D1), padding 12px 10px 10px, on `--ground-shell`, with
a 1px right border in `--line`. [FR-SH-001]

### CONSOLE_SIDEBAR-2

The project switcher button (`project-switcher`) pads 7px 8px at radius-9
behind a `--line` border on `--ground-canvas` with a 10px gap, and shows: a
26×26 mark at radius-7 holding `K` on `--ink-primary` in `--ground-shell`
13px/600, then two lines — `Kroker · <companyName>` (just `Kroker` without a
company) at 11px in `--ink-muted`, and an 8×8 radius-2 project colour dot
beside the selected project's name at 13px/600 (`All projects` when none) —
and a caret. (P:36-42) [FR-SH-002]

### CONSOLE_SIDEBAR-3

The project menu rounds at radius-10 on `--ground-raised` behind a
`--line-strong` border with the overlay shadow and 6px padding (P:44-50): a
`Projects` heading at 11px in `--ink-muted`; project options padded 7px 8px
at radius-7 with an 8×8 radius-2 dot, the name at 13px and the description at
11px in `--ink-muted`, and a `✓` on the current one; `All projects` carries
the description `Everything you can see`; a divider; then `Project settings`
and `+ New project` (when `canCreateProject`) at 13px in `--ink-secondary`. [FR-SH-002]

### CONSOLE_SIDEBAR-4

Status mapping (FR-SH-004, T1401): a chat without a run carries status
`chat` — a hollow pending pip with no unknown chip; `queued` renders its own
queued pip; chat rows pad 6px 10px at radius-md with a 10px gap, an 8px pip
and the title at 13px in `--ink-primary`; the active row sits on
`--ground-raised`; the `you` badge pads 0 6px at radius-md on
`--status-waiting-tint` with `--status-waiting` text at 10.5px/600. [FR-SH-004]

### CONSOLE_SIDEBAR-5

The agents-online control reads `<n> agents online` — preceded by a 7×7
radius-2 `--status-done` square (an element, not a `●` character) — at 11px
in `--ink-muted` with 5px 10px padding, and opens the connected agents. [FR-SH-008]

### CONSOLE_SIDEBAR-6

The footer carries a `--line` top border with 10px 4px 8px padding and a 6px
gap: 30×30 project squares at radius-md showing the initial at 12px/700 on
the project colour mixed at 18%, ringed 1.5px in `--ink-primary` when current
and transparent otherwise; the `∗` all-projects square and a dashed `+`
new-project square; then a spacer, a 30×30 gear button (`⚙`,
`aria-label`/`title` = settingsLabel) and a 30×30 theme button showing `☾` in
the dark theme and `☀` in the light one, with `aria-label` `Switch to light
theme` / `Switch to dark theme`. [FR-SH-001, FR-ID-043]

### CONSOLE_SIDEBAR-7

Navigation: New chat first (`new-chat`, glyph `+`, active when
`newChatActive`, emits `newChat`), then `navItems`. Rows pad 7px 10px at
radius-md with 14px type and a 10px gap; the glyph box is 16px wide and
`--ink-secondary` (aria-hidden); the active row sits on `--ground-raised` in
`--ink-primary` at weight 500, the inactive row in `--ink-secondary` at 400;
an indented row pads 30px from the left; rows separate by 1px. Badges are at
least 20px wide and 18px high at radius-9 with 11px/600 type: `waiting`
badges render `--status-waiting` on `--ink-inverse` text, all others
`--ground-raised` on `--ink-secondary`. [FR-SH-001]

### CONSOLE_SIDEBAR-8

The chat search sits 12px 0 4px with a `⌕` icon at its left; the input pads
7px 10px 7px 28px at radius-md behind a `--line` border on `--ground-canvas`
with 13px type and the placeholder `Search chats…`. [FR-SH-003]

### CONSOLE_SIDEBAR-9

Chat group titles pad 14px 10px 4px at 12px/500 in `--ink-muted`, showing the
label plus a monospace count of the rows in the group (no count when 0), and
are never uppercased. The Pinned group renders whenever it has rows or no
query is active, showing `Pin a chat from its header` when empty. [FR-SH-003]

## Failure modes

An unknown status kind falls back to an unstyled mark or caller error; the
component accepts any kind string and emits `cmp-status-pip-<kind>`. A
sidebar that loses the 260px shell width or the glyph column breaks every
screen that assumes it (D1).
