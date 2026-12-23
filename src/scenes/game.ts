/**
 * FlowPK. Without parameters: the game. For tests, with `?auto=1`:
 *   start=easy|normal|hard   skips the title and the intro and begins a run
 *   seed=N                   seeds every run
 *   bot=novice|average|expert   lets a bot run; without it `__flow.input({...})` holds the controls
 *   roofs=1                 that bot keeps off the open street and the railway
 *   skip=SECONDS             simulates this long before the first frame
 *   runner=ines|noor|tomas|kenji   quality=low|medium|high|ultra
 *   set=fov:104,lang:en,prompts:false   any settings
 */
import type { App, AppScene, View } from '../core/app';
import { Rng } from '../core/rng';
import type { Difficulty } from '../ui/contract';
import { Game } from '../game/game';
import { RunnerBot, SKILLS } from '../sim/pursuit/bot';

let game: Game;
let app: App;

const scene: AppScene = {
  async init(a) {
    app = a;
    const { params } = a;
    const automatic = params.get('auto') === '1'; // auto=0 gives tests the automation API and the game a person
    let bot = params.get('bot') as keyof typeof SKILLS | null;
    const set = [...(params.has('quality') ? [`quality:${params.get('quality')}`, `dynamicResolution:${!automatic}`] : []), ...(params.get('set')?.split(',') ?? [])];
    if (set.length > 0) {
      const values = set.map((kv) => kv.split(':') as [string, string]).map(([k, v]) => [k, v === 'true' ? true : v === 'false' ? false : v === '' || Number.isNaN(Number(v)) ? v : Number(v)]);
      localStorage.setItem('flowpk.settings', JSON.stringify({ version: 1, values: Object.fromEntries(values) }));
    }
    game = new Game(a, {
      world: params.get('world') ?? '/assets/world',
      seed: params.has('seed') ? Number(params.get('seed')) : null,
      automatic,
      // tools/play/moments.mjs changes seed and bot between runs of one page
      pilot: bot ? (run) => {
        const pilot = new RunnerBot(run.hunt, SKILLS[bot ?? 'average'], run.options.seed);
        return params.get('roofs') ? pilot.keepToRoofs() : pilot;
      } : null,
    });
    Object.assign(window, { __game: game, __bot: (name: keyof typeof SKILLS) => (bot = name) });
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
      for (let i = Number(params.get('skip') ?? 0) * 120; i > 0 && !game.run?.outcome; i--) game.fixed();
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
