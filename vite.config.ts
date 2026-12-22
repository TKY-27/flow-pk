import { defineConfig } from 'vitest/config';
import { releaseAssets } from './tools/release/assets.mjs';

// Several dev servers run side by side in this checkout, and Vite allows one per cache directory.
// The harness names its own directory; an interactive server gets one per port.
const harnessCache = process.env['FLOW_HARNESS_CACHE'];
const port = process.argv[process.argv.indexOf('--port') + 1];

export default defineConfig({
  cacheDir: harnessCache ?? (process.argv.includes('--port') ? `node_modules/.vite-${port}` : 'node_modules/.vite'),
  plugins: [releaseAssets()],
  build: { target: 'es2024', assetsInlineLimit: 0, chunkSizeWarningLimit: 2000 },
  server: {
    host: '127.0.0.1',
    // A capture must not reload because someone else saved a file.
    hmr: !harnessCache,
    watch: harnessCache ? null : { ignored: ['**/build/**', '**/reference/**', '**/vendor-eval/**', '**/pipeline/**'] },
  },
  test: { include: ['tests/**/*.test.ts', 'src/**/*.test.ts'] },
});
