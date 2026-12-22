import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-modal-${profile}`

test('the inline modal renders backdrop, labelled dialog and body', async ({ page }) => {
  // clause: MODAL-2
  // clause: MODAL-4
  await page.goto('/')
  const root = page.locator(`${at('default')} [data-testid="modal-backdrop"]`)
  await expect(root).toHaveClass(/cmp-modal/)
  const dialog = root.locator('[role="dialog"]')
  await expect(dialog).toHaveClass(/cmp-modal-md/)
  const labelledby = await dialog.getAttribute('aria-labelledby')
  expect(labelledby).toBeTruthy()
  await expect(page.locator(`${at('default')} #${labelledby}`)).toHaveText('Abort the run')
  await expect(page.locator(`${at('default')} .body`)).toContainText(
    'The run stops at the next gate.',
  )
})

test('the footer slot renders beneath the body', async ({ page }) => {
  // clause: MODAL-4
  await page.goto('/')
  const footer = page.locator(`${at('with-footer')} .footer`)
  await expect(footer).toHaveText('footer actions')
  const ground = await footer.evaluate((el) => {
    const got = getComputedStyle(el).backgroundColor
    const probe = document.createElement('div')
    probe.style.cssText = 'background-color: var(--ground-shell)'
    el.appendChild(probe)
    const wanted = getComputedStyle(probe).backgroundColor
    probe.remove()
    return { got, wanted }
  })
  expect(ground.got, 'the footer sits on --ground-shell').toBe(ground.wanted)
})

test('sizes carry their stable classes', async ({ page }) => {
  // clause: MODAL-2
  await page.goto('/')
  await expect(page.locator(`${at('large')} [role="dialog"]`)).toHaveClass(/cmp-modal-lg/)
})

test('the header carries the title and a named close button', async ({ page }) => {
  // clause: MODAL-3
  await page.goto('/')
  const root = page.locator(`${at('default')}`)
  await expect(root.locator('.title')).toHaveText('Abort the run')
  await expect(root.locator('[aria-label="Close"]')).toHaveCount(1)
})
