import { defineConfig } from 'vitest/config'

/**
 * End-to-end API contract smoke test. Needs a running backend:
 *   cd backend && uvicorn app.main:app --port 8000
 * Override the target with VITE_API_BASE_URL.
 */
export default defineConfig({
  test: {
    environment: 'node',
    include: ['src/e2e/**/*.e2e.ts'],
    testTimeout: 60_000,
  },
})
