import { describe, expect, it } from 'vitest'
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlane } from '../../api/generated/data-plane/schema'
import { quotaRows, sessionView } from './connected.adapter'

// T2005 RED: the Connected-agents reads (v14 §8.5; FR-GW-002, FR-GW-008,
// FR-GW-015..017, FR-X-018). sessionView turns an AgentConnection into the
// row's words; quotaRows turns QuotaUsageItems into one session's counters.

type AgentConnection = components['schemas']['AgentConnection']
type QuotaUsageItem = DataPlane['schemas']['QuotaUsageItem']

const NOW = new Date(2026, 11, 24, 18, 0)

const session = (over: Partial<AgentConnection>): AgentConnection =>
  ({
    id: 'ses_live_01',
    client: 'claude_code',
    internal: true,
    on_behalf_of: 'usr_ann_01',
    project: { id: 'prj_billing', name: 'Billing' },
    created_at: new Date(2026, 11, 24, 9, 30).toISOString(),
    role: 'builder',
    model_family: 'claude',
    family_verified: true,
    tools: ['board.read', 'brain.read'],
    state: 'live',
    ...over,
  }) as AgentConnection

describe('sessionView', () => {
  it('reads the client label, the zone, the behalf, where and the state', () => {
    const v = sessionView(session({}), new Map([['usr_ann_01', 'Ann']]), NOW)
    expect(v.id).toBe('ses_live_01')
    expect(v.client).toBe('Claude Code')
    expect(v.zone).toBe('Internal')
    expect(v.behalf).toBe('on behalf of Ann')
    expect(v.where).toBe('Billing · since today 09:30')
    expect(v.role).toBe('builder')
    expect(v.state).toBe('live')
    expect(v.off).toBe(false)
    expect(v.canRevoke).toBe(true)
  })

  it('a client outside the four is shown as sent; the zone names itself', () => {
    const v = sessionView(
      session({ client: 'warp_term' as never, internal: false }),
      new Map(),
      NOW,
    )
    expect(v.client).toBe('warp_term')
    expect(v.zone).toBe('External')
  })

  it('where rides whenText: today, yesterday, an older day, not recorded', () => {
    const names = new Map([['prj_billing', 'Billing']])
    const at = (d: Date) => sessionView(session({ created_at: d.toISOString() }), names, NOW).where
    expect(at(new Date(2026, 11, 24, 7, 5))).toBe('Billing · since today 07:05')
    expect(at(new Date(2026, 11, 23, 14, 5))).toBe('Billing · since yesterday 14:05')
    expect(at(new Date(2026, 11, 1, 8, 0))).toBe('Billing · since Dec 1 · 08:00')
    expect(sessionView(session({ created_at: 'not-a-date' }), names, NOW).where).toBe(
      'Billing · since not recorded',
    )
  })

  it('the behalf falls back to the id and can carry the project name', () => {
    expect(sessionView(session({ on_behalf_of: 'usr_missing' }), new Map(), NOW).behalf).toBe(
      'on behalf of usr_missing',
    )
    expect(
      sessionView(
        session({ on_behalf_of: 'prj_billing' }),
        new Map([['prj_billing', 'Billing']]),
        NOW,
      ).behalf,
    ).toBe('on behalf of Billing')
  })

  it('family appends (declared) only when unverified', () => {
    expect(sessionView(session({}), new Map(), NOW).family).toBe('family claude')
    expect(sessionView(session({ family_verified: false }), new Map(), NOW).family).toBe(
      'family claude (declared)',
    )
  })

  it('tools join with ·; none reads no tools granted', () => {
    expect(sessionView(session({}), new Map(), NOW).tools).toBe('board.read · brain.read')
    expect(sessionView(session({ tools: [] }), new Map(), NOW).tools).toBe('no tools granted')
  })

  it('the state ladder: waiting spells out; ended and revoked sit off', () => {
    const waiting = sessionView(session({ state: 'waiting_for_first_call' }), new Map(), NOW)
    expect(waiting.state).toBe('waiting for the first call')
    expect(waiting.off).toBe(false)
    expect(waiting.canRevoke).toBe(true)
    const ended = sessionView(session({ state: 'ended' }), new Map(), NOW)
    expect(ended.state).toBe('ended')
    expect(ended.off).toBe(true)
    expect(ended.canRevoke).toBe(false)
    const revoked = sessionView(session({ state: 'revoked' }), new Map(), NOW)
    expect(revoked.state).toBe('revoked')
    expect(revoked.off).toBe(true)
    expect(revoked.canRevoke).toBe(false)
  })
})

describe('quotaRows', () => {
  const item = (over: Partial<QuotaUsageItem>): QuotaUsageItem =>
    ({
      scope: 'session',
      scope_id: 'ses_live_01',
      counter: 'claims_open',
      window: '2026-12-24T00:00:00Z',
      used: 2,
      ...over,
    }) as QuotaUsageItem

  it("keeps only this session's session-scoped rows and labels the known counters", () => {
    const rows = quotaRows(
      [
        item({}),
        item({ counter: 'brain_writes', used: 4, limit: 10 }),
        item({ counter: 'test_runs', scope: 'project', scope_id: 'prj_billing' }),
        item({ counter: 'tokens', scope_id: 'ses_other' }),
      ],
      'ses_live_01',
    )
    expect(rows.map((r) => r.key)).toEqual(['claims_open', 'brain_writes'])
    expect(rows[0].label).toBe('claims')
    expect(rows[1].label).toBe('Brain writes')
  })

  it('labels the rest of the table; unknown counters space their underscores', () => {
    const rows = quotaRows(
      [
        item({ counter: 'test_runs' }),
        item({ counter: 'validation_runs' }),
        item({ counter: 'tokens' }),
        item({ counter: 'hidden_set_runs' }),
      ],
      'ses_live_01',
    )
    expect(rows.map((r) => r.label)).toEqual([
      'test runs',
      'validation runs',
      'tokens',
      'hidden set runs',
    ])
  })

  it('the numbers read k and M; the text reads used / limit or used · no cap', () => {
    const rows = quotaRows(
      [
        item({ counter: 'tokens', used: 410000, limit: 500000 }),
        item({ counter: 'brain_writes', used: 1200000 }),
        item({ counter: 'test_runs', used: 5000000, limit: 5000000 }),
        item({ counter: 'claims_open', used: 200, limit: 200 }),
      ],
      'ses_live_01',
    )
    expect(rows[0].text).toBe('410k / 500k')
    expect(rows[1].text).toBe('1.2M · no cap')
    expect(rows[2].text).toBe('5M / 5M')
    expect(rows[3].text).toBe('200 / 200')
  })

  it('the ratio caps at one and levels full, warn and ok', () => {
    const rows = quotaRows(
      [
        item({ used: 5, limit: 5 }),
        item({ counter: 'brain_writes', used: 4, limit: 5 }),
        item({ counter: 'test_runs', used: 2, limit: 5 }),
        item({ counter: 'tokens', used: 9 }),
      ],
      'ses_live_01',
    )
    expect(rows[0].ratio).toBe(1)
    expect(rows[0].level).toBe('full')
    expect(rows[1].ratio).toBe(0.8)
    expect(rows[1].level).toBe('warn')
    expect(rows[2].ratio).toBe(0.4)
    expect(rows[2].level).toBe('ok')
    expect(rows[3].ratio).toBe(0)
    expect(rows[3].level).toBe('ok')
  })
})
