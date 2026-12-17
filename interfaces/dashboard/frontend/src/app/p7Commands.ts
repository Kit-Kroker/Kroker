import type { PaletteCommand } from '@kroker/ui'
import { formatShortcut } from '../shared/shortcuts'

export interface P7CommandsState {
  inboxCount: number
  canStartWork: boolean
  canJudge: boolean
  liveSwarmIds: string[]
  platform?: string
  /** The run "Open run board" opens; none when no chain run is running. */
  runBoardId: string | null
  graphs: { name: string; sha: string }[]
}

export function p7CommandsOf(state: P7CommandsState): PaletteCommand[] {
  const cmds: PaletteCommand[] = [
    { id: 'open-inbox', label: 'Open Inbox', hint: `${state.inboxCount} pending` },
  ]
  if (state.canStartWork) {
    cmds.push({ id: 'new-work-item', label: 'New work item' })
    cmds.push({ id: 'start-swarm', label: 'Start a swarm', hint: 'goal · criteria · bounds' })
  }
  cmds.push(
    { id: 'home', label: 'Home', hint: 'new work' },
    { id: 'open-work', label: 'Open Work' },
    { id: 'open-chat', label: 'Open chat', hint: formatShortcut('Mod+J', state.platform) },
    { id: 'open-brain', label: 'Open Brain', hint: 'documents · versions · revert' },
    { id: 'brain-quarantine', label: 'Brain quarantine', hint: 'suspected instructions' },
    { id: 'open-lab', label: 'Open Lab', hint: 'experiments · case sets' },
    { id: 'lab-health', label: 'Lab health', hint: 'hidden score · gap' },
  )
  if (state.canJudge) {
    cmds.push({ id: 'approve-finalists', label: 'Approve finalists', hint: 'daily · DRI' })
  }
  for (const swarmId of state.liveSwarmIds) {
    cmds.push({ id: `open-swarm-${swarmId}`, label: `Open swarm ${swarmId}`, hint: 'live' })
  }
  cmds.push(
    { id: 'connected-agents', label: 'Connected agents', hint: 'sessions · revoke' },
    { id: 'open-automations', label: 'Open Automations', hint: 'triggers · custom agents' },
  )
  if (state.runBoardId) {
    cmds.push({ id: 'open-run-board', label: 'Open run board', hint: state.runBoardId })
  }
  cmds.push(
    { id: 'factory', label: 'Factory', hint: 'pipeline · agents' },
    { id: 'artifacts', label: 'Artifacts', hint: 'specs · plans · PRs' },
    { id: 'metrics', label: 'Metrics' },
    { id: 'project-settings', label: 'Project settings', hint: 'members · who decides' },
    { id: 'integrations', label: 'Integrations', hint: 'company' },
    { id: 'models', label: 'Models', hint: 'providers · routing' },
    { id: 'where-data-lives', label: 'Where data lives', hint: 'control and data plane' },
    { id: 'quotas', label: 'Quotas', hint: 'agents · experiments · swarms' },
    { id: 'connect-agent', label: 'Connect your agent', hint: 'MCP' },
  )
  for (const graph of state.graphs) {
    cmds.push({ id: `design-${graph.sha}`, label: `Design ${graph.name}` })
  }
  cmds.push(
    { id: 'compare', label: 'Compare arms × graphs' },
    { id: 'interfaces', label: 'Harness interfaces' },
  )
  return cmds
}
