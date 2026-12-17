import { fileURLToPath } from 'node:url'
import { defineConfig, devices } from '@playwright/test'
import { MSW_BASE_URL, MSW_COMMAND, qaTarget, stackBaseUrl, testIgnoreFor } from './support/target'

/**
 * QA-3 browser workspace. `QA_TARGET` picks what the specs drive (logic and
 * the exact strings live in support/target.ts, unit-tested by specs/config/):
 *  - `msw` (default): the dashboard SPA on the MSW mock, started here.
 *  - `stack`: the compose stack Q401 starts; no web server is started and the
 *    base URL comes from the file Q401 writes.
 *
 * Playwright runs every project unless `--project` selects some, so a bare
 * `npm run test` runs all five browsers. The spec's verify lines pass
 * `--project=chromium`, the local default in the spec's wording.
 */

const REPO_ROOT = fileURLToPath(new URL('../../', import.meta.url))

const target = qaTarget(process.env.QA_TARGET)
const msw = target === 'msw'

export default defineConfig({
  testDir: '.',
  testMatch: '**/*.pw.ts',
  // msw: specs/stack/** and specs/exit/** need a live stack; specs/harness.pw.ts is
  // the MSW console's own harness, so the stack leg leaves it out.
  testIgnore: testIgnoreFor(target),
  // 018 T019: one worker keeps the browser count inside the box's memory
  // headroom when the QA stack and other suites share the machine.
  workers: 1,
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: 0,
  use: {
    baseURL: msw ? MSW_BASE_URL : stackBaseUrl(),
    trace: 'retain-on-failure',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
    {
      name: 'chrome',
      use: { ...devices['Desktop Chrome'], channel: 'chrome' },
    },
    {
      name: 'msedge',
      use: { ...devices['Desktop Edge'], channel: 'msedge' },
    },
    {
      name: 'firefox',
      use: { ...devices['Desktop Firefox'] },
    },
    {
      name: 'webkit',
      use: { ...devices['Desktop Safari'] },
    },
  ],
  webServer: msw
    ? {
        command: MSW_COMMAND,
        cwd: REPO_ROOT,
        url: MSW_BASE_URL,
        // Never reuse: an unrelated server on 5180 would answer the MSW leg
        // without VITE_API=msw, which is the wrong-leg hazard. --strictPort makes
        // a clash fail loudly instead.
        reuseExistingServer: false,
        timeout: 120_000,
      }
    : undefined,
})
