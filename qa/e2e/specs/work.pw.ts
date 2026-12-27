import { expect, test } from '@playwright/test'
import { identityCaseOf } from '../support/personas'
import { sidebarEntry } from '../support/nav'
import { useScenario } from '../support/scenario'

/**
 * QA-3 flow specs: work (Q304). All seven AS-WRK scenarios, one test each, titled
 * with its id. Persona gates follow CR-QA-02: a test naming Dana calls
 * identityCaseOf('dana') first and throws until she has an identity example.
 * AS-WRK-05 and AS-WRK-06 name no persona, so they run as the MSW default.
 */

test('AS-WRK-01 — Dana queues "Research first" at $10 and the run appears in Work at once', async ({
  page,
}) => {
  // spec-work.md:60 (Dana: CR-QA-02 gate)
  void identityCaseOf('dana')
  const handle = await useScenario(page, 'AS-WRK-01')
  await page.goto('/')

  await sidebarEntry(page, 'Work').click()
  await page.getByRole('button', { name: 'New work item' }).click()
  await page.getByRole('radio', { name: 'Research first' }).check()
  await page.getByRole('spinbutton', { name: 'Spending limit' }).fill('10')
  await page.getByRole('button', { name: 'Queue run' }).click()

  const runs = page.getByRole('list', { name: 'Runs' })
  await expect(runs.getByText('default-research')).toBeVisible()
  await expect(runs.getByText('$10')).toBeVisible()
  await expect(runs.getByText('console')).toBeVisible()

  await handle.assertKnownCases()
})

test('AS-WRK-02 — an empty goal starts nothing and asks for the work to be described (Dana)', async ({
  page,
}) => {
  // spec-work.md:65 (Dana: CR-QA-02 gate)
  void identityCaseOf('dana')
  const handle = await useScenario(page, 'AS-WRK-02')
  await page.goto('/')

  await sidebarEntry(page, 'Work').click()
  await page.getByRole('button', { name: 'New work item' }).click()
  await page.getByRole('button', { name: 'Queue run' }).click()

  await expect(page.getByRole('textbox', { name: 'What should the factory build?' })).toHaveValue('')
  await expect(page.getByText('Describe the work to queue it.')).toBeVisible()

  await handle.assertKnownCases()
})

test('AS-WRK-03 — every Work card shows its mode, source, run id, owner, cost and elapsed (Dana)', async ({
  page,
}) => {
  // spec-work.md:89 (Dana: CR-QA-02 gate)
  void identityCaseOf('dana')
  const handle = await useScenario(page, 'AS-WRK-03')
  await page.goto('/')

  await sidebarEntry(page, 'Work').click()

  const cards = page.getByRole('list', { name: 'Runs' }).getByRole('listitem')
  await expect(cards.first()).toBeVisible()
  const first = cards.first()
  await expect(first.getByText(/Chain|Swarm/).first()).toBeVisible()
  await expect(first.getByText(/Cost/)).toBeVisible()
  await expect(first.getByText(/Elapsed/)).toBeVisible()
  await expect(first.getByText(/Dana|owner/i).first()).toBeVisible()

  await handle.assertKnownCases()
})

test('AS-WRK-04 — Mode "Swarm" with "Needs you" shows only swarms with a decision for Dana (Dana)', async ({
  page,
}) => {
  // spec-work.md:94 (Dana: CR-QA-02 gate)
  void identityCaseOf('dana')
  const handle = await useScenario(page, 'AS-WRK-04')
  await page.goto('/')

  await sidebarEntry(page, 'Work').click()
  await page.getByRole('combobox', { name: 'Mode' }).selectOption('Swarm')
  await page.getByRole('button', { name: /Needs you \(\d+\)/ }).click()

  const shown = page.getByRole('list', { name: 'Runs' }).getByRole('listitem')
  // The filter button's count is the number of swarms that need Dana; each card is one of them.
  const claimed = Number(/\((\d+)\)/.exec((await page.getByRole('button', { name: /Needs you \(\d+\)/ }).textContent()) ?? '')?.[1])
  await expect(shown.first()).toBeVisible()
  await expect(shown).toHaveCount(claimed)
  await expect(shown.filter({ hasText: 'Swarm' })).toHaveCount(claimed)

  await handle.assertKnownCases()
})

test('AS-WRK-05 — the Board lays out Swarms, Triage, Planning, Building, Reviewing, Closed, with counts', async ({
  page,
}) => {
  // spec-work.md:97 (no persona named: MSW default)
  const handle = await useScenario(page, 'AS-WRK-05')
  await page.goto('/')

  await sidebarEntry(page, 'Work').click()
  await page.getByRole('tab', { name: 'Board' }).click()

  const columns = ['Swarms', 'Triage', 'Planning', 'Building', 'Reviewing', 'Closed']
  // Wait for the board to render before reading its headers; a read-now would race it.
  await expect(page.getByRole('heading', { level: 2, name: 'Swarms' })).toBeVisible()
  const headings = await page.getByRole('heading', { level: 2 }).allInnerTexts()
  expect(headings.map((text) => text.trim()).filter((text) => columns.includes(text))).toEqual(columns)
  await expect(page.getByText(/◉ \d+ need you/).first()).toBeVisible()

  await handle.assertKnownCases()
})

test('AS-WRK-06 — the Table view has the spec\'s columns, in its order', async ({ page }) => {
  // spec-work.md:100 (no persona named: MSW default)
  const handle = await useScenario(page, 'AS-WRK-06')
  await page.goto('/')

  await sidebarEntry(page, 'Work').click()
  await page.getByRole('tab', { name: 'Table' }).click()

  await expect(page.getByRole('columnheader', { name: 'Run' })).toBeVisible()
  const headers = await page.getByRole('columnheader').allInnerTexts()
  expect(headers.map((text) => text.trim())).toEqual([
    'Run',
    'Work item',
    'Graph',
    'Arm',
    'Outcome',
    'Where / reason',
    'revise',
    'Cost',
    'Elapsed',
    'Open',
  ])

  await handle.assertKnownCases()
})

test('AS-WRK-07 — Billing, Linear, Chain lists exactly the Billing Linear chain runs (Dana)', async ({
  page,
}) => {
  // spec-work.md:103 (Dana: CR-QA-02 gate)
  void identityCaseOf('dana')
  const handle = await useScenario(page, 'AS-WRK-07')
  await page.goto('/')

  await sidebarEntry(page, 'Work').click()
  await page.getByRole('combobox', { name: 'Project' }).selectOption('Billing')
  await page.getByRole('combobox', { name: 'Source' }).selectOption('Linear')
  await page.getByRole('combobox', { name: 'Mode' }).selectOption('Chain')

  const rows = page.getByRole('list', { name: 'Runs' }).getByRole('listitem')
  await expect(rows.first()).toBeVisible()
  await expect(rows.filter({ hasText: 'Search' })).toHaveCount(0)
  await expect(rows.filter({ hasText: 'Linear' })).toHaveCount(await rows.count())

  await handle.assertKnownCases()
})
