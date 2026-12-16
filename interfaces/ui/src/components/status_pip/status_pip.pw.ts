import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-status_pip-${profile}`

test('each state carries its stable class', async ({ page }) => {
  // clause: STATUS_PIP-1
  await page.goto('/')
  for (const kind of [
    'running',
    'blocked',
    'failed',
    'done',
    'pending',
    'quarantined',
    'queued',
    'waiting',
    'completed',
    'rejected',
  ]) {
    await expect(page.locator(`${at(kind)} .cmp-status-pip`)).toHaveClass(
      new RegExp(`cmp-status-pip-${kind}`),
    )
  }
})

test('only running and blocked pulse when active', async ({ page }) => {
  // clause: STATUS_PIP-2
  await page.goto('/')
  const animated = async (sel: string) =>
    page.locator(sel).evaluate((el) => getComputedStyle(el).animationName)
  expect(await animated(`${at('running')} .cmp-status-pip`)).not.toBe('none')
  expect(await animated(`${at('blocked')} .cmp-status-pip`)).not.toBe('none')
  expect(await animated(`${at('failed')} .cmp-status-pip`)).toBe('none')
  expect(await animated(`${at('done')} .cmp-status-pip`)).toBe('none')
})

test('pending and quarantined render as rings', async ({ page }) => {
  // clause: STATUS_PIP-3
  await page.goto('/')
  for (const kind of ['pending', 'quarantined']) {
    const ring = await page
      .locator(`${at(kind)} .cmp-status-pip`)
      .evaluate((el) => getComputedStyle(el).boxShadow)
    expect(ring).not.toBe('none')
  }
  const filled = await page
    .locator(`${at('done')} .cmp-status-pip`)
    .evaluate((el) => getComputedStyle(el).boxShadow)
  expect(filled).toBe('none')
})

test('queued renders hollow with a running ring', async ({ page }) => {
  // clause: STATUS_PIP-5
  await page.goto('/')
  const pip = page.locator(`${at('queued')} .cmp-status-pip`)
  const shadow = await pip.evaluate((el) => getComputedStyle(el).boxShadow)
  const wanted = await pip.evaluate((el) => {
    const probe = document.createElement('div')
    probe.style.boxShadow = 'inset 0 0 0 1.5px var(--status-running)'
    el.appendChild(probe)
    const value = getComputedStyle(probe).boxShadow
    probe.remove()
    return value
  })
  expect(shadow, 'queued must render the 1.5px inset ring in --status-running').toBe(wanted)
})

test('filled kinds ride the status tokens', async ({ page }) => {
  // clause: STATUS_PIP-4
  await page.goto('/')
  const cases: Array<[string, string]> = [
    ['waiting', '--status-waiting'],
    ['blocked', '--status-waiting'],
    ['running', '--status-running'],
    ['failed', '--status-failed'],
    ['rejected', '--status-failed'],
    ['done', '--status-done'],
    ['completed', '--status-done'],
  ]
  for (const [kind, token] of cases) {
    const pip = page.locator(`${at(kind)} .cmp-status-pip`)
    const got = await pip.evaluate((el) => getComputedStyle(el).backgroundColor)
    const wanted = await pip.evaluate((el, token) => {
      const probe = document.createElement('div')
      probe.style.backgroundColor = `var(${token})`
      el.appendChild(probe)
      const value = getComputedStyle(probe).backgroundColor
      probe.remove()
      return value
    }, token)
    expect(got, `${kind} background must resolve ${token}`).toBe(wanted)
  }
})
