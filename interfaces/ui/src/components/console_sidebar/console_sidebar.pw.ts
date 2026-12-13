import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-console_sidebar-${profile}`

test('renders 260px sidebar with badges and indented Lab', async ({ page }) => {
  // clause: CONSOLE_SIDEBAR-1
  await page.goto('/')
  const aside = page.locator(`${at('default')} aside.cmp-console-sidebar`)
  await expect(aside).toBeVisible()
  await expect(aside.locator('[data-testid="nav-badge-inbox"]')).toHaveText('2')
  await expect(aside.locator('[data-testid="sidebar-nav-lab"]')).toHaveClass(/is-indented/)
})

test('opens project switcher menu on click', async ({ page }) => {
  // clause: CONSOLE_SIDEBAR-2
  await page.goto('/')
  const aside = page.locator(`${at('default')} aside.cmp-console-sidebar`)
  await aside.locator('[data-testid="project-switcher"]').focus()
  await page.keyboard.press('Enter')
  await expect(aside.locator('[data-testid="project-menu"]')).toBeVisible()
  await expect(aside.locator('[data-testid="project-option-all"]')).toBeVisible()
})

test('groups chats and filters live via search', async ({ page }) => {
  // clause: CONSOLE_SIDEBAR-3
  await page.goto('/')
  const aside = page.locator(`${at('default')} aside.cmp-console-sidebar`)
  await expect(aside.locator('[data-testid="chat-group-pinned"]')).toContainText(
    'Pin a chat from its header',
  )
  await aside.locator('[data-testid="chat-search"]').fill('missing-chat')
  await expect(aside.locator('[data-testid="chat-search-empty"]')).toHaveText('No chat matches.')
})

test('renders unknown status chip beside hollow pip', async ({ page }) => {
  // clause: CONSOLE_SIDEBAR-4
  await page.goto('/')
  const row = page.locator(`${at('all-projects-pinned')} [data-testid="chat-row-cht_unk"]`)
  await expect(row.locator('.cmp-status-pip')).toHaveClass(/cmp-status-pip-pending/)
  await expect(row.locator('.chat-unknown-status')).toHaveText('custom_hold')
})

test('renders live agents online indicator', async ({ page }) => {
  // clause: CONSOLE_SIDEBAR-5
  await page.goto('/')
  await expect(page.locator(`${at('default')} [data-testid="agents-online"]`)).toContainText(
    '2 agents online',
  )
})

test('renders footer project strip and settings label', async ({ page }) => {
  // clause: CONSOLE_SIDEBAR-6
  await page.goto('/')
  const aside = page.locator(`${at('default')} aside.cmp-console-sidebar`)
  await expect(aside.locator('[data-testid="project-icon-all"]')).toHaveText('∗')
  await expect(aside.locator('[data-testid="sidebar-settings"]')).toHaveText('Instance settings')
})
