import { readdirSync, readFileSync, statSync } from 'node:fs';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { expect, it } from 'vitest';
import { packFile, type Packed } from '../../src/render/pack';
import { packLevel } from '../../src/world/level';
import { decodeLevel, WIDTH } from '../../src/world/mesh-file';
import { packSolid, unpackSolid } from '../../src/world/solid-file';
import { storeLevel } from '../../tools/release/level.mjs';

const DIR = 'public/assets/world/chunks/';
/** The smallest near level that holds more than a slab. */
const near = readdirSync(DIR).filter((f) => f.endsWith('.lod0.glb')).map((f) => [f, statSync(DIR + f).size] as const).filter(([, s]) => s > 60000).sort((a, b) => a[1] - b[1])[0]![0];
const bytes = (b: Uint8Array): ArrayBuffer => new Uint8Array(b).buffer;

/** Every corner of every triangle, on the grid of the renderer: the numbers of vertices may differ, the picture may not. */
const corners = (p: Packed): Uint32Array[] => Array.from(p.indices, (i) => p.vertices.subarray((i & 0x7fffff) * 6, (i & 0x7fffff) * 6 + 6));

it('draws a near level of a release exactly as the export has it', async () => {
  const file = readFileSync(DIR + near);
  const a = await packFile(new GLTFLoader().setMeshoptDecoder(MeshoptDecoder), bytes(file), [0, 0, 0]);
  const b = packLevel(decodeLevel(bytes(await storeLevel(file, 0))), [0, 0, 0]);
  expect([b.step, b.uvStep, b.origin, b.uvOrigin, b.clear]).toEqual([a.step, a.uvStep, a.origin, a.uvOrigin, a.clear]);
  const [x, y] = [corners(a), corners(b)];
  expect(y.length).toBe(x.length);
  expect(x.findIndex((c, i) => c.some((w, k) => k !== 2 && w !== y[i]![k]))).toBe(-1);
  // Normals are rounded twice and may land on the next of 4096 steps. Materials may not.
  const parts = (w: number): number[] => [w & 4095, (w >>> 12) & 4095, (w >>> 24) * 100];
  expect(x.reduce((most, c, i) => Math.max(most, ...parts(c[2]!).map((n, k) => Math.abs(n - parts(y[i]![2]!)[k]!))), 0)).toBeLessThanOrEqual(1);
});

it('refuses a file that is cut short', async () => {
  const file = await storeLevel(readFileSync(DIR + near), 140);
  expect(decodeLevel(bytes(file)).values.length % WIDTH).toBe(0);
  expect(() => decodeLevel(bytes(file.subarray(0, file.length - 1000)))).toThrow('cut short');
});

it('gives back every triangle of a collision mesh to the bit', () => {
  // `x + 0` turns the -0 of an export into the 0 of the packed file: the same place.
  const dir = 'public/assets/world/collision/';
  const file = readFileSync(dir + readdirSync(dir).sort()[3]!);
  const corners = (b: ArrayBuffer): { at: number[]; surfaces: number[] } => {
    const [, , v, t] = new Uint32Array(b, 0, 4) as unknown as [number, number, number, number];
    const positions = new Float32Array(b, 16, v * 3);
    return { at: Array.from(new Uint32Array(b, 16 + v * 12, t * 3)).flatMap((i) => [...positions.subarray(i * 3, i * 3 + 3)].map((x) => x + 0)), surfaces: [...new Uint8Array(b, 16 + v * 12 + t * 12, t)] };
  };
  const small = packSolid(file);
  expect(corners(unpackSolid(bytes(small)))).toEqual(corners(bytes(file)));
  expect(unpackSolid(bytes(file)).byteLength).toBe(file.length);
  expect(() => unpackSolid(bytes(small.subarray(0, small.length - 50)))).toThrow('cut short');
});
