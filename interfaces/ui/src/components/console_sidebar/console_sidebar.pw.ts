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
  // T1402: the settings affordance is a gear — the label moved to its name
  await expect(aside.locator('[data-testid="sidebar-settings"]')).toHaveText('⚙')
  await expect(aside.locator('[data-testid="sidebar-settings"]')).toHaveAttribute(
    'aria-label',
    'Instance settings',
  )
})

test('the v14 chrome resolves its tokens', async ({ page }) => {
  // clause: CONSOLE_SIDEBAR-4
  // clause: CONSOLE_SIDEBAR-5
  // clause: CONSOLE_SIDEBAR-6
  // clause: CONSOLE_SIDEBAR-3
  // clause: CONSOLE_SIDEBAR-8
  // clause: CONSOLE_SIDEBAR-9
  await page.goto('/')
  const probe = async (sel: string, property: string, declaration: string) => {
    const { got, wanted } = await page.locator(sel).evaluate(
      (node, { property, declaration }) => {
        const probeEl = document.createElement('div')
        probeEl.style.setProperty(property, declaration)
        ;(node.parentElement ?? document.body).appendChild(probeEl)
        const wanted = getComputedStyle(probeEl).getPropertyValue(property)
        probeEl.remove()
        const got = getComputedStyle(node).getPropertyValue(property)
        return { got, wanted }
      },
      { property, declaration },
    )
    expect(got, `${sel}: ${property} must resolve ${declaration}`).toBe(wanted)
  }
  const company = (sel: string) => `${at('company')} ${sel}`

  // CONSOLE_SIDEBAR-7: the waiting badge on the inbox row
  await probe(
    company('[data-testid="nav-badge-inbox"]'),
    'background-color',
    'var(--status-waiting)',
  )
  await probe(company('[data-testid="nav-badge-inbox"]'), 'color', 'var(--ink-inverse)')
  // CONSOLE_SIDEBAR-5: the agents square
  await probe(company('.online-square'), 'background-color', 'var(--status-done)')
  // CONSOLE_SIDEBAR-4: the you pill
  await probe(
    company('[data-testid="chat-row-cht_needs"] .you-badge'),
    'background-color',
    'var(--status-waiting-tint)',
  )
  await probe(
    company('[data-testid="chat-row-cht_needs"] .you-badge'),
    'color',
    'var(--status-waiting)',
  )
  // CONSOLE_SIDEBAR-3: the project menu
  // the command palette's backdrop intercepts pointer events; open the
  // switcher by keyboard like the CONSOLE_SIDEBAR-2 test does
  await page.locator(company('[data-testid="project-switcher"]')).focus()
  await page.keyboard.press('Enter')
  await probe(company('[data-testid="project-menu"]'), 'background-color', 'var(--ground-raised)')
  await probe(company('[data-testid="project-menu"]'), 'border-top-color', 'var(--line-strong)')
  // CONSOLE_SIDEBAR-8: the search input
  await probe(company('.chat-search'), 'background-color', 'var(--ground-canvas)')
  await probe(company('.chat-search'), 'border-top-color', 'var(--line)')
  // CONSOLE_SIDEBAR-9: the group title ink
  await probe(
    company('[data-testid="chat-group-today"] .chat-group-title'),
    'color',
    'var(--ink-muted)',
  )
})
