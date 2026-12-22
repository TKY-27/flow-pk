import { DT, type PlayerSnapshot } from '../sim/contract';
import { loadWorld } from '../sim/load';
import { GymScene, type Place } from './gym';

/**
 * The runner in the exported city block, drawn from its collision mesh, so what you see is exactly what the body
 * touches. Click to play, or use the parameters of the gym and:
 *   world=PATH    world folder, default /assets/world; /build/slice is the frozen copy that tests/sim/lines-run.mjs uses
 *   take=PATH     plays a file written by tests/sim/lines-run.mjs, for example /build/lines/after/take-worst.json
 *   from=SECONDS  where to start in it
 *   at=X,Y,Z,YAW  start somewhere else
 */
class SliceRun extends GymScene {
  private take: PlayerSnapshot[] = [];
  private tick = 0;

  protected override async place(params: URLSearchParams): Promise<Place> {
    const base = params.get('world') ?? '/assets/world';
    const get = async (url: string): Promise<Response> => {
      const r = await fetch(url);
      if (!r.ok) throw new Error(`${url}: ${r.status}`);
      return r;
    };
    const { world, index, meshes } = await loadWorld(async (path) => (await get(`${base}/${path}`)).arrayBuffer(), { x: [380, 550], z: [-345, -190] });
    const take = params.get('take');
    if (take) {
      this.take = (await (await get(take)).json()) as PlayerSnapshot[];
      this.tick = Number(params.get('from') ?? 0) / DT;
    }
    const [x, y, z, yaw] = params.has('at') ? params.get('at')!.split(',').map(Number) : [...index.sliceSpawn.pos, (index.sliceSpawn.yaw * Math.PI) / 180];
    return { meshes, world, spawn: { x: x!, y: y!, z: z! }, yaw: yaw ?? 0, situations: [] };
  }

  protected override taken(): PlayerSnapshot | null {
    if (this.take.length === 0) return null;
    // Takes hold every second tick.
    return this.take[Math.min(this.take.length - 1, this.tick++ >> 1)] as PlayerSnapshot;
  }
}

export default new SliceRun();
