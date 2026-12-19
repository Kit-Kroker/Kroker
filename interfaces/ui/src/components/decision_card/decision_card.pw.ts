import { expect, test, type Locator, type Page } from '@playwright/test'

// T1602: the v14 decision detail anatomy in the showcase (v14 §3,
// P:2053-2107). Structure, counts and resolved tokens only — no hex, no
// pixel geometry (the fidelity tier pins the values).

const at = (profile: string) => `#showcase-decision_card-${profile}`

async function resolvesTo(target: Locator, property: string, declaration: string): Promise<void> {
  const { got, wanted } = await target.evaluate(
    (node, { property, declaration }) => {
      const probe = document.createElement('div')
      probe.style.setProperty(property, declaration)
      ;(node.parentElement ?? document.body).appendChild(probe)
      const wanted = getComputedStyle(probe).getPropertyValue(property)
      probe.remove()
      const got = getComputedStyle(node).getPropertyValue(property)
      return { got, wanted }
    },
    { property, declaration },
  )
  expect(got, `${target}: ${property} must resolve ${declaration}`).toBe(wanted)
}

async function gotoCard(page: Page, profile: string): Promise<void> {
  await page.goto('/')
  // the showcase also renders always-open overlay profiles whose fixed
  // backdrops intercept pointer events across the page; remove them so the
  // card's buttons are clickable (field.pw precedent)
  await page
    .locator(
      '#showcase-command_palette-open, #showcase-start_run_modal-open-filled, #showcase-start_run_modal-open-empty, #showcase-start_run_modal-with-budget-error',
    )
    .evaluateAll((els) => els.forEach((e) => e.remove()))
  await page.locator(at(profile)).waitFor({ state: 'visible' })
}

test('the detail head renders the pill, schema, title and routing lines', async ({ page }) => {
  // clause: DECISION_CARD-1
  // clause: DECISION_CARD-2
  await gotoCard(page, 'detail')
  const card = page.locator(at('detail'))
  const kicker = card.locator('[data-testid="card-kicker"]')
  await expect(kicker).toHaveText('Review')
  await resolvesTo(kicker, 'background-color', 'var(--status-waiting-tint)')
  await resolvesTo(kicker, 'color', 'var(--status-waiting)')
  await resolvesTo(card.locator('[data-testid="card-schema"]'), 'color', 'var(--ink-muted)')
  await expect(card.locator('[data-testid="card-title"]')).toHaveText('Approve the retry plan')
  await expect(card.locator('[data-testid="card-where"]')).toHaveText('Billing · WI-42')
  await expect(card.locator('[data-testid="card-waiting"]')).toHaveText(
    'Waiting on Ann Martin, Dana Reed',
  )
  await expect(card.locator('[data-testid="card-deadline"]')).toHaveText(
    'No-answer deadline: 2026-12-20T09:00:00Z',
  )
})

test('the facts group into one trust frame per zone', async ({ page }) => {
  // clause: DECISION_CARD-4
  await gotoCard(page, 'detail')
  const card = page.locator(at('detail'))
  const fields = card.locator('[data-testid="card-field"]')
  await expect(fields).toHaveCount(4)
  const zones = card.locator('.cmp-trust-zone')
  await expect(zones).toHaveCount(2)
  await expect(zones.first()).toHaveClass(/cmp-trust-zone-system/)
  await expect(zones.last()).toHaveClass(/cmp-trust-zone-agent/)
})

test('the actions carry the three variants and their outcomes stay in view', async ({ page }) => {
  // clause: DECISION_CARD-7
  // clause: DECISION_CARD-9
  await gotoCard(page, 'detail')
  const card = page.locator(at('detail'))
  const actions = card.locator('[data-testid="card-action"]')
  await expect(actions).toHaveCount(3)
  await expect(actions.first()).toHaveClass(/action-primary/)
  await resolvesTo(actions.first(), 'background-color', 'var(--ink-primary)')
  await resolvesTo(actions.first(), 'color', 'var(--ink-inverse)')
  await expect(actions.nth(2)).toHaveClass(/action-danger/)
  await resolvesTo(actions.nth(2), 'border-top-color', 'var(--status-failed)')
  await resolvesTo(actions.nth(2), 'color', 'var(--status-failed)')
  await expect(actions.nth(1)).toHaveClass(/action-default/)
  await resolvesTo(actions.nth(1), 'border-top-color', 'var(--line-strong)')
  await resolvesTo(actions.nth(1), 'background-color', 'transparent')

  const outcomes = card.locator('[data-testid="card-outcome"]')
  await expect(outcomes).toHaveCount(3)
  await expect(outcomes.first()).toHaveText('Approve — the run goes on')
  await expect(card.locator('[data-testid="card-note"]')).toHaveCount(0)
})

test('the chat row offers the chat and names the extras', async ({ page }) => {
  // clause: DECISION_CARD-10
  await gotoCard(page, 'detail')
  const chat = page.locator(`${at('detail')} [data-testid="card-open-chat"]`)
  await expect(chat).toHaveText('Open the chat →')
  await resolvesTo(chat, 'border-top-color', 'var(--line-strong)')
  await expect(page.locator(`${at('detail')} [data-testid="card-also-sent"]`)).toHaveText(
    'Also sent to Ann Martin, Dana Reed',
  )
})

test('the technical details toggle reveals mono rows and the foot', async ({ page }) => {
  // clause: DECISION_CARD-11
  await gotoCard(page, 'detail')
  const toggle = page.locator(`${at('detail')} [data-testid="card-details-toggle"]`)
  await expect(toggle).toContainText('Technical details')
  await expect(toggle).toContainText('▾')
  await expect(page.locator(`${at('detail')} [data-testid="card-details"]`)).toHaveCount(0)
  await toggle.click()
  await expect(toggle).toContainText('▴')
  const details = page.locator(`${at('detail')} [data-testid="card-details"]`)
  await expect(details).toContainText('type · decision.opened')
  await expect(details).toContainText('node · gate.plan')
  await expect(page.locator(`${at('detail')} [data-testid="card-foot"]`)).toHaveText(
    'decided by policy (soft)',
  )
})

test('an answered card drops the controls and shows the decided line', async ({ page }) => {
  // clause: DECISION_CARD-12
  await gotoCard(page, 'answered')
  const card = page.locator(at('answered'))
  await expect(card.locator('[data-testid="card-answered"]')).toHaveText(
    'Ann Martin decided · approve',
  )
  await expect(card.locator('[data-testid="card-action"]')).toHaveCount(0)
  await expect(card.locator('[data-testid="card-text"]')).toHaveCount(0)
  await expect(card.locator('[data-testid="card-toggle"]')).toHaveCount(0)
})

test('a guidance card marks the required answer text', async ({ page }) => {
  // clause: DECISION_CARD-5
  await gotoCard(page, 'guidance')
  const text = page.locator(`${at('guidance')} [data-testid="card-text"]`)
  await expect(text).toContainText('Your answer')
  await expect(text).toContainText('required')
  await resolvesTo(text.locator('textarea'), 'border-top-color', 'var(--line-strong)')
  await resolvesTo(text.locator('textarea'), 'background-color', 'var(--ground-canvas)')
})

test('a label click flips the locked-tests switch (tests-failing)', async ({ page }) => {
  await gotoCard(page, 'tests-failing')
  const card = page.locator(at('tests-failing'))
  const label = card.locator('[data-testid="card-toggle-label"]')
  await expect(label).toHaveText('Let the agent edit the locked tests')
  const sw = card.locator('[role="switch"]')
  await expect(sw).toHaveAttribute('aria-checked', 'false')
  await label.click()
  await expect(sw).toHaveAttribute('aria-checked', 'true')
})
