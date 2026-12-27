import { describe, expect, it } from 'vitest'
import { p7CommandsOf } from './p7Commands'

// T1404: the v14 §1.2 command set (FR-SH-005). The state gains the newest
// running chain run (runBoardId) and the shipped graphs; every command
// carries the v14 hint or none. Shortcuts stay platform neutral
// (FR-X-013).

const base = {
  inboxCount: 3,
  canStartWork: true,
  canJudge: true,
  liveSwarmIds: ['swm_01'],
  platform: 'MacIntel',
  runBoardId: 'run_new' as string | null,
  graphs: [
    { name: 'Intake Triage', sha: 'sha_intake' },
    { name: 'Docs Rollout', sha: 'sha_docs' },
  ],
}

describe('p7CommandsOf', () => {
  it('builds v14 commands with platform shortcuts and live swarm entries', () => {
    const mac = p7CommandsOf({ ...base })
    expect(mac.find((c) => c.id === 'open-inbox')?.hint).toBe('3 pending')
    expect(mac.find((c) => c.id === 'open-chat')?.hint).toBe('⌘J')
    expect(mac.some((c) => c.label === 'Open swarm swm_01')).toBe(true)
    expect(mac.some((c) => c.id === 'approve-finalists')).toBe(true)

    const linux = p7CommandsOf({ ...base, platform: 'Linux x86_64' })
    expect(linux.find((c) => c.id === 'open-chat')?.hint).toBe('Ctrl+J')
  })

  it('omits judging and work-start commands for agent principals (rule 15)', () => {
    const cmds = p7CommandsOf({ ...base, canStartWork: false, canJudge: false })
    expect(cmds.some((c) => c.id === 'approve-finalists')).toBe(false)
    expect(cmds.some((c) => c.id === 'new-work-item')).toBe(false)
    expect(cmds.some((c) => c.id === 'start-swarm')).toBe(false)
  })

  it('offers the run board, Integrations and Models with their hints', () => {
    const cmds = p7CommandsOf({ ...base })
    expect(cmds.find((c) => c.id === 'open-run-board')).toEqual({
      id: 'open-run-board',
      label: 'Open run board',
      hint: 'run_new',
    })
    expect(cmds.find((c) => c.id === 'integrations')).toEqual({
      id: 'integrations',
      label: 'Integrations',
      hint: 'company',
    })
    expect(cmds.find((c) => c.id === 'models')).toEqual({
      id: 'models',
      label: 'Models',
      hint: 'providers · routing',
    })
  })

  it('omits the run-board command when no chain run is running', () => {
    const cmds = p7CommandsOf({ ...base, runBoardId: null })
    expect(cmds.some((c) => c.id === 'open-run-board')).toBe(false)
  })

  it('offers one design command per shipped graph', () => {
    const cmds = p7CommandsOf({ ...base })
    expect(cmds.filter((c) => c.id.startsWith('design-')).map((c) => [c.id, c.label])).toEqual([
      ['design-sha_intake', 'Design Intake Triage'],
      ['design-sha_docs', 'Design Docs Rollout'],
    ])
  })

  it('every command carries the v14 hint or none', () => {
    const cmds = p7CommandsOf({ ...base })
    const hints = Object.fromEntries(cmds.map((c) => [c.id, c.hint]))
    expect(hints).toMatchObject({
      home: 'new work',
      'new-work-item': undefined,
      'start-swarm': 'goal · criteria · bounds',
      'open-automations': 'triggers · custom agents',
      'project-settings': 'members · who decides',
      factory: 'pipeline · agents',
      artifacts: 'specs · plans · PRs',
      'open-brain': 'documents · versions · revert',
      'brain-quarantine': 'suspected instructions',
      'open-lab': 'experiments · case sets',
      'lab-health': 'hidden score · gap',
      'approve-finalists': 'daily · DRI',
      'connected-agents': 'sessions · revoke',
      'where-data-lives': 'control and data plane',
      quotas: 'agents · experiments · swarms',
      'connect-agent': 'MCP',
      'open-swarm-swm_01': 'live',
    })
  })
})
