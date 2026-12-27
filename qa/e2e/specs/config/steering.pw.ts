import { expect, test } from '@playwright/test'
import {
  loadScenarioIndex,
  rejectAmbiguousSteers,
  templateMatches,
  type Steer,
} from '../../support/scenario'

/**
 * Unit checks for the steering rules. templateMatches is the one matcher the
 * browser runs (installed by useScenario), so testing it here tests the page's
 * matcher too. No browser is started.
 */

const steer = (operationId: string, method: string, template: string, value: string): Steer => ({
  operationId,
  method,
  template,
  case: value,
})

test('a literal segment matches only itself: x does not match xy', () => {
  expect(templateMatches('/x', '/x')).toBe(true)
  expect(templateMatches('/x', '/xy')).toBe(false)
  expect(templateMatches('/a/x/b', '/a/xy/b')).toBe(false)
  expect(templateMatches('/xy', '/x')).toBe(false)
})

test('a placeholder matches any non-empty segment and never an empty one', () => {
  expect(templateMatches('/runs/{run_id}', '/runs/abc')).toBe(true)
  expect(templateMatches('/runs/{run_id}', '/runs/')).toBe(false)
  expect(templateMatches('/a/{x}/{y}', '/a/1/2')).toBe(true)
})

test('segment counts must agree, so a trailing slash or a missing segment is no match', () => {
  expect(templateMatches('/runs', '/runs/x')).toBe(false)
  expect(templateMatches('/runs/{id}', '/runs')).toBe(false)
  expect(templateMatches('/runs', '/runs/')).toBe(false)
})

test('no index path puts a placeholder inside a segment; only whole segments match', () => {
  const whole = /^\{[^{}]+\}$/
  const index = loadScenarioIndex()
  const partial = Object.values(index)
    .flat()
    .map((entry) => entry.path)
    .filter((path) => path.split('/').some((part) => part.includes('{') && !whole.test(part)))
  expect(partial).toEqual([])
})

test('two operations on one method and path in a scenario are refused', () => {
  expect(() =>
    rejectAmbiguousSteers('AS-TEST', [
      steer('work_getRun', 'GET', '/runs/{run_id}', 'ok'),
      steer('work_otherRun', 'GET', '/runs/{run_id}', 'ok'),
    ]),
  ).toThrow(/cannot tell them apart/)
})

test('the same operation twice in one case is not ambiguous', () => {
  expect(() =>
    rejectAmbiguousSteers('AS-TEST', [
      steer('work_getRun', 'GET', '/runs/{run_id}', 'ok'),
      steer('work_getRun', 'GET', '/runs/{run_id}', 'ok'),
    ]),
  ).not.toThrow()
})

test('every scenario in the index is steerable on its own, with no ambiguous call', () => {
  const index = loadScenarioIndex()
  for (const [scenario, entries] of Object.entries(index)) {
    const steers = entries.map((entry) =>
      steer(entry.operationId, entry.method, entry.path, entry.case),
    )
    expect(() => rejectAmbiguousSteers(scenario, steers), scenario).not.toThrow()
  }
})

test('the index names the signed-in case of Ann\'s scenario, AS-ID-03, as ok', () => {
  const entries = loadScenarioIndex()['AS-ID-03'] ?? []
  const identity = entries.find((entry) => entry.operationId === 'identity_getMe')
  expect(identity?.case).toBe('ok')
})
