import { App, type AppScene } from './core/app';
import { installAutomation } from './core/automation';

// A release holds the game and none of the test beds.
const scenes: Record<string, () => Promise<{ default: AppScene }>> = import.meta.env.PROD ? { './scenes/game.ts': () => import('./scenes/game') } : import.meta.glob<{ default: AppScene }>('./scenes/*.ts');

// The loading screen shows for the game and for ?scene=ui. Other scenes start bare.
const loading = document.getElementById('boot')?.hidden === false ? import('./ui/boot') : null;

async function boot(): Promise<void> {
  const params = new URLSearchParams(location.search);
  const name = params.get('scene') ?? 'game';
  const load = scenes[`./scenes/${name}.ts`];
  if (!load) throw new Error(`Unknown scene "${name}". Available: ${Object.keys(scenes).join(', ')}`);
  const root = document.getElementById('app');
  if (!root) throw new Error('Missing #app element');

  const { default: scene } = await load();
  const app = await App.create(root, scene);
  if (params.has('auto')) installAutomation(app);
  app.loop.start();
  document.documentElement.dataset.ready = 'true';
}

boot().catch((error: unknown) => {
  console.error(error);
  void loading?.then((ui) => ui.boot.fail(ui.explain(error)));
  document.documentElement.dataset.error = error instanceof Error ? error.message : String(error);
});
