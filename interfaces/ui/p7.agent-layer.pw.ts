import { expect, test } from '@playwright/test'

const BASE = 'http://localhost:4175'

test.describe('P7 v14 Agent layer (MSW)', () => {
  test('renders Connected agents, Settings Quotas & Brain spaces, Brain, and Swarm run view', async ({
    page,
  }) => {
    // 1. Factory -> Connected agents
    await page.goto(`${BASE}/#/factory?tab=connected-agents`)
    await expect(page.getByTestId('connected-agents-view')).toBeVisible()
    await expect(page.getByTestId('agent-session-ses_dana-claude')).toBeVisible()
    await page.getByTestId('connect-toggle').click()
    await expect(page.getByTestId('never-available-line')).toContainText(
      'Never available to agents: score · approve · verify · registry write · hidden set · lab rules write',
    )
    await page.getByTestId('connect-submit').click()
    await expect(page.getByTestId('created-command-banner')).toBeVisible()

    // 2. Settings -> Quotas & Brain spaces
    await page.goto(`${BASE}/#/settings/quotas`)
    await expect(page.getByTestId('settings-quotas')).toBeVisible()
    await expect(page.getByTestId('quota-row-agent_session.claims_open')).toBeVisible()

    await page.goto(`${BASE}/#/settings/brain-spaces`)
    await expect(page.getByTestId('settings-brain-spaces')).toBeVisible()
    await expect(page.getByTestId('space-spc_lab_rules-builder')).toHaveText('read 🔒')

    // 3. Company Brain
    await page.goto(`${BASE}/#/brain`)
    await expect(page.getByTestId('brain-view')).toBeVisible()
    await expect(page.getByTestId('brain-zone-notice')).toHaveText(
      'No scores, statuses or verdicts live here; Kroker writes those in the system zone.',
    )
    await expect(page.getByTestId('brain-documents-tab')).toBeVisible()

    await page.getByTestId('brain-tab-edits').click()
    await expect(page.getByTestId('brain-edits-tab')).toBeVisible()
    await page.getByTestId('brain-author-agents').click()

    await page.getByTestId('brain-tab-quarantine').click()
    await expect(page.getByTestId('brain-quarantine-tab')).toBeVisible()

    await page.getByTestId('brain-tab-recall').click()
    await expect(page.getByTestId('brain-recall-tab')).toBeVisible()

    // 4. Swarm run view (intercept window.fetch before MSW Service Worker)
    const swarmRunPayload = {
      id: 'feature-search-dark-launch',
      project: { id: 'prj_billing_01', name: 'Billing', colour: '#4C6FFF' },
      mode: 'swarm',
      source: 'console',
      outcome: 'running',
      external_reference: null,
      title: 'Launch dark mode behind a flag',
      where: [],
      graph_sha: null,
      graph_name: null,
      started_by: { id: 'usr_dana_01', kind: 'person', display_name: 'Dana' },
      started_at: '2026-12-01T09:12:00Z',
      ended_at: null,
      elapsed_s: 7300.0,
      cost_usd: 12.3,
      budget_usd: null,
      needs_me: true,
      waiting_on: 'Tess',
      rerun_of: null,
      state: 'at_merge_gate',
      progress: { done: 5, total: 6 },
      criteria: [
        {
          text: 'Every public endpoint answers within 200 ms at the p95',
          agent_says: 'done',
          verification: 'verified_by_person',
          verified_by: { id: 'usr_tess_01', kind: 'person', display_name: 'Tess' },
        },
        {
          text: 'The load test holds 500 requests a second',
          agent_says: 'done',
          verification: 'verified_by_kroker',
        },
      ],
      roster: [
        {
          session_id: 'sess_01j8k3a001',
          agent: 'agt_builder_01',
          kind: 'internal',
          harness: 'opencode',
          role: 'builder',
          locked: true,
          family: 'anthropic',
          model: 'claude-sonnet',
          active: true,
          claim: 'the load test',
          spend_usd: 1.25,
        },
      ],
      bounds: {
        budget_usd: 20,
        budget_used_usd: 3.5,
        max_claims: 20,
        claims_used: 2,
        wall_clock_h: 2,
        wall_clock_used_h: 0.4,
      },
      rejection: null,
      merge: { gate_open: true, pr_number: 4711, merged: false },
    }
    await page.evaluate((payload) => {
      const origFetch = window.fetch.bind(window)
      window.fetch = async (input, init) => {
        const url =
          typeof input === 'string' ? input : input instanceof Request ? input.url : String(input)
        if (url.endsWith('/api/v1/runs/feature-search-dark-launch')) {
          return new Response(JSON.stringify(payload), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          })
        }
        return origFetch(input, init)
      }
    }, swarmRunPayload)

    await page.goto(`${BASE}/#/runs/feature-search-dark-launch`)
    await expect(page.getByTestId('swarm-run-view')).toBeVisible()
    await expect(page.getByTestId('swarm-bounds')).toBeVisible()
    await expect(page.getByTestId('swarm-criteria')).toBeVisible()
    await expect(page.getByTestId('swarm-roster')).toBeVisible()
    await expect(page.getByTestId('swarm-activity')).toBeVisible()
    await page.getByTestId('swarm-steer-input').fill('Verify p95 latency')
    await page.getByTestId('swarm-steer-submit').click()
    await expect(page.getByTestId('swarm-steer-status')).toBeVisible()
  })
})
