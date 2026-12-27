import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-principal_avatar-${profile}`

test('person mark is circular with initials', async ({ page }) => {
  // clause: PRINCIPAL_AVATAR-1
  await page.goto('/')
  const mark = page.locator(`${at('person')} .mark`)
  await expect(mark).toHaveText('AM')
  const radius = await mark.evaluate((el) =>
    Number.parseFloat(getComputedStyle(el).borderTopLeftRadius),
  )
  expect(radius, 'person mark is round').toBeGreaterThan(0)
})

test('kroker mark is a filled square', async ({ page }) => {
  // clause: PRINCIPAL_AVATAR-2
  await page.goto('/')
  const root = page.locator(`${at('kroker')} .cmp-principal-avatar`)
  await expect(root).toHaveClass(/cmp-principal-avatar-kroker/)
  const bg = await root.locator('.mark').evaluate((el) => getComputedStyle(el).backgroundColor)
  expect(bg).not.toBe('')
  expect(bg.endsWith(', 0)')).toBe(false)
})

test('agent mark has a dashed border and attribution', async ({ page }) => {
  // clause: PRINCIPAL_AVATAR-3
  await page.goto('/')
  const root = page.locator(`${at('agent-project')} .cmp-principal-avatar`)
  await expect(root).toHaveClass(/cmp-principal-avatar-agent/)
  await expect(root.locator('.mark')).toHaveText('BU')
  const borderStyle = await root
    .locator('.mark')
    .evaluate((el) => getComputedStyle(el).borderTopStyle)
  expect(borderStyle).toBe('dashed')
  await expect(root.locator('.chip')).toHaveText('agent')
  await expect(root.locator('.behalf')).toContainText('on behalf of Billing')
})

test('unknown kind shows raw kind chip', async ({ page }) => {
  // clause: PRINCIPAL_AVATAR-4
  await page.goto('/')
  const root = page.locator(`${at('unknown')} .cmp-principal-avatar`)
  await expect(root).toHaveClass(/cmp-principal-avatar-unknown/)
  await expect(root.locator('.chip')).toHaveText('service_account')
})
