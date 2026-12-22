import { App, type AppScene } from './core/app';
import { installAutomation } from './core/automation';

const scenes = import.meta.glob<{ default: AppScene }>('./scenes/*.ts');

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
  document.documentElement.dataset.error = error instanceof Error ? error.message : String(error);
});
