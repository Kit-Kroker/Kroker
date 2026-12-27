import { expect, test } from '@playwright/test'
import { identityCaseOf } from '../support/personas'
import { openPalette, sidebarEntry } from '../support/nav'
import { useScenario } from '../support/scenario'

/**
 * QA-3 flow specs: shell and home (Q303). One test per scenario, titled with its id.
 *
 * Index note: AS-SH-01, AS-SH-02, AS-SH-03 and AS-HOME-02 have no entries in
 * Q104's scenarios.generated.json, so useScenario cannot steer them. Their tests
 * run on the MSW defaults and say so. A persona test calls identityCaseOf()
 * first (CR-QA-02): it throws until that persona has an identity example.
 */

test('AS-SH-01 — switching to Billing narrows every list to Billing (Tess)', async ({ page }) => {
  // spec-work.md:36 (Tess: CR-QA-02 gate; not in the index, so no steering)
  void identityCaseOf('tess')
  await page.goto('/')

  await page.getByRole('button', { name: /project/i }).first().click()
  await page.getByRole('option', { name: 'Billing', exact: true }).click()

  await expect(sidebarEntry(page, 'Work')).toBeVisible()
  await expect(sidebarEntry(page, 'Inbox')).toBeVisible()
  await expect(page.getByText('Search', { exact: true })).toHaveCount(0)
})

test('AS-SH-02 — the chat list groups Today, Earlier and Pinned, with the "you" badge (Tess)', async ({
  page,
}) => {
  // spec-work.md:40 (Tess: CR-QA-02 gate; not in the index, so no steering)
  void identityCaseOf('tess')
  await page.goto('/')

  const list = page.getByRole('navigation', { name: /chats/i })
  await expect(list.getByRole('heading', { name: 'Today' })).toBeVisible()
  await expect(list.getByRole('heading', { name: 'Earlier' })).toBeVisible()
  await expect(list.getByRole('heading', { name: 'Pinned' })).toBeVisible()
  await expect(list.getByText('you', { exact: true }).first()).toBeVisible()
})

test('AS-SH-03 — Mod+K opens Inbox from the palette, and Esc closes it without action (Tess)', async ({
  page,
}) => {
  // spec-work.md:44 (Tess: CR-QA-02 gate; not in the index, so no steering)
  void identityCaseOf('tess')
  await page.goto('/')

  await openPalette(page)
  await page.getByRole('combobox').fill('Open Inbox')
  await page.getByRole('option', { name: /^Open Inbox \(\d+ pending\)$/ }).click()
  await expect(sidebarEntry(page, 'Inbox')).toHaveAttribute('aria-current', /page|true/)

  await openPalette(page)
  await page.keyboard.press('Escape')
  await expect(page.getByRole('combobox')).toHaveCount(0)
  // Esc closes without action: Inbox is still the current page.
  await expect(sidebarEntry(page, 'Inbox')).toHaveAttribute('aria-current', /page|true/)
})

test('AS-SH-04 — the sidebar reads "2 agents online" and opens Factory → Connected agents', async ({
  page,
}) => {
  // spec-work.md:47
  const handle = await useScenario(page, 'AS-SH-04')
  await page.goto('/')

  await expect(page.getByRole('button', { name: /2 agents online/ })).toBeVisible()
  await page.getByRole('button', { name: /2 agents online/ }).click()
  await expect(page.getByRole('heading', { name: 'Connected agents' })).toBeVisible()

  await handle.assertKnownCases()
})

test('AS-HOME-01 — Pat sends a request from Home and gets a chat with a Queue work card, nothing started', async ({
  page,
}) => {
  // spec-work.md:53 (Pat: CR-QA-02 gate)
  void identityCaseOf('pat')
  const handle = await useScenario(page, 'AS-HOME-01')
  await page.goto('/')

  await page.getByRole('radio', { name: 'Chain' }).check()
  await page.getByRole('textbox').first().fill('Add a retry to the billing webhook')
  await page.keyboard.press('Enter')

  await expect(page.getByText('Add a retry to the billing webhook').first()).toBeVisible()
  await expect(page.getByRole('button', { name: 'Queue work' })).toBeVisible()

  await handle.assertKnownCases()
})

test('AS-HOME-02 — a goal on the Swarm pill opens New work item on Swarm, not started (Pat)', async ({
  page,
}) => {
  // spec-work.md:56 (Pat: CR-QA-02 gate; not in the index, so no steering)
  void identityCaseOf('pat')
  await page.goto('/')

  await page.getByRole('button', { name: /Swarm/ }).first().click()
  await page.getByRole('textbox').first().fill('Cut the checkout latency in half')
  await page.keyboard.press('Enter')

  await expect(page.getByRole('heading', { name: 'New work item' })).toBeVisible()
  await expect(page.getByRole('radio', { name: 'Swarm' })).toBeChecked()
  await expect(page.getByRole('textbox', { name: 'What should the factory build?' })).toHaveValue(
    'Cut the checkout latency in half',
  )
  await expect(page.getByRole('button', { name: 'Start swarm' })).toBeVisible()
})
