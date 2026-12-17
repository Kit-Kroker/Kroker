import { test, expect } from '@playwright/test'

test('renders every command with label and hint, and filters by label', async ({ page }) => {
  // clause: COMMAND_PALETTE-2
  await page.goto('/')
  const at = '#showcase-command_palette-open'
  const cmds = page.locator(`${at} [data-testid="palette-command"]`)
  await expect(cmds).toHaveCount(4)
  await expect(cmds.first()).toContainText('Review r1 — pending gate')
  await expect(cmds.first()).toContainText('waiting')
  await page.locator(`${at} [data-testid="palette-input"]`).fill('inbox')
  await expect(cmds).toHaveCount(1)
  await expect(cmds.first()).toContainText('Open Inbox')
})

test('keyboard drives the palette: arrows move the highlight and clamp at the ends', async ({
  page,
}) => {
  // clause: COMMAND_PALETTE-4
  await page.goto('/')
  const at = '#showcase-command_palette-open'
  const cmds = page.locator(`${at} [data-testid="palette-command"]`)
  const input = page.locator(`${at} [data-testid="palette-input"]`)
  await expect(cmds.first()).toHaveAttribute('aria-selected', 'true')
  // Clamps at the top: ArrowUp on the first keeps it highlighted.
  await input.press('ArrowUp')
  await expect(cmds.first()).toHaveAttribute('aria-selected', 'true')
  await input.press('ArrowDown')
  await input.press('ArrowDown')
  await expect(cmds.nth(2)).toHaveAttribute('aria-selected', 'true')
})

test('the closed palette renders nothing at all', async ({ page }) => {
  // clause: COMMAND_PALETTE-1
  await page.goto('/')
  const at = '#showcase-command_palette-closed'
  await expect(page.locator(`${at} [data-testid="palette-backdrop"]`)).toHaveCount(0)
  await expect(page.locator(`${at} [data-testid="palette-command"]`)).toHaveCount(0)
})

test('the input shows the search placeholder and its accessible name', async ({ page }) => {
  // clause: COMMAND_PALETTE-7
  await page.goto('/')
  const input = page.locator('#showcase-command_palette-open [data-testid="palette-input"]')
  await expect(input).toHaveAttribute('placeholder', 'Search commands…')
  await expect(input).toHaveAttribute('aria-label', 'Search commands')
})

test('pointing a command with the mouse moves the highlight', async ({ page }) => {
  // clause: COMMAND_PALETTE-8
  await page.goto('/')
  const cmds = page.locator('#showcase-command_palette-open [data-testid="palette-command"]')
  await cmds.nth(1).hover()
  await expect(cmds.nth(1)).toHaveAttribute('aria-selected', 'true')
  await expect(cmds.first()).toHaveAttribute('aria-selected', 'false')
})

test('the shortcut hint renders beside the input in muted ink', async ({ page }) => {
  // clause: COMMAND_PALETTE-9
  await page.goto('/')
  const at = '#showcase-command_palette-open'
  const hint = page.locator(`${at} .shortcut-hint`)
  await expect(hint).toHaveText('Ctrl+K')
  const colour = await hint.evaluate((el) => {
    const probe = document.createElement('span')
    probe.style.color = 'var(--ink-muted)'
    ;(el.parentElement ?? document.body).appendChild(probe)
    const wanted = getComputedStyle(probe).color
    probe.remove()
    return { wanted, got: getComputedStyle(el).color }
  })
  expect(colour.got, 'the hint is muted ink, never a literal').toBe(colour.wanted)
})
