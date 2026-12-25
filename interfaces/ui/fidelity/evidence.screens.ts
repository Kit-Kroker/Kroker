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
  settingsAccess,
  settingsCompany,
  settingsYou,
  swarmLeft,
  swarmBoard,
  brainDocs,
  brainTabs,
  labExperiments,
  labTabs,
  connectedAgents,
  factoryFrame,
  factoryPipeline,
  factoryAgents,
  factoryHarnesses,
  agentBuilder,
} from './fixtures'
import type { Scenario } from './fixtures'

export type Step = { button: RegExp } | { palette: RegExp }

export interface Screen {
  /** The prototype's `data-screen-label`. */
  label: string
  steps: Step[]
  route: string
  /** What the console's URL cannot name (a tab, a dialog), clicked after loading. */
  appClicks?: RegExp[]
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
    steps: [palette('Open chat')],
    route: 'chat/thr_cards',
    scenario: chatCards.ok,
  },
  'chat-panel': {
    label: 'Chat',
    steps: [palette('Open chat')],
    route: 'chat/thr_retry_linear',
    scenario: chat.ok,
  },
  'inbox-proposal': {
    label: 'Inbox',
    steps: [nav('Inbox')],
    route: 'inbox',
    scenario: inbox.ok,
  },
  'inbox-list': {
    label: 'Inbox',
    steps: [nav('Inbox')],
    route: 'inbox',
    scenario: inbox.ok,
  },
  'work-board': {
    label: 'Work',
    steps: [nav('Work')],
    route: 'work',
    scenario: work.ok,
  },
  'work-table': {
    label: 'Work',
    steps: [nav('Work'), { button: /^Table/ }],
    route: 'work',
    appClicks: [/^Table/],
    scenario: work.ok,
  },
  'new-work': {
    label: 'Work',
    steps: [nav('Work'), { button: /^New work item/ }],
    route: 'work',
    appClicks: [/^New work item/],
    scenario: work.ok,
  },
  'new-swarm': {
    label: 'Work',
    steps: [nav('Work'), { button: /^New work item/ }, { button: /^Swarm/ }],
    route: 'work',
    appClicks: [/^New work item/, /^Swarm/],
    scenario: work.ok,
  },
  'run-canvas': {
    label: 'Run graph',
    steps: [palette('Switch to Design'), palette('Switch to Observe')],
    route: 'runs/run_cards_01?tab=graph',
    scenario: run.running,
  },
  'run-inspector': {
    label: 'Run graph',
    steps: [palette('Switch to Design'), palette('Switch to Observe')],
    route: 'runs/run_cards_01?tab=graph',
    scenario: run.waiting,
  },
  'run-board': {
    label: 'Board',
    steps: [palette('Open run board')],
    route: 'runs/run_cards_01?tab=board',
    scenario: run.running,
  },
  'design-canvas': {
    label: 'Run graph',
    steps: [palette('Switch to Design')],
    route: `graphs/${DESIGN_SHA}`,
    scenario: design.ok,
  },
  'design-inspector': {
    label: 'Run graph',
    steps: [palette('Switch to Design')],
    route: `graphs/${DESIGN_SHA}`,
    scenario: design.ok,
  },
  'design-validation': {
    label: 'Run graph',
    steps: [palette('Switch to Design')],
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
  work: { label: 'Work', steps: [nav('Work')], route: 'work', scenario: work.ok },
  artifacts: {
    label: 'Artifacts',
    steps: [nav('Artifacts')],
    route: 'artifacts',
    scenario: artifacts.ok,
  },
  brain: { label: 'Brain', steps: [nav('Brain')], route: 'brain', scenario: brainDocs.ok },
  factory: {
    label: 'Factory',
    steps: [nav('Factory')],
    route: 'factory',
    scenario: { ...factoryFrame.draft, ...factoryPipeline.ok },
  },
  lab: { label: 'Lab', steps: [nav('Lab')], route: 'lab', scenario: labExperiments.ok },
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
    steps: [nav('Factory'), { button: /^History/ }],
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
  'factory-agents': {
    label: 'Factory',
    steps: [nav('Factory'), { button: /^Agents/ }],
    route: 'factory?tab=agents',
    scenario: { ...factoryFrame.draft, ...factoryAgents.ok },
  },
  'factory-harnesses': {
    label: 'Factory',
    steps: [nav('Factory'), { button: /^Harnesses/ }],
    route: 'factory?tab=harnesses',
    scenario: { ...factoryFrame.draft, ...factoryHarnesses.ok },
  },
  'factory-connected-agents': {
    label: 'Factory',
    steps: [nav('Factory'), { button: /^Connected agents/ }],
    route: 'factory?tab=connected-agents',
    scenario: { ...factoryFrame.draft, ...connectedAgents.ok },
  },
  'agent-builder': {
    label: 'Factory',
    steps: [nav('Factory'), { button: /^Agents/ }, { button: /^Duplicate/ }],
    route: 'factory?tab=agents',
    appClicks: [/^Duplicate/],
    scenario: { ...factoryFrame.draft, ...agentBuilder.ok },
  },
  swarm: {
    label: 'Swarm',
    steps: [nav('Work'), { button: /^Open swarm/ }],
    route: 'runs/feature-search-dark-launch',
    scenario: { ...swarmLeft.ok, ...swarmBoard.ok },
  },
  'brain-edits': {
    label: 'Brain',
    steps: [nav('Brain'), { button: /^Recent edits/ }],
    route: 'brain?tab=edits',
    scenario: { ...brainDocs.ok, ...brainTabs.ok },
  },
  'brain-quarantine': {
    label: 'Brain',
    steps: [nav('Brain'), { button: /^Quarantine/ }],
    route: 'brain?tab=quarantine',
    scenario: { ...brainDocs.ok, ...brainTabs.ok },
  },
  'brain-recall': {
    label: 'Brain',
    steps: [nav('Brain'), { button: /^Recall/ }],
    route: 'brain?tab=recall',
    scenario: { ...brainDocs.ok, ...brainTabs.ok },
  },
  'lab-islands': {
    label: 'Lab',
    steps: [nav('Lab'), { button: /^Islands/ }],
    route: 'lab',
    appClicks: [/^Islands/],
    scenario: { ...labExperiments.ok, ...labTabs.ok },
  },
  'lab-case-sets': {
    label: 'Lab',
    steps: [nav('Lab'), { button: /^Case sets/ }],
    route: 'lab',
    appClicks: [/^Case sets/],
    scenario: { ...labExperiments.ok, ...labTabs.ok },
  },
  'lab-rules': {
    label: 'Lab',
    steps: [nav('Lab'), { button: /^Lab rules/ }],
    route: 'lab',
    appClicks: [/^Lab rules/],
    scenario: { ...labExperiments.ok, ...labTabs.ok },
  },
  'lab-health': {
    label: 'Lab',
    steps: [nav('Lab'), { button: /^Lab health/ }],
    route: 'lab',
    appClicks: [/^Lab health/],
    scenario: { ...labExperiments.ok, ...labTabs.ok },
  },
  'settings-deciders': {
    label: 'Settings',
    steps: [{ button: /^Settings$/ }, { button: /^Who decides/ }],
    route: 'settings/deciders',
    scenario: settingsOk.ok,
  },
  'settings-connected-resources': {
    label: 'Settings',
    steps: [{ button: /^Settings$/ }, { button: /^Connected resources/ }],
    route: 'settings/connected-resources',
    scenario: settingsOk.ok,
  },
  'settings-tool-access': {
    label: 'Settings',
    steps: [{ button: /^Settings$/ }, { button: /^Agent access/ }],
    route: 'settings/tool-access',
    scenario: { ...settingsOk.ok, ...settingsAccess.ok },
  },
  'settings-quotas': {
    label: 'Settings',
    steps: [{ button: /^Settings$/ }, { button: /^Quotas/ }],
    route: 'settings/quotas',
    scenario: settingsOk.ok,
  },
  'settings-people': {
    label: 'Settings',
    steps: [{ button: /^Settings$/ }, { button: /^People/ }],
    route: 'settings/people',
    scenario: settingsOk.ok,
  },
  'settings-integrations': {
    label: 'Settings',
    steps: [{ button: /^Settings$/ }, { button: /^Integrations/ }],
    route: 'settings/integrations',
    scenario: { ...settingsOk.ok, ...settingsCompany.ok },
  },
  'settings-models-keys': {
    label: 'Settings',
    steps: [{ button: /^Settings$/ }, { button: /^Models and keys/ }],
    route: 'settings/models-keys',
    scenario: { ...settingsOk.ok, ...settingsCompany.ok },
  },
  'settings-data': {
    label: 'Settings',
    steps: [{ button: /^Settings$/ }, { button: /^Where data lives/ }],
    route: 'settings/data',
    scenario: { ...settingsOk.ok, ...settingsCompany.ok },
  },
  'settings-organization': {
    label: 'Settings',
    steps: [{ button: /^Settings$/ }, { button: /^Organization/ }],
    route: 'settings/organization',
    scenario: settingsOk.ok,
  },
  'settings-my-agents': {
    label: 'Settings',
    steps: [{ button: /^Settings$/ }, { button: /^My agents/ }],
    route: 'settings/my-agents',
    scenario: { ...settingsOk.ok, ...settingsYou.ok },
  },
  'settings-preferences': {
    label: 'Settings',
    steps: [{ button: /^Settings$/ }, { button: /^Preferences/ }],
    route: 'settings/preferences',
    scenario: settingsOk.ok,
  },
}
