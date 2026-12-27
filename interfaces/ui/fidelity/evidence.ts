// Evidence capture (027 T1111): the v14 prototype and the console, same screen,
// viewport and theme, written as <name>-{p,app,side}.png under
// .workspace/tmp/fidelity/ (-light-{p,app,side} for the light theme).
//
// Developer-run only, never CI: the prototype is not in the repository and
// loads React from unpkg. Its screenshots must never be committed.
import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { mkdir, writeFile } from 'node:fs/promises'
import { dirname, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { chromium, type Browser, type Page } from '@playwright/test'
import smoke from '../playwright.config'
import { SCREENS, type Screen } from './evidence.screens'
import { openScreen } from './harness'

const PROTOTYPE =
  '/home/maksim/work/Kroker/docs/reference/Pipeline management prototype-project (2)/Pipeline Canvas v14.dc.html'
const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '../../..')
const OUT = resolve(ROOT, '.workspace/tmp/fidelity')
const SIZE = { width: 1920, height: 1080 }
const APP = 'http://localhost:4175'
// The prototype renders in a few seconds when unpkg answers.
const LOAD_TIMEOUT = 20_000

type Theme = 'dark' | 'light'

/** `all` is every screen in both themes; one that fails does not stop the rest. */
async function captureAll(): Promise<void> {
  // one console for the whole run
  const stop = await serveConsole()
  const failed: string[] = []
  try {
    for (const name of Object.keys(SCREENS)) {
      for (const theme of ['dark', 'light']) {
        await capture([name, theme]).catch((error: Error) => {
          const line = `${name} ${theme}: ${error.message.split('\n')[0]}`
          console.error(`failed: ${line}`)
          failed.push(line)
        })
      }
    }
  } finally {
    stop()
  }
  const total = Object.keys(SCREENS).length * 2
  console.log(`evidence: ${total - failed.length} of ${total} captured`)
  if (failed.length) throw new Error(failed.join('\n'))
}

function parse(args: string[]) {
  const [name, theme = 'dark'] = args
  const known = Object.keys(SCREENS).join(', ')
  if (!name) throw new Error(`usage: evidence <screen|all> [dark|light]\nscreens: ${known}`)
  if (!Object.keys(SCREENS).includes(name)) {
    throw new Error(`unknown screen '${name}'; screens: ${known}`)
  }
  if (theme !== 'dark' && theme !== 'light') {
    throw new Error(`unknown theme '${theme}'; expected dark or light`)
  }
  return { name, theme: theme as Theme, screen: SCREENS[name] }
}

/** A file that is not the prototype fails here, before anything is written. */
async function loadPrototype(page: Page, file: string) {
  await page.goto(pathToFileURL(file).href)
  await page
    .locator('[data-screen-label]')
    .first()
    .waitFor({ timeout: LOAD_TIMEOUT })
    .catch(() => {
      throw new Error(`the prototype did not load: ${file} (it needs unpkg.com)`)
    })
}

async function shootPrototype(page: Page, screen: Screen, theme: Theme) {
  const button = (name: RegExp) => page.getByRole('button', { name })
  const press = (name: RegExp) => button(name).first().click()
  if (theme === 'light') await press(/^Switch to light theme/)
  for (const step of screen.steps) {
    if ('palette' in step) {
      await page.keyboard.press('Control+k')
      // The palette is last in the document; the screen behind it can hold
      // a button of the same name.
      await button(step.palette).last().click()
    } else await press(step.button)
  }
  await page.locator(`[data-screen-label="${screen.label}"]`).waitFor({ timeout: 5000 })
  await page.evaluate(() => document.fonts.ready)
  return page.screenshot()
}

const answers = () =>
  fetch(APP).then(
    (response) => response.ok,
    () => false,
  )

/** Starts the MSW console as the test tiers do, unless one already answers. */
async function serveConsole(): Promise<() => void> {
  if (await answers()) {
    console.log(`using the console already serving ${APP} (rebuild it if it is stale)`)
    return () => undefined
  }
  const server = [smoke.webServer].flat().find((entry) => entry?.url === APP)!
  const child = spawn(server.command, {
    cwd: resolve(ROOT, 'interfaces/ui'),
    env: { ...process.env, ...server.env },
    shell: true,
    detached: true,
    stdio: ['ignore', 'ignore', 'inherit'],
  })
  // The command is a chain of npm processes: stop the whole group.
  const stop = () => {
    if (child.exitCode === null) process.kill(-child.pid!)
  }
  const deadline = Date.now() + server.timeout!
  while (!(await answers())) {
    if (child.exitCode !== null || Date.now() > deadline) {
      stop()
      throw new Error(`the console did not start on ${APP}`)
    }
    await new Promise((done) => setTimeout(done, 500))
  }
  return stop
}

async function sideBySide(browser: Browser, shots: Buffer[]) {
  const page = await browser.newPage({ viewport: { width: SIZE.width * 2, height: SIZE.height } })
  const images = shots.map(
    (shot) => `<img width="${SIZE.width}" src="data:image/png;base64,${shot.toString('base64')}">`,
  )
  await page.setContent(`<body style="margin:0;display:flex">${images.join('')}</body>`)
  return page.screenshot()
}

async function capture(args: string[]) {
  const { name, theme, screen } = parse(args)
  const file = process.env.KROKER_V14_PROTOTYPE ?? PROTOTYPE
  if (!existsSync(file)) {
    throw new Error(`prototype not found: ${file} (set KROKER_V14_PROTOTYPE)`)
  }
  const browser = await chromium.launch()
  let stop = () => {}
  try {
    const prototype = await browser.newPage({ viewport: SIZE })
    prototype.setDefaultTimeout(5000)
    await loadPrototype(prototype, file)
    // A screen the prototype cannot be clicked to still gets its console shot.
    let missed: Error | undefined
    const p = await shootPrototype(prototype, screen, theme).catch((error: Error) => {
      missed = error
      return undefined
    })
    stop = await serveConsole()
    const page = await browser.newPage({ viewport: SIZE })
    await openScreen(page, `/#/${screen.route}`, { ...SIZE, theme, scenario: screen.scenario })
    for (const name of screen.appClicks ?? []) {
      const control = page
        .getByRole('tab', { name })
        .or(page.getByRole('radio', { name }))
        .or(page.getByRole('button', { name }))
      // last: a dialog's own control comes after the screen behind it
      await control.last().click({ timeout: 5000 })
      await page.waitForLoadState('networkidle')
    }
    const app = await page.screenshot()
    const shots: Record<string, Buffer> = { app }
    if (p) Object.assign(shots, { p, side: await sideBySide(browser, [p, app]) })

    await mkdir(OUT, { recursive: true })
    const prefix = theme === 'light' ? `${name}-light` : name
    for (const [kind, image] of Object.entries(shots)) {
      const path = resolve(OUT, `${prefix}-${kind}.png`)
      await writeFile(path, image)
      console.log(path)
    }
    if (missed) throw new Error(`console only, prototype not reached: ${missed.message}`)
  } finally {
    stop()
    await browser.close()
  }
}

const args = process.argv.slice(2)
;(args[0] === 'all' ? captureAll() : capture(args)).catch((error: Error) => {
  console.error(error.message)
  process.exit(1)
})
