import { readFileSync } from 'node:fs'
import { expect, test, type Browser, type BrowserContext, type Request } from '@playwright/test'
import { sidebarEntry } from '../../support/nav'
import { stackBaseUrl } from '../../support/target'

/**
 * Q509, the browser half of the split-plane leg (stack leg only; QA_TARGET=stack). AS-HYB-05 (the
 * browser reads content from the data-plane gateway's own origin) and AS-HYB-06 (titles render
 * decoded; title sort and search are not offered; everything else works). FR-HYB-003, FR-HYB-004,
 * FR-HYB-005. The API and store halves are tests/qa_track/operations/test_split_plane.py.
 *
 * Run-time bindings, skip-named by throwing when absent:
 *  - `/var/tmp/kroker-qa/hybrid.json` (T807): `{"data_plane_origin": "...", "titles": ["..."]}`.
 *    `titles` is the plain titles the seed wrote, which the browser must show decoded.
 *  - `/var/tmp/kroker-qa/sessions.json` (T407): `{"tess": "<kroker_session cookie value>"}`.
 */

const STATE_DIR = '/var/tmp/kroker-qa'
const HYBRID_FILE = `${STATE_DIR}/hybrid.json`
const SESSIONS_FILE = `${STATE_DIR}/sessions.json`
const SESSION_COOKIE = 'kroker_session'
const CODEC_DECODE = '/codec/decode'
// Base64 or base64url of at least 40 characters: a title that still shows ciphertext, not the
// decoded text. A row of plain words with spaces is not a token of this shape.
const CIPHERTEXT_LIKE = /^[A-Za-z0-9+/_=-]{40,}$/

interface HybridArtifact {
  data_plane_origin: string
  titles: string[]
  /** Optional: the ciphertext the seed stored for each title. None may appear on the page. */
  ciphertexts?: string[]
}

function readJson<T>(path: string, unblock: string): T {
  try {
    return JSON.parse(readFileSync(path, 'utf8')) as T
  } catch {
    throw new Error(`${unblock}: ${path} is absent or unreadable; nothing writes it yet`)
  }
}

async function signedIn(browser: Browser, persona: string): Promise<BrowserContext> {
  const sessions = readJson<Record<string, string>>(SESSIONS_FILE, 'T407')
  const value = sessions[persona]
  if (!value) throw new Error(`T407: ${SESSIONS_FILE} has no session for ${persona}`)
  const baseURL = stackBaseUrl()
  const context = await browser.newContext({ baseURL })
  await context.addCookies([{ name: SESSION_COOKIE, value, url: baseURL }])
  return context
}

/** The Work list's rows, opened once so the content they hold is read. */
async function openWork(context: BrowserContext) {
  const page = await context.newPage()
  await page.goto('/')
  await sidebarEntry(page, 'Work').click()
  await expect(page.getByRole('list', { name: 'Runs' })).toBeVisible()
  return page
}

test('AS-HYB-05 — the browser reads run content from the data-plane gateway on its own origin', async ({
  browser,
}) => {
  const hybrid = readJson<HybridArtifact>(HYBRID_FILE, 'T807')
  const tess = await signedIn(browser, 'tess')
  const seen: Request[] = []
  const page = await tess.newPage()
  page.on('request', (request) => seen.push(request))
  await page.goto('/')
  await sidebarEntry(page, 'Work').click()
  await expect(page.getByRole('list', { name: 'Runs' })).toBeVisible()

  const codec = seen.filter((request) => new URL(request.url()).pathname === CODEC_DECODE)
  expect(codec.length, 'the browser read no content through the codec').toBeGreaterThan(0)
  for (const request of codec) {
    expect(
      new URL(request.url()).origin,
      'a content read went to the control plane, not the data-plane gateway',
    ).toBe(new URL(hybrid.data_plane_origin).origin)
  }
  await tess.close()
})

test('AS-HYB-06 — titles render decoded, sort and search by title are not offered, and the rest works', async ({
  browser,
}) => {
  const hybrid = readJson<HybridArtifact>(HYBRID_FILE, 'T807')
  const tess = await signedIn(browser, 'tess')
  const page = await openWork(tess)

  for (const title of hybrid.titles) {
    await expect(page.getByText(title, { exact: true }).first()).toBeVisible()
  }
  const shown = await page.getByRole('list', { name: 'Runs' }).innerText()
  for (const line of shown.split('\n').map((text) => text.trim())) {
    expect(CIPHERTEXT_LIKE.test(line), `a title shows as ciphertext: ${line.slice(0, 40)}`).toBe(
      false,
    )
  }

  // The stored ciphertext of any title must not be on the page at all.
  const pageText = await page.locator('body').innerText()
  for (const ciphertext of hybrid.ciphertexts ?? []) {
    expect(pageText.includes(ciphertext), 'a stored ciphertext is shown on the page').toBe(false)
  }

  // Not offered: sorting, and searching. Checked by role, not by name: a search box labelled
  // "Search runs" searches titles too, and a name match on "title" would pass it.
  await expect(page.getByRole('searchbox')).toHaveCount(0)
  await expect(page.getByRole('button', { name: /sort/i })).toHaveCount(0)
  await expect(page.getByRole('combobox', { name: /sort/i })).toHaveCount(0)

  // Everything else works: the Work list still shows its rows.
  await expect(page.getByRole('list', { name: 'Runs' }).getByRole('listitem').first()).toBeVisible()
  await tess.close()
})
