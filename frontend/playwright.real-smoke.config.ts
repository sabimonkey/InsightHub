import { defineConfig, devices } from '@playwright/test'

/** Real-cloud Ask streaming smoke — expects API/Worker/Frontend already running on 8090/5174. */
export default defineConfig({
  testDir: './e2e',
  testMatch: 'ask-real-streaming.spec.ts',
  timeout: 300_000,
  workers: 1,
  use: {
    baseURL: 'http://127.0.0.1:5174',
    ...devices['Desktop Chrome'],
  },
})
