import { expect, test } from '@playwright/test'
import { identityCaseOf } from '../support/personas'
import { useScenario } from '../support/scenario'

/**
 * QA-3 flow specs: chat (Q305). AS-CHT-01, 02, 03 and 05. AS-CHT-04 is owned by
 * Q407, not here. Persona gates follow CR-QA-02: each test calls
 * identityCaseOf() for the personas it names, and throws until they have an
 * identity example.
 */

test('AS-CHT-01 — two confirms at once start one run; the other sees "Already confirmed by" (Pat, Dana)', async ({
  browser,
}) => {
  // spec-work.md:71 (Pat, Dana: CR-QA-02 gate)
  void identityCaseOf('pat')
  void identityCaseOf('dana')

  const patContext = await browser.newContext()
  const danaContext = await browser.newContext()
  try {
    const pat = await patContext.newPage()
    const dana = await danaContext.newPage()
    // Pat's page confirms first and is answered ok; Dana's keeps the scenario's 409. The
    // steering makes the order deterministic; a real race is not reproduced by MSW.
    const patSteer = await useScenario(pat, 'AS-CHT-01', { caseFor: { chat_confirmCard: 'ok' } })
    const danaSteer = await useScenario(dana, 'AS-CHT-01')
    await Promise.all([pat.goto('/'), dana.goto('/')])

    await Promise.all([
      pat.getByRole('button', { name: 'Confirm' }).click(),
      dana.getByRole('button', { name: 'Confirm' }).click(),
    ])

    // Exactly one of the two saw the other confirm first.
    await expect
      .poll(async () => {
        const patSaw = await pat.getByText(/Already confirmed by/).count()
        const danaSaw = await dana.getByText(/Already confirmed by/).count()
        return patSaw + danaSaw
      })
      .toBe(1)
    await expect(dana.getByText(/Already confirmed by Pat/)).toBeVisible()

    await patSteer.assertKnownCases()
    await danaSteer.assertKnownCases()
  } finally {
    await patContext.close()
    await danaContext.close()
  }
})

test('AS-CHT-02 — Cancel dismisses the card and changes nothing (Pat)', async ({ page }) => {
  // spec-work.md:75 (Pat: CR-QA-02 gate)
  void identityCaseOf('pat')
  const handle = await useScenario(page, 'AS-CHT-02')
  await page.goto('/')

  await page.getByRole('navigation', { name: /chats/i }).getByRole('link').first().click()
  await expect(page.getByText('Queue work').first()).toBeVisible()
  await page.getByRole('button', { name: 'Cancel' }).first().click()

  await expect(page.getByRole('button', { name: 'Confirm' })).toHaveCount(0)
  await expect(page.getByText('Queue work')).toHaveCount(0)

  await handle.assertKnownCases()
})

test('AS-CHT-03 — Vic, a Viewer, is not offered Confirm on a "Queue work" card', async ({ page }) => {
  // spec-work.md:77 (Vic: CR-QA-02 gate)
  void identityCaseOf('vic')
  const handle = await useScenario(page, 'AS-CHT-03')
  await page.goto('/')

  await page.getByRole('navigation', { name: /chats/i }).getByRole('link').first().click()
  await expect(page.getByText('Queue work').first()).toBeVisible()
  await expect(page.getByRole('button', { name: 'Confirm' })).toHaveCount(0)

  await handle.assertKnownCases()
})

test('AS-CHT-05 — when no model answers, the thread says Kroker could not answer and why; no card (Pat)', async ({
  page,
}) => {
  // spec-work.md:83 (Pat: CR-QA-02 gate). The index has no model-unreachable
  // case for the message operation; see the report.
  void identityCaseOf('pat')
  const handle = await useScenario(page, 'AS-CHT-05')
  await page.goto('/')

  await page.getByRole('textbox', { name: 'Message' }).fill('Queue the billing retry')
  await page.keyboard.press('Enter')

  await expect(page.getByText(/Kroker could not answer/)).toBeVisible()
  await expect(page.getByText(/the model was unreachable/)).toBeVisible()
  await expect(page.getByText('Queue work')).toHaveCount(0)

  await handle.assertKnownCases()
})
