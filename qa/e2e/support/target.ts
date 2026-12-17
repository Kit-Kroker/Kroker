import { readFileSync } from 'node:fs'

/**
 * The two legs of the QA browser suite, as pure functions so a unit spec can
 * test them without starting a server or a browser (specs/config/*.pw.ts).
 * playwright.config.ts reads these; it holds no logic of its own.
 */

export type QaTarget = 'msw' | 'stack'

/** The address the MSW leg's web server listens on (tasks-qa.md Q301). */
export const MSW_BASE_URL = 'http://localhost:5180'

/**
 * Verbatim from tasks-qa.md Q301. `VITE_API=msw` rides the command, so the
 * dev server reads it at start-up. The shell prefix is POSIX syntax: this leg
 * runs on Linux and macOS hosts, not under cmd.exe.
 */
export const MSW_COMMAND =
  'VITE_API=msw npm run dev --workspace interfaces/dashboard/frontend -- --port 5180 --strictPort'

/** Written by Q401's seed step (tests/qa_track/stack/driver.py), not by this workspace. */
export const STACK_FILE = '/var/tmp/kroker-qa/stack.json'

/** Named in every stack error, so the reader knows which command makes the file. */
export const STACK_DRIVER_HINT =
  'python -m tests.qa_track.stack.driver up, then python -m tests.qa_track.stack.driver seed'

/**
 * `QA_TARGET` picks the leg. Unset means `msw`. Anything else, including the
 * empty string, throws: a typo must not quietly run the other leg.
 */
export function qaTarget(value: string | undefined): QaTarget {
  if (value === undefined || value === 'msw') return 'msw'
  if (value === 'stack') return 'stack'
  throw new Error(`QA_TARGET must be "msw" or "stack", got "${value}"`)
}

/**
 * Which spec files each leg leaves out. Playwright matches these globs against
 * paths relative to the config directory (qa/e2e), so `specs/stack/**` holds
 * every file under qa/e2e/specs/stack/. The unit spec checks the globs with
 * Node's matcher, which accepts the same shape.
 *
 * msw:   stack and exit specs need a live stack, so they stay out.
 * stack: the harness drives the MSW console, which the stack does not run.
 */
export function testIgnoreFor(target: QaTarget): string[] {
  return target === 'msw' ? ['specs/stack/**', 'specs/exit/**'] : ['specs/harness.pw.ts']
}

function readStackFile(path: string): string {
  return readFileSync(path, 'utf8')
}

/**
 * The stack leg's base URL, from the file Q401 writes. A missing, malformed or
 * non-HTTP file throws here, when the config loads, and names the driver
 * command that makes it. It never falls back to MSW's address.
 */
export function stackBaseUrl(read: (path: string) => string = readStackFile): string {
  let raw: string
  try {
    raw = read(STACK_FILE)
  } catch (cause) {
    throw new Error(
      `${STACK_FILE} is missing: QA_TARGET=stack needs the QA stack up and seeded. ` +
        `Run ${STACK_DRIVER_HINT}.`,
      { cause },
    )
  }
  let parsed: unknown
  try {
    parsed = JSON.parse(raw)
  } catch (cause) {
    throw new Error(`${STACK_FILE} is not JSON. Rewrite it with ${STACK_DRIVER_HINT}.`, { cause })
  }
  if (!isObject(parsed) || !('baseURL' in parsed)) {
    throw new Error(`${STACK_FILE} has no "baseURL" key. Rewrite it with ${STACK_DRIVER_HINT}.`)
  }
  const value = parsed.baseURL
  if (typeof value !== 'string') {
    throw new Error(`${STACK_FILE}: "baseURL" must be a string`)
  }
  let url: URL
  try {
    url = new URL(value)
  } catch (cause) {
    throw new Error(`${STACK_FILE}: "baseURL" is not a URL: ${value}`, { cause })
  }
  if (url.protocol !== 'http:' && url.protocol !== 'https:') {
    throw new Error(`${STACK_FILE}: "baseURL" must be http or https, got ${value}`)
  }
  return value
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}
