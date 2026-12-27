import { defineConfig, devices } from '@playwright/test'
import smoke from '../playwright.config'

// The fidelity tier: v14 structure, geometry and style, in two engines. It
// shares the smoke tier's two servers (showcase :4173, MSW console :4175).
export default defineConfig({
  testDir: '.',
  testMatch: '**/*.pw.ts',
  outputDir: '../test-results/fidelity',
  workers: 1,
  webServer: smoke.webServer,
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
    { name: 'firefox', use: { ...devices['Desktop Firefox'] } },
    ...(process.env.FIDELITY_EDGE === '1'
      ? [{ name: 'msedge', use: { ...devices['Desktop Edge'], channel: 'msedge' } }]
      : []),
  ],
})
