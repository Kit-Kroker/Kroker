import { describe, expect, it } from 'vitest'
import {
  MCP_CLIENTS,
  MCP_TOOLS,
  day,
  defaultExpiry,
  expiry,
  lastUsed,
  mcpCommand,
  scopeText,
} from './you.adapter'

// T1909 RED: the You pages' reads (v14 §§13.3, 16.4; FR-ID-033, FR-ID-040..043,
// FR-ID-050..052, FR-X-014, FR-X-018). Pure: the MCP command per client, the
// tool chips with their planned marks, and the token's dates as words.

describe('MCP_CLIENTS', () => {
  it('the three clients in order', () => {
    expect(MCP_CLIENTS).toEqual([
      { id: 'claude', label: 'Claude Code' },
      { id: 'codex', label: 'Codex' },
      { id: 'cursor', label: 'Cursor' },
    ])
  })
})

describe('mcpCommand', () => {
  it('the command per client, host placeholder included', () => {
    expect(mcpCommand('claude')).toBe(
      'claude mcp add --transport http kroker https://<your-kroker-host>/mcp',
    )
    expect(mcpCommand('codex')).toBe(
      '# ~/.codex/config.toml\n[mcp_servers.kroker]\nurl = "https://<your-kroker-host>/mcp"',
    )
    expect(mcpCommand('cursor')).toBe(
      '// .cursor/mcp.json\n{ "mcpServers": { "kroker": { "url": "https://<your-kroker-host>/mcp" } } }',
    )
  })
})

describe('MCP_TOOLS', () => {
  it('twelve shipped tools in order, then the two planned ones', () => {
    expect(MCP_TOOLS).toEqual([
      { name: 'list_runs', planned: false },
      { name: 'get_run', planned: false },
      { name: 'follow', planned: false },
      { name: 'inbox', planned: false },
      { name: 'list_projects', planned: false },
      { name: 'get_project', planned: false },
      { name: 'list_tasks', planned: false },
      { name: 'project_events', planned: false },
      { name: 'read_artifact', planned: false },
      { name: 'start_run', planned: false },
      { name: 'answer_question', planned: false },
      { name: 'decide_gate', planned: false },
      { name: 'pull_task', planned: true },
      { name: 'push_task', planned: true },
    ])
  })
})

describe('day', () => {
  it('the first ten characters', () => {
    expect(day('2026-03-01T12:00:00Z')).toBe('2026-03-01')
  })
})

describe('scopeText', () => {
  it('project names joined, an unknown id as itself', () => {
    const memberships = [
      { project: { id: 'prj_billing', name: 'Billing' } },
      { project: { id: 'prj_ops', name: 'Ops' } },
    ]
    expect(scopeText(['prj_billing', 'prj_ops', 'prj_ghost'], memberships)).toBe(
      'Billing, Ops, prj_ghost',
    )
    expect(scopeText([], memberships)).toBe('')
  })
})

describe('lastUsed / expiry', () => {
  const pat = {
    id: 'pat_1',
    name: 'CI',
    project_scope: ['prj_billing'],
    decision_scope: false,
    expires_at: '2026-06-01T00:00:00Z',
    created_at: '2026-01-01T00:00:00Z',
    revoked_at: null,
    last_used_at: '2026-02-15T08:30:00Z',
  }

  it('used reads its day; never used otherwise', () => {
    expect(lastUsed(pat)).toBe('used 2026-02-15')
    expect(lastUsed({ ...pat, last_used_at: null })).toBe('never used')
  })

  it('expiry reads expires or expired against now', () => {
    expect(expiry(pat, new Date('2026-03-01T00:00:00Z'))).toBe('expires 2026-06-01')
    expect(expiry(pat, new Date('2026-06-01T00:00:00Z'))).toBe('expired 2026-06-01')
    expect(expiry(pat, new Date('2026-07-01T00:00:00Z'))).toBe('expired 2026-06-01')
  })
})

describe('defaultExpiry', () => {
  it('ninety days later as the date', () => {
    expect(defaultExpiry(new Date('2026-01-01T00:00:00Z'))).toBe('2026-04-01')
    expect(defaultExpiry(new Date('2026-10-01T12:00:00Z'))).toBe('2026-12-30')
  })
})
