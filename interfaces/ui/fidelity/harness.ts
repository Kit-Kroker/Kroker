import type { Locator, Page } from '@playwright/test'
import type { Scenario } from './fixtures'

// The vocabulary of the fidelity specs (tasks-fe.md "Format"): a spec opens a
// screen in a fixed state, then asserts structure, order, geometry (within
// 1 px of a value cited from S or P), style and type. Colours are compared with
// the resolved token, never with a literal.

export const FROZEN_TIME = new Date('2026-01-15T12:00:00Z')

const APP_URL = {
  dashboard: 'http://localhost:4175',
  showcase: 'http://localhost:4173',
}
const FAMILY = { sans: 'IBM Plex Sans', mono: 'IBM Plex Mono' }
const TOLERANCE = 1

export interface OpenOptions {
  app?: keyof typeof APP_URL
  width?: number
  height?: number
  theme?: 'dark' | 'light'
  /** navigator.platform override (the rules sweep's mod labels). */
  platform?: string
  /** 'load' for a state that holds a read open (a loading line). */
  waitUntil?: 'load' | 'networkidle'
  /** Response overrides for the console (fixtures/). */
  scenario?: Scenario
}

export async function openScreen(page: Page, path: string, options: OpenOptions = {}) {
  const { app = 'dashboard', width = 1920, height = 1080, theme = 'dark', scenario = {} } = options
  await page.setViewportSize({ width, height })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.clock.setFixedTime(FROZEN_TIME)
  // Init scripts add up on a reused page; the latest one wins.
  await page.addInitScript((value) => {
    ;(window as { __krokerScenario?: unknown }).__krokerScenario = value
  }, scenario)
  if (options.platform) {
    await page.addInitScript((value) => {
      Object.defineProperty(navigator, 'platform', { get: () => value })
      // The app asks userAgentData first where the browser has it.
      Object.defineProperty(navigator, 'userAgentData', { get: () => ({ platform: value }) })
    }, options.platform)
  }
  await page.goto(new URL(path, APP_URL[app]).href, {
    waitUntil: options.waitUntil ?? 'networkidle',
  })
  // Set last: the console applies the stored preference once it has loaded.
  await page.evaluate(async (name) => {
    await document.fonts.ready
    if (name === 'light') document.documentElement.dataset.theme = 'light'
    else delete document.documentElement.dataset.theme
  }, theme)
}

export interface Box {
  x: number
  y: number
  width: number
  height: number
}

export async function box(target: Locator): Promise<Box> {
  await target.waitFor({ state: 'visible', timeout: 2000 }).catch(() => undefined)
  const found = (await target.isVisible()) ? await target.boundingBox() : null
  if (!found) throw new Error(`${target} is not visible, so it has no box`)
  return found
}

function near(name: string, property: string, wanted: number, got: number) {
  if (Math.abs(wanted - got) > TOLERANCE) {
    throw new Error(`${name}: ${property} wanted ${wanted}px, got ${got}px`)
  }
}

export async function expectBox(target: Locator, wanted: Partial<Box>) {
  const got = await box(target)
  for (const [property, value] of Object.entries(wanted)) {
    near(String(target), property, value, got[property as keyof Box])
  }
}

/** Each target follows the one before it in the document and on screen. */
export async function expectOrder(targets: Locator[]) {
  for (let i = 1; i < targets.length; i++) {
    const [first, second] = [targets[i - 1], targets[i]]
    const [a, b] = [await box(first), await box(second)]
    const follows = await first.evaluate(
      (node, other) =>
        Boolean(node.compareDocumentPosition(other as Node) & Node.DOCUMENT_POSITION_FOLLOWING),
      await second.elementHandle(),
    )
    if (!follows) throw new Error(`document order: ${second} must come after ${first}`)
    const below = b.y > a.y + TOLERANCE
    const rightOf = Math.abs(b.y - a.y) <= TOLERANCE && b.x > a.x
    if (!below && !rightOf) throw new Error(`visual order: ${second} must come after ${first}`)
  }
}

/** The targets sit side by side, left to right, with the wanted widths. */
export async function expectColumns(targets: Locator[], widths: number[]) {
  if (targets.length !== widths.length) {
    throw new Error(`expectColumns: ${targets.length} targets but ${widths.length} widths`)
  }
  let previous: Box | undefined
  for (const [i, target] of targets.entries()) {
    const got = await box(target)
    near(String(target), 'width', widths[i], got.width)
    if (previous) {
      const sharesRow = got.y < previous.y + previous.height && previous.y < got.y + got.height
      if (!sharesRow || got.x < previous.x + previous.width - TOLERANCE) {
        throw new Error(`columns: ${target} is not beside and to the right of the one before`)
      }
    }
    previous = got
  }
}

/** The computed property equals what `var(token)` computes to in this theme. */
export async function expectToken(target: Locator, property: string, token: string) {
  const result = await target.evaluate(
    (node, { property, token }) => {
      if (!getComputedStyle(node).getPropertyValue(token).trim()) return null
      const probe = document.createElement('div')
      probe.style.setProperty(property, `var(${token})`)
      ;(node.parentElement ?? document.body).appendChild(probe)
      const wanted = getComputedStyle(probe).getPropertyValue(property)
      probe.remove()
      return { wanted, got: getComputedStyle(node).getPropertyValue(property) }
    },
    { property, token },
  )
  if (!result) throw new Error(`${target}: token ${token} is not declared`)
  if (result.wanted !== result.got) {
    throw new Error(`${target}: ${property} wanted ${token} (${result.wanted}), got ${result.got}`)
  }
}

export async function expectType(
  target: Locator,
  wanted: { size?: number; weight?: number; family?: keyof typeof FAMILY },
) {
  const got = await target.evaluate((node) => {
    const style = getComputedStyle(node)
    return {
      size: parseFloat(style.fontSize),
      weight: Number(style.fontWeight),
      family: style.fontFamily,
    }
  })
  const fail = (property: string, want: unknown, have: unknown) => {
    throw new Error(`${target}: font ${property} wanted ${want}, got ${have}`)
  }
  if (wanted.size !== undefined && wanted.size !== got.size) fail('size', wanted.size, got.size)
  if (wanted.weight !== undefined && wanted.weight !== got.weight) {
    fail('weight', wanted.weight, got.weight)
  }
  // The first family of the stack is the one that renders.
  if (wanted.family && !got.family.split(',')[0].includes(FAMILY[wanted.family])) {
    fail('family', FAMILY[wanted.family], got.family)
  }
}
