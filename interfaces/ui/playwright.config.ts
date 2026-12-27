import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testMatch: '**/*.pw.ts',
  // fidelity/ has its own two-engine config (test:fidelity).
  testIgnore: 'fidelity/**',
  // 018 T019: the default (cores/2 = 4 here) opens four Chromium contexts
  // at once; under scripts/check_ui.py — npm ci, vitest for two workspaces
  // and preview servers on the same machine — the commit charge peaks
  // near 12 GB of pagefile and Chromium dies mid-suite with "Target
  // crashed" on random tests. One worker keeps the peak inside the box's
  // headroom; the suite trades minutes for not crashing.
  workers: 1,
  use: {
    baseURL: 'http://localhost:4173',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
  webServer: [
    {
      command: 'npm run build --workspace @kroker/ui && npm run preview --workspace @kroker/ui',
      url: 'http://localhost:4173',
      reuseExistingServer: !process.env.CI,
      // 018 T015: under scripts/check_ui.py the whole machine is busy and
      // the build alone can exceed the 60s default; the build is the slow
      // half, the preview binds in seconds.
      timeout: 240_000,
    },
    {
      // P7 MSW app tier (p7.*.pw.ts): assembled v14 console backed by MSW
      // generated handlers from api-v1.0.0.
      command:
        'npm run build --workspace sdlc-dashboard -- --outDir dist-msw && npm run preview --workspace sdlc-dashboard -- --outDir dist-msw --port 4175 --strictPort',
      url: 'http://localhost:4175',
      reuseExistingServer: !process.env.CI,
      env: { VITE_API: 'msw' },
      timeout: 240_000,
    },
  ],
})
