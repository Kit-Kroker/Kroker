import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-page_header-${profile}`

test('the title renders as the page h1', async ({ page }) => {
  // clause: PAGE_HEADER-1
  await page.goto('/')
  await expect(page.locator(`${at('title-only')} h1.title`)).toHaveText('Inbox')
})

test('the subtitle renders beneath the title', async ({ page }) => {
  // clause: PAGE_HEADER-2
  await page.goto('/')
  await expect(page.locator(`${at('with-subtitle')} .subtitle`)).toHaveText(
    'Decisions that wait for a human.',
  )
})

test('actions render in the title row', async ({ page }) => {
  // clause: PAGE_HEADER-3
  await page.goto('/')
  await expect(page.locator(`${at('with-actions')} .actions`)).toHaveText('header actions')
})
