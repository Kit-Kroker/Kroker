import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-toasts-${profile}`

test('renders every supplied toast in order', async ({ page }) => {
  // clause: TOASTS-1
  await page.goto('/')
  const toasts = page.locator(`${at('multiple')} [data-testid="toast"]`)
  await expect(toasts).toHaveCount(3)
  await expect(toasts.nth(0)).toHaveText('Run started — feature-123')
  await expect(toasts.nth(1)).toHaveText('Clarification resolved')
  await expect(toasts.nth(2)).toHaveText('Title required')
})

test('empty toasts list renders nothing at all', async ({ page }) => {
  // clause: TOASTS-1.1
  await page.goto('/')
  const toasts = page.locator(`${at('empty')} [data-testid="toast"]`)
  await expect(toasts).toHaveCount(0)
})

test('toasts resolve the v14 colours and live-region roles', async ({ page }) => {
  // clause: TOASTS-3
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
  // default kinds and kind-less toasts: inverse ink on primary ink
  await probe(
    `${at('multiple')} [data-testid="toast"].cmp-toast-running`,
    'background-color',
    'var(--ink-primary)',
  )
  await probe(
    `${at('multiple')} [data-testid="toast"].cmp-toast-running`,
    'color',
    'var(--ink-inverse)',
  )
  // failed: failed ground, inverse text
  await probe(
    `${at('multiple')} [data-testid="toast"].cmp-toast-failed`,
    'background-color',
    'var(--status-failed)',
  )
  await probe(
    `${at('multiple')} [data-testid="toast"].cmp-toast-failed`,
    'color',
    'var(--ink-inverse)',
  )
  // live-region roles: failed alerts, the rest report
  await expect(
    page.locator(`${at('multiple')} [data-testid="toast"].cmp-toast-failed`),
  ).toHaveAttribute('role', 'alert')
  await expect(
    page.locator(`${at('multiple')} [data-testid="toast"].cmp-toast-running`),
  ).toHaveAttribute('role', 'status')
  // no left accent border in v14
  await probe(
    `${at('multiple')} [data-testid="toast"].cmp-toast-running`,
    'border-left-width',
    '0px',
  )
})
