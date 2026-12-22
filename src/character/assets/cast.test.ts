import { readdirSync, readFileSync, statSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { PEOPLE } from './people';
import skeleton from './skeleton.json';

const dir = fileURLToPath(new URL('.', import.meta.url));
const files = readdirSync(dir);

interface Gltf {
  nodes: { name: string; children?: number[]; mesh?: number }[];
  meshes: { name: string; primitives: { indices: number; targets?: unknown[] }[]; extras?: { targetNames: string[] } }[];
  accessors: { count: number }[];
  skins: { joints: number[] }[];
  extras: { height: number; lids: number[]; textures: Record<string, string>; cloths: unknown[] };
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

/** What a first-person body does not show. */
const HIDDEN = ['head', 'headparts', 'hair'];

describe('shipped characters', () => {
  const cast = files.filter((f) => f.endsWith('.glb'));

  it.each(cast)('%s uses the shared skeleton, its textures ship, and its levels stay in budget', (file) => {
    const g = read(file);
    expect(g.skins[0]!.joints.map((j) => g.nodes[j]!.name)).toEqual(skeleton.joints);
    for (const texture of Object.values(g.extras.textures)) expect(files).toContain(texture);
    expect(triangles(g, 'lod0', HIDDEN)).toBeLessThan(112_000);
    expect(triangles(g, 'lod1')).toBeLessThan(25_500);
    expect(triangles(g, 'lod2')).toBeLessThan(8_000);
    expect(triangles(g, 'lod3')).toBeLessThan(2_000);
    const head = g.meshes.find((m) => m.name === 'head')!;
    expect(head.extras!.targetNames).toEqual(expect.arrayContaining(['blinkLeft', 'blinkRight', 'jawOpen']));
    // Eyes and teeth are there wherever a face can be read, and lower teeth go with the jaw.
    const parts = g.meshes.filter((m) => m.name === 'headparts');
    expect(parts).toHaveLength(2);
    expect(parts[0]!.extras!.targetNames).toEqual(['jawOpen']);
    const [upper, , lower] = g.extras.lids;
    expect(upper!).toBeGreaterThan(lower! + 0.4);
  });

  it('has a body for everybody the hunt can send, and no two of a kind alike', () => {
    const faces = Object.values(PEOPLE).flat();
    for (const id of faces) expect(files).toContain(`${id}.glb`);
    expect(new Set(faces).size).toBe(faces.length);
    expect(PEOPLE.warden.length).toBeGreaterThanOrEqual(4);
    expect(PEOPLE.interceptor.length).toBeGreaterThanOrEqual(4);
  });

  it('keeps runners within the first-person budget and everything within 45 MB', () => {
    for (const id of ['ines', 'noor', 'tomas', 'kenji']) expect(triangles(read(`${id}.glb`), 'lod0', HIDDEN)).toBeLessThan(80_000);
    // The predecessors of skin-detail.avif and hair-strands.avif stay out of the build, see the glob in cast.ts.
    const bytes = files.filter((f) => /\.(glb|ktx2|avif)$/.test(f) && !/^(skin-detail|hair-.*)\.ktx2$/.test(f)).reduce((sum, f) => sum + statSync(dir + f).size, 0);
    expect(bytes).toBeLessThan(45e6);
  });
});
