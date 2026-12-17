import { matchesGlob } from 'node:path'
import { expect, test } from '@playwright/test'
import {
  MSW_BASE_URL,
  MSW_COMMAND,
  STACK_DRIVER_HINT,
  STACK_FILE,
  qaTarget,
  stackBaseUrl,
  testIgnoreFor,
  type QaTarget,
} from '../../support/target'

/**
 * Unit checks for the config's decisions. No browser and no server: these
 * functions decide which legs run, which spec files each leg skips, and what
 * the web server runs. playwright.config.ts only calls them.
 *
 * testIgnore is Playwright's own matcher (micromatch). `path.matchesGlob` takes
 * the same glob shape, so the checks below use it to test each pattern.
 */

function ignoredBy(target: QaTarget, path: string): boolean {
  return testIgnoreFor(target).some((glob) => matchesGlob(path, glob))
}

test('QA_TARGET unset runs the MSW leg', () => {
  expect(qaTarget(undefined)).toBe('msw')
})

test('QA_TARGET is "msw" or "stack"; any other value, empty included, fails loudly', () => {
  expect(qaTarget('msw')).toBe('msw')
  expect(qaTarget('stack')).toBe('stack')
  for (const value of ['', 'MSW', 'mock', 'stack ']) {
    expect(() => qaTarget(value), `QA_TARGET=${JSON.stringify(value)}`).toThrow(
      /QA_TARGET must be "msw" or "stack"/,
    )
  }
})

test('the MSW leg leaves the stack and exit specs out and keeps the harness in', () => {
  expect(ignoredBy('msw', 'specs/stack/realtime.pw.ts')).toBe(true)
  expect(ignoredBy('msw', 'specs/exit/exit1.pw.ts')).toBe(true)
  expect(ignoredBy('msw', 'specs/harness.pw.ts')).toBe(false)
  expect(ignoredBy('msw', 'specs/flows/identity.pw.ts')).toBe(false)
})

test('the stack leg leaves the harness out and keeps the stack and exit specs in', () => {
  expect(ignoredBy('stack', 'specs/harness.pw.ts')).toBe(true)
  expect(ignoredBy('stack', 'specs/stack/realtime.pw.ts')).toBe(false)
  expect(ignoredBy('stack', 'specs/exit/exit1.pw.ts')).toBe(false)
})

test('the MSW web server runs the spec command verbatim', () => {
  expect(MSW_COMMAND).toBe(
    'VITE_API=msw npm run dev --workspace interfaces/dashboard/frontend -- --port 5180 --strictPort',
  )
})

test('the MSW base URL is the port the web server is told to listen on', () => {
  expect(new URL(MSW_BASE_URL).port).toBe('5180')
  expect(MSW_COMMAND).toContain('--port 5180 --strictPort')
})

test('a missing stack file names the driver command that writes it', () => {
  const missing = (): string => {
    throw Object.assign(new Error('ENOENT: no such file'), { code: 'ENOENT' })
  }
  expect(() => stackBaseUrl(missing)).toThrow(STACK_FILE)
  expect(() => stackBaseUrl(missing)).toThrow(STACK_DRIVER_HINT)
})

test('a stack file that is not JSON, lacks baseURL, or names no HTTP address fails loudly', () => {
  expect(() => stackBaseUrl(() => '{')).toThrow(/is not JSON/)
  expect(() => stackBaseUrl(() => '{}')).toThrow(/has no "baseURL" key/)
  expect(() => stackBaseUrl(() => '{"baseURL": 5}')).toThrow(/"baseURL" must be a string/)
  expect(() => stackBaseUrl(() => '{"baseURL": "not a url"}')).toThrow(/is not a URL/)
  expect(() => stackBaseUrl(() => '{"baseURL": "ftp://h/"}')).toThrow(
    /"baseURL" must be http or https/,
  )
})

test('a stack file with an HTTP base URL supplies the stack leg its address', () => {
  expect(stackBaseUrl(() => '{"baseURL": "http://localhost:8080"}')).toBe('http://localhost:8080')
})
