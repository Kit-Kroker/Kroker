import { expect, test } from '@playwright/test'
import {
  box,
  expectBox,
  expectColumns,
  expectOrder,
  expectToken,
  expectType,
  FROZEN_TIME,
  openScreen,
} from './harness'

// T1109: the fidelity harness, verified against itself. The helpers are the
// vocabulary every fidelity spec uses, so each one here is shown to pass on
// a correct input and to reject — naming the broken property — on a wrong
// width, order, column, token, type or a hidden element. Fixtures are
// injected with page.evaluate and absolutely positioned, so the expected
// geometry is exact. openScreen must really apply the viewport, the theme
// (dark and light), reduced motion and the frozen clock, for both apps.
// The showcase-headings test is product behaviour (CONSOLE-55); the rest is
// harness self-verification and cites no clause.

const APPS = ['dashboard', 'showcase'] as const

/** Three rows stacked top-to-bottom in DOM order. */
const STACKED = (ids: string[]): string =>
  ids
    .map(
      (id, i) =>
        `<div id="${id}" style="position:absolute; top:${10 + i * 40}px; left:20px; width:80px; height:30px;"></div>`,
    )
    .join('')

/** Two side-by-side columns (100px and 200px) at the same top. */
const COLUMNS =
  '<div id="c-a" style="position:absolute; top:10px; left:0px; width:100px; height:40px;"></div>' +
  '<div id="c-b" style="position:absolute; top:10px; left:100px; width:200px; height:40px;"></div>'

test('box returns the exact geometry of a visible element', async ({ page }) => {
  await openScreen(page, '/')
  await page.evaluate(() => {
    const host = document.createElement('div')
    host.innerHTML =
      '<div id="f-box" style="position:absolute; top:40px; left:60px; width:120px; height:30px;"></div>'
    document.body.appendChild(host)
  })
  const target = page.locator('#f-box')
  expect(await box(target)).toEqual({ x: 60, y: 40, width: 120, height: 30 })
})

test('box rejects when the element is hidden', async ({ page }) => {
  await openScreen(page, '/')
  await page.evaluate(() => {
    const host = document.createElement('div')
    host.innerHTML = '<div id="f-hidden" style="display:none">gone</div>'
    document.body.appendChild(host)
  })
  const error = await box(page.locator('#f-hidden')).catch((e: Error) => e)
  expect(error).toBeInstanceOf(Error)
  expect((error as Error).message).toMatch(/visible/i)
})

test('expectBox passes on the exact box and rejects a wrong width, naming it', async ({ page }) => {
  await openScreen(page, '/')
  await page.evaluate(() => {
    const host = document.createElement('div')
    host.innerHTML =
      '<div id="f-eb" style="position:absolute; top:40px; left:60px; width:120px; height:30px;"></div>'
    document.body.appendChild(host)
  })
  const target = page.locator('#f-eb')
  await expectBox(target, { x: 60, y: 40, width: 120, height: 30 })
  // The tolerance is ±1px inclusive: 121 off a 120px box is accepted.
  await expectBox(target, { width: 121 })

  // 123 is clearly outside the tolerance and must name the property.
  const error = await expectBox(target, { width: 123 }).catch((e: Error) => e)
  expect(error).toBeInstanceOf(Error)
  expect((error as Error).message).toMatch(/width/)
  expect((error as Error).message).toContain('123')
  expect((error as Error).message).toContain('120')
})

test('expectOrder passes in document and visual order, and rejects either one', async ({
  page,
}) => {
  await openScreen(page, '/')
  // DOM order a, b, c stacked top to bottom: document and visual agree.
  await page.evaluate(
    (html) => {
      const host = document.createElement('div')
      host.innerHTML = html
      document.body.appendChild(host)
    },
    STACKED(['o-a', 'o-b', 'o-c']),
  )
  const a = page.locator('#o-a')
  const b = page.locator('#o-b')
  const c = page.locator('#o-c')
  await expectOrder([a, b, c])

  // Visual order broken: b asked before a.
  const visual = await expectOrder([b, a, c]).catch((e: Error) => e)
  expect(visual).toBeInstanceOf(Error)
  expect((visual as Error).message).toMatch(/order/i)

  // Document order broken: the DOM holds c, a, b while the visual stack is
  // a, b, c — only a helper that checks BOTH orders can tell.
  await page.evaluate(
    (html) => {
      const host = document.createElement('div')
      host.innerHTML = html
      document.body.appendChild(host)
    },
    STACKED(['d-c', 'd-a', 'd-b']),
  )
  const documentOrder = await expectOrder([
    page.locator('#d-a'),
    page.locator('#d-b'),
    page.locator('#d-c'),
  ]).catch((e: Error) => e)
  expect(documentOrder).toBeInstanceOf(Error)
  expect((documentOrder as Error).message).toMatch(/order/i)
})

test('expectColumns passes side by side and rejects a wrong width or a stack', async ({ page }) => {
  await openScreen(page, '/')
  await page.evaluate((html) => {
    const host = document.createElement('div')
    host.innerHTML = html
    document.body.appendChild(host)
  }, COLUMNS)
  const a = page.locator('#c-a')
  const b = page.locator('#c-b')
  await expectColumns([a, b], [100, 200])
  // ±1px inclusive: 199 off a 200px column is accepted.
  await expectColumns([a, b], [100, 199])

  // 197 is clearly outside the tolerance.
  const wrongWidth = await expectColumns([a, b], [100, 197]).catch((e: Error) => e)
  expect(wrongWidth).toBeInstanceOf(Error)
  expect((wrongWidth as Error).message).toMatch(/width/)
  expect((wrongWidth as Error).message).toContain('197')
  expect((wrongWidth as Error).message).toContain('200')

  // A stacked element is not a column beside the first one.
  await page.evaluate(() => {
    const host = document.createElement('div')
    host.innerHTML =
      '<div id="c-stack" style="position:absolute; top:100px; left:0px; width:100px; height:40px;"></div>'
    document.body.appendChild(host)
  })
  const stacked = await expectColumns([a, page.locator('#c-stack')], [100, 100]).catch(
    (e: Error) => e,
  )
  expect(stacked).toBeInstanceOf(Error)
})

test('expectToken passes on the right token and rejects a wrong one', async ({ page }) => {
  await openScreen(page, '/')
  await page.evaluate(() => {
    const host = document.createElement('div')
    host.innerHTML =
      '<div id="f-tok" style="color: var(--ink-primary); position:absolute; top:0; left:0;">x</div>'
    document.body.appendChild(host)
  })
  const target = page.locator('#f-tok')
  await expectToken(target, 'color', '--ink-primary')

  const wrong = await expectToken(target, 'color', '--ink-muted').catch((e: Error) => e)
  expect(wrong).toBeInstanceOf(Error)
  expect((wrong as Error).message).toMatch(/--ink-muted/)
})

test('expectType passes on the exact type and rejects size, weight and family', async ({
  page,
}) => {
  await openScreen(page, '/')
  await page.evaluate(() => {
    const host = document.createElement('div')
    host.innerHTML =
      '<div id="f-type" style="font: 600 13px var(--font-sans); position:absolute; top:0; left:0;">x</div>'
    document.body.appendChild(host)
  })
  const target = page.locator('#f-type')
  await expectType(target, { size: 13, weight: 600, family: 'sans' })

  const size = await expectType(target, { size: 14 }).catch((e: Error) => e)
  expect(size).toBeInstanceOf(Error)
  expect((size as Error).message).toMatch(/size/)

  const weight = await expectType(target, { weight: 400 }).catch((e: Error) => e)
  expect(weight).toBeInstanceOf(Error)
  expect((weight as Error).message).toMatch(/weight/)

  const family = await expectType(target, { family: 'mono' }).catch((e: Error) => e)
  expect(family).toBeInstanceOf(Error)
  expect((family as Error).message).toMatch(/family/)
})

test('openScreen applies viewport, reduced motion and the frozen clock in both apps', async ({
  page,
}) => {
  for (const app of APPS) {
    await openScreen(page, '/', { app })
    expect(page.viewportSize(), `${app} viewport`).toEqual({ width: 1920, height: 1080 })
    const reduced = await page.evaluate(
      () => window.matchMedia('(prefers-reduced-motion: reduce)').matches,
    )
    expect(reduced, `${app} reduced motion`).toBe(true)
    const before = await page.evaluate(() => Date.now())
    expect(before, `${app} frozen clock`).toBe(FROZEN_TIME.getTime())
    await page.waitForTimeout(60)
    expect(await page.evaluate(() => Date.now()), `${app} clock must stay frozen`).toBe(
      FROZEN_TIME.getTime(),
    )
  }
})

test('openScreen applies the dark and light themes in both apps', async ({ page }) => {
  for (const app of APPS) {
    await openScreen(page, '/', { app })
    const dark = await page.evaluate(() => document.documentElement.getAttribute('data-theme'))
    expect(dark, `${app} dark theme must leave data-theme absent`).toBeNull()

    await openScreen(page, '/', { app, theme: 'light' })
    const light = await page.evaluate(() => document.documentElement.getAttribute('data-theme'))
    expect(light, `${app} light theme`).toBe('light')
  }
})

test('showcase section headings use the IBM Plex Sans stack', async ({ page }) => {
  // clause: CONSOLE-55
  await openScreen(page, '/', { app: 'showcase' })
  const nonSans = await page.evaluate(() => {
    const headings = Array.from(document.querySelectorAll('h1, h2, h3'))
    if (headings.length === 0) return ['no section headings found on the showcase']
    return headings
      .filter((h) => !getComputedStyle(h).fontFamily.includes('IBM Plex Sans'))
      .map((h) => `${h.tagName}.${h.className}: ${getComputedStyle(h).fontFamily}`)
  })
  expect(nonSans, 'headings not set in the IBM Plex Sans stack').toEqual([])
})
