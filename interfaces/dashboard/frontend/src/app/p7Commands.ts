import type { PaletteCommand } from '@kroker/ui'
import { formatShortcut } from '../shared/shortcuts'

export interface P7CommandsState {
  inboxCount: number
  canStartWork: boolean
  canJudge: boolean
  liveSwarmIds: string[]
  platform?: string
}

export function p7CommandsOf(state: P7CommandsState): PaletteCommand[] {
  const cmds: PaletteCommand[] = [
    { id: 'open-inbox', label: 'Open Inbox', hint: `${state.inboxCount} pending` },
  ]
  if (state.canStartWork) {
    cmds.push({ id: 'new-work-item', label: 'New work item' })
    cmds.push({ id: 'start-swarm', label: 'Start a swarm' })
  }
  cmds.push(
    { id: 'home', label: 'Home' },
    { id: 'open-work', label: 'Open Work' },
    { id: 'open-chat', label: 'Open chat', hint: formatShortcut('Mod+J', state.platform) },
    { id: 'open-brain', label: 'Open Brain' },
    { id: 'brain-quarantine', label: 'Brain quarantine' },
    { id: 'open-lab', label: 'Open Lab' },
    { id: 'lab-health', label: 'Lab health' },
  )
  if (state.canJudge) {
    cmds.push({ id: 'approve-finalists', label: 'Approve finalists' })
  }
  for (const swarmId of state.liveSwarmIds) {
    cmds.push({ id: `open-swarm-${swarmId}`, label: `Open swarm ${swarmId}` })
  }
  cmds.push(
    { id: 'connected-agents', label: 'Connected agents' },
    { id: 'open-automations', label: 'Open Automations' },
    { id: 'factory', label: 'Factory' },
    { id: 'artifacts', label: 'Artifacts' },
    { id: 'metrics', label: 'Metrics' },
    { id: 'project-settings', label: 'Project settings' },
    { id: 'where-data-lives', label: 'Where data lives' },
    { id: 'quotas', label: 'Quotas' },
    { id: 'connect-agent', label: 'Connect your agent' },
    { id: 'compare', label: 'Compare arms × graphs' },
    { id: 'interfaces', label: 'Harness interfaces' },
  )
  return cmds
}
