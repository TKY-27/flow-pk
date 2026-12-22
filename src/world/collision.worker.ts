/** Builds a share of the collision world away from the main thread. */
import { fetchFile } from '../core/file';
import type { CollisionWorld } from '../sim/collision';
import { loadParts } from '../sim/load';
import { unpackSolid } from './solid-file';

/** `given` holds files that the page has fetched already, `urls` the addresses of the others. */
export interface Share {
  urls: Record<string, string>;
  given: Record<string, ArrayBuffer>;
  n: number;
  of: number;
}
export type Built = { parts: Parameters<CollisionWorld['addBuilt']>[0] } | { error: string };

self.onmessage = ({ data: { urls, given, n, of } }: MessageEvent<Share>): void => {
  loadParts(async (path) => given[path] ?? unpackSolid(await (await fetchFile(urls[path]!)).arrayBuffer()), undefined, n, of).then(
    ({ parts }) => self.postMessage({ parts } satisfies Built, { transfer: parts.flatMap(({ chunk: c }) => (c ? [c.tri.buffer, c.surface.buffer, c.bounds.buffer, c.link.buffer, c.count.buffer] : [])) }),
    (error: unknown) => self.postMessage({ error: error instanceof Error ? error.message : String(error) } satisfies Built),
  );
};
