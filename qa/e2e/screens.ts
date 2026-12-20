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
  | { readonly role: 'link' | 'button' | 'tab' | 'option' | 'combobox'; readonly name: string }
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
    reach: [{ role: 'link', name: 'Home' }], // guess
  },
  {
    id: 'chat',
    row: '§2.1, §2.2',
    term: 'Chat',
    kind: 'page',
    reach: [{ role: 'link', name: 'New chat' }], // label from batch A's sidebar use
  },
  {
    id: 'chat-dock',
    row: '§2.1, §2.2',
    term: 'chat dock',
    kind: 'panel',
    reach: [{ role: 'button', name: 'Open the chat →' }], // guess: the dock's opener
  },
  {
    id: 'inbox',
    row: '§3',
    term: 'Inbox',
    kind: 'page',
    reach: [{ role: 'link', name: 'Inbox' }],
  },
  {
    id: 'decision-kinds',
    row: '§3',
    term: 'decision kinds',
    kind: 'section',
    reach: [{ role: 'link', name: 'Inbox' }],
  },
  {
    id: 'proposals',
    row: '§3',
    term: 'proposals',
    kind: 'section',
    reach: [
      { role: 'link', name: 'Inbox' },
      { role: 'tab', name: 'Proposals' }, // guess
    ],
  },
  {
    id: 'work',
    row: '§4.1, §4.2',
    term: 'Work',
    kind: 'page',
    reach: [{ role: 'link', name: 'Work' }],
  },
  {
    id: 'new-work-item',
    row: '§4.1, §4.2',
    term: 'New work item',
    kind: 'dialog',
    reach: [
      { role: 'link', name: 'Work' },
      { role: 'button', name: 'New work item' }, // guess: the dialog's opener
    ],
  },
  {
    id: 'run-view',
    row: '§5.1–§5.4',
    term: 'Run view',
    kind: 'page',
    reach: [
      { role: 'link', name: 'Work' },
      { role: 'button', name: 'Open' }, // guess: opens the first run in the list
    ],
  },
  {
    id: 'board',
    row: '§5.1–§5.4',
    term: 'Board',
    kind: 'page',
    reach: [
      { role: 'link', name: 'Work' },
      { role: 'tab', name: 'Board' }, // guess
    ],
  },
  {
    id: 'design-editor',
    row: '§5.1–§5.4',
    term: 'Design editor',
    kind: 'page',
    reach: [{ role: 'link', name: 'Pipeline' }], // guess: the editor opens from a pipeline
  },
  {
    id: 'graphs',
    row: '§5.1–§5.4',
    term: 'Graphs',
    kind: 'page',
    reach: [
      { role: 'link', name: 'Pipeline' },
      { role: 'tab', name: 'Graphs' }, // guess
    ],
  },
  {
    id: 'compare',
    row: '§5.1–§5.4',
    term: 'Compare',
    kind: 'page',
    reach: [
      { role: 'link', name: 'Pipeline' },
      { role: 'tab', name: 'Compare' }, // guess
    ],
  },
  {
    id: 'interfaces',
    row: '§5.1–§5.4',
    term: 'Interfaces',
    kind: 'page',
    reach: [
      { role: 'link', name: 'Pipeline' },
      { role: 'tab', name: 'Interfaces' }, // guess
    ],
  },
  {
    id: 'swarm-run-view',
    row: '§5.5',
    term: 'Swarm run view',
    kind: 'page',
    reach: [
      { role: 'link', name: 'Work' },
      { role: 'button', name: 'Open' }, // guess: opens the swarm run
    ],
  },
  {
    id: 'artifacts',
    row: '§6.1',
    term: 'Artifacts',
    kind: 'page',
    reach: [{ role: 'link', name: 'Artifacts' }],
  },
  {
    id: 'brain',
    row: '§6.2',
    term: 'Brain',
    kind: 'page',
    reach: [{ role: 'link', name: 'Brain' }],
  },
  {
    id: 'brain-recall',
    row: '§6.2',
    term: 'Recall',
    kind: 'section',
    reach: [
      { role: 'link', name: 'Brain' },
      { role: 'tab', name: 'Recall' }, // guess
    ],
  },
  {
    id: 'factory-pipeline',
    row: '§7',
    term: 'Factory → Pipeline',
    kind: 'page',
    reach: [{ role: 'link', name: 'Pipeline' }],
  },
  {
    id: 'factory-agents',
    row: '§8.1–§8.4',
    term: 'Factory → Agents',
    kind: 'page',
    reach: [{ role: 'link', name: 'Agents' }],
  },
  {
    id: 'factory-connected-agents',
    row: '§8.5',
    term: 'Factory → Connected agents',
    kind: 'page',
    reach: [
      { role: 'link', name: 'Agents' },
      { role: 'tab', name: 'Connected agents' }, // guess
    ],
  },
  {
    id: 'factory-harnesses',
    row: '§9',
    term: 'Factory → Harnesses',
    kind: 'page',
    reach: [{ role: 'link', name: 'Harnesses' }],
  },
  {
    id: 'agent-builder',
    row: '§10',
    term: 'Agent builder',
    kind: 'page',
    reach: [
      { role: 'link', name: 'Agents' },
      { role: 'link', name: 'reviewer' }, // guess: the builder opens from an agent
    ],
  },
  {
    id: 'automations',
    row: '§11',
    term: 'Automations',
    kind: 'page',
    reach: [{ role: 'link', name: 'Automations' }],
  },
  {
    id: 'metrics',
    row: '§12',
    term: 'Metrics',
    kind: 'page',
    reach: [{ role: 'link', name: 'Metrics' }],
  },
  {
    id: 'settings-project',
    row: '§13.1',
    term: 'Settings → Project',
    kind: 'page',
    reach: [{ role: 'link', name: 'Projects' }], // guess: project settings sit under Projects
  },
  {
    id: 'settings-company',
    row: '§13.2',
    term: 'Settings → Company/Instance',
    kind: 'page',
    reach: [
      { role: 'link', name: 'Settings' },
      { role: 'tab', name: 'Organization' },
    ],
  },
  {
    id: 'settings-you',
    row: '§13.3',
    term: 'Settings → You',
    kind: 'page',
    reach: [
      { role: 'link', name: 'Settings' },
      { role: 'tab', name: 'You' }, // guess
    ],
  },
  {
    id: 'editions',
    row: '§16',
    term: 'Editions',
    kind: 'page',
    reach: [
      { role: 'link', name: 'Settings' },
      { role: 'tab', name: 'Organization' },
    ],
  },
  {
    id: 'capabilities',
    row: '§16',
    term: 'capabilities',
    kind: 'section',
    reach: [
      { role: 'link', name: 'Settings' },
      { role: 'tab', name: 'Organization' },
    ],
  },
  {
    id: 'organization-page',
    row: '§16',
    term: 'Organization page',
    kind: 'page',
    reach: [
      { role: 'link', name: 'Settings' },
      { role: 'tab', name: 'Organization' },
    ],
  },
  {
    id: 'lab',
    row: '§17',
    term: 'Factory → Lab',
    kind: 'page',
    reach: [{ role: 'link', name: 'Lab' }],
  },
  {
    id: 'sign-in',
    row: 'pre-auth',
    term: 'Sign-in',
    kind: 'page',
    reach: [],
  },
]
