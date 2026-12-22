import { existsSync, readFileSync } from 'node:fs'
import { expect, test, type Browser, type BrowserContext, type Request } from '@playwright/test'
import { sidebarEntry } from '../../support/nav'
import { stackBaseUrl } from '../../support/target'

/**
 * Q605, the browser half of the hybrid exit (stack leg only; QA_TARGET=stack). AS-HYB-04: a person
 * viewing a work-item title and a chat message in the browser sees the text decoded, the decoding
 * goes through the codec endpoint on the data-plane origin (inside the customer network), and title
 * search is not offered (self-hosted only; FR-HYB-004). The records half is
 * tests/qa_track/exit/test_hybrid.py (test_as_hyb_04, the codec decode itself).
 *
 * The runs and the chat message are made by the hybrid exit drill (test_hybrid.py's fixture starts
 * them under the paid-run gate); this spec only views them. It spends nothing.
 *
 * Browser gate, ruling 1: `fe1.json` in the state directory, once the FE-1 merge is on main.
 *
 * Run-time bindings (each skip-named by throwing or skipping when absent):
 *  - `hybrid.json` (T807): {"control_origin", "data_plane_origin"}.
 *  - `hybrid_exit.json` (T807): {"work_title": "...", "chat_message_text": "..."}, the plaintext the
 *    drill seeded; the browser must show it decoded.
 *  - `sessions.json` (T407): tess's `kroker_session` cookie.
 *
 * Screen labels ("Work", "Chat", "Search titles") are the spec's words, not verified against fe1.
 */

const STATE_DIR = '/var/tmp/kroker-qa'
const HYBRID_FILE = `${STATE_DIR}/hybrid.json`
const HYBRID_EXIT_FILE = `${STATE_DIR}/hybrid_exit.json`
const SESSIONS_FILE = `${STATE_DIR}/sessions.json`
const FE1_FILE = `${STATE_DIR}/fe1.json`
const SESSION_COOKIE = 'kroker_session'
const CODEC_DECODE = '/codec/decode'
// Base64 of 40 characters or more: ciphertext on screen, not the decoded text.
const CIPHERTEXT_LIKE = /[A-Za-z0-9+/=]{40,}/

interface HybridArtifact {
  control_origin: string
  data_plane_origin: string
}

interface HybridExitArtifact {
  work_title: string
  chat_message_text: string
}

function readOptional<T>(path: string): T | null {
  if (!existsSync(path)) return null
  return JSON.parse(readFileSync(path, 'utf8')) as T
}

function readRequired<T>(path: string, unblock: string): T {
  const value = readOptional<T>(path)
  if (value === null) throw new Error(`${unblock}: ${path} is absent; nothing writes it yet`)
  return value
}

async function signedIn(browser: Browser, persona: string): Promise<BrowserContext> {
  const sessions = readOptional<Record<string, string>>(SESSIONS_FILE)
  const value = sessions?.[persona]
  if (!value) throw new Error(`T407: ${SESSIONS_FILE} has no session for ${persona}`)
  const baseURL = stackBaseUrl()
  const context = await browser.newContext({ baseURL })
  await context.addCookies([{ name: SESSION_COOKIE, value, url: baseURL }])
  return context
}

test('AS-HYB-04 — title and chat text render decoded through the data-plane codec; title search is not offered', async ({
  browser,
}) => {
  test.skip(!existsSync(FE1_FILE), 'ruling 1: the FE-1 merge is not on main (fe1.json absent)')
  const hybrid = readRequired<HybridArtifact>(HYBRID_FILE, 'T807')
  const exit = readRequired<HybridExitArtifact>(HYBRID_EXIT_FILE, 'T807 (the hybrid exit drill)')
  const tess = await signedIn(browser, 'tess')
  const page = await tess.newPage()

  // Every request the page makes to decode text is recorded, with the origin it went to.
  const codec: Request[] = []
  page.on('request', (request) => {
    if (new URL(request.url()).pathname.endsWith(CODEC_DECODE)) codec.push(request)
  })

  await page.goto('/')
  await sidebarEntry(page, 'Work').click()
  await expect(page.getByText(exit.work_title, { exact: true }).first()).toBeVisible()

  await sidebarEntry(page, 'Chat').click()
  await expect(page.getByText(exit.chat_message_text, { exact: true }).first()).toBeVisible()

  // The text on screen is the decoded text, not ciphertext in its place.
  const shown = await page.locator('body').innerText()
  expect(
    shown.split('\n').filter((line) => CIPHERTEXT_LIKE.test(line.trim())),
    'a title or message shows as ciphertext',
  ).toEqual([])

  // The decoding went through the codec on the data-plane origin, and never the control origin.
  expect(codec.length, 'the page decoded no text through the codec').toBeGreaterThan(0)
  const dataOrigin = new URL(hybrid.data_plane_origin).origin
  const controlOrigin = new URL(hybrid.control_origin).origin
  for (const request of codec) {
    const origin = new URL(request.url()).origin
    expect(origin, 'a decode went to the control origin').not.toBe(controlOrigin)
    expect(origin, 'a decode went to an origin that is not the data plane').toBe(dataOrigin)
  }

  // Title search is not offered on this self-hosted leg.
  await expect(page.getByRole('searchbox', { name: /title/i })).toHaveCount(0)
  await expect(page.getByRole('button', { name: /search titles/i })).toHaveCount(0)

  await tess.close()
})
