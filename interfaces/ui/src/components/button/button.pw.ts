import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-button-${profile}`

test('each variant carries its stable class', async ({ page }) => {
  // clause: BUTTON-1
  // clause: BUTTON-5
  await page.goto('/')
  for (const v of ['primary', 'secondary', 'ghost', 'danger', 'pill', 'send']) {
    await expect(page.locator(`${at(v)} .cmp-button`)).toHaveClass(new RegExp(`cmp-button-${v}`))
  }
  await expect(page.locator(`${at('small')} .cmp-button`)).toHaveClass(/cmp-button-sm/)
  await expect(page.locator(`${at('large')} .cmp-button`)).toHaveClass(/cmp-button-lg/)
})

test('send names itself and renders its slot', async ({ page }) => {
  // clause: BUTTON-4
  await page.goto('/')
  const send = page.locator(`${at('send')} .cmp-button`)
  await expect(send).toHaveAttribute('aria-label', 'Send message')
  await expect(send).toHaveText('↑')
})

test('disabled and busy render locked', async ({ page }) => {
  // clause: BUTTON-2
  // clause: BUTTON-6
  await page.goto('/')
  await expect(page.locator(`${at('disabled')} .cmp-button`)).toBeDisabled()
  await expect(page.locator(`${at('busy')} .cmp-button`)).toBeDisabled()
  await expect(page.locator(`${at('busy')} .cmp-button`)).toHaveAttribute('aria-busy', 'true')
})
