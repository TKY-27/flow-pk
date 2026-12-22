import { assetUrl, fetchAsset } from '../core/fetch';
import { CollisionWorld } from '../sim/collision';
import type { WorldIndex } from '../sim/load';
import type { Built, Share } from './collision.worker';

const WORKERS = 3;

/** The collision world as `loadWorld` of src/sim/load.ts makes it, built by several workers: four million triangles take seconds. */
export async function loadCollision(base: string): Promise<{ world: CollisionWorld; index: WorldIndex }> {
  const files = ['world.json', 'rods.json'];
  const given = Object.fromEntries(await Promise.all(files.map(async (f) => [f, await (await fetchAsset(`${base}/${f}`)).arrayBuffer()] as const)));
  const index = JSON.parse(new TextDecoder().decode(given['world.json'])) as WorldIndex;
  const urls = Object.fromEntries([...index.chunks, ...Object.values(index.props)].flatMap(({ collision: c }) => (c ? [[c, assetUrl(`${base}/${c}`)]] : [])));
  const shares = await Promise.all(Array.from({ length: WORKERS }, (_, n) => new Promise<Extract<Built, { parts: unknown }>['parts']>((done, fail) => {
    const worker = new Worker(new URL('./collision.worker.ts', import.meta.url), { type: 'module' });
    worker.onmessage = ({ data }: MessageEvent<Built>) => {
      worker.terminate();
      if ('parts' in data) done(data.parts);
      else fail(new Error(data.error));
    };
    worker.onerror = (e) => fail(new Error(`The collision worker stopped: ${e.message}`));
    worker.postMessage({ urls, given, n, of: WORKERS } satisfies Share);
  })));
  const world = new CollisionWorld();
  world.addBuilt(shares.flat());
  return { world, index };
}
