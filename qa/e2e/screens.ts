/**
 * Q314: the screen inventory. One entry per screen, covering every row of the "By v14 screen"
 * table in .specify/specs/027-p7-console/spec.md, plus Sign-in.
 *
 * The v14 screen spec is a local reference (spec.md, "Sources of record"), not a file in the repo.
 * This inventory therefore derives each screen from the table's Screen column and the spec files
 * that the table cites. tests/qa_track/test_screen_inventory.py reads this file and the table, and
 * fails when a table term has no entry or an entry explains no table term.
 *
 * Fields:
 * - id: a kebab-case name, unique in the file.
 * - row: the table's § column text, exactly as written there, or 'pre-auth' for Sign-in.
 * - term: the table's Screen-column term this entry realises (a sub-part of the row's Screen text).
 * - kind: 'page' (a route), 'dialog' (modal: Esc closes it and returns focus to its opener),
 *   'panel' (docked beside a page), 'section' (a view inside a page), 'overlay' (raised by an
 *   action, e.g. toasts).
 * - reach: the path a user takes from the shell, as data. `role` + `name` is a getByRole call with
 *   `exact: true`; `chord` is a keyboard shortcut. For a dialog, the last step opens it, and the
 *   element focused just before that step is its opener. Shell and Sign-in take no path; toasts
 *   take none because an action raises them.
 *
 * Labels marked `guess` are not in the spec. The spec names the sidebar entries used in the batch A
 * specs (Work, Inbox, Pipeline, Agents, Brain, ...), and the spec's labels for controls are scarce.
 * fe1 confirms or corrects every `guess` when the DOM lands; the inventory test checks structure,
 * not those labels.
 */

export type Reach =
  | { readonly role: 'link' | 'button' | 'tab' | 'option' | 'combobox' | 'radio'; readonly name: string }
  | { readonly chord: string }

export type ScreenKind = 'page' | 'dialog' | 'panel' | 'section' | 'overlay'

export interface Screen {
  readonly id: string
  readonly row: string
  readonly term: string
  readonly kind: ScreenKind
  readonly reach: readonly Reach[]
}

export const SCREENS: readonly Screen[] = [
  {
    id: 'shell',
    row: '§1',
    term: 'Shell',
    kind: 'page',
    reach: [],
  },
  {
    id: 'palette',
    row: '§1',
    term: 'palette',
    kind: 'dialog',
    reach: [{ chord: 'ControlOrMeta+K' }],
  },
  {
    id: 'toasts',
    row: '§1',
    term: 'toasts',
    kind: 'overlay',
    reach: [],
  },
  {
    id: 'home',
    row: '§2.1, §2.2',
    term: 'Home',
    kind: 'page',
    reach: [], // fe2: home is the landing view of the shell (2026-12-27)
  },
  {
    id: 'chat',
    row: '§2.1, §2.2',
    term: 'Chat',
    kind: 'page',
    reach: [{ role: 'button', name: 'New chat' }], // fe2: sidebar button (2026-12-27)
  },
  {
    id: 'chat-dock',
    row: '§2.1, §2.2',
    term: 'chat dock',
    kind: 'panel',
    reach: [
      { role: 'button', name: 'Work 9' },
      { role: 'button', name: 'Open chat' },
    ], // fe2: the dock opens from a work card's Open chat (2026-12-27)
  },
  {
    id: 'inbox',
    row: '§3',
    term: 'Inbox',
    kind: 'page',
    reach: [{ role: 'button', name: 'Inbox 1' }],
  },
  {
    id: 'decision-kinds',
    row: '§3',
    term: 'decision kinds',
    kind: 'section',
    reach: [{ role: 'button', name: 'Inbox 1' }],
  },
  {
    id: 'proposals',
    row: '§3',
    term: 'proposals',
    kind: 'section',
    reach: [{ role: 'button', name: 'Inbox 1' }], // fe2: Proposals is a section of the Inbox page (2026-12-27)
  },
  {
    id: 'work',
    row: '§4.1, §4.2',
    term: 'Work',
    kind: 'page',
    reach: [{ role: 'button', name: 'Work 9' }],
  },
  {
    id: 'new-work-item',
    row: '§4.1, §4.2',
    term: 'New work item',
    kind: 'dialog',
    reach: [
      { role: 'button', name: 'Work 9' },
      { role: 'button', name: 'New work item' }, // guess: the dialog's opener
    ],
  },
  {
    id: 'run-view',
    row: '§5.1–§5.4',
    term: 'Run view',
    kind: 'page',
    reach: [
      { role: 'button', name: 'Work 9' },
      { role: 'button', name: 'In progress 9' },
    ], // fe2: no keyboard-operable run opener found on the Work list (open question in the report); scans the filtered list (2026-12-27)
  },
  {
    id: 'board',
    row: '§5.1–§5.4',
    term: 'Board',
    kind: 'page',
    reach: [{ role: 'button', name: 'Work 9' }], // fe2: Board is the Work page's default radio view (2026-12-27)
  },
  {
    id: 'design-editor',
    row: '§5.1–§5.4',
    term: 'Design editor',
    kind: 'page',
    reach: [
      { role: 'button', name: 'Factory' },
      { role: 'link', name: 'Detailed editor' },
    ], // fe2: the editor is a Factory view link (2026-12-27)
  },
  {
    id: 'graphs',
    row: '§5.1–§5.4',
    term: 'Graphs',
    kind: 'page',
    reach: [
      { role: 'button', name: 'Factory' },
      { role: 'link', name: 'Detailed editor' },
    ], // fe2: the graphs view is the Detailed editor (2026-12-27)
  },
  {
    id: 'compare',
    row: '§5.1–§5.4',
    term: 'Compare',
    kind: 'page',
    reach: [
      { role: 'button', name: 'Factory' },
      { role: 'link', name: 'Compare' },
    ], // fe2 (2026-12-27)
  },
  {
    id: 'interfaces',
    row: '§5.1–§5.4',
    term: 'Interfaces',
    kind: 'page',
    reach: [
      { role: 'button', name: 'Factory' },
      { role: 'link', name: 'Interfaces' },
    ], // fe2 (2026-12-27)
  },
  {
    id: 'swarm-run-view',
    row: '§5.5',
    term: 'Swarm run view',
    kind: 'page',
    reach: [
      { role: 'button', name: 'Work 9' },
      { role: 'radio', name: 'Swarm' },
      { role: 'button', name: 'Open swarm' },
    ], // fe2: the Work view mode is a radio group; a swarm card's Open swarm opens the run (2026-12-27)
  },
  {
    id: 'artifacts',
    row: '§6.1',
    term: 'Artifacts',
    kind: 'page',
    reach: [{ role: 'button', name: 'Artifacts' }],
  },
  {
    id: 'brain',
    row: '§6.2',
    term: 'Brain',
    kind: 'page',
    reach: [{ role: 'button', name: 'Brain' }],
  },
  {
    id: 'brain-recall',
    row: '§6.2',
    term: 'Recall',
    kind: 'section',
    reach: [
      { role: 'button', name: 'Brain' },
      { role: 'tab', name: 'Recall' }, // guess
    ],
  },
  {
    id: 'factory-pipeline',
    row: '§7',
    term: 'Factory → Pipeline',
    kind: 'page',
    reach: [{ role: 'button', name: 'Factory' }], // fe2: the Pipeline tab is the landing view (2026-12-27)
  },
  {
    id: 'factory-agents',
    row: '§8.1–§8.4',
    term: 'Factory → Agents',
    kind: 'page',
    reach: [
      { role: 'button', name: 'Factory' },
      { role: 'tab', name: 'Agents 4' },
    ], // fe2 tablist badge names (2026-12-27)
  },
  {
    id: 'factory-connected-agents',
    row: '§8.5',
    term: 'Factory → Connected agents',
    kind: 'page',
    reach: [
      { role: 'button', name: 'Factory' },
      { role: 'tab', name: 'Connected agents 2' }, // fe2 tablist badge names (2026-12-27)
    ],
  },
  {
    id: 'factory-harnesses',
    row: '§9',
    term: 'Factory → Harnesses',
    kind: 'page',
    reach: [
      { role: 'button', name: 'Factory' },
      { role: 'tab', name: 'Harnesses 2' },
    ], // fe2 tablist badge names (2026-12-27)
  },
  {
    id: 'agent-builder',
    row: '§10',
    term: 'Agent builder',
    kind: 'page',
    reach: [
      { role: 'button', name: 'Factory' },
      { role: 'tab', name: 'Harnesses 2' }, // fe2: harnesses tab; the builder's inner opener is pending evidence (2026-12-27)
    ],
  },
  {
    id: 'automations',
    row: '§11',
    term: 'Automations',
    kind: 'page',
    reach: [{ role: 'button', name: 'Automations' }],
  },
  {
    id: 'metrics',
    row: '§12',
    term: 'Metrics',
    kind: 'page',
    reach: [{ role: 'button', name: 'Metrics' }],
  },
  {
    id: 'settings-project',
    row: '§13.1',
    term: 'Settings → Project',
    kind: 'page',
    reach: [
      { role: 'button', name: 'Instance settings' },
      { role: 'button', name: 'Members and roles' },
    ], // fe2: project settings are the settings view's project-scoped sections (2026-12-27)
  },
  {
    id: 'settings-company',
    row: '§13.2',
    term: 'Settings → Company/Instance',
    kind: 'page',
    reach: [
      { role: 'button', name: 'Instance settings' },
      { role: 'button', name: 'Organization' },
    ],
  },
  {
    id: 'settings-you',
    row: '§13.3',
    term: 'Settings → You',
    kind: 'page',
    reach: [
      { role: 'button', name: 'Instance settings' },
      { role: 'button', name: 'My agents (MCP)' }, // guess
    ],
  },
  {
    id: 'editions',
    row: '§16',
    term: 'Editions',
    kind: 'page',
    reach: [
      { role: 'button', name: 'Instance settings' },
      { role: 'button', name: 'Organization' },
    ],
  },
  {
    id: 'capabilities',
    row: '§16',
    term: 'capabilities',
    kind: 'section',
    reach: [
      { role: 'button', name: 'Instance settings' },
      { role: 'button', name: 'Organization' },
    ],
  },
  {
    id: 'organization-page',
    row: '§16',
    term: 'Organization page',
    kind: 'page',
    reach: [
      { role: 'button', name: 'Instance settings' },
      { role: 'button', name: 'Organization' },
    ],
  },
  {
    id: 'lab',
    row: '§17',
    term: 'Factory → Lab',
    kind: 'page',
    reach: [{ role: 'button', name: 'Lab' }],
  },
  {
    id: 'sign-in',
    row: 'pre-auth',
    term: 'Sign-in',
    kind: 'page',
    reach: [],
  },
]
