/**
 * FlowPK. Without parameters: the game. For tests, with `?auto=1`:
 *   start=easy|normal|hard   skips the title and the intro and begins a run
 *   seed=N                   seeds every run
 *   bot=novice|average|expert   lets a bot run; without it `__flow.input({...})` holds the controls
 *   runner=ines|noor|tomas|kenji   quality=low|medium|high|ultra   world=/assets/world-stub
 *   cam=chase                looks at the runner from behind
 */
import type { App, AppScene, View } from '../core/app';
import { Rng } from '../core/rng';
import type { Difficulty } from '../ui/contract';
import { Game } from '../game/game';
import { RunnerBot, SKILLS } from '../sim/pursuit/bot';

let game: Game;
let app: App;

/** The baked city if its light is there, else the same city under an even stand-in light. */
async function worldFolder(params: URLSearchParams): Promise<string> {
  const wanted = params.get('world');
  if (wanted) return wanted;
  const light = await fetch('/assets/world/light.json', { method: 'HEAD' });
  return light.ok && light.headers.get('content-type')?.includes('json') ? '/assets/world' : '/assets/world-stub';
}

const scene: AppScene = {
  async init(a) {
    app = a;
    const { params } = a;
    const automatic = params.get('auto') === '1'; // auto=0 gives tests the automation API and the game a person
    const bot = params.get('bot') as keyof typeof SKILLS | null;
    const quality = params.get('quality');
    if (quality) localStorage.setItem('flowpk.settings', JSON.stringify({ version: 1, values: { quality, dynamicResolution: !automatic } }));
    game = new Game(a, {
      world: await worldFolder(params),
      seed: params.has('seed') ? Number(params.get('seed')) : null,
      automatic,
      pilot: bot ? (run) => new RunnerBot(run.hunt, SKILLS[bot], run.options.seed) : null,
    });
    Object.assign(window, { __game: game });
    await game.load();
    const start = params.get('start');
    if (start) {
      // As the title would.
      await new Promise<void>((resolve) => {
        const wait = (): void => void (document.querySelector('.ui[data-screen]') ? resolve() : setTimeout(wait, 20));
        wait();
      });
      game.ui.start({ type: 'start', difficulty: start as Difficulty, runner: params.get('runner') ?? 'ines' });
      await new Promise<void>((resolve) => {
        const wait = (): void => void (game.run ? resolve() : setTimeout(wait, 20));
        wait();
      });
    }
  },
  fixed: () => game.fixed(),
  frame: (dt, alpha) => game.frame(dt, alpha),
  render: () => game.render(),
  state: () => game.report(),
  input: (frame) => game.script_(frame as Record<string, never>),
  gpuTimer: () => game.flow.timer,
  views(): View[] {
    const { camera } = app;
    return [{ name: 'as-is', pos: camera.position.toArray() as [number, number, number], yaw: camera.rotation.y, pitch: camera.rotation.x, fov: camera.fov }];
  },
  randomViews(count, seed) {
    const rng = new Rng(seed);
    const areas = game.flow.world.file?.reviewArea ?? [];
    if (areas.length === 0) throw new Error('world.json has no reviewArea');
    return Array.from({ length: count }, () => {
      const r = rng.pick(areas);
      return { pos: [rng.range(r.min[0], r.max[0]), r.min[1] + 1.62, rng.range(r.min[2], r.max[2])] as [number, number, number], yaw: rng.range(-Math.PI, Math.PI), pitch: rng.range(-0.35, 0.15), fov: app.camera.fov };
    });
  },
  dispose: () => game.dispose(),
};

export default scene;
