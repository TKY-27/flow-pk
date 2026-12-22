import { defineConfig } from 'vitest/config';

export default defineConfig({
  build: { target: 'es2024', assetsInlineLimit: 0, chunkSizeWarningLimit: 2000 },
  server: { host: '127.0.0.1', watch: { ignored: ['**/build/**', '**/reference/**', '**/vendor-eval/**', '**/pipeline/**'] } },
  test: { include: ['tests/**/*.test.ts', 'src/**/*.test.ts'] },
});
