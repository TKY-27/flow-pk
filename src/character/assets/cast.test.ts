import { readdirSync, readFileSync, statSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import skeleton from './skeleton.json';

const dir = fileURLToPath(new URL('.', import.meta.url));
const files = readdirSync(dir);

interface Gltf {
  nodes: { name: string; children?: number[]; mesh?: number }[];
  meshes: { name: string; primitives: { indices: number; targets?: unknown[] }[]; extras?: { targetNames: string[] } }[];
  accessors: { count: number }[];
  skins: { joints: number[] }[];
  extras: { height: number; textures: Record<string, string>; cloths: unknown[] };
}

function read(file: string): Gltf {
  const raw = readFileSync(dir + file);
  return JSON.parse(raw.subarray(20, 20 + raw.readUInt32LE(12)).toString('utf8')) as Gltf;
}

const triangles = (g: Gltf, lod: string, skip: string[] = []): number => {
  const group = g.nodes.find((n) => n.name === lod)!;
  return group.children!.map((c) => g.meshes[g.nodes[c]!.mesh!]!)
    .filter((m) => !skip.includes(m.name))
    .reduce((sum, m) => sum + g.accessors[m.primitives[0]!.indices]!.count / 3, 0);
};

describe('shipped characters', () => {
  const cast = files.filter((f) => f.endsWith('.glb'));

  it.each(cast)('%s uses the shared skeleton, its textures ship, and its levels stay in budget', (file) => {
    const g = read(file);
    expect(g.skins[0]!.joints.map((j) => g.nodes[j]!.name)).toEqual(skeleton.joints);
    for (const texture of Object.values(g.extras.textures)) expect(files).toContain(texture);
    // In first person the head and hair are hidden.
    expect(triangles(g, 'lod0', ['head', 'hair'])).toBeLessThan(112_000);
    expect(triangles(g, 'lod1')).toBeLessThan(25_500);
    expect(triangles(g, 'lod2')).toBeLessThan(8_000);
    expect(triangles(g, 'lod3')).toBeLessThan(2_000);
    const head = g.meshes.find((m) => m.name === 'head')!;
    expect(head.extras!.targetNames).toEqual(expect.arrayContaining(['blinkLeft', 'blinkRight', 'jawOpen']));
  });

  it('keeps runners within the first-person budget and everything within 40 MB', () => {
    for (const id of ['ines', 'noor', 'tomas', 'kenji']) expect(triangles(read(`${id}.glb`), 'lod0', ['head', 'hair'])).toBeLessThan(80_000);
    const bytes = files.filter((f) => /\.(glb|ktx2)$/.test(f)).reduce((sum, f) => sum + statSync(dir + f).size, 0);
    expect(bytes).toBeLessThan(40e6);
  });
});
