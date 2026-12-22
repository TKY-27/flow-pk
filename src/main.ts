import type { AppScene } from './core/app';

// A release holds the game and none of the test beds.
const scenes: Record<string, () => Promise<{ default: AppScene }>> = import.meta.env.PROD ? { './scenes/game.ts': () => import('./scenes/game') } : import.meta.glob<{ default: AppScene }>('./scenes/*.ts');

// The loading screen shows for the game and for ?scene=ui. Other scenes start bare.
const loading = document.getElementById('boot')?.hidden === false ? import('./ui/boot') : null;

async function boot(): Promise<void> {
  if (!navigator.gpu) throw new Error('WebGPU is not available in this browser');
  const params = new URLSearchParams(location.search);
  const name = params.get('scene') ?? 'game';
  const load = scenes[`./scenes/${name}.ts`];
  if (!load) throw new Error(`Unknown scene "${name}". Available: ${Object.keys(scenes).join(', ')}`);
  const root = document.getElementById('app');
  if (!root) throw new Error('Missing #app element');

  // Whoever cannot play does not download the game.
  const [{ default: scene }, { App }, { installAutomation }] = await Promise.all([load(), import('./core/app'), import('./core/automation')]);
  const app = await App.create(root, scene);
  if (params.has('auto')) installAutomation(app);
  app.loop.start();
  document.documentElement.dataset.ready = 'true';
}

boot().catch(async (error: unknown) => {
  const ui = await loading;
  const reason = ui?.explain(error);
  // A browser that lacks a feature is no defect, and its reader gets a page about it.
  if (reason === 'webgpu') console.info(error instanceof Error ? error.message : error);
  else console.error(error);
  if (reason) ui?.boot.fail(reason);
  document.documentElement.dataset.error = error instanceof Error ? error.message : String(error);
});
