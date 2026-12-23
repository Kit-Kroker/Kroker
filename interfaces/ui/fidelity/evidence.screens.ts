// How each v14 screen is reached: in the prototype by its own buttons (and the
// Ctrl+K palette where the sidebar has no entry), in the console by route.
import {
  home,
  chat,
  chatCards,
  inbox,
  work,
  run,
  design,
  DESIGN_SHA,
  graphs,
  compareScreens,
  artifacts,
  automationsOk,
  metricsOk,
  settingsOk,
} from './fixtures'
import type { Scenario } from './fixtures'

export type Step = { button: RegExp } | { palette: RegExp }

export interface Screen {
  /** The prototype's `data-screen-label`. */
  label: string
  steps: Step[]
  route: string
  /** Rich data matching what the prototype shows; a screen task adds its own. */
  scenario?: Scenario
}

const nav = (name: string): Step => ({ button: new RegExp(`^${name}`) })
const palette = (name: string): Step => ({ palette: new RegExp(`^${name}`) })

export const SCREENS: Record<string, Screen> = {
  home: { label: 'Home', steps: [], route: 'home', scenario: home.ok },
  chat: {
    label: 'Chat',
    steps: [palette('Open chat')],
    route: 'chat/thr_retry_linear',
    scenario: chat.ok,
  },
  'chat-cards': {
    label: 'Chat',
    steps: [],
    route: 'chat/thr_cards',
    scenario: chatCards.ok,
  },
  'chat-panel': {
    label: 'Chat',
    steps: [],
    route: 'chat/thr_retry_linear',
    scenario: chat.ok,
  },
  'inbox-proposal': {
    label: 'Inbox',
    steps: [],
    route: 'inbox',
    scenario: inbox.ok,
  },
  'inbox-list': {
    label: 'Inbox',
    steps: [],
    route: 'inbox',
    scenario: inbox.ok,
  },
  'work-board': {
    label: 'Work',
    steps: [],
    route: 'work',
    scenario: work.ok,
  },
  'work-table': {
    label: 'Work',
    steps: [{ button: /^Table/ }],
    route: 'work',
    scenario: work.ok,
  },
  'new-work': {
    label: 'Work',
    steps: [{ button: /^New work item/ }],
    route: 'work',
    scenario: work.ok,
  },
  'new-swarm': {
    label: 'Work',
    steps: [{ button: /^New work item/ }, { button: /^Swarm/ }],
    route: 'work',
    scenario: work.ok,
  },
  'run-canvas': {
    label: 'Run graph',
    steps: [],
    route: 'runs/run_cards_01?tab=graph',
    scenario: run.running,
  },
  'run-inspector': {
    label: 'Run graph',
    steps: [],
    route: 'runs/run_cards_01?tab=graph',
    scenario: run.waiting,
  },
  'run-board': {
    label: 'Board',
    steps: [],
    route: 'runs/run_cards_01?tab=board',
    scenario: run.running,
  },
  'design-canvas': {
    label: 'Graphs',
    steps: [],
    route: `graphs/${DESIGN_SHA}`,
    scenario: design.ok,
  },
  'design-inspector': {
    label: 'Graphs',
    steps: [],
    route: `graphs/${DESIGN_SHA}`,
    scenario: design.ok,
  },
  'design-validation': {
    label: 'Graphs',
    steps: [],
    route: `graphs/${DESIGN_SHA}`,
    scenario: design.errors,
  },
  'chat-dock': {
    label: 'Chat',
    steps: [],
    route: 'home',
    scenario: chat.ok,
  },
  inbox: { label: 'Inbox', steps: [nav('Inbox')], route: 'inbox', scenario: inbox.ok },
  work: { label: 'Work', steps: [nav('Work')], route: 'work' },
  artifacts: {
    label: 'Artifacts',
    steps: [nav('Artifacts')],
    route: 'artifacts',
    scenario: artifacts.ok,
  },
  brain: { label: 'Brain', steps: [nav('Brain')], route: 'brain' },
  factory: { label: 'Factory', steps: [nav('Factory')], route: 'factory' },
  lab: { label: 'Lab', steps: [nav('Lab')], route: 'lab' },
  automations: {
    label: 'Automations',
    steps: [nav('Automations')],
    route: 'automations',
    scenario: automationsOk.ok,
  },
  metrics: { label: 'Metrics', steps: [nav('Metrics')], route: 'metrics', scenario: metricsOk.ok },
  compare: {
    label: 'Compare',
    steps: [palette('Compare arms')],
    route: 'compare',
    scenario: compareScreens.ok,
  },
  interfaces: {
    label: 'Interfaces',
    steps: [palette('Harness interfaces')],
    route: 'interfaces',
    scenario: compareScreens.ok,
  },
  graphs: {
    label: 'Graphs',
    steps: [nav('Factory'), { button: /^History/ }],
    route: 'graphs',
    scenario: graphs.ok,
  },
  'graphs-new': {
    label: 'Graphs',
    steps: [],
    route: 'graphs',
    scenario: graphs.ok,
  },
  settings: {
    label: 'Settings',
    steps: [{ button: /^Settings$/ }],
    route: 'settings/members',
    scenario: settingsOk.ok,
  },
  board: {
    label: 'Board',
    steps: [palette('Open run board')],
    route: 'runs/run_cards_01?tab=board',
    scenario: run.running,
  },
  run: {
    label: 'Run graph',
    steps: [palette('Switch to Design'), palette('Switch to Observe')],
    route: 'runs/run_cards_01?tab=graph',
    scenario: run.running,
  },
  design: { label: 'Run graph', steps: [palette('Switch to Design')], route: 'graphs/default' },
}
