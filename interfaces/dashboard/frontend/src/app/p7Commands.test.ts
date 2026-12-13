import { describe, expect, it } from 'vitest'
import { p7CommandsOf } from './p7Commands'

describe('p7CommandsOf', () => {
  it('builds v14 commands with platform shortcuts and live swarm entries', () => {
    const mac = p7CommandsOf({
      inboxCount: 3,
      canStartWork: true,
      canJudge: true,
      liveSwarmIds: ['swm_01'],
      platform: 'MacIntel',
    })
    expect(mac.find((c) => c.id === 'open-inbox')?.hint).toBe('3 pending')
    expect(mac.find((c) => c.id === 'open-chat')?.hint).toBe('⌘J')
    expect(mac.some((c) => c.label === 'Open swarm swm_01')).toBe(true)
    expect(mac.some((c) => c.id === 'approve-finalists')).toBe(true)

    const linux = p7CommandsOf({
      inboxCount: 0,
      canStartWork: false,
      canJudge: false,
      liveSwarmIds: [],
      platform: 'Linux x86_64',
    })
    expect(linux.find((c) => c.id === 'open-chat')?.hint).toBe('Ctrl+J')
  })

  it('omits judging and work-start commands for agent principals (rule 15)', () => {
    const cmds = p7CommandsOf({
      inboxCount: 1,
      canStartWork: false,
      canJudge: false,
      liveSwarmIds: ['swm_01'],
    })
    expect(cmds.some((c) => c.id === 'approve-finalists')).toBe(false)
    expect(cmds.some((c) => c.id === 'new-work-item')).toBe(false)
    expect(cmds.some((c) => c.id === 'start-swarm')).toBe(false)
  })
})
