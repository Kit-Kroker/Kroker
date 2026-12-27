import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components } from '../../api/generated/control-plane/schema'
import SettingsWhereDataLives from './SettingsWhereDataLives.vue'

// T1908 RED: Settings → Where data lives (v14 §16.4; FR-X-018; P:1050-1064).
// Two plane cards side by side and the eleven-row data table from the
// prototype's PLANES constant, nothing invented.

type PlaneHealth = components['schemas']['PlaneHealth']

const HEALTH = {
  control_plane: { status: 'healthy', version: '2026.01.3' },
  data_plane: {
    status: 'degraded',
    version: '2026.01.2',
    last_heartbeat_at: '2026-01-15T04:40:00Z',
  },
} as PlaneHealth

const mountPlanes = (health: PlaneHealth | null = HEALTH) =>
  mount(SettingsWhereDataLives, { props: { health, loading: false, error: null } })

describe('SettingsWhereDataLives', () => {
  it('two plane cards side by side with their lines and statuses', () => {
    const w = mountPlanes()
    const control = w.get('[data-testid="plane-control"]')
    expect(control.text()).toContain('Control plane')
    expect(control.text()).toContain(
      'People, projects, chat, config, decisions and the run read model.',
    )
    expect(control.text()).toContain('kroker-api · Postgres (control) · version 2026.01.3')
    const controlStatus = control.get('[data-testid="plane-status"]')
    expect(controlStatus.text()).toBe('● healthy')
    expect(controlStatus.attributes('data-status')).toBe('healthy')

    const data = w.get('[data-testid="plane-data"]')
    expect(data.text()).toContain('Data plane')
    expect(data.text()).toContain('Code, artifacts, Brain, memory, secrets and execution.')
    expect(data.text()).toContain(
      'worker pools · object storage · Brain service · secret store · version 2026.01.2',
    )
    expect(data.get('[data-testid="plane-status"]').attributes('data-status')).toBe('degraded')
    expect(data.get('[data-testid="data-plane-heartbeat"]').text()).toBe(
      'heartbeat 2026-01-15T04:40:00Z',
    )
  })

  it('no heartbeat yet, and the eleven data rows exactly', () => {
    const w = mountPlanes({
      control_plane: { status: 'healthy', version: '2026.01.3' },
      data_plane: { status: 'healthy', version: '2026.01.2', last_heartbeat_at: null },
    } as PlaneHealth)
    expect(w.get('[data-testid="data-plane-heartbeat"]').text()).toBe('no heartbeat yet')

    const rows = w.findAll('[data-testid="plane-row"]')
    expect(rows).toHaveLength(11)
    expect(rows[0].text()).toContain('People, projects, roles')
    expect(rows[0].text()).toContain('Control')
    expect(rows[5].text()).toContain('Code, worktrees, sandboxes')
    expect(rows[5].text()).toContain('Worker pools')
    expect(rows[10].text()).toContain('Provider keys, tokens')
    expect(rows[10].text()).toContain('Secret')
  })

  it('the note closes the section', () => {
    const w = mountPlanes()
    expect(w.text()).toContain(
      'Both planes run in your infrastructure. Content stays in the data plane; the control plane holds metadata, config and the run read model.',
    )
  })
})
