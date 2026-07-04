import { defineConfig } from '@playwright/test';

process.env.NO_PROXY = [process.env.NO_PROXY, '127.0.0.1', 'localhost']
  .filter(Boolean)
  .join(',');

export default defineConfig({
  testDir: 'tests',
  timeout: 30_000,
  retries: 0,
  webServer: {
    command: 'python -m news_from_ai serve --date 2026-06-30 --host 127.0.0.1 --port 9876',
    url: 'http://127.0.0.1:9876',
    reuseExistingServer: !process.env.CI,
    timeout: 30_000,
  },
  use: {
    baseURL: process.env.NEWS_FROM_AI_BASE_URL ?? 'http://127.0.0.1:9876',
    trace: 'retain-on-failure',
  },
});
