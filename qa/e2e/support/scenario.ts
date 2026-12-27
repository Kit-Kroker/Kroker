import { readFileSync } from 'node:fs'
import type { Page, Response as PlaywrightResponse } from '@playwright/test'

/**
 * Steering for the SPA on MSW. `useScenario` reads Q104's index and installs
 * an init script that adds the `x-kroker-example` header to every call the
 * scenario's operations make, so MSW answers with the example the scenario
 * names. Matching rules (the browser side applies them):
 *  - the request's method must equal the entry's method;
 *  - the path must sit under `/api/v1` (the MSW handlers' prefix), and the rest
 *    must match the entry's path template segment by segment: a literal equals
 *    the request's segment, `{param}` is any non-empty segment;
 *  - the first matching entry wins, and its case (or an override) is sent.
 * The header is set only on those calls; every other call goes out unchanged.
 */

/** One row of Q104's index: an operation a scenario touches, in the case it expects. */
export interface ScenarioEntry {
  readonly plane: string
  readonly operationId: string
  readonly method: string
  readonly path: string
  readonly case: string
}

export type ScenarioIndex = Readonly<Record<string, readonly ScenarioEntry[]>>

/** What the browser needs to steer one call. */
export interface Steer {
  readonly operationId: string
  readonly method: string
  readonly template: string
  readonly case: string
}

/** A 501 from MSW: the case the request asked for is not one of the operation's examples. */
export interface UnknownCase {
  readonly url: string
  readonly requested: string
  readonly available: readonly string[]
}

export interface ScenarioOptions {
  /** Case per operationId, replacing the scenario's own case for that operation. */
  readonly caseFor?: Readonly<Record<string, string>>
}

export interface ScenarioHandle {
  readonly scenario: string
  readonly steers: readonly Steer[]
  /** Every MSW 501 seen since the handle was made, once their bodies are read. */
  unknownCases(): readonly UnknownCase[]
  /**
   * Waits for every steered answer seen so far, then throws with the case list
   * when any was a 501. A test awaits it last: the 501 body is read off the
   * network, so a synchronous check could pass before the answer is read.
   */
  assertKnownCases(): Promise<void>
}

const INDEX_FILE = new URL('../fixtures/scenarios.generated.json', import.meta.url)
const API_PREFIX = '/api/v1'
const CASE_HEADER = 'x-kroker-example'

let cachedIndex: ScenarioIndex | undefined

/** The scenario index, read once per worker and checked for shape before use. */
export function loadScenarioIndex(): ScenarioIndex {
  cachedIndex ??= parseIndex(readFileSync(INDEX_FILE, 'utf8'))
  return cachedIndex
}

function parseIndex(text: string): ScenarioIndex {
  const data: unknown = JSON.parse(text)
  if (!isRecord(data)) {
    throw new Error('scenarios.generated.json: the top level must be an object')
  }
  for (const [scenario, entries] of Object.entries(data)) {
    if (!Array.isArray(entries) || !entries.every(isEntry)) {
      throw new Error(`scenarios.generated.json: ${scenario} has a malformed entry`)
    }
  }
  // The shape was checked entry by entry above.
  return data as ScenarioIndex
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function isEntry(value: unknown): value is ScenarioEntry {
  return (
    isRecord(value) &&
    typeof value.plane === 'string' &&
    typeof value.operationId === 'string' &&
    typeof value.method === 'string' &&
    typeof value.path === 'string' &&
    typeof value.case === 'string'
  )
}

/** Every case the index names for one operation, across all scenarios, in index order. */
function indexCasesFor(index: ScenarioIndex, operationId: string): string[] {
  const cases = new Set<string>()
  for (const entries of Object.values(index)) {
    for (const entry of entries) {
      if (entry.operationId === operationId) cases.add(entry.case)
    }
  }
  return [...cases]
}

/**
 * Whether a request's path, below the `/api/v1` prefix, matches an entry's path
 * template. A literal segment must equal the request's segment exactly (`x`
 * does not match `xy`); a `{param}` segment matches any non-empty segment; the
 * segment counts must agree. Installed into the page as the one matcher.
 */
export function templateMatches(template: string, rest: string): boolean {
  const want = template.split('/')
  const got = rest.split('/')
  if (want.length !== got.length) return false
  return want.every((part, index) => {
    const segment = got[index] ?? ''
    if (part.startsWith('{') && part.endsWith('}')) return segment !== ''
    return part === segment
  })
}

/**
 * Installs the header-adding fetch wrapper. It runs in the page before the app,
 * so it takes everything it needs as its argument and refers to no outer names.
 */
function installSteering(payload: {
  readonly steers: readonly Steer[]
  readonly prefix: string
  readonly header: string
}): void {
  const { steers, prefix, header } = payload
  // Installed by an init script that runs first (useScenario), so there is one matcher.
  const matches = (window as unknown as { __krokerTemplateMatches?: typeof templateMatches })
    .__krokerTemplateMatches
  if (typeof matches !== 'function') {
    throw new Error('steering matcher is not installed; the init script that sets it did not run first')
  }

  const originalFetch = window.fetch.bind(window)
  window.fetch = (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const href = input instanceof Request ? input.url : input instanceof URL ? input.href : input
    const url = new URL(href, window.location.href)
    if (!url.pathname.startsWith(prefix + '/')) return originalFetch(input, init)
    const rest = url.pathname.slice(prefix.length)
    const method = (init?.method ?? (input instanceof Request ? input.method : 'GET')).toUpperCase()
    const hit = steers.find((steer) => steer.method === method && matches(steer.template, rest))
    if (!hit) return originalFetch(input, init)
    // Keep the Request's own headers. Passing init.headers replaces them in fetch,
    // so the two are merged here, init winning on a clash.
    const headers = new Headers(input instanceof Request ? input.headers : undefined)
    new Headers(init?.headers).forEach((value, name) => headers.set(name, value))
    headers.set(header, hit.case)
    return originalFetch(input, { ...init, headers })
  }
}

/**
 * Steers the SPA's calls for one scenario. Throws when the scenario is not in
 * the index, an override names an operation the scenario does not touch, or the
 * target is the stack (which has no MSW to read the header).
 */
export async function useScenario(
  page: Page,
  scenario: string,
  options: ScenarioOptions = {},
): Promise<ScenarioHandle> {
  if (process.env.QA_TARGET === 'stack') {
    throw new Error('useScenario steers the MSW console; QA_TARGET=stack has no MSW to read the header')
  }
  const index = loadScenarioIndex()
  const entries = index[scenario]
  if (!entries) {
    throw new Error(`${scenario} is not in scenarios.generated.json`)
  }
  for (const operationId of Object.keys(options.caseFor ?? {})) {
    if (!entries.some((entry) => entry.operationId === operationId)) {
      throw new Error(`${scenario} does not touch ${operationId}; cannot steer it`)
    }
  }

  const steers: Steer[] = entries.map((entry) => ({
    operationId: entry.operationId,
    method: entry.method,
    template: entry.path,
    case: options.caseFor?.[entry.operationId] ?? entry.case,
  }))
  rejectAmbiguousSteers(scenario, steers)

  await page.addInitScript({
    content: `window.__krokerTemplateMatches = ${templateMatches.toString()};`,
  })
  await page.addInitScript(installSteering, { steers, prefix: API_PREFIX, header: CASE_HEADER })

  const seen: UnknownCase[] = []
  const reads: Promise<void>[] = []
  page.on('response', (response) => {
    reads.push(recordUnknownCase(response, seen))
  })

  return {
    scenario,
    steers,
    unknownCases: () => seen,
    assertKnownCases: async () => {
      await Promise.all(reads)
      if (seen.length === 0) return
      const lines = seen.map(
        (miss) =>
          `  ${miss.url}: case "${miss.requested}" is not an example of this operation. ` +
          `MSW has: ${miss.available.join(', ')}.`,
      )
      const indexed = steers
        .map((steer) => `  ${steer.operationId}: ${indexCasesFor(index, steer.operationId).join(', ')}`)
        .join('\n')
      throw new Error(
        `Unknown case for ${scenario}:\n${lines.join('\n')}\n` +
          `Cases the index names per operation:\n${indexed}`,
      )
    },
  }
}

/**
 * The browser cannot tell two operations apart by URL. When two steers share a
 * method and a path template, the first would answer for both, so a scenario
 * that does this is refused here, not steered wrongly.
 */
export function rejectAmbiguousSteers(scenario: string, steers: readonly Steer[]): void {
  const byCall = new Map<string, Steer>()
  for (const steer of steers) {
    const key = `${steer.method} ${steer.template}`
    const prior = byCall.get(key)
    if (!prior) {
      byCall.set(key, steer)
    } else if (prior.operationId !== steer.operationId || prior.case !== steer.case) {
      throw new Error(
        `${scenario}: ${key} is both ${prior.operationId} (case ${prior.case}) and ` +
          `${steer.operationId} (case ${steer.case}); the browser cannot tell them apart`,
      )
    }
  }
}

/**
 * MSW answers 501 with `{case, cases}` for an unknown case. Only a call this
 * scenario steered is recorded: a 501 on any other call is not ours to report.
 * Never rejects; a body that will not read is simply not recorded.
 */
async function recordUnknownCase(
  response: PlaywrightResponse,
  sink: UnknownCase[],
): Promise<void> {
  if (response.status() !== 501) return
  if (response.request().headers()[CASE_HEADER] === undefined) return
  const body: unknown = await response.json().catch(() => undefined)
  if (!isRecord(body) || typeof body.case !== 'string' || !Array.isArray(body.cases)) return
  const available = body.cases.filter((value): value is string => typeof value === 'string')
  sink.push({ url: response.url(), requested: body.case, available })
}
